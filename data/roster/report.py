"""只读的本地资料页。依赖 Python 3.9+ 标准库。"""
from html import escape
from urllib.parse import urlsplit


FIELDS = ("攻击", "防御", "特攻", "特防", "速度", "体力")
SOURCES = {"2050818532600623104": "5 月 · S10 限二",
           "2055068998078873600": "5 月 · S10 限三（上）",
           "2056609566886440960": "5 月 · 百星圣皇"}


def _e(x):
    return "—" if x is None or x == "" else escape(str(x), quote=True)


def _link(url, title):
    if urlsplit(str(url)).scheme not in ("https", "http"):
        return _e(title)
    return '<a href="{}" target="_blank" rel="noopener noreferrer">{}</a>'.format(_e(url), _e(title))


def _entry(r):
    cells = []
    for k in FIELDS:
        x, add = r["stats"].get(k), r["bonus"].get(k)
        mark = "—" if add is None else format(add, "+d") if add else "0"
        cells.append(f'<span class="cell"><small>{k}</small><b>{_e(x)}</b><i>额外 {mark}</i></span>')
    rows = []
    for m in r["skills"]:
        acc = m.get("accuracy")
        hit = _e(acc) + ("%" if acc is not None else "")
        if m.get("sure"):
            hit = "必中" + (" · " + hit if acc is not None else "")
        row = [_e(m.get(key)) for key in ("id", "kind", "level", "pp", "power", "priority")]
        row[0]=_link("https://wiki.biligame.com/seer/%E6%8A%80%E8%83%BD:"+str(m["id"]),row[0])
        row.extend([hit, _e(m.get("crit"))])
        rows.append("<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>")
    if not rows:
        rows.append('<tr><td colspan="8">未收录技能数值</td></tr>')
    souls = []
    for soul in r["souls"]:
        tags = "".join("<em>" + _e(tag) + "</em>" for tag in soul["tags"])
        ref=_link("https://wiki.biligame.com/seer/%E9%AD%82%E5%8D%B0:"+str(soul["id"]), "#"+str(soul["id"]))
        souls.append(f'<div class="soul"><b>{ref}</b>{tags or "未标注标签"}</div>')
    source = r["source"]
    label = SOURCES.get(str(source).rstrip("/").split("/")[-1], "社区攻略")
    links = _link(r["url"], "查看 Wiki 原页") + _link(source, label)
    rev = _e(r.get("revision"))
    warn = '<strong>总和为 0，暂不参加数值训练</strong>' if not r["total"] else ""
    return f"""<details data-q="{_e(r['name'])} {_e(r['id'])}">
<summary><span class="who"><small>图鉴 #{_e(r['id'])}</small><b>{_e(r['name'])}</b>
<small>技能 {len(r['skills'])} · 魂印 {len(r['souls'])}</small>{warn}</span>
<span class="stats">{''.join(cells)}</span>
<span class="sum"><small>总能力值</small><b>{_e(r['total'])}</b></span><span class="arrow" aria-hidden="true">⌄</span></summary>
<div class="inside"><h2>魂印标签</h2>{''.join(souls) or '<p>未收录魂印标签</p>'}
<h2>技能数值</h2><div class="scroll"><table>
<thead><tr><th>技能编号</th><th>类别</th><th>等级</th><th>PP</th><th>威力</th><th>先制</th><th>命中</th><th>暴击</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<footer>Wiki 修订号 {rev} {links}</footer></div></details>"""


def render(records):
    counts = (len(records), sum(len(r["skills"]) for r in records), sum(len(r["souls"]) for r in records))
    return _TOP + ('<p class="total">%d 个样本　 /　 %d 条技能记录　 /　 %d 条魂印记录</p>' % counts
                   + _TOOLS + ''.join(_entry(r) for r in records) + _BOTTOM)


_TOP = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>巅峰对战 · 样本数值参考</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f1f5f5;color:#193444;font:15px/1.55 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1120px,94%);margin:30px auto 65px}
header{background:#113547;padding:26px 28px;border-radius:18px;color:white}
header small,.total{color:#9eebd6}h1{font-size:clamp(24px,4vw,32px);margin:6px 0 8px}p{margin:5px 0;color:#55707a}header p{color:#d6e7ea}.total{margin:14px 0 0;font-weight:600}
nav,footer,.soul{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
nav{margin:19px 0 9px}input,button{border-radius:8px;border:1px solid #c6d5d8;color:inherit;background:white;font:inherit;padding:8px 12px}
button{cursor:pointer}button:hover{background:#e0f3ee}input{max-width:100%;width:280px}nav div{margin-left:auto}
small,i,footer{font-size:13px;font-style:normal;color:#526e77}i{font-size:12px;color:#137465}
details{margin:10px 0;border:1px solid #d4e1e3;background:white;border-radius:13px}
summary{list-style:none;display:grid;grid-template-columns:200px 1fr 98px 20px;gap:14px;padding:15px 19px;align-items:center;cursor:pointer}
summary::-webkit-details-marker{display:none}summary:hover{background:#f8fcfc;border-radius:13px}
.who,.cell,.sum{display:grid;gap:2px}.who b,.cell b{font-size:17px}.stats{display:grid;grid-template-columns:repeat(6,1fr);text-align:center}
.sum{text-align:center;border-radius:9px;padding:7px 2px;background:#e7f6f1}.sum b{color:#056657;font-size:22px}.arrow{font-size:21px;text-align:center}
details[open] .arrow{transform:rotate(180deg)}strong{font-size:12px;color:#9e4216}
.inside{border-top:1px solid #e2eaeb;padding:0 20px 16px}
h2{font-size:16px;margin:17px 0 8px}.soul{margin:7px 0}.soul b{font-size:14px}
em{background:#eaf2f7;font-style:normal;color:#235068;font-size:13px;border-radius:6px;padding:3px 8px}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:7px 10px;text-align:left;white-space:nowrap;border-bottom:1px solid #e6edef}
th{background:#f1f6f7;color:#36525e}tbody tr:hover{background:#f7fbfa}footer{margin-top:16px;gap:18px}a{color:#006e63;text-underline-offset:3px}
#empty{padding:24px;text-align:center}
@media(max-width:880px){summary{grid-template-columns:1fr 86px 24px;padding:13px;gap:10px}.stats{grid-column:1/-1;grid-row:2}.who b{font-size:16px}header{padding:20px}nav div{margin-left:0}.inside{padding:0 12px 15px}}
@media(max-width:520px){.stats{grid-template-columns:repeat(3,1fr);row-gap:13px}nav input{width:100%}main{margin:13px auto 35px}header p{font-size:14px}}
</style></head><body><main>
<header><small>国服 · 2026 年 5 月社区攻略样本</small><h1>巅峰对战 · 样本数值参考</h1>
<p>样本取自当月玩家的配置攻略，排列顺序不代表当前出场率。下方显示 Wiki 记录的六项种族值，额外加成单列。</p>
<p>本页供离线核对资料。原创模拟器独立运行，标签不代表已实现的战斗效果。</p>"""

_TOOLS = """</header>
<nav hidden id="tools"><input id="query" type="search" aria-label="搜索名称或图鉴编号" placeholder="搜索名称或图鉴编号">
<small id="count" aria-live="polite"></small><div><button id="show">展开全部</button> <button id="hide">收起全部</button></div></nav>
<p><small>点按样本查看技能和魂印。横线表示未提供数值，命中率为 100% 的技能不一定具有必中标记。</small></p>
<p id="empty" hidden>没有匹配的样本。</p>"""
_BOTTOM = """</main><script>
const el=id=>document.getElementById(id),items=[...document.querySelectorAll('details')];
function refresh(){
 const key=el('query').value.trim().toLowerCase().replace(/^#/,'');
 for (const d of items)d.hidden=!d.dataset.q.toLowerCase().includes(key);
 const n=items.filter(d=>!d.hidden).length;
 el('count').textContent='显示 '+n+' / '+items.length;el('empty').hidden=!!n;
}
el('tools').hidden=false;el('query').oninput=refresh;
for(const key of ['show','hide'])el(key).onclick=()=>items.forEach(d=>{if(!d.hidden)d.open=key==='show'});
refresh();
</script></body></html>"""
