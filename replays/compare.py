"""以固定的四组模拟结果对照一个单独的样本目录，无需重新训练。"""
from pathlib import Path
import json,argparse
if __package__:
    from .fit import stats,read,KEYS,LABELS,gap,bootstrap,HERE
else:
    from fit import stats,read,KEYS,LABELS,gap,bootstrap,HERE
def compare(folder):
    games=read(folder/'games.json')
    sources=read(folder/'sources.json')
    values=[json.loads(r) for r in (folder/'pairs.jsonl').read_text(encoding='utf8').splitlines() if r]
    if not values:raise ValueError('没有满足条件的连续状态。')
    if any(r['author_uid']!=287935100 or r['author']!='不要脸的狗子' for r in sources):
        raise ValueError('样本来自本任务范围之外的作者。')
    if any(r['split']!='external' for r in games+values):
        raise ValueError('请选择没有导入训练集和 10 月留出集的新样本目录。')
    scores=read(HERE/'validation.json')
    sims=scores['simulated']
    target=stats(values)
    mae={k:gap(m,target) for k,m in sims.items()}
    return dict(automatic_sample=True,preview_source=[b['url'] for b in sources],
                games=len(games),with_pairs=len({v['game'] for v in values}),measure=target,
                mae=mae,bootstrap=bootstrap(sims,values))
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('directory',type=Path)
    ap.add_argument('-o','--out',type=Path)
    a=ap.parse_args()
    try:
        report=compare(a.directory)
        print('候选对局',report['games'],'连续状态对',report['measure']['n'])
        for name,v in report['mae'].items():print(name,f'{v:.2f} 个百分点')
        if a.out:
            with a.out.open('x',encoding='utf8') as fh:json.dump(report,fh,ensure_ascii=False,indent=2)
    except (OSError,ValueError,KeyError) as exc:ap.error(str(exc))
