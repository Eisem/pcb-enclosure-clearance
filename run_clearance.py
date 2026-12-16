"""Collect or replay 嘉立创 EDA snapshots and export a clearance report."""

import argparse
import json
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from clearance_probe import ROOT, compare_snapshots, load_json, load_snapshot
from clearance_report import render_report
from eda_bridge import execute, invoke


CASES = ('before', 'blocked', 'repaired', 'missing')
EXPECTED = {'before': 'clear', 'blocked': 'blocked', 'repaired': 'clear', 'missing': 'unknown'}


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def demo_cases(values, fixture):
    first_change = compare_snapshots(values['before'], values['blocked'], fixture)
    repair = compare_snapshots(values['blocked'], values['repaired'], fixture)
    incomplete = compare_snapshots(values['before'], values['missing'], fixture)
    results = {
        'before': first_change['before'], 'blocked': first_change['after'],
        'repaired': repair['after'], 'missing': incomplete['after'],
    }
    if {name: result['status'] for name, result in results.items()} != EXPECTED:
        raise RuntimeError(f'The four demonstration cases did not match expectations: {results}')
    blocked = results['blocked']
    if (not blocked['blockedOnlyInTransit']
            or [hit['obstacle'] for hit in blocked['pathCollisions']] != ['virtual-rib']
            or results['missing']['missingFields'] != ['EDA.yMil']):
        raise RuntimeError('The regression or missing-data diagnostics did not match expectations')
    if results['before']['positionMm'] != results['repaired']['positionMm']:
        raise RuntimeError('Repair did not restore the baseline position')
    return results


def export_report(out, fixture, values, results, source, execution):
    data = {'designator': fixture.get('designator'), 'execution': execution,
            'source': source, 'cases': results}
    html = render_report(data, fixture, values)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / 'report.json', data)
    (out / 'report.html').write_text(html, encoding='utf-8')
    return data


def run_live(executable, fixture, out):
    session = execute(executable, 'open', '--headless', 'true')['value']['sessionId']
    project_name = 'clearance-demo-' + uuid4().hex[:10]
    try:
        doctor = execute(executable, 'doctor')['value']
        if not doctor['connected'] or not doctor['versionMatch']:
            raise RuntimeError(f'EDA bridge not ready: {doctor}')
        project = invoke(executable, session, 'create-project', project_name=project_name)['value']
        pcb = project['pcbId']
        invoke(executable, session, 'place', pcb=pcb)
        captures = {'before': invoke(executable, session, 'read', pcb=pcb)}
        invoke(executable, session, 'move', pcb=pcb)
        captures['blocked'] = invoke(executable, session, 'read', pcb=pcb)
        invoke(executable, session, 'restore', pcb=pcb)
        captures['repaired'] = invoke(executable, session, 'read', pcb=pcb)
    finally:
        execute(executable, 'session', 'close', '--session', session, '--destroy')

    captures['missing'] = deepcopy(captures['blocked'])
    del captures['missing']['value']['yMil']
    values = {name: payload['value'] for name, payload in captures.items()}
    results = demo_cases(values, fixture)
    source = {'kind': 'eda-cli', 'clientVersion': doctor['bridgeVersion'], 'project': project_name,
              'pcbId': pcb, 'missingCase': 'Derived from EDA readback by removing yMil'}
    report = export_report(out, fixture, values, results, source, 'live')
    for name, payload in captures.items():
        write_json(out / f'{name}.json', payload)
    write_json(out / 'source.json', source)
    shutil.copyfile(ROOT / 'clearance-fixture.json', out / 'fixture.json')
    return report


def replay(snapshots, fixture, out):
    values = {name: load_snapshot(snapshots / f'{name}.json') for name in CASES}
    source_file = snapshots / 'source.json'
    source = load_json(source_file) if source_file.is_file() else {'kind': 'saved-json'}
    return export_report(out, fixture, values, demo_cases(values, fixture), source, 'offline')


def capture(options, fixture):
    payload = invoke(options.cli, options.session, 'capture', pcb=options.pcb, designator=fixture['designator'])
    values = {'before': load_snapshot(options.baseline), 'candidate': payload['value']}
    comparison = compare_snapshots(values['before'], values['candidate'], fixture)
    results = {'before': comparison['before'], 'candidate': comparison['after']}
    doctor = execute(options.cli, 'doctor')['value']
    source = {'kind': 'eda-cli', 'clientVersion': doctor['bridgeVersion'], 'pcbId': options.pcb}
    report = export_report(options.out, fixture, values, results, source, 'capture')
    write_json(options.out / 'candidate.json', payload)
    return report


def default_cli():
    installed = Path.home() / 'AppData' / 'Local' / 'Programs' / 'lceda-pro' / 'lceda-pro.exe'
    return shutil.which('lceda-pro') or (str(installed) if installed.is_file() else 'lceda-pro')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    live = commands.add_parser('live', help='Create a fresh digital test PCB and capture all stages')
    live.add_argument('--cli', default=default_cli())
    live.add_argument('--out', type=Path, default=ROOT / 'demo')
    offline = commands.add_parser('replay', help='Re-run the four saved cases without EDA')
    offline.add_argument('--snapshots', type=Path, default=ROOT / 'demo')
    offline.add_argument('--fixture', type=Path)
    offline.add_argument('--out', type=Path, required=True)
    current = commands.add_parser('capture', help='Read an open PCB and compare against a saved baseline')
    current.add_argument('--cli', default=default_cli())
    current.add_argument('--session', required=True)
    current.add_argument('--pcb', required=True)
    current.add_argument('--baseline', type=Path, required=True)
    current.add_argument('--fixture', type=Path, default=ROOT / 'clearance-fixture.json')
    current.add_argument('--out', type=Path, required=True)
    options = parser.parse_args()

    try:
        if options.command == 'live':
            result = run_live(options.cli, load_json(ROOT / 'clearance-fixture.json'), options.out)
        elif options.command == 'replay':
            fixture = load_json(options.fixture or options.snapshots / 'fixture.json')
            result = replay(options.snapshots, fixture, options.out)
        else:
            result = capture(options, load_json(options.fixture))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.exit(2, f'Clearance workflow failed: {error}\n')

    print(json.dumps({name: result['status'] for name, result in result['cases'].items()}))
    print(f'Report: {options.out.resolve() / "report.html"}')
    if options.command == 'capture':
        return {'clear': 0, 'blocked': 1, 'unknown': 2}[result['cases']['candidate']['status']]
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
