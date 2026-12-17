import json
import shutil
import subprocess
import zipfile

import pytest

from build_probe import ROOT, SOURCE, build


def test_standalone_package(tmp_path):
    path = tmp_path / 'test.eext'
    build(path)
    with zipfile.ZipFile(path) as package:
        assert set(package.namelist()) == {'extension.json', 'assets/add.wasm',
                                           'iframe/index.html', 'dist/index.js'}
        manifest = json.loads(package.read('extension.json'))
        assert manifest['uuid'] != json.loads((ROOT / 'extension/extension.json').read_text(
            encoding='utf8'))['uuid']
        for name in package.namelist():
            contents = package.read(name)
            assert not any(token in contents for token in (
                b'__WASM_PROBE__', b'sys_ClientUrl', b'127.0.0.1', b'X-Clearance-Key'))


@pytest.mark.skipif(not shutil.which('node'), reason='Requires Node.js')
def test_installed_api_contract(tmp_path):
    path = tmp_path / 'test.eext'
    build(path)
    with zipfile.ZipFile(path) as package:
        package.extractall(tmp_path)
    subprocess.run(['node', str(SOURCE / 'contract.cjs')], cwd=tmp_path, check=True)


def test_step_wasm(tmp_path):
    from build_step import OCCT, TARGET, main
    if not OCCT.exists() or not shutil.which('node'):
        pytest.skip('Install replicad-opencascadejs@1.2.1 and Node 22+ to run the WASM suite')
    main()
    with zipfile.ZipFile(TARGET) as package:
        manifest = json.loads(package.read('extension.json'))
        page = package.read('iframe/index.html')
        assert b'__PAIRING_KEY__' not in page and b'127.0.0.1' not in page
        assert b'sys_ClientUrl' not in page and b'new Worker' in page
        assert {item['registerFn'] for item in manifest['headerMenus']['pcb'][0]['menuItems']} == {
            'inspectConnector', 'focusConnector', 'showSelection', 'runtimeTest'}
        package.extractall(tmp_path)
    subprocess.run(['node', str(SOURCE / 'step.test.cjs')], cwd=tmp_path, check=True, timeout=90)
