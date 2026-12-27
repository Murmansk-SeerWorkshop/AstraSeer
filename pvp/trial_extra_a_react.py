"""SeerAPI 4c7b35c4. Removable, source-bound trial reactions."""
from .terms import status_name
from .trial_extra_g_common import inflict
from .trial_extra_i_common import active, actual_cast, arm


_USE = ('hit', 'opponent_use')
CLAUSES = {
    44: ('iconHit', ('hit', 'before_guard'), {20567: (3,), 21028: (5,)}),
    152: ('iconHit', _USE, {21669: (5, 100, 5)}),
    462: ('iconHit', ('hit', 'on_attack'), {22560: (2, 100)}),
    525: ('iconHit', ('hit', 'incoming_damage'), {38104: (3, 65)}),
    592: ('iconHit', ('hit', 'used'), {23455: (3, 40, 15)}),
    614: ('iconHit', _USE, {23453: (2, 5)}),
    1645: ('iconHit', _USE, {27639: (3, 1, 50)}),
}


def hit(b, c, eid, args):
    # Glossary 313. Only 592 explicitly starts next turn.
    return arm(b, c.user, c.id, eid, args[0], later=eid == 592 or c.target.acted)


def opponent_use(b, u, v, sid, eid, args, c):
    # Glossary 476. Spend PP and attempt the move, even if it later fails.
    if (not actual_cast(c, v, u) or c.move.attack != (eid == 614)
            or not active(b, u, sid, eid)):
        return False
    if eid == 1645:
        # [3, 1, 50] shares the ordinary charge with 1265 and 1287.
        # The independent extra reduction (897, 1794) may coexist.
        if u.charges['下次攻击减伤'] >= args[1]:
            return False
        u.charges['下次攻击减伤'] = args[1]
        return True
    chance = args[1] / 100 if eid == 152 else 1
    return inflict(b, u, v, status_name(args[-1]), chance=chance)


def used(b, u, v, sid, eid, args, c):
    if (not actual_cast(c, u, v) or not c.move.attack or not active(b, u, sid, eid)
            or u.temp['妖月之祭已判定']):
        return False
    # One attempt each turn, including a miss, invalid attack or resisted roll.
    u.temp['妖月之祭已判定'] = sid
    return inflict(b, u, v, status_name(args[2]), chance=args[1] / 100)


def on_attack(b, u, v, sid, eid, args, c):
    # Glossaries 409, 466. One reflection per landed skill, even at zero loss.
    return (b._current_attack(c, v, u) and active(b, u, sid, eid)
            and bool(b.damage(u, v, args[1], '固定', reflected=True, reason='反弹')))


def _incoming(b, u, v, sid, eid, kind, amount, c):
    return (kind == '攻击' and amount > 0 and b._current_attack(c, v, u)
            and active(b, u, sid, eid))


def before_guard(b, u, v, sid, eid, args, kind, amount, c):
    # 44 is a reduction. 816 reflects the amount blocked after reductions.
    if not _incoming(b, u, v, sid, eid, kind, amount, c) or not c.move.special:
        return amount
    # Keep the percentage unscaled until the last division (90 * .7 < 63).
    percent = 30 if v.temp['减伤上限'] else 50
    return int(amount * (100 - percent * (1 - c.ignore_reduction)) / 100)


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if not _incoming(b, u, v, sid, eid, kind, amount, c):
        return amount
    # Glossary 598 and the engine's 972 precedent. Each segment has its own
    # Cast, but uses advances exactly once per actual use. Roll on the first
    # positive packet only, and keep both successes and failures for this cast.
    key = f'偃武休争·{u.entries}·{v.slot}·{v.entries}·{c.id}·{v.uses[c.id]}'
    if key not in u.temp:
        u.temp[key] = b.chance(args[1] / 100)
    return 0 if u.temp[key] else amount
