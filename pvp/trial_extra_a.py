"""Rule 5 trial-only clauses reviewed against SeerAPI 4c7b35c4.

The caller validates the learnset, slot and tag and records one result per
occurrence. Each entry binds the exact skill, effect and arguments together.
"""
from . import (trial_extra_a_crit, trial_extra_a_early, trial_extra_a_high,
               trial_extra_a_later, trial_extra_a_middle, trial_extra_a_react, trial_extra_a_tail)
from .trial_bindings import resolve


_MODULES = (trial_extra_a_early, trial_extra_a_middle, trial_extra_a_later,
            trial_extra_a_high, trial_extra_a_react, trial_extra_a_tail, trial_extra_a_crit)
# 525 has separate implementations for 24319 (guaranteed) and 38104 (65%).
_HANDLERS = {(sid, eid): module for module in _MODULES
             for eid, (_, _, bindings) in module.CLAUSES.items() for sid in bindings}
TAGS = {eid: module.CLAUSES[eid][0] for (_, eid), module in _HANDLERS.items()}


def compile_clause(sid, eid, args: tuple):
    """Pure lookup. Reject bool/float aliases of integers and unreviewed variants."""
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    module = _HANDLERS.get((sid, eid))
    if module is None:
        return None
    _, stage, signatures = module.CLAUSES[eid]
    return stage if signatures.get(sid) == args else None


def _handler(b, u, mid, eid, args, stage):
    if (b.rules_version < 5 or not b.experimental or not u.trial_only
            or b.front(u.side) is not u or (not u.hp and stage != 'leave')):
        return None
    phases = resolve(compile_clause, TAGS, b.rules_version, mid, eid, args)
    if (phases == stage or (isinstance(phases, tuple) and stage in phases)) and mid in u.skills:
        # On new signatures use the per-cast guard, including a 100% roll.
        module = _HANDLERS.get((mid, eid))
        if module is None and eid == 525:
            module = trial_extra_a_react
        if module is None:
            matches = [m for m in _MODULES if eid in m.CLAUSES]
            if len(matches) != 1:
                return None
            module = matches[0]
        return getattr(module, stage)
    return None


def _cast(b, c, eid, args, stage, *payload):
    if (c.bonus or c.user.entries != c.user_entry or b.enemy(c.user) is not c.target
            or c.target.entries != c.target_entry or (stage != 'hit' and not c.move.attack)
            or ((c.invalid or c.missed) and (not c.bypass or stage == 'prepare'))
            or (c.hit_muted and not c.bypass)):
        return False
    run = _handler(b, c.user, c.id, eid, args, stage)
    return run is not None and run(b, c, eid, args, *payload)


def hit(b, c, eid, args):
    return _cast(b, c, eid, args, 'hit')


def prepare(b, c, eid, args):
    return _cast(b, c, eid, args, 'prepare')


def verdict(b, c, eid, args, ko):
    return _cast(b, c, eid, args, 'verdict', ko)


def priority(b, u, mid, eid, args):
    run = _handler(b, u, mid, eid, args, 'priority')
    return run(b, u, mid, eid, args) if run else 0


def _event(b, u, v, sid, eid, args, phase, *payload):
    run = _handler(b, u, sid, eid, args, phase)
    return run is not None and b.enemy(u) is v and run(b, u, v, sid, eid, args, *payload)


def opponent_use(b, u, v, sid, eid, args, c):
    return _event(b, u, v, sid, eid, args, 'opponent_use', c)


def on_attack(b, u, v, sid, eid, args, c):
    return _event(b, u, v, sid, eid, args, 'on_attack', c)


def used(b, u, v, sid, eid, args, c):
    return _event(b, u, v, sid, eid, args, 'used', c)


def start(b, u, v, sid, eid, args):
    return _event(b, u, v, sid, eid, args, 'start')


def leave(b, u, v, sid, eid, args, reason):
    return _event(b, u, v, sid, eid, args, 'leave', reason)


def after_turn(b, u, v, sid, eid, args):
    return _event(b, u, v, sid, eid, args, 'after_turn')


def damage_bonus(b, u, v, sid, eid, args, c):
    run = _handler(b, u, sid, eid, args, 'damage_bonus')
    if not run or sid != c.id or not b._current_attack(c, u, v) or not c.allows(eid):
        return 0
    return run(b, u, v, sid, eid, args, c)


def _damage(b, u, v, sid, eid, args, phase, kind, amount, c):
    run = _handler(b, u, sid, eid, args, phase)
    if not run or b.enemy(u) is not v:
        return amount
    return run(b, u, v, sid, eid, args, kind, amount, c)


def before_guard(b, u, v, sid, eid, args, kind, amount, c):
    return _damage(b, u, v, sid, eid, args, 'before_guard', kind, amount, c)


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    return _damage(b, u, v, sid, eid, args, 'incoming_damage', kind, amount, c)
