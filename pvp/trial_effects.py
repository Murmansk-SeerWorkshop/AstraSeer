"""Partial, opt-in interpretation of ordinary SeerAPI clauses for trial pets.

The snapshot is data, not an implementation of the server. Each row needs an
explicit handler, timing and validated arguments. Keep the original row order
and duplicate IDs. Unsupported clauses have no gameplay or RNG side effects.
"""
from dataclasses import dataclass, replace
from functools import lru_cache

from . import primitives as fx, skill_terms as shared, trial_souls
from .catalog import STAGES, effectiveness, parts
from .state import CURRENT_RULES
from .terms import references, status_name, trigger_tag


# Supported ordinary effects at v2026.12.27-1620. Reuse the same handlers,
# but never grant newly implemented clauses to a saved rules-v1 battle.
_V1_EFFECTS = frozenset({
    1, 2, 3, 4, 5, 10, 11, 12, 14, 15, 16, 29, 30, 31, 33, 37, 39, 40, 42, 43, 46, 47, 48,
    52, 54, 57, 58, 77, 85, 87, 88, 93, 99, 101, 125, 143, 180, 191, 408, 417, 426, 438, 440,
    444, 447, 450, 475, 478, 486, 499, 511, 514, 521, 532, 567, 570, 572, 583, 585, 597, 599,
    619, 620, 636, 645, 677, 679, 681, 683, 693, 699, 700, 707, 733, 749, 756, 760, 776, 781,
    792, 794, 795, 797, 805, 821, 835, 843, 847, 849, 852, 867, 868, 877, 881, 885, 889, 893,
    911, 913, 928, 936, 937, 942, 946, 959, 962, 971, 993, 1001, 1005, 1014, 1048, 1052, 1054,
    1055, 1056, 1065, 1082, 1115, 1121, 1129, 1164, 1167, 1179, 1187, 1208, 1221, 1232, 1233,
    1239, 1241, 1257, 1258, 1283, 1284, 1297, 1326, 1355, 1399, 1440, 1441, 1475, 1482, 1568,
    1605, 1647, 1683, 1684, 1926, 1930, 1955, 1974, 2218,
})

_INHERENT = {881, 699, 760}  # priority, pierce and effectiveness live in Battle
# These clauses require the separate trial dispatch points introduced after
# rules 2. Keep even the removable marker out of earlier battles.
_PRIORITY = {779: (), 1002: (1,), 2302: ()}
_VERDICT = {
    820: ((1, 2), (2, 1), (2, 2)), 984: ((2,), (3,)), 1128: ((1,),),
    1156: ((),), 1218: ((2, 1), (2, 2)), 1821: ((2,), (5,)), 1960: ((2,), (3,)),
    2105: ((),),  # 38009 [1] and 38541 / 1156 [3] remain unresolved.
}
PHASE_EFFECTS = {'击败判定': tuple(_VERDICT), '回合结束': (433,), '先制计算': tuple(_PRIORITY)}
_V3_EFFECTS = frozenset(eid for group in PHASE_EFFECTS.values() for eid in group)
_INVALID = {1794: (2, 1, 50), 2086: (), 2280: (), 2593: ()}
_SHARED = {3, 10, 11, 14, 15, 29, 33, 42, 43, 46, 48, 54, 58, 191, 417, 570, 749}
_PREPARE = {2: 0, 30: 0, 31: 2, 37: 2, 40: 0, 88: 2, 447: 1, 511: 3, 567: 0,
            645: 2, 769: 1, 795: 2, 925: 1, 1048: 1, 1129: 2, 1568: 0, 1930: 3}
_ON_HIT = {1: 0, 52: 1, 101: 1, 475: 2, 499: 1, 700: 1, 792: 0, 821: 1, 877: 1,
           1082: 2, 1083: 0, 1106: 3, 1120: 2, 1214: 1, 1249: 1, 1258: 2, 1283: 1,
           1284: 1, 1355: 1, 1613: 2, 2619: 1}
_STATUS = {12: '烧伤', 16: '睡眠', 99: '混乱'}
_TIMED = {47: ('免弱化', fx.ON_ACTION, False), 478: ('封属', fx.ON_ACTION, True),
          486: ('无视强化', fx.NEXT, False), 679: ('禁疗', fx.ON_ACTION, True),
          922: ('反馈', fx.NOW, False), 1478: ('禁换', fx.NEXT, True),
          1683: ('锁强化', fx.ON_ACTION, False), 1684: ('锁弱化', fx.ON_ACTION, True)}
_CHARGES = {1314: '攻击转化', 1440: '免异常', 1926: '穿免攻'}
_PAIRED = {77: ('用招回复', fx.NOW, False), 125: ('承伤上限', fx.ON_ACTION, False),
           408: ('抵减', fx.ON_ACTION, False), 440: ('耗竭', fx.ON_ACTION, True),
           619: ('降先制', fx.NEXT, True), 741: ('免大伤', fx.ON_ACTION, False),
           843: ('先制', fx.NEXT, False)}
_BOOSTS = {885, 893, 911, 946, 962, 993, 1001, 1014, 1326}
_PULSES = {57: ('随招恢复', 2), 532: ('随招恢复附伤', 2), 597: ('随招吸取', 2),
           677: ('随招吸强', 1), 707: ('低血恢复', 3), 717: ('吸取低血加疗', 3),
           924: ('攻击吸取', 2), 1065: ('低血恢复附伤', 3), 1531: ('随招固伤或真伤', 3),
           1647: ('随招吸取或真伤', 4), 1674: ('随招吸取未伤追加', 3),
           1695: ('随招满血改附伤', 3), 1892: ('随招定额吸取', 4)}


@fx.primitive('反转自身弱化')
def _reverse(b, u, v, transfer=False):
    changes = b.reverse_down(u)
    if transfer:
        for key, amount in changes.items():
            b.change(v, -amount, (key,))
    return changes


@fx.primitive('反转对手强化')
def _reverse_foe(b, u, v):
    return b.reverse_up(v)


@fx.primitive('恢复场下精灵体力')
def _bench_heal(b, u, v, amount):
    return sum(b.heal(p, amount) for p in b.teams[u.side] if p is not u)


@fx.primitive('技能 PP 变化')
def _pp(b, u, v, loss, gain, stop):
    paid = b.pp(v, -loss)
    restored = b.pp(u, gain) if gain else 0
    sid = v.temp['选择编号']
    if stop and sid and not v.pp.get(sid, 0) and not v.acted:
        v.give('停动', 1, removable=False)
    return paid or restored


@fx.primitive('概率判定')
def _chance(b, u, v, percent):
    return b.chance(percent/100)


@fx.primitive('对手异常判定')
def _has_status(b, u, v, status):
    return status in v.status


@fx.primitive('自身未免疫')
def _not_immune(b, u, v, kind):
    return not b.immune(u, kind)


@fx.primitive('按对手体力上限附伤')
def _foe_damage(b, u, v, percent):
    return b.damage(u, v, v.maxhp*percent//100, '百分比')


@fx.primitive('附加自身状态或强化')
def _stars(b, u, v, duration, status, boost):
    if status in u.status:
        return b.change(u, boost)
    return b.inflict(u, u, status, duration)


@fx.primitive('条件强化')
def _boost(b, u, v, eid, step, condition):
    if eid == 885:
        double = u.hp > v.hp
    elif eid == 946:
        double = u.hp < v.hp
    elif eid == 893:
        double = u.hp == u.maxhp
    elif eid == 911:
        double = u.up
    elif eid == 962:
        double = not u.up
    elif eid == 993:
        double = status_name(condition) in v.status
    elif eid == 1001:
        double = bool(v.status)
    elif eid == 1326:
        double = bool(u.shield)
    else:  # 1014
        double = u.hp*condition > u.maxhp
    return b.change(u, step*(2 if double else 1))


@fx.primitive('区间取值')
def _random_amount(b, u, v, recovery, minimum, maximum):
    n = b.rng.randint(minimum, maximum)
    result = b.heal(u, n) if recovery else b.damage(u, v, n, '固定')
    return fx.Outcome(bool(result), dict(rolled=n)) if b.ledger is not None else result


@fx.primitive('按比例结算')
def _hp(b, u, v, eid, base, threshold):
    if eid == 514:
        return b.damage(u, v, (v.maxhp-v.hp)*base//100, '百分比')
    if eid == 1257:
        return not v.status and b.drain(u, v, v.maxhp//base)
    low = u.hp*threshold < u.maxhp
    if eid == 1241:
        return b.drain(u, v, base*(2 if low else 1), '固定')
    n = u.maxhp*base*(2 if low else 1)//100 if eid == 852 else u.maxhp//base
    damage = b.damage(u, v, n, '百分比') if eid != 1239 or low else 0
    return b.heal(u, n) or damage


def _percent(u, sid, base, step, limit):
    return min(limit, base+step*max(0, u.uses[sid]-1))


@fx.primitive('累计百分比附伤')
def _rising_damage(b, u, v, sid, eid, base, step, limit):
    basis = u.stat('spa')+u.stat('spe') if eid == 1163 else u.maxhp
    return b.damage(u, v, basis*_percent(u, sid, base, step, limit)//100, '百分比')


@fx.primitive('累计吸取')
def _drain(b, u, v, sid, base, step, limit):
    return b.drain(u, v, v.maxhp*_percent(u, sid, base, step, limit)//100)


def _shared_effect(sid, eid, a):
    # shared._single looks up a unique EID for the whole move. Trial rows may
    # repeat, so validate this occurrence before using the same hit primitive.
    if sid == 21741 and eid == 58:
        if len(a) != 2 or a[0] != a[1]:
            return None
    elif len(a) != shared._ARITY[eid]:
        return None
    if eid in shared._STATUS:
        valid = 0 <= a[0] <= 100
    elif eid == 42:
        valid = a[0] > 0 and a[1] == 1
    elif eid == 417:
        valid = 0 <= a[0] < 6 and 0 <= a[1] <= 100
    elif eid == 749:
        valid = 0 <= a[0] <= 100 and 1 <= a[1] <= 6
    else:
        valid = all(n > 0 for n in a)
    return shared._hit(eid, a) if valid else None


def _effect(sid, eid, a):
    """Compile one clearly scoped hit clause. Unknown shapes deliberately fall through."""
    if eid in _SHARED:
        return _shared_effect(sid, eid, a)
    if eid in _STATUS and len(a) == 1 and 0 <= a[0] <= 100:
        return fx.inflict(_STATUS[eid], a[0]/100)
    if eid == 585 and len(a) == len(STAGES):
        nonzero = set(a) - {0}
        if len(nonzero) == 1 and 1 <= max(nonzero) <= 6:
            return fx.change(max(nonzero), tuple(k for k, n in zip(STAGES, a) if n))
    if eid in _TIMED and len(a) == 1 and a[0] > 0:
        key, start, foe = _TIMED[eid]
        return fx.give(key, a[0], start=start, foe=foe)
    if eid in _CHARGES and len(a) == 1 and a[0] > 0:
        return fx.charges(_CHARGES[eid], a[0])
    if eid in _PAIRED and len(a) == 2 and min(a) > 0:
        key, start, foe = _PAIRED[eid]
        return fx.give(key, *a, start=start, foe=foe)
    if eid in _PULSES:
        key, arity = _PULSES[eid]
        if len(a) != arity:
            return None
        # 1531 mode 1 (29188) has a different, unverified HP basis.
        if eid == 1531:
            if a[2] != 0 or min(a[:2]) <= 0:
                return None
        elif min(a) <= 0:
            return None
        # Record the source skill on the removable marker. used() reads its
        # own validated parameters, never the opponent's or another loadout's.
        return fx.give(key, a[0], sid, start=fx.NEXT if eid == 924 else fx.NOW)
    if eid in _BOOSTS and len(a) == (2 if eid in (993, 1014) else 1) and 1 <= a[0] <= 6:
        if eid == 993:
            status_name(a[1])
        if eid != 1014 or a[1] > 0:
            return _boost(eid, a[0], a[1] if len(a) == 2 else None)
    if eid in (450, 683) and len(a) == 2 and 0 <= a[0] <= a[1]:
        return _random_amount(eid == 450, *a)
    if eid in (426, 693, 1475) and len(a) == 2 and a[0] > 0 and 0 < a[1] <= (200 if eid == 693 else 100):
        key = {426: '闪避攻击', 693: '额外增伤', 1475: '减粉'}[eid]
        return fx.give(key, a[0], a[1]/100, start=fx.NEXT if eid == 693 else fx.ON_ACTION)
    if eid == 971 and len(a) == 3 and a[2] == 2 and min(a) > 0:
        return fx.give('吸取', *a[:2])  # shared after_use handles the half-HP check
    if eid == 849 and len(a) == 2 and a[0] > 0 and 1 <= a[1] <= len(STAGES):
        return fx.give('青萝', *a)  # engine invokes forest.before before damage
    if eid == 599 and len(a) == 3 and a[0] > 0 and a[1] == 2 and 1 <= a[2] <= 100:
        return fx.give('减伤', a[0], a[2]/100, start=fx.ON_ACTION)
    if eid == 620 and len(a) == 2 and a[0] > 0 and 1 <= a[1] <= 16:
        return fx.give('暴击率', a[0], a[1]/16, start=fx.NEXT)
    if eid == 776 and len(a) == 1 and a[0] > 0:
        return fx.give('攻击伤害翻倍', a[0], start=fx.NEXT)
    if eid == 1179 and len(a) == 2 and a[0] > 0 and a[1] == 100:
        return fx.purge().then(fx.charges('翻倍', a[0]))
    if eid == 1121 and len(a) == 2 and a[0] > 0 and a[1] == 50:
        return fx.charges('粉减半', a[0])
    if eid == 583 and len(a) == 1 and 1 <= a[0] <= 5:
        return fx.drain_pp(a[0])
    if eid == 681 and len(a) == 1 and a[0] > 0:
        return fx.give('必中', a[0], start=fx.NEXT).then(fx.give('必暴', a[0], start=fx.NEXT))
    if eid in (514, 1005, 1257) and len(a) == 1 and a[0] > 0:
        return _hp(eid, a[0], 1)
    if eid in (852, 1239, 1241) and len(a) == 2 and min(a) > 0:
        return _hp(eid, *a)
    if eid in (1163, 1206, 1233) and len(a) == 3 and 0 < a[0] <= a[2] <= 100 and a[1] > 0:
        return _drain(sid, *a) if eid == 1233 else _rising_damage(sid, eid, *a)
    # 神念净世斩: skill_effect_param 4/35, 0 = 自身, 1 = 不处于.
    if len(a) == 3 and a[:2] == (0, 1):
        if eid == 2606:
            return _not_immune('异常').then(fx.inflict(status_name(a[2])))
        if eid == 2607 and 1 <= a[2] <= 6:
            return _not_immune('弱化').then(fx.change(-a[2]))
        if eid == 2608 and a[2] > 0:
            return _not_immune('固定').then(fx.fixed(a[2]))
        if eid == 2609 and 0 < a[2] <= 100:
            return _not_immune('百分比').then(_foe_damage(a[2]))
    if eid in (756, 1187, 1482, 1605) and len(a) == 2 and 0 < a[0] <= 100:
        status = fx.inflict(status_name(a[1]), a[0]/100)
        if eid == 1187:
            return status.otherwise(fx.purge())
        if eid == 1482:
            return status.otherwise(fx.steal())
        return status
    if eid == 2218 and len(a) == 3 and a[0] > 0 and a[1] in (33, 34) and 1 <= a[2] <= 6:
        return _stars(a[0], status_name(a[1]), a[2])
    if eid in (39, 93, 438) and len(a) == 2 and 0 < a[0] <= 100 and a[1] > 0:
        action = {39: _pp(a[1], 0, True), 93: fx.fixed(a[1]), 438: fx.heal(a[1])}
        return _chance(a[0]).then(action[eid])
    if eid == 572 and len(a) == 3 and 0 < a[1] <= 100:
        return _has_status(status_name(a[0])).then(fx.inflict(status_name(a[2]), a[1]/100))
    if eid in (937, 2095) and len(a) == 4 and 0 < a[0] <= 100 and min(a[2:]) > 0:
        attempt = fx.inflict(status_name(a[1]), a[0]/100).otherwise(
            fx.give('降先制', *a[2:], start=fx.NEXT, foe=True))
        return fx.full().then(attempt) if eid == 2095 else attempt
    if eid in (936, 966, 1058, 1471, 2533) and len(a) == 3 and 0 < a[0] <= 100 and a[2] > 0:
        attempt = fx.inflict(status_name(a[1]), a[0]/100)
        if eid == 1471:
            fallback = fx.heal(a[2])
            return fx.clear().then(attempt.otherwise(fallback)).otherwise(fallback)
        if eid == 2533:
            return attempt.otherwise(fx.pp(a[2]))
        if eid == 966:
            return attempt.otherwise(fx.change(a[2])) if a[2] <= 6 else None
        key = '封攻' if eid == 1058 else '封属'
        return attempt.otherwise(fx.give(key, a[2], start=fx.ON_ACTION, foe=True))
    if eid == 1122 and len(a) == 2 and 1 <= a[0] <= 6:
        return fx.change(-a[0]).otherwise(fx.inflict(status_name(a[1])))
    if eid == 1119 and len(a) == 2 and min(a) > 0:
        return fx.clear_both().then(fx.give('先制', *a, start=fx.NEXT))
    if eid == 766 and len(a) == 2 and min(a) > 0:
        return fx.clear().then(fx.give('输出上限', *a, start=fx.ON_ACTION, foe=True))
    if eid == 2158 and len(a) == 1:
        return fx.cleanse().then(fx.inflict(status_name(a[0])))
    if eid == 636 and len(a) == 2 and a[0] == 0:
        return fx.clear().then(fx.inflict(status_name(a[1])))
    if eid in (1297, 1399) and len(a) == 2 and a[1] > 0:
        fallback = fx.drain(a[1]) if eid == 1297 else fx.charges('免异常', a[1])
        return fx.purge().then(fx.inflict(status_name(a[0])).otherwise(fallback)).otherwise(fallback)
    if len(a) == 1 and a[0] >= 0 and eid in (733, 889, 1054):
        return (fx.purge() if eid == 889 else _reverse()).then(fx.inflict(status_name(a[0])))
    if len(a) == 1 and a[0] > 0:
        if eid == 856:
            return fx.purge().then(fx.heal(a[0]))
        if eid == 872:
            return fx.steal().then(fx.give('封属', a[0], start=fx.ON_ACTION, foe=True))
        if eid == 905:
            return fx.clear().then(fx.give('禁疗', a[0], start=fx.ON_ACTION, foe=True))
        if eid == 1099:
            return fx.clear().then(fx.charges('免异常', a[0]))
        if eid == 2097:
            return fx.full().otherwise(fx.give('封属', a[0], start=fx.ON_ACTION, foe=True))
        if eid == 847:
            return fx.shield(a[0])
        if eid == 1955:
            return _bench_heal(a[0])
        if eid in (959, 1052) and a[0] <= 6:
            return (fx.clear() if eid == 1052 else fx.purge()).then(fx.change(a[0]))
        if eid in (805, 1441) and a[0] <= 5:
            return (fx.clear() if eid == 805 else fx.undebuff()).then(fx.drain_pp(a[0]))
        if eid in (867, 868):
            action = fx.purge() if eid == 867 else fx.clear()
            return action.then(fx.give('降先制', 1, a[0], start=fx.NEXT, foe=True))
        if eid in (1115, 1208):
            action = fx.undebuff() if eid == 1115 else _reverse()
            return action.then(fx.charges('封攻', a[0], foe=True))
        if eid == 794:
            return fx.clear().then(fx.give('免攻击', a[0], start=fx.ON_ACTION))
        if eid == 928:
            return fx.purge().then(fx.guard_team(a[0]))
        if eid == 942:
            return fx.purge().then(fx.drain(a[0]))
        if eid == 913:
            return fx.purge().then(fx.give('额外增伤', 1, a[0]/100, start=fx.NEXT))
        if eid == 1055:
            return fx.clear().then(fx.give('封攻', a[0], start=fx.NEXT, foe=True))
        if eid in (781, 797, 1056):
            action = _reverse() if eid == 1056 else fx.purge()
            return action.then(fx.give('禁疗' if eid == 797 else '封属', a[0], start=fx.ON_ACTION, foe=True))
        if eid == 1221:
            return _reverse().then(fx.charges('免异常', a[0]))
    if not a:
        if eid == 85:
            return fx.steal()
        if eid == 87:
            return fx.pp(99)
        if eid == 143:
            return _reverse_foe()
        if eid == 180:
            return fx.purge()
        if eid == 444:
            return _pp(1, 1, False)
        if eid == 521:
            return _reverse()
        if eid == 835:
            return _reverse().then(fx.heal())
        if eid == 1164:
            return _reverse_foe().otherwise(fx.clear(), fx.purge())
        if eid == 1167:
            return fx.undebuff().then(fx.heal())
        if eid == 1232:
            return _reverse(True)
        if eid == 1974:
            return fx.clear().then(fx.pp(99))


@dataclass(frozen=True)
class _Plan:
    flags: tuple
    inherent: frozenset
    prepare: tuple
    hits: tuple
    pulses: tuple
    invalid: tuple = ()
    verdict: tuple = ()
    per_turn: tuple = ()


def _valid(eid, a, schema):
    if len(a) != schema[eid] or any(n <= 0 for n in a):
        return False
    if eid == 31:
        return a[0] <= a[1] <= 10
    if eid in (88, 1129):
        return a[0] <= 100
    if eid == 511:
        return a[0]+a[2] <= 100
    if eid == 1106:
        status_name(a[2])
        return a[1] <= 100
    if eid == 1930:
        return a[2] <= 10
    if eid in (877, 1283):
        return a[0] <= 6
    return True


@lru_cache(None)
def _plan(sid, rules_version=CURRENT_RULES):
    refs = references()
    rows = refs['skills'].get(str(sid), [])
    flags = [False] * len(rows)
    if str(sid) in refs['conflicts']:
        return _Plan(tuple(flags), frozenset(), (), (), ())
    inherent, prep, hits, pulses, invalid = set(), [], [], [], []
    verdicts, per_turn = [], []
    stage_rows, indices = [], set()

    def flush():
        if stage_rows:
            hits.extend(shared._stages(sid, stage_rows[0][0], stage_rows))
            stage_rows.clear()
            indices.clear()

    for i, row in enumerate(rows):
        if (not isinstance(row, list) or len(row) != 2 or type(row[0]) is not int
                or not isinstance(row[1], list) or any(type(n) is not int for n in row[1])):
            flush()
            continue
        eid, a = row[0], tuple(row[1])
        if ((rules_version == 1 and eid not in _V1_EFFECTS)
                or (rules_version < 3 and eid in _V3_EFFECTS)):
            flush()
            continue
        expected = ('iconInherent' if eid in _INHERENT or eid in _INVALID or eid in _PRIORITY else
                    'unmarked' if eid in (31, 42) else 'iconHit')
        try:
            tag = trigger_tag(eid)
        except KeyError:
            tag = None
        if tag != expected:
            flush()
            continue
        if (eid in (4, 5) and len(a) == 3 and 0 <= a[0] < len(STAGES)
                and 0 <= a[1] <= 100 and 1 <= (a[2] if eid == 4 else -a[2]) <= 6):
            if stage_rows and (stage_rows[0][0] != eid or a[0] in indices):
                flush()
            indices.add(a[0])
            stage_rows.append((eid, a))
            flags[i] = True
            continue
        flush()
        try:
            if eid in _INHERENT and not a:
                inherent.add(eid)
            elif eid in _PRIORITY and a == _PRIORITY[eid]:
                inherent.add(eid)
            elif eid in _VERDICT and a in _VERDICT[eid]:
                verdicts.append((eid, a))
            elif (eid == 433 and len(a) == 1+len(STAGES) and a[0] in (2, 3)
                  and any(a[1:]) and set(a[1:]) <= {-1, 0, 1}):
                marker = fx.give('逐回合强化', a[0], sid)
                hits.append(replace(marker, terms=((eid, a),)))
                per_turn.append(a)
            elif eid in _INVALID and a == _INVALID[eid]:
                inherent.add(eid)
                invalid.append((eid, a))
            elif eid in _PREPARE and _valid(eid, a, _PREPARE):
                prep.append((eid, a))
            elif eid in _ON_HIT and _valid(eid, a, _ON_HIT):
                hits.append((eid, a))
            else:
                effect = _effect(sid, eid, a)
                if effect is None:
                    continue
                hits.append(replace(effect, terms=((eid, a),)))
                if eid in _PULSES:
                    pulses.append((eid, a))
        except (KeyError, ValueError):
            continue  # an unknown status or invalid shared shape affects just this clause
        flags[i] = True
    flush()
    return _Plan(tuple(flags), frozenset(inherent), tuple(prep), tuple(hits), tuple(pulses),
                 tuple(invalid), tuple(verdicts), tuple(per_turn))


def covered(sid, *, rules_version=CURRENT_RULES):
    return _plan(sid, rules_version).flags if type(sid) is int else ()


def has(sid, eid, *, rules_version=CURRENT_RULES):
    return type(sid) is int and type(eid) is int and eid in _plan(sid, rules_version).inherent


def hidden_covered(sid):
    if type(sid) is not int or sid not in (10367, 10369):
        return False
    refs = references()
    hidden = refs['hidden'].get(str(sid))
    return (str(sid) not in refs['conflicts'] and refs['skills'].get(str(sid)) == []
            and type(hidden) is int and hidden == (1 if sid == 10367 else 3))


def _record(b, c, label, eid, args, triggered):
    if b.ledger is not None:
        b.ledger.rule(b, c.user, label, bool(triggered),
                      seerapi=[dict(effect_id=eid, args=list(args))])


def priority_bonus(b, u, mid):
    """A pure delta. The engine handles loss of priority and the older 881."""
    if (b.rules_version < 3 or not u.trial_only or not u.hp
            or b.front(u.side) is not u or mid not in u.skills):
        return 0
    v = b.enemy(u)
    inherent = _plan(mid, b.rules_version).inherent
    bonus = trial_souls.priority_bonus(b, u, mid)
    if 2302 in inherent:
        bonus += sum(pp < 3 for pp in v.pp.values())
    if 1002 in inherent and v.status:
        bonus += 1
    if 779 in inherent and v.up:
        bonus += 2
    return bonus


def _vanish_first(b, side):
    for p in b.teams[side]:
        if p is b.front(side) or p.hp or p.reserve or not p.out or p.memory['消逝']:
            continue
        p.memory['消逝'] = 1
        p.maxhp = 0
        b.note(p, '消逝')
        return True
    return False


def verdict(b, c, ko):
    """Use the engine verdict after defeat responses, never infer KO at hit."""
    u = c.user
    if (b.rules_version < 3 or not u.trial_only or not u.hp or b.front(u.side) is not u
            or ((c.invalid or c.missed) and not c.bypass)):
        return
    for eid, args in _plan(c.id, b.rules_version).verdict:
        if not c.allows(eid):
            continue
        result = False
        if eid == 1821 and not ko:
            result = b.pp(u, args[0])
        elif eid == 1156 and ko:
            restored = b.pp(u, 99)
            result = b.heal(u, u.maxhp) or restored
        elif eid in (820, 984, 1218) and not ko:
            turns, amount = (1, args[0]) if eid == 984 else args
            u.give('先制', turns, amount, later=True)
            result = True
        elif eid == 1128 and ko:
            b.party[c.target.side]['下一攻击无效'] = args[0]
            result = True
        elif eid == 1960 and ko:
            u.give('锁强化', args[0], later=True)
            result = True
        elif eid == 2105 and not ko:
            result = _vanish_first(b, c.target.side)
        _record(b, c, '试验·击败判定', eid, args, result)


def turn_end(b, u, v):
    """433 counts the casting turn. Read the surviving marker after purges."""
    if b.rules_version < 3 or not u.trial_only or not u.hp or b.front(u.side) is not u:
        return
    sid = u.value('逐回合强化')
    if sid not in u.skills:
        return
    for args in _plan(sid, b.rules_version).per_turn:
        changed = False
        # 28701 lowers the user's own speed. Group each sign separately so
        # weakness immunity cannot block the remaining positive stages.
        for amount in (1, -1):
            keys = tuple(key for key, n in zip(STAGES, args[1:]) if n == amount)
            if keys:
                changed |= b.change(u, amount, keys)
        if b.ledger is not None:
            b.ledger.rule(b, u, '试验·回合结束', changed, source_skill=sid,
                          seerapi=[dict(effect_id=433, args=list(args))])


def prepare(b, c):
    """Attack preparation for trial users only, in place of basic.prepare."""
    u, v = c.user, c.target
    if b.rules_version >= 3:
        trial_souls.prepare(b, c)
    for eid, a in _plan(c.id, b.rules_version).prepare:
        if c.hit_muted and not c.bypass and eid != 31:  # 31 has no iconHit tag
            continue
        before = (c.power, c.hits, c.multiplier, c.floor, c.ignore_shield)
        if eid == 31:
            c.hits = b.rng.randint(*a)
        elif eid == 1930:
            step, increment, cap = a
            c.hits = max(1, min(cap, 1 + u.temp['本招先制']//step*increment))
        elif (eid == 2 and v.low) or (eid == 30 and not c.first) or (eid == 40 and c.first):
            c.power *= 2
        elif eid in (37, 645) and u.hp*a[0] < u.maxhp:
            c.power *= a[1]
        elif eid == 511 and b.chance((a[0]+(a[2] if u.hp*a[1] < u.maxhp else 0))/100):
            c.power *= 2
        elif eid in (88, 1129) and b.chance(a[0]*(2 if eid == 1129 and u.up else 1)/100):
            c.multiplier *= a[1]
        elif eid == 447:
            c.floor = max(c.floor, a[0])
        elif eid == 567 and effectiveness(v.element, u.element) > 1:
            c.multiplier *= 2
        elif eid == 795:
            c.multiplier *= 1 + min(a[1], a[0]*u.uses[c.id])/100
        elif eid == 925 and u.hp == u.maxhp:
            c.power = c.power*(100+a[0])//100
        elif (eid == 1048 and v.status) or (eid == 769 and not v.status):
            c.multiplier *= 1 + a[0]/100
        elif eid == 1568:
            c.ignore_shield = True
        _record(b, c, '试验·攻击准备', eid, a, before != (
            c.power, c.hits, c.multiplier, c.floor, c.ignore_shield))
    if u.value('充电') and '电' in parts(c.move.element):
        c.multiplier *= 2
    if u.value('攻击伤害翻倍'):
        c.multiplier *= 2
    if hidden_covered(c.id) and ((c.id == 10367 and c.first) or (c.id == 10369 and u.low)):
        c.crit = True


def _cast_effect(b, c, eid, a):
    u, v = c.user, c.target
    if eid in (1, 101):
        return b.heal(u, c.damage//2 if eid == 1 else c.damage*a[0]//100)
    if eid == 475 and c.damage < a[0]:
        u.give('必暴', a[1], later=True)
        return True
    if eid == 499 and not c.first:
        u.give('先制', 1, a[0], later=True)
        return True
    if eid == 821:
        u.give('锁回合', a[0]+int(not c.first))
        return True
    if eid == 1082 and c.damage < a[0]:
        return b.damage(u, v, u.maxhp*a[1]//100, '百分比')
    if eid == 1083 and not c.first:
        return b.purge(v)
    if eid == 1106 and c.damage > a[0]:
        return b.inflict(u, v, status_name(a[2]), chance=a[1]/100)
    if eid == 1120 and c.damage < a[0]:
        u.shield += a[1]
        return True
    if eid == 1214 and v.status:
        return b.drain(u, v, a[0], '固定')
    if eid == 1249:
        amount = c.damage*a[0]//100
        gain = b.heal(u, amount)
        damage = b.damage(u, v, amount, '百分比') if v.status else 0
        return gain or damage
    if eid == 1613 and not u.up:
        return b.drain(u, v, a[0]+(a[1] if c.first else 0), '固定')
    if eid == 2619 and not c.crit:
        return b.heal(u, u.maxhp//a[0])
    if (eid == 1258 and c.damage > a[0]) or (eid == 1355 and c.crit):
        u.charges['免异常'] = a[-1]
        return True
    if eid == 1283:
        return b.change(u, a[0]*(2 if c.first else 1))
    if c.first:
        if eid == 52:
            v.give('技能无效', a[0])
        elif eid == 700:
            return b.pp(v, -a[0])
        elif eid == 792:
            v.give('封攻', 1)
        elif eid == 877:
            return b.change(u, a[0])
        elif eid == 1284:
            v.give('封属', a[0])
        else:
            return False
        return True
    return False


def hit(b, c):
    """Never dispatch missing rows to a species hook or assume a fallback."""
    if (c.invalid or c.missed or c.hit_muted) and not c.bypass:
        return
    for effect in _plan(c.id, b.rules_version).hits:
        if isinstance(effect, fx.Effect):
            fx.run(b, c.user, c.target, '试验·命中', (effect,))
        else:
            eid, a = effect
            _record(b, c, '试验·命中', eid, a, _cast_effect(b, c, eid, a))


def _on_invalid(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1794:
        b.heal(u, u.maxhp//args[0])
        u.charges['减半'] = args[1]  # Only the reviewed 50% shape can use this charge.
    elif eid == 2086:
        purged, cleared = b.purge(v), b.clear_stages(v)
        if not (purged or cleared):
            return False
        b.inflict(u, v, '诅咒')
    elif eid == 2280:
        v.give('禁换', 1, later=True)
    elif eid == 2593:
        purged = b.purge(v)
        return b.inflict(u, v, '石化') or purged
    return True


def used(b, c):
    """Recurring effects owned by trial kits. Shared markers remain in after_use."""
    u, v = c.user, c.target
    if not u.hp:
        return
    if c.invalid:
        for eid, args in _plan(c.id, b.rules_version).invalid:
            _record(b, c, '试验·技能无效', eid, args, _on_invalid(b, c, eid, args))
    if b.rules_version >= 2:
        trial_souls.after_attack(b, c)
    for eid, (key, _) in _PULSES.items():
        sid = u.value(key)
        if not sid:
            continue
        args = next((a for code, a in _plan(sid, b.rules_version).pulses if code == eid), None)
        if args is None:
            continue
        if eid == 677:
            result = b.steal(u, v)
        elif eid == 924 and (not c.move.attack or ((c.invalid or c.missed or c.hit_muted) and not c.bypass)):
            result = False
        elif eid in (597, 924):
            result = b.drain(u, v, v.maxhp//args[1])
        elif eid == 717:
            # As in 卫岳's 流水无情, only recovery doubles, after mitigation.
            low = u.hp*args[2] < u.maxhp
            result = b.damage(u, v, v.maxhp//args[1], '百分比')
            b.heal(u, result*(2 if low else 1))
        elif eid in (1531, 1674, 1892):
            # "未受到" checks the result of this damage, including full cover.
            # Unlike 1647 it is not an immunity check. True damage never heals.
            if eid == 1531:
                result = b.damage(u, v, args[1], '固定')
                fallback = args[1]
            elif eid == 1674:
                result = b.drain(u, v, v.maxhp//args[1])
                fallback = args[2]
            else:
                n = args[1]*(2 if u.hp*args[2] < u.maxhp else 1)
                result = b.drain(u, v, n, '固定')
                fallback = args[3]
            if not result and u.hp and v.hp:
                result = b.damage(u, v, fallback, '真实')
        elif eid == 1695 and u.hp == u.maxhp:
            result = b.damage(u, v, u.maxhp//args[2], '百分比')
        elif eid == 1647:
            if b.immune(v, '百分比'):
                result = b.damage(u, v, args[3], '真实')
            else:
                n = v.maxhp*(2 if u.hp*args[2] < u.maxhp else 1)//args[1]
                result = b.drain(u, v, n)
        else:
            double = eid in (707, 1065) and u.hp*args[2] < u.maxhp
            n = u.maxhp*(2 if double else 1)//args[1]
            result = b.heal(u, n)
            if eid in (532, 1065, 1695):
                result += b.damage(u, v, n, '百分比')
        _record(b, c, '试验·'+key, eid, args, result)
