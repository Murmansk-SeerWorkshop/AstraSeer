"""Reviewed trial rows 516–1078 from SeerAPI 4c7b35c4. Caller checks exact tuples."""
from .peak_terms import stage_change
from .trial_extra_g_common import random_statuses


CLAUSES = {
    516: ('iconHit', 'hit', {25811: (1, 1, 1, 1, 1, 1, 2)}),
    669: ('iconHit', 'verdict', {30949: ()}),
    695: ('iconHit', 'hit', {18006: (3, 50), 30948: (3, 70)}),
    732: ('iconHit', 'hit', {37685: (1, 1, 1, 1, 1, 1)}),
    736: ('iconHit', 'hit', {32393: (1,)}),
    784: ('iconHit', 'verdict', {36131: ()}),
    863: ('iconHit', 'hit', {19103: (1,), 37907: (1,)}),
    880: ('iconHit', 'hit', {19227: (3,), 36748: (3,)}),
    884: ('iconHit', 'hit', {24707: ()}),
    926: ('iconHit', ('hit', 'start', 'purged', 'leave'), {29529: (2, 1)}),
    950: ('iconHit', 'hit', {37381: (2,)}),
    979: ('iconHit', 'hit', {30791: (2, 1)}),
    994: ('iconHit', ('hit', 'start', 'used', 'leave'), {38471: (1, 3)}),
    999: ('iconHit', 'prepare', {38172: (1, 15)}),
    1019: ('iconHit', 'hit', {37806: (300, 2)}),
    1032: ('iconHit', 'hit', {32393: (1,)}),
    1078: ('iconHit', ('hit', 'start', 'purged', 'leave'), {33207: (2, 2, 1)}),
}

_TIMED = '反转弱化先制'
_NEXT = '消强下招先制'
_STATUS = '万物之逆旅·属性先制'
_PRIORITY = {926: _TIMED, 994: _NEXT, 1078: _STATUS}


def prepare(b, c, eid, args):
    # Glossary 325. Count distinct raised stats, not their levels.
    if eid != 999 or not c.user.up:
        return False
    step, percent = args
    c.multiplier *= 1 + (c.user.up // step) * percent / 100
    return True


def verdict(b, c, eid, args, ko):
    if not ko:
        return False
    if eid == 669:
        c.user.give('攻击先制', 1, later=True)
        return True
    # Type tag 3090 (吸强) and glossary 434.
    return eid == 784 and b.steal(c.user, c.target)


def hit(b, c, eid, args):
    u, v = c.user, c.target
    # skill_effect_param/0. Both reviewed six-stat vectors are uniform.
    if eid == 516:
        return b.change(u, args[0] * (2 if u.hp * args[6] < u.maxhp else 1))
    if eid == 732:
        return not c.crit and b.change(u, *stage_change(args))
    if eid == 695:
        v.give('概率封属', args[0], args[1] / 100, missed_window=v.acted)
    elif eid == 736 and b.clear_stages(v):
        # 32393 slot 1 precedes 1032. The normal purge can remove this seal.
        v.give('封属', args[0], missed_window=v.acted)
    elif eid == 863 and not c.first:
        v.give('封攻', args[0], later=True)
    elif eid == 884 and not v.charges['技能无效']:
        v.charges['技能无效'] = 1
    elif eid == 926 and b.reverse_down(u):
        # 29529 slot 5 (843) also grants priority. Keep the timers independent.
        u.give(_TIMED, args[0], c.id, later=True)
    elif eid == 994 and b.clear_stages(v):
        u.charges[_NEXT] = args[0]
        c._trial_994 = True
    elif eid == 1019 and c.damage > args[0]:
        v.give('封属', args[1], missed_window=v.acted)
    elif eid == 1078 and v.hp:
        if not random_statuses(b, u, v, args[0]):
            u.give(_STATUS, args[1], c.id, later=True)
    elif eid in (880, 950, 979, 1032) and b.purge(v):
        if eid == 1032:
            v.give('封攻', args[0], later=True)
        elif eid == 950:
            # Like 432, this has type tag 59570 (闪避). Glossaries 312/419.
            u.give('闪避攻击', args[0], missed_window=v.acted)
        else:
            turns, amount = (1, args[0]) if eid == 880 else args
            u.give('先制', turns, amount, later=True)
    else:
        return False
    return True


def _adjust(u, key, amount):
    # Battle.priority combines the general and attack-only terms for attacks.
    # 1078 applies to every status move, never to the attack that granted it.
    u.temp['先制'] += amount
    if key == _STATUS:
        u.temp['攻击先制'] -= amount


def start(b, u, v, sid, eid, args):
    key = _PRIORITY[eid]
    active = u.charges[key] if eid == 994 else u.value(key) == sid
    if not active or u.temp[key]:
        return False
    u.temp[key] = args[-1]
    _adjust(u, key, args[-1])
    return True


def _retract(u, key):
    amount = u.temp.pop(key, 0)
    if amount:
        _adjust(u, key, -amount)
    return bool(amount)


def purged(b, u, v, sid, eid, args, removed):
    key = _PRIORITY[eid]
    return removed.get(key) == sid and _retract(u, key)


def used(b, u, v, sid, eid, args, c):
    # A repeated successful 38471 spends the prior bonus and grants a new one.
    if (eid != 994 or c.user is not u or c.user_entry != u.entries
            or c.id not in u.skills or not _retract(u, _NEXT)):
        return False
    if c.id != sid or not getattr(c, '_trial_994', False):
        u.spend(_NEXT)
    return True


def leave(b, u, v, sid, eid, args, reason):
    # reset_field clears effects and charges, but keeps temporary priority.
    return _retract(u, _PRIORITY[eid])
