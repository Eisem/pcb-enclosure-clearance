"""Build a standalone test extension using the standard library only."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'extension' / 'probe'
# (module (func (export "add") (param i32 i32) (result i32)
#   local.get 0 local.get 1 i32.add))
ADD = bytes.fromhex('0061736d01000000 01070160027f7f017f 03020100 '
                    '070701036164640000 0a09010700200020016a0b')


def build(path):
    config = dict(name='clearance-runtime-probe', displayName='装得上 · 离线与 CLI 自检',
                  uuid='a83fb045bb6c4ce69b9f659fd2a18f83', version='0.3.0',
                  publisher='Eisem', categories='Other', engines={'eda':'^4.1.128'},
                  description='只读 PCB 查询和 WASM 自检，不含 STEP 引擎。', keywords=['WASM','CLI'],
                  entry='./dist/index', dependentExtensions={},
                  activationEvents={'onStartupFinished': True},
                  headerMenus={'pcb':[{'id':'clearanceProbe','title':'装得上自检',
                    'menuItems':[{'id':'runtimeTest','title':'运行环境','registerFn':'runtimeTest'}]}]})
    api = (SOURCE / 'api.js').read_text(encoding='utf8')
    entry = 'var edaEsbuildExportName = (() => {\n' + api + '\nactivate();return {activate,runtimeTest};})();'
    frame = (SOURCE / 'frame.html').read_text(encoding='utf8')
    frame = frame.replace('__WASM_PROBE__', api.split('async function capabilities')[0])
    with ZipFile(path, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('extension.json', json.dumps(config, ensure_ascii=False))
        archive.writestr('dist/index.js', entry)
        archive.writestr('iframe/index.html', frame)
        archive.writestr('assets/add.wasm', ADD)


if __name__ == '__main__':
    target = ROOT / 'artifacts/plugin/clearance-probe.eext'
    target.parent.mkdir(parents=True, exist_ok=True)
    build(target)
    print(target)
