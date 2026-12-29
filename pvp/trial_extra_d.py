"""Rule-5 trial group D. Exact SeerAPI 4c7b35c4 signatures, no registration side effects.

The trial compiler owns source order, the learnset and tag checks, and the
ledger. Active listeners check the equipped source and its activation.
"""
from . import trial_extra_d_early as early, trial_extra_d_late as late
from .catalog import STAGES
from .peak_terms import stage_change
from .soul_fire import matches_status
from .terms import status_name
from .trial_extra_a_common import inflict
from .trial_hooks import eligible
from .trial_bindings import resolve


CLAUSES = {
    # 12010 has power 110 with a declared maximum of 40. Keep it unresolved.
    (10074, 9, (20, 80)): 'prepare',
    (10817, 9, (20, 150)): 'prepare',
    (16400, 9, (20, 210)): 'prepare',
    (11222, 32, (5,)): 'hit',
    (13116, 32, (3,)): 'hit',
    (16768, 32, (3,)): 'hit',
    (20083, 32, (5,)): 'hit',
    (20566, 32, (5,)): 'hit',
    (12359, 96, ()): 'prepare',
    (35068, 96, ()): 'prepare',
    (38237, 118, (0, 255)): 'prepare',
    (14903, 133, (100,)): 'hit',
    (35844, 147, (100, 8)): 'hit',
    (13177, 194, (6, 5, 3)): 'hit',
    (14482, 430, (0, 1)): 'hit',
    (28603, 449, (100, 5)): 'hit',
    (19269, 466, (200,)): 'hit',
    (36128, 466, (200,)): 'hit',
    (23771, 491, (2, 50)): 'hit',
    (33754, 544, ()): 'hit',
    (34776, 577, (5, -2)): 'hit',
    (24507, 590, (-1, -1, -1, -1, -1, -1, 50)): 'hit',
    (30132, 590, (-1, -1, -1, -1, -1, -1, 50)): 'hit',
    (32589, 604, (150, 300, 30, 300)): 'prepare',
    (36744, 604, (150, 300, 30, 300)): 'prepare',
    (37131, 604, (50, 150, 50, 150)): 'prepare',
    (37390, 628, (100,)): 'hit',
    (18197, 650, (2, 0, 0, 0, 0, 0)): 'verdict',
    (19291, 672, ()): 'verdict',
    (32590, 672, ()): 'verdict',
    (27932, 710, (4,)): 'hit',
    (37001, 751, (40,)): 'hit',
    (27018, 765, (3,)): 'hit',
    (34591, 765, (3,)): 'hit',
    (24729, 790, (3,)): 'hit',
    (35665, 844, (3,)): 'hit',
    (30788, 896, ()): 'hit',
    (37377, 917, (100, 4, 4)): 'hit',
    (33991, 968, (35, 0)): 'hit',
    (28210, 1009, (1,)): 'hit',
    (37301, 1046, (3,)): 'hit',
    (34592, 1132, (100, 300, 200, 400)): 'hit',
    (35283, 1152, (50,)): ('prepare', 'damage_bonus'),
    (33953, 1224, (2,)): 'hit',
    (35814, 1243, ()): 'priority',
    (31579, 1315, (50,)): 'prepare',
    (35646, 1362, (200,)): 'hit',
    (37084, 1581, (2, 200)): ('prepare', 'damage_bonus'),
    (37303, 1633, (100, 30)): 'hit',
    (38100, 1685, (10, 15, 20)): 'prepare',
    (35288, 1718, (100, 50)): ('prepare', 'damage_bonus'),
    (37302, 1807, ()): 'priority',
    (36669, 2026, (100, 8)): 'hit',
    (38147, 2361, (14,)): 'hit',
    **early.CLAUSES,
    **late.CLAUSES,
}
TAGS = {eid: 'iconInherent' if eid in (1243, 1315, 1807) else 'iconHit'
        for _, eid, _ in CLAUSES}
_GROUP = {eid: group for group in (early, late) for _, eid, _ in group.CLAUSES}


def compile_clause(sid, eid, args):
    # Python's bool and integral floats otherwise alias integer dictionary keys.
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    return CLAUSES.get((sid, eid, args))


def _active(b, u, sid, eid, args, phase):
    plan = resolve(compile_clause, TAGS, b.rules_version, sid, eid, args)
    return (eligible(b, u, phase) and sid in u.skills
            and (phase == plan or isinstance(plan, tuple) and phase in plan))


def _eligible(b, c, eid, args, phase):
    return (_active(b, c.user, c.id, eid, args, phase) and not c.bonus
            and b.enemy(c.user) is c.target and c.user.entries == c.user_entry
            and c.target.entries == c.target_entry
            and (c.bypass or not (c.invalid or c.missed))
            and c.allows(eid))


def priority(b, u, mid, eid, args):
    if not _active(b, u, mid, eid, args, 'priority'):
        return 0
    if eid == 1243 and b.enemy(u).down:
        return 1
    return 2 if eid == 1807 and u.down else 0


def prepare(b, c, eid, args):
    if not b._current_attack(c, c.user, c.target) or not _eligible(b, c, eid, args, 'prepare'):
        return False
    if eid == 818:
        return early.prepare(b, c, eid, args)
    u, v = c.user, c.target
    # Glossary 324. As on 10637, streak already includes this use.
    if eid in (9, 604):
        step, cap = args[-2:]
        base = b.rng.randint(*args[:2]) if eid == 604 else c.power
        power = min(cap, base + step * max(0, u.streak - 1))
        # 604 always rolls a new base, even when it lands on the same cap.
        triggered = eid == 604 or power != c.power
        c.power = power
        return triggered
    if eid == 96 and matches_status(b, v, '烧伤'):
        c.power *= 2
    elif eid == 118:
        c.power = b.rng.randint(*args)
    elif eid == 1315:
        # Glossaries 389/607. A separate critical source, preserving the
        # engine's ordinary roll on failure and any guaranteed critical hit.
        if (c.crit or u.value('必暴') or u.value('觉醒')
                or b.party[u.side].get('辛之印记', 0) >= b.turn):
            return False
        c.crit = b.chance(args[0] / 100)
        return c.crit
    elif eid == 1685:
        low, high, afflicted = args
        c.hits = b.rng.randint(low, afflicted if v.status else high)
    elif ((eid == 1152 and not u.up) or (eid == 1581 and v.hp * args[0] < v.maxhp)
          or (eid == 1718 and not c.first)):
        # Snapshot the condition once. The formula can be previewed repeatedly.
        c._trial_d_bonus = (eid, u.turn)
        if eid == 1718 and v.hp > u.hp:  # 325. Independent of the ordinary rate.
            c.multiplier *= 1 + args[1] / 100
    else:
        return False
    return True


def damage_bonus(b, u, v, sid, eid, args, c):
    if (not b._current_attack(c, u, v) or c.id != sid or not c.allows(eid)
            or not _active(b, u, sid, eid, args, 'damage_bonus')
            or getattr(c, '_trial_d_bonus', None) != (eid, u.turn)):
        return 0
    return args[1 if eid == 1581 else 0] / 100


def hit(b, c, eid, args):
    if not _eligible(b, c, eid, args, 'hit'):
        return False
    if eid in _GROUP:
        return _GROUP[eid].hit(b, c, eid, args)
    u, v = c.user, c.target
    if eid == 32:
        u.give('暴击率', args[0], 1 / 16, later=True)
    elif eid == 133 and matches_status(b, v, '烧伤'):
        return bool(b.damage(u, v, args[0], '固定'))
    elif (eid == 147 and not c.first) or (eid == 449 and v.down):
        return b.inflict(u, v, status_name(args[1]), chance=args[0] / 100)
    elif eid == 194:
        divisor = args[2] if status_name(args[1]) in v.status else args[0]
        return bool(b.heal(u, c.damage // divisor))
    elif eid == 430 and b.clear_stages(v):
        b.change(u, args[1], (STAGES[args[0]],))
    elif eid == 466:
        return bool(b.heal(u, args[0]))
    elif eid == 491:
        # Same timing as the standard 23771 in radiance.component.
        v.give('输出降低', args[0], args[1] / 100, missed_window=v.acted)
    elif eid == 544:
        return bool(b.cleanse(u, ('烧伤', '冻伤', '中毒')))
    elif eid == 577 and u.up:
        return b.change(v, args[1], (STAGES[args[0]],))
    elif eid == 590:
        amount, keys = stage_change(args[:-1])
        return b.change(v, amount * (2 if b.chance(args[-1] / 100) else 1), keys)
    elif eid == 628 and v.down:
        return bool(b.heal(u, c.damage * args[0] // 100))
    elif eid == 710 and b.clear_stages(u, False):
        u.give('免弱化', args[0], missed_window=v.acted)
    elif eid == 751:
        return bool(b.damage(u, v, v.hp * args[0] // 100, '百分比'))
    elif eid == 765:
        v.give('禁止强化', args[0], missed_window=v.acted)
    elif eid == 790:
        u.give('穿限', args[0], later=True)
    elif eid == 844 and not c.crit:
        return bool(b.drain(u, v, v.maxhp // args[0]))
    elif eid == 896:
        down = b.clear_stages(u, False)
        for key, amount in down.items():
            b.change(u, 2 * amount, (key,))
        return bool(down)
    elif eid in (917, 968):
        chance = args[0] * (2 if eid == 968 and c.first else 1) / 100
        # Glossary 319. Conversion to 星赐 is a failed application.
        if inflict(b, u, v, status_name(args[1]), chance=chance):
            return True
        return eid == 917 and bool(b.damage(u, v, u.maxhp // args[2], '百分比'))
    elif eid == 1009 and b.clear_stages(v):
        b.change(v, -args[0])
    elif eid == 1046 and not v.status:
        return bool(b.damage(u, v, v.maxhp // args[0], '百分比'))
    elif eid == 1132:
        bounds = args[:2] if u.up else args[2:]
        return bool(b.heal(u, b.rng.randint(*bounds)))
    elif eid == 1224 and b.purge(v):
        u.give('必暴', args[0], later=True)
    elif eid == 1362 and c.first:
        return bool(b.drain(u, v, args[0], '固定'))
    elif eid == 1633 and u.hp and v.hp:
        # Same exchange as 32339/529. Snapshot both ratios, then read the
        # resulting HP for the second line of 1633 (provisional ordering).
        mine = max(1, v.hp * u.maxhp // v.maxhp)
        theirs = max(1, u.hp * v.maxhp // u.maxhp)
        b.set_hp(u, mine, '交换体力比例')
        b.set_hp(v, theirs, '交换体力比例', src=u)
        if u.hp * v.maxhp > v.hp * u.maxhp:
            b.inflict(u, v, status_name(args[1]), chance=args[0] / 100)
    elif eid == 2026 and not v.status:
        return b.inflict(u, u, status_name(args[1]), chance=args[0] / 100)
    elif eid == 2361 and b.steal(u, v):
        # Removing a boost is already a successful steal (glossary 434).
        b.inflict(u, u, status_name(args[0]))
    else:
        return False
    return True


def verdict(b, c, eid, args, ko):
    # Glossary 327. Follow 66 and 31570/672 after defeat and revival checks.
    if not ko or not _eligible(b, c, eid, args, 'verdict'):
        return False
    if eid == 1663:
        return late.verdict(b, c, eid, args, ko)
    if eid == 650:
        return b.change(c.user, *stage_change(args))
    return bool(b.heal(c.user, c.user.maxhp))


def _event(phase):
    """Same source and phase checks for each secondary boolean callback."""
    def respond(b, u, v, sid, eid, args, *payload):
        if b.enemy(u) is not v or not _active(b, u, sid, eid, args, phase):
            return False
        return getattr(_GROUP[eid], phase)(b, u, v, sid, eid, args, *payload)

    return respond


opponent_use = _event('opponent_use')
opponent_used = _event('opponent_used')
used = _event('used')
missed = _event('missed')
on_attack = _event('on_attack')
defeated = _event('defeated')
turn_end = _event('turn_end')
boosts_cleared = _event('boosts_cleared')
after_damage = _event('after_damage')
enemy_entry = _event('enemy_entry')
leave = _event('leave')


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if (not _active(b, u, sid, eid, args, 'incoming_damage') or b.enemy(u) is not v
            or (c is not None and not b._current_attack(c, v, u))):
        return amount
    return late.incoming_damage(b, u, v, sid, eid, args, kind, amount, c)
