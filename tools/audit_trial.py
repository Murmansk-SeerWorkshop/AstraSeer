"""Generate an offline, human-readable report of partial trial coverage."""
import argparse
from pathlib import Path

from pvp.catalog import DEFAULT, data, loadout
from pvp.trial import missing
from pvp.trial_effects import covered


def report():
    pool = data(experimental=True)
    trial = {uid: p for uid, p in pool.items() if uid not in DEFAULT}
    moves = {m['id'] for p in trial.values() for m in p['skills']}
    defaults = {uid: loadout(uid, experimental=True) for uid in trial}
    presets = {m.id for team in defaults.values() for m in team}
    lines = [
        '# 双榜 120 试验版覆盖清单', '',
        '名单采用项目内 2026-12-25 全段位竞技快照。标准池仍为原 24 只，'
        '其余 96 只仅用于试验，全部新增魂印暂不结算。下表按图鉴顺序列出缺失的普通效果编号。'
        '同号重复出现时分别计数。空数组没有可统计的普通效果。', '',
        '| 新增精灵范围 | 不同技能 | 已接入普通效果 | 未实现普通效果 |', '|---|---:|---:|---:|']
    for title, ids in [('默认配招', presets), ('全部可选招式', moves)]:
        flags = [flag for sid in ids for flag in covered(sid)]
        lines.append(f'| {title} | {len(ids)} | {sum(flags)} / {len(flags)} | {flags.count(False)} |')
    lines += ['', '招式按图鉴角色、先制和威力等信息推选，可自行改配。'
              '下表的「无缺项」只表示当前解释器能处理所列普通词条，不能用于推断实战准确率。'
              '点精灵名可查 SeerAPI 学习表，点魂印编号可查来源。', '',
              '| 精灵 | 未实现的魂印 | 默认招式与缺失效果编号 |',
              '|---|---|---|']
    for uid, p in trial.items():
        pet = f"[{uid} {p['name']}](https://api.seerapi.com/v1/pet/{uid})"
        marks = '、'.join(f"[{s['id']}](https://api.seerapi.com/v1/soulmark/{s['id']})" for s in p['souls'])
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
