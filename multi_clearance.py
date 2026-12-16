"""Run multiple assembly-path checks against revisions of one PCB."""

import argparse
import json
import subprocess
from pathlib import Path
from uuid import uuid4

from clearance_probe import ROOT, evaluate_snapshot, load_json, load_snapshot
from eda_bridge import execute, invoke
from run_clearance import default_cli, write_json


STAGES = ('before', 'blocked', 'repaired')
SIDE_FIXTURE = ROOT / 'side-fixture.json'
REFERENCE = ROOT / 'reference-demo'


def layout_spec():
    parts = [
        {'designator': 'J1', 'supplierId': 'C158012', 'x': 900, 'y': 1950, 'rotation': 0, 'layer': 1},
        {'designator': 'J2', 'supplierId': 'C157931', 'x': 2800, 'y': 1000, 'rotation': 0, 'layer': 1},
        {'designator': 'J3', 'supplierId': 'C157931', 'x': 2150, 'y': 400, 'rotation': 90, 'layer': 1},
    ]
    for prefix, supplier, rows, layer in [('R', 'C25804', (800, 1050, 1300), 1),
                                         ('C', 'C14663', (1550, 1800, 2050), 2)]:
        for row, y in enumerate(rows):
            for column in range(8):
                parts.append({'designator': f'{prefix}{1 + row * 8 + column}', 'supplierId': supplier,
                              'x': 800 + column * 220, 'y': y, 'rotation': 0, 'layer': layer})
    return {'outlineMil': [100, 100, 'L', 3700, 100, 3700, 1900, 3400, 1900, 3400, 2750,
                           1300, 2750, 1300, 2550, 100, 2550, 100, 100], 'parts': parts}


def connection_index(board):
    index = {}
    for component in board['components']:
        index.setdefault(component.get('designator'), []).append(component)
    return index


def evaluate_rules(board, fixture):
    index = connection_index(board)
    results = {}
    for config in fixture['checks']:
        rule_id = config['id']
        if rule_id in results:
            raise ValueError(f'Duplicate check ID: {rule_id}')
        designator = config['designator']
        matches = index.get(designator, [])
        if not matches:
            result = {'status': 'unknown', 'missingFields': [f'EDA.{designator}']}
        elif len(matches) != 1:
            result = {'status': 'unknown', 'missingFields': [], 'reason': 'duplicate-designator'}
        else:
            result = evaluate_snapshot(matches[0], {**config, 'obstacles': fixture['obstacles']})
        results[rule_id] = {'designator': designator, 'direction': config['withdrawalDirection'], **result}
    return results


def changes_between(before, after):
    if before['pcbId'] != after['pcbId']:
        raise ValueError('Snapshots must reference the same PCB document')
    keys = ('primitiveId', 'xMil', 'yMil', 'rotationDeg', 'layer', 'supplierId')
    old, new = connection_index(before), connection_index(after)
    return sorted(name for name in old.keys() | new.keys() if name and
                  [tuple(part.get(key) for key in keys) for part in old.get(name, [])]
                  != [tuple(part.get(key) for key in keys) for part in new.get(name, [])])


def compare_revisions(values, fixture, *, blocked_fixture=None):
    results = {name: evaluate_rules(board, blocked_fixture if name == 'blocked' and blocked_fixture else fixture)
               for name, board in values.items()}
    before, blocked = results['before'], results['blocked']
    repaired = results['repaired']
    newly_blocked = [key for key, check in blocked.items()
                     if check['status'] == 'blocked' and before[key]['status'] == 'clear']
    resolved = [key for key, check in repaired.items()
                if check['status'] == 'clear' and blocked[key]['status'] == 'blocked']
    return {
        'componentCount': len(values['before']['components']),
        'obstacleCount': len(fixture['obstacles']),
        'modifiedDesignators': changes_between(values['before'], values['blocked']),
        'repairModifiedDesignators': changes_between(values['blocked'], values['repaired']),
        'newlyBlockedChecks': newly_blocked,
        'resolvedChecks': resolved,
        'cases': results,
    }


def verify_demo(report):
    results = report['cases']
    if (report['modifiedDesignators'] != ['J2'] or report['repairModifiedDesignators'] != ['J2']
            or report['newlyBlockedChecks'] != ['east-side'] or report['resolvedChecks'] != ['east-side']):
        raise ValueError('Expected J2 to be the only change, regression, and repair')
    for stage, checks in results.items():
        expected = {key: 'blocked' if stage == 'blocked' and key == 'east-side' else 'clear' for key in checks}
        if {key: check['status'] for key, check in checks.items()} != expected:
            raise ValueError(f'{stage} results did not match the side-interface demonstration')
    after = results['blocked']['east-side']
    if not after['blockedOnlyInTransit'] or [hit['obstacle'] for hit in after['pathCollisions']] != ['side-rib']:
        raise ValueError('Expected the side opening to be obstructed only in transit by side-rib')


def run_live(executable):
    layout = layout_spec()
    project_name = 'clearance-side-' + uuid4().hex[:10]
    session = execute(executable, 'open', '--headless', 'true')['value']['sessionId']
    try:
        doctor = execute(executable, 'doctor')['value']
        if not doctor['connected'] or not doctor['versionMatch']:
            raise RuntimeError(f'EDA bridge not ready: {doctor}')
        project = invoke(executable, session, 'create-project', project_name=project_name)['value']
        pcb = project['pcbId']
        invoke(executable, session, 'place-layout', pcb=pcb, layout=layout)
        before = invoke(executable, session, 'capture-board', pcb=pcb)
        if len(before['value']['components']) != len(layout['parts']):
            raise RuntimeError('The number of EDA components does not match the generated layout')
        invoke(executable, session, 'move-demo-port', pcb=pcb, designator='J2',
               fromMil=[2800, 1000], toMil=[2800, 1250])
        blocked = invoke(executable, session, 'capture-board', pcb=pcb)
        invoke(executable, session, 'move-demo-port', pcb=pcb, designator='J2',
               fromMil=[2800, 1250], toMil=[2800, 1000])
        repaired = invoke(executable, session, 'capture-board', pcb=pcb)
    finally:
        execute(executable, 'session', 'close', '--session', session, '--destroy')
    source = {'kind': 'eda-cli', 'clientVersion': doctor['bridgeVersion'], 'project': project_name, 'pcbId': pcb}
    return {'before': before, 'blocked': blocked, 'repaired': repaired}, source


def main():
    from multi_report import render_multi

    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='mode', required=True)
    live = actions.add_parser('live', help='Generate and exercise the side-interface test PCB')
    live.add_argument('--cli', default=default_cli())
    live.add_argument('--out', type=Path, default=ROOT / 'side-demo')
    replay = actions.add_parser('replay', help='Replay three saved PCB revisions')
    replay.add_argument('--snapshots', type=Path, default=ROOT / 'side-demo')
    replay.add_argument('--out', type=Path, required=True)
    replay.add_argument('--verify-demo', action='store_true')
    capture = actions.add_parser('capture', help='Read all placed components in an open PCB without editing it')
    capture.add_argument('--cli', default=default_cli())
    capture.add_argument('--session', required=True)
    capture.add_argument('--pcb', required=True)
    capture.add_argument('--out', type=Path, required=True, help='Snapshot JSON file')
    reference = actions.add_parser('reference', help='Check an independent complex PCB against two virtual enclosure revisions')
    reference.add_argument('--pcb', type=Path, help='Read the original public PCB file instead of the saved snapshot')
    reference.add_argument('--out', type=Path, required=True)
    options = parser.parse_args()
    try:
        if options.mode == 'capture':
            snapshot = invoke(options.cli, options.session, 'capture-board', pcb=options.pcb)
            write_json(options.out, snapshot)
            print(f'Captured {len(snapshot["value"]["components"])} PCB components: {options.out}')
            return
        blocked_fixture = None
        if options.mode == 'live':
            fixture = load_json(SIDE_FIXTURE)
            captures, source = run_live(options.cli)
            values = {stage: capture['value'] for stage, capture in captures.items()}
        elif options.mode == 'replay':
            fixture = load_json(options.snapshots / 'fixture.json')
            source = load_json(options.snapshots / 'source.json')
            values = {stage: load_snapshot(options.snapshots / f'{stage}.json') for stage in STAGES}
        else:
            from pcb_snapshot import pcb_snapshot

            fixture = load_json(REFERENCE / 'fixture.json')
            source = load_json(REFERENCE / 'source.json')
            board = pcb_snapshot(options.pcb)['value'] if options.pcb else load_snapshot(REFERENCE / 'pcb-snapshot.json')
            values = dict.fromkeys(STAGES, board)
            blocked_fixture = {**fixture, 'obstacles': [*fixture['obstacles'], fixture['addedObstruction']]}
        report = compare_revisions(values, fixture, blocked_fixture=blocked_fixture)
        if options.mode == 'live' or (options.mode == 'replay' and options.verify_demo):
            verify_demo(report)
        if options.mode == 'reference':
            report['boardRecordCounts'] = values['before']['recordCounts']
            report['revisedObstacleCount'] = len(blocked_fixture['obstacles'])
            if (report['newlyBlockedChecks'] != ['usb-lower'] or report['resolvedChecks'] != ['usb-lower']
                    or report['modifiedDesignators'] or report['componentCount'] != 1066
                    or report['boardRecordCounts'].get('VIA') != 4542
                    or not report['cases']['blocked']['usb-lower']['blockedOnlyInTransit']
                    or any(check['status'] == 'unknown' for stage in report['cases'].values() for check in stage.values())):
                raise ValueError('Public reference results do not match the fixed benchmark')
        report['source'] = source
        page = render_multi(report, values, fixture, blocked_fixture=blocked_fixture)
        options.out.mkdir(parents=True, exist_ok=True)
        if options.mode == 'live':
            for stage, payload in captures.items():
                write_json(options.out / f'{stage}.json', payload)
            write_json(options.out / 'source.json', source)
            (options.out / 'fixture.json').write_text(SIDE_FIXTURE.read_text(encoding='utf-8'), encoding='utf-8')
        write_json(options.out / 'report.json', report)
        (options.out / 'report.html').write_text(page, encoding='utf-8')
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.exit(2, f'Multi-interface clearance failed: {error}\n')
    print(json.dumps({key: report[key] for key in ('componentCount', 'obstacleCount', 'modifiedDesignators',
                                                   'newlyBlockedChecks', 'resolvedChecks')}))
    print(f'Report: {options.out.resolve() / "report.html"}')


if __name__ == '__main__':
    main()
