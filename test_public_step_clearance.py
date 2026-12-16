import pytest


pytest.importorskip('OCP', reason='Install requirements-step.txt for STEP geometry tests')

from clearance_probe import load_json
from eagle_snapshot import read_eagle
from public_step_clearance import BOARD, BOTTOM, DEMO, TOP, register, replay, single_solid, verify
from step_report import render_report


def test_public_librevna_shell_change_only_blocks_usb_c():
    report = replay()
    verify(report)
    assert report['pcbComponentCount'] == 590
    assert report['pcbRecordCounts'] == {'vias': 2853, 'tracks': 4717}
    alignment = report['alignment']
    assert alignment['fitDatumCount'] == 3
    assert alignment['datumCount'] == 42
    assert alignment['translationMm'] == pytest.approx((0, 0, -1.569))
    assert alignment['maxResidualMm'] == pytest.approx(0.1)
    assert [item['part'] for item in alignment['observations'] if item['residualMm'] > 0.01] == ['top', 'bottom']

    cases = report['cases']
    baseline = cases['baseline']
    revised = cases['shell-only']
    assert (baseline['solidCount'], revised['solidCount']) == (2, 3)
    assert revised['checks']['usb']['positionMm'] == baseline['checks']['usb']['positionMm'] == {'x': 64, 'y': 88.1}
    assert len(revised['checks']['usb']['pathCollisions']) == 1
    hit = revised['checks']['usb']['pathCollisions'][0]
    assert hit['overlapVolumeMm3'] == pytest.approx(1.257)
    assert hit['minMm'] == pytest.approx((63, 94, 2.331))
    assert hit['maxMm'] == pytest.approx((65, 95.5, 2.75))
    assert report['addedEnclosureVolumeMm3'] == pytest.approx(2.607)
    assert '<span class="blocked">插到底 <b>受阻</b>' in render_report(report)


def test_public_librevna_rejects_out_of_tolerance_hole():
    config = load_json(DEMO / 'case.json')['alignment']
    config['toleranceMm'] = 0.05
    board = read_eagle(BOARD, float(config['boardMountDrillMm']))
    with pytest.raises(ValueError, match=r'within 0\.05 mm'):
        register(board, single_solid(TOP), single_solid(BOTTOM), config)
