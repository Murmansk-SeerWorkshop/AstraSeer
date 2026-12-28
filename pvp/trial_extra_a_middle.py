"""Rule-5 trial clauses from SeerAPI 4c7b35c4, EIDs 498–799."""
from .catalog import effectiveness
from .peak_terms import stage_change


CLAUSES = {
    498: ('iconHit', 'hit', {23269: (5, 8)}),
    505: ('iconHit', 'hit', {31579: (50,)}),
    # 38104 [3, 65] has a separate activation and per-attack roll in a_react.
    525: ('iconHit', 'hit', {24319: (2, 100)}),
    552: ('iconHit', 'hit', {30954: (100, 350)}),
    579: ('iconHit', 'verdict', {36570: (3,)}),
    605: ('iconHit', 'hit', {31526: (1, 0, 50)}),
    635: ('iconHit', 'hit', {19269: (1,), 19465: (1,)}),
    655: ('iconHit', 'hit', {16399: (1, 0, -1, 0, -1, 0, 0, 0)}),
    704: ('iconHit', 'hit', {29159: (650, 650), 38211: (300, 300)}),
    734: ('iconHit', 'hit', {31348: (200,)}),
    770: ('iconHit', 'hit', {36574: ()}),
    785: ('iconInherent', 'priority', {24750: ()}),
    799: ('iconHit', 'hit', {37835: (3, 2)}),
}


def priority(b, u, mid, eid, args):
    # 24750 is a status skill. 785 names the user, unlike 2030 (this move).
    return 2 if eid == 785 and effectiveness(u.element, b.enemy(u).element) < 1 else 0


def verdict(b, c, eid, args, ko):
    # Glossary 327: wait for the engine's verdict, including revival.
    return eid == 579 and not ko and bool(b.heal(c.user, c.user.maxhp // args[0]))


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 498:
        u.give('暴击率', args[0], 1 / args[1], later=True)
        return True
    if eid == 505 and c.crit:
        return bool(b.heal(u, c.damage * args[0] // 100))
    if eid == 525 and args[1] == 100:
        # 24319 specifies damage immunity. On-hit clauses can still resolve.
        u.give('免攻击', args[0], missed_window=v.acted)
        return True
    if eid == 552 and v.status and b.chance(args[0] / 100):
        return bool(b.damage(u, v, args[1], '固定'))
    if eid == 605 and u.hp < v.hp:
        # Params 7[1], 8[0]. Read missing HP (416) as the user's, as on 38119.
        return bool(b.damage(u, v, (u.maxhp - u.hp) * args[2] // 100, '百分比'))
    if eid == 635 and b.steal(u, v):
        u.give('先制', 1, args[0], later=True)
        return True
    if eid == 655 and b.clear_stages(u, False):
        # Params 10[1], 9[0], then the six stats in param 0 order.
        b.change(v, *stage_change(args[2:]))
        return True
    if eid == 704:
        return bool(b.heal(u, u.maxhp if u.hp < args[1] else args[0]))
    if eid == 734 and not (v.up or v.down):
        return bool(b.heal(u, args[0]))
    if eid == 770 and v.status:
        return bool(b.heal(u, u.maxhp))
    if eid == 799:
        # Same EID as 32044. Compute both requests before applying healing.
        amount = u.maxhp * (2 if u.hp * args[1] < u.maxhp else 1) // args[0]
        healed = b.heal(u, amount)
        damage = b.damage(u, v, amount, '百分比')
        return bool(healed or damage)
    return False
