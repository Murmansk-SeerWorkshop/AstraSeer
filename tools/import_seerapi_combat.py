"""Rebuild combat.json offline, without importing pvp or trusting an old snapshot.

python -B tools/import_seerapi_combat.py path/to/api-data/data/v1/sharded_data --output combat.new.json
"""
import argparse
import ast
import json
import re
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/roster' / 'ranked120'
SOURCE = 'https://github.com/SeerAPI/api-data/tree/main/data/v1/sharded_data'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def skill_names():
    """All moves of the roster, not just the five equipped by default."""
    tree = ast.parse((ROOT / 'pvp' / 'catalog.py').read_text(encoding='utf-8-sig'))
    fields = {node.targets[0].id: node.value for node in tree.body
              if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    roster = ast.literal_eval(fields['DEFAULT'])
    additions = ast.literal_eval(fields['ADDITIONS'])
    pets = {r['id']: r['skills'] for r in read(DATA / 'facts.json') if r['id'] in roster}
    for uid, moves in additions.items():
        pets[uid].extend({'id': sid, 'name': name} for sid, name, _ in moves)
    names = {}
    for uid, preset in roster.items():
        if not set(preset) <= {m['id'] for m in pets[uid]}:
            raise ValueError(f'精灵 {uid} 的默认配招未全部收录')
        for m in pets[uid]:
            key = str(m['id'])
            if names.setdefault(key, m['name']) != m['name']:
                raise ValueError(f'本地图鉴的技能 {key} 存在重名冲突')
    return names


def resource(root, name, hashes, keys=None):
    """Read each required shard once. IDs and shard numbers are both strings."""
    base = root / name
    index = read(base / 'id-index.json')
    hashes[name] = index['resource_hash']
    groups = defaultdict(list)
    by_id = index['by_id']
    for key in by_id if keys is None else keys:
        if key != 'hash':
            groups[by_id[key]].append(key)
    selected = {}
    for shard, ids in groups.items():
        path = (base / index['shards'][shard]['path']).resolve()
        path.relative_to(base.resolve())
        rows = read(path)
        if isinstance(rows, list):
            items = {str(row['id']): row for row in rows}
            if len(items) != len(rows):
                raise ValueError(f'{name} 分片 {shard} 存在重复编号')
            rows = items
        for key in ids:
            row = rows[key]
            if type(row['id']) is not int or str(row['id']) != key:
                raise ValueError(f'{name} 分片 {shard} 的编号与索引 {key} 不符')
            selected[key] = row
    if not selected:
        raise ValueError(f'资源 {name} 为空')
    return {key: selected[key] for key in sorted(selected, key=int)}


def skill_values(key, row, name, refs, combinations):
    effects = [[e['effect']['id'], e['args']] for e in row['skill_effect']]
    hidden = row['hide_effect']
    if (not name or row['name'] != name or key in refs['conflicts']
            or any(type(i) is not int for eid, args in effects for i in (eid, *args))
            or effects != refs['skills'][key]
            or (hidden['id'] if hidden is not None else None) != refs['hidden'].get(key)):
        raise ValueError(f'技能 {key} 的名称、效果或隐藏效果与项目记录不符')
    category, element = row['category']['id'], row['type']['id']
    stats = [row[k] for k in ('power', 'max_pp', 'accuracy', 'priority')]
    sure, crit = row['must_hit'], row['crit_rate']
    if (any(type(n) is not int for n in (category, element, *stats))
            or category not in (1, 2, 4) or str(element) not in combinations
            or type(sure) is not bool
            or crit is not None and (type(crit) not in (int, float) or not 0 <= crit <= 100)):
        raise ValueError(f'技能 {key} 的战斗参数不合法')
    return [category, element, *stats, sure, crit]


def effect_tags(raw):
    """Keep client classification only. Do not treat prose as executable code."""
    groups = dict(iconHit=[], iconInherent=[], iconComp=[], unmarked=[])
    seen = {}
    for row in raw.values():
        for clause in row['skill_effect']:
            eid = clause['effect']['id']
            match = re.match(r'^\[sprite name=([^\]]+)\]', clause['analyze_info'] or '')
            tag = match.group(1) if match else 'unmarked'
            if tag not in groups or seen.setdefault(eid, tag) != tag:
                raise ValueError(f'效果 {eid} 触发标签未知或冲突，需核对')
    for eid, tag in sorted(seen.items()):
        groups[tag].append(eid)
    return groups


def build(root):
    names, refs = skill_names(), read(DATA / 'effect_refs.json')
    hashes = {}
    raw = resource(root, 'skill', hashes, names)
    if hashes['skill'] != refs['resource_hash']['skill']:
        raise ValueError('skill 与 effect_refs.json 的资源版本不一致，请先核对效果表')
    types = resource(root, 'element_type', hashes)
    elements = {k: row['name'] for k, row in types.items()}
    relations = {}
    for key, row in types.items():
        targets = {str(r['target_type']['id']): r['multiple'] for r in row['relations']}
        if (len(targets) != len(row['relations']) or targets.keys() != elements.keys()
                or any(type(v) not in (int, float) or v < 0 for v in targets.values())):
            raise ValueError(f'属性 {key} 的克制倍率缺失、重复或无效')
        relations[key] = [targets[k] for k in elements]
    combinations = {}
    for key, row in resource(root, 'element_type_combination', hashes).items():
        ids = [row['primary']['id']]
        if row['secondary'] is not None:
            ids.append(row['secondary']['id'])
        if any(type(i) is not int or str(i) not in elements for i in ids):
            raise ValueError(f'组合属性 {key} 含未知单系')
        combinations[key] = ids
    statuses = {k: r['name'] for k, r in resource(root, 'battle_effect', hashes).items()}
    skills = {k: skill_values(k, row, names[k], refs, combinations) for k, row in raw.items()}
    return dict(source=SOURCE, resource_hash=hashes, elements=elements, relations=relations,
                combinations=combinations, statuses=statuses, effect_tags=effect_tags(raw), skills=skills)


def render(data):
    """Keep each numeric row on one line for readable version-control diffs."""
    def encode(value):
        if isinstance(value, list):
            # Raw shards store 2.0 and some exported subsets store 2.
            value = [int(n) if type(n) is float and n.is_integer() else n for n in value]
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

    lines = []
    for name, value in data.items():
        if isinstance(value, dict):
            rows = [f'    {encode(k)}: {encode(v)}' for k, v in value.items()]
            body = '{\n' + ',\n'.join(rows) + '\n  }'
        else:
            body = encode(value)
        lines.append(f'  {encode(name)}: {body}')
    return '{\n' + ',\n'.join(lines) + '\n}\n'


def main():
    parser = argparse.ArgumentParser(description='从 SeerAPI 本地分片重建巅峰战斗数据')
    parser.add_argument('sharded_data', type=Path, help='api-data/data/v1/sharded_data 目录')
    parser.add_argument('--output', type=Path, required=True, help='新文件路径，不覆盖已有文件')
    args = parser.parse_args()
    try:
        data = build(args.sharded_data)
        contents = render(data)
        with args.output.open('x', encoding='utf-8', newline='\n') as out:
            out.write(contents)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(f'导入失败，{exc}')
    print(f"已保存 {len(data['skills'])} 项技能和 {len(data['elements'])} 种属性到 {args.output}")


if __name__ == '__main__':
    main()
