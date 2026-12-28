"""Rules 5 trial hit clauses, verified against SeerAPI 4c7b35c4."""
from .terms import status_name
from .trial_extra_a_common import inflict


CLAUSES = {
    20: ('iconHit', 'hit', {13604: (15, 1)}),
    155: ('iconHit', 'hit', {26948: (2,), 28641: (2,)}),
    181: ('iconHit', 'hit', {16963: (40, 2, 20, 100)}),
    403: ('iconHit', 'hit', {28585: (100, 2)}),
    452: ('iconHit', 'hit', {22194: (3,), 37085: (3,)}),
    463: ('iconHit', 'hit', {24702: (3, 200), 26027: (3, 250)}),
    508: ('iconHit', 'hit', {34775: (100,)}),
    529: ('iconHit', 'hit', {28087: ()}),
}


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 20:
        # Unlike 22, the duration is literal. Self-control starts after this action.
        return inflict(b, u, u, '疲惫', turns=args[1], chance=args[0]/100, later=True)
    if eid == 155:
        restored = b.heal(u, u.maxhp)
        cleared = b.clear_stages(u, False)
        slept = inflict(b, u, u, '睡眠', turns=args[0], later=True)
        return bool(restored or cleared or slept)
    if eid == 181:
        # Battle increments the same-move streak before hit. Param 1 maps 2 to 烧伤.
        base, code, step, cap = args
        chance = min(cap, base + max(0, u.streak-1)*step)
        return inflict(b, u, v, status_name(code), chance=chance/100)
    if eid == 403:
        chance, step = args
        amount = step * (2 if u.element == v.element else 1)
        return b.chance(chance/100) and b.change(u, amount, ('spa', 'spe'))
    if eid == 452:
        # As on 38634, after_use can credit this very attack. An attribute
        # move has no attack damage, so start its three turns on the next turn.
        u.give('吸血', args[0], later=not c.move.attack)
        return True
    if eid in (463, 508):
        # Glossary 313 and 26027. Only 508 explicitly specifies next turn.
        turns, amount = args if eid == 463 else (1, args[0])
        u.give('抵减', turns, amount, later=eid == 508 or v.acted)
        return True
    if eid == 529 and u.hp and v.hp:
        # Same clause as 32339. Snapshot both fractions before either write.
        mine = max(1, v.hp*u.maxhp//v.maxhp)
        theirs = max(1, u.hp*v.maxhp//u.maxhp)
        if (mine, theirs) == (u.hp, v.hp):
            return False
        b.set_hp(u, mine, '交换体力比例')
        b.set_hp(v, theirs, '交换体力比例', src=u)
        return True
    return False
