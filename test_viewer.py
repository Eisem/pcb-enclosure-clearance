import json

import pytest

from viewer import ROOT, example, import_project, load_json, upload


def check_mesh(data, hit=None):
    points, indices = data['points'], data['indices']
    assert indices and len(indices) % 3 == len(points) % 3 == 0
    assert 0 <= min(indices) <= max(indices) < len(points) // 3
    if hit:
        for i in range(3):
            assert min(points[i::3]) >= hit['minMm'][i] - 1e-5
            assert max(points[i::3]) <= hit['maxMm'][i] + 1e-5


@pytest.mark.parametrize('scene,case', [
    ('libre/original', 'baseline'), ('libre/rib', 'shell-only'),
    ('key-ripper/original', 'baseline'), ('key-ripper/moved', 'pcb-only'),
    ('freya-terra/closed', 'baseline'), ('freya-terra/opened', 'opened'),
    ('freya-terra/service', 'service')])
def test_public_viewer(scene, case):
    project = example(scene)
    folder = ROOT / 'public-step-demo' if scene.startswith('libre/') else ROOT / 'open-benchmarks' / scene.split('/')[0]
    expected = json.loads((folder / 'report.json').read_text(encoding='utf8'))['cases'][case]
    preview = project.preview()
    assert len(preview['shell']) == expected['solidCount']
    for shell in preview['shell']:
        check_mesh(shell)
    for rule in project.rules:
        result = project.check(rule)
        original = expected['checks'][rule['id']]
        assert result['check']['status'] == original['status']
        hits = {h['solid']: h for h in original['pathCollisions']}
        assert {h['name'] for h in result['hits']} == set(hits)
        for item in result['hits']:
            check_mesh(item, hits[item['name']])
        for hit in result['check']['pathCollisions']:
            assert hit['overlapVolumeMm3'] == pytest.approx(hits[hit['solid']]['overlapVolumeMm3'], abs=1e-5)


def test_custom_easyeda():
    import base64
    demo = ROOT / 'step-demo'
    options = dict(load_json(demo / 'alignment.json'), mode='datums')
    rule = load_json(demo / 'rules.json')['checks'][1]
    for state, expected in [('before', 'clear'), ('blocked', 'blocked')]:
        paths = [ROOT / 'side-demo' / (state + '.json'), demo / 'housing-v1.step']
        files = [dict(name=p.name, data=base64.b64encode(p.read_bytes()).decode()) for p in paths]
        project = upload(dict(files=files, options=options))
        assert project.check(rule)['check']['status'] == expected
    with pytest.raises(ValueError):
        project.check(dict(rule, designator='unknown'))
    with pytest.raises(ValueError):
        upload(dict(files=files, options=dict(options, datumPairs=options['datumPairs'][:2])))


def test_linked_import():
    folder = ROOT / 'open-benchmarks' / 'freya-terra'
    pcb, shell = folder / 'upstream/Freya-sensor.kicad_pcb', folder / 'upstream/Enclosure.step'
    project = import_project(pcb, [shell], dict(mode='linked', ref='J1', filename=shell.name))
    assert len(project.check(load_json(folder / 'case.json')['checks'][0])['check']['pathCollisions']) == 4


def test_rule_import_and_single_snapshot():
    demo = ROOT / 'step-demo'
    rule = load_json(demo / 'rules.json')['checks'][0]
    project = import_project(ROOT / 'before.json', [demo / 'housing-v1.step'],
                             dict(mode='shared', rules=[rule]))
    assert project.preview()['components'][0]['ref'] == 'J1'
    assert project.rules == [rule]
    with pytest.raises(ValueError):
        import_project(ROOT / 'before.json', [demo / 'housing-v1.step'],
                       dict(mode='shared', rules=[dict(rule, rotationDeg=90)]))


@pytest.mark.parametrize('scene', ['libre/rib', 'key-ripper/original'])
def test_manual_registration_matches_preset(scene):
    preset = example(scene)
    if scene.startswith('libre'):
        folder = ROOT / 'public-step-demo'
        pcb = folder / 'upstream/VNA.brd'
        shells = [folder / 'upstream/TopShield.step', folder / 'upstream/BottomShield.step',
                  folder / 'UsbPortRib.step']
    else:
        folder = ROOT / 'open-benchmarks/key-ripper/upstream'
        pcb = folder / 'key-ripper.kicad_pcb'
        shells = [folder / 'keyboard.step', folder / 'case_feet.step']
    rows = preset.registration['rotationCadToPcb']
    shift = preset.registration['translationMm']
    pairs = []
    for cad in [(0, 0, 0), (20, 0, 0), (0, 20, 0)]:
        target = [sum(a*b for a, b in zip(row, cad)) + offset for row, offset in zip(rows, shift)]
        pairs.append(dict(cadMm=cad, pcbMm=target))
    actual = import_project(pcb, shells, dict(mode='datums', datumPairs=pairs,
                                             toleranceMm=.02, rules=preset.rules))
    for rule in actual.rules:
        assert actual.check(rule)['check']['status'] == preset.check(rule)['check']['status']
