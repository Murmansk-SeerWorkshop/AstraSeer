"""把编译结果渲染为可独立使用的离线核对页。"""
from html import escape
from collections import Counter

def esc(x):
    return escape(str(x), quote=True)

def render(audit):
    s = audit['summary']
    groups = []
    active = Counter()
    for row in audit['entries']:
        items = [row['passive'], *row['skills']]
        lines = []
        state = []
        if row['versions']>1:
            state.append('versions')
        if not row['passive']['lines']:
            state.append('nopassive')
        if any(item.get('skill_ref') is not None and not item['lines'] for item in row['skills']):
            state.append('missing')
        if any(item['method']=='手动' for item in items):
            state.append('edited')
        active.update(state)
        for item in items:
            is_passive = item['slot']=='被动'
            name = '版本 {}/{}'.format(row['version'],row['versions']) if is_passive else item['name']
            ref = row['passive_ref'] if is_passive else item.get('skill_ref')
            label = '魂印' if is_passive else '技能'
            marks = f'<small>{label}编号 {esc(ref)}</small>' if ref is not None else '<small>基础动作</small>'
            description = '<br>'.join(esc(t) for t in item['lines'])
            if not description:
                description = '<span class="empty">无附加规则</span>'
            kind = 'on' if item['lines'] else 'off'
            lines.append(f'<div class="line"><b>{esc(item["slot"])}</b><div>{esc(name)}{marks}</div><span class="{kind}">{esc(item["method"])}</span><div>{description}</div></div>')
        n = sum(len(item['lines']) for item in items)
        groups.append(f'<article data-flags="{" ".join(state)}"><h2>{esc(row["training_name"])}<small>共 {n} 条附加规则</small></h2>{"".join(lines)}</article>')
    options = [(key,name,active[key]) for key,name in [('missing','有取值攻击缺少附加规则'),('nopassive','无被动规则'),('versions','有多个被动版本'),('edited','含自定义修改')]]
    options = ''.join(f'<option value="{key}">{name} · {count}</option>' for key,name,count in options)
    cards = ''.join(f'<div><strong>{esc(s[key])}</strong>{name}</div>' for key,name in [('active','可用样本'),('numeric_attacks','图鉴取值攻击'),('move_slots','有附加规则的技能位'),('passive_slots','有被动规则的样本')])
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>练习规则核对 · 岚屿演练场</title><style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f6;color:#163039;font:15px/1.55 system-ui,"PingFang SC",sans-serif}
header{background:#112f36;color:white;padding:34px 0 30px}main,section{width:min(1080px,92%);margin:auto}
header span{letter-spacing:.12em;font-size:13px;color:#98dbcb}h1{margin:4px 0 8px;font-size:30px}
p{margin:0 0 20px;color:#d2e0df;max-width:880px}aside{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
aside div{border-top:1px solid #49717a;padding-top:12px;color:#c2d4d8;font-size:14px}strong{color:white;display:block;font-size:27px}
nav{display:flex;align-items:center;gap:12px;position:sticky;top:0;background:#f3f6f6;padding:18px 0}
input,select,button{font:inherit;border:1px solid #c8d5d9;background:white;border-radius:8px;min-height:42px;padding:6px 12px;color:#163039}
input{flex:1;min-width:160px}button{cursor:pointer}output{color:#486168;min-width:95px;text-align:right}
article{background:white;border:1px solid #dae3e4;border-radius:12px;margin-bottom:20px;overflow:hidden}
h2,.line{margin:0;padding:12px 20px}h2{font-size:18px;display:flex;justify-content:space-between;align-items:center;background:#e2efee}
small{display:block;font-size:13px;color:#546a71;font-weight:400}.line{display:grid;grid-template-columns:78px 210px 138px auto;align-items:center;border-top:1px solid #e8eeee;gap:8px}
.line b{font-size:14px}.on,.off{justify-self:start;border-radius:5px;font-size:13px;padding:2px 8px}.on{background:#dff4e9;color:#145b4c}.off{background:#eff2f3;color:#576b70}.empty{color:#607176}
footer{color:#576b70;margin:0 0 30px}article[hidden]{display:none}
@media(max-width:780px){nav{flex-wrap:wrap;gap:6px;padding:10px 0}input{flex-basis:100%}select{min-width:0;flex:1}output{min-width:0;font-size:13px}
aside{grid-template-columns:1fr 1fr}.line{grid-template-columns:52px 1fr auto;padding:12px}.line>:last-child{grid-column:2/-1}.line>:nth-child(2){overflow-wrap:anywhere}h2{padding:10px 12px}}
</style>
<header><section><span>岚屿演练场　 /　 事件实验</span><h1>练习规则核对</h1>
<p>这里显示模拟器实际执行的附加规则。默认按通用标签匹配原创模板，概率、数值和触发条件均为练习设定。未匹配的位置保留基础动作。可用菜单 9 对照图鉴编号。</p>
<aside>''' + cards + '''</aside></section></header>
<main><nav><input type="search" id="query" aria-label="搜索规则" placeholder="搜索编号或规则，如护盾、回合结束时">
<select aria-label="筛选样本" id="filter"><option value="">全部样本</option>''' + options + '''</select>
<button id="clear" type="button">清空</button><output aria-live="polite"></output></nav>
<div id="items">''' + '\n'.join(groups) + '''</div>
<footer>基础数值为零，未纳入对战的样本　''' + esc('、'.join(map(str,s['excluded'])) or '无') + '''。列表只展示本次编译的配置，修改后请在运行记录中打开新生成的核对页。</footer>
</main>
<script>
const byId=id=>document.getElementById(id);
const q=byId("query"), f=byId("filter"), total=document.querySelector("output");
const rows=Array.from(document.querySelectorAll("article"),el=>({el,text:el.textContent.toLowerCase(),flags:el.dataset.flags.split(" ")}));
function show(){
  const words=q.value.trim().toLowerCase().split(/\\s+/);
  let n=0;
  for(const row of rows){
    const visible=(!f.value||row.flags.includes(f.value))&&words.every(w=>row.text.includes(w));
    row.el.hidden=!visible;
    if(visible)n++;
  }
  total.textContent=n? n+" / "+rows.length+" 组":"没有匹配项";
}
function refresh(){show();if(document.querySelector("nav").getBoundingClientRect().top<=0)window.scrollTo(0,document.querySelector("main").offsetTop)}
q.addEventListener("input",refresh);
f.addEventListener("change",refresh);
byId("clear").addEventListener("click",()=>{q.value="";f.value="";refresh();q.focus()});
show();
</script></html>'''
