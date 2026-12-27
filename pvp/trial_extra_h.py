"""Reviewed rules-5 H clauses. The compiler owns slot order, tags and logging."""
from . import (trial_extra_h_early as early, trial_extra_h_late as late,
               trial_extra_h_middle as middle, trial_extra_h_tail as tail)
from .trial_extra_h_common import actual_use


_CLAUSES = {}
_HANDLERS = {}
for _group in (early, middle, late, tail):
    for _eid, _row in _group.CLAUSES.items():
        if _eid in _CLAUSES:
            raise ValueError(f'重复的 H 组试验词条 {_eid}')
        _CLAUSES[_eid] = _row
        _phases = (_row[1],) if isinstance(_row[1], str) else _row[1]
        for _phase in _phases:
            _HANDLERS[_eid, _phase] = getattr(_group, _phase)

TAGS = {eid: row[0] for eid, row in _CLAUSES.items()}


def compile_clause(sid, eid, args: tuple):
    """Certify an entire observed clause, never a prefix of it."""
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    row = _CLAUSES.get(eid)
    return row[1] if row and row[2].get(sid) == args else None


def _handler(b, u, sid, eid, args, phase):
    if (b.rules_version >= 5 and u.trial_only and u.hp and b.front(u.side) is u
            and compile_clause(sid, eid, args) and sid in u.skills):
        return _HANDLERS.get((eid, phase))


def _cast(b, c, eid, args, phase, *payload):
    if (c.bonus or c.user.entries != c.user_entry
            or ((c.invalid or c.missed or c.hit_muted) and not c.bypass)):
        return False
    callback = _handler(b, c.user, c.id, eid, args, phase)
    return bool(callback and callback(b, c, eid, args, *payload))


def hit(b, c, eid, args):
    return _cast(b, c, eid, args, 'hit')


def verdict(b, c, eid, args, ko):
    return c.move.attack and _cast(b, c, eid, args, 'verdict', ko)


def _listener(phase):
    """An equipped source is a candidate only. Each callback checks activation."""
    def dispatch(b, u, v, sid, eid, args, *payload):
        callback = _handler(b, u, sid, eid, args, phase)
        if callback and b.enemy(u) is v:
            return callback(b, u, v, sid, eid, args, *payload)
        return 0 if phase == 'damage_bonus' else False
    dispatch.__name__ = phase
    return dispatch


used = _listener('used')
opponent_use = _listener('opponent_use')
turn_end = _listener('turn_end')
damage_bonus = _listener('damage_bonus')


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    callback = _handler(b, u, sid, eid, args, 'incoming_damage')
    if (not callback or b.enemy(u) is not v or kind != '攻击' or amount <= 0
            or (c is not None and (not actual_use(v, u, c) or not c.move.attack or c.invalid or c.missed))):
        return amount
    return callback(b, u, v, sid, eid, args, kind, amount, c)
