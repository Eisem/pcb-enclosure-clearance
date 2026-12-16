import pytest


pytest.importorskip('OCP', reason='Install requirements-step.txt for STEP geometry tests')

from OCP.gp import gp_Pnt

from clearance_probe import Box, ROOT, load_json, load_snapshot
from step_clearance import DEMO, compare, evaluate_board, verify_demo
from step_geometry import ShellSolid, alignment, bounds, collisions, common, make_box, read_shell, volume


@pytest.fixture(scope='module')
def reports():
    return compare(ROOT / 'side-demo' / 'before.json', ROOT / 'side-demo' / 'blocked.json',
                   DEMO / 'housing-v1.step', DEMO / 'housing-v2.step',
                   DEMO / 'alignment.json', DEMO / 'rules.json')


def test_pcb_only_and_shell_only_regressions(reports):
    verify_demo(reports)
    cases = reports['cases']
    baseline = cases['baseline']['checks']
    pcb_only = cases['pcb-only']['checks']
    shell_only = cases['shell-only']['checks']
    assert reports['pcbComponentCount'] == 51
    assert pcb_only['east-side']['positionMm'] == {'x': 71.12, 'y': 31.75}
    assert baseline['east-side']['positionMm'] == {'x': 71.12, 'y': 25.4}
    assert pcb_only['east-side']['pathCollisions'][0]['overlapVolumeMm3'] == pytest.approx(30)
    assert shell_only['south-side']['positionMm'] == baseline['south-side']['positionMm']
    assert shell_only['south-side']['pathCollisions'][0]['overlapVolumeMm3'] == pytest.approx(21.66)
    assert all(cases[name]['checks']['top-service'] == baseline['top-service'] for name in cases)
    assert pcb_only['south-side'] == baseline['south-side']
    assert shell_only['east-side'] == baseline['east-side']


def test_step_bore_clears_even_when_its_bounding_box_intersects(reports):
    cases = reports['cases']
    baseline = cases['baseline']['checks']['south-side']
    revised = cases['shell-only']['checks']['south-side']
    assert baseline['pathCandidateSolids'] == ['solid-15']
    assert baseline['status'] == 'clear'
    assert baseline['pathCollisions'] == []
    assert revised['pathCandidateSolids'] == ['solid-15', 'solid-16']
    assert [hit['solid'] for hit in revised['pathCollisions']] == ['solid-16']


def test_rigid_alignment_and_independent_datum():
    config = load_json(DEMO / 'alignment.json')
    transform, info = alignment(config)
    transformed = gp_Pnt(65, 49, -3).Transformed(transform)
    assert transformed.Coord() == pytest.approx((71, 25, 4))
    assert info['maxResidualMm'] == 0
    config['datumPairs'][3]['pcbMm'][2] += 0.1
    with pytest.raises(ValueError, match='exceeds'):
        alignment(config)


def test_shell_revision_adds_exactly_one_solid():
    transform, _ = alignment(load_json(DEMO / 'alignment.json'))
    before = read_shell(DEMO / 'housing-v1.step', transform)
    after = read_shell(DEMO / 'housing-v2.step', transform)
    assert (len(before), len(after)) == (15, 16)
    # Each unchanged solid occupies exactly the same volume in both revisions.
    for old, revised in zip(before, after):
        intersection_volume = volume(common(old.shape, revised.shape))
        assert intersection_volume == pytest.approx(volume(old.shape))
        assert intersection_volume == pytest.approx(volume(revised.shape))
    assert volume(after[-1].shape) == pytest.approx(54)


def test_surface_contact_has_no_intersection_volume():
    first = Box.from_json({'minMm': [0, 0, 0], 'maxMm': [1, 1, 1]})
    second = make_box(Box.from_json({'minMm': [1, 0, 0], 'maxMm': [2, 1, 1]}))
    assert collisions(first, [ShellSolid('touching', second, bounds(second))]) == ([], ['touching'])


def test_missing_connector_preserves_other_step_results(reports):
    board = load_snapshot(ROOT / 'side-demo' / 'before.json')
    board['components'] = [component for component in board['components'] if component['designator'] != 'J2']
    transform, _ = alignment(load_json(DEMO / 'alignment.json'))
    solids = read_shell(DEMO / 'housing-v1.step', transform)
    checks = evaluate_board(board, load_json(DEMO / 'rules.json')['checks'], solids)
    assert checks['east-side']['status'] == 'unknown'
    assert checks['east-side']['reason'] == 'missing-designator'
    for key in ('top-service', 'south-side'):
        assert checks[key] == reports['cases']['baseline']['checks'][key]
