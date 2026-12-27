"""Rule-5 trial clauses from SeerAPI 4c7b35c4, EIDs 826–1371."""
from .trial_extra_a_common import clear_pp, inflict, streak_percent
from .trial_extra_g_common import random_statuses


CLAUSES = {
    826: ('iconHit', ('verdict', 'start'), {36999: (2,)}),
    851: ('iconHit', 'hit', {35440: (2,)}),
    904: ('iconHit', 'hit', {30789: (1, 500, 3)}),
    977: ('iconHit', 'hit', {28609: (3, 2)}),
    1015: ('iconHit', 'hit', {38212: (3,)}),
    1060: ('iconHit', 'hit', {37512: (1,)}),
    1116: ('iconHit', 'hit', {25810: (2,)}),
    1155: ('iconHit', 'hit', {32669: (20, 10, 40), 34897: (20, 5, 40)}),
    1193: ('iconInherent', 'priority', {38099: (2, 2)}),
    1234: ('iconHit', 'hit', {33695: (1,)}),
    1245: ('iconHit', 'hit', {37620: (2,)}),
    1276: ('iconHit', 'hit', {31506: (2,)}),
    1285: ('iconHit', 'verdict', {31664: (2,), 33208: (1,)}),
    1342: ('iconHit', 'hit', {36128: (200,), 37322: (150,)}),
    1371: ('iconHit', 'hit', {38147: (5,)}),
}
_NEXT_STATUS = '释魂咒喻·击败后异常'


def priority(b, u, mid, eid, args):
    return args[1] if eid == 1193 and u.hp * args[0] < u.maxhp else 0


def verdict(b, c, eid, args, ko):
    if eid == 826 and ko:
        # 327. Wait for the final KO. The opponent may need a manual replacement.
        c.user.give(_NEXT_STATUS, 1, c.id, later=True, removable=False)
        return True
    # Glossary 327. A PP reduction does not invoke the PP-clear reactions.
    return eid == 1285 and not ko and bool(b.pp(c.target, -args[0]))


def start(b, u, v, sid, eid, args):
    if eid != 826 or u.value(_NEXT_STATUS) != sid:
        return False
    del u.effects[_NEXT_STATUS]
    return random_statuses(b, u, v, args[0])


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 851 and v.hp:
        # Draw both before attempting either. Conversion does not count (319).
        applied = False
        for status in b.rng.sample(('害怕', '失明', '烧伤', '冻伤', '中毒'), args[0]):
            applied |= inflict(b, u, v, status)
        return applied
    if eid == 904 and u.hp:
        # As on 19473, the party owns the immunity and both entry effects (356).
        party = b.party[u.side]
        b.purge(v)
        party['免异常次数'], party['后继护盾'], party['后继封属'] = args
        b.sacrifice(u)
        return True
    if eid == 977:
        amount = v.maxhp * (2 if u.hp * args[1] < u.maxhp else 1) // args[0]
        return bool(b.drain(u, v, amount))
    if eid == 1015 and u.hp < v.hp:
        return bool(b.heal(u, u.maxhp // args[0]))
    if eid == 1060 and b.steal(u, v):
        # As on 38556, explicitly next turn, even when the target has not acted.
        v.give('封攻', args[0], later=True)
        return True
    if eid == 1116 and v.hp:
        return random_statuses(b, u, v, args[0]) or b.purge(v)
    if eid == 1155:
        percent = streak_percent(u, *args)
        return bool(b.damage(u, v, u.maxhp * percent // 100, '百分比'))
    if eid == 1234 and b.purge(v):
        b.change(v, -args[0])
        return True
    if eid == 1245:
        # Snapshot all positive stages. Any successful drop cancels the fallback.
        boosts = {k: n for k, n in u.stages.items() if n > 0}
        changed = False
        immune = b.immune(v, '弱化')
        for level in sorted(set(boosts.values())):
            keys = tuple(k for k, n in boosts.items() if n == level)
            changed |= b.change(v, -level, keys)
            # One clause. A blue scale consumed by change blocks every group.
            if immune:
                break
        return changed or clear_pp(b, v, args[0])
    if eid == 1276 and u.hp:
        amount = u.hp // args[0]
        b.sacrifice(u)
        b.damage(u, v, amount, '百分比')
        return True
    if eid == 1342:
        u.cover += args[0]  # Glossary 112. Only fixed and percentage damage.
        return True
    if eid == 1371 and u.hp < u.maxhp:
        return bool(b.drain(u, v, v.maxhp // args[0]))
    return False
