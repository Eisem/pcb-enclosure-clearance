"""Compare independent PCB and STEP enclosure revisions against one baseline."""

import argparse
import hashlib
from pathlib import Path

from clearance_probe import Box, ROOT, SNAPSHOT_FIELDS, load_json, load_snapshot, number, travel_boxes
from multi_clearance import changes_between, connection_index
from run_clearance import write_json
from step_geometry import alignment, collisions, read_shell
from step_report import render_report


DEMO = ROOT / 'step-demo'


def evaluate_board(board, rules, solids, on_path_hit=None):
    index = connection_index(board)
    results = {}
    for rule in rules:
        rule_id = rule['id']
        if rule_id in results:
            raise ValueError(f'Duplicate check ID: {rule_id}')
        designator = rule['designator']
        direction = rule['withdrawalDirection']
        plug = Box.from_json(rule['plugAtSeatMm'])
        travel = number(rule['withdrawalMm'])
        if travel <= 0:
            raise ValueError(f'{rule_id}: withdrawal travel must be positive')
        check = {'designator': designator, 'direction': direction, 'withdrawalMm': float(travel)}
        if 'label' in rule:
            check['label'] = rule['label']
        results[rule_id] = check
        matches = index.get(designator, [])
        if len(matches) != 1:
            check.update(status='unknown', reason='missing-designator' if not matches else 'duplicate-designator')
            continue
        component = matches[0]
        missing = [field for field in SNAPSHOT_FIELDS if component.get(field) in (None, '')]
        if missing:
            check.update(status='unknown', reason='missing-placement-fields', missingFields=missing)
            continue
        if (component['layer'] != rule.get('layer', 1)
                or (number(component['rotationDeg']) - number(rule['rotationDeg'])) % 360):
            check.update(status='unknown', reason='placement-orientation-mismatch')
            continue
        geometry = travel_boxes(component, plug, travel, direction)
        path_hits, candidates = collisions(geometry['sweep'], solids, on_path_hit)
        entry_hits, _ = collisions(geometry['entry'], solids)
        seated_hits, _ = collisions(geometry['seated'], solids)
        check.update(status='blocked' if path_hits else 'clear', positionMm=geometry['positionMm'],
                     pathCollisions=path_hits, entryCollisions=entry_hits, seatedCollisions=seated_hits,
                     pathCandidateSolids=candidates,
                     blockedOnlyInTransit=bool(path_hits and not entry_hits and not seated_hits))
    if not results:
        raise ValueError('At least one connector check is required')
    return results


def source_info(path):
    with path.open('rb') as stream:
        return {'file': path.name, 'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}


def compare(pcb_before, pcb_after, shell_before, shell_after, alignment_path, rules_path):
    transform, alignment_info = alignment(load_json(alignment_path))
    rules = load_json(rules_path)['checks']
    board_before, board_after = load_snapshot(pcb_before), load_snapshot(pcb_after)
    changed_designators = changes_between(board_before, board_after)
    solids_before, solids_after = read_shell(shell_before, transform), read_shell(shell_after, transform)
    pcb_sources = {path: source_info(path) for path in {pcb_before, pcb_after}}
    shell_sources = {path: source_info(path) for path in {shell_before, shell_after}}
    cases = {}
    for name, pcb, board, shell, solids, changed in (
        ('baseline', pcb_before, board_before, shell_before, solids_before, []),
        ('pcb-only', pcb_after, board_after, shell_before, solids_before, changed_designators),
        ('shell-only', pcb_before, board_before, shell_after, solids_after, []),
    ):
        checks = evaluate_board(board, rules, solids)
        baseline = cases['baseline']['checks'] if cases else checks
        cases[name] = {
            'pcb': pcb_sources[pcb], 'shell': shell_sources[shell],
            'modifiedDesignators': changed, 'solidCount': len(solids),
            'newlyBlockedChecks': [key for key, check in checks.items()
                                   if baseline[key]['status'] == 'clear' and check['status'] == 'blocked'],
            'checks': checks,
        }
    return {
        'pcbComponentCount': len(board_before['components']),
        'alignment': alignment_info,
        'cases': cases,
    }


def verify_demo(report):
    cases = report['cases']
    baseline = cases['baseline']
    pcb_only, shell_only = cases['pcb-only'], cases['shell-only']
    if (baseline['shell']['sha256'] != pcb_only['shell']['sha256']
            or baseline['pcb']['sha256'] == pcb_only['pcb']['sha256']
            or baseline['pcb']['sha256'] != shell_only['pcb']['sha256']
            or baseline['shell']['sha256'] == shell_only['shell']['sha256']
            or pcb_only['modifiedDesignators'] != ['J2']
            or shell_only['solidCount'] != baseline['solidCount'] + 1):
        raise ValueError('Each demonstration revision must change only its designated input')
    for name, blocked in (('baseline', None), ('pcb-only', 'east-side'), ('shell-only', 'south-side')):
        case = cases[name]
        expected = {key: 'blocked' if key == blocked else 'clear'
                    for key in ('top-service', 'east-side', 'south-side')}
        if {key: check['status'] for key, check in case['checks'].items()} != expected:
            raise ValueError(f'Unexpected connector results in {name}')
        if blocked and (case['newlyBlockedChecks'] != [blocked]
                        or not case['checks'][blocked]['blockedOnlyInTransit']):
            raise ValueError(f'{name}: the expected interface must be blocked only during travel')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcb-before', type=Path, default=ROOT / 'side-demo' / 'before.json')
    parser.add_argument('--pcb-after', type=Path, default=ROOT / 'side-demo' / 'blocked.json')
    parser.add_argument('--shell-before', type=Path, default=DEMO / 'housing-v1.step')
    parser.add_argument('--shell-after', type=Path, default=DEMO / 'housing-v2.step')
    parser.add_argument('--alignment', type=Path, default=DEMO / 'alignment.json')
    parser.add_argument('--rules', type=Path, default=DEMO / 'rules.json')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--verify-demo', action='store_true')
    args = parser.parse_args()
    try:
        report = compare(args.pcb_before, args.pcb_after, args.shell_before, args.shell_after,
                         args.alignment, args.rules)
        if args.verify_demo:
            verify_demo(report)
        args.out.mkdir(parents=True, exist_ok=True)
        write_json(args.out / 'report.json', report)
        (args.out / 'report.html').write_text(render_report(report), encoding='utf-8')
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        parser.exit(2, f'STEP clearance failed: {error}\n')
    for name, case in report['cases'].items():
        newly_blocked = [case['checks'][key]['designator'] for key in case['newlyBlockedChecks']]
        unknown = [check['designator'] for check in case['checks'].values() if check['status'] == 'unknown']
        print(f'{name}: newly blocked = {newly_blocked}; unknown = {unknown}')
    print(f'Report: {args.out.resolve() / "report.html"}')


if __name__ == '__main__':
    main()
