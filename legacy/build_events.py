"""从已导入的资料选择原创练习效果。对局层只保留练习操作及数值，不加载网页文本。"""
import argparse
import json
from collections import Counter
from pathlib import Path

from legacy.effects import validate_config, validate_rule
from legacy.event_report import render
from legacy.rule_text import compile_line,format_line
from data.roster.import_roster import validate
from data.roster.roster_profiles import profiles

BASE=Path(__file__).resolve().parents[1]
PACK=BASE/'data/rules'
DATA=BASE/'data/roster'/'ranked120'
def read(path):
    return path.read_text(encoding='utf-8-sig')

def templates(source):
    if type(source)!=dict or set(source)!={'move','passive'}:raise ValueError('需要 move 和 passive 两组练习模板')
    result={}
    for kind,items in source.items():
        group={}
        if type(items)!=list:raise ValueError('模板必须使用有序列表')
        for item in items:
            if type(item)!=list or len(item)!=2:raise ValueError('模板须包含类别与单条规则')
            tag,text=item
            if not isinstance(tag,str) or not tag or tag in group:raise ValueError('标签为空或重复')
            rule=compile_line(text,kind)
            validate_rule(rule,kind)
            group[tag]=rule
        result[kind]=group
    return result

def overrides(text,by_id):
    changes={}
    versions={}
    errors=[]
    for no,line in enumerate(text.splitlines(),1):
        line=line.strip()
        if not line or line.startswith('#'):continue
        try:
            parts=line.split(maxsplit=2)
            if len(parts)!=3 or not parts[0].isdecimal():raise ValueError('请填入编号、位置和规则')
            uid,slot,body=int(parts[0]),parts[1],parts[2]
            if uid not in by_id or min(by_id[uid]['stats'].values())<=0:
                raise ValueError('样本编号不存在或基础值为零')
            if slot=='版本':
                if not body.isdecimal() or not 1<=int(body)<=len(by_id[uid]['souls']) or uid in versions:
                    raise ValueError('版本序号无效或重复')
                versions[uid]=int(body)-1
                continue
            if slot not in ['被动','技能1','技能2','技能3','技能4']:raise ValueError('位置可选 版本、被动、技能1 至 技能4')
            key=(uid,slot)
            if body=='无':
                if key in changes:raise ValueError('不能同时清空和添加')
                changes[key]=[]
                continue
            if key in changes and not changes[key]:raise ValueError('该位置已经清空')
            rule=compile_line(body,'passive' if slot=='被动' else 'move')
            seq=changes.setdefault(key,[])
            if rule in seq or len(seq)>=12:raise ValueError('规则重复或超出 12 条')
            seq.append(rule)
        except ValueError as err:errors.append(f'第 {no} 行　{err}')
    if errors:raise ValueError('\n'.join(errors))
    return changes,versions

def choose(tags,catalog):
    for tag,rule in catalog.items():
        if tag in tags:return tag,[dict(rule)]
    return '未匹配',[]

def build(records,catalog,custom=''):
    date=validate(records)
    by_id={r['id']:r for r in records}
    changes,versions=overrides(custom,by_id)
    config,base=profiles(records)
    config.update(engine='events-v1',stat_profile='practice-v3',title='岚屿演练场 · 事件实验')
    audit=[]
    counts=Counter()
    for unit in config['units']:
        uid=unit['source_id']
        rec=by_id[uid]
        skills={m['id']:m for m in rec['skills']}
        version=versions.get(uid,0)
        soul=rec['souls'][version]
        unit['passive']={}
        unit['trait_tags']=[]
        detail=dict(sample=uid,training_name=unit['name'],version=version+1,versions=len(rec['souls']),
                    passive_ref=soul['id'],skills=[])
        def select(slot,tags,kind):
            if (uid,slot) in changes:
                label,eff='手动',changes[(uid,slot)]
                counts['manual_slots']+=1
            else:label,eff=choose(tags,catalog[kind])
            counts[kind+'_slots']+=bool(eff)
            counts[kind+'_rules']+=len(eff)
            return label,eff,dict(slot=slot,method=label,lines=[format_line(e) for e in eff])
        label,rules,detail['passive']=select('被动',soul['tags'],'passive')
        unit['effects']=rules
        unit['trait']=label if rules else '中性'
        unit['trait_tags']=[label] if label not in ('未匹配','手动') else []
        for i,name in enumerate(unit['moves']):
            slot=f'技能{i+1}'
            move=config['moves'][name]
            sid=move.get('source_skill_id')
            if sid is None and (uid,slot) not in changes:
                detail['skills'].append(dict(slot=slot,name=name,method='沿用基础动作',lines=[]))
                continue
            if sid is not None:counts['numeric_attacks']+=1
            label,rules,a=select(slot,skills[sid]['tags'] if sid is not None else [],'move')
            if sid is None:
                name=f'{name}·{uid}·{i+1}'
                config['moves'][name]=move=dict(move)
                unit['moves'][i]=name
            move['effects']=rules
            a.update(name=name,skill_ref=sid)
            detail['skills'].append(a)
        audit.append(detail)
    validate_config(config)
    totals=dict(date=date,samples=len(records),active=len(audit),excluded=base['excluded_zero'],
                distinct_skills=len({m['id'] for r in records for m in r['skills']}),
                soul_versions=base['souls'],version_overrides=len(versions),**counts)
    return config,dict(summary=totals,entries=audit)

def save(source,template,custom,out):
    records=json.loads(read(source))
    config,audit=build(records,templates(json.loads(read(template))),read(custom))
    out.mkdir(parents=True,exist_ok=False)
    for key,value in [('profiles',config),('audit',audit)]:
        (out/(key+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    (out/'练习模板.json').write_text(read(template),encoding='utf8')
    (out/'自定义规则.txt').write_text(read(custom),encoding='utf8')
    (out/'规则核对.html').write_text(render(audit),encoding='utf8')
    s=audit['summary']
    print(f"生成 {s['active']} 组练习，带额外规则的动作 {s['move_slots']} 个，被动 {s['passive_slots']} 个。")
    print('仅统计当前配置实际挂载的原创规则。详细清单',out/'规则核对.html')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=DATA/'facts.json')
    parser.add_argument('--template',type=Path,default=PACK/'练习模板.json')
    parser.add_argument('--custom',type=Path,default=PACK/'自定义规则.txt')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    try:save(args.data,args.template,args.custom,args.out)
    except (TypeError,KeyError,ValueError,OSError) as err:parser.exit(1,'生成失败，原配置未更改。'+str(err)+'\n')
