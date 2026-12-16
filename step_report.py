"""Render a self-contained comparison of the two STEP clearance regressions."""

from html import escape


LABELS = {'baseline': '基准', 'pcb-only': '仅改 PCB', 'shell-only': '仅改外壳'}
STATUS = {'clear': '通过', 'blocked': '受阻', 'unknown': '待确认'}


def badge(check):
    status = check['status']
    return f'<span class="badge {status}">{STATUS[status]}</span>'


def location(check):
    if 'positionMm' not in check:
        return '坐标未确认'
    xy = check['positionMm']
    return f'({xy["x"]:.2f}, {xy["y"]:.2f}) mm'


def connector_row(key, cases):
    base = cases['baseline']['checks'][key]
    cells = ''.join(f'<td>{badge(case["checks"][key])}<small>{location(case["checks"][key])}</small></td>'
                    for case in cases.values())
    label = ' · ' + escape(base['label']) if 'label' in base else ''
    return (f'<tr><th scope="row">{escape(base["designator"])}{label}'
            f'<small>沿 {escape(base["direction"])} 拔出 {base["withdrawalMm"]:g} mm</small></th>{cells}</tr>')


def case_detail(name, case, baseline, show_bounds=False, show_all_hits=False):
    results = []
    keys = ([key for key, check in case['checks'].items() if check['status'] == 'blocked']
            if show_all_hits else case['newlyBlockedChecks'])
    for key in keys:
        check = case['checks'][key]
        seated = '受阻' if check['seatedCollisions'] else '通过'
        entry = '受阻' if check['entryCollisions'] else '通过'
        seated_class = ' class="blocked"' if check['seatedCollisions'] else ''
        entry_class = ' class="blocked"' if check['entryCollisions'] else ''
        hits = ', '.join(f'<code>{escape(hit["solid"])}</code> ({hit["overlapVolumeMm3"]:g} mm³)'
                         for hit in check['pathCollisions'])
        label = ' ' + escape(check['label']) if 'label' in check else ''
        change = '新增干涉' if key in case['newlyBlockedChecks'] else '受阻'
        results.append(f'<h3>{escape(check["designator"])}{label} {change}</h3>'
                       f'<p>{location(baseline["checks"][key])} → {location(check)}</p>'
                       f'<div class="path"><span{seated_class}>插到底 <b>{seated}</b></span>'
                       f'<span class="blocked">行程 <b>受阻</b></span>'
                       f'<span{entry_class}>拔出端 <b>{entry}</b></span></div><p>相交实体与体积 {hits}</p>')
        if show_bounds:
            for hit in check['pathCollisions']:
                axes = ' · '.join(f'{axis} {lo:g}–{hi:g}' for axis, lo, hi in zip('XYZ', hit['minMm'], hit['maxMm']))
                part = f' <code>{escape(hit["solid"])}</code>' if len(check['pathCollisions']) > 1 else ''
                results.append(f'<p>干涉区域（PCB 坐标，mm）{part} {axes}</p>')
    for key in case.get('newlyClearChecks', []):
        check = case['checks'][key]
        results.append(f'<p><strong>{escape(check["designator"])} 恢复通过</strong>，完整直线行程无实体干涉。</p>')
    details = ''.join(results) or '<p>未发现从通过变为受阻的接口。</p>'
    pcb_same = case['pcb']['sha256'] == baseline['pcb']['sha256']
    shell_same = case['shell']['sha256'] == baseline['shell']['sha256']
    pcb_change = '同基准' if pcb_same else '已更换'
    shell_change = '同基准' if shell_same else '已更换'
    changed = '、'.join(map(escape, case['modifiedDesignators'])) or '无'
    description = f'<p>{escape(case["changeSummary"])}</p>' if 'changeSummary' in case else ''
    pcb_label = 'PCB 源文件' if 'placementDeltaMm' in case else 'PCB'
    return (f'<article><h2>{escape(case.get("label", LABELS.get(name, name)))}</h2>{description}{details}'
            f'<footer>{pcb_label} {pcb_change} · 元件改动 {changed}<br>'
            f'STEP {shell_change} · {case["solidCount"]} 个实体</footer></article>')


def render_report(report):
    cases = report['cases']
    baseline = cases['baseline']
    rows = ''.join(connector_row(key, cases) for key in baseline['checks'])
    project = report.get('project')
    show_all_hits = report.get('showBaselineHits', False)
    details = ''.join(case_detail(name, case, baseline, show_bounds=bool(project), show_all_hits=show_all_hits)
                      for name, case in cases.items()
                      if name != 'baseline' or (show_all_hits and any(check['status'] == 'blocked'
                                                                      for check in case['checks'].values())))
    labels = {name: escape(case.get('label', LABELS.get(name, name))) for name, case in cases.items()}
    columns = ''.join(f'<th scope="col">{label}</th>' for label in labels.values())
    screened = ''.join(f'<p class="note">基准 {escape(check["designator"])} 的路径和 '
                       f'{len(check["pathCandidateSolids"])} 个外壳包围盒相交。经 STEP 实体求交，路径通过。</p>'
                       for check in baseline['checks'].values()
                       if check['status'] == 'clear' and check['pathCandidateSolids'])
    aligned = report['alignment']
    shift = ', '.join(f'{coordinate:g}' for coordinate in aligned['translationMm'])
    inputs = ''.join(f'<li>{labels[name]} · PCB <code>{escape(case["pcb"]["file"])}</code> '
                     f'<code>{case["pcb"]["sha256"][:12]}</code> · STEP <code>{escape(case["shell"]["file"])}</code> '
                     f'<code>{case["shell"]["sha256"][:12]}</code></li>' for name, case in cases.items())
    subtitle = '嘉立创 PCB 坐标与外壳 STEP 实体的改版对比'
    extra = ''
    layout = ''
    alignment_metadata = ''
    if 'datumCount' in aligned:
        alignment_metadata = (f' · {aligned["datumCount"]} 对基准点 · 最大残差 '
                              f'{aligned["maxResidualMm"]:.4f} mm / 容限 {aligned["toleranceMm"]:g} mm')
    if project:
        subtitle = f'{escape(project)} · {escape(report.get("pcbFormat", "EAGLE"))} PCB 与配套外壳 STEP 改版对比'
        counts = report['pcbRecordCounts']
        source = (f'<a href="{escape(report["upstreamUrl"], quote=True)}">原项目文件</a> '
                  f'<code>{escape(report["upstreamCommit"][:12])}</code>')
        tracks = f'PCB 含 {counts["tracks"]:,} 段走线、{counts["vias"]:,} 条过孔记录。'
        if 'alignmentSummary' in report:
            extra = f'<p>{tracks}{escape(report["alignmentSummary"])}</p><p>{source}</p>'
        else:
            worst = max(aligned['observations'], key=lambda observation: observation['residualMm'])
            x, y, _ = worst['pcbMm']
            extra = (f'<p>{tracks}'
                     f'{aligned["fitDatumCount"]} 对上壳孔确定变换，上下壳共 {aligned["datumCount"]} 个孔轴参与核验。'
                     f'最大偏差出现在 PCB 孔位 ({x:g}, {y:g}) mm。</p>'
                     f'<p>两片原始外壳和 PCB 在改版中沿用。USB-C 开口处挡筋净增 '
                     f'{report["addedEnclosureVolumeMm3"]:g} mm³ 实体。{source}</p>')
        layout = '<style>.comparisons{grid-template-columns:1fr}</style>'
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>接口插拔净空 · STEP 改版对比</title><style>{STYLES}</style>{layout}</head>
<body><main>
<header><h1>接口插拔净空</h1><p>{subtitle}</p></header>
<section aria-labelledby="matrix"><h2 id="matrix">接口检查结果</h2>
<div class="scroll"><table><thead><tr><th scope="col">接口</th>{columns}</tr></thead><tbody>{rows}</tbody></table></div>{screened}</section>
<div class="comparisons">{details}</div>
<section class="metadata" aria-labelledby="alignment"><h2 id="alignment">数字输入与对齐</h2>
<p>基准 PCB {report['pcbComponentCount']} 个元件{alignment_metadata}</p>
<p>CAD → PCB 平移 ({shift}) mm。坐标以 PCB 毫米表示。检查以规定的插头包络和直线行程为准。</p>
{extra}<ul>{inputs}</ul></section>
</main></body></html>
'''


STYLES = '''
:root{color-scheme:light;--ink:#1a2d29;--muted:#4f655e;--line:#ccd8d2;--paper:#fff;--page:#edf3ef;--red:#8a3028;--red-bg:#fae8e3;--green:#155d43;--green-bg:#e4f2e9}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--page);font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1040px;margin:0 auto;padding:34px 24px 46px}header{background:#143b34;color:#fff;border-radius:16px;padding:26px 34px;margin-bottom:22px}
h1{font-size:clamp(28px,5vw,42px);letter-spacing:-.035em;margin:0}header p{margin:2px 0 0;color:#e1ebe5}
section,article{background:var(--paper);border:1px solid var(--line);border-radius:14px;padding:20px 25px}h2{font-size:18px;margin:0 0 12px}h3{font-size:20px;margin:4px 0 0;color:var(--red)}
table{width:100%;min-width:465px;border-collapse:collapse;text-align:left}td,th{border-bottom:1px solid var(--line);padding:9px 10px}tbody tr:last-child>*{border-bottom:0}thead th{color:var(--muted);font-weight:600}
small{display:block;color:var(--muted);font-weight:400;margin-top:2px}.badge{border-radius:5px;padding:2px 8px;font-size:13px;font-weight:650;white-space:nowrap}
.clear{color:var(--green);background:var(--green-bg)}.blocked{color:var(--red);background:var(--red-bg)}.unknown{color:#694c09;background:#fbefcd}.scroll{overflow-x:auto}
.comparisons{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:14px 0}.comparisons p{margin:4px 0 10px}.path{display:grid;grid-template-columns:repeat(3,1fr);gap:5px;margin:9px 0}
.path span{border-radius:5px;background:var(--green-bg);color:var(--green);padding:4px 7px;text-align:center;font-size:13px}.path span.blocked{background:var(--red-bg);color:var(--red)}
footer{border-top:1px solid var(--line);padding-top:9px;color:var(--muted);font-size:13px}.metadata{font-size:13px;color:var(--muted)}.metadata h2{color:var(--ink)}.metadata p{margin:4px 0}ul{margin:6px 0 0;padding-left:1.5em}code{overflow-wrap:anywhere}
.note{margin:7px 0 0;padding-top:8px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
@media(max-width:650px){main{padding:16px}header,section,article{padding:16px}.comparisons{grid-template-columns:1fr}}
@media print{body{background:white}main{padding:0}header{background:white;color:var(--ink);border:1px solid var(--line)}header p{color:var(--muted)}article,section{break-inside:avoid}}
'''
