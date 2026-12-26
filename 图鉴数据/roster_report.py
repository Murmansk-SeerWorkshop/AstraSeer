"""生成自包含的双榜资料核对页，无网络请求或第三方依赖。"""
from html import escape
from urllib.parse import quote, urlsplit

DIMS = ("攻击", "防御", "特攻", "特防", "速度", "体力")
WIKI = "https://wiki.biligame.com/seer/"


def _e(value):
    return "—" if value is None or value == "" else escape(str(value), quote=True)


def _ref(kind, obj):
    """仅允许指向图鉴站点的 HTTPS 原文链接。"""
    uid, name = obj.get("id"), obj.get("name")
    label = (_e(name) + " " if name else "") + "<small>#" + _e(uid) + "</small>"
    if not str(uid).isdecimal():
        return label
    url = WIKI + quote(kind) + ":" + str(uid)
    if kind == "精灵" and str(obj.get("url") or "").startswith(WIKI):
        url = obj["url"]
    if urlsplit(url).netloc != "wiki.biligame.com":
        return label
    return f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'


def _tags(item):
    return "".join(f"<em>{_e(t)}</em>" for t in item.get("tags") or [] if t) or "—"


def _skill(m,selected):
    hit = m.get("accuracy")
    hit = _e(hit) + "%" if hit is not None else ""
    if m.get("sure"):
        hit = "必中" + (" · " + hit if hit else "")
    if m.get('sure') is None:hit+='（必中未核）'
    origin='Wiki' if m.get('source')=='bwiki' else '补录'
    badge='<strong>取值</strong> ' if m.get('id') in selected else ''
    cells = [badge + _ref("技能", m) + (' <small>'+_e(m['role'])+'</small>' if m.get('role') else ''),_e(m.get('element'))]
    cells += [_e(m.get(k)) for k in ("kind", "level", "pp", "power", "priority")]
    cells += [hit or "—", _e(m.get("crit")),origin,_tags(m)]
    return "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"


def _stats(record):
    result = []
    stats, extra = record.get("stats") or {}, record.get("bonus") or {}
    for k in DIMS:
        v = extra.get(k)
        add = f"{v:+}" if isinstance(v, (int, float)) else "—"
        result.append(f"<div><small>{k}</small><b>{_e(stats.get(k))}</b><small>额外 {add}</small></div>")
    label='含加成' if record.get('bonus_source') else '仅基础值'
    result.append(f'<div><small>总能力值</small><b>{_e(record.get("total"))}</b><small>{label}</small></div>')
    return '<div class="stats">' + "".join(result) + "</div>"


def _entry(r, excluded, practice):
    uid, name = r.get("id"), r.get("name")
    skills, souls = r.get("skills") or [], r.get("souls") or []
    terms = [name, uid]
    for item in skills + souls:
        terms.extend([item.get("name"), item.get("id"), item.get("kind")])
        terms.extend(item.get("tags") or [])
        terms.extend(item.get("mentions") or [])
    terms = _e(" ".join(str(x) for x in terms if x is not None))
    indexes, ranks = [], []
    for key in ("season", "month"):
        slot = (r.get("ranks") or {}).get(key) or {}
        a, b = slot.get("appearance_rank"), slot.get("ban_rank")
        indexes.extend([a, b])
        ranks.append(f'<span class="pair"><b>{_e(a)}</b><b>{_e(b)}</b></span>')
    order = ",".join(str(v) if str(v).isdecimal() else "" for v in indexes + [uid, r.get("total")])
    warning = '<strong>零值排除</strong>' if str(uid) in excluded else ""
    soul_rows = ""
    for s in souls:
        origin='Wiki' if s.get('tag_source')=='bwiki' else 'SeerAPI'
        keywords='、'.join(s.get('mentions') or [])
        soul_rows+=f'<div class="soul">{_ref("魂印",s)} {_tags(s)} <small>标签来自 {origin}</small></div>'
        if keywords:soul_rows+='<small>原文涉及　'+_e(keywords)+'（关键词提取，仅供检索）</small>'
    selected=practice.get('selected',[])
    rows = "".join(_skill(m,selected) for m in skills) or '<tr><td colspan="10">未收录技能数值</td></tr>'
    training=('<p><b>练习映射</b>　'+_e(practice['name'])+'　·　'+_e(practice['trait'])+'　·　'+
              _e(' / '.join(practice['moves']))+'</p>') if practice else '<p>基础值为零，只供核对。</p>'
    notes=[]
    for item in r.get('stat_notes',[]):
        notes.append(f"{item['key']}在页面显示为 {item['view']}，采用与基础合计一致的 Wiki 模板值 {item['template']}")
    for m in skills:
        for field,val in m.get('reference',{}).items():
            label={'crit':'参考暴击','kind':'攻击类型','name':'名称','power':'威力','pp':'PP','accuracy':'参考命中'}.get(field,field)
            notes.append(f"技能 #{m['id']} 的{label}在补充表中为 {val}，采用 Wiki 值 {m[field]}")
    for s in souls:
        if s.get('reference_tags'):
            notes.append(f"魂印 #{s['id']} 的标签有差异，采用 Wiki 分类。补充表标记为 "+'、'.join(s['reference_tags']))
    warning_lines=''.join('<p><strong>来源差异</strong> '+_e(note)+'</p>' for note in notes)
    return f"""<details data-q="{terms}" data-id="{_e(uid)}" data-order="{order}" data-zero="{int(bool(warning))}">
<summary class="grid">
<span class="name"><b>{_e(name) if name else '名称待核对'}</b><small>#{_e(uid)}</small>{warning}</span>
{''.join(ranks)}<span class="sum">{_e(r.get("total"))}</span><span class="arrow" aria-hidden="true">⌄</span>
</summary>
<div class="inside">
<div class="source"><span>精灵原页　{_ref("精灵", r)}　{_e(r.get("element"))}</span><small>Wiki 修订号 {_e(r.get("revision"))}</small></div>
{_stats(r)}
{training}
{warning_lines}
<h2>魂印 <small>{len(souls)} 条</small></h2>
{soul_rows or '<p>本条资料未收录魂印。</p>'}
<h2>技能 <small>{len(skills)} 条</small></h2>
<div class="scroll" tabindex="0" role="region" aria-label="技能数值表，可横向滚动">
<table><thead><tr><th>技能 / 编号</th><th>属性</th><th>类别</th><th>等级</th><th>PP</th><th>威力</th><th>先制</th><th>参考命中</th><th>参考暴击</th><th>数值来源</th><th>效果标签</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p>“取值”表示该技能的数值用于练习攻击。技能名称链接至 Wiki。100% 参考命中与必中标记分别记录。标签只作分类，点击编号核对原文。</p>
</div></details>"""


def render(records, summary):
    """返回完整 HTML 字符串。可从 summary['date'] 或 summary['snapshot_date'] 读取榜单日期。"""
    records = list(records)
    excluded = {str(i) for i in summary.get("excluded_zero") or []}
    count = len(records)
    ns = sum(len(r.get("skills") or []) for r in records)
    nt = sum(len(r.get("souls") or []) for r in records)
    date = summary.get("date") or summary.get("snapshot_date")
    date = " · " + _e(date) if date else ""
    eligible = _e(summary.get("eligible"))
    header = f"""<header><small>国服竞技 · 全段位{date}</small>
<h1>双榜精灵资料核对</h1>
<p>共 <b>{count}</b> 只精灵　<b>{ns}</b> 条技能记录　<b>{nt}</b> 条魂印记录　<b>{eligible}</b> 组可用数值</p>
</header>
<aside><b>数据来源</b>　名单来自<a href="https://seerinfo.yuyuqaq.cn/peak/snapshot">巅峰快照</a>，六维、技能数值和魂印分类来自<a href="https://wiki.biligame.com/seer/精灵图鉴">赛尔号 Wiki</a>。编号、效果索引和标签另参考 <a href="https://github.com/plinian/seer-player">seer-player</a> 与 <a href="https://github.com/SeerAPI/config-sources">SeerAPI</a>。模拟器使用简化规则，详情中标出实际采用的攻击样本。</aside>"""
    mapped=summary.get('practice',{})
    return (_TOP + header + _TOOLS + "".join(_entry(r, excluded, mapped.get(r['id'],{})) for r in records) + _END)


_TOP = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>国服竞技 · 双榜精灵资料核对</title>
<style>
*{box-sizing:border-box}
:root{--ink:#173446;--sub:#506975;--teal:#00685d;--line:#dbe5e8}
body{margin:0;background:#f1f5f5;color:var(--ink);font:15px/1.5 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1080px,96%);margin:24px auto 60px}
header{background:#14394a;color:white;padding:18px 24px;border-radius:14px}
header small{color:#a0ebd5;font-weight:600}h1{margin:2px 0 5px;font-size:clamp(22px,3vw,29px)}
header p{margin:0;color:#d8ecef}header b{color:white}
aside{font-size:14px;color:var(--sub);padding:13px 2px 2px}aside b{color:var(--teal)}
a,a small{color:var(--teal);text-underline-offset:3px}
nav,.soul,.source{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
nav{margin:15px 0 6px}
button,input,select{font:inherit;color:inherit;background:white;border:1px solid #c5d5d8;border-radius:8px;padding:8px 10px;min-width:0}
input{width:340px;max-width:100%}button{cursor:pointer}button:hover{background:#e1f4f0}
:focus-visible{outline:3px solid #009c88;outline-offset:1px}
small,#count,.inside p,#empty{color:var(--sub);font-size:13px}
#count{margin-left:auto;white-space:nowrap}#empty{text-align:center;padding:22px}
[hidden]{display:none!important}
.board{background:white;border:1px solid var(--line);border-radius:12px;margin-top:10px}
.grid{display:grid;grid-template-columns:minmax(0,1.5fr) 1fr 1fr .56fr 20px;align-items:center;gap:6px;text-align:center;padding:10px 18px}
.grid>:first-child{text-align:left}
.head{position:sticky;top:0;z-index:2;background:#e3eef0;color:#2a4c5a;border-radius:12px 12px 0 0;font-size:13px;font-weight:600;padding-block:8px}
.pair{display:grid;grid-template-columns:1fr 1fr}
.grid>:nth-child(2),.grid>:nth-child(3){border-left:1px solid var(--line)}
.head .pair{font-weight:400;font-size:12px}
details{border-top:1px solid var(--line);scroll-margin-top:64px}
summary{cursor:pointer;list-style:none}summary::-webkit-details-marker{display:none}
summary:hover,details[open] summary{background:#eaf7f3}
.name{display:flex;gap:6px;flex-wrap:wrap;align-items:center;overflow-wrap:anywhere}
.name b{font-size:15px}strong{font-size:11px;color:#94380e;background:#fff1d7;padding:2px 5px;border-radius:4px}
.sum{color:var(--teal);font-weight:650}.arrow{font-size:18px}details[open] .arrow{transform:rotate(180deg)}
.inside{padding:14px 18px;border-top:1px solid var(--line)}
.source{justify-content:space-between}
.stats{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));background:#f2f6f8;border-radius:9px;padding:11px 4px;margin-top:12px;text-align:center;row-gap:8px}
.stats b{display:block;font-size:18px}.stats small{display:block;font-size:12px}
.stats div:last-child b{color:var(--teal)}
h2{font-size:16px;margin:15px 0 6px}h2 small{font-weight:400}
.soul{margin:6px 0;gap:6px}
em{display:inline-block;font-size:12px;font-style:normal;background:#e5f2ef;color:#18554a;border-radius:5px;padding:2px 6px;margin:1px}
.scroll{overflow:auto;max-height:465px}
table{border-collapse:collapse;width:100%;font-size:14px;text-align:left}
th,td{padding:7px 9px;white-space:nowrap;border-bottom:1px solid #e6edef}
th{background:#edf4f7;position:sticky;top:0;z-index:1}td:last-child{white-space:normal;min-width:160px}
tbody tr:hover{background:#f7fbfa}.inside p{margin:10px 0 0}
@media(max-width:700px){
 main{margin-top:10px;width:95%}header{padding:14px}header p{font-size:13px}
 nav{gap:6px;font-size:14px}input{width:100%;font-size:16px}#count{margin-left:0}
 .grid{padding:8px;gap:3px;grid-template-columns:minmax(0,1.6fr) 1fr 1fr 14px;font-size:13px}
 .sum{display:none}.name{display:grid;gap:0}.name b{font-size:14px}.name small{font-size:12px}
 .inside{padding:10px}.stats{grid-template-columns:repeat(4,1fr)}
}
</style></head><body><main>"""

_TOOLS = """<nav id="tools" hidden>
<input type="search" id="q" aria-label="搜索精灵、技能、魂印或效果" placeholder="精灵、技能、魂印、标签或 #精灵编号">
<select id="order" aria-label="排序">
<option value="0">总榜出场排名</option><option value="1">总榜禁场排名</option>
<option value="2">月榜出场排名</option><option value="3">月榜禁场排名</option>
<option value="4">图鉴编号升序</option><option value="5">总能力值降序</option><option value="-1">原始顺序</option></select>
<select id="filter" aria-label="数值筛选"><option value="">全部记录</option><option value="0">排除零值</option><option value="1">仅看零值</option></select>
<button id="reset">重置</button><span id="count" aria-live="polite"></span></nav>
<small>点任意行查看详情。两榜按名次展示，横线表示缺少资料。零值项保留供核查，未纳入数值训练。</small>
<div class="board"><div class="grid head"><span>精灵 / 编号</span>
<span>赛季总榜<span class="pair"><span>出场</span><span>禁场</span></span></span>
<span>赛季月榜<span class="pair"><span>出场</span><span>禁场</span></span></span>
<span class="sum">总能力值</span><span></span></div>
<div id="list">"""

_END = r"""</div><p hidden id="empty">未找到匹配的精灵，请更换关键词或筛选条件。</p></div></main>
<script>
'use strict';
const el=k=>document.getElementById(k);
const norm=s=>s.normalize('NFKC').toLowerCase().trim();
const rows=Array.from(document.querySelectorAll('details'),(node,i)=>({
 node,i,q:norm(node.dataset.q),id:node.dataset.id,
 keys:node.dataset.order.split(',').map(x=>x===''?null:Number(x))
}));
function sortRows(){
 const k=Number(el('order').value);
 rows.sort((a,b)=>{
   if(k===-1)return a.i-b.i;
   const x=a.keys[k],y=b.keys[k];
   if(x===null||y===null)return Number(x===null)-Number(y===null)||a.i-b.i;
   return (k===5?y-x:x-y)||a.i-b.i;
 });
 el('list').replaceChildren(...rows.map(r=>r.node));
}
function search(){
 const words=norm(el('q').value).split(/\s+/), filter=el('filter').value;
 let n=0;
 for(const r of rows){
   const match=words.every(w=>w.startsWith('#')?r.id===w.slice(1):r.q.includes(w));
   r.node.hidden=!match||!!filter&&r.node.dataset.zero!==filter;
   if(!r.node.hidden)n++;
 }
 el('empty').hidden=n!==0;
 el('count').textContent='显示 '+n+' / '+rows.length;
}
el('q').oninput=search;
el('filter').onchange=search;
el('order').onchange=sortRows;
el('reset').onclick=()=>{
 el('q').value='';el('order').value='0';el('filter').value='';
 for(const r of rows)r.node.open=false;
 sortRows();search();
};
el('tools').hidden=false;
sortRows();search();
</script></body></html>"""
