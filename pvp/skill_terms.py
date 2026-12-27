"""Compile reviewed shared moves from the pinned SeerAPI skill_effect records.

ID tuples specify the *whole* expected signature. A new effect, a duplicate,
or a hidden condition needs review even when the old numeric fields survive.
Skill numbers never substitute for effect IDs. Exclusive scripts retain control
of their own phases, including the other effects of 38075.

Reviewed against SeerAPI/api-data, data/v1/sharded_data/{skill_effect_type,
skill_effect_param,skill}. Parameter 0 supplies the STAGES order. Parameter 18
decodes a duration index. Compile once when loading the offline snapshot.
"""
from dataclasses import replace
from itertools import groupby

from . import primitives as fx
from .catalog import STAGES
from .terms import references, skill_args, status_name


_HIT_GROUPS = {
    (3,): (14291, 15040, 19472, 30513),
    (4,): (10719, 13103, 14290, 20030, 20117, 20155, 20156, 20157, 20168, 20265,
           20290, 20307, 20530, 20931, 20971, 22408),
    (4, 4): (20077, 20158, 20308, 20380, 20521, 21528, 25293, 25360, 25441, 25651, 25891, 26273),
    (4, 4, 4, 417): (23462,),
    (4, 4, 5): (20160,),
    (5,): (10366, 10370, 10372, 10380, 10589, 10612, 10717, 11013, 20004, 20041,
           20082, 20154, 20169, 20689, 21658),
    (5, 5): (19201, 19470, 20252, 20546, 20644, 20660, 22358, 30377, 30511, 30671,
             31087, 31566, 32337),
    (5, 5, 5): (17586,),
    (10,): (10010, 20085),
    (11,): (10114,),
    (14,): (10025, 10150, 10344, 31088),
    (15,): (11839, 15756, 20632),
    (29,): (10716, 11032, 12898, 14485, 14733, 14897),
    (33,): (13105, 15042, 15965, 19471, 20159),
    (42,): (20006,),
    (43,): (20309,),
    (46,): (20310,),
    (48,): (21506,),
    (54,): (10371,),
    (58,): (20592, 20618, 21741),
    (191, 43): (22962,),
    (570,): (30946,),
    (585,): (25580,),
    (749,): (24314, 30945),
}
_PREPARE = {
    11838: 2, 11492: 30, 13564: 30, 12903: 30, 10713: 31, 15966: 31,
    11393: 40, 12258: 40, 11599: 40, 14479: 40, 11818: 40, 31837: 511,
    30378: 645, 38075: 1930,
}
_POST = {12904: 1, 10016: 1, 10718: 38, 20527: 52, 20266: 52}
_ARITY = {
    1: 0, 2: 0, 3: 0, 4: 3, 5: 3, 10: 1, 11: 1, 14: 1, 15: 1, 29: 1, 30: 0,
    31: 2, 33: 0, 38: 1, 40: 0, 42: 2, 43: 1, 46: 1, 48: 1, 52: 1, 54: 2, 58: 1,
    191: 1, 417: 2, 511: 3, 570: 1, 585: 6, 645: 2, 749: 2, 1930: 3,
}
_STATUS = {10: '麻痹', 11: '中毒', 14: '冻伤', 15: '害怕'}
COVERAGE = {sid: ids for ids, group in _HIT_GROUPS.items() for sid in group}
COVERAGE.update({sid: (eid,) for sid, eid in {**_PREPARE, **_POST}.items()})

# Special timings remain in the species scripts. Check *all* effects on
# each bound move, including the zero-argument clauses and their order.
SPECIAL = {
    32909: (1328,),
    38566: (1343, 1207, 2587, 2583),
    29466: (191, 663, 738, 2533),
    29467: (993, 2580, 1647, 2586, 843),
    38567: (881, 2588, 1549, 1054, 2589, 2584),
    38568: (2582, 2581, 2585),
    36133: (1860, 423), 36134: (1860, 786), 36135: (1860, 984),
    36136: (1860, 1257), 36137: (1860, 645), 36138: (1860, 765),
    36139: (1860, 36), 36140: (1860, 62), 36141: (1860, 1861, 889, 1613),
    36142: (1860, 1568, 1152), 36143: (1860, 1568, 1152),
    36144: (1860, 1568, 1178), 36145: (1860, 1568, 1178),
    28090: (1860, 191, 1122, 1862, 1400), 28091: (1860, 1419, 1855, 776, 843),
    36146: (1860, 1284, 684, 1206), 36147: (763, 1863, 1737, 1156),
}
_SPECIAL_ARITY = {
    1328: 4, 1343: 1, 1207: 2, 2587: 2, 191: 1, 663: 3, 738: 2, 2533: 3, 993: 2,
    2580: 1, 1647: 4, 2586: 2, 843: 2, 2588: 4, 1549: 1, 1054: 1, 2581: 2, 2585: 3,
    786: 1, 984: 1, 1257: 1, 645: 2, 765: 1, 36: 1, 62: 1, 889: 1, 1613: 2, 1152: 1,
    1122: 2, 1862: 3, 1400: 3, 1419: 2, 1855: 3, 776: 1, 1284: 1, 684: 1, 1206: 3,
    763: 6, 1863: 2, 1737: 1,
}

# Only the listed clauses feed the damage multiplier. Other clauses on
# these moves still have their own local handlers.
_DAMAGE = {
    32336: {795: 2}, 31570: {795: 2}, 38485: {2531: 1},
    36632: {1985: 1}, 36635: {1985: 1}, 31894: {842: 1},
    32519: {842: 1, 1152: 1}, 38319: {2425: 4}, 31091: {1048: 1}, 38553: {2590: 2},
}
DAMAGE = {sid: {eid: skill_args(sid, eid, size) for eid, size in sizes.items()}
          for sid, sizes in _DAMAGE.items()}
if any(n <= 0 for row in DAMAGE.values() for args in row.values() for n in args):
    raise ValueError('伤害提升参数含未核对的零值或负值')

_CHANCE = {36: 0, 663: 1, 1400: 1, 1862: 0, 2533: 0, 2586: 1}
_STATUS_ARG = {663: 2, 889: 0, 993: 1, 1054: 0, 1122: 1, 1400: 2, 1862: 1, 2533: 1}


def special_args(sid, eid):
    if eid not in SPECIAL[sid]:
        raise ValueError(f'技能 {sid} 未绑定效果 {eid}')
    args = skill_args(sid, eid, _SPECIAL_ARITY.get(eid, 0))
    if (any(n <= 0 for n in args)
            or (eid in _CHANCE and args[_CHANCE[eid]] > 100)
            or (eid == 1419 and args[1] > 5)
            or (eid == 1328 and not args[0] <= args[3] <= 100)
            or (eid == 1206 and args[0] > args[2])
            or (eid == 2588 and args[3] > args[0])
            or (eid == 763 and max(args) > 6)
            or (eid == 786 and args != (1,))):
        raise ValueError(f'技能 {sid} 效果 {eid} 参数超出已核对范围 {args}')
    if eid in _STATUS_ARG:
        status_name(args[_STATUS_ARG[eid]])
    return args


def check_signature(sid, expected, *, hidden=None):
    refs = references()
    key = str(sid)
    rows = refs['skills'].get(key)
    actual_hidden = refs['hidden'].get(key)
    if (key in refs['conflicts'] or type(actual_hidden) is not type(hidden) or actual_hidden != hidden
            or not isinstance(rows, list) or not all(
                isinstance(row, list) and len(row) == 2 and type(row[0]) is int
                and isinstance(row[1], list) and all(type(n) is int for n in row[1])
                for row in rows)
            or tuple(row[0] for row in rows) != expected):
        raise ValueError(f'技能 {sid} 与已核对的效果序列 {expected} 不符，需重新核对')
    return rows


for _sid, _signature in SPECIAL.items():
    check_signature(_sid, _signature)
    for _eid in _signature:
        special_args(_sid, _eid)


def _check(sid, eid, args, valid):
    if not valid:
        raise ValueError(f'技能 {sid} / 效果 {eid} 参数超出已核对范围 {args}')


def _single(sid, eid):
    # 21741 has a duplicate slot in the snapshot although type 58 consumes one
    # duration. The two values must agree to use this legacy representation.
    size = 2 if sid == 21741 else _ARITY[eid]
    a = skill_args(sid, eid, size)
    if eid in _STATUS:
        valid = 0 <= a[0] <= 100
    elif eid == 31:
        valid = 1 <= a[0] <= a[1]
    elif eid == 42:
        valid = a[0] > 0 and a[1] == 1
    elif eid == 58:
        valid = a[0] > 0 and a[0] == a[-1]
    elif eid == 417:
        # skill_effect_param 18 maps indices 0..5 to 1..6 turns.
        valid = 0 <= a[0] < 6 and 0 <= a[1] <= 100
    elif eid == 511:
        valid = 0 <= a[0] <= a[0]+a[2] <= 100 and a[1] > 0
    elif eid == 585:
        valid = len(set(a)) == 1 and 1 <= a[0] <= 6
    elif eid == 749:
        valid = 0 <= a[0] <= 100 and 1 <= a[1] <= 6
    else:
        valid = all(x > 0 for x in a)
    _check(sid, eid, a, valid)
    return a


def _stages(sid, eid, rows):
    # Types 4 and 5 may occur once per attribute. Only combine equal, guaranteed
    # changes. An immunity that is consumed once must cover the whole group.
    entries = [tuple(a) for _, a in rows]
    seen = set()
    for a in entries:
        _check(sid, eid, a, len(a) == 3 and 0 <= a[0] < len(STAGES) and a[0] not in seen
               and 0 <= a[1] <= 100 and 1 <= (a[2] if eid == 4 else -a[2]) <= 6)
        seen.add(a[0])
    for (chance, amount), group in groupby(entries, key=lambda a: a[1:]):
        batch = tuple(group)
        if chance == 100:
            yield replace(fx.change(amount, tuple(STAGES[k] for k, _, _ in batch)),
                          terms=tuple((eid, a) for a in batch))
        else:
            for a in batch:
                yield replace(fx.change(amount, (STAGES[a[0]],), chance/100), terms=((eid, a),))


def _hit(eid, a):
    if eid == 3:
        return fx.undebuff()
    if eid in _STATUS:
        return fx.inflict(_STATUS[eid], a[0]/100)
    if eid == 29:
        return fx.fixed(a[0])
    if eid == 33:
        return fx.clear()
    if eid == 42:
        return fx.give('充电', a[0], start=fx.NEXT)
    if eid == 43:
        return fx.heal(a[0])
    if eid in (46, 570):
        return fx.charges('免攻', a[0])
    if eid == 48:
        return fx.give('免异常', a[0], start=fx.ON_ACTION)
    if eid == 54:
        return fx.give('输出降低', a[0], 1-1/a[1], start=fx.ON_ACTION, foe=True)
    if eid == 58:
        return fx.give('必暴', a[0], start=fx.NEXT)
    if eid == 191:
        return fx.give('弹控', a[0], start=fx.ON_ACTION)
    if eid == 417:
        return fx.give('吸血', a[0]+1, a[1]/100, start=fx.NEXT)
    if eid == 585:
        return fx.change(a[0])
    if eid == 749:
        return fx.change(-a[1], chance=a[0]/100)
    raise ValueError(f'未接入技能效果 {eid}')


def compile_hits():
    result = {}
    for signature, group in _HIT_GROUPS.items():
        for sid in group:
            rows = check_signature(sid, signature)
            steps = []
            for eid, same in groupby(rows, key=lambda row: row[0]):
                if eid in (4, 5):
                    steps.extend(_stages(sid, eid, same))
                else:
                    a = _single(sid, eid)
                    steps.append(replace(_hit(eid, a), terms=((eid, a),)))
            result[sid] = tuple(steps)
    return result


def _compile_phase(table):
    result = {}
    for sid, eid in table.items():
        check_signature(sid, (1568, 1234, 1930, 2337, 793) if sid == 38075 else (eid,))
        result[sid] = eid, _single(sid, eid)
    return result


def compile_preparation():
    return _compile_phase(_PREPARE)


def compile_post():
    return _compile_phase(_POST)
