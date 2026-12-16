import json
import subprocess
import sys
from pathlib import Path

import pytest

from clearance_probe import Box, compare_snapshots, load_json, load_snapshot


ROOT = Path(__file__).resolve().parent


def test_saved_eda_snapshots_replay_offline(tmp_path):
    output = tmp_path / 'verification.json'
    result = subprocess.run(
        [sys.executable, '-B', str(ROOT / 'clearance_probe.py'), '--output', str(output)],
        cwd=tmp_path, capture_output=True, text=True, check=True, timeout=10,
    )
    report = json.loads(output.read_text(encoding='utf-8'))
    assert json.loads(result.stdout) == report
    assert report['designator'] == 'J1'
    assert report['regression'] is True
    assert report['before'] == {
        'positionMm': {'x': 12.7, 'y': 20.32},
        'status': 'clear',
        'entryCollisions': [],
        'seatedCollisions': [],
        'pathCollisions': [],
        'blockedOnlyInTransit': False,
    }
    assert report['after'] == {
        'positionMm': {'x': 22.86, 'y': 16.51},
        'status': 'blocked',
        'entryCollisions': [],
        'seatedCollisions': [],
        'pathCollisions': [{'obstacle': 'virtual-rib', 'minMm': [21, 15, 9], 'maxMm': [25, 18.51, 10]}],
        'blockedOnlyInTransit': True,
    }


def test_removing_rib_clears_the_moved_connector():
    fixture = load_json(ROOT / 'clearance-fixture.json')
    fixture['obstacles'] = []
    report = compare_snapshots(load_snapshot(ROOT / 'before.json'), load_snapshot(ROOT / 'after.json'), fixture)
    assert report['after']['status'] == 'clear'
    assert report['regression'] is False


def test_touching_faces_do_not_overlap():
    first = Box.from_json({'minMm': [0, 0, 0], 'maxMm': [2, 2, 2]})
    touching = Box.from_json({'minMm': [2, 0, 0], 'maxMm': [4, 2, 2]})
    assert first.intersection(touching) is None


def test_mismatched_component_is_rejected():
    before = load_snapshot(ROOT / 'before.json')
    after = load_snapshot(ROOT / 'after.json')
    after['primitiveId'] = 'different-component'
    with pytest.raises(ValueError, match='same PCB and connector'):
        compare_snapshots(before, after, load_json(ROOT / 'clearance-fixture.json'))


def test_missing_position_cannot_be_reported_clear():
    before = load_snapshot(ROOT / 'before.json')
    after = load_snapshot(ROOT / 'after.json')
    del after['yMil']
    report = compare_snapshots(before, after, load_json(ROOT / 'clearance-fixture.json'))
    assert report['before']['status'] == 'clear'
    assert report['after'] == {'status': 'unknown', 'missingFields': ['EDA.yMil']}
    assert report['regression'] is False


def test_offline_workflow_replays_all_four_cases(tmp_path):
    command = [sys.executable, '-B', str(ROOT / 'run_clearance.py'), 'replay', '--out', str(tmp_path)]
    subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=True, timeout=10)
    result = json.loads((tmp_path / 'report.json').read_text(encoding='utf-8'))
    assert result['execution'] == 'offline'
    assert {name: case['status'] for name, case in result['cases'].items()} == {
        'before': 'clear', 'blocked': 'blocked', 'repaired': 'clear', 'missing': 'unknown',
    }
    assert result['cases']['blocked']['blockedOnlyInTransit'] is True
    assert result['cases']['repaired']['positionMm'] == result['cases']['before']['positionMm']
    assert result['cases']['missing']['missingFields'] == ['EDA.yMil']
    html = (tmp_path / 'report.html').read_text(encoding='utf-8')
    for label in ('移动前', '移动后', '修复后', '资料缺失', 'virtual-rib'):
        assert label in html
    assert '<script' not in html
