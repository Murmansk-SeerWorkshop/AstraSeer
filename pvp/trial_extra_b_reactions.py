"""Rules-5 B reactions to landed attacks and actual attribute skill use."""
from .oracle import draw as draw_statuses
from .peak_terms import stage_change
from .state import CONTROL
from .trial_extra_a_common import clear_pp, inflict
from .trial_extra_b_middle import _STATUS_POOL
from .trial_extra_h_common import actual_use


_RECEIVE = ('hit', 'on_attack')
_USE = ('hit', 'opponent_use')
CLAUSES = {
    477: ('iconHit', _RECEIVE, {22195: (2, -1, 0, -1, 0, 0, 0), 23621: (2, 0, 0, 0, 0, 0, -2)}),
    580: ('iconHit', _RECEIVE, {27498: (3, 30)}),
    861: ('iconHit', _USE, {24638: (4, 2)}),
    1126: ('iconHit', _RECEIVE, {35282: (1, 1)}),
    1394: ('iconHit', _USE, {26390: (3, 2), 26429: (3, 2)}),
    1594: ('iconHit', _RECEIVE, {27499: (3, 50, 1, 100, 1)}),
}

_TIMERS = {
    477: '受击降低对手能力', 580: '受击伤害反馈', 861: '对手用属性扣全技能PP',
    1394: '对手用属性附随机异常', 1594: '受击强化或弱化',
}
_RECEIVED = '骇影投射·受击场次'


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1126:
        # Same distinct-slot draw as 30468. Glossary 412 counts earlier hits
        # this turn only. A later attack cannot amend the draw retroactively.
        count = args[0] + (args[1] if u.temp.get(_RECEIVED) == u.entries else 0)
        return clear_pp(b, v, count)
    if eid in _TIMERS:
        # Glossary 313. The opponent must still have an opportunity to act.
        u.give(_TIMERS[eid], args[0], c.id, missed_window=v.acted)
        return True
    return False


def on_attack(b, u, v, sid, eid, args, c):
    if not b._current_attack(c, v, u) or c.id not in v.skills:
        return False
    if eid == 1126:
        # Observe glossary 466 even at zero loss, without firing a skill.
        # reset_turn clears temp. A forced re-entry changes entries as well.
        u.temp[_RECEIVED] = u.entries
        return False
    if u.value(_TIMERS[eid]) != sid:
        return False
    if eid == 477:
        return bool(v.hp and b.change(v, *stage_change(args[1:])))
    if eid == 580:
        # Glossaries 321, 409, 598. Reflect one share of total direct loss,
        # excluding raw or additional damage and preventing a second bounce.
        amount = c.damage * args[1] // 100
        return bool(amount and v.hp and b.damage(u, v, amount, '百分比', reflected=True, reason='灵魂衰弱'))
    if eid == 1594:
        # Glossary 319 includes failure to raise even after a successful roll.
        if b.chance(args[1] / 100) and b.change(u, args[2]):
            return True
        return bool(v.hp and b.chance(args[3] / 100) and b.change(v, -args[4]))
    return False


def opponent_use(b, u, v, sid, eid, args, c):
    # Glossary 476. The opponent has spent PP but may still miss or be sealed.
    if not actual_use(v, u, c) or c.move.attack or u.value(_TIMERS[eid]) != sid:
        return False
    if eid == 861:
        return bool(b.pp(v, -args[1]))
    if eid == 1394:
        # Draw distinct kinds as for 786. The user's action has already
        # started, so use the control and periodic clocks of native 2060.
        applied = False
        for status in draw_statuses(b, u, _STATUS_POOL, args[1]):
            applied |= inflict(b, u, v, status, later=status in CONTROL)
        return applied
    return False
