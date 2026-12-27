"""Build the separate peak trial catalogue from a pinned api-data checkout.

python -B -m tools.import_seerapi_trial <data/v1/sharded_data> --output trial.new.json
"""
import argparse
import json
from pathlib import Path

from .import_seerapi_combat import DATA, SOURCE, effect_tags, read, resource, skill_values


def keywords(clause, statuses):
    """Navigation aids from SeerAPI wording only. Never select a handler from these."""
    text = clause['info'] or ''
    terms = ('真实伤害', '百分比伤害', '固定伤害', '攻击伤害', '先制', '反弹', '抵挡', '转化',
             '恢复', '吸取', '消除', '反转', '解除', '免疫', '无效', '回合类效果', '附加',
             '能力提升', '能力下降', '强化', '弱化', '全属性', '体力上限', '致命一击', '致死',
             '异常状态', '控制类', '出战', '切换', '登场', '击败', '退场', '必中', '威力',
             '护盾', '护罩', 'PP', '系别', '技能次数', '克制', '闪避', '命中', '复活', '清空')
    hits = [t for t in (*statuses, *terms) if t in text]
    return ' / '.join(sorted(dict.fromkeys(hits), key=text.index)[:4])


def stats(row):
    result = [row[key] for key in ('atk', 'def', 'sp_atk', 'sp_def', 'spd', 'hp')]
    if row['percent'] or any(type(x) is not int or x < 0 for x in result) or sum(result) != row['total']:
        raise ValueError('不支持的种族值记录')
    return result


def build(root):
    base = read(DATA / 'combat.json')
    refs = read(DATA / 'effect_refs.json')
    facts = {str(p['id']): p for p in read(DATA / 'facts.json')}
    versions = {}
    pets = resource(root, 'pet', versions, facts)
    advances = resource(root, 'pet_advance', versions,
                        {str(p['advance']['id']) for p in pets.values() if p['advance']})
    souls = resource(root, 'soulmark', versions, refs['souls'])
    skills = resource(root, 'skill', versions, {str(m['skill']['id']) for p in pets.values() for m in p['skill']})
    if len(pets) != 120 or any(versions[k] != v for k, v in refs['resource_hash'].items()):
        raise ValueError('试验池与效果表的版本或精灵数量不符')
    result = {}
    for key, p in pets.items():
        chart = facts[key]
        owners = [s['id'] for s in p['soulmark']]
        if (p['name'] != chart['name'] or set(owners) != {s['id'] for s in chart['souls']}
                or not {s['id'] for s in chart['skills']} <= {x['skill']['id'] for x in p['skill']}):
            raise ValueError(f'精灵 {key} 的名称、技能或魂印归属需复核')
        for sid in owners:
            mark = souls[str(sid)]
            effect = mark['effect']
            if (p['id'] not in {q['id'] for q in mark['pet']}
                    or [effect['effect']['id'], effect['effect_args'] or []] != refs['souls'][str(sid)]):
                raise ValueError(f'魂印 {sid} 的 EID 或参数不符')
        moves = [[m['skill']['id'], m['is_fifth'], m['is_advanced'], m['is_special']]
                 for m in p['skill'] if str(m['skill']['id']) not in refs['conflicts']]
        row = dict(element=p['type']['id'], stats=stats(p['base_stats']), souls=owners, moves=moves)
        if p['advance']:
            advanced = advances[str(p['advance']['id'])]
            if advanced['pet']['id'] != p['id'] or advanced['soulmark']['id'] not in owners:
                raise ValueError(f'精灵 {key} 的进阶信息不符')
            row.update(advanced=stats(advanced['base_stats']), advanced_soul=advanced['soulmark']['id'])
        result[key] = row
    names = {str(m['id']): m['name'] for p in facts.values() for m in p['skills']}
    new = {}
    for key, info in skills.items():
        if key in refs['conflicts']:
            continue
        panel = skill_values(key, info, names.get(key, info['name']), refs, base['combinations'])
        if key not in base['skills']:
            new[key] = [info['name'], *panel]
        elif base['skills'][key] != panel:
            raise ValueError(f'技能 {key} 与标准战斗表不符')
    hints = {k: [keywords(clause, base['statuses'].values()) for clause in v['skill_effect']]
             for k, v in skills.items() if v['skill_effect'] and k not in refs['conflicts']}
    return dict(source=SOURCE, resource_hash=versions, pets=result, skills=new, hints=hints,
                effect_tags=effect_tags({k: v for k, v in skills.items() if k not in refs['conflicts']}))


def main():
    parser = argparse.ArgumentParser(description='从 SeerAPI 分片生成试验池增量数据')
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    table = build(args.source)
    def encode(value):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    rows = []
    for k, v in table.items():
        if k in ('pets', 'skills', 'hints'):
            v = '{\n' + ',\n'.join(f'    "{uid}": {encode(row)}' for uid, row in v.items()) + '\n  }'
        else:
            v = encode(v)
        rows.append(f'  "{k}": {v}')
    with args.output.open('x', encoding='utf8', newline='\n') as f:
        f.write('{\n' + ',\n'.join(rows) + '\n}\n')
    print(f"试验池 {len(table['pets'])} 只，新增 {len(table['skills'])} 个技能面板")


if __name__ == '__main__':
    main()
