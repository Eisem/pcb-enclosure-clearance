import pytest


pytest.importorskip('OCP', reason='Install requirements-step.txt for STEP geometry tests')

from open_benchmarks import replay
from step_report import render_report


def test_key_ripper_bottom_connector_hits_unmodified_case_after_move():
    report = replay('key-ripper')
    assert report['pcbComponentCount'] == 218
    assert report['alignment']['datumCount'] == 4
    assert report['alignment']['maxResidualMm'] < 0.001
    before, after = (report['cases'][name] for name in ('baseline', 'pcb-only'))
    assert before['shell'] == after['shell']
    assert before['pcb'] == after['pcb']
    assert before['solidCount'] == 5
    assert after['newlyBlockedChecks'] == ['usb']
    old = before['checks']['usb']
    new = after['checks']['usb']
    assert new['designator'] == 'U2'
    assert new['positionMm']['x'] - old['positionMm']['x'] == pytest.approx(3)
    assert new['positionMm']['y'] == pytest.approx(old['positionMm']['y'])
    hit, = new['pathCollisions']
    assert hit['solid'] == 'keyboard'
    assert hit['overlapVolumeMm3'] == pytest.approx(3.815, abs=0.01)
    assert new['entryCollisions'] == []


def test_freya_uses_upstream_step_placement_and_resolves_after_service_move():
    report = replay('freya-terra')
    assert report['pcbComponentCount'] == 23
    assert report['alignment']['translationMm'] == pytest.approx([62.5, -107.5, 0])
    assert report['alignment']['rotationCadToPcb'] == [[0, 0, 1], [-1, 0, 0], [0, -1, 0]]
    assert report['alignment']['holderCenterErrorMm'] < 0.001
    assert len(report['alignment']['standaloneEndCapVolumesMm3']) == 2
    closed, opened, service = (report['cases'][name] for name in ('baseline', 'opened', 'service'))
    assert closed['solidCount'] == 9 and opened['solidCount'] == service['solidCount'] == 5
    assert closed['pcb'] == opened['pcb'] == service['pcb']
    assert closed['shell'] == opened['shell'] == service['shell']
    assert {hit['solid'] for hit in closed['checks']['grove']['pathCollisions']} == {
        'EndCap_Top', 'Mesh_Top', 'Center', 'CableProtector',
    }
    assert [hit['solid'] for hit in opened['checks']['grove']['pathCollisions']] == ['Center']
    assert service['newlyClearChecks'] == ['grove']
    assert service['boardPoseOffsetMm'] == [15, 0, 0]
    assert 'J1 恢复通过' in render_report(report)
