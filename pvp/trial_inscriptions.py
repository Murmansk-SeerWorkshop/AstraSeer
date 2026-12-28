"""Rule 11. Equipped effects which replace specific clauses of the owner's soul."""

from .soul_arrivals import carries

RULES = {
    2394: ('iconInherent', 'invalid', {29246: ()}),
    2395: ('iconInherent', ('enter', 'opponent_use', 'on_attack', 'incoming_damage'), {29246: ()}),
    2441: ('iconInherent', ('reflect_status', 'damage_bonus'), {29330: ()}),
    2569: ('iconInherent', 'use', {38523: ()}),
}
TAGS = {eid: row[0] for eid, row in RULES.items()}


def compile_clause(sid, eid, args):
    if (
        type(eid) is int
        and type(sid) is int
        and type(args) is tuple
        and all(type(n) is int for n in args)
        and eid in RULES
    ):
        _, phases, signed = RULES[eid]
        if signed.get(sid) == args:
            return phases


# Text search within the signed pool, excluding references to the search itself.
# Generic 瞬杀 traits and text-bearing soul marks are independent contributions.
_INSTANT = frozenset((744, 951, 1901, 1940, 1973, 2144))


def ice_sources(b, u, mid):
    if b.rules_version < 11 or mid != 38523 or not u.trial_only or not carries(u, mid, 2569, ()):
        return 0
    return sum((p.soul in _INSTANT) + ('瞬杀' in p.traits) for p in b.teams[1 - u.side])


def use(b, u, v, sid, eid, args, c):
    if c.id == sid and u.soul == 2141 and ice_sources(b, u, sid):
        from .soul_group_d_late import _ice_verdict

        _ice_verdict(b, u, v)
        return True
    return False


def reflect_status(b, u, v, sid, eid, args, name):
    return name in ('睡眠', '疲惫')


def wake(u, name):
    if u.soul in (804, 1736) and name in ('睡眠', '疲惫') and carries(u, 29330, 2441, ()):
        u.charges['梦中转攻'] = 1
        if reduction := u.temp.pop('魔君减伤', 0):
            u.temp['梦中增伤'] = reduction


def damage_bonus(b, u, v, sid, eid, args, c):
    return u.temp['梦中增伤']


def enter(b, u, v, sid, eid, args):
    u.charges['符文替换'] = 1
    return True


def rune(u):
    # Glossary 450, a single three-turn effect shared by the two triggers.
    u.give('符文咒印', 3, removable=False)
    return True


def invalid(b, c, eid, args):
    return rune(c.user)


def opponent_use(b, u, v, sid, eid, args, c):
    if not c.move.attack and u.value('符文咒印'):
        u.effects.pop('符文咒印')
        c.invalid = True
        return True
    return False


def on_attack(b, u, v, sid, eid, args, c):
    if u.value('符文咒印'):
        u.effects.pop('符文咒印')
        b.damage(u, v, c.damage, '真实', reflected=True, reason='符文咒印')
        return True
    return False


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if kind == '攻击' and u.soul == 1016 and u.charges['符文替换'] and u.hp < v.hp:
        return amount // 2
    return amount
