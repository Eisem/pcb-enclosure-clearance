"""Render side-by-side, per-connector assembly regression evidence."""

from html import escape
from string import Template

from clearance_probe import ROOT, fixture_geometry, travel_boxes
from clearance_report import STATUS, describe, projection, rectangles


def interface_card(config, values, results, obstacles_by_stage):
    rule_id = config['id']
    designator, direction = config['designator'], config['withdrawalDirection']
    horizontal, vertical = (1, 2) if direction.endswith('Y') else (0, 2)
    views = {}
    if any(results[name][rule_id]['status'] != 'unknown' for name in ('before', 'blocked')):
        plug, withdrawal, _ = fixture_geometry({**config, 'obstacles': []})
    for name in ('before', 'blocked'):
        result = results[name][rule_id]
        if result['status'] == 'unknown':
            continue
        component = next(part for part in values[name]['components'] if part.get('designator') == designator)
        views[name] = travel_boxes(component, plug, withdrawal, direction)

    def phase(name, label):
        result = results[name][rule_id]
        if name not in views:
            picture = (describe(result) if result.get('reason') != 'duplicate-designator'
                       else '<p>同一位号有多个器件，无法唯一定位。</p>')
        else:
            _, _, obstacle_boxes = fixture_geometry({**config, 'obstacles': obstacles_by_stage[name]})
            sweep = views[name]['sweep']
            nearby = [item for item in obstacle_boxes
                      if item[1].minimum[other_axis] < sweep.maximum[other_axis]
                      and sweep.minimum[other_axis] < item[1].maximum[other_axis]]
            picture = projection(rectangles(views[name], nearby, result), bounds, (horizontal, vertical))
            position = result['positionMm']
            picture += f'<p class="scale">板上坐标 ({position["x"]:.2f}, {position["y"]:.2f}) mm</p>'
        return f'<p class="phase">{label} · {STATUS[result["status"]]}</p>{picture}'

    if views:
        sweeps = [view['sweep'] for view in views.values()]
        bounds = (min(float(box.minimum[horizontal]) for box in sweeps) - 3,
                  max(float(box.maximum[horizontal]) for box in sweeps) + 3,
                  min(float(box.minimum[vertical]) for box in sweeps) - 3,
                  max(float(box.maximum[vertical]) for box in sweeps) + 3)
        other_axis = 3 - horizontal - vertical

    changed = results['blocked'][rule_id]
    repaired = results['repaired'][rule_id]
    hits = '、'.join(escape(hit['obstacle']) for hit in changed.get('pathCollisions', []))
    cause = f'<p>仅途中受阻 · {hits}</p>' if changed.get('blockedOnlyInTransit') else (f'<p>干涉 · {hits}</p>' if hits else '')
    return (f'<article class="card multi-card {changed["status"]}"><div class="card-head">'
            f'<h2>{escape(designator)} · 拔出 {escape(direction)}</h2><b class="state">{STATUS[changed["status"]]}</b></div>'
            f'{phase("before", "改版前")}{phase("blocked", "改版后")}{cause}'
            f'<p><strong>修复后 · {STATUS[repaired["status"]]}</strong></p></article>')


def render_multi(report, values, fixture, *, blocked_fixture=None):
    checks = report['cases']
    obstacles_by_stage = {'before': fixture['obstacles'], 'blocked': (blocked_fixture or fixture)['obstacles']}
    cards = ''.join(interface_card(config, values, checks, obstacles_by_stage) for config in fixture['checks'])
    changed = '、'.join(escape(name) for name in report['modifiedDesignators']) or '无'
    blocked = '、'.join(escape(checks['blocked'][key]['designator']) for key in report['newlyBlockedChecks']) or '无'
    resolved = '、'.join(escape(checks['repaired'][key]['designator']) for key in report['resolvedChecks']) or '无'
    summary = f'位置或属性变化 {changed} · 新增阻挡 {blocked} · 修复通过 {resolved}'
    source = report['source']
    source_text = f'{report["componentCount"]} 个 PCB 器件 · {report["obstacleCount"]} 个夹具障碍体'
    if source.get('clientVersion'):
        source_text += f' · 嘉立创 EDA {source["clientVersion"]}'
    if blocked_fixture:
        summary = f'PCB 布局保持原样 · 壳体增加 1 条虚拟挡筋 · 新增阻挡 {blocked} · 修复通过 {resolved}'
        vias = report['boardRecordCounts']['VIA']
        source_text += f' · {vias} 个过孔记录 · 官方公开样例离线解析'
    template = Template((ROOT / 'report-template.html').read_text(encoding='utf-8'))
    return template.substitute(designator='多接口', execution=escape(fixture['name']), summary=summary,
                               source=escape(source_text), cards=cards, incomplete='',
                               plane='每个接口的前后图使用相同比例。图上仅显示与当前路径所在剖面重叠的障碍体，碰撞按三轴交集判定。',
                               scope='尺寸与方向由配置声明。虚拟壳体使用多个长方体描述，可表示间隙、缺口和分段结构。')
