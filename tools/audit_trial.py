"""Generate an offline, human-readable report of partial trial coverage."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from pvp.catalog import DEFAULT, data, loadout
from pvp.terms import references
from pvp.trial import missing
from pvp.trial_effects import covered
from pvp.trial_souls import PARTIAL

MIN_MISSING = 4


def frequent_missing(owners, fifths):
    """Count ordinary clauses once per skill, retaining all its preset owners."""
    skills = references()['skills']
    counts, fifth_counts = Counter(), Counter()
    pets = defaultdict(set)
    for sid, uids in owners.items():
        for (eid, _), done in zip(skills[str(sid)], covered(sid), strict=True):
            if not done:
                counts[eid] += 1
                fifth_counts[eid] += sid in fifths
                pets[eid].update(uids)
    ranked = sorted(counts, key=lambda eid: (-counts[eid], eid))
    return [(eid, counts[eid], fifth_counts[eid], len(pets[eid])) for eid in ranked if counts[eid] >= MIN_MISSING]


def report():
    pool = data(experimental=True)
    trial = {uid: p for uid, p in pool.items() if uid not in DEFAULT}
    moves = {m['id'] for p in trial.values() for m in p['skills']}
    defaults = {uid: loadout(uid, experimental=True) for uid in trial}
    souls = {s['id']: uid for uid, p in trial.items() for s in p['souls']}
    if any(souls.get(soul) != mark.owner for soul, mark in PARTIAL.items()):
        raise ValueError('已接入的试验魂印与当前图鉴归属不一致')
    owners = defaultdict(set)
    fifths = set()
    for uid, team in defaults.items():
        for m in team:
            owners[m.id].add(uid)
            if m.fifth:
                fifths.add(m.id)
    lines = [
        '# 双榜 120 试验版覆盖清单', '',
        '名单采用项目内 2026-12-25 全段位竞技快照。标准池仍为原 24 只，'
        '其余 96 只仅用于试验。各范围按技能编号去重，默认配招包含第五技能。'
        '同一技能内重复的效果编号逐条计数。空数组没有可统计的普通效果。', '',
        '| 新增精灵范围 | 不同技能 | 已接入普通效果 | 未实现普通效果 | 接入率 |', '|---|---:|---:|---:|---:|']
    for title, ids in [('默认配招', owners), ('默认第五技能', fifths), ('全部可选招式', moves)]:
        flags = [flag for sid in ids for flag in covered(sid)]
        done = sum(flags)
        rate = f'{done/len(flags):.2%}' if flags else '—'
        lines.append(f'| {title} | {len(ids)} | {done} / {len(flags)} | {flags.count(False)} | {rate} |')
    lines += ['', '## 默认配招高频缺失词条', '',
              f'列出在默认配招中缺失至少 {MIN_MISSING} 次的普通效果。统计反映预设覆盖缺口，不能推断正式服使用频率。'
              '同一招式由多只精灵携带时，涉及精灵数包含所有携带者。', '',
              '| 效果编号 | 缺失次数 | 其中第五技能 | 涉及精灵数 |', '|---|---:|---:|---:|']
    for eid, count, fifth, pets in frequent_missing(owners, fifths):
        lines.append(f'| [{eid}](https://api.seerapi.com/v1/skill_effect_type/{eid}) | {count} | {fifth} | {pets} |')
    lines += ['', '## 试验魂印', '',
              f'新增 {len(souls)} 个魂印中，{len(PARTIAL)} 个仅部分接入，{len(souls)-len(PARTIAL)} 个未实现。'
              '魂印单列，不计入普通技能效果。下表仅在造成正数攻击伤害时判定。零伤、溢出治疗、'
              '效果能否被消除及与随招效果的顺序待实战核实。', '',
              '| 精灵 | 魂印 | EID | 部分接入 | 未实现 |', '|---|---|---|---|---|']
    for soul, mark in PARTIAL.items():
        lines.append(f"| {trial[mark.owner]['name']} | [{soul}](https://api.seerapi.com/v1/soulmark/{soul}) "
                     f"| {mark.eid} | {mark.active} | {mark.missing} |")
    lines += ['', '## 逐只缺项', '', '招式按图鉴角色、先制和威力等信息推选，可自行改配。'
              '下表的「无缺项」只表示当前解释器能处理所列普通词条，不能用于推断实战准确率。'
              '点精灵名可查 SeerAPI 学习表，点魂印编号可查来源。未标注部分接入的魂印均未实现。', '',
              '| 精灵 | 试验魂印 | 默认招式与缺失效果编号 |',
              '|---|---|---|']
    for uid, p in trial.items():
        pet = f"[{uid} {p['name']}](https://api.seerapi.com/v1/pet/{uid})"
        marks = '、'.join(f'[{sid}](https://api.seerapi.com/v1/soulmark/{sid})'
                         + ('（部分接入）' if sid in PARTIAL else '') for sid in (s['id'] for s in p['souls']))
        notes = []
        for m in defaults[uid]:
            detail = '、'.join(missing(uid, m.id)) or '无缺项'
            notes.append(f'{m.name}（{detail}）')
        lines.append(f"| {pet} | {marks} | {'<br>'.join(notes)} |")
    lines += ['', '## 标准池', '', '、'.join(p['name'] for uid, p in pool.items() if uid in DEFAULT),
              '', '标准池的配招、魂印与待核实交互见[模拟器说明](README.md)。', '']
    return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    text = report()
    if args.output:
        args.output.write_text(text, encoding='utf8')
    else:
        print(text)
