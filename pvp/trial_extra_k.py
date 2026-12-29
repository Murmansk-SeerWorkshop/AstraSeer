"""Group K, reviewed trial skills from SeerAPI 4c7b35c4.

The central compiler owns learnsets, tag and slot checks, event order and logs.
An equipped listener is only eligible to observe events. The individual effect
owns its activation, duration and consumption rules.
"""
from . import (trial_extra_k_basics as basics, trial_extra_k_entry as entry,
               trial_extra_k_fields as fields, trial_extra_k_late as late)
from .trial_bindings import resolve
from . import soul_arrivals


_GROUPS = (basics, entry, fields, late)
_MODULE = {eid: group for group in _GROUPS for eid in group.CASES}
TAGS = {eid: 'iconInherent' if eid == 2484 else 'iconHit' for eid in _MODULE}


def compile_clause(sid: int, eid: int, args: tuple) -> str | tuple[str, ...] | None:
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    group = _MODULE.get(eid)
    if group is None or group.CASES[eid].get(sid) != args:
        return None
    return group.PHASES.get(eid, 'hit')


def _handler(b, u, sid, eid, args, phase, *, converted=False):
    if (b.rules_version < 5 or not u.trial_only or b.front(u.side) is not u
            or (not u.hp and phase != 'defeated')):
        return None
    phases = resolve(compile_clause, TAGS, b.rules_version, sid, eid, args)
    if phases is None or (sid not in u.skills and not converted):
        return None
    if phases == phase or (isinstance(phases, tuple) and phase in phases):
        return getattr(_MODULE[eid], phase)
    return None


def _cast(b, c, eid, args, phase, *payload):
    u = c.user
    converted = eid == 897 and soul_arrivals.converted(b, c)
    run = _handler(b, u, c.id, eid, args, phase, converted=converted)
    if (run is None or c.user_entry != u.entries or c.bonus
            or b.enemy(u) is not c.target or c.target_entry != c.target.entries
            or (not converted and c.move.attack != u.skills[c.id].attack)
            or (phase != 'hit' and not c.move.attack)
            or ((c.invalid or c.missed) and (not c.bypass or phase == 'prepare'))
            or (c.hit_muted and not c.bypass)):
        return False
    return run(b, c, eid, args, *payload)


def hit(b, c, eid, args):
    return _cast(b, c, eid, args, 'hit')


def prepare(b, c, eid, args):
    return _cast(b, c, eid, args, 'prepare')


def verdict(b, c, eid, args, ko):
    return _cast(b, c, eid, args, 'verdict', ko)


def priority(b, u, mid, eid, args):
    run = _handler(b, u, mid, eid, args, 'priority')
    return run(b, u, mid, eid, args) if run else 0


def _event(phase, b, u, v, sid, eid, args, *payload):
    run = _handler(b, u, sid, eid, args, phase)
    if run is None or b.enemy(u) is not v:
        return False
    return run(b, u, v, sid, eid, args, *payload)


def after_turn(b, u, v, sid, eid, args):
    return _event('after_turn', b, u, v, sid, eid, args)


def start(b, u, v, sid, eid, args):
    return _event('start', b, u, v, sid, eid, args)


def defeated(b, u, v, sid, eid, args):
    return _event('defeated', b, u, v, sid, eid, args)


def enemy_entry(b, u, v, sid, eid, args):
    return bool(v.hp) and _event('enemy_entry', b, u, v, sid, eid, args)


def missed(b, u, v, sid, eid, args, c):
    return _event('missed', b, u, v, sid, eid, args, c)


def opponent_use(b, u, v, sid, eid, args, c):
    return _event('opponent_use', b, u, v, sid, eid, args, c)


def opponent_used(b, u, v, sid, eid, args, c):
    return _event('opponent_used', b, u, v, sid, eid, args, c)


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    run = _handler(b, u, sid, eid, args, 'incoming_damage')
    if run is None or b.enemy(u) is not v:
        return amount
    return run(b, u, v, sid, eid, args, kind, amount, c)
