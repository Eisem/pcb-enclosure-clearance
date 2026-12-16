"""Check a digital plug's vertical travel using saved EasyEDA PCB snapshots."""

import argparse
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MM_PER_MIL = Decimal('0.0254')
Point = tuple[Decimal, Decimal, Decimal]
SNAPSHOT_FIELDS = ('pcbId', 'primitiveId', 'designator', 'xMil', 'yMil', 'rotationDeg', 'layer')
FIXTURE_FIELDS = ('designator', 'withdrawalMm', 'obstacles')


def number(value):
    if type(value) not in (int, float, Decimal):
        raise ValueError(f'Expected a finite number, got {value!r}')
    decimal = Decimal(str(value))
    if not decimal.is_finite():
        raise ValueError(f'Expected a finite number, got {value!r}')
    return decimal


@dataclass(frozen=True)
class Box:
    minimum: Point
    maximum: Point

    @classmethod
    def from_json(cls, data):
        minimum = tuple(map(number, data['minMm']))
        maximum = tuple(map(number, data['maxMm']))
        if len(minimum) != 3 or len(maximum) != 3 or any(a >= b for a, b in zip(minimum, maximum)):
            raise ValueError('A box needs three positive dimensions')
        return cls(minimum, maximum)

    def translated(self, offset):
        return Box(tuple(a + b for a, b in zip(self.minimum, offset)),
                   tuple(a + b for a, b in zip(self.maximum, offset)))

    def intersection(self, other):
        minimum = tuple(map(max, self.minimum, other.minimum))
        maximum = tuple(map(min, self.maximum, other.maximum))
        if any(a >= b for a, b in zip(minimum, maximum)):
            return None
        return {'minMm': list(map(float, minimum)), 'maxMm': list(map(float, maximum))}


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'), parse_float=Decimal)


def load_snapshot(path):
    payload = load_json(path)
    if payload.get('ok') is not True or not isinstance(payload.get('value'), dict):
        raise ValueError(f'Snapshot does not contain successful EDA readback: {path}')
    return payload['value']


def travel_boxes(snapshot, plug, withdrawal_mm, direction='+Z'):
    directions = {'+X': (0, 1), '-X': (0, -1), '+Y': (1, 1), '-Y': (1, -1),
                  '+Z': (2, 1), '-Z': (2, -1)}
    if direction not in directions:
        raise ValueError(f'Unsupported withdrawal direction: {direction!r}')
    axis, sign = directions[direction]
    x = number(snapshot['xMil']) * MM_PER_MIL
    y = number(snapshot['yMil']) * MM_PER_MIL
    seated = plug.translated((x, y, Decimal(0)))
    offset = [Decimal(0)] * 3
    offset[axis] = sign * withdrawal_mm
    entry = seated.translated(offset)
    return {'positionMm': {'x': float(x), 'y': float(y)}, 'entry': entry,
            'seated': seated, 'sweep': Box(tuple(map(min, seated.minimum, entry.minimum)),
                                          tuple(map(max, seated.maximum, entry.maximum)))}


def fixture_geometry(fixture):
    plug_data = fixture.get('plugAtSeatMm', fixture.get('plugAtSeatMmRelativeToJ1'))
    if plug_data is None:
        raise KeyError('plugAtSeatMm')
    plug = Box.from_json(plug_data)
    withdrawal_mm = number(fixture['withdrawalMm'])
    if withdrawal_mm <= 0:
        raise ValueError('Withdrawal travel must be positive')
    obstacles = [(item['id'], Box.from_json(item)) for item in fixture['obstacles']]
    return plug, withdrawal_mm, obstacles


def evaluate_snapshot(snapshot, fixture):
    missing = [f'EDA.{key}' for key in SNAPSHOT_FIELDS if snapshot.get(key) is None or snapshot[key] == '']
    missing.extend(f'fixture.{key}' for key in FIXTURE_FIELDS if fixture.get(key) is None or fixture[key] == '')
    if missing:
        return {'status': 'unknown', 'missingFields': missing}

    if snapshot['designator'] != fixture['designator']:
        raise ValueError('Connector designator does not match the fixture')
    expected_rotation = fixture.get('rotationDeg', 0)
    if snapshot['layer'] != 1 or (number(snapshot['rotationDeg']) - number(expected_rotation)) % 360 != 0:
        return {'status': 'unknown', 'missingFields': [], 'reason': 'placement-orientation-mismatch'}

    try:
        plug, withdrawal_mm, obstacles = fixture_geometry(fixture)
    except KeyError as error:
        return {'status': 'unknown', 'missingFields': [f'fixture geometry.{error.args[0]}']}
    geometry = travel_boxes(snapshot, plug, withdrawal_mm, fixture.get('withdrawalDirection', '+Z'))

    def collisions(box):
        hits = []
        for obstacle_id, obstacle in obstacles:
            overlap = box.intersection(obstacle)
            if overlap is not None:
                hits.append({'obstacle': obstacle_id, **overlap})
        return hits

    entry_hits = collisions(geometry['entry'])
    seated_hits = collisions(geometry['seated'])
    path_hits = collisions(geometry['sweep'])
    return {
        'positionMm': geometry['positionMm'],
        'status': 'blocked' if path_hits else 'clear',
        'entryCollisions': entry_hits,
        'seatedCollisions': seated_hits,
        'pathCollisions': path_hits,
        'blockedOnlyInTransit': bool(path_hits and not entry_hits and not seated_hits),
    }


def compare_snapshots(before, after, fixture):
    if any(before.get(key) and after.get(key) and before[key] != after[key]
           for key in ('pcbId', 'primitiveId', 'designator')):
        raise ValueError('Snapshots must reference the same PCB and connector')
    before_result = evaluate_snapshot(before, fixture)
    after_result = evaluate_snapshot(after, fixture)
    return {
        'designator': fixture.get('designator'),
        'motion': 'Insert along -Z, withdraw along +Z',
        'before': before_result,
        'after': after_result,
        'regression': before_result['status'] == 'clear' and after_result['status'] == 'blocked',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path, default=ROOT / 'before.json')
    parser.add_argument('--after', type=Path, default=ROOT / 'after.json')
    parser.add_argument('--fixture', type=Path, default=ROOT / 'clearance-fixture.json')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        report = compare_snapshots(load_snapshot(args.before), load_snapshot(args.after), load_json(args.fixture))
        rendered = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
        if args.output:
            args.output.write_text(rendered, encoding='utf-8')
    except (OSError, TypeError, ValueError, KeyError, AttributeError) as error:
        parser.error(str(error))
    print(rendered, end='')


if __name__ == '__main__':
    main()
