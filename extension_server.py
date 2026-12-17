"""Build a locally paired .eext package and run the loopback STEP service."""

import argparse
import json
import secrets
import zipfile
from http.server import ThreadingHTTPServer

from viewer import Handler, ROOT


def package(output, key):
    def read(path):
        return (ROOT / path).read_text(encoding='utf8')

    manifest = read('extension/extension.json')
    host = read('extension/host.js')
    menu = read('extension/menu.js')
    functions = [item['registerFn'] for item in json.loads(manifest)['headerMenus']['pcb'][0]['menuItems']]
    entry = ('var edaEsbuildExportName = (() => {\n' + host + '\n' + menu +
             '\nreturn {activate(){},' + ','.join(functions) + '};\n})();')
    script = '\n'.join([host, read('extension/frame.js'), read('extension/service.js').replace('__PAIRING_KEY__', key),
                        read('viewer/view.js').replace('export function viewport', 'function viewport'),
                        read('viewer/app.js').replace("import {viewport} from './view.js'", '')])
    html = read('viewer/index.html').replace('<link rel="stylesheet" href="/style.css">',
                                             '<style>' + read('viewer/style.css') + '</style>')
    html = html.replace('<script type="module" src="/app.js"></script>',
                        '<script>;(function(){\n' + script + '\n})();</script>')
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('extension.json', manifest)
        archive.writestr('dist/index.js', entry)
        archive.writestr('iframe/index.html', html)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-only', action='store_true')
    args = parser.parse_args()
    folder = ROOT / 'artifacts' / 'plugin'
    folder.mkdir(parents=True, exist_ok=True)
    pairing = folder / '.pairing'
    if not pairing.exists():
        pairing.write_text(secrets.token_hex(32), encoding='ascii')
    key = pairing.read_text(encoding='ascii').strip()
    if len(key) != 64 or any(ch not in '0123456789abcdef' for ch in key):
        raise ValueError('Invalid pairing key')
    version = json.loads((ROOT / 'extension/extension.json').read_text(encoding='utf8'))['version']
    output = folder / f'clearance-v{version}.eext'
    package(output, key)
    print(output, flush=True)
    if args.build_only:
        return
    with ThreadingHTTPServer(('127.0.0.1', 8777), Handler) as server:
        server.extension_key = key
        print('Extension service: http://127.0.0.1:8777', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
