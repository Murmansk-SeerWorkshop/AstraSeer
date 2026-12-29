"""Rule-5 trial clauses from SeerAPI 4c7b35c4, EIDs 1076–1570."""
from .state import CONTROL
from .terms import status_name
from .trial_extra_g_common import inflict, random_statuses


CLAUSES = {
    1076: ('iconInherent', 'priority', {29025: ()}),
    1123: ('iconHit', 'hit', {30868: (1, 2), 36127: (1, 2)}),
    1159: ('iconHit', 'hit', {37203: (1,)}),
    1166: ('iconHit', 'hit', {28737: (2, 2)}),
    1185: ('iconHit', 'hit', {37743: (2,)}),
    1256: ('iconHit', 'hit', {31272: (300, 22, 1, 100)}),
    1295: ('iconHit', 'hit', {31615: (3,), 35288: (2,)}),
    1343: ('iconHit', 'hit', {38252: (1,)}),
    1364: ('iconHit', 'hit', {28701: ()}),
    1367: ('iconHit', 'hit', {26302: (2, 2)}),
    1370: ('iconHit', 'hit', {33694: (6, 2)}),
    1483: ('iconHit', 'hit', {35071: (2,)}),
    1487: ('iconInherent', 'priority', {38162: ()}),
    1570: ('iconHit', ('prepare', 'hit'), {35742: (80, 22, 3)}),
}

_AILMENTS_1364 = ('烧伤', '冻伤', '中毒', '焚烬', '冰封', '感染')


def priority(b, u, mid, eid, args):
    if eid == 1076 and not b.enemy(u).up:
        return 2
    return int(eid == 1487 and u.shield > 0)  # Glossary 111 excludes cover.


def prepare(b, c, eid, args):
    if eid != 1570:
        return False
    # Like 972, compare absolute HP before this attack changes either side.
    c._trial_1570_higher = c.user.hp > c.target.hp
    return c._trial_1570_higher


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid in (1123, 1159) and b.steal(u, v):  # Glossary 434.
        if eid == 1159:
            u.charges['免异常'] = args[0]
        else:
            u.give('先制', *args, later=True)
        return True
    if eid == 1166 and b.clear_stages(u, False):
        u.give('先制', *args, later=True)
        return True
    if eid == 1185:
        amount = u.hp // args[0]
        if not amount:
            return False
        b.set_hp(u, u.hp - amount, '消耗')
        b.damage(u, v, amount, '百分比')
        return True
    if eid == 1256 and c.damage < args[0]:
        # Same 100% extra factor as 32911. power_and_type spends it once.
        if not inflict(b, u, v, status_name(args[1])):
            u.charges['翻倍'] = args[2]
        return True
    if eid == 1295 and c.first:
        u.give('弹控', args[0], missed_window=v.acted)
        return True
    if eid == 1343 and b.purge(v):
        u.charges['转化'] = args[0]
        return True
    if eid == 1364:
        # Both distinct draws resolve even if the first succeeds (13, 16, 20).
        controlled = False
        for status in b.rng.sample(_AILMENTS_1364, 2):
            if inflict(b, u, v, status) and status in CONTROL:
                controlled = True
        if not controlled:
            v.give('封属', 2, missed_window=v.acted)
        return True
    if eid == 1367 and v.hp:
        if not random_statuses(b, u, v, args[0]):
            v.give('封属', args[1], missed_window=v.acted)
        return True
    if eid == 1370:
        # As on 1399, either an empty purge or failed control gets the fallback.
        if not (b.purge(v) and inflict(b, u, v, status_name(args[0]))):
            v.give('禁疗', args[1], missed_window=v.acted)
        return True
    if eid == 1483 and c.crit:
        v.give('封属', args[0], missed_window=v.acted)
        return True
    if eid == 1570 and getattr(c, '_trial_1570_higher', False):
        c._trial_1570_higher = False
        return (inflict(b, u, v, status_name(args[1]), chance=args[0] / 100)
                or bool(b.damage(u, v, v.maxhp // args[2], '百分比')))
    return False
