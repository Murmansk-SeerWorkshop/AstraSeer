"""Source checkout only. Check parameter read sites, not server equivalence.

Run from the project root with python -B -m tools.audit_peak.
"""
import argparse
import ast
from pathlib import Path

from pvp.peak_terms import GROUPS, SOULS, _MOVES, coverage
from pvp.skill_terms import COVERAGE, DAMAGE, SPECIAL
from pvp.terms import combat, references, trigger_tag
from tools.import_seerapi_combat import effect_tags, resource, skill_names, skill_values


def compare_source(root):
    versions = {}
    refs, table = references(), combat()
    names = skill_names()
    skills = resource(root, 'skill', versions, map(str, _MOVES))
    souls = resource(root, 'soulmark', versions, map(str, SOULS))
    if versions != refs['resource_hash']:
        raise ValueError(f'上游分片版本不一致 {versions}')
    for key, row in skills.items():
        panel = skill_values(key, row, names[key], refs, table['combinations'])
        if panel != table['skills'][key]:
            raise ValueError(f'技能 {key} 的战斗面板与分片不符')
    for tag, eids in effect_tags(skills).items():
        for eid in eids:
            if trigger_tag(eid) != tag:
                raise ValueError(f'效果 {eid} 的标签与分片不符')
    for key, row in souls.items():
        owner, eid, args = SOULS[int(key)]
        effect = row['effect']
        if (owner not in {p['id'] for p in row['pet']} or effect['effect']['id'] != eid
                or tuple(effect['effect_args']) != args):
            raise ValueError(f'魂印 {key} 的归属、EID 或参数与分片不符')
    print(f'已比对上游分片 {len(skills)} 个技能、{len(souls)} 个魂印。')


def read_sites():
    # Shared primitives and damage multipliers are compiled from these tables.
    found = {(sid, eid) for table in (COVERAGE, DAMAGE)
             for sid, effects in table.items() for eid in effects}
    for path in (Path(__file__).resolve().parents[1] / 'pvp').glob('*.py'):
        if path.name == 'skill_terms.py':
            continue  # Validation alone is not a read by a move handler.
        tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                continue
            if call.func.id not in ('params', 'special_args'):
                continue
            sid, eid = call.args
            if isinstance(sid, ast.Constant) and isinstance(eid, ast.Constant):
                found.add((sid.value, eid.value))
            elif call.func.id == 'special_args' and isinstance(eid, ast.Constant):
                # 戎 and 东辉 branch on the cast's skill ID before looking up a clause.
                owners = {'rong.py': 4950, 'tide.py': 4422}
                allowed = GROUPS[0].get(owners.get(path.name), ())
                candidates = [s for s in allowed if eid.value in SPECIAL[s]]
                if len(candidates) == 1:
                    found.add((candidates[0], eid.value))
            else:
                raise ValueError(f'{path.name} 第 {call.lineno} 行需人工复核参数来源')
    return found


def main():
    parser = argparse.ArgumentParser(description='巅峰配招与 SeerAPI 词条核对')
    parser.add_argument('--source', type=Path, help='本地 api-data/data/v1/sharded_data 目录')
    args = parser.parse_args()
    if args.source:
        compare_source(args.source)
    print(coverage())
    found, seen, missing = read_sites(), set(), set()
    for title, group in zip(('默认', '仅旧版', '其他备选'), GROUPS):
        ids = {sid for loadout in group.values() for sid in loadout} - seen
        pairs = {(sid, eid) for sid in ids for eid, args in _MOVES[sid].items() if args}
        seen.update(ids)
        missing.update(pairs - found)
        print(f'{title} {len(ids)} 招，带参词条找到读取位置 {len(pairs & found)}/{len(pairs)}')
    if missing:
        raise SystemExit(f'未查到读取位置的技能 / 效果编号 {sorted(missing)}')
    print('只检查每条效果是否有参数读取位置，不保证每个字段都能解释或所有分支均已触发。')


if __name__ == '__main__':
    main()
