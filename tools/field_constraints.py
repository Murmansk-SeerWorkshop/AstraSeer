"""Joint arithmetic tests for the first eight turns. Run python3 -m tools.field_constraints.

Only the four red numbers select rolls. HP, intervening displays and healing are
separate checks. No sample here identifies a build, random seed or server rule.
"""
import json
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROSTER = ROOT / 'data/roster/ranked120'
ROLLS = range(217, 256)
TURNS = (4, 6, 7, 8)
# SeerAPI 447 / 429, not the original suits on the shared panels.
ACTOR_HP, FOE_HP, FOE_DEF = 60, 105, 55
RESIST = 35


def _read(path):
    return json.loads(path.read_text(encoding='utf8'))


def _rows():
    first = _read(ROOT / 'replays/field/alpha_opening.json')
    tail = [r for r in _read(ROOT / 'replays/逐回合实战.json')
            if r['bvid'] == first['bvid'] and 6 <= r['turn'] <= 8]
    turns = first['turns'] + tail
    if (first['game'] != 1 or (first['actor'], first['foe']) != (4950, 4422)
            or [r['turn'] for r in turns] != list(range(1, 9))
            or any(r[k] != first[k] for r in tail for k in ('published', 'actor', 'foe', 'max'))
            or any(r['before'] != turns[r['turn'] - 2]['after'] for r in tail)
            or first['initial']['active'] != first['max']):
        raise ValueError('首局身份或连续血条已变化，请复核转录。')
    if ([r['skill'] for r in turns] != [29466, 29467, 29467, 29467, 29466, 38567, 38566, 38567]
            or [r['foe_skill'] for r in turns] != [28090, 28091, 28090, 36141] * 2
            or [r['first'] for r in turns] != ['actor', 'actor', 'foe', 'foe',
                                                'actor', 'actor', 'actor', 'foe']):
        raise ValueError('技能或先后手与条件模型不符。')
    return {0: first['initial'], **{r['turn']: r for r in turns}}


def _panels():
    # A narrow model. Reject incompatible data instead of silently reusing the arithmetic.
    c, e = (_read(ROSTER / f'{name}.json') for name in ('combat', 'effect_refs'))
    moves = [c['skills'][str(i)][:3] for i in (36141, 38567, 38566)]
    params = [(29467, 1647, [4, 3, 2, 300]), (38567, 2588, [200, 1, 25, 100]),
              (38566, 1343, [1]), (36141, 1613, [200, 200]), (28091, 776, [2]),
              (28091, 1855, [4, 1, 3])]
    if (c['resource_hash']['skill'] != e['resource_hash']['skill']
            or moves != [[1, 116, 85], [1, 61, 160], [2, 61, 160]]
            or any(dict(e['skills'][str(s)]).get(i) != a for s, i, a in params)
            or e['souls']['1639'] != [2025, [3, 100, 20, 1, 3, 1]]):
        raise ValueError('技能或魂印参数已变化，请复核计算条件。')
    groups = {4950: {}, 4422: {}}
    for line in (ROOT / 'training/data/core.jsonl').read_text(encoding='utf8').splitlines():
        r = json.loads(line)
        if r['sprite_id'] in groups:
            if r['level'] != 100 or any(r['damage_reduction_pp'][k] != RESIST
                                        for k in ('critical', 'fixed', 'percent')):
                raise ValueError('分享等级或抗性不适用此公式。')
            groups[r['sprite_id']][r['reference_share_id']] = r['base_snapshot']
    if not all(groups.values()):
        raise ValueError('缺少戎或东辉的分享面板。')
    return groups[4950], groups[4422]


def _pct(hp, cap, nearest=True):
    return ((2000 * hp + int(nearest) * cap) // (2 * cap)) / 10


def _window(cap, shown, nearest):
    # All integer HP displaying this tenth of one percent.
    n = round(shown * 10) * 2 - int(nearest)
    return range(max(0, (n * cap + 1999) // 2000), min(cap, ((n + 2) * cap - 1) // 2000) + 1)


def _windows(six, seven, eight):
    """Infer T6 without either T6 number. Independently test a full refill before T8."""
    if (six['from_pct'] != 100 or seven['from_pct'] != 100
            or seven['to_pct'] != eight['from_pct'] or not 0 < seven['to_pct'] < 99.9):
        raise ValueError('需要 T6、T7 从满血开始且 T7、T8 显示相接。')
    loss = seven['damage']
    refilled, continuous, same, truncated = set(), [], [], []
    for nearest in (True, False):
        # Invert display(M-loss,M). Upper endpoint of the display bin is open.
        top = 2000 + int(nearest) - 2 * round(seven['to_pct'] * 10)
        for cap in range((2000 * loss + top - 1) // top, (2000 * loss - 1) // (top - 2) + 1):
            refilled.add(_pct(cap - eight['damage'], cap, nearest))
            starts = [h for h in _window(cap, eight['from_pct'], nearest)
                      if _pct(h - eight['damage'], cap, nearest) == eight['to_pct']]
            for hp in _window(cap, six['to_pct'], nearest):
                if nearest and starts:
                    same.append([cap, cap - hp])
                if cap - loss in starts:
                    (continuous if nearest else truncated).append([cap, cap - hp])
    return dict(continuous=continuous, same_display=same, truncate=truncated,
                refilled_pct=sorted(refilled))


def _base(power, attack, defense, denominator=1):
    # floor((42*power*A/(50*D)+2)*1.5). A may keep its fractional stage.
    return 3 + 63 * power * attack // (50 * defense * denominator)


def _hit(model, turn, base, roll, crit=False, charged=False):
    # Turn 0 denotes incoming T8 Silence. T7 purge removed 776, unlike T4.
    if turn in (0, 4):
        ordinary = 140 if charged else 100
        double = 2 if turn == 4 else 1
        if model == 'A':
            return base * ordinary * roll * double * 90 // (255 * 10000)
        value = (base * ordinary // 100 * roll // 255) * double
        return value - value // 10
    # 2149 +50%, high-HP 447 +20%, first-action 2588 +200% only at T6.
    bonus = 370 if turn == 6 else 170
    factor = (100 - RESIST) * 2 if crit else 100
    if model == 'A':
        return base * bonus * roll * factor // (255 * 10000)
    return (base * bonus // 100) * roll * factor // (255 * 100)


def _compatible(model, k, j):
    """Can the same post-soul attack and defense give T6 base k and T8 base j?"""
    # Model A: floor(X)=j, floor(2X/3+1)=k. Intersect half-open intervals.
    gap = 2*j - 3*k
    if -5 < gap < 0:
        return True  # Also works for B by scaling attack to a multiple of three.
    if model == 'A' or gap <= -5:
        return False
    # B loses (2a mod 3)/3 attack. For positive gap, 5*d*gap < 2*1008.
    # At gap=0, 2a mod 3 is 2 or 1. The corresponding remainder
    # intervals (see 伤害条件.md) repeat every 3024 defenses.
    if gap == 0:
        return any(0 < r <= 1008 or 1512 < r <= 2016
                   for r in (5*d*(j-3) % 3024 for d in range(1, 3025)))
    for d in range(FOE_DEF + 1, 2015 // (5*gap) + 1):
        lo = max(101, (5*d*(j-3) + 1007) // 1008)
        hi = (5*d*(j-2) - 1) // 1008
        if any(_base(160, 2*a//3, d) == k for a in range(lo, hi+1)):
            return True
    return False


def _inverse(model, d6, d8):
    def candidates(t, damage):
        # Invert the last floor for each roll and critical state. B has
        # another floor on the ordinary bonus before the random multiplier.
        g = 370 if t == 6 else 170
        for crit in (False, True):
            bases = set()
            for roll in ROLLS:
                f = roll * (130 if crit else 100)
                den = 25500
                if model == 'A':
                    f, den = f*g, den*100
                lo, hi = (damage*den+f-1)//f, ((damage+1)*den-1)//f
                if model == 'B':
                    lo, hi = (100*lo+g-1)//g, (100*(hi+1)-1)//g
                bases.update(range(max(3, lo), hi+1))
            for base in sorted(bases):
                yield base, crit
    return [dict(base=[k, j], crit=[c, v])
            for (k, c), (j, v) in product(candidates(6, d6), candidates(8, d8))
            if _compatible(model, k, j)]


def _chain(maxhp, cap, red, converted):
    """Forward arithmetic only. No observed intermediate HP or PP is supplied."""
    def net(n):
        return n - n*RESIST//100

    def heal(hp, amount):
        return min(maxhp, hp + amount)

    d4, d6, d7, d8 = red
    wave, drain, fixed = net(maxhp//3), cap//3, net(400)
    # Conditional 50 white on three valid Rains, nominal drain even at zero loss.
    hp = [maxhp - 50]
    hp.append(heal(hp[-1], drain) - wave)
    hp.append(heal(hp[-1] - wave - 50, drain))
    after_red = hp[-1] - d4
    low = after_red - fixed - wave - net(cap*15//100)
    restored = heal(low, 200 if low*2 < maxhp else 100)
    hp.append(heal(restored, drain * (2 if restored*2 < maxhp else 1)))
    hp.append(heal(hp[-1], drain) - wave - 50)
    hp.append(heal(heal(hp[-1], d6), drain) - wave)
    hp.append(heal(hp[-1], drain) - net(300))

    def last(credit):
        before = heal(hp[6], credit) - fixed
        before = heal(before, 200 if before*2 < maxhp else 100)
        return heal(before, d8) - net(maxhp//8)

    hp.append(last(converted))
    # No red hit in T1-5, with nominal drain and 100% non-red reduction.
    # Wave fully heals T6. 1613 heals before T8's red, then 447 loses 60%.
    sixth = min(cap, cap - d6 + cap)
    seventh = sixth - d7
    pre = min(cap, seventh + fixed)
    final = pre - d8 - net(200)*40//100
    enemy = [cap]*5 + [sixth, seventh, final]
    return dict(cap=cap, actor_hp=hp, t4_after_red=after_red, without_conversion=last(0),
                foe_pct=[_pct(n, cap) for n in enemy], t6_after_red=_pct(cap-d6, cap),
                immediate_pct=_pct(pre-d8, cap), red_only_pct=_pct(seventh-d8, cap),
                foe_nonred=final-(seventh-d8))


def _analyse(rows):
    left, right = _panels()
    windows = _windows(*(rows[i]['hit'] for i in (6, 7, 8)))
    caps = sorted({m for m, _ in windows['continuous']})
    targets = [rows[4]['foe_hit']['damage']] + [rows[t]['hit']['damage'] for t in TURNS[1:]]
    models = {m: dict(matches=[], inverse=_inverse(m, targets[1], targets[3])) for m in 'AB'}
    maxhp, hp_fits = rows[0]['active'], []
    for (i, u), (j, v) in product(sorted(left.items()), sorted(right.items())):
        equipped = [u['hp'] + ACTOR_HP, v['hp'] + FOE_HP]
        if equipped[0] == maxhp and equipped[1] in caps:
            hp_fits.append([i, j])
        attack, defense = u['attack'] + 100, v['defense'] + FOE_DEF
        for model, entry in models.items():
            six = (_base(160, 2*attack, defense, 3) if model == 'A'
                   else _base(160, 2*attack//3, defense))
            bases = [_base(85, v['attack'], u['defense']), six,
                     _base(160, u['specialAttack'], v['specialDefense'] + FOE_DEF),
                     _base(160, attack, defense)]
            hits = [[dict(roll=r, crit=c) for c in ([False] if t == 4 else [False, True])
                     for r in ROLLS if _hit(model, t, b, r, c) == goal]
                    for t, b, goal in zip(TURNS, bases, targets)]
            if not all(hits):
                continue
            red = [_hit(model, t, b, **choices[0]) for t, b, choices in zip(TURNS, bases, hits)]
            bounds = {key: [_hit(model, 0, bases[0], r, charged=charged) for r in (217, 255)]
                      for key, charged in [('charged', True), ('spent', False)]}
            paths = []
            for cap in caps:
                path = _chain(maxhp, cap, red, bounds['charged'][0])
                path['incoming_ranges_same_hp'] = all(
                    _chain(maxhp, cap, red, amount)['actor_hp'] == path['actor_hp']
                    for lo, hi in bounds.values() for amount in range(lo, hi+1))
                path['endpoints_match'] = all(
                    (a, f) == (rows[n]['after']['active'], rows[n]['after']['foe_pct'])
                    for n, (a, f) in enumerate(zip(path['actor_hp'], path['foe_pct']), 1))
                path['immediate_match'] = path['immediate_pct'] == rows[8]['hit']['to_pct']
                path['red_only_match'] = path['red_only_pct'] == rows[8]['hit']['to_pct']
                paths.append(path)
            entry['matches'].append(dict(shares=[i, j], equipped_hp=equipped, base=bases,
                                         hits=hits, red=red, conversion=bounds, paths=paths))
    checks = [dict(cap=m, loss_match=n == targets[1], recovery_match=n == rows[6]['floats']['foe'])
              for m, n in windows['continuous']]
    return dict(conditional_only=True, turns=list(TURNS), targets=targets, suits=[447, 429],
                observed_actor_max=maxhp,
                t6_checks=checks, observed_t8_pct=rows[8]['hit']['to_pct'],
                panel_pairs=len(left)*len(right), hp_fits=hp_fits, windows=windows, models=models)


def constraints():
    """JSON-ready diagnostic. No simulator mutation, cache, or network access."""
    return _analyse(_rows())


if __name__ == '__main__':
    print(json.dumps(constraints(), ensure_ascii=False, indent=2))
