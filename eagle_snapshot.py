"""Read placed components and drilled mounting references from an EAGLE XML board."""

import re
from decimal import Decimal
from xml.etree.ElementTree import parse

from clearance_probe import MM_PER_MIL


ROTATION = re.compile(r'S?(M)?R([+-]?\d+(?:\.\d+)?)')


def read_eagle(path, mounting_drill_mm):
    board = parse(path).find('./drawing/board')
    if board is None:
        raise ValueError(f'Expected an EAGLE XML board: {path}')
    vias = board.findall('./signals/signal/via')
    holes = board.findall('./plain/hole')
    mounts = sorted({(float(hole.attrib['x']), float(hole.attrib['y'])) for hole in vias + holes
                     if abs(float(hole.attrib['drill']) - mounting_drill_mm) < 1e-6})
    components = []
    for element in board.findall('./elements/element'):
        attrs = element.attrib
        placement = ROTATION.fullmatch(attrs.get('rot', 'R0'))
        if placement is None:
            raise ValueError(f'Unsupported EAGLE rotation for {attrs["name"]}: {attrs["rot"]}')
        mirrored, rotation = placement.groups()
        components.append({'pcbId': path.stem, 'primitiveId': attrs['name'], 'designator': attrs['name'],
                           'xMil': Decimal(attrs['x']) / MM_PER_MIL, 'yMil': Decimal(attrs['y']) / MM_PER_MIL,
                           'rotationDeg': Decimal(rotation), 'layer': 2 if mirrored else 1})
    outline = [{'start': (float(w.get('x1')), float(w.get('y1'))),
                'end': (float(w.get('x2')), float(w.get('y2')))}
               for w in board.findall('./plain/wire') if w.get('layer') == '20']
    return {'pcbId': path.stem, 'components': components, 'mountingHolesMm': mounts, 'outline': outline,
            'recordCounts': {'vias': len(vias), 'tracks': len(board.findall('./signals/signal/wire'))}}
