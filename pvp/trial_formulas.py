"""Trial programs for signed rule-11 conditionals and round effects."""

from .soul_fracture import scatter
from .terms import status_name
from .trial_extra_a_common import clear_pp, inflict
from .trial_extra_i_common import acted, active, arm, key

RULES = {
    2419: ('iconHit', 'hit', {38284: ()}),
    1642: ('iconHit', 'hit', {34807: (100, 2)}),
    1643: ('iconHit', 'hit', {34807: (100,)}),
    1644: ('iconHit', ('hit', 'opponent_use'), {27453: (4, 2, 1)}),
    1646: ('iconHit', 'hit', {27454: (1,)}),
    1648: ('iconHit', 'hit', {34811: (25,)}),
    1649: ('iconHit', ('prepare', 'hit'), {34812: (20, 2, 10, 2)}),
    1650: ('iconHit', 'hit', {34812: (100, 1, 2, 1)}),
    1654: ('iconHit', 'verdict', {34812: (1,), 38596: (1,)}),
    1795: ('iconHit', 'prepare', {35826: (5, 1)}),
    1711: ('iconHit', 'hit', {35826: (100, 30)}),
    1231: ('iconHit', 'hit', {27941: (100, 6, 3)}),
    1796: ('iconHit', 'hit', {35830: (30, 3)}),
    1797: ('iconHit', 'verdict', {35830: (1,)}),
    1125: ('iconHit', ('hit', 'on_attack'), {28288: (3, 2), 29143: (3, 2)}),
    1693: ('iconHit', ('hit', 'use'), {27997: (4, 3, 300), 28288: (4, 3, 300), 29537: (3, 3, 200)}),
    1964: ('iconInherent', 'priority', {36558: ()}),
    1934: ('iconHit', 'prepare', {36944: (20,), 36558: (30,)}),
    1965: ('iconHit', ('hit', 'verdict'), {36559: (30,)}),
    1798: ('iconHit', ('hit', 'turn_end'), {35831: (100, 23, 1), 36559: (100, 8, 1)}),
    1169: (
        'iconHit',
        ('prepare', 'after_turn'),
        {
            35683: (100,),
            35831: (100,),
            36312: (100,),
            36589: (100,),
            36627: (100,),
            37113: (100,),
            38131: (100,),
        },
    ),
    2403: ('iconHit', 'hit', {29252: (100, 28, 2, 2)}),
    2405: ('iconHit', 'hit', {38246: (1, 100, 10, 28)}),
    1070: ('iconInherent', 'priority', {30620: (), 36790: ()}),
    1532: ('iconInherent', 'prepare', {33893: ()}),
    1533: ('iconHit', 'hit', {33894: (350,), 35611: (250,)}),
    1534: ('iconHit', 'hit', {33894: ()}),
    1536: ('iconHit', 'hit', {27021: (1,)}),
    1956: ('iconInherent', 'priority', {37472: (), 38433: ()}),
    1680: ('iconHit', 'hit', {36847: (250,), 38433: (200,)}),
    2253: ('iconHit', 'hit', {28941: (100, 226)}),
    2624: ('iconHit', 'hit', {38662: ()}),
    2404: ('iconHit', 'prepare', {38245: (90, 150)}),
    768: ('iconHit', 'hit', {36842: (200,), 37111: (200,), 38245: (300,)}),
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


def priority(b, u, mid, eid, args):
    v = b.enemy(u)
    if eid == 1956:
        return int(not v.status)
    if eid == 1964:
        return int(bool(u.memory['凯旋预言']))
    if eid == 1070:
        return int(bool(v.down))
    return 0


def prepare(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1649:
        c.fracture_double = b.chance((args[0] + args[2] * v.memory['致命裂痕']) / 100)
        if c.fracture_double:
            c.multiplier *= args[1]
        return c.fracture_double
    if eid == 1795:
        c.hits = args[0] + args[1] * min(3, u.memory['堕恶神祇'])
        return True
    if eid == 1934:
        fallen = sum(int(not p.hp and not p.reserve) + p.memory['咽咎尸骸'] for p in b.members(u.side))
        c.multiplier *= 1 + args[0] * fallen / 100
        return bool(fallen)
    if eid == 1169 and u.status:
        c.multiplier *= 1 + args[0] / 100
        u.temp[key(c.id, eid)] = 1
        return True
    if eid == 1532:
        layers = min(3, v.memory['神印'])
        if layers:
            return clear_pp(b, v, layers)
        c.crit = True
        return True
    if eid == 2404 and v.hp * 100 > v.maxhp * args[0]:
        c.power = c.power * (100 + args[1]) // 100
        return True
    return False


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2419:
        from .soul_fire import cleanse

        return cleanse(b, u, v)
    if eid == 1642 and b.clear_stages(v):
        if b.chance(args[0] / 100):
            scatter(b, [v], args[1])
        return True
    if eid == 1643 and v.memory['致命裂痕']:
        return bool(b.damage(u, v, args[0] * v.memory['致命裂痕'], '真实'))
    if eid == 1644:
        u.give(key(c.id, eid), args[0], c.id, missed_window=acted(v))
        return True
    if eid == 1646:
        return b.change(u, args[0] * (2 if v.memory['致命裂痕'] else 1))
    if eid == 1648:
        n = u.maxhp * args[0] // 100
        loss = b.damage(u, v, n, '真实' if v.memory['致命裂痕'] else '百分比')
        return bool(b.heal(u, n) or loss)
    if eid == 1649 and not getattr(c, 'fracture_double', True):
        v.give('封属', args[3], missed_window=acted(v))
        return True
    if eid == 1650 and b.chance(args[0] / 100):
        return scatter(b, [v], args[1] + (args[3] if v.memory['致命裂痕'] >= args[2] else 0))
    if eid == 1711:
        if b.clear_stages(u, positive=False):
            inflict(b, u, v, status_name(args[1]), chance=args[0] / 100)
            return True
    if eid == 1231:
        return inflict(b, u, v, status_name(args[1]), chance=args[0] / 100, later=acted(v)) or bool(
            b.damage(u, v, v.maxhp // args[2], '百分比')
        )
    if eid == 1796:
        kind = '真实' if u.memory['堕恶神祇'] >= args[1] else '百分比'
        return bool(b.damage(u, v, v.maxhp * args[0] // 100, kind))
    if eid == 1125:
        u.give('强制落空', args[0], c.id, missed_window=acted(v))
        return True
    if eid == 1693:
        return arm(b, u, c.id, eid, args[0])
    if eid == 1798:
        return arm(b, u, c.id, eid, 1, later=True)
    if eid == 1965:
        amount = sum(p.maxhp - p.hp for p in b.members(u.side) if p.hp) * args[0] // 100
        c.triumph = bool(u.memory['凯旋预言'])
        return bool(amount and b.damage(u, v, amount, '真实' if c.triumph else '百分比'))
    if eid == 2403:
        from .soul_ryze import bind

        return bind(b, u, v, args)
    if eid == 2405:
        if not b.change(v, -args[0]):
            b.party[v.side]['刹那天迁'] = 1
        return True
    if eid == 1536:
        return b.change(u, args[0] * (2 if v.memory['神印'] else 1))
    if eid == 1533 and c.raw < args[0]:
        # 4399 guide 907369. Whether barriers affect the basis is unverified.
        return bool(b.damage(u, v, (args[0] - c.raw) * 6 // 5, '真实'))
    if eid == 1534:
        # 399/401. A new exile covers the next voluntary decision.
        exiles = [
            p for p in b.members(v.side) if p is not v and p.hp and p.marks.get('放逐操作回合', 0) >= b.turn
        ]
        return bool(b.pp(b.rng.choice(exiles) if exiles else v, -1))
    if eid == 1680 and not v.status:
        return bool(b.damage(u, v, args[0], '真实'))
    if eid == 2253 and v.hp:
        return bool(b.element_damage(u, v, abs(u.hp - v.hp) * args[0] // 100, '虚空'))
    if eid == 2624:
        u.give('变天机', u.charges['洞天机'] + 1)
        u.charges['洞天机'] = 0
        return True
    if eid == 768 and v.status:
        return bool(b.damage(u, v, args[0] * len(v.status), '固定'))
    return False


def use(b, u, v, sid, eid, args, c):
    if eid == 1693 and active(b, u, sid, eid):
        immune = b.immune(v, '百分比')
        loss = b.damage(u, v, v.maxhp // args[1], '百分比')
        if immune and v.hp:
            loss += b.damage(u, v, args[2], '真实')
        return bool(loss)
    return False


def verdict(b, c, eid, args, ko):
    u, v = c.user, c.target
    if eid == 1654 and ko:
        b.party[v.side]['首招附加失效'] = args[0]
        return True
    if eid == 1797 and ko and not v.hp:
        u.memory['堕恶重置'] = min(3, u.memory['堕恶重置'] + args[0])
        return True
    if eid == 1965 and ko and not v.hp and getattr(c, 'triumph', False):
        ally = min((p for p in b.members(u.side) if p is not u and p.hp), key=lambda p: p.hp, default=None)
        if ally:
            gain = b.heal(ally, ally.maxhp)
            return bool(b.pp(ally, 99) or gain)
    return False


def on_attack(b, u, v, sid, eid, args, c):
    if eid == 1125 and u.value('强制落空') == sid:
        v.give('封属', args[1], later=True)
        return True
    return False


def turn_end(b, u, v, sid, eid, args):
    if eid == 1798 and v.hp and active(b, u, sid, eid):
        if v.temp['使用过攻击'] or not inflict(b, u, v, status_name(args[1]), chance=args[0] / 100, later=True):
            v.charges['封属'] = max(args[2], v.charges['封属'])
        return True
    return False


def after_turn(b, u, v, sid, eid, args):
    if eid == 1169 and u.temp.pop(key(sid, eid), None):
        return bool(b.cleanse(u))
    return False


def opponent_use(b, u, v, sid, eid, args, c):
    if eid == 1644 and c.move.attack and active(b, u, sid, eid):
        from .trial_extra_g_common import random_statuses

        return random_statuses(b, u, v, args[1]) or scatter(b, [v], args[2])
    return False
