"""Read connector placement and assembly datums from a KiCad PCB without KiCad."""

import json
import re
from collections import Counter
from decimal import Decimal
from math import cos, radians, sin

from clearance_probe import MM_PER_MIL


TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+')
BOARD_GEOMETRY = {'gr_line', 'gr_rect', 'gr_arc'}
FOOTPRINTS = {'footprint', 'module'}


def read_items(tokens):
    result = []
    for token in tokens:
        if token == ')':
            return result
        result.append(read_items(tokens) if token == '(' else token)
    raise ValueError('Unexpected end of KiCad expression')


def skip_items(tokens):
    depth = 1
    for token in tokens:
        depth += (token == '(') - (token == ')')
        if depth == 0:
            return
    raise ValueError('Unexpected end of KiCad expression')


def direct_children(items, kind):
    return (item[1:] for item in items if isinstance(item, list) and item and item[0] == kind)


def child(items, kind, default=None):
    return next(direct_children(items, kind), default)


def unquote(value):
    return json.loads(value) if value.startswith('"') else value


def geometry_point(footprint_x, footprint_y, rotation_deg, local):
    x, y = map(float, local[:2])
    rotation = radians(rotation_deg)
    return (round(float(footprint_x) + x * cos(rotation) + y * sin(rotation), 8),
            round(-float(footprint_y) + x * sin(rotation) - y * cos(rotation), 8))


def read_board(path):
    tokens = (match[0] for match in TOKEN.finditer(path.read_text(encoding='utf-8-sig')))
    if (next(tokens, None), next(tokens, None)) != ('(', 'kicad_pcb'):
        raise ValueError(f'Expected a KiCad PCB: {path}')
    components, drills, outline, models = [], {}, [], []
    counts = Counter()
    for token in tokens:
        if token == ')':
            return {'pcbId': path.stem, 'components': components, 'recordCounts': {
                'vias': counts['via'], 'tracks': counts['segment'] + counts['arc'],
            }, 'drills': drills, 'outline': outline, 'models': models}
        if token != '(':
            raise ValueError(f'Expected a top-level KiCad expression: {path}')
        kind = next(tokens, None)
        counts[kind] += 1
        if kind not in FOOTPRINTS | BOARD_GEOMETRY:
            skip_items(tokens)
            continue
        items = read_items(tokens)
        if kind in BOARD_GEOMETRY:
            if unquote(child(items, 'layer', [''])[0]) == 'Edge.Cuts':
                segment = {key: (float(point[0]), -float(point[1])) for key in ('start', 'mid', 'end')
                           if (point := child(items, key)) is not None}
                if kind == 'gr_rect':
                    (x0, y0), (x1, y1) = segment['start'], segment['end']
                    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
                    outline.extend(dict(start=a, end=b) for a, b in zip(corners, corners[1:]))
                else:
                    outline.append(segment)
            continue

        reference = next((prop[1] for prop in direct_children(items, 'property') if unquote(prop[0]) == 'Reference'), None)
        if reference is None:
            reference = next((prop[1] for prop in direct_children(items, 'fp_text') if prop[0] == 'reference'), None)
        if reference is None:
            continue
        designator = unquote(reference)
        x, y, *angles = child(items, 'at')
        rotation = Decimal(angles[0]) if angles else Decimal(0)
        side = 1 if unquote(child(items, 'layer')[0]) == 'F.Cu' else 2
        identity = child(items, 'uuid', child(items, 'tstamp', [designator]))
        components.append({'pcbId': path.stem, 'primitiveId': unquote(identity[0]), 'designator': designator,
                           'xMil': Decimal(x) / MM_PER_MIL, 'yMil': -Decimal(y) / MM_PER_MIL,
                           'rotationDeg': rotation, 'layer': side, 'footprint': unquote(items[0])})
        for model in direct_children(items, 'model'):
            defaults = {'offset': (0, 0, 0), 'scale': (1, 1, 1), 'rotate': (0, 0, 0)}
            vectors = {key: tuple(map(float, child(child(model, key, []), 'xyz', fallback)))
                       for key, fallback in defaults.items()}
            model_name = unquote(model[0]).replace('\\', '/').rsplit('/', 1)[-1]
            models.append({'designator': designator, 'file': model_name, **vectors})
        circle_holes = []
        if side == 1:
            for pad in direct_children(items, 'pad'):
                drill = child(pad, 'drill')
                if drill and len(drill) == 1 and isinstance(drill[0], str):
                    location = geometry_point(x, y, float(rotation), child(pad, 'at'))
                    circle_holes.append({'centerMm': location, 'diameterMm': float(drill[0])})
        if circle_holes:
            drills.setdefault(designator, []).extend(circle_holes)
    raise ValueError(f'Unclosed KiCad board: {path}')
