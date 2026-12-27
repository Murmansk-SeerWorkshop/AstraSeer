"""按榜单 ID 校验并构建离线练习包。所有结果写入新目录。"""
import argparse
import csv
import json
import re
import sys
import time
import tempfile
import subprocess
import urllib.robotparser
from collections import Counter
from pathlib import Path

if __package__:
    from .roster_profiles import profiles, KEYS
    from .roster_report import render
    from .wiki_data import parse, plain, HOST, AGENT, read_url, url_for
else:
    from roster_profiles import profiles, KEYS
    from roster_report import render
    from wiki_data import parse, plain, HOST, AGENT, read_url, url_for

BASE=Path(__file__).resolve().parent
BUNDLE=BASE/'ranked120'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def validate(records, roster=BASE/'名单.csv'):
    with roster.open(encoding='utf-8-sig',newline='') as f:
        src=list(csv.DictReader(f))
    target={int(x['精灵ID']):x['精灵名称'] for x in src}
    if len(src)!=len(target) or len(records)!=len(target) or {r['id']:r['name'] for r in records}!=target:
        raise ValueError('名单缺失、编号重复或与图鉴名称不符')
    for r in records:
        if set(r['stats'])!=set(KEYS) or min(r['stats'].values())<0 or sum(r['stats'].values())!=r['base_total']:
            raise ValueError(f"基础值合计异常 {r['id']}")
        if set(r['bonus'])!=set(KEYS) or r['base_total']+sum(v or 0 for v in r['bonus'].values())!=r['total']:
            raise ValueError(f"加成合计异常 {r['id']}")
        for col in ('skills','souls'):
            rows=r[col]
            if not rows or len({s['id'] for s in rows})!=len(rows) or any(s['id']<=0 for s in rows):
                raise ValueError(f"{r['id']} 的 {col} 为空或编号无效")
        for m in r['skills']:
            if not m['name'] or m['kind'] not in ('属性攻击','物理攻击','特殊攻击') or min(m['pp'],m['power'],m['level'])<0:
                raise ValueError(f"技能资料异常 {m['id']}")
            if m['accuracy'] is not None and not 0<=m['accuracy']<=100:
                raise ValueError(f"技能命中率异常 {m['id']}")
    return src[0]['快照日期']

def supplement(records, pages):
    """可接收按编号保存的新增 Wiki 页面，发生编号变动时拒绝静默套用旧的机制。"""
    by_id={r['id']:r for r in records}
    count=0
    for page in sorted(pages.glob('*.html')):
        if not page.stem.isdecimal() or int(page.stem) not in by_id:continue
        r=by_id[int(page.stem)]
        raw=page.read_text(encoding='utf8')
        fresh=parse(raw,(r['id'],r['name'],'',''))
        if fresh['revision']<r['revision']:raise ValueError(f'{page} 的修订版本早于当前资料')
        names={int(i):plain(n) for i,n in re.findall(r'title="技能:(\d+)">([^<]+)</a>',raw)}
        for key in ('skills','souls'):
            new={x['id']:x for x in fresh[key]}
            if set(new)!={x['id'] for x in r[key]}:raise ValueError(f'{page} 的 {key} 编号有变化，请重核对应关系')
            for x in r[key]:
                x.update(new[x['id']])
                if key=='skills':
                    x.update(name=names[x['id']],source='bwiki',origin=r['id'],hit_source='bwiki')
                    x.pop('reference',None)
                    x.pop('skill_revision',None)
                    x['tags']=[t for t in x['tags'] if t!='必中']+(['必中'] if x['sure'] else [])
                else:
                    x['tag_source']='bwiki'
                    x.pop('reference_tags',None)
                    x.pop('mentions',None)
        r.update({k:fresh[k] for k in ('stats','bonus','total','revision')})
        r['bonus_source']='bwiki'
        r['base_total']=sum(r['stats'].values())
        r.pop('stat_notes',None)
        count+=1
    if not count:raise ValueError('没有找到按精灵编号命名的 HTML 页面')
    return count

def online(records, cache, ids):
    """单线程读取公开图鉴。缓存校验后的结构化记录，失败时只需继续未完成的编号。"""
    robot=urllib.robotparser.RobotFileParser()
    robot.parse(read_url(HOST+'/robots.txt').splitlines())
    index={r['id']:r for r in records}
    if not set(ids)<=set(index): raise ValueError('请求编号不在已核对名单内')
    cache.mkdir(exist_ok=True,parents=True)
    for uid in dict.fromkeys(ids):
        target=cache/f'{uid}.json'
        if target.is_file():
            saved=read(target)
            if saved['id']!=uid or saved['revision']<index[uid]['revision']:
                raise ValueError('缓存来源或修订号错误，请更换缓存目录')
            index[uid].update(saved)
            continue
        url=url_for(uid)
        if not robot.can_fetch(AGENT,url):raise ValueError('站点不允许读取此页')
        time.sleep(max(18,robot.crawl_delay(AGENT) or 0))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            (path/f'{uid}.html').write_text(read_url(url),encoding='utf8')
            supplement([index[uid]],path)
        tmp=target.with_suffix('.tmp')
        tmp.write_text(json.dumps(index[uid],ensure_ascii=False),encoding='utf8')
        tmp.replace(target)
        print('已核对',uid,index[uid]['name'],flush=True)

def build(records, out):
    date=validate(records)
    rules, summary=profiles(records)
    summary.update(date=date,distinct_skills=len({s['id'] for r in records for s in r['skills']}),
                   source_skills=Counter(s['source'] for r in records for s in r['skills']),
                   source_souls=Counter(s['tag_source'] for r in records for s in r['souls']),
                   unverified_bonus=[r['id'] for r in records if r.get('bonus_source') is None])
    practice={u['source_id']:dict(name=u['name'],trait=u['trait'],moves=u['moves'],
        selected=[rules['moves'][k]['source_skill_id'] for k in u['moves'] if 'source_skill_id' in rules['moves'][k]])
        for u in rules['units']}
    report=render(records,dict(summary,practice=practice))
    out.mkdir(parents=True,exist_ok=False)
    for file,data in [('facts',records),('profiles',rules),('summary',summary)]:
        (out/(file+'.json')).write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
    (out/'双榜资料核对.html').write_text(report,encoding='utf8')
    print(f"校验通过，共 {len(records)} 份资料，{summary['skills']} 条技能记录，{summary['souls']} 个魂印版本。")
    print(f"已导入 {summary['eligible']} 组非零基础值，零值待核对 {summary['excluded_zero']}。")
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=BUNDLE/'facts.json')
    group=p.add_mutually_exclusive_group()
    group.add_argument('--pages',type=Path,help='可选，已保存的编号.html 文件夹')
    group.add_argument('--wiki-cache',type=Path,help='显式启用公开图鉴更新，保存数值缓存，可续传')
    p.add_argument('--ids',type=int,nargs='+',help='可选，只更新指定的名单编号')
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    try:
        records=read(a.data)
        validate(records)
        if a.out.exists():raise ValueError('请指定新输出目录')
        if a.ids and not a.wiki_cache:raise ValueError('--ids 需要配合 --wiki-cache')
        if a.wiki_cache:online(records,a.wiki_cache,a.ids or [x['id'] for x in records])
        if a.pages:print('合并页面',supplement(records,a.pages))
        build(records,a.out)
    except (OSError,ValueError,TypeError,KeyError,IndexError,subprocess.CalledProcessError) as err:
        sys.exit('未替换原有资料。'+str(err))
