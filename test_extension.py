import json
from io import BytesIO
import shutil
import subprocess
import zipfile
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace

import pytest

from eda_selected import offline_scene
from extension_server import Handler, ROOT, package


def test_desktop_chunked_upload():
    handler = Handler.__new__(Handler)
    handler.server = SimpleNamespace(extension_key='paired')
    handler.path = '/extension/load'
    handler.headers = {'Transfer-Encoding': 'chunked'}
    handler.rfile = BytesIO(b'2\r\n{"\r\n5\r\na":1}\r\n0\r\n\r\n')
    assert handler.read_payload() == {'a': 1}
    for body in (b'6000001\r\n', b'4\r\n{}', b'-1\r\n', b'2\r\n{}\r\n'):
        handler.rfile = BytesIO(body)
        with pytest.raises(ValueError):
            handler.read_payload()
    handler.headers['Content-Length'] = '2'
    with pytest.raises(ValueError):
        handler.read_payload()


@pytest.mark.skipif(not shutil.which('node'), reason='Requires Node.js')
def test_replay_rechecks_selection():
    subprocess.run(['node', str(ROOT / 'extension/replay.test.cjs')], check=True)


def test_extension_package(tmp_path):
    path = tmp_path / 'test.eext'
    package(path, 'a' * 64)
    with zipfile.ZipFile(path) as z:
        config = json.loads(z.read('extension.json'))
        entry = z.read('dist/index.js').decode()
        page = z.read('iframe/index.html').decode()
    for action in config['headerMenus']['pcb'][0]['menuItems']:
        assert 'function ' + action['registerFn'] + '(' in entry
    assert 'edaEsbuildExportName' in entry
    assert 'a' * 64 in page and '__PAIRING_KEY__' not in page
    assert 'function viewport(' in page and 'import {viewport}' not in page
    assert 'src="/app.js"' not in page
    assert 'getAllSelectedPrimitives_PrimitiveId' in page


def test_offline_rib():
    pcb = ROOT / 'side-demo/before.json'
    selected = json.loads(pcb.read_text())['value']['components'][1]
    demo = ROOT / 'step-demo'
    args = [demo / 'alignment.json', demo / 'rules.json', selected]
    shells = [demo / 'housing-v1.step']
    base = offline_scene(pcb, shells, *args)
    assert base['result']['check']['status'] == 'clear'
    shells.append(demo / 'j2-rib.step')
    result = offline_scene(pcb, shells, *args)['result']
    assert result['check']['blockedOnlyInTransit']
    assert result['check']['pathCollisions'][0]['overlapVolumeMm3'] == pytest.approx(13.6)
    assert result['hits'][0]['indices']
    with pytest.raises(ValueError):
        offline_scene(pcb, shells, *args[:2], dict(selected, xMil=2750))


def test_pairing_boundary():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.extension_key = 'a' * 64
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def status(path, key):
                client = HTTPConnection(*server.server_address, timeout=5)
                client.request('POST', path, '{}', {'Content-Type':'application/json',
                                                   'Origin':'https://client', 'X-Clearance-Key':key})
                response = client.getresponse()
                response.read()
                client.close()
                return response.status
            assert status('/extension/check', 'wrong') == 403
            assert status('/check', server.extension_key) == 403
            assert status('/extension/check', server.extension_key) == 400  # authenticated, missing project
            server.extension_key = None
            assert status('/extension/check', 'a' * 64) == 403
        finally:
            server.shutdown()
            thread.join()
