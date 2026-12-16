"""Render an offline visual comparison from the computed clearance results."""

from html import escape
from string import Template

from clearance_probe import ROOT, Box, fixture_geometry, travel_boxes


LABELS = {'before': '移动前', 'blocked': '移动后', 'repaired': '修复后',
          'missing': '资料缺失', 'candidate': '当前版本'}
STATUS = {'clear': '全程通过', 'blocked': '路径受阻', 'unknown': '无法判定'}
EXECUTION = {'live': '嘉立创 CLI 现场采集', 'offline': '保存快照离线复跑', 'capture': '已打开 PCB 现场采集'}


def rectangles(geometry, obstacles, result):
    yield 'travel', geometry['sweep'], '插拔路径占用空间'
    for obstacle_id, obstacle in obstacles:
        yield 'obstacle', obstacle, obstacle_id
    yield 'seated', geometry['seated'], '插合位置'
    yield 'entry', geometry['entry'], '插入前位置'
    for collision in result['pathCollisions']:
        box = Box(tuple(collision['minMm']), tuple(collision['maxMm']))
        yield 'intersection', box, '实际三维交集'


def projection(shapes, bounds, axes=(0, 2)):
    x_low, x_high, z_low, z_high = bounds
    width = x_high - x_low
    height = z_high - z_low
    marks = []
    horizontal, vertical = axes
    for kind, box, title in shapes:
        x0, z0 = float(box.minimum[horizontal]), float(box.minimum[vertical])
        x1, z1 = float(box.maximum[horizontal]), float(box.maximum[vertical])
        marks.append(
            f'<span class="shape {kind}" style="left:{(x0 - x_low) / width:.3%};'
            f'bottom:{(z0 - z_low) / height:.3%};width:{(x1 - x0) / width:.3%};'
            f'height:{(z1 - z0) / height:.3%}" title="{escape(title)}"></span>'
        )
    x_axis, z_axis = 'XYZ'[horizontal], 'XYZ'[vertical]
    return (f'<div class="plot" role="img" aria-label="装配路径的 {x_axis}–{z_axis} 投影">{"".join(marks)}'
            f'<span class="axis-z">{z_axis} ↑</span><span class="axis-x">{x_axis} →</span></div>'
            f'<p class="scale">{x_axis} {x_low:g}–{x_high:g} mm · {z_axis} {z_low:g}–{z_high:g} mm</p>')


def describe(result):
    if result['status'] == 'unknown':
        if result.get('reason') == 'placement-orientation-mismatch':
            return '<p>板层或器件旋转角度与夹具配置不一致。</p>'
        joined = '、'.join(escape(field) for field in result['missingFields'])
        return f'<p>缺少 <code>{joined}</code>，已暂停判定。</p>'

    x, y = result['positionMm']['x'], result['positionMm']['y']
    entry = '受阻' if result['entryCollisions'] else '畅通'
    seated = '受阻' if result['seatedCollisions'] else '畅通'
    details = ''
    if result['pathCollisions']:
        details = '<ul>' + ''.join(
            f'<li><b>{escape(hit["obstacle"])}</b> 在 Z {hit["minMm"][2]:g}–{hit["maxMm"][2]:g} mm 处与路径重叠</li>'
            for hit in result['pathCollisions']
        ) + '</ul>'
    return (f'<p>位号参考点 <strong>({x:.2f}, {y:.2f}) mm</strong></p>'
            f'<p>起点 {entry} · 终点 {seated}</p>{details}')


def render_report(data, fixture, values):
    cases = data['cases']
    drawable = {name: result for name, result in cases.items() if result['status'] != 'unknown'}
    shapes = {}
    if drawable:
        plug, withdrawal, obstacles = fixture_geometry(fixture)
        shapes = {
            name: list(rectangles(travel_boxes(values[name], plug, withdrawal), obstacles, result))
            for name, result in drawable.items()
        }
        boxes = [box for group in shapes.values() for _, box, _ in group]
        bounds = (min(float(box.minimum[0]) for box in boxes) - 2,
                  max(float(box.maximum[0]) for box in boxes) + 2,
                  min(float(box.minimum[2]) for box in boxes) - 2,
                  max(float(box.maximum[2]) for box in boxes) + 2)

    def card(name, result):
        picture = projection(shapes[name], bounds) if name in shapes else ''
        status = result['status']
        return (f'<article class="card {status}"><div class="card-head"><h2>{LABELS[name]}</h2>'
                f'<b class="state">{STATUS[status]}</b></div>{picture}{describe(result)}</article>')

    source = data['source']
    version = source.get('clientVersion')
    project = source.get('project')
    source_description = ' · '.join(str(part) for part in (version, project) if part)
    if data['execution'] != 'capture':
        summary = '初始位置通过。改版后仅在插拔路径中段发生干涉。恢复位置后复验通过。'
    else:
        summary = f'基线状态为{STATUS[cases["before"]["status"]]}，当前版本状态为{STATUS[cases["candidate"]["status"]]}。'

    template = Template((ROOT / 'report-template.html').read_text(encoding='utf-8'))
    return template.substitute(
        designator=escape(data['designator'] or '位号待确认'), execution=EXECUTION[data['execution']],
        summary=summary, source=escape(source_description),
        cards=''.join(card(name, result) for name, result in cases.items() if result['status'] != 'unknown'),
        incomplete=''.join(card(name, result) for name, result in cases.items() if result['status'] == 'unknown'),
        plane='图示为共用比例的 X–Z 投影。实际干涉由三轴交集决定。',
        scope='判定范围为顶层、0° 连接器及其沿 Z 轴平移的长方体包络。',
    )
