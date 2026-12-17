"""Read one selected component in a running EasyEDA session or focus its native preview."""
import argparse
import json
from pathlib import Path

from eda_bridge import ROOT, execute
from run_clearance import default_cli


def offline_scene(board, shell, alignment, rules, selection):
    from viewer import import_project
    config = json.loads(alignment.read_text(encoding='utf-8-sig'))
    checks = json.loads(rules.read_text(encoding='utf-8-sig'))['checks']
    matches = [rule for rule in checks if rule['designator'] == selection['designator']]
    if len(matches) != 1:
        raise ValueError('Provide exactly one rule for the selected interface')
    rule = matches[0]
    project = import_project(board, shell, dict(config, mode='datums', rules=matches))
    selected = [c for c in project.board['components'] if c['primitiveId'] == selection['primitiveId']]
    if len(selected) != 1 or any(selected[0][k] != selection[k] for k in
                                 ('pcbId', 'designator', 'layer', 'rotationDeg', 'xMil', 'yMil')):
        raise ValueError('Snapshot selection mismatch')
    return dict(format='clearance-scene-v1', selection=selection, rule=rule,
                sources=[p.name for p in shell], scene=project.preview(), result=project.check(rule))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', default=default_cli())
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--session')
    parser.add_argument('--focus', action='store_true')
    parser.add_argument('--shell', type=Path, nargs='+')
    parser.add_argument('--alignment', type=Path)
    parser.add_argument('--rules', type=Path)
    source.add_argument('--snapshot', type=Path, help='Use saved CLI or extension JSON instead of --session')
    parser.add_argument('--ref', help='Selected designator for an offline snapshot')
    parser.add_argument('--out', type=Path, default=ROOT / 'artifacts' / 'selected')
    args = parser.parse_args()
    if args.snapshot and (args.focus or not args.ref):
        parser.error('--snapshot requires --ref and cannot control the camera')
    if any((args.shell, args.alignment, args.rules)) and not all((args.shell, args.alignment, args.rules)):
        parser.error('Provide --shell, --alignment and --rules together')
    args.out.mkdir(parents=True, exist_ok=True)
    code = (ROOT / 'extension/host.js').read_text(encoding='utf8')
    script = args.out / 'selection.js'

    def invoke(method):
        script.write_text(code + '\nreturn await ' + method + '()\n', encoding='utf8')
        return execute(args.cli, 'invoke', '--session', args.session, '--code-file',
                       str(script.resolve()), '--timeout', '45000')['value']

    def save(name, data):
        (args.out / name).write_text(json.dumps(data, ensure_ascii=False, default=float, allow_nan=False),
                                     encoding='utf8')

    if args.snapshot:
        payload = json.loads(args.snapshot.read_text(encoding='utf-8-sig'))
        if payload.get('ok') is not True:
            parser.error('Invalid PCB snapshot')
        selection = payload['value']
        part, = [c for c in selection['components'] if c['designator'] == args.ref]
        selection['component'] = part
    else:
        selection = invoke('readSelection')
    part = selection['component']
    board = args.snapshot or args.out / 'board.json'
    if not args.snapshot:
        save('board.json', {'ok': True, 'value': selection})
    print(f"{part['designator']} X={part['xMil'] * .0254:.3f} Y={part['yMil'] * .0254:.3f} mm")
    if args.shell:
        data = offline_scene(board, args.shell, args.alignment, args.rules, part)
        save('scene.json', data)
        print(args.out / 'scene.json', data['result']['check']['status'])
    if args.focus:
        pose = invoke('locateNative')
        if pose['component'] != part:
            raise ValueError('Selection changed between capture and preview')
        save('camera.json', pose)
        print('Camera target (mil)', pose['after']['target'])


if __name__ == '__main__':
    main()
