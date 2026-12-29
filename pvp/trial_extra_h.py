"""Reviewed rules-5 H clauses. The compiler owns slot order, tags and logging."""
from . import (trial_extra_h_early as early, trial_extra_h_events as events, trial_extra_h_late as late,
               trial_extra_h_middle as middle, trial_extra_h_snapshot as snapshot, trial_extra_h_tail as tail)
from .state import Cast
from .trial_extra_h_common import actual_use
from .trial_bindings import resolve


_AT_USE = {1708: 'damage_taken_at_use', 2461: 'user_up_at_use'}
_CLAUSES = {}
_HANDLERS = {}
for _group in (early, middle, late, tail, events, snapshot):
    for _eid, _row in _group.CLAUSES.items():
        if _eid in _AT_USE and _AT_USE[_eid] not in Cast.__dataclass_fields__:
            continue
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
    if not row or row[2].get(sid) != args:
        return None
    if eid == 2388:
        # Effects imports the registry during startup. Check the capability
        # at compile time so older engines cannot run only the cleanse/cost.
        from .effects import Effects
        if not callable(getattr(Effects, 'element_damage', None)):
            return None
    return row[1]


def _handler(b, u, sid, eid, args, phase):
    if (b.rules_version >= 5 and b.experimental and u.trial_only and u.hp and b.front(u.side) is u
            and resolve(compile_clause, TAGS, b.rules_version, sid, eid, args) and sid in u.skills):
        return _HANDLERS.get((eid, phase))


def _cast(b, c, eid, args, phase, *payload):
    if (c.bonus or c.user.entries != c.user_entry
            or (phase != 'verdict' and (c.target_entry != c.target.entries or c.target is not b.enemy(c.user)))
            or ((c.invalid or c.missed or c.hit_muted) and not c.bypass)):
        return False
    callback = _handler(b, c.user, c.id, eid, args, phase)
    return bool(callback and callback(b, c, eid, args, *payload))


def hit(b, c, eid, args):
    return _cast(b, c, eid, args, 'hit')


def prepare(b, c, eid, args):
    return c.move.attack and _cast(b, c, eid, args, 'prepare')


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
segment_hit = _listener('segment_hit')
status_removed = _listener('status_removed')


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    callback = _handler(b, u, sid, eid, args, 'incoming_damage')
    if (not callback or b.enemy(u) is not v or kind != '攻击' or amount <= 0
            or (c is not None and (not actual_use(v, u, c) or not c.move.attack or c.invalid or c.missed))):
        return amount
    return callback(b, u, v, sid, eid, args, kind, amount, c)
