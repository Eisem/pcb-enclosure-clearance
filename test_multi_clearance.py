import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from clearance_probe import evaluate_snapshot, load_json, load_snapshot
from multi_clearance import compare_revisions, evaluate_rules
from pcb_snapshot import pcb_snapshot


ROOT = Path(__file__).resolve().parent
DEMO = ROOT / 'side-demo'


@pytest.mark.parametrize('axis', ['+X', '-X', '+Y', '-Y', '+Z', '-Z'])
def test_six_cardinal_directions_detect_transit_only_intersection(axis):
    moving = {
        'pcbId': 'pcb', 'primitiveId': 'port', 'designator': 'J4', 'xMil': 0, 'yMil': 0,
        'layer': 1, 'rotationDeg': 0,
    }
    minimum, maximum = [-1, -1, -1], [1, 1, 1]
    coordinate = 'XYZ'.index(axis[1])
    minimum[coordinate], maximum[coordinate] = (4, 5) if axis[0] == '+' else (-5, -4)
    fixture = {
        'designator': 'J4', 'withdrawalDirection': axis, 'withdrawalMm': 10,
        'plugAtSeatMm': {'minMm': [-1, -1, -1], 'maxMm': [1, 1, 1]},
        'obstacles': [{'id': 'mid-path', 'minMm': minimum, 'maxMm': maximum}],
    }
    result = evaluate_snapshot(moving, fixture)
    assert result['status'] == 'blocked'
    assert result['blockedOnlyInTransit'] is True
    assert result['pathCollisions'] == [{'obstacle': 'mid-path', 'minMm': minimum, 'maxMm': maximum}]


def test_second_board_isolates_a_real_cli_change_to_j2():
    values = {stage: load_snapshot(DEMO / f'{stage}.json') for stage in ('before', 'blocked', 'repaired')}
    report = compare_revisions(values, load_json(DEMO / 'fixture.json'))
    assert report['componentCount'] == 51
    assert report['obstacleCount'] == 14
    assert report['modifiedDesignators'] == report['repairModifiedDesignators'] == ['J2']
    assert report['newlyBlockedChecks'] == report['resolvedChecks'] == ['east-side']
    assert report['cases']['blocked']['east-side']['pathCollisions'] == [
        {'obstacle': 'side-rib', 'minMm': [79, 30, 2], 'maxMm': [81, 33.75, 6]},
    ]
    for rule_id in ('top-service', 'south-side'):
        assert report['cases']['before'][rule_id] == report['cases']['blocked'][rule_id]
        assert report['cases']['blocked'][rule_id]['status'] == 'clear'


def test_missing_or_ambiguous_port_only_blocks_its_own_verdict():
    fixture = load_json(DEMO / 'fixture.json')
    baseline = load_snapshot(DEMO / 'before.json')
    missing = deepcopy(baseline)
    missing['components'] = [p for p in missing['components'] if p['designator'] != 'J2']
    assert evaluate_rules(missing, fixture)['east-side']['missingFields'] == ['EDA.J2']
    ambiguous = deepcopy(baseline)
    ambiguous['components'].extend(p for p in missing['components'] if p['designator'] == 'J1')
    result = evaluate_rules(ambiguous, fixture)
    assert result['top-service']['reason'] == 'duplicate-designator'
    assert result['east-side']['status'] == result['south-side']['status'] == 'clear'


def test_exported_second_board_source_matches_cli_components():
    snapshot = load_snapshot(DEMO / 'repaired.json')
    source = json.loads((DEMO / 'source.json').read_text(encoding='utf-8'))
    parsed = [pcb_snapshot(path)['value'] for path in (DEMO / source['project'] / 'pcb').glob('*.epcb2')]
    saved = next(board for board in parsed if board['pcbId'] == snapshot['pcbId'])
    fields = ('primitiveId', 'designator', 'xMil', 'yMil', 'rotationDeg', 'layer')
    assert {tuple(row[key] for key in fields) for row in saved['components']} == {
        tuple(row[key] for key in fields) for row in snapshot['components']
    }


def test_multi_cli_replays_a_saved_case_without_eda(tmp_path):
    subprocess.run([sys.executable, '-B', str(ROOT / 'multi_clearance.py'), 'replay', '--verify-demo',
                    '--out', str(tmp_path)], cwd=tmp_path, capture_output=True, check=True, timeout=15)
    report = json.loads((tmp_path / 'report.json').read_text(encoding='utf-8'))
    assert report['newlyBlockedChecks'] == ['east-side']
    page = (tmp_path / 'report.html').read_text(encoding='utf-8')
    assert all(label in page for label in ('J1', 'J2', 'J3', '+X', '-Y', '+Z', '修复通过 J2'))


def test_independent_public_board_replays_without_eda(tmp_path):
    subprocess.run([sys.executable, '-B', str(ROOT / 'multi_clearance.py'), 'reference', '--out', str(tmp_path)],
                   cwd=tmp_path, capture_output=True, check=True, timeout=15)
    report = json.loads((tmp_path / 'report.json').read_text(encoding='utf-8'))
    assert (report['componentCount'], report['boardRecordCounts']['VIA']) == (1066, 4542)
    assert (report['obstacleCount'], report['revisedObstacleCount']) == (18, 19)
    assert report['source']['schematicPageCount'] == 36
    assert report['modifiedDesignators'] == []
    assert report['newlyBlockedChecks'] == report['resolvedChecks'] == ['usb-lower']
    assert len(report['cases']['before']) == 5
    for rule, case in report['cases']['blocked'].items():
        assert case['status'] == ('blocked' if rule == 'usb-lower' else 'clear')
    assert report['cases']['blocked']['usb-lower']['blockedOnlyInTransit'] is True
