import argparse
import json
from pathlib import Path

from eda_bridge import invoke as invoke_cli


ROOT = Path(__file__).resolve().parent
INITIAL_POSITION = (500, 800)
FINAL_POSITION = (900, 650)


def invoke(options, mode):
    return invoke_cli(options.cli, options.session, mode, pcb=options.pcb, project_name=options.project_name)


def write_result(name, result):
    (ROOT / name).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def exercise(options):
    before = invoke(options, 'read')
    write_result('before.json', before)
    original = before['value']
    if (original['xMil'], original['yMil']) != INITIAL_POSITION:
        raise RuntimeError(f'Unexpected initial position: {original}')

    moved = invoke(options, 'move')
    write_result('move.json', moved)
    after = invoke(options, 'read')
    write_result('after.json', after)
    updated = after['value']
    if (updated['xMil'], updated['yMil']) != FINAL_POSITION:
        raise RuntimeError(f'Unexpected moved position: {updated}')
    for key in ('pcbId', 'primitiveId', 'designator', 'layer', 'rotationDeg', 'supplierId'):
        if original[key] != updated[key]:
            raise RuntimeError(f'{key} unexpectedly changed: {original[key]} => {updated[key]}')
    return {
        'status': 'passed',
        'before': original,
        'after': updated,
        'deltaMil': [updated['xMil'] - original['xMil'], updated['yMil'] - original['yMil']],
    }


def verify_disk(pcb_file):
    readback = json.loads((ROOT / 'after.json').read_text(encoding='utf-8'))['value']
    entries = []
    for line in pcb_file.read_text(encoding='utf-8-sig').splitlines():
        header, separator, payload = line.partition('||')
        if separator:
            entries.append((json.loads(header), json.loads(payload.removesuffix('|'))))

    primitive_id = readback['primitiveId']
    components = [(header, value) for header, value in entries
                  if header.get('type') == 'COMPONENT' and header.get('id') == primitive_id]
    designators = [(header, value) for header, value in entries
                   if header.get('type') == 'ATTR' and value.get('parentId') == primitive_id
                   and value.get('key') == 'Designator']
    if not components or not designators:
        raise RuntimeError('J1 component or designator is absent from the saved PCB')
    component = max(components, key=lambda item: item[0]['ticket'])[1]
    designator = max(designators, key=lambda item: item[0]['ticket'])[1]['value']
    persisted = {'designator': designator, 'xMil': component['x'], 'yMil': component['y'],
                 'rotationDeg': component['angle'], 'layer': component['layerId']}
    if any(value != readback[key] for key, value in persisted.items()):
        raise RuntimeError(f'Saved PCB differs from the CLI readback: {persisted}')
    return {'status': 'passed', 'source': 'Saved PCB2.epcb2', 'primitiveId': primitive_id, **persisted}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cli', type=Path)
    parser.add_argument('--session')
    parser.add_argument('--mode', required=True, choices=('create-project', 'place', 'read', 'move', 'exercise', 'verify-disk'))
    parser.add_argument('--project-name')
    parser.add_argument('--pcb')
    parser.add_argument('--pcb-file', type=Path)
    parser.add_argument('--save-as')
    options = parser.parse_args()

    if options.mode == 'verify-disk':
        if options.pcb_file is None:
            parser.error('--pcb-file is required for verify-disk')
        result = verify_disk(options.pcb_file)
    else:
        if options.cli is None or options.session is None:
            parser.error('--cli and --session are required')
        result = exercise(options) if options.mode == 'exercise' else invoke(options, options.mode)
    output = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if options.save_as:
        write_result(options.save_as, result)
    print(output, end='')


if __name__ == '__main__':
    main()
