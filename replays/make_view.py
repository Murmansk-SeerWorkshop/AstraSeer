"""生成没有外部依赖的回放核对页。可给新批次生成独立核对页。"""
from pathlib import Path
from collections import defaultdict
from argparse import ArgumentParser
import json
ROOT=Path(__file__).resolve().parent

def read(p):return json.loads(p.read_text(encoding='utf8'))
def lines(p):
    return [json.loads(l) for l in p.read_text(encoding='utf8').splitlines() if l.strip()] if p.is_file() else []

def render(dirs):
    parts=[];games=[];timeline=[];used=set();known=set()
    facts=read(ROOT.parent/'data/roster/ranked120/facts.json')
    units={d['id']:d['name'] for d in facts}
    skills={s['id']:s['name'] for d in facts for s in d['skills']}
    for folder in dirs:
        parts.extend(read(folder/'sources.json'))
        maps={};lists=defaultdict(list)
        gg=read(folder/'games.json')
        for g in gg:
            if g['game'] in known:raise ValueError('对局编号冲突，请单独生成页面。')
            known.add(g['game']);maps[g['game']]=g
            g['loose']=[]
        games.extend(gg)
        for r in lines(folder/'turns.jsonl'):
            tr=[r['game'],r['turn'],r['code'],r['ref'],r['n_frames'],r['n_clear'],r['state'],r['banners'],r['transition'],[],None,[]]
            lists[r['game']].append(tr)
            timeline.append(tr)
        for r in lines(folder/'panels.jsonl'):
            lists[r['game']][r['turn']-1][10]=[r['visible_bar_slots'],r['defeat_mark_slots']]
        for r in lines(folder/'cues.jsonl'):
            entry=lists[r['game']][r['turn']-1]
            entry[9].append({k:v for k,v in r.items() if k not in ('action','split','part','bvid','frame','second','turn','game')})
        for r in lines(folder/'auto_strips.jsonl'):
            lists[r['game']][r['turn_hint']-1][11].append(r)
        for r in lines(folder/'banners.jsonl'):
            if r['turn_hint'] is None:maps[r['game']]['loose'].append(r)
        for r in lines(folder/'banners.jsonl')+lines(folder/'auto_strips.jsonl'):used.add(r['skill_candidate'])
    if not timeline:raise ValueError('没有可核对的时间线。')
    main=dirs==[ROOT,ROOT/'holdout']
    doc=dict(parts=parts,games=games,timeline=timeline,units=units,skills={k:skills[k] for k in sorted(used) if k in skills},
          test=read(ROOT/'validation.json') if main else None,
          transfer=read(ROOT/'holdout/结果.json') if main else None,
          pool=read(ROOT/'观察名单.json') if main else None,probe=read(ROOT/'头像变化检验.json') if main else None)
    template=(ROOT/'viewer.html.in').read_text(encoding='utf8')
    content=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    for src,dst in [('<',r'\u003c'),('>',r'\u003e'),('&',r'\u0026')]:content=content.replace(src,dst)
    return template.replace('@@DATA@@',content)

if __name__=='__main__':
    ap=ArgumentParser(description=__doc__)
    ap.add_argument('--data',type=Path,help='预览提取工具生成的新目录')
    ap.add_argument('-o','--out',type=Path)
    args=ap.parse_args()
    dirs=[args.data.resolve()] if args.data else [ROOT,ROOT/'holdout']
    target=args.out or dirs[0]/'逐回合核对.html'
    if args.data and target.exists():ap.error('目标文件已存在。')
    target.write_text(render(dirs),encoding='utf8')
    print('核对页已生成',target)
