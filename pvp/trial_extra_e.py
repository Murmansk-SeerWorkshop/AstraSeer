"""Reviewed group E clauses from SeerAPI 4c7b35c4, for rules-5 trial casts.

The caller owns learnset and tag validation, slot order and trigger logging.
Only the exact observed (skill, effect, arguments) triples are eligible.
"""
from .oracle import draw as draw_statuses
from . import trial_extra_e_early as early, trial_extra_e_late as late, trial_extra_e_middle as middle
from .catalog import STAGES
from .trial_extra_b_middle import _STATUS_POOL
from .trial_extra_e_common import applied
from .trial_bindings import resolve


_PREPARE = {
    132: {35742: ()},
    606: {30908: (0,), 33694: (1,)},
    1086: {32178: (50,)},
    1252: {33950: (2, 2, 3, 3), 37918: (2, 2, 4, 4), 38676: (2, 2, 3, 3)},
}
_HIT = {
    664: {38452: ()},
    1492: {35377: (1,)},
    1850: {28886: (1, 100), 36390: (1, 100), 37092: (1, 50)},
    1867: {36132: (4,)},
    2592: {38550: (0, 1)},
}
_NEXT_ATTACK = ('hit', 'damage_bonus', 'used')
_HANDLERS = {eid: group.hit for group in (early, middle, late) for eid in group.CASES}
_CASES = {**_PREPARE, **_HIT, **early.CASES, **middle.CASES, **late.CASES}
TAGS = {eid: 'iconHit' for eid in _CASES}


def compile_clause(sid: int, eid: int, args: tuple) -> str | tuple[str, ...] | None:
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args) or _CASES.get(eid, {}).get(sid) != args):
        return None
    if eid == 1850:
        return _NEXT_ATTACK
    return 'prepare' if eid in _PREPARE else 'hit'


def _current(b, u, v, c):
    return (b.rules_version >= 5 and b.experimental and u.trial_only and not c.bonus
            and b.front(u.side) is u and b.enemy(u) is v and c.user is u and c.target is v
            and c.user_entry == u.entries and c.target_entry == v.entries
            and c.id in u.skills and c.move.attack == u.skills[c.id].attack)


def _enabled(b, c, eid, args, phase):
    stages = resolve(compile_clause, TAGS, b.rules_version, c.id, eid, args)
    return (_current(b, c.user, c.target, c)
            and (c.bypass or not (c.invalid or c.missed or c.hit_muted))
            and (stages == phase or (isinstance(stages, tuple) and phase in stages)))


def prepare(b, c, eid, args) -> bool:
    if not c.move.attack or c.invalid or c.missed or not _enabled(b, c, eid, args, 'prepare'):
        return False
    u, v = c.user, c.target
    if eid in (132, 606):
        # Parameter 7 maps 0 to higher and 1 to lower. Equal HP never qualifies.
        matches = u.hp > v.hp if eid == 606 and args[0] == 0 else u.hp < v.hp
        if not matches:
            return False
        c.power *= 2
    elif eid == 1086:
        if u.hp >= v.hp:
            return False
        c.multiplier *= 1 + args[0]/100  # Same wording and phase as 1021.
    else:  # 1252. The lower HP tier replaces the first multiplier.
        divisor, factor, lower, stronger = args
        if u.hp*divisor >= u.maxhp:
            return False
        c.multiplier *= stronger if u.hp*lower < u.maxhp else factor
    return True


def hit(b, c, eid, args) -> bool:
    if not _enabled(b, c, eid, args, 'hit'):
        return False
    if eid in _HANDLERS:
        return _HANDLERS[eid](b, c, eid, args)
    u, v = c.user, c.target
    if eid == 1492:
        if not v.hp or not v.down:
            return False
        # Same wording as 36134 / 786, gated by the target's negative stages.
        return any([applied(b, u, v, s) for s in draw_statuses(b, u, _STATUS_POOL, args[0])])
    if eid == 1850:
        # Evaluate both sides in order, including independent purge reactions.
        cleared = b.purge(u)
        if b.purge(v) or cleared:
            c._trial_1850 = c.id
            return True
        return False
    if eid == 2592:
        # Parameters 4[0] and 2[1] select the user's current defense.
        return c.damage == 0 and bool(b.damage(u, v, u.stat(STAGES[args[1]]), '固定'))
    # 664 / 1867 follow 30516 / 37194. Only direct damage is prevented.
    if not c.first:
        return False
    if eid == 1867:
        b.drain(u, v, v.maxhp//args[0])
    u.give('免攻击', 1)
    return True


def _source(b, u, v, sid, eid, args, c):
    return (c is not None and u.hp and _current(b, u, v, c) and sid in u.skills
            and resolve(compile_clause, TAGS, b.rules_version, sid, eid, args) == _NEXT_ATTACK)


def damage_bonus(b, u, v, sid, eid, args, c):
    # Glossary 325. An ordinary rate adds to the same pool on each segment.
    if (_source(b, u, v, sid, eid, args, c) and b._current_attack(c, u, v)
            and u.charges[f'双消增伤·{sid}']):
        return args[1]/100
    return 0


def used(b, u, v, sid, eid, args, c):
    if not _source(b, u, v, sid, eid, args, c):
        return False
    # Like 1849 on 36390, spend the old charge once, then arm the new one.
    # A status move (28886) can grant one without using a previous charge.
    key = f'双消增伤·{sid}'
    spent = b._current_attack(c, u, v) and u.spend(key)
    if c.id == sid and getattr(c, '_trial_1850', None) == sid:
        u.charges[key] = args[0]
    return spent
