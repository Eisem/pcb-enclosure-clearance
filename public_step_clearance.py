"""Replay the LibreVNA board and the published two-piece STEP enclosure offline."""

import argparse
import hashlib
from dataclasses import replace
from math import dist, isclose
from pathlib import Path

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Trsf

from clearance_probe import Box, ROOT, load_json
from eagle_snapshot import read_eagle
from generate_step_fixture import write_step
from run_clearance import write_json
from step_clearance import evaluate_board, source_info
from step_geometry import alignment, bounds, common, make_box, read_shell, transform_shape, volume
from step_report import render_report


DEMO = ROOT / 'public-step-demo'
UPSTREAM = DEMO / 'upstream'
BOARD = UPSTREAM / 'VNA.brd'
TOP = UPSTREAM / 'TopShield.step'
BOTTOM = UPSTREAM / 'BottomShield.step'
RIB = DEMO / 'UsbPortRib.step'


def single_solid(path):
    solids = read_shell(path, gp_Trsf())
    if len(solids) != 1:
        raise ValueError(f'{path.name}: expected a single enclosure part')
    return replace(solids[0], id=path.stem)


def mounting_centers(shape, radius, top):
    """Extract the seating-side ends of matching drill cylinders from CAD."""
    points = set()
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face = TopoDS.Face(explorer.Current())
        explorer.Next()
        surface = BRepAdaptor_Surface(face)
        if surface.GetType() != GeomAbs_Cylinder:
            continue
        cylinder = surface.Cylinder()
        if abs(cylinder.Axis().Direction().Z()) < 0.999 or not isclose(cylinder.Radius(), radius, abs_tol=0.0005):
            continue
        limits = bounds(face)
        end = limits.CornerMin() if top else limits.CornerMax()
        x, y, _ = cylinder.Location().Coord()
        points.add(tuple(round(value, 6) for value in (x, y, end.Z())))
    return sorted(points)


def register(board, top, bottom, config):
    top_centers = mounting_centers(top.shape, float(config['topHoleRadiusMm']), top=True)
    bottom_centers = mounting_centers(bottom.shape, float(config['bottomHoleRadiusMm']), top=False)
    mounts = board['mountingHolesMm']
    tolerance = float(config['toleranceMm'])
    if len(top_centers) != len(mounts) or len(bottom_centers) != len(mounts):
        raise ValueError(f'Mount counts differ: PCB {len(mounts)}, top {len(top_centers)}, bottom {len(bottom_centers)}')

    pairs = []
    for fit in config['fitPairs']:
        pcb_xy = tuple(map(float, fit['pcbXYMm']))
        cad_xy = tuple(map(float, fit['cadXYMm']))
        if pcb_xy not in mounts:
            raise ValueError(f'Missing PCB fitting datum {pcb_xy}')
        candidates = [point for point in top_centers if dist(point[:2], cad_xy) <= tolerance]
        if len(candidates) != 1:
            raise ValueError(f'Missing or ambiguous CAD fitting datum {cad_xy}')
        pairs.append({'cadMm': candidates[0], 'pcbMm': (*pcb_xy, 0)})
    transform, fit_info = alignment({'datumPairs': pairs, 'toleranceMm': tolerance})

    observations = []
    for name, points, z in (('top', top_centers, 0), ('bottom', bottom_centers, -float(config['boardSeatingGapMm']))):
        expected = {(*xy, z) for xy in mounts}
        for point in points:
            actual = gp_Pnt(*point).Transformed(transform).Coord()
            candidates = [candidate for candidate in expected if dist(candidate, actual) <= tolerance]
            if len(candidates) != 1:
                raise ValueError(f'{name} CAD mount {point} does not match one PCB mount within {tolerance:g} mm')
            match = candidates[0]
            expected.remove(match)
            observations.append({'part': name, 'pcbMm': match, 'cadMm': point,
                                 'residualMm': round(dist(match, actual), 6)})
    return transform, {**fit_info, 'fitDatumCount': fit_info['datumCount'], 'datumCount': len(observations),
                       'maxResidualMm': max(item['residualMm'] for item in observations),
                       'observations': observations}


def verify_rib(top, rib, expected):
    rib_volume = volume(rib.shape)
    attachment = volume(common(top.shape, rib.shape))
    if attachment <= 1e-6 or attachment >= rib_volume:
        raise ValueError('The rib must attach to and extend beyond the original top shield')
    if (not isclose(rib_volume, volume(expected), abs_tol=1e-6)
            or not isclose(volume(common(rib.shape, expected)), rib_volume, abs_tol=1e-6)):
        raise ValueError('The rib STEP must contain the declared geometry')
    return round(rib_volume - attachment, 6)


def enclosure_source(paths):
    parts = [source_info(path) for path in paths]
    combined = ''.join(part['sha256'] for part in parts).encode('ascii')
    return {'file': ' + '.join(part['file'] for part in parts),
            'sha256': hashlib.sha256(combined).hexdigest(), 'parts': parts}


def verify_upstream(blob_ids, directory=UPSTREAM):
    for name, expected in blob_ids.items():
        contents = (directory / name).read_bytes()
        git_header = f'blob {len(contents)}\0'.encode('ascii')
        if hashlib.sha1(git_header + contents, usedforsecurity=False).hexdigest() != expected:
            raise ValueError(f'{name} differs from the pinned upstream blob')


def replay():
    config = load_json(DEMO / 'case.json')
    verify_upstream(config['upstreamBlobIds'])
    board = read_eagle(BOARD, float(config['alignment']['boardMountDrillMm']))
    top, bottom, rib = (single_solid(path) for path in (TOP, BOTTOM, RIB))
    transform, registration = register(board, top, bottom, config['alignment'])
    added_volume = verify_rib(top, rib, make_box(Box.from_json(config['addedRibCadMm'])))
    pcb_source = source_info(BOARD)
    cases = {}
    for name, extra_parts, paths in (('baseline', [], [BOTTOM, TOP]), ('shell-only', [rib], [BOTTOM, TOP, RIB])):
        solids = []
        for part in (bottom, top, *extra_parts):
            shape = transform_shape(part.shape, transform)
            solids.append(replace(part, shape=shape, bounds=bounds(shape)))
        checks = evaluate_board(board, config['checks'], solids)
        baseline = cases['baseline']['checks'] if cases else checks
        cases[name] = {'pcb': pcb_source, 'shell': enclosure_source(paths), 'modifiedDesignators': [],
                       'solidCount': len(solids), 'checks': checks,
                       'newlyBlockedChecks': [key for key, check in checks.items()
                                              if check['status'] == 'blocked' and baseline[key]['status'] == 'clear']}
    return {'project': config['project'], 'upstreamCommit': config['upstreamCommit'],
            'upstreamUrl': 'https://github.com/jankae/LibreVNA/tree/' + config['upstreamCommit'] + '/Hardware',
            'pcbComponentCount': len(board['components']), 'pcbRecordCounts': board['recordCounts'],
            'alignment': registration, 'addedEnclosureVolumeMm3': added_volume, 'cases': cases}


def verify(report):
    original = report['cases']['baseline']
    revised = report['cases']['shell-only']
    if original['pcb'] != revised['pcb'] or original['shell']['parts'] != revised['shell']['parts'][:-1]:
        raise ValueError('The PCB and both original shields must stay byte-identical')
    if len(original['checks']) != 6 or any(check['status'] != 'clear' for check in original['checks'].values()):
        raise ValueError('Expected all six baseline ports to pass')
    if revised['newlyBlockedChecks'] != ['usb']:
        raise ValueError('Expected the USB-C connector to be the only regression')
    usb = revised['checks']['usb']
    if (usb['designator'] != 'J4' or usb['entryCollisions'] or not usb['seatedCollisions']
            or [hit['solid'] for hit in usb['pathCollisions']] != [RIB.stem]):
        raise ValueError('Expected the new rib to block J4 as it seats')
    if any(check != original['checks'][key] for key, check in revised['checks'].items() if key != 'usb'):
        raise ValueError('Control interface results must stay unchanged')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument('--out', type=Path, help='Replay and save HTML and JSON reports')
    operation.add_argument('--generate-rib', type=Path, metavar='STEP', help='Export the added test rib in CAD coordinates')
    args = parser.parse_args()
    try:
        if args.generate_rib:
            config = load_json(DEMO / 'case.json')
            write_step(args.generate_rib, [make_box(Box.from_json(config['addedRibCadMm']))], gp_Trsf())
            return
        report = replay()
        verify(report)
        args.out.mkdir(parents=True, exist_ok=True)
        write_json(args.out / 'report.json', report)
        (args.out / 'report.html').write_text(render_report(report), encoding='utf-8')
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        parser.exit(2, f'LibreVNA clearance failed: {error}\n')
    print(f'LibreVNA: all 6 baseline ports pass; only J4 (USB-C) regresses. Report: {args.out / "report.html"}')


if __name__ == '__main__':
    main()
