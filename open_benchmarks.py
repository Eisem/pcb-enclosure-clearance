"""Replay additional third-party PCB and STEP regression cases offline."""

import argparse
from dataclasses import replace
from math import dist, isclose, radians
from pathlib import Path

from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

from clearance_probe import MM_PER_MIL, ROOT, load_json, number
from kicad_snapshot import read_board
from public_step_clearance import enclosure_source, mounting_centers, verify_upstream
from run_clearance import write_json
from step_assembly import read_assembly
from step_clearance import evaluate_board, source_info
from step_geometry import alignment, bounds, read_shell, transform_shape, volume
from step_report import render_report


BENCHMARKS = ROOT / 'open-benchmarks'


def scenario(board, pcb, shell, parts, config, label, statuses, **details):
    checks = evaluate_board(board, config['checks'], list(parts.values()))
    actual = {key: check['status'] for key, check in checks.items()}
    if actual != statuses:
        raise ValueError(f'{config["project"]} {label}: expected {statuses}, got {actual}')
    return {'label': label, 'pcb': source_info(pcb), 'shell': enclosure_source(shell),
            'modifiedDesignators': [], 'solidCount': len(parts), 'partNames': list(parts),
            'checks': checks, **details}


def translated_parts(parts, displacement):
    transform = gp_Trsf()
    transform.SetTranslation(gp_Vec(*displacement))
    result = {}
    for key, solid in parts.items():
        moved = transform_shape(solid.shape, transform)
        result[key] = replace(solid, shape=moved, bounds=bounds(moved))
    return result


def move_connector(board, designator, displacement):
    dx, dy = (number(value) / MM_PER_MIL for value in displacement)
    targets = [component for component in board['components'] if component['designator'] == designator]
    if len(targets) != 1:
        raise ValueError(f'Expected one {designator} footprint')
    target = targets[0]
    moved = {**target, 'xMil': target['xMil'] + dx, 'yMil': target['yMil'] + dy}
    return {**board, 'components': [moved if part is target else part for part in board['components']]}


def keyboard_geometry(directory, config):
    pcb = directory / 'key-ripper.kicad_pcb'
    shell = directory / 'keyboard.step'
    feet = directory / 'case_feet.step'
    board = read_board(pcb)
    original, = read_shell(shell, gp_Trsf())
    centers = mounting_centers(original.shape, float(config['mountRadiusMm']), top=True)
    pairs = []
    for mount in config['mounts']:
        hole, = board['drills'][mount['designator']]
        target = tuple(map(float, mount['cadXYMm']))
        center, = [point for point in centers if dist(point[:2], target) <= float(config['toleranceMm'])]
        pairs.append({'cadMm': (*center[:2], 0), 'pcbMm': (*hole['centerMm'], 0)})
    transform, registration = alignment({'datumPairs': pairs, 'toleranceMm': config['toleranceMm']})
    parts = {'keyboard': replace(read_shell(shell, transform)[0], id='keyboard')}
    parts.update({f'foot-{index}': replace(part, id=f'foot-{index}')
                  for index, part in enumerate(read_shell(feet, transform), 1)})
    if len(parts) != 5:
        raise ValueError('Expected a keyboard case and four case feet')
    return board, registration, parts, pcb, [shell, feet]


def replay_keyboard(directory, config):
    board, registration, parts, pcb, (shell, feet) = keyboard_geometry(directory, config)
    moving = config['checks'][0]['designator']
    displacement = config['offsetUnderTestMm']
    variant = move_connector(board, moving, displacement)
    delta = [float(value) for value in displacement]
    results = {
        'baseline': scenario(board, pcb, [shell, feet], parts, config, '原始装配', {'usb': 'clear'}),
        'pcb-only': scenario(variant, pcb, [shell, feet], parts, config, '仅移动 U2', {'usb': 'blocked'},
                             modifiedDesignators=[moving], placementDeltaMm=delta,
                             changeSummary=f'在同一 PCB 快照上模拟 U2 沿 X 移动 {delta[0]:g} mm。'),
    }
    hits = results['pcb-only']['checks']['usb']['pathCollisions']
    if [hit['solid'] for hit in hits] != ['keyboard']:
        raise ValueError('Expected the moved USB-C connector to hit only the original case')
    message = '从 PCB 安装孔及 STEP 的四条螺孔轴对齐，按作者 CAD 的 PCB 顶面作为 Z 原点。'
    return board, registration, results, message


def model_transform(board, selection):
    model, = [item for item in board['models'] if all(item[key] == value for key, value in selection.items())]
    footprint, = [item for item in board['components'] if item['designator'] == selection['designator']]
    if footprint['layer'] != 1 or model['scale'] != (1, 1, 1):
        raise ValueError('STEP linkage needs a top-side footprint with unit model scale')

    def axis_rotation(axis, degrees):
        result = gp_Trsf()
        result.SetRotation(gp_Ax1(gp_Pnt(), gp_Dir(*axis)), radians(degrees))
        return result

    placement = gp_Trsf()
    placement.SetTranslation(gp_Vec(float(footprint['xMil'] * MM_PER_MIL),
                                    float(footprint['yMil'] * MM_PER_MIL), 0))
    axes = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
    placement.Multiply(axis_rotation(axes[2], float(footprint['rotationDeg'])))
    offset = gp_Trsf()
    offset.SetTranslation(gp_Vec(*model['offset']))
    placement.Multiply(offset)
    for axis, degrees in reversed(list(zip(axes, model['rotate']))):
        placement.Multiply(axis_rotation(axis, -degrees))
    rows = [[round(placement.Value(row, col), 9) for col in (1, 2, 3)] for row in (1, 2, 3)]
    return placement, {'modelLink': model, 'rotationCadToPcb': rows,
                       'translationMm': [round(value, 9) for value in placement.TranslationPart().Coord()]}


def replay_sensor(directory, config):
    pcb = directory / 'Freya-sensor.kicad_pcb'
    shell = directory / 'Enclosure.step'
    board = read_board(pcb)
    transform, registration = model_transform(board, config['linkedModel'])
    parts = read_assembly(shell, transform)
    closure = set(config['topClosureParts'])
    if len(parts) != 9 or not closure <= parts.keys():
        raise ValueError('The original assembly must contain the nine expected enclosure parts')
    cap_volumes = {}
    for key in ('EndCap_Bottom', 'EndCap_Top'):
        cap, = read_shell(directory / f'Enclosure-{key}.step', gp_Trsf())
        standalone_volume = volume(cap.shape)
        if not isclose(standalone_volume, volume(parts[key].shape), abs_tol=0.001):
            raise ValueError(f'Standalone {key} has a different volume from the assembly part')
        cap_volumes[key] = round(standalone_volume, 6)
    registration['standaloneEndCapVolumesMm3'] = cap_volumes
    remaining = {key: item for key, item in parts.items() if key not in closure}
    holder = parts['Center'].bounds
    lo, hi = holder.CornerMin(), holder.CornerMax()
    x, y = zip(*(point for segment in board['outline'] for point in segment.values()))
    center_error = abs((lo.Y() + hi.Y()) / 2 - (min(y) + max(y)) / 2)
    if center_error > 0.02 or not (lo.X() <= min(x) < max(x) <= hi.X()):
        raise ValueError('Aligned assembly holder does not enclose and center on the PCB outline')
    registration['holderCenterErrorMm'] = round(center_error, 6)

    travel = float(config['serviceTravelMm'])
    cases = {
        'baseline': scenario(board, pcb, [shell], parts, config, '原始封闭状态', {'grove': 'blocked'}),
        'opened': scenario(board, pcb, [shell], remaining, config, '移除顶端组件', {'grove': 'blocked'},
                           changeSummary='拆下顶盖、滤网、密封圈和护线部分，PCB 仍处于原安装位置。'),
        'service': scenario(board, pcb, [shell], translated_parts(remaining, (-travel, 0, 0)), config,
                            'PCB 滑出后的维修位置', {'grove': 'clear'},
                            boardPoseOffsetMm=[travel, 0, 0],
                            changeSummary=f'在拆开顶端后，把 PCB 置于相对外壳沿 X 滑出 {travel:g} mm 的维修位置。'),
    }
    blocked = cases['baseline']['checks']['grove']['pathCollisions']
    obstacles = {hit['solid'] for hit in blocked}
    still_blocked = cases['opened']['checks']['grove']['pathCollisions']
    if not {'EndCap_Top', 'Center', 'CableProtector'} <= obstacles or [hit['solid'] for hit in still_blocked] != ['Center']:
        raise ValueError('Expected the holder to remain obstructing after removing the upper closure')
    message = ('从 J1 的原始 KiCad 3D 模型关联读取偏移、旋转和封装坐标。'
               f'用 PCB 轮廓复核支架的横向中心，偏差 {registration["holderCenterErrorMm"]:g} mm。'
               '维修位置只验证接头在该姿态的直线插拔。')
    return board, registration, cases, message


def replay(name):
    folder = BENCHMARKS / name
    config = load_json(folder / 'case.json')
    directory = folder / 'upstream'
    verify_upstream(config['files'], directory)
    run = {'key-ripper': replay_keyboard, 'freya-terra': replay_sensor}[name]
    board, registration, cases, message = run(directory, config)
    baseline = cases['baseline']['checks']
    for case in cases.values():
        case['newlyBlockedChecks'] = [key for key, check in case['checks'].items()
                                     if baseline[key]['status'] == 'clear' and check['status'] == 'blocked']
        case['newlyClearChecks'] = [key for key, check in case['checks'].items()
                                   if baseline[key]['status'] == 'blocked' and check['status'] == 'clear']
    return {'project': config['project'], 'pcbFormat': 'KiCad', 'upstreamCommit': config['upstreamCommit'],
            'upstreamUrl': config['upstreamUrl'], 'pcbComponentCount': len(board['components']),
            'pcbRecordCounts': board['recordCounts'], 'alignment': registration, 'alignmentSummary': message,
            'showBaselineHits': True, 'cases': cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    for name in ('key-ripper', 'freya-terra'):
        try:
            report = replay(name)
            out = args.out / name
            out.mkdir(parents=True, exist_ok=True)
            write_json(out / 'report.json', report)
            (out / 'report.html').write_text(render_report(report), encoding='utf-8')
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            parser.exit(2, f'{name}: {error}\n')
        result = ', '.join(f'{case["label"]} {next(iter(case["checks"].values()))["status"]}'
                           for case in report['cases'].values())
        print(f'{report["project"]}: {result}')


if __name__ == '__main__':
    main()
