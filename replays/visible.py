"""仅根据 8、9 月画面出现的候选编号提供一个可选练习名单。"""
import argparse
from collections import Counter
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
def roster():
    book={r['id']:r['name'] for r in json.loads((HERE.parent/'data/roster/ranked120/facts.json').read_text(encoding='utf8'))}
    keys=set()
    examples={}
    for line in (HERE/'turns.jsonl').read_text(encoding='utf8').splitlines():
        row=json.loads(line)
        if row['split']!='fit' or not row['state']:continue
        for s in 'LR':
            uid=row['state'][s]['id_candidate']
            if uid is None:continue
            keys.add((row['game'],s,uid))
            examples.setdefault(uid,dict(game=row['game'],turn=row['turn'],side=s,bvid=row['bvid'],part=row['ref']['part'],second=row['ref']['second']))
    total=Counter(i for g,s,i in keys)
    left=Counter(i for g,s,i in keys if s=='L')
    return [dict(id=i,name=book[i],side_games=total[i],left=left[i],right=total[i]-left[i],example=examples[i])
            for i in sorted(total,key=lambda k:(-total[k],k))]

def activate(rules):
    if rules.get('stat_profile')!='preview-v1':raise ValueError('先加载六对六回放校准配置。')
    seen=roster()
    counts={r['id']:r['side_games'] for r in seen}
    units=[u for u in rules['units'] if u.get('source_id') in counts]
    if len(units)<rules['team_size']:raise ValueError('候选编号不足。')
    rules.update(units=units,observed_counts=counts,stat_profile='preview-visible-v1')

def measure(n):
    if __package__:
        from .fit import REF,arena,evaluate,read,gap,observed,stats
    else:
        from fit import REF,arena,evaluate,read,gap,observed,stats
    config=read(HERE/'calibration.json')
    arena.set_rules(REF/'profiles.json')
    arena.apply_observation(config['parameters'])
    activate(arena.RULES)
    out=evaluate(read(REF/'weights.json'),n,601000,config['temperature'])
    target=stats([json.loads(t) for t in (HERE/'holdout/pairs.jsonl').read_text(encoding='utf8').splitlines()])
    report=dict(simulated=out,games=n,seed=601000,observed_count=len(arena.RULES['units']),
                gap={s:gap(out,m) for s,m in [('fit',observed('fit')),('holdout',observed('holdout')),('external',target)]},candidates=roster())
    arena.set_rules(None)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,help='若提供新文件，另行模拟 2000 局并写入统计')
    args=p.parse_args()
    for r in roster():print(r['id'],r['name'],'按每局每侧去重',r['side_games'],'左',r['left'],'右',r['right'])
    if args.out:
        if args.out.exists():p.error('请使用新的输出路径。')
        data=measure(2000)
        with args.out.open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
        print('八项平均绝对差',data['gap'])
