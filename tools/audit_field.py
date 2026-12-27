"""Play the opening of one public match with the normal 24-pet Battle.step.

The continuous run consumes only legal recorded commands. The second run resets
visible HP and the player's PP before each turn. Neither run learns from outcomes.
"""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path

from liveboard.health import possible
from pvp.catalog import STAGES
from pvp.engine import Battle
from pvp.state import CURRENT_RULES
from pvp.terms import references
from training import resistance_percentages

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'replays' / 'field' / 'alpha_opening.json'
SIDES = ('actor', 'foe')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def observations():
    opening = read(SOURCE)
    before = opening['initial']
    rows = []
    for turn in opening['turns']:
        rows.append(dict(turn, before=before))
        before = turn['after']
    # Reuse the three hand-transcribed turns. Do not call the old partial
    # resolver or the fitted replay tools to generate any expected result.
    for row in read(ROOT / 'replays' / '逐回合实战.json'):
        if row['bvid'] == opening['bvid'] and 6 <= row['turn'] <= 8:
            if any(row[k] != opening[k] for k in ('published', 'actor', 'foe', 'max')):
                raise ValueError('后段录像或双方身份不一致')
            rows.append(row)
    validate(rows)
    return opening, rows


def validate(rows):
    if [r['turn'] for r in rows] != list(range(1, 9)):
        raise ValueError('首局必须连续覆盖第 1 至 8 回合')
    for i, row in enumerate(rows):
        before, after = row['before'], row['after']
        if i and rows[i-1]['after'] != before:
            raise ValueError(f"第 {i+1} 回合与上一回合端点不连续")
        first = SIDES.index(row['first'])
        a, z = (row['banners'][SIDES[s]] for s in (first, 1-first))
        if not before['time'] <= a < z <= after['time']:
            raise ValueError(f"第 {i+1} 回合横幅顺序或时间不符")
        if before['pp'].keys() != after['pp'].keys() or len(before['pp']) != 5:
            raise ValueError('需要同一组五个技能的可见次数')
        if str(row['skill']) not in before['pp']:
            raise ValueError('横幅技能未出现在技能栏')


def capacity_history(rows):
    """Condition on the red number equalling net loss *within* each hit only."""
    options, history = None, []
    for row in rows:
        if hit := row.get('hit'):
            sample = dict(before=hit['from_pct'], after=hit['to_pct'],
                          loss=hit['damage'], from_digits=1, to_digits=1)
            options = possible(sample, previous=options)
            history.append(dict(turn=row['turn'], options=sorted(options)))
    return history


def panel_groups():
    groups = {}
    for line in (ROOT / 'training/data/core.jsonl').read_text(encoding='utf8').splitlines():
        row = json.loads(line)
        if row['sprite_id'] in (4950, 4422):
            groups[row['reference_share_id']] = row
    return groups


def hypotheses(op, rows, caps, resist):
    """Arithmetic only. Never write an assumed damage, gem or heal into Battle."""
    data = references()['skills']
    _, divisor, _, _ = dict(data['29467'])[1647]
    _, _, wave = dict(data['28091'])[1855]
    _, _, refund = dict(data['29466'])[2533]
    hp = op['max']
    raw = hp // wave
    # None of the checked turns establishes the opponent's equipment.
    white = -rows[0]['floats']['actor_white']
    result = []
    for cap, nominal, round_loss, extra in product(caps, (False, True), (True, False), (0, white)):
        loss = raw*(100-resist)//100 if round_loss else raw - raw*resist//100
        heal = cap//divisor if nominal else 0  # conditional on 100% reduction
        # T2 the drain precedes the wave. T3 Donghui acts first. Only attempt
        # the single-drain hypothesis above half HP, with no other HP effects.
        base = rows[2]['before']['active'] - loss - extra
        if base * 2 < hp:
            raise ValueError('该窗口可能触发低血翻倍，不可套用单倍吸取假设')
        values = {
            2: min(hp, rows[1]['before']['active'] + heal) - loss,
            3: min(hp, base + heal),
            5: rows[4]['before']['active'] - loss - extra,
            6: min(hp, rows[5]['before']['active'] + rows[5]['hit']['damage']) - loss,
        }
        result.append(dict(cap=cap, nominal=nominal, heal=heal, loss=loss, extra=extra,
                           values=values, matches=[t for t, n in values.items()
                                                   if rows[t-1]['after']['active'] == n]))
    # Separate timing check for 2533. Other mechanics affecting PP are unknown.
    start = rows[4]['before']['pp']['29466']
    maximum = op['initial']['pp']['29466']
    pp = dict(spend_first=min(maximum, start-1+refund),
              refund_first=min(maximum, start+refund)-1,
              observed=rows[4]['after']['pp']['29466'])
    return dict(resistance=resist, raw_wave=raw, conditional_hp=result, starfire_pp=pp)


def member(row, hp):
    # Preserve the five non-HP stats and resistances of each public example.
    s, d = row['base_snapshot'], row['damage_reduction_pp']
    panel = {'hp': hp, 'atk': s['attack'], 'def': s['defense'], 'spa': s['specialAttack'],
             'spd': s['specialDefense'], 'spe': s['speed']}
    resist = resistance_percentages(row)
    resist.update(暴击=d['critical'], 固定=d['fixed'], 百分比=d['percent'])
    return dict(uid=row['sprite_id'], panel=panel, resist=resist)


def percent(hp, cap):
    return ((2000*hp + cap) // (2*cap)) / 10


def restore_visible(b, before):
    u, v = b.front(0), b.front(1)
    pp = {int(k): n for k, n in before['pp'].items()}
    if (not 0 < before['active'] <= u.maxhp or pp.keys() != u.pp.keys()
            or any(not 0 <= n <= u.skills[k].pp for k, n in pp.items())):
        raise ValueError('可见体力或技能次数超出面板范围')
    matches = [n for n in range(1, v.maxhp+1) if percent(n, v.maxhp) == before['foe_pct']]
    if len(matches) != 1:
        raise ValueError('该上限下对方的起始百分比没有唯一整数解')
    u.hp, v.hp = before['active'], matches[0]
    u.pp.update(pp)


def endpoint(u, v):
    return dict(active=u.hp, foe_pct=percent(v.hp, v.maxhp),
                pp={str(k): n for k, n in u.pp.items()})


def expected_moves(row):
    moves = [row['skill'], row['foe_skill']]
    return moves if row['first'] == 'actor' else moves[::-1]


def changed_to_zero(before_pp, after_pp):
    return sorted(int(k) for k, n in before_pp.items() if n and after_pp[k] == 0)


def compare(row, predicted):
    """Keep exact PP identity separate from the random choice of two slots."""
    seen, got = row['after'], predicted['after']
    checks = {'moves': predicted['moves'] == expected_moves(row),
              'hp': got['active'] == seen['active'], 'foe_pct': got['foe_pct'] == seen['foe_pct'],
              'pp': got['pp'] == seen['pp']}
    if 'boosts' in row:
        boosts = row['boosts']
        checks['boosts'] = all(predicted['boosts'].get(k) == boosts[k] for k in ('before', 'after'))
        # An alternative pair is admissible only if the two resets are the
        # entire discrepancy and every other slot has the correct debit.
        def valid_pair(start, pp):
            paid = start.copy()
            paid[str(row['skill'])] -= 1
            cleared = changed_to_zero(paid, pp)
            return (paid.keys() == pp.keys() and len(cleared) == 2
                    and all(n == paid[k] or int(k) in cleared for k, n in pp.items()))
        checks['pp'] = (valid_pair(row['before']['pp'], seen['pp'])
                        and valid_pair(predicted['before']['pp'], got['pp']))
    for key in ('hit', 'foe_hit'):
        if key not in row:
            continue
        observation = row[key]
        event = predicted.get(key)
        checks[key] = event is not None and event['loss'] == observation['damage']
        if 'active_after' in observation:
            checks['after_hit'] = event is not None and event['after'] == observation['active_after']
        if 'to_pct' in observation:
            checks['hit_pct'] = (event is not None
                                 and percent(event['after'], predicted['cap']) == observation['to_pct'])
    return checks


def resolve(b, row):
    u, v = b.front(0), b.front(1)
    result = dict(turn=b.turn, before=endpoint(u, v), cap=v.maxhp, boosts={},
                  suppression=v.value('星火抑制'), conversion=u.charges['转化'],
                  reduction=v.value('奔流减粉'))

    def observe(battle, next_phase):
        if next_phase == '后手行动':
            result['boosts']['before'] = [u.stages[k] for k in STAGES]
        if battle.phase == '后手行动' and next_phase == '行动结束':
            result['boosts']['after'] = [u.stages[k] for k in STAGES]

    b.phase_observer = observe
    try:
        result['log'] = b.step(row['skill'], row['foe_skill'])
    finally:
        b.phase_observer = None
    book = b.ledger.report(b)
    if any(r['residual'] for r in book['net']):
        raise ValueError('本回合有未在账本中解释的体力变化')
    # A command may have been selected yet never executed (control, KO, lost PP).
    result['moves'] = [r['move'] for r in book['pp'] if r['reason'] == '出招']
    result['pp_events'] = [r for r in book['pp'] if r['target']['side'] == 0]
    result['events'] = book['events']
    for key, side, skill in (('hit', 1, row['skill']), ('foe_hit', 0, row['foe_skill'])):
        hits = [e for e in book['events'] if e['kind'] == '攻击' and e['skill'] == skill
                and e['target']['side'] == side]
        if len(hits) == 1:
            result[key] = hits[0]
    result['after'] = endpoint(u, v)
    result['pp_exact'] = result['after']['pp'] == row['after']['pp']
    result['checks'] = compare(row, result)
    return result


def replay(b, rows, *, anchor=False, omit=()):
    """Never restore hidden effects. Diagnostic omissions apply to the last turn only."""
    if omit and (not anchor or set(omit) - {'星火抑制', '转化', '奔流减粉'}):
        raise ValueError('只允许在独立的校准分支对照指定状态')
    turns, stop = [], None
    for row in rows:
        if b.done or b.pending or b.turn != row['turn']:
            stop = dict(turn=row['turn'], reason='已结束、需要换人或回合不符')
            break
        if anchor:
            restore_visible(b, row['before'])
        if omit and row is rows[-1]:
            for key in ('星火抑制', '奔流减粉'):
                if key in omit:
                    b.front(1).effects.pop(key, None)
            if '转化' in omit:
                b.front(0).charges.pop('转化', None)
        unavailable = [m for s, m in enumerate((row['skill'], row['foe_skill']))
                       if m not in b.actions(s)]
        if unavailable:
            stop = dict(turn=row['turn'], reason='录像技能不可选', moves=unavailable)
            break
        turns.append(resolve(b, row))
    first = next((r['turn'] for r in turns if not all(r['checks'].values())), None)
    if first is None and stop:
        first = stop['turn']
    return dict(anchored=anchor, omitted=list(omit), turns=turns, stop=stop, first_gap=first)


def scenario(left, right, seed, host=0, stars=0):
    # Optional bench sensitivity only. No switch or extra live action is assumed.
    return Battle([left] + ([3291] if stars & 1 else []),
                  [right] + ([3291] if stars & 2 else []), seed=seed, host=host, audit=True)


def controls(left, right, seed, rows):
    results = []
    for turn, switches in ((2, [(), ('奔流减粉',)]), (3, [(), ('奔流减粉',)]),
                           (4, [(), ('星火抑制',)]),
                           (8, [(), ('星火抑制',), ('转化',), ('星火抑制', '转化')])):
        for omit in switches:
            # Every branch starts fresh. Prefix steps consume the same RNG stream.
            run = replay(scenario(left, right, seed), rows[:turn], anchor=True, omit=omit)
            if run['stop']:
                results.append(dict(turn=turn, omitted=omit, stop=run['stop']))
                continue
            last = run['turns'][-1]
            hit = last.get('foe_hit', {})
            results.append(dict(turn=turn, omitted=omit, suppression=last['suppression'],
                                conversion=last['conversion'], damage=hit.get('loss'),
                                reason=hit.get('reason'), reduction=last['reduction'],
                                final=last['after']['active']))
    return results


def sweep(op, rows, groups, caps, seeds, *, stars=0):
    """Fixed Cartesian product. All paths are counted, including early stops."""
    left = [member(g, op['max']) for g in groups.values() if g['sprite_id'] == op['actor']]
    right = [member(g, cap if cap is not None else g['base_snapshot']['hp'])
             for g in groups.values() if g['sprite_id'] == op['foe'] for cap in caps]
    if not left or not right or seeds < 1:
        raise ValueError('没有可用配置、体力候选或随机种子')
    gaps, stopped = Counter(), Counter()
    counts = [Counter() for _ in rows]
    hp = [[] for _ in rows]
    for u, v, host, seed in product(left, right, (0, 1), range(seeds)):
        run = replay(scenario(u, v, seed, host, stars), rows)
        gaps[run['first_gap'] or 0] += 1
        stopped[run['stop']['turn'] if run['stop'] else 0] += 1
        for i, step in enumerate(run['turns']):
            hp[i].append(step['after']['active'])
            counts[i].update(step['checks'])
            counts[i]['pp_exact'] += step['pp_exact']
            counts[i]['all'] += all(step['checks'].values())
            event = step.get('foe_hit')
            if event and event['reason'] == '星火抑制':
                counts[i]['suppressed'] += 1
    turns = [dict(turn=r['turn'], reached=len(values), counts=dict(c),
                  hp_range=[min(values), max(values)] if values else None)
             for r, values, c in zip(rows, hp, counts)]
    return dict(seeds=seeds, host=[0, 1], stars=stars, runs=sum(gaps.values()),
                no_gap=gaps.pop(0, 0), completed=stopped.pop(0, 0),
                first_gap=dict(gaps), stopped=dict(stopped), turns=turns)


def audit(seed=1, seeds=0):
    from .field_constraints import constraints
    from .field_timing import study
    op, rows = observations()
    options = capacity_history(rows)
    # Restrict the HP assumption using T6 and T7. Do not fit the T8 attack.
    caps = [n for mode, n in options[1]['options'] if mode == 'round']
    if not caps:
        raise ValueError('前两次受击没有兼容上限，不能继续按一位小数校准')
    groups = panel_groups()
    left, right = member(groups[2824], op['max']), member(groups[2469], max(caps))
    report = dict(bvid=op['bvid'], rules=CURRENT_RULES, shares=[2824, 2469],
                  seed=seed, capacity_history=options, assumed_foe_max=right['panel']['hp'],
                  observed=rows, continuous=replay(scenario(left, right, seed), rows),
                  anchored=replay(scenario(left, right, seed), rows, anchor=True),
                  hypotheses=hypotheses(op, rows, caps, left['resist']['百分比']),
                  controls=controls(left, right, seed, rows), timing=study(op, rows, groups),
                  constraints=constraints())
    if seeds:
        report['sweep'] = sweep(op, rows, groups, caps, seeds)
        # The first five turns can be checked without any later HP estimate.
        report['native_caps'] = sweep(op, rows[:5], groups, [None], seeds)
    return report


LABELS = dict(moves='出招顺序', hp='戎体力', foe_pct='东辉百分比', pp='戎次数',
              boosts='强化', hit='戎红伤', foe_hit='东辉红伤', after_hit='受击后体力', hit_pct='受击后百分比')


def describe(report):
    print(f"规则 {report['rules']} · {report['bvid']} 首局 · 仅用于核对，不作胜率评测")
    print(f"假设面板 {report['shares']}，东辉上限 {report['assumed_foe_max']}，种子 {report['seed']}")
    print("逐回合校准仅重置双方可见体力和戎的次数。隐藏状态仍由引擎累积。")
    for key, title in (('continuous', '连续'), ('anchored', '逐回合校准')):
        run = report[key]
        print(f"\n{title}    戎实测/模拟    东辉实测/模拟    差异")
        for step in run['turns']:
            row = report['observed'][step['turn']-1]
            a, b = row['after'], step['after']
            diff = '、'.join(LABELS[k] for k, ok in step['checks'].items() if not ok)
            if not step['pp_exact'] and step['checks']['pp']:
                diff += '（清空两项，随机槽位不同）'
            print(f"{step['turn']:>3}       {a['active']}/{b['active']}       "
                  f"{a['foe_pct']:5.1f}/{b['foe_pct']:5.1f}%     {diff or '可比项相符'}")
        if stop := run['stop']:
            print(f"第 {stop['turn']} 回合停止，{stop['reason']} {stop.get('moves', '')}")
    print('\n独立算术假设（未改引擎，不能单凭相符认定正式服规则）')
    pp = report['hypotheses']['starfire_pp']
    print(f"第 5 回合星火 PP，先扣再回 {pp['spend_first']}，先回再扣 {pp['refund_first']}，"
          f"画面 {pp['observed']}。")
    study = report['timing']
    choices, red = study['starfire'], study['red']
    print(f"在独立的种子 {study['seed']} 下，第 4 回合分别不续第 2 次、第 3 次、两次都不续，"
          f"静默红伤为 {choices['omit_second']['red']}、{choices['omit_third']['red']}、"
          f"{choices['omit_both']['red']}。整招无效为 {choices['whole_invalid']['red']}。")
    low, high = red['variants']['plain']['range']
    print(f"放行静默后，{red['cases']} 个面板与浮动组合的普通红伤为 {low}～{high}，"
          f"其中 {red['variants']['plain']['matches']} 个等于实测 {red['observed']}。")
    joint = report['constraints']
    counts = '，'.join(f"{name} 式 {len(info['matches'])} 对" for name, info in joint['models'].items())
    print(f"附加套装与取整假设后，同时满足四个红字的面板共 {counts}。"
          f"直接套用装备后体力也符合实录的面板有 {len(joint['hp_fits'])}/{joint['panel_pairs']} 对。")
    pp_cases = study['pp']['joint']
    print(f"两次星火共五格 PP 联合核对，{len(pp_cases)} 种条件中有 "
          f"{sum(c['compatible'] for c in pp_cases)} 种相容。先回后扣和不补当次消耗的终点相同。")
    for case in report['hypotheses']['conditional_hp']:
        if len(case['matches']) == len(case['values']):
            print(f"东辉上限 {case['cap']}，吸取回 {case['heal']}、狂浪扣 {case['loss']}、"
                  f"大雨另扣 {case['extra']}，与第 2、3、5、6 回合的戎体力端点相容。")
    if 'sweep' in report:
        grid = report['sweep']
        print(f"\n同一局的 {grid['runs']} 组假设中，{grid['completed']} 组能执行至第 8 回合，"
              f"{grid['no_gap']} 组全程可比项相符。")
    print('仍有实战差异。' if has_gap(report) else '在这些条件下可比项相符，未验证隐藏信息。')


def has_gap(report):
    return any(report[k]['first_gap'] is not None for k in ('continuous', 'anchored'))


def main():
    parser = argparse.ArgumentParser(description='用录像双方横幅重放首局八回合，默认打印差异。')
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--sweep', type=int, default=0, metavar='N', help='每个面板和房主组合跑 0 至 N−1 号种子')
    parser.add_argument('--json', action='store_true', help='输出逐笔账本、次数变化和对照分支')
    parser.add_argument('--html', action='store_true', help='另存可展开的核对页到 build/field-compare')
    parser.add_argument('--strict', action='store_true', help='存在实战差异或中断时返回状态码 1')
    args = parser.parse_args()
    if args.sweep < 0:
        parser.error('种子数量不能为负数')
    report = audit(args.seed, args.sweep)
    if args.html:
        from replays.field.report import render
        target = ROOT / 'build/field-compare/实战逐回合核对.html'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(report, LABELS), encoding='utf8')
        if not args.json:
            print(target)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        describe(report)
    return int(args.strict and has_gap(report))


if __name__ == '__main__':
    raise SystemExit(main())
