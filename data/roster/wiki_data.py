"""小批量读取公开图鉴的事实字段，不保存技能、魂印的正文或图片。"""
import re, json, sys, time, argparse, subprocess, html
from pathlib import Path
from urllib.parse import quote

BASE=Path(__file__).resolve().parent
DIMS=['攻击','防御','特攻','特防','速度','体力']
HOST='https://wiki.biligame.com'
AGENT='LanyuStudy/1.0 (statistical analysis, limited public pages)'
def url_for(i):
    return HOST+'/seer/'+quote('精灵:'+str(int(i)),safe=':')
def plain(s):
    return re.sub(r'\s+','',html.unescape(re.sub('<[^>]+>','',s)))
def find(regex,s):
    m=re.search(regex,s,re.S)
    if not m: raise ValueError('找不到预期字段 '+regex[:45])
    return m[1]
def integer(s):
    if not re.fullmatch(r'-?[0-9]+',s):raise ValueError('需要整数，收到 '+repr(s))
    return int(s)
def parse(raw,item):
    uid,name,month,article=item
    title=find(r'<title>(.*?)_精灵图鉴-',raw)
    pageid=int(find(r'"wgPageName":"精灵:(\d+)"',raw))
    rev=int(find(r'"wgRevisionId":(\d+)',raw))
    if title!=name or uid!=pageid:raise ValueError(f'编号或名称不符，期望 {uid} {name}，收到 {pageid} {title}')
    part=find(r'id="种族值"(.+?)id="属性克制"',raw)
    stats,bonus={},{}
    for k,v in re.findall(r'<div class="attname">([^<]+)</div>\s*<div class="att-val">(.*?)</div>',part,re.S):
        if k not in DIMS or k in stats: raise ValueError('种族值字段变化 '+str(k))
        m=re.fullmatch(r'(\d+)(?:\+(\d+))?',plain(v))
        if not m:raise ValueError('种族值无法解析 '+plain(v))
        stats[k]=int(m[1]);bonus[k]=int(m[2] or '0')
    total=int(find(r'class="nlz-val">\s*(\d+)',part))
    if set(stats)!=set(DIMS) or sum(stats.values())+sum(bonus.values())!=total:
        raise ValueError('六项种族值和加成与页面总值不一致')
    table=find(r'<table[^>]+class="qnzl_character_talent_table"[^>]*>(.*?)</table>',raw)
    wanted=['技能名称','技能类型','学习等级','次数','威力','先制','参考命中率','参考暴击']
    headers=[plain(v) for v in re.findall(r'<th\b[^>]*>(.*?)</th>',table,re.S)]
    if not set(wanted)<=set(headers):raise ValueError('技能表头变化')
    skills=[]
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>',table,re.S):
        td=re.findall(r'<td\b[^>]*>(.*?)</td>',tr,re.S)
        if not td:continue
        if len(td)!=len(headers):raise ValueError('技能表列数变化')
        cols=dict(zip(headers,td))
        skill_id=int(find(r'title="技能:(\d+)"',cols['技能名称']))
        kind,level,pp,power,priority,acc,crit=[plain(cols[h]) for h in wanted[1:]]
        hit=re.search(r'(\d+)(?:%|$)',acc)
        row=dict(id=skill_id,kind=kind,level=integer(level),pp=integer(pp),power=integer(power),
                 priority=integer(priority),accuracy=int(hit[1]) if hit else None,sure='必中' in acc,
                 crit=crit if crit and crit!='--' else None)
        if row['accuracy'] is not None and row['accuracy']>100 or row['pp']<0 or row['power']<0:
            raise ValueError('技能数值越界')
        skills.append(row)
    if not skills:raise ValueError('技能表为空')
    soul_section=find(r'id="专属魂印"(.+?)<h2',raw)
    souls=[]
    for block in soul_section.split('<div class="resp-tab-content"')[1:]:
        match=re.search(r'title="魂印:(\d+)"',block)
        if not match:continue
        marks=find(r'魂印[^<]*效果</span></h3>(.*?)(?:<p\b|</div>\s*\n</div>)',block)
        tags=[plain(t) for t in re.findall(r'<div style="[^"]*background:[^"]*">([^<]{1,20})</div>',marks)]
        souls.append(dict(id=int(match[1]),tags=list(dict.fromkeys(tags))))
    if not souls:raise ValueError('未找到有效魂印编号')
    return dict(id=uid,name=name,url=url_for(uid),revision=rev,source='https://www.233leyuan.com/post-detail/'+article,
                period=month,stats=stats,bonus=bonus,total=total,skills=skills,souls=souls)
def read_url(url):
    # 固定 HTTPS 主机，无登录、无 Cookie，不跟随外链。
    buf=subprocess.check_output(['curl','-fsS','--max-time','30','--max-filesize','3000000','-A',AGENT,url])
    return buf.decode('utf8')
def crawl(seed,offline=None):
    if len(set(r[0] for r in seed))!=len(seed):raise ValueError('编号重复')
    if offline is None:
        import urllib.robotparser
        bot=urllib.robotparser.RobotFileParser()
        bot.parse(read_url(HOST+'/robots.txt').splitlines())
    records=[]
    for item in seed:
        uid,name,_,_=item
        link=url_for(uid)
        if offline is None:
            if not bot.can_fetch(AGENT,link):raise ValueError('robots.txt 未允许读取 '+link)
            time.sleep(max(2,bot.crawl_delay(AGENT) or 0))
            raw=read_url(link)
        else:raw=(offline/(str(uid)+'.html')).read_text(encoding='utf8')
        r=parse(raw,item);records.append(r)
        print(name,'六维合计',r['total'],'技能条目',len(r['skills']),'魂印版本',len(r['souls']),flush=True)
    return records

def save(folder,records):
    if __package__:
        from .report import render
        from .build_profiles import profiles
    else:
        from report import render
        from build_profiles import profiles
    rules,summary=profiles(records)
    folder.mkdir(exist_ok=False,parents=True)
    for name,obj in [('facts.json',records),('profiles.json',rules),('summary.json',summary)]:
        (folder/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    (folder/'图鉴数值核对.html').write_text(render(records),encoding='utf8')
    print('输出目录',folder)
    print('资料行',len(records),'技能数值行',sum(len(r['skills']) for r in records),'魂印版本数',sum(len(r['souls']) for r in records))
if __name__=='__main__':
    p=argparse.ArgumentParser(description='一次读取首批精灵的公开数值。输出到新目录，不覆盖已有资料。')
    p.add_argument('--offline',type=Path,help='本地已保存的编号.html 测试目录')
    p.add_argument('--out',type=Path,required=True,help='新目录')
    p.add_argument('--seed-file',type=Path,default=BASE/'seed.json')
    a=p.parse_args()
    try:
        if a.out.exists():raise ValueError('目录已存在，请换一个输出路径')
        rows=crawl(json.loads(a.seed_file.read_text(encoding='utf8')),a.offline)
        save(a.out,rows)
    except (ValueError,KeyError,IndexError,OSError,subprocess.CalledProcessError) as ex:sys.exit('未更新已有资料。'+str(ex))
