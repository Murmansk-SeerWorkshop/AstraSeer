"""Rule 11. Explicit multi-phase programs for SP and the four structures."""

from dataclasses import replace

from . import soul_group_c_late as constructs

RULES = {
    2150: ('iconHit', 'hit', {28725: ()}),
    2151: ('iconHit', 'hit', {28726: ()}),
    2155: ('iconComp', ('priority', 'prepare', 'hit'), {37358: ()}),
    2153: ('iconInherent', ('prepare', 'hit', 'damage_bonus'), {37358: ()}),
    2154: ('iconHit', 'hit', {28724: (), 37355: (), 37356: (), 37358: ()}),
    2603: ('iconInherent', 'prepare', {38624: ()}),
    2604: ('iconInherent', 'prepare', {38625: ()}),
    2605: ('iconInherent', ('allow_zero_pp', 'use', 'prepare'), {38626: ()}),
    2570: ('iconHit', 'invalid', {38624: ()}),
}
TAGS = {eid: row[0] for eid, row in RULES.items()}

# Tags alone do not determine these clocks. The compiler only accepts these
# reviewed sequences for the exact owner skill plus its validated arguments.
PHASES = {
    (37345, 1509, (1, 1)): ('hit', 'invalid'),
    (37316, 2170, ()): ('priority', 'sure_hit'),
    (37319, 2170, ()): ('priority', 'sure_hit'),
    (38085, 2339, ()): ('hit', 'priority', 'prepare'),
    (38147, 2358, ()): ('allow_zero_pp', 'prepare'),
    (38148, 2359, ()): ('allow_zero_pp', 'use'),
    (38373, 2474, ()): ('use', 'sure_hit'),
    (29339, 2474, ()): ('use', 'sure_hit'),
    (29340, 2474, ()): ('use', 'sure_hit'),
    (38374, 2474, ()): ('use', 'sure_hit'),
    (38375, 2474, ()): ('use', 'sure_hit'),
    (29193, 2370, (1,)): ('hit', 'invalid'),
    (31791, 1325, ()): ('prepare',),
    (29015, 2288, ()): ('invalid',),
    (37876, 2288, ()): ('invalid',),
    (38079, 2205, ()): ('prepare',),
    (38424, 2331, ()): ('hit',),
    (38426, 2504, ()): ('hit',),
    (38451, 2524, ()): ('prepare',),
    (38461, 2539, ()): ('allow_zero_pp',),
    (36058, 1465, (1,)): ('prepare', 'hit'),
    (35909, 1810, ()): ('priority',),
    (36689, 1810, ()): ('priority',),
    (36589, 1881, ()): ('prepare',),
    (28390, 2043, ()): ('priority',),
    (28384, 2051, ()): ('missed',),
    (38370, 2463, ()): ('enter', 'finish'),
    (29246, 2394, ()): ('invalid',),
    (29246, 2395, ()): ('enter', 'opponent_use', 'on_attack', 'incoming_damage'),
    (29330, 2441, ()): ('reflect_status', 'damage_bonus'),
    (38523, 2569, ()): ('use',),
    (28166, 1889, (100, 7, 200)): ('hit', 'invalid'),
    (36842, 2072, ()): ('priority', 'sure_hit'),
    (36846, 2072, ()): ('priority', 'sure_hit'),
    (37247, 2072, ()): ('priority', 'sure_hit'),
    (38064, 2190, (9,)): ('enter',),
    (38186, 2190, (10,)): ('enter',),
    (29245, 2190, (12,)): ('enter',),
    (28764, 2190, (2,)): ('enter',),
    (37429, 2190, (1,)): ('enter',),
    (37464, 2202, (3,)): ('prepare', 'hit'),
    (38273, 2273, (99, 30)): ('priority', 'hit'),
    (37860, 2273, (100, 10)): ('priority', 'hit'),
    (38525, 2556, ()): ('enter', 'turn_end'),
    (29446, 2559, ()): ('enter',),
    (20571, 21, (2, 3, 3)): ('hit', 'on_attack'),
    (20003, 41, (5, 5)): ('hit', 'incoming_damage'),
    (20360, 41, (5, 5)): ('hit', 'incoming_damage'),
    (22410, 136, (4,)): ('missed',),
    (34694, 539, ()): ('priority', 'prepare'),
    (37963, 539, ()): ('priority', 'prepare'),
    (36704, 539, ()): ('priority', 'prepare'),
    (38455, 2526, ()): ('enter', 'action_end'),
    (37087, 2079, ()): ('priority', 'prepare'),
    (36878, 2079, ()): ('priority', 'prepare'),
    (38248, 2401, ()): ('prepare', 'hit'),
    (37358, 2155, ()): ('priority', 'prepare', 'hit'),
    (37358, 2153, ()): ('prepare', 'hit', 'damage_bonus'),
    (38624, 2570, ()): ('invalid',),
    (38626, 2605, ()): ('allow_zero_pp', 'use', 'prepare'),
}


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
    if eid == 2155 and constructs._structures(u) < 2:
        return -1
    return 0


def allow_zero_pp(b, u, v, sid, eid, args, mid):
    return eid == 2605 and mid == sid and u.element == '神灵'


def use(b, u, v, sid, eid, args, c):
    if (
        eid == 2605
        and sid == c.id
        and u.soul == 2162
        and u.element != '神灵'
        and b.party[u.side].get('神魂之器', 0).bit_count() > 1
    ):
        # A simulated lethal event has no numerical loss to charge back.
        if b.override_element(u, '神灵'):
            b.party[u.side]['神魂之器'] >>= 1
            b.note(u, '神念净世斩·视为致死，移除末项记录')
            return True
    return False


def prepare(b, c, eid, args):
    u = c.user
    if eid in (2603, 2604, 2605) and u.element == '神灵':
        c.move = replace(c.move, element='神灵')
        if eid == 2604:
            c.ignore_reduction = 1
        return True
    if eid == 2155 and constructs._structures(u) >= 2:
        c.ignore_positive_defense = True
        c.project_attack = True
        return True
    if eid == 2153 and u.charges['构造IV']:
        c.construct_power = True
        return True
    return False


def damage_bonus(b, u, v, sid, eid, args, c):
    return 0.5 if sid == c.id and eid == 2153 and getattr(c, 'construct_power', False) else 0


def invalid(b, c, eid, args):
    if eid == 2570 and c.invalid:
        purged = b.purge(c.target)
        return bool(b.heal(c.user, c.user.maxhp) or purged)
    return False


def _refund(b, c):
    if c.pp_before_use is not None and getattr(c, 'paid', 0):
        return bool(b.pp(c.user, c.paid, [c.pp_slot]))
    return False


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2150 and c.first:
        v.charges['构造降伤'] = 1
        return True
    if eid == 2151 and c.first:
        return _refund(b, c)
    if eid == 2153:
        changed = False
        if u.charges['构造I']:
            changed |= b.purge(v)
        if u.charges['构造II']:
            v.charges['构造降伤'] = 1
            changed = True
        if u.charges['构造III']:
            changed |= _refund(b, c)
        return changed
    if eid == 2154 and v.hp and u.hp:
        constructs.extra_action(b, u, v)
        return True
    if eid == 2155 and constructs._structures(u) < 2:
        return bool(b.drain(u, v, v.maxhp // 3))
    return False
