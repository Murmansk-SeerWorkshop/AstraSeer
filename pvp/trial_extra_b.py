"""Reviewed B clauses for the rules-5 trial compiler (SeerAPI 4c7b35c4).

The caller verifies the learnset and trigger tag, preserves source order and
records the result. Only the exact observed skill / EID / argument triples
below are eligible. No import of the compiler from its extension modules.
"""
from . import (soul_group_d_forms as forms, trial_extra_b_clock as clock, trial_extra_b_early as early,
               trial_extra_b_late as late, trial_extra_b_middle as middle,
               trial_extra_b_reactions as reactions, trial_extra_b_snapshot as snapshot)
from .soul_fire import matches_status
from .state import Cast
from .terms import status_name
from .trial_extra_h_common import applied
from .trial_bindings import resolve


_CLAUSES = {
    983: ('iconHit', 'verdict', {35810: (1,)}),
    1072: ('iconHit', 'hit', {37120: (20, 5, 50)}),
    1148: ('iconHit', 'hit', {35392: (150, 250)}),
    1174: ('iconInherent', 'priority', {35811: ()}),
    1504: ('iconHit', 'hit', {33697: ()}),
    1694: ('iconHit', 'hit', {35072: (200, 300, 300, 400)}),
    1911: ('iconHit', ('hit', 'leave'), {28881: (240,), 38102: (350,)}),
    2022: ('iconHit', 'hit', {38207: (22, 2)}),
    2171: ('iconHit', 'hit', {37302: (66,)}),
}
# The soul owns both the timer and the later form decision. A build without
# its paired implementation cannot certify just the duration half of 2415.
if callable(getattr(forms, '_lotuses', None)):
    _CLAUSES[2415] = ('iconInherent', 'enter', {29267: ()})

_HP_SNAPSHOT = {'user_hp_at_use', 'target_hp_at_use', 'user_maxhp_at_use'}
_HANDLERS = {}
for _group in (early, middle, late, clock, reactions, snapshot):
    for _eid, _row in _group.CLAUSES.items():
        if _eid in (1652, 1672, 1762) and not _HP_SNAPSHOT <= Cast.__dataclass_fields__.keys():
            continue
        if _eid in _CLAUSES:
            raise ValueError(f'重复的 B 组试验词条 {_eid}')
        _CLAUSES[_eid] = _row
        _phases = (_row[1],) if isinstance(_row[1], str) else _row[1]
        for _phase in _phases:
            _HANDLERS[_eid, _phase] = getattr(_group, _phase)

TAGS = {eid: row[0] for eid, row in _CLAUSES.items()}


def compile_clause(sid, eid, args: tuple):
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    row = _CLAUSES.get(eid)
    return row[1] if row and row[2].get(sid) == args else None


def _active(b, u, sid, eid, args, phase):
    phases = resolve(compile_clause, TAGS, b.rules_version, sid, eid, args)
    return (b.rules_version >= 5 and b.experimental and u.trial_only
            and (phases == phase or isinstance(phases, tuple) and phase in phases)
            and sid in u.skills and b.front(u.side) is u)


def priority(b, u, mid, eid, args):
    if not u.hp or not _active(b, u, mid, eid, args, 'priority'):
        return 0
    if eid == 1174:
        return 2 if u.up else 0
    return _HANDLERS[eid, 'priority'](b, u, mid, eid, args)


def prepare(b, c, eid, args):
    if (not c.move.attack or c.invalid or c.missed or c.bonus or c.user_entry != c.user.entries
            or c.target_entry != c.target.entries or c.target is not b.enemy(c.user)
            or not _active(b, c.user, c.id, eid, args, 'prepare')
            or (c.hit_muted and not c.bypass and TAGS[eid] != 'iconInherent')):
        return False
    return _HANDLERS[eid, 'prepare'](b, c, eid, args)


def verdict(b, c, eid, args, ko):
    # Glossaries 315 and 327. The final verdict includes defeat responses.
    if (not c.move.attack or c.bonus or c.user_entry != c.user.entries
            or not c.user.hp or not _active(b, c.user, c.id, eid, args, 'verdict')
            or ((c.invalid or c.missed or c.hit_muted) and not c.bypass)):
        return False
    if eid == 983:
        return not ko and b.change(c.user, args[0])
    return _HANDLERS[eid, 'verdict'](b, c, eid, args, ko)


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if (c.bonus or c.user_entry != u.entries or c.target_entry != v.entries or v is not b.enemy(u)
            or not _active(b, u, c.id, eid, args, 'hit')
            or ((c.invalid or c.missed or c.hit_muted) and not c.bypass)):
        return False
    if (eid, 'hit') in _HANDLERS:
        return _HANDLERS[eid, 'hit'](b, c, eid, args)
    if eid == 1072:
        return late.rising_damage(b, u, v, u.streak, args)
    if eid in (1148, 1694):
        # 35072 resolves this *after* the slot-2 reversal. Glossary 323:
        # an interval of absolute points produces fixed damage and a drain.
        bounds = args[2:] if eid == 1694 and u.up else args[:2]
        return bool(b.drain(u, v, b.rng.randint(*bounds), '固定'))
    if eid == 1504:
        # Glossary 116 and soul 1204. An initial seed has level zero.
        return applied(b, u, v, '诅咒', .8 if '黑暗之种' in v.memory else .4)
    if eid == 1911:
        # Ordinary field charges survive purge and are discarded on departure.
        u.charges['主动切换后继护罩'] = c.id
        return True
    if eid == 2022 and matches_status(b, v, status_name(args[0])):
        v.give('属性命中失效', args[1], missed_window=v.acted)
        return True
    if eid == 2171 and u.down:
        # 1874 remaps stages only inside the direct attack calculation.
        levels = sum(-n for n in u.stages.values() if n < 0)
        return bool(b.drain(u, v, levels*args[0]*(2 if v.up else 1), '固定'))
    return False


def enter(b, u, v, sid, eid, args):
    # registry.trial_entries follows soul entry. Never double the extension.
    if (eid != 2415 or not _active(b, u, sid, eid, args, 'enter') or not u.hp
            or (u.uid, u.soul, u.soul_eid) != (4872, 2059, 2478) or b.enemy(u) is not v):
        return False
    anger, mercy = forms._lotuses(u)
    return anger and u.charges['百天浮世络'] == 4 + mercy


def leave(b, u, v, sid, eid, args, reason):
    if b.enemy(u) is not v or not _active(b, u, sid, eid, args, 'leave'):
        return False
    if eid == 1911:
        # Glossaries 334, 386, 387. field_rules.entered consumes the party
        # grant once, including a standard teammate in an experimental match.
        if reason != '主动' or not u.hp or u.charges['主动切换后继护罩'] != sid:
            return False
        del u.charges['主动切换后继护罩']
        party = b.party[u.side]
        party['后继护罩'] = party.get('后继护罩', 0) + args[0]
        return True
    return _HANDLERS[eid, 'leave'](b, u, v, sid, eid, args, reason)


def _listener(phase):
    def dispatch(b, u, v, sid, eid, args, *payload):
        if u.hp and b.enemy(u) is v and _active(b, u, sid, eid, args, phase):
            return _HANDLERS[eid, phase](b, u, v, sid, eid, args, *payload)
        return False
    dispatch.__name__ = phase
    return dispatch


start = _listener('start')
turn_end = _listener('turn_end')
used = _listener('used')
opponent_use = _listener('opponent_use')
opponent_used = _listener('opponent_used')
on_attack = _listener('on_attack')
enemy_heal = _listener('enemy_heal')
