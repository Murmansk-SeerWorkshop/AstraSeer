"""Rule 5 trial-only clauses reviewed against SeerAPI 4c7b35c4.

The caller validates the learnset, slot and tag and records one result per
occurrence. Each entry binds the exact skill, effect and arguments together.
"""
from . import trial_extra_a_early, trial_extra_a_high, trial_extra_a_later, trial_extra_a_middle


_MODULES = (trial_extra_a_early, trial_extra_a_middle, trial_extra_a_later, trial_extra_a_high)
_HANDLERS = {eid: module for module in _MODULES for eid in module.CLAUSES}
TAGS = {eid: module.CLAUSES[eid][0] for eid, module in _HANDLERS.items()}


def compile_clause(sid, eid, args: tuple):
    """Pure lookup. Reject bool/float aliases of integers and unreviewed variants."""
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args) or eid not in _HANDLERS):
        return None
    _, stage, signatures = _HANDLERS[eid].CLAUSES[eid]
    return stage if signatures.get(sid) == args else None


def _eligible(b, u, mid, eid, args, stage):
    return (b.rules_version >= 5 and b.experimental and u.trial_only
            and compile_clause(mid, eid, args) == stage and mid in u.skills
            and b.front(u.side) is u)


def _landed(c):
    return c.bypass or not (c.missed or c.invalid or c.hit_muted)


def hit(b, c, eid, args):
    return (_eligible(b, c.user, c.id, eid, args, 'hit') and _landed(c)
            and _HANDLERS[eid].hit(b, c, eid, args))


def prepare(b, c, eid, args):
    return (_eligible(b, c.user, c.id, eid, args, 'prepare') and c.move.attack
            and not c.invalid and not c.missed and c.allows(eid)
            and _HANDLERS[eid].prepare(b, c, eid, args))


def verdict(b, c, eid, args, ko):
    return (_eligible(b, c.user, c.id, eid, args, 'verdict') and c.user.hp > 0 and _landed(c)
            and _HANDLERS[eid].verdict(b, c, eid, args, ko))


def priority(b, u, mid, eid, args):
    if u.hp and _eligible(b, u, mid, eid, args, 'priority'):
        return _HANDLERS[eid].priority(b, u, mid, eid, args)
    return 0
