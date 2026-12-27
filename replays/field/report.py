"""Standalone, script-free inspection page for the field audit."""
from html import escape

from pvp.catalog import skill


STYLE = """
*{box-sizing:border-box}
body{margin:0;color:#163549;background:#f4f7f8;font:15px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1120px;margin:auto;padding:26px 24px 68px}
header{background:#123144;color:#fff;padding:26px 30px;border-radius:14px;border-top:4px solid #18b595}
h1{font-size:clamp(23px,4vw,32px);line-height:1.3;margin:9px 0}h2{font-size:19px;margin:24px 0 6px}
small,header p{color:#c6e0e9}header b{color:#8ce5ce}p{margin:7px 0}a{color:#006d66;text-underline-offset:4px}
section,details{background:white;border:1px solid #d8e3e8;border-radius:10px;margin:10px 0}
section{padding:14px 20px}summary{cursor:pointer;padding:14px 18px}summary:hover{background:#ecf6f4}
summary:focus-visible,a:focus-visible{outline:3px solid #3979a0}
summary b{color:#006f66;margin-right:14px}summary span{float:right;color:#466376}
details[open]>summary{background:#e8f4f2}article{padding:10px 18px 15px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:14px 0}
.grid div{background:#f2f6f9;padding:12px 15px;border-radius:8px}.grid div:first-child{background:#e4f5ee}
strong{font-size:20px;display:block}em{color:#9b400b;font-style:normal}ol{padding-left:23px}
aside{font-size:14px;color:#486575}a+ a{margin-left:22px}li{padding:2px 0}
@media(max-width:810px){main{padding:12px}header,article,section{padding:14px}.grid{grid-template-columns:1fr}summary span{float:none;display:block}summary b{display:inline-block}}
@media print{main{padding:0}details{break-inside:avoid}body{font-size:12px}}
"""


def card(label, step):
    if step is None:
        return f'<div>{label}<strong>已停止</strong>不替换录像动作</div>'
    end = step['after']
    pp = ' / '.join(str(end['pp'][k]) for k in ('38566', '29466', '29467', '38567', '38568'))
    return (f'<div>{label}<strong>{step["before"]["active"]} → {end["active"]}</strong>'
            f'东辉 {end["foe_pct"]:.1f}%<br>PP　{pp}</div>')


def ledger(label, step, labels):
    if step is None:
        return ''
    missing = '、'.join(labels[k] for k, ok in step['checks'].items() if not ok)
    note = '差异涉及' + missing if missing else '所查项目相符'
    if step['checks']['pp'] and not step['pp_exact']:
        note += '。清空两项的数量相符，具体槽位有差异'
    lines = []
    for event in step['events']:
        who = ('戎', '东辉')[event['target']['side']]
        lines.append(f"{event['phase']} · {who} · {event['kind']} {event['raw']}　"
                     f"{event['before']} → {event['after']}　{event['reason']}")
    for pp in step['pp_events']:
        name = skill(4950, pp['move']).name
        lines.append(f"{pp['phase']} · 戎 · {name} PP　{pp['before']} → {pp['after']}　{pp['reason']}")
    return (f'<details><summary>{label} · <em>{note}</em></summary><article>'
            f'<aside>{escape("　".join(step["log"]))}</aside>'
            '<p>前半为体力事件，后半为戎的 PP 变化。伤害及恢复数值为减免或封顶前的请求量。</p>'
            '<ol>' + ''.join(f'<li>{escape(line)}</li>' for line in lines) + '</ol></article></details>')


def observed_details(row, anchored):
    notes = []
    for key, who in (('foe_hit', '戎'), ('hit', '东辉')):
        if key not in row:
            continue
        observed = row[key]
        pred = anchored.get(key) if anchored else None
        info = f'模拟 −{pred["loss"]} {escape(pred["reason"])}' if pred else '没有可比的攻击记录'
        window = ''
        if 'active_after' in observed:
            window = f'，体力 {row["before"]["active"]} → {observed["active_after"]}'
        if 'to_pct' in observed:
            window = f'，血条 {observed["from_pct"]}% → {observed["to_pct"]}%'
        notes.append(f'<p><b>{who}受击</b>　实战红字 −{observed["damage"]}{window}　/　{info}（校准）</p>')
    if floats := row.get('floats'):
        names = dict(actor='戎绿字', foe='东辉绿字', actor_pink='戎粉字', actor_white='戎白字')
        labels = '　'.join(f'{name} {floats[k]:+}' for k, name in names.items() if k in floats)
        notes.append(f'<p><b>画面飘字</b>　{labels}（已包含在体力变化中）</p>')
    if 'boosts' in row:
        outcome = '相符' if anchored and anchored['checks']['boosts'] else '未核准'
        notes.append(f'<p><b>狂浪之心</b>　戎的六项 +1 随后消失。校准模拟的强化变化{outcome}。</p>')
    return ''.join(notes)


def render(report, labels):
    base = f'https://www.bilibili.com/video/{escape(report["bvid"])}/?t='
    page = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
            f'<title>实战复核 · 帝皇之戎与天奔流·东辉</title><style>{STYLE}</style><main>',
            f'<header><small>归山老犬　/　2026.12.25 圣皇实战 49–67　/　首局　·　规则 {report["rules"]}</small>',
            '<h1>帝皇之戎　×　天奔流·东辉</h1><b>8 回合　·　16 次出招</b>',
            '<p>点击回合查看实战读数、双方招式和结算明细。时间链接会打开 B 站原片。</p></header>',
            '<section><b>怎样读这张表</b><p>各回合右侧依次列出戎的录像、连续模拟和校准模拟的回合末体力。'
            '连续模拟从首发开始，不可出招就停。校准模拟只在每回合开始恢复可见体力和戎的 PP，隐藏状态仍会累积。</p>',
            f'<aside>公开配置 {report["shares"][0]}、{report["shares"][1]} 仅作面板样例。'
            f'戎上限 957，假设东辉上限 {report["assumed_foe_max"]}，种子 {report["seed"]}。'
            '没有使用训练模型，未补入猜测的宝石或队友。PP 顺序为御、瀚、宇、钺、第五。</aside>']
    if grid := report.get('sweep'):
        page.append(f'<p>同一局的 {grid["runs"]} 组假设中，{grid["completed"]} 组可连续走完八回合，'
                    f'{grid["no_gap"]} 组全程可比项相符。这里的组数不代表独立对局数。</p>')
    page.append('</section><h2>按录像顺序核对</h2>')
    continuous, anchored = report['continuous'], report['anchored']
    for i, row in enumerate(report['observed']):
        left, right = skill(4950, row['skill']).name, skill(4422, row['foe_skill']).name
        names = {'actor': '戎 · ' + left, 'foe': '东辉 · ' + right}
        sides = sorted(names, key=row['banners'].get)
        title = ' → '.join(escape(names[k]) for k in sides)
        c, a = (r['turns'][i] if len(r['turns']) > i else None for r in (continuous, anchored))
        values = '　/　'.join(str(step['after']['active']) if step else '—' for step in (row, c, a))
        opened = ' open' if row['turn'] == 4 else ''
        page.append(f'<details{opened}><summary><b>{i+1:02}</b><span>{values}</span>{title}</summary><article>')
        for k in sides:
            t = row['banners'][k]
            page.append(f'<a target="_blank" rel="noreferrer" href="{base}{max(0,t-1)}">{t//60:02}:{t%60:02} {escape(names[k])} ↗</a>')
        page.append(f'<p>{escape(row["scope"])}</p>')
        page.append(observed_details(row, a))
        page.extend(['<div class="grid">', card('实战', row), card('连续模拟', c), card('校准模拟', a), '</div>'])
        if (stop := continuous['stop']) and stop['turn'] == i+1:
            page.append(f'<p><em>连续模拟在本回合停止，{escape(stop["reason"])}。随机清空的槽位可能不同。</em></p>')
        page.extend([ledger('校准模拟明细', a, labels), ledger('连续模拟明细', c, labels), '</article></details>'])
    page.append('<h2>独立验算 · 保留待核</h2><section><p>以下数值只供判断假设能否解释端点，没有写进引擎。</p>')
    for h in report['hypotheses']['conditional_hp']:
        if len(h['matches']) == 4:
            page.append(f'<p>假设东辉上限 {h["cap"]}，宇回 {h["heal"]}，狂浪扣 {h["loss"]}，大雨另扣 {h["extra"]}，'
                        '可解释第 2、3、5、6 回合的戎体力。第 6 回合已知红伤 520。</p>')
    pp = report['hypotheses']['starfire_pp']
    page.append(f'<p>第 5 回合星火剩余次数为 {pp["observed"]}。先扣再回得到 {pp["spend_first"]}，'
                f'先回再扣得到 {pp["refund_first"]}。还需排查其他影响次数的效果。</p>')
    page.append('<aside>血量上限按红字等于该受击窗口净扣血推算。对方实际配置、宝石与免伤、吸取和取整的先后仍待核对。</aside></section></main></html>')
    return '\n'.join(page)
