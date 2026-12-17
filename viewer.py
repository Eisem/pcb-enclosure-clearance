"""Local-only, single-workspace 3D connector clearance viewer."""

import argparse
import base64
import json
import secrets
import tempfile
import webbrowser
from dataclasses import dataclass, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Trsf

import public_step_clearance as libre
from clearance_probe import Box, MM_PER_MIL, ROOT, load_json, load_snapshot, number, travel_boxes
from eagle_snapshot import read_eagle
from kicad_snapshot import read_board
from open_benchmarks import BENCHMARKS, keyboard_geometry, model_transform, move_connector, translated_parts
from step_assembly import read_assembly
from step_clearance import evaluate_board
from step_geometry import alignment, read_shell


def mesh(shape):
    """Triangulate in the registered frame, including each face's local placement."""
    mesher = BRepMesh_IncrementalMesh(shape, 0.035, False, 0.24, False)
    if not mesher.IsDone():
        raise ValueError('STEP 网格生成失败')
    points, indices = [], []
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    while faces.More():
        face = TopoDS.Face(faces.Current())
        location = TopLoc_Location()
        data = BRep_Tool.Triangulation_s(face, location)
        if data is None:
            raise ValueError('STEP 存在无法显示的曲面')
        transform = location.Transformation()
        base = len(points) // 3 - 1
        for i in range(1, data.NbNodes() + 1):
            point = data.Node(i).Transformed(transform)
            points.extend(round(v, 7) for v in point.Coord())
        for i in range(1, data.NbTriangles() + 1):
            a, b, c = data.Triangle(i).Get()
            if face.Orientation() == TopAbs_REVERSED:
                b, c = c, b
            indices.extend((base + a, base + b, base + c))
        faces.Next()
    if not indices:
        raise ValueError('空网格')
    return {'points': points, 'indices': indices}


@dataclass
class Project:
    board: dict
    parts: list
    registration: dict
    rules: list

    def preview(self):
        components = []
        for item in self.board['components']:
            components.append(dict(ref=item['designator'], layer=item['layer'], angle=number(item['rotationDeg']),
                                   x=number(item['xMil']) * MM_PER_MIL, y=number(item['yMil']) * MM_PER_MIL,
                                   footprint=item.get('footprint', item.get('supplierId', ''))))
        if not components or not self.parts:
            raise ValueError('需要 PCB 位号和外壳实体')
        return dict(components=components, outline=self.board.get('outline', []),
                    shell=[dict(name=s.id, **mesh(s.shape)) for s in self.parts],
                    rules=self.rules, registration=self.registration)

    def check(self, rule):
        hits = []

        def capture(name, shapes):
            hits.extend(dict(name=name, **mesh(shape)) for shape in shapes)

        result = evaluate_board(self.board, [rule], self.parts, capture)[rule['id']]
        if result['status'] == 'unknown':
            raise ValueError('无法判定，请核对位号、坐标、层和角度 / ' + result['reason'])
        part = next(c for c in self.board['components'] if c['designator'] == rule['designator'])
        path = travel_boxes(part, Box.from_json(rule['plugAtSeatMm']), number(rule['withdrawalMm']),
                            rule['withdrawalDirection'])
        boxes = {key: [box.minimum, box.maximum] for key, box in path.items() if isinstance(box, Box)}
        return dict(check=result, boxes=boxes, hits=hits)


def example(case):
    name, state = case.split('/')
    if name == 'libre' and state in ('original', 'rib'):
        config = load_json(libre.DEMO / 'case.json')
        libre.verify_upstream(config['upstreamBlobIds'])
        board = read_eagle(libre.BOARD, float(config['alignment']['boardMountDrillMm']))
        top, bottom = map(libre.single_solid, (libre.TOP, libre.BOTTOM))
        transform, info = libre.register(board, top, bottom, config['alignment'])
        paths = [libre.TOP, libre.BOTTOM] + ([libre.RIB] if state == 'rib' else [])
        parts = [replace(read_shell(p, transform)[0], id=p.stem) for p in paths]
    elif case in ('key-ripper/original', 'key-ripper/moved', 'freya-terra/closed',
                  'freya-terra/opened', 'freya-terra/service'):
        folder = BENCHMARKS / name
        config = load_json(folder / 'case.json')
        directory = folder / 'upstream'
        libre.verify_upstream(config['files'], directory)
        if name == 'key-ripper':
            board, info, assembly, _, _ = keyboard_geometry(directory, config)
            if state == 'moved':
                board = move_connector(board, 'U2', config['offsetUnderTestMm'])
        else:
            board = read_board(directory / 'Freya-sensor.kicad_pcb')
            transform, info = model_transform(board, config['linkedModel'])
            assembly = read_assembly(directory / 'Enclosure.step', transform)
            if state != 'closed':
                for part in config['topClosureParts']:
                    del assembly[part]
            if state == 'service':
                shift = float(config['serviceTravelMm'])
                assembly = translated_parts(assembly, (-shift, 0, 0))
                info['translationMm'][0] -= shift
        parts = list(assembly.values())
    else:
        raise ValueError('未知样例')
    return Project(board, parts, info, config['checks'])


def import_project(pcb, shells, options):
    readers = {'.json': load_snapshot, '.kicad_pcb': read_board, '.brd': lambda p: read_eagle(p, 3.2)}
    if pcb.suffix.lower() not in readers or not shells:
        raise ValueError('请选择 PCB 和至少一个 STEP')
    board = readers[pcb.suffix.lower()](pcb)
    if 'components' not in board and 'designator' in board:
        board = {'components': [board]}
    mode = options['mode']
    if mode == 'datums':
        transform, info = alignment(options)
    elif mode == 'linked':
        if len(shells) != 1 or 'models' not in board:
            raise ValueError('模型关联需要 KiCad PCB 与单个同名 STEP')
        selection = {'designator': options['ref'], 'file': options['filename']}
        if sum(all(m[k] == v for k, v in selection.items()) for m in board['models']) != 1:
            raise ValueError('未找到唯一的位号与 STEP 文件名关联，请核对或使用三点对齐')
        transform, info = model_transform(board, selection)
    elif mode == 'shared':
        transform, info = gp_Trsf(), {'translationMm': [0, 0, 0]}
    else:
        raise ValueError('请选择对齐方式')
    parts = []
    for index, path in enumerate(shells, 1):
        if path.suffix.lower() not in ('.step', '.stp'):
            raise ValueError('仅支持 STEP / STP 外壳')
        solids = read_shell(path, transform)
        for s in solids:
            parts.append(replace(s, id=f'{index} · {s.id}'))
    rules = options.get('rules', [])
    if not isinstance(rules, list):
        raise ValueError('规则文件需要 checks 数组')
    for rule in rules:
        match = [c for c in board['components'] if c['designator'] == rule['designator']]
        if (len(match) != 1 or match[0]['layer'] != rule.get('layer', 1)
                or (number(match[0]['rotationDeg']) - number(rule['rotationDeg'])) % 360):
            raise ValueError(f"规则与 PCB 位号、层或角度不匹配 / {rule['designator']}")
        Box.from_json(rule['plugAtSeatMm'])
    return Project(board, parts, dict(info, mode=mode), rules)


def upload(payload):
    with tempfile.TemporaryDirectory() as directory:
        paths = []
        for i, file in enumerate(payload['files']):
            suffix = Path(file['name']).suffix.lower()
            if suffix not in ('.step', '.stp', '.json', '.brd', '.kicad_pcb'):
                raise ValueError('不支持的文件格式')
            path = Path(directory) / f'input{i}{suffix}'
            path.write_bytes(base64.b64decode(file['data'], validate=True))
            paths.append(path)
        if len(paths) < 2:
            raise ValueError('缺少 PCB 或外壳')
        options = dict(payload['options'], filename=payload['files'][1]['name'])
        return import_project(paths[0], paths[1:], options)


ASSETS = {'/': ('index.html', 'text/html'), '/view.js': ('view.js', 'text/javascript'),
          '/app.js': ('app.js', 'text/javascript'), '/style.css': ('style.css', 'text/css')}


class Handler(BaseHTTPRequestHandler):
    # Serialize OCCT operations while allowing idle browser connections.
    geometry_lock = Lock()

    def reply(self, code, data, mime='application/json'):
        if not isinstance(data, bytes):
            data = json.dumps(data, default=float, allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        if self.is_extension_endpoint():
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Clearance-Key')
            self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/favicon.ico':
            return self.reply(204, b'')
        if self.path not in ASSETS:
            return self.reply(404, {})
        filename, mime = ASSETS[self.path]
        self.reply(200, (ROOT / 'viewer' / filename).read_bytes(), mime)

    def is_extension_endpoint(self):
        return bool(getattr(self.server, 'extension_key', None)) and self.path in ('/extension/load', '/extension/check')

    def do_OPTIONS(self):
        if self.is_extension_endpoint():
            return self.reply(204, b'')
        self.reply(403, {})

    def do_POST(self):
        with self.geometry_lock:
            self.handle_project()

    def read_payload(self):
        limit = 96 * 1024 ** 2
        encoding = self.headers.get('Transfer-Encoding', '').lower()
        if not encoding:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= limit:
                raise ValueError('请求为空或超过 96 MiB')
            return json.loads(self.rfile.read(size))
        # The desktop client streams POST bodies without a Content-Length.
        if not self.is_extension_endpoint() or encoding != 'chunked' or 'Content-Length' in self.headers:
            raise ValueError('不支持的请求编码')
        body = bytearray()
        for _ in range(65536):
            line = self.rfile.readline(128)
            chunk = line.partition(b';')[0].strip()
            if not line.endswith(b'\r\n') or not chunk or chunk.strip(b'0123456789abcdefABCDEF'):
                raise ValueError('无效的分块长度')
            size = int(chunk, 16)
            if size > limit - len(body):
                raise ValueError('请求超过 96 MiB')
            block = self.rfile.read(size)
            if len(block) != size or self.rfile.read(2) != b'\r\n':
                raise ValueError('分块数据不完整')
            if not size:
                return json.loads(body)
            body.extend(block)
        raise ValueError('请求分块过多')

    def handle_project(self):
        host = f'127.0.0.1:{self.server.server_port}'
        permitted = self.headers.get('Origin') == 'http://' + host
        if self.is_extension_endpoint():
            permitted = secrets.compare_digest(self.headers.get('X-Clearance-Key', '').encode(),
                                                self.server.extension_key.encode())
        if (self.headers.get('Host') != host or not permitted
                or self.headers.get('Content-Type') != 'application/json'):
            return self.reply(403, {'error': '仅接受本机页面请求'})
        try:
            data = self.read_payload()
            route = self.path.removeprefix('/extension') if self.is_extension_endpoint() else self.path
            if route == '/load':
                project = example(data['example']) if 'example' in data else upload(data)
                result = project.preview()
                result['token'] = secrets.token_hex(16)
                self.server.workspace = (result['token'], project)
            elif route == '/check':
                token, project = getattr(self.server, 'workspace', (None, None))
                if not token or data['token'] != token:
                    raise ValueError('工程已替换，请重新导入')
                result = project.check(data['rule'])
            else:
                return self.reply(404, {})
            self.reply(200, result)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as error:
            if self.is_extension_endpoint():
                self.log_error("Extension request failed: %s: %.180s", type(error).__name__, str(error))
            self.reply(400, {'error': str(error) or type(error).__name__})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        url = f'http://127.0.0.1:{server.server_port}/'
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
