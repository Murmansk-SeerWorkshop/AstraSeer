"""只用回合号和双方血条测试右侧下轮头像变化信号。此处没有主动切换标签。"""
from pathlib import Path
import json, math, statistics, random, argparse

ROOT=Path(__file__).resolve().parent
def read(folder):
    return [json.loads(l) for l in (folder/'pairs.jsonl').read_text(encoding='utf8').splitlines() if l]

def features(turn,own,other,level):
    a,b=own/100,other/100
    x=[1.]
    if level>=1:x.extend((a-.5,b-.5,(turn-20)/25))
    if level>=2:x.extend(map(float,(a>=.99,b>=.99,turn<5,turn>=32,a<.35,b<.35)))
    if level>=3:x.extend((2*(a-.5)*(b-.5),float(turn==1),float(a>=.99 and b>=.99),float(turn>=43)))
    if level>=4:x.extend((a*(turn-15)/20,b*(turn-15)/20,float(turn<10 and b>=.99)))
    return x

def xy(r,side,level):
    other='R' if side=='L' else 'L'
    return features(r['turn'],r[side],r[other],level),int(r[side+'_change'])

def score(w,x):
    return 1/(1+math.exp(-sum(a*b for a,b in zip(x,w))))

def train(rows,sides,level):
    data=[xy(r,s,level) for r in rows for s in sides]
    w=[0.]*len(data[0][0])
    lr=2/(len(data)*max(sum(k*k for k in x) for x,y in data)/4+2)
    for _ in range(150):
        grad=[0.]+[2*v for v in w[1:]]
        for x,y in data:
            residual=score(w,x)-y
            for i,t in enumerate(x):grad[i]+=residual*t
        for i,g in enumerate(grad):w[i]-=lr*g
    return w

def errors(w,rows,level):
    samples=[xy(r,'R',level) for r in rows]
    return [(score(w,x)-y)**2 for x,y in samples]

def assess(model,baseline,rows):
    a=errors(model['weights'],rows,model['level'])
    b=errors(baseline,rows,0)
    groups={}
    for row,e1,e0 in zip(rows,a,b):
        groups.setdefault(row['game'],[]).append(e0-e1)
    rng=random.Random(483)
    by_game=list(groups.values())
    intervals=sorted(statistics.mean(d for g in rng.choices(by_game,k=len(by_game)) for d in g) for _ in range(2000))
    return dict(n=len(rows),games=len(groups),positive=sum(r['R_change'] for r in rows),brier=statistics.mean(a),
                base_brier=statistics.mean(b),delta_interval=[intervals[50],intervals[1949]])

def experiment():
    main=read(ROOT)
    fit=[r for r in main if r['split']=='fit']
    hold=[r for r in main if r['split']=='holdout']
    dates=sorted({r['date'] for r in fit})
    board=[]
    for sides in ('R','LR'):
        for level in range(5):
            loss=[]
            for day in dates:
                w=train([r for r in fit if r['date']!=day],sides,level)
                loss+=errors(w,[r for r in fit if r['date']==day],level)
            board.append(dict(sides=sides,level=level,brier=statistics.mean(loss)))
    best=min(board,key=lambda r:r['brier'])
    model=dict(best,weights=train(fit,best['sides'],best['level']))
    base=train(fit,'R',0)
    return dict(target='R_change',fit_dates=dates,cross_validation=board,selected=model,baseline_p=score(base,[1.]),
                holdout=assess(model,base,hold),external=assess(model,base,read(ROOT/'holdout')))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,help='重新拟合并保存到新 JSON 文件')
    args=p.parse_args()
    if args.out:
        if args.out.exists():p.error('请使用新路径。')
        doc=experiment()
        with args.out.open('x',encoding='utf8') as f:json.dump(doc,f,ensure_ascii=False,indent=2)
    else:doc=json.loads((ROOT/'头像变化检验.json').read_text(encoding='utf8'))
    for key,label in [('holdout','十月检验'),('external','六月复测')]:
        row=doc[key]
        print(label,row['n'],'对，Brier 分数从',round(row['base_brier'],4),'到',round(row['brier'],4))
    print('这个目标也包含被迫补位，不能据此推断对手的主动选择。')
