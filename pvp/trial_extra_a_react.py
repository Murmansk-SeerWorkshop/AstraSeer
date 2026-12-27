"""SeerAPI 4c7b35c4. Removable, source-bound trial reactions."""
from .terms import status_name
from .trial_extra_g_common import inflict
from .trial_extra_i_common import active, arm


_INCOMING = ('hit', 'incoming_damage')
_USE = ('hit', 'opponent_use')
CLAUSES = {
    44: ('iconHit', _INCOMING, {20567: (3,), 21028: (5,)}),
    152: ('iconHit', _USE, {21669: (5, 100, 5)}),
    462: ('iconHit', ('hit', 'on_attack'), {22560: (2, 100)}),
    525: ('iconHit', _INCOMING, {38104: (3, 65)}),
    592: ('iconHit', ('hit', 'used'), {23455: (3, 40, 15)}),
    614: ('iconHit', _USE, {23453: (2, 5)}),
    1645: ('iconHit', _USE, {27639: (3, 1, 50)}),
}


def hit(b, c, eid, args):
    # Glossary 313. Only 592 explicitly starts next turn.
    return arm(b, c.user, c.id, eid, args[0], later=eid == 592 or c.target.acted)


def _actual(c, user, target):
    return (not c.bonus and c.user is user and c.target is target and c.id in user.skills
            and c.user_entry == user.entries and c.target_entry == target.entries)


def opponent_use(b, u, v, sid, eid, args, c):
    # Glossary 476. Spend PP and attempt the move, even if it later fails.
    if (not _actual(c, v, u) or c.move.attack != (eid == 614)
            or not active(b, u, sid, eid)):
        return False
    if eid == 1645:
        # Only the [3, 1, 50] binding uses the existing 50% attack charge.
        if u.charges['下次攻击减伤'] >= args[1]:
            return False
        u.charges['下次攻击减伤'] = args[1]
        return True
    chance = args[1] / 100 if eid == 152 else 1
    return inflict(b, u, v, status_name(args[-1]), chance=chance)


def used(b, u, v, sid, eid, args, c):
    if (not c.move.attack or not _actual(c, u, v) or not active(b, u, sid, eid)
            or u.temp['妖月之祭已判定']):
        return False
    # One attempt each turn, including a miss, invalid attack or resisted roll.
    u.temp['妖月之祭已判定'] = sid
    return inflict(b, u, v, status_name(args[2]), chance=args[1] / 100)


def on_attack(b, u, v, sid, eid, args, c):
    # Glossaries 409, 466. One reflection per landed skill, even at zero loss.
    return (b._current_attack(c, v, u) and active(b, u, sid, eid)
            and bool(b.damage(u, v, args[1], '固定', reflected=True, reason='反弹')))


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if (kind != '攻击' or amount <= 0 or not b._current_attack(c, v, u)
            or not active(b, u, sid, eid)):
        return amount
    if eid == 44:
        if not c.move.special:
            return amount
        # Same penetration and reduction ceiling as the generic half charge.
        rate = .3 if v.temp['减伤上限'] else .5
        return int(amount * (1 - rate * (1 - c.ignore_reduction)))
    # Glossary 598 and the engine's 972 precedent. Each segment has its own
    # Cast, but uses advances exactly once per actual use. Roll on the first
    # positive packet only, and keep both successes and failures for this cast.
    key = f'偃武休争·{u.entries}·{v.slot}·{v.entries}·{c.id}·{v.uses[c.id]}'
    if key not in u.temp:
        u.temp[key] = b.chance(args[1] / 100)
    return 0 if u.temp[key] else amount
