"""使用公开数值样本控制实验的数值分布。保持原创角色、属性和规则。"""
import json
from collections import Counter
from pathlib import Path
from statistics import median

BASE=Path(__file__).resolve().parent
KEYS={'攻击':'atk','防御':'def','特攻':'spa','特防':'spd','速度':'speed','体力':'hp'}
NAMES=['灯翼蛾','潮石兽','苔原鹿','赤栎熊','云汐雀','榛果狸','铃砂狐','冰湾獭','青栖鸦','炽鬃狮','浮灯鱼','翠翅蜂']
def profiles(records):
    basefile=BASE.parents[1] / 'legacy/rules.json'
    template=json.loads(basefile.read_text(encoding='utf8'))
    valid=[r for r in records if min(r['stats'].values())>0]
    if len(valid)<3:raise ValueError('不足三组有效的基础数值')
    # 基础值与额外加成分开。按速度排序后给训练槽位分配数值，避免将原角色或专属招式编入模拟器。
    stats=[{KEYS[k]:v for k,v in row['stats'].items()} for row in valid]
    stats.sort(key=lambda s:(s['speed'],s['hp'],s['atk']))
    pool=[m for r in valid for m in r['skills'] if m['pp']>0 and m['power']>0 and (m['sure'] or m['accuracy'])]
    groups={'常规':[m for m in pool if m['priority']==0 and m['power']>=100],
            '抢先':[m for m in pool if m['priority']>0]}
    if not all(groups.values()):raise ValueError('缺少常规或抢先攻击的数值样本')
    # 按整个样本的数值分布设定两个攻击档位。只取可核实的非零数值。
    bands={}
    for group,rows in groups.items():
        bands[group]=dict(samples=len(rows),pp=round(median(m['pp'] for m in rows)),
           power=median(m['power'] for m in rows),priority=round(median(m['priority'] for m in rows)),
           accuracy=median(100 if m['sure'] else m['accuracy'] for m in rows)/100)
    tags=Counter(t for r in valid for soul in r['souls'] for t in soul['tags'])
    # 只统计一般标签，按频次为原型分配自定义被动，无法从标签恢复触发条件。
    kinds={'续航':tags['恢复'],'防护':tags['护盾']+tags['减伤']+tags['免伤'],'抗控':tags['免疫异常']}
    if not sum(kinds.values()):raise ValueError('没有可用的被动类别样本')
    assigned=Counter()
    passive={'续航':{'end_heal':0.035},'防护':{'entry_guard':0.22},'抗控':{'enter_immune':1}}
    # 防护队员首次在场和主动/被动换入时获得本轮减伤。
    moves={'空手':template['moves']['空手']}
    units=[]
    opts=[['积光','热涌'],['薄雾','归潮'],['回春','藤结'],['蓄势','拦风'],['薄雾','蓄势'],['藤结','拦风']]
    for i,x in enumerate(stats):
        spec=x['spa']>x['atk']
        element=['晴','雨','苔'][i%3]
        kind=max(kinds,key=lambda k:kinds[k]/(assigned[k]+1))
        assigned[kind]+=1
        move_ids=[]
        for label,slot in [('常规','弦击'),('抢先','疾闪')]:
            md=bands[label]
            move=element+slot+('·波' if spec else '·刃')
            moves[move]=dict(element=element,channel='special' if spec else 'physical',
                   power=max(1,round(md['power']*0.32)),priority=md['priority'],accuracy=md['accuracy'],pp=md['pp'])
            move_ids.append(move)
        for k in opts[i%len(opts)]:
            m=dict(template['moves'][k])
            if m.get('power'):
                m['channel']='special' if spec else 'physical'
                key=k+('·波' if spec else '·刃')
                m['power']=round(m['power']*1.2)
            else:key=k
            moves[key]=m;move_ids.append(key)
        units.append(dict(x,name=NAMES[i%len(NAMES)]+('·'+str(i//len(NAMES)+1) if i>=len(NAMES) else ''),element=element,
                    passive=passive[kind],trait=kind,moves=move_ids))
    rules=dict(template,title='岚屿演练场 · 六维实验',units=units,moves=moves,stat_profile='numeric-v1')
    summary=dict(total_records=len(records),eligible=len(stats),excluded_zero=[r['id'] for r in records if r not in valid],
                 skills=sum(len(r['skills']) for r in records),souls=sum(len(r['souls']) for r in records),
                 pooled_attack_bands=bands,tag_counts=tags,trait_allocation=assigned)
    return rules,summary
