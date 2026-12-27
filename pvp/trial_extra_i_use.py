"""Removable trial responses to an opponent using an equipped skill."""
from .state import CONTROL
from .terms import status_name
from .trial_extra_b_middle import _STATUS_POOL
from .trial_extra_i_common import acted, active, applied, arm


_USE = ('hit', 'opponent_use')
_USED = ('hit', 'opponent_used')
RULES = {
    469: ('iconHit', _USED, {23685: (2, 60, 7), 25501: (4, 100, 7),
                            25584: (3, 100, 0), 27346: (3, 100, 6)}),
    703: ('iconHit', _USE, {25036: (3, 3), 26950: (3, 3)}),
    800: ('iconHit', _USE, {24701: (3, 2, 250), 29345: (4, 2, 250)}),
    806: ('iconHit', _USED, {24701: (3, 1), 25572: (3, 1), 25665: (3, 1)}),
    944: ('iconHit', _USE, {26390: (3, 35), 29016: (3, 40)}),
    1077: ('iconHit', _USED, {25872: (3, 6, 2), 29102: (4, 9, 2)}),
    1089: ('iconHit', _USED, {25584: (3, 2), 27345: (3, 2)}),
    1140: ('iconHit', _USE, {27933: (3, 0)}),
    1269: ('iconHit', _USE, {28380: (3, 3)}),
    1311: ('iconHit', _USE, {29215: (3, 1)}),
    1348: ('iconHit', _USED, {28380: (3, 2), 28935: (3, 2)}),
    1372: ('iconHit', _USED, {38173: (3, 100, 22)}),
    2099: ('iconHit', _USED, {28534: (3, 3)}),
}


def hit(b, c, eid, args):
    # Glossary 313. No use remains this turn if the opponent already acted.
    return arm(b, c.user, c.id, eid, args[0], later=acted(c.target))


def opponent_use(b, u, v, sid, eid, args, c):
    """Glossary 476. Before hit checks, as on 26542 / 1269."""
    if not active(b, u, sid, eid):
        return False
    if c.move.attack:
        if eid == 944:
            total = u.stat('def') + u.stat('spd')
            return bool(b.damage(u, v, total*args[1]//100, '百分比'))
        if eid == 1140:
            return applied(b, u, v, status_name(args[1]), later=True)
        if eid == 1269:
            return bool(b.drain(u, v, v.maxhp//args[1]))
    elif eid == 703:
        # Effect tag 60828 (added damage), not a permanent maximum HP change.
        return bool(b.damage(u, v, v.maxhp//args[1], '百分比'))
    elif eid == 800:
        # Same cap wording as 803. The two capped turns start next turn.
        u.give('承伤上限', args[1], args[2], later=True)
        return True
    elif eid == 1311:
        return b.change(v, -args[1])
    return False


def opponent_used(b, u, v, sid, eid, args, c):
    """Glossary 432. A skill was used even if it did not land."""
    if not active(b, u, sid, eid):
        return False
    if (eid == 1089 and c.move.attack) or (eid == 1348 and not c.move.attack):
        # Adopt 786's broad pool for 1089. Keep the control-only assumption
        # of 26555 / 1348 and its separate purge on failure.
        if not v.hp:
            return False
        pool = _STATUS_POOL if eid == 1089 else CONTROL
        # A control needs the next action. Periodic statuses use deadline()
        # to determine whether the owner's tick already ran this turn.
        results = [applied(b, u, v, name, later=name in CONTROL or name == '臣服')
                   for name in b.rng.sample(pool, args[1])]
        return any(results) or (eid == 1348 and b.purge(v))
    if c.move.attack:
        if eid == 806:
            return b.change(u, args[1])
        if eid == 1077:
            if not applied(b, u, v, status_name(args[1]), later=True):
                v.give('属性命中失效', args[2], later=True)
            return True
        if eid == 1372:
            return applied(b, u, v, status_name(args[2]), args[1], later=True) or b.purge(v)
    elif eid == 469:
        # Same timing as 23685 / 469 on 3311 (属惫 in move_rules.after_use).
        return applied(b, u, v, status_name(args[2]), args[1], later=True)
    elif eid == 2099:
        # 28780 / 2099 bases both requests on the owner's maximum HP.
        amount = u.maxhp//args[1]
        gain = b.heal(u, amount)
        return bool(b.damage(u, v, amount, '百分比') or gain)
    return False
