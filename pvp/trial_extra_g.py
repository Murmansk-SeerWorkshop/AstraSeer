"""Rule 5 trial clauses G, reviewed against SeerAPI 4c7b35c4.

The dispatcher checks the trial learnset, preserves slot order and records
the result. A listener's equipped source alone is never its activation.
"""
from . import (trial_extra_g_damage, trial_extra_g_early, trial_extra_g_high,
               trial_extra_g_later, trial_extra_g_middle)
from .trial_bindings import resolve


_MODULES = (trial_extra_g_early, trial_extra_g_middle, trial_extra_g_later,
            trial_extra_g_high, trial_extra_g_damage)
_HANDLERS = {eid: module for module in _MODULES for eid in module.CLAUSES}
TAGS = {eid: module.CLAUSES[eid][0] for eid, module in _HANDLERS.items()}


def compile_clause(sid, eid, args: tuple):
    """Accept only the original integer tuple for this (skill, effect) pair."""
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(value) is not int for value in args) or eid not in _HANDLERS):
        return None
    _, phases, bindings = _HANDLERS[eid].CLAUSES[eid]
    return phases if bindings.get(sid) == args else None


def _eligible(b, u, sid, eid, args, phase):
    if b.rules_version < 5 or not b.experimental or not u.trial_only or b.front(u.side) is not u:
        return False
    phases = resolve(compile_clause, TAGS, b.rules_version, sid, eid, args)
    return (phases == phase or (isinstance(phases, tuple) and phase in phases)) and sid in u.skills


def _cast(b, c, eid, args, phase):
    return (not c.bonus and c.user.entries == c.user_entry
            and c.target is b.enemy(c.user) and c.target.entries == c.target_entry
            and _eligible(b, c.user, c.id, eid, args, phase))


def _landed(c):
    return c.bypass or not (c.missed or c.invalid or c.hit_muted)


def hit(b, c, eid, args):
    # 2148 still belongs to the acting slot after a preceding sacrifice.
    return (_landed(c) and _cast(b, c, eid, args, 'hit')
            and _HANDLERS[eid].hit(b, c, eid, args))


def prepare(b, c, eid, args):
    return (c.move.attack and not c.invalid and not c.missed
            and _cast(b, c, eid, args, 'prepare') and c.allows(eid)
            and _HANDLERS[eid].prepare(b, c, eid, args))


def invalid(b, c, eid, args):
    return (c.invalid and c.user.hp > 0 and _cast(b, c, eid, args, 'invalid')
            and _HANDLERS[eid].invalid(b, c, eid, args))


def verdict(b, c, eid, args, ko):
    return (c.user.hp > 0 and _landed(c) and _cast(b, c, eid, args, 'verdict')
            and _HANDLERS[eid].verdict(b, c, eid, args, ko))


def priority(b, u, mid, eid, args):
    if u.hp and _eligible(b, u, mid, eid, args, 'priority'):
        return _HANDLERS[eid].priority(b, u, mid, eid, args)
    return 0


def _listen(b, u, v, sid, eid, args, phase, *payload):
    if ((not u.hp and phase != 'leave') or v is not b.enemy(u)
            or not _eligible(b, u, sid, eid, args, phase)):
        return False
    return getattr(_HANDLERS[eid], phase)(b, u, v, sid, eid, args, *payload)


def start(b, u, v, sid, eid, args):
    return _listen(b, u, v, sid, eid, args, 'start')


def before_damage(b, u, v, sid, eid, args, c):
    return _listen(b, u, v, sid, eid, args, 'before_damage', c)


def purged(b, u, v, sid, eid, args, removed):
    return _listen(b, u, v, sid, eid, args, 'purged', removed)


def used(b, u, v, sid, eid, args, c):
    return (c.user is u and c.user_entry == u.entries and c.id in u.skills and not c.bonus
            and _listen(b, u, v, sid, eid, args, 'used', c))


def leave(b, u, v, sid, eid, args, reason):
    return _listen(b, u, v, sid, eid, args, 'leave', reason)
