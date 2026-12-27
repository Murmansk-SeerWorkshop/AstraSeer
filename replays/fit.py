"""Estimate coarse battle statistics using public preview observations, without identifying player accounts."""
import argparse, sys, json, random, statistics as st
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT))
from legacy import arena
from legacy.learn import rank, sample_ranked
REF=ROOT/'data/rules/default'
def read(path):
    return json.loads(path.read_text(encoding='utf8'))
def rows(split):
    return [r for r in (json.loads(l) for l in (HERE/'pairs.jsonl').read_text(encoding='utf8').splitlines()) if r['split']==split]
def stats(pairs):
    samples=[(it[k],it[k+'_next'],it[k+'_change']) for it in pairs for k in ('L','R')]
    fixed=[b-a for a,b,c in samples if not c]
    if not samples or not fixed:raise ValueError('没有可比较的连续状态')
    return dict(n=len(pairs),changes=sum(bool(c) for a,b,c in samples)/len(samples)*100,
        hp=sum(a for a,b,c in samples)/len(samples),
        dual=sum(r['L_change'] and r['R_change'] for r in pairs)/len(pairs)*100,
        rise=sum(d>3 for d in fixed)/len(fixed)*100,fall=sum(d< -3 for d in fixed)/len(fixed)*100,
        large=sum(d<=-30 for d in fixed)/len(fixed)*100,
        loss=sum(max(-d,0) for d in fixed)/len(fixed),gain=sum(max(d,0) for d in fixed)/len(fixed))
def evaluate(weights, n, seed, temperature=0., return_samples=False):
    pairs=[];dur=[];n_limit=0
    for k in range(n):
        b=arena.Battle(seed+k)
        players=[random.Random((seed+k)*2+s+60000000) for s in range(2)]
        while not b.done:
            a,b1=(sample_ranked(rank(b,s,weights),temperature,players[s]) for s in (0,1))
            act=b.front(0),b.front(1)
            record=dict(turn=b.turn,game=k,L=round(100*act[0].ratio()),R=round(100*act[1].ratio()))
            b.step(a,b1)
            if not b.done:
                for j,name in enumerate(('L','R')):
                    record[name+'_next']=round(100*b.front(j).ratio())
                    record[name+'_change']=act[j] is not b.front(j)
                pairs.append(record)
        dur.append(b.turn)
        n_limit+=int(b.turn>=arena.RULES['turn_limit'])
    measure=stats(pairs)
    measure.update(median_turns=st.median(dur),limit_pct=n_limit/n*100,tail_pct=sum(t>=48 for t in dur)/n*100)
    return (measure,pairs) if return_samples else measure

KEYS=('changes','hp','dual','rise','fall','large','loss','gain')
LABELS=('单侧头像改变','起点平均体力条','双方头像同时改变','留场净上升 > 3','留场净下降 > 3','留场净下降 ≥ 30','留场平均下降量','留场平均上升量')
BOUNDS=dict(blank=(0.,.26),heavy=(.12,.36),regular_scale=(.5,1.15),heavy_scale=(2.0,4.75),spread=(.0,1.),
            recover_p=(.18,.82),recover_frac=(.13,.60),temperature=(.08,.90))

def gap(pred,target):
    return sum(abs(pred[k]-target[k]) for k in KEYS)/len(KEYS)

def objective(pred,target):
    # 极端拖局会扭曲留场比例。最高可辨回合是下界，只作弱约束。
    return gap(pred,target)+.07*abs(pred['median_turns']-target['median_turns'])+.056*abs(pred['tail_pct']-target['tail_pct'])

def observed(split):
    pairs=rows(split)
    games=[x for x in read(HERE/'games.json') if x['split']==split]
    ds=[g['observed_max'] for g in games if not g['clipped_end']]
    return dict(stats(pairs),games=len(games),with_pairs=len({j['game'] for j in pairs}),duration_n=len(ds),median_turns=st.median(ds),
                tail_pct=sum(x>=48 for x in ds)/len(ds)*100)

def run_candidate(weights,params,n,seed):
    case=dict(params)
    temp=case.pop('temperature')
    arena.apply_observation(case)
    return evaluate(weights,n,seed,temp)

def fit():
    """只按 8、9 月汇总选参，固定抽样顺序与种子以便复测。"""
    target=observed('fit')
    arena.set_rules(REF/'profiles.json')
    weights=read(REF/'weights.json')
    rng=random.Random(18328)
    history=[]
    def trial(params,n,seed):
        metrics=run_candidate(weights,params,n,seed)
        value=objective(metrics,target)
        history.append({'params':params,'games':n,'seed':seed,'objective':value,'measure':metrics})
        return value,params
    def search(parent,scale):
        ret={}
        for k,(lo,hi) in BOUNDS.items():
            t=rng.uniform(lo,hi) if parent is None else rng.gauss(parent[k],scale*(hi-lo))
            ret[k]=round(min(hi,max(lo,t)),3)
        return ret
    def best(seq):return sorted(seq,key=lambda x:x[0])
    group=best([trial(search(None,1),63,231000) for _ in range(80)])
    for i,scale in enumerate([.16,.095,.055,.035]):
        keep=[j[1] for j in group[:8]]
        new=keep+[search(rng.choice(keep),scale) for _ in range(40)]
        group=best([trial(params,105,241000+i*500) for params in new])
        print('阶段',i+1,round(group[0][0],3),group[0][1],flush=True)
    group=best([trial(params,370,261000) for _,params in group[:14]])
    winner=min(history[-14:],key=lambda h:h['objective'])
    print('最终参数',winner['params'],winner['measure'])
    selected=winner['params'].copy()
    temp=selected.pop('temperature')
    return dict(version='preview-v1',reference='practice-v3',fit_dates=['2026-08-14','2026-08-23','2026-09-25'],
                team_size=6,turn_limit=50,fit_pairs=target['n'],temperature=temp,parameters=selected,search_evaluations=len(history)),history

def save(target,value):
    target.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')

def train_command(target):
    target.mkdir(parents=True,exist_ok=False)
    config,history=fit()
    save(target/'calibration.json',config)
    save(target/'search.json',history)

def bootstrap(simulations,target,draws=2000):
    """固定模拟结果，按局重采待检回放。区间仅反映抽取这批对局带来的波动。"""
    groups={}
    for r in target:groups.setdefault(r['game'],[]).append(r)
    groups=list(groups.values())
    rng=random.Random(273004)
    series={k:[] for k in simulations}
    for _ in range(draws):
        val=stats([x for block in rng.choices(groups,k=len(groups)) for x in block])
        for k,m in simulations.items():series[k].append(gap(m,val))
    def ci(a):
        b=sorted(a)
        return [b[int(len(b)*.025)],b[int(len(b)*.975)-1]]
    return dict(draws=draws,seed=273004,groups=len(groups),gap_intervals={k:ci(v) for k,v in series.items()},
                improvement_vs_6=ci([a-b for a,b in zip(series['base6'],series['calibrated'])]),
                improvement_vs_6_temperature=ci([a-b for a,b in zip(series['soft6'],series['calibrated'])]))

def validate(config,n=2000,seed=601000):
    weights=read(REF/'weights.json')
    sims={}
    arena.set_rules(REF/'profiles.json')
    sims['base3']=evaluate(weights,n,seed)
    arena.RULES.update(team_size=6,turn_limit=50)
    sims['base6']=evaluate(weights,n,seed)
    sims['soft6']=evaluate(weights,n,seed,config['temperature'])
    arena.apply_observation(config['parameters'])
    sims['calibrated']=evaluate(weights,n,seed,config['temperature'])
    arena.set_rules(None)
    observed_sets={k:observed(k) for k in ('fit','holdout')}
    obs=rows('holdout')
    auxiliary={'timer_both':stats([r for r in obs if r['phase']==r['next_phase']=='timer']),
               'fit_by_day':{d:stats([r for r in rows('fit') if r['date']==d]) for d in config['fit_dates']}}
    errors={k:{m:gap(v,t) for m,v in sims.items()} for k,t in observed_sets.items()}
    auxiliary['timer_both_gaps']={m:gap(v,auxiliary['timer_both']) for m,v in sims.items()}
    return dict(config=config,sim_seed=seed,games_per_variant=n,metrics=KEYS,labels=LABELS,observed=observed_sets,
                simulated=sims,mae=errors,bootstrap=bootstrap(sims,obs),sensitivity=auxiliary)

def summary(r):
    print('10 月留出集 · 每组模拟',r['games_per_variant'],'局')
    for k,v in r['mae']['holdout'].items():
        print({'base3':'原版三对三','base6':'六对六','soft6':'六对六加动作采样','calibrated':'完整校准'}[k],f'八项平均绝对差 {v:.2f} 个百分点')
    print('各项依次为 10 月观测 / 原六对六 / 完整校准')
    for k,title in zip(KEYS,LABELS):
        print(title,*(round(a[k],2) for a in (r['observed']['holdout'],r['simulated']['base6'],r['simulated']['calibrated'])))
    print('头像变化包括补位。以上衡量整体分布，不能据此判断单招或胜率。')

def main():
    ap=argparse.ArgumentParser(description='根据 8、9 月的连续状态重新拟合，或复核 10 月的留出结果。')
    ap.add_argument('--refit',type=Path,metavar='新目录',help='重新搜索参数，在新目录保存参数和全部试验')
    ap.add_argument('--config',type=Path,default=HERE/'calibration.json',help='已选定的参数文件')
    ap.add_argument('--evaluate',type=Path,metavar='新文件',help='使用所选参数重新评估，写入新 JSON 文件')
    ap.add_argument('--games',type=int,default=2000,help='重算时每个对照的模拟局数')
    args=ap.parse_args()
    if args.games<10 or args.games>20000:ap.error('局数范围为 10 至 20000。')
    if args.evaluate and args.evaluate.exists():ap.error('评估文件已存在，请指定新文件。')
    if args.evaluate and args.refit and args.evaluate.resolve() in {(args.refit/k).resolve() for k in ['calibration.json','search.json']}:
        ap.error('请将评估结果另存到不同文件名。')
    if args.refit:
        if args.refit.exists():ap.error('训练目录已存在，请指定新目录。')
        train_command(args.refit)
        args.config=args.refit/'calibration.json'
    if args.evaluate:
        result=validate(read(args.config),args.games)
        save(args.evaluate,result)
        summary(result)
    elif not args.refit:
        summary(read(HERE/'validation.json'))

if __name__=='__main__':main()
