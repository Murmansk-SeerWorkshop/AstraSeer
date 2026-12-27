"""Reviewed iconHit clauses from the SeerAPI 4c7b35c4 group E assignment."""
from .terms import status_name
from .trial_extra_e_common import applied, feedback


CASES = {
    1401: {32664: (60, 1, 2)},
    1522: {38055: (150, 500)},
    1524: {37684: (), 38274: (), 38422: ()},
    1539: {33952: (300, 100, 0), 38677: (300, 100, 0)},
    1604: {37221: (100, 2)},
    1641: {34774: (50, 2)},
    1697: {35378: (25,)},
    1736: {36132: (3,), 36654: (4,)},
    1772: {35814: (50,), 38388: (15,)},
    1822: {38390: (20, 40, 1)},
    1837: {36670: (100, 2, 1)},
    2134: {38388: ()},
    2173: {29055: (1,)},
    2195: {38086: (2, 2)},
    2207: {37513: (1,)},
}


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1401 and not c.first:
        if not applied(b, u, v, status_name(args[1]), args[0]/100):
            u.give('必暴', args[2], later=True)
        return True
    if eid == 1522:
        double = u.temp['造成攻击伤害'] > args[1]
        return bool(b.damage(u, v, args[0]*(2 if double else 1), '固定'))
    if eid == 1524:
        cleared, transferred = feedback(b, u, v)
        if transferred:
            b.heal(u, u.maxhp)
        return cleared
    if eid == 1539 and c.damage > args[0]:
        return applied(b, u, v, status_name(args[2]), args[1]/100) or b.purge(v)
    if eid == 1604:
        return b.chance(args[0]/100) and bool(b.pp(u, args[1]))
    if eid == 1641 and u.up:
        # Same requested amount for both effects as 1249. Snapshot low HP
        # before the heal, as in the trial low-HP pulse 1065.
        low = u.hp*args[1] < u.maxhp
        amount = c.damage*args[0]//100
        gained = b.heal(u, amount)
        loss = b.damage(u, v, amount, '百分比') if low else 0
        return bool(gained or loss)
    if eid == 1697:
        amount = u.maxhp*args[0]//100
        # The first attempt can consume the red scale that provided immunity.
        immune = b.immune(v, '百分比')
        loss = b.damage(u, v, amount, '百分比')
        extra = b.damage(u, v, amount, '真实') if immune else 0
        return bool(loss or extra)
    if eid == 1736 and not c.first and v.temp['使用技能'] and v.last_move in v.pp:
        return bool(b.pp(v, -args[0], (v.last_move,)))
    if eid == 1772:
        steps = sum(-n for n in v.stages.values() if n < 0)
        return bool(steps and b.damage(u, v, steps*args[0], '固定'))
    if eid == 1822:
        # Only the PP actually removed by this clause counts, after cast cost.
        spent = -b.pp(u, -99)
        double = spent >= args[1]
        amount = u.maxhp*args[0]*(2 if double else 1)//100
        loss = b.damage(u, v, amount, '百分比')
        if double:
            v.charges['封攻'] = args[2]
        return bool(spent or loss)
    if eid == 1837:
        return applied(b, u, v, status_name(args[1]), args[0]/100) or b.change(u, -args[2])
    if eid == 2134 and b.reverse_up(v):
        b.heal(u, u.maxhp)
        b.pp(u, 99)
        return True
    if eid == 2173:
        # Transfer the existing deadlines as in ice.battle_end. Unlike that
        # soulmark this clause names all ailments, including attached ones.
        moved = bool(v.status)
        for key in tuple(v.status):
            u.status[key] = max(u.status.get(key, 0), v.status.pop(key))
            b.status_removed(v, key, '转移')
            b.note(u, '转移' + key)
            b.pp(v, -99, b.rng.sample(list(v.pp), args[0]))
        return moved
    if eid == 2195 and b.purge(v):
        v.give('降先制', *args, later=True)
        return True
    if eid == 2207:
        return b.shorten(u)
    return False
