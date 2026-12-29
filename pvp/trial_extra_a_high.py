"""Reviewed trial rows from SeerAPI 4c7b35c4, EIDs 1419–2371."""
from .catalog import effectiveness
from .terms import status_name
from .trial_extra_a_common import clear_pp, inflict, streak_percent


CLAUSES = {
    1419: ('iconHit', 'hit', {37201: (1, 2), 37356: (1, 2)}),
    1443: ('iconHit', 'prepare', {34899: (25, 100), 38235: (100, 400)}),
    1489: ('iconHit', 'hit', {36569: (50, 7, 1, 100), 36746: (100, 7, 2, 100)}),
    1528: ('iconHit', 'hit', {33888: (50,)}),
    1553: ('iconHit', 'hit', {37200: (2, 30)}),
    1589: ('iconHit', 'hit', {37301: (3,)}),
    1621: ('iconHit', 'hit', {34590: (100, 1)}),
    1670: ('iconHit', 'hit', {34900: (50, 7, 30)}),
    1980: ('iconHit', 'hit', {36574: (280, 2)}),
    2055: ('iconHit', 'hit', {36744: ()}),
    2272: ('iconHit', ('prepare', 'damage_bonus'), {37835: (50,)}),
    2371: ('iconHit', 'hit', {29196: (100, 8, 1), 38213: (100, 37, 1)}),
}


def prepare(b, c, eid, args):
    u = c.user
    if eid == 1443 and u.streak > 1:
        c.power = c.power * (100 + streak_percent(u, 0, *args)) // 100
        return True
    if eid == 2272 and any(p is not u and not p.memory['消逝'] and
                           (p.hp or (p.reserve and p.reserve.hp)) for p in b.teams[u.side]):
        # This is an ordinary additive increase (325) on this cast only.
        c._trial_2272 = b.turn
        return True
    return False


def damage_bonus(b, u, v, sid, eid, args, c):
    return args[0] / 100 if getattr(c, '_trial_2272', None) == b.turn else 0


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1419:
        # As on 28091, complete both removals before granting one reward.
        mine, theirs = b.clear_stages(u), b.clear_stages(v)
        if not (mine or theirs):
            return False
        u.charges['免异常'] = args[0]
        clear_pp(b, v, args[1])
        return True
    if eid in (1489, 1670, 2055):
        counter = effectiveness(v.element, u.element) > 1
        if eid == 2055:
            return counter and b.purge(v)
        if eid == 1670:
            chance = args[0] + (args[2] if counter else 0)
            return inflict(b, u, v, status_name(args[1]), chance=chance / 100) or b.purge(v)
        # Like 1490, an unmet prerequisite is distinct from a failed attempt.
        if not counter:
            return False
        if not inflict(b, u, v, status_name(args[1]), chance=args[0] / 100):
            u.give('闪避攻击', args[2], args[3] / 100, missed_window=v.acted)
        return True
    if eid == 1528:
        return bool(b.damage(u, v, args[0], '真实'))
    if eid == 1553 and u.hp * args[0] > u.maxhp:
        return bool(b.damage(u, v, c.damage * args[1] // 100, '百分比'))
    if eid == 1589 and v.status:
        return clear_pp(b, v, args[0])
    if eid == 1621 and b.chance(args[0] / 100):
        return bool(b.pp(v, -args[1] * (2 if u.hp == u.maxhp else 1)))
    if eid == 1980 and c.damage < args[0]:
        u.give('弹控', args[1], missed_window=v.acted)
        return True
    if eid == 2371:
        # The caster is already acting. Self-sleep must cover its next action.
        name = status_name(args[1])
        if not inflict(b, u, u, name, chance=args[0] / 100, later=name == '睡眠'):
            return False
        u.charges['免攻'] = args[2]  # Glossary 318 includes on-hit effects.
        return True
    return False
