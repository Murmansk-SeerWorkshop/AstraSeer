"""Rule-5 trial group J. Reviewed SeerAPI 4c7b35c4 rows only.

The caller validates the learnset, orders clauses, gates the attack phases
and logs triggers. Equipped listeners still require their own active source.
"""
from dataclasses import replace
from sys import float_info

from . import trial_extra_j_damage as damage, trial_extra_j_order as order, trial_extra_j_rage as rage
from .catalog import STAGES, effectiveness
from .state import Cast
from .terms import status_name
from .trial_hooks import eligible
from .trial_bindings import resolve


CLAUSES = {
    **order.CLAUSES,
    **damage.CLAUSES,
    **rage.CLAUSES,
    (17226, 127, (100, 2)): ('hit', 'incoming_damage'),
    (27981, 127, (100, 3)): ('hit', 'incoming_damage'),
    (24506, 576, (3, 300)): 'hit',
    (27579, 576, (4, 300)): 'hit',
    (37812, 624, (2, 200)): 'hit',
    (31057, 696, (30, 10, 100)): 'prepare',
    (34778, 696, (20, 20, 100)): 'prepare',
    (37513, 802, (5,)): 'hit',
    (34596, 810, (20,)): ('prepare', 'hit'),
    (38549, 811, ()): 'hit',
    (25501, 850, (3, 50)): ('hit', 'start', 'incoming_damage'),
    (29345, 871, (3, 250)): 'hit',
    (32177, 871, (2, 280)): 'hit',
    (31350, 1043, (1,)): 'hit',
    (38540, 1043, (2,)): 'hit',
    (31116, 1242, (20, 5, 15, 6)): ('prepare', 'hit'),
    (33462, 1242, (20, 2, 10, 3)): ('prepare', 'hit'),
    (27637, 1265, (1, 50)): 'hit',
    (31346, 1265, (1, 50)): 'hit',
    (38539, 1265, (1, 50)): 'hit',
    (37218, 1287, (1, 50)): 'hit',
    (27926, 1469, (3, 30)): 'hit',
    (28601, 1469, (3, 30)): 'hit',
    (28835, 1469, (3, 30)): 'hit',
    (27925, 1792, (150,)): 'hit',
    (36669, 1840, (100,)): ('prepare', 'damage_bonus'),
    (38625, 1840, (100,)): ('prepare', 'damage_bonus'),
    (37383, 1897, (2, 200, 2, 50)): 'hit',
    (29158, 1984, (2, 50)): ('hit', 'incoming_damage'),
    (38225, 1984, (2, 50)): ('hit', 'incoming_damage'),
    (38148, 2222, (20,)): ('prepare', 'damage_bonus'),
    (38526, 2352, (100,)): ('prepare', 'damage_bonus'),
    (38372, 2458, ()): ('prepare', 'invalid'),
    (38372, 2459, (1, 150)): 'hit',
    (38420, 2492, (2,)): 'hit',
    (29371, 2495, (26,)): ('hit', 'after_turn'),
    (38423, 2500, ()): ('prepare', 'used'),
    (38421, 2501, ()): 'invalid',
    (38419, 2505, (15, 170, 4, 1)): 'hit',
    (38677, 2638, ()): 'priority',
    (38678, 2653, ()): 'hit',
}
TAGS = {eid: 'iconInherent' if eid in (1860, 2000, 2028, 2458, 2500, 2501, 2638) else 'iconHit'
        for _, eid, _ in CLAUSES}
_REDUCTION = '攻击额外减伤来源'
_ELEMENTS = ('自然', '光', '冰', '超能', '神灵')
_FREEZE = '偕行世界的尽头·冰封次数'
_UNHURT = '白皑之纷争·未受攻击伤害回合'


def compile_clause(sid, eid, args):
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    return CLAUSES.get((sid, eid, args))


def _active(b, u, sid, eid, args, phase):
    plan = resolve(compile_clause, TAGS, b.rules_version, sid, eid, args)
    return (eligible(b, u, phase) and sid in u.skills
            and (plan == phase or isinstance(plan, tuple) and phase in plan))


def priority(b, u, mid, eid, args):
    if not _active(b, u, mid, eid, args, 'priority'):
        return 0
    if eid in (1860, 2000):
        return order.priority(b, u, mid, eid, args)
    return int(u.maxhp > b.enemy(u).hp)


def sure_hit(b, u, mid, eid, args):
    return bool(_active(b, u, mid, eid, args, 'sure_hit') and order.sure_hit(b, u, mid, eid, args))


def prepare(b, c, eid, args):
    u, v = c.user, c.target
    if (not _active(b, u, c.id, eid, args, 'prepare') or not v.hp or not b._current_attack(c, u, v)
            or not c.allows(eid)):
        return False
    if eid == 2654:
        return rage.prepare(b, c)
    if eid == 696:
        # Same curve as 32045. The engine counted this use before prepare.
        # Only this cast's critical roll changes, never the cached panel.
        base, step, cap = args
        bonus = min(cap, base + step * max(0, u.uses[c.id] - 1))
        c.move = replace(c.move, crit=c.move.crit + bonus / 100)
        return True
    if eid == 810:
        power = c.power
        c.power = max(0, power - args[0] * u.memory['天叩命中' if c.id == 38272 else '怒霆狂劈命中'])
        return c.power != power
    if eid == 1242:
        chance, multiple, extra, improved = args
        retry = bool(c.user.charges[f'{c.id}·下次翻倍提升'])
        success = b.chance((chance + (extra if retry else 0))/100)
        c._trial_1242 = (c.id, u.turn, success)
        if success:
            c.multiplier *= improved if retry else multiple
        return success
    if eid in (1840, 2222, 2352):
        if eid == 2222 and v.hp != v.maxhp:
            return False
        # Strike rolls the critical hit after preparation. Only this attack
        # may consume the additive bonus, even on a repeated formula query.
        c._trial_j_bonus = (eid, u.turn)
        return True
    if eid == 2458:
        from . import monica

        # 38372 has no 760 or type replacement. Its weak matchups use the
        # same selected coefficient as power_and_type, before 1163 is dealt.
        factor = monica.factor(b, c, effectiveness(c.move.element, v.element))
        if not 0 < factor < 1:
            return False
        u.give('千铭粉伤', 1, 1 - factor, removable=False)
        c._trial_j_weak = u.effects['千铭粉伤']
        return True
    if eid == 2500:
        from . import monica

        # 38423 is already divine. The one-shot selector in power_and_type
        # changes only its matchup, retaining its own element for STAB.
        # Opposing optimum selectors cancel to the current types (489).
        if u.charges['择系']:
            return False
        element = (c.move.element if monica.protects(b, v) else
                   max(_ELEMENTS, key=lambda k: effectiveness(k, v.element)))
        c._trial_j_element = (element, u.turn)
        u.marks['择系'] = element
        u.charges['择系'] = 1
        return True
    return False


def damage_bonus(b, u, v, sid, eid, args, c):
    if (not _active(b, u, sid, eid, args, 'damage_bonus') or not b._current_attack(c, u, v)
            or c.id != sid or not c.allows(eid) or getattr(c, '_trial_j_bonus', None) != (eid, u.turn)
            or (eid == 1840 and not c.crit)):
        return 0
    return args[0] * (2 if eid == 2352 and v.status else 1) / 100


def _exchange(b, u, v, count, percent):
    from . import passives

    # 315, 367. Swap the lower levels, then check both conditions separately
    # on the resulting state, including when there was nothing to swap.
    swapped = False
    for key in STAGES:
        if u.stages[key] < v.stages[key]:
            u.stages[key], v.stages[key] = v.stages[key], u.stages[key]
            swapped = True
    if swapped:
        passives.on_stage_change(b, v)
    if v.down:
        u.charges['免攻'] = max(u.charges['免攻'], count)
    if u.up:
        u.give('增伤', 1, percent / 100, later=True)
    return bool(swapped or v.down or u.up)


def _clear_protection(b, u, v, turns):
    # Glossaries 111/112. Count the two kinds separately across both fronts.
    # A cover disappearing also runs effects such as 37193's PP restoration.
    shields = b.clear_shield(u) + b.clear_shield(v)
    covers = b.clear_cover(u) + b.clear_cover(v)
    if shields and shields == covers:
        v.give('禁换', turns, later=True)
        v.give('封属', turns, missed_window=v.acted)
    return bool(shields or covers)


def _landed(b, c, eid, args, phase):
    u, v = c.user, c.target
    return (_active(b, u, c.id, eid, args, phase) and not c.bonus
            and (c.bypass or not (c.invalid or c.missed or c.hit_muted))
            and b.enemy(u) is v and u.entries == c.user_entry and v.entries == c.target_entry)


def verdict(b, c, eid, args, ko):
    return bool(_landed(b, c, eid, args, 'verdict') and damage.verdict(b, c, eid, args, ko))


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if not _landed(b, c, eid, args, 'hit'):
        return False
    if eid in (81, 694):
        return order.hit(b, c, eid, args)
    # Glossary 313, matching fx.ON_ACTION for defensive turn effects.
    elif eid == 127:
        if not b.chance(args[0] / 100):
            return False
        u.give('受伤减半', args[1], c.id, missed_window=v.acted)
    elif eid == 576:
        u.give('免小伤', *args, missed_window=v.acted)
    elif eid == 624:
        if not b.clear_stages(v):
            return False
        u.give('抵减', *args, missed_window=v.acted)
    elif eid == 802:
        u.give('免控制类异常', args[0], missed_window=v.acted)
    elif eid == 810:
        # A hit reduces subsequent casts, even when a shield took all damage.
        u.memory['天叩命中' if c.id == 38272 else '怒霆狂劈命中'] += 1
    elif eid == 811:
        # Same snapshot as 31896, before any further damage this turn.
        if not u.temp['造成攻击伤害']:
            return False
        u.charges['抵减'] = u.temp['造成攻击伤害']
    elif eid == 850:
        u.give('源生战力', args[0], c.id, later=v.acted)
        start(b, u, v, c.id, eid, args)
    elif eid in (855, 1068):
        return damage.hit(b, c, eid, args)
    elif eid == 871:
        u.give('最低伤害', *args, later=True)
    elif eid == 1043:
        if not b.reverse_down(u):
            return False
        u.give('转化', args[0], missed_window=v.acted)
    elif eid == 1242:
        # Only a landed roll advances the retry. Repeated failures renew the
        # same next-use bonus instead of accumulating more percentage points.
        sid, turn, success = getattr(c, '_trial_1242', (None, None, None))
        if sid != c.id or turn != u.turn or c.invalid or c.missed:
            return False
        key = f'{sid}·下次翻倍提升'
        if success:
            return u.spend(key)
        u.charges[key] = 1
    elif eid in (1265, 1287):
        if eid == 1287 and not b.steal(u, v):
            return False
        if eid == 1287 and args[1] == 70:
            u.charges['下次攻击七成'] = args[0]
            return True
        # Both original signatures use the existing attack-only 50% charge.
        u.charges['下次攻击减伤'] = max(u.charges['下次攻击减伤'], args[0])
    elif eid == 1469:
        # Same effect as 38391 in blade.py. Starts before the next clause
        # (notably 28835 / 57), and only scales fixed and percentage damage.
        u.give('千铭粉伤', args[0], args[1]/100)
    elif eid == 1792:
        # Slot 4. As for 1327, the shield matches actual HP loss. Use the
        # non-stacking rule of glossary 145, retaining a larger existing shield.
        amount = args[0] if b.effective_shield(u) else 2 * args[0]
        lost = b.element_damage(u, v, amount, '光暗影', reason='圣临巡礼')
        if lost and u.hp and b.front(u.side) is u and u.entries == c.user_entry:
            u.shield = max(u.shield, lost)
        return bool(lost)
    elif eid == 1897:
        # The two formatted conditions are siblings. Check boosts before
        # removal so success cannot accidentally also grant heal reduction.
        if not v.up:
            v.give('受疗降低', *args[2:], missed_window=v.acted)
        elif b.clear_stages(v):
            v.give('输出上限', *args[:2], missed_window=v.acted)
        else:
            return False
    elif eid == 1984:
        u.give(_REDUCTION, args[0], c.id, missed_window=v.acted)
    elif eid == 2459:
        return _exchange(b, u, v, *args)
    elif eid == 2492:
        return _clear_protection(b, u, v, args[0])
    elif eid == 2495:
        if u.turn <= 1 or u.charges[_UNHURT] != u.turn - 1:
            return False
        amount = u.maxhp * args[0] // 100
        u.shield += amount
        u.cover += amount
        return bool(amount)
    elif eid == 2505:
        code, step, stat, count = args
        # Count attempts including immunity. reset_field clears this counter.
        if not v.hp or u.charges[_FREEZE] >= u.stat(STAGES[stat]) // step * count:
            return False
        u.charges[_FREEZE] += 1
        return b.inflict(u, v, status_name(code))
    elif eid == 2653:
        if not b.purge(v):
            return False
        b.pp(u, 99)
    elif eid in (2654, 2655):
        return rage.hit(b, c, eid, args)
    else:
        return False
    return True


def invalid(b, c, eid, args):
    u, v = c.user, c.target
    if (not _active(b, u, c.id, eid, args, 'invalid') or not c.invalid or c.bonus
            or b.enemy(u) is not v or c.user_entry != u.entries or c.target_entry != v.entries):
        return False
    if eid == 2458:
        # A late critical block invalidates the attack after prepare.
        if '千铭粉伤' not in u.effects or u.effects['千铭粉伤'] is not getattr(c, '_trial_j_weak', None):
            return False
        del u.effects['千铭粉伤']
        return True
    if not v.hp:
        return False
    # Only repeat the damage calculation. No PP cost, hit, use or second
    # invalidation hook. Ordinary defenses still apply to this strike.
    spa = u.stat('spa')
    doubles = spa // 260
    # Reject unrepresentable custom panels before an unbounded shift.
    # base_damage multiplies by the matchup, STAB, crit and roll before
    # division. Bound the numerator without truncating any legal doubling.
    if doubles + (42 * c.move.power * spa * 12 * 255).bit_length() >= float_info.max_exp:
        return False
    power = c.move.power << doubles
    b.strike(Cast(u, v, c.move, c.first, power=power))
    return True


def used(b, u, v, sid, eid, args, c):
    if not _listener(b, u, v, sid, eid, args, 'used'):
        return False
    if eid in (2654, 2655):
        return rage.used(b, u, v, sid, eid, args, c)
    if (c is None or c.id != sid or c.user is not u
            or c.user_entry != u.entries or '择系' not in u.marks
            or (u.marks['择系'], u.turn) != getattr(c, '_trial_j_element', None)):
        return False
    del u.marks['择系']
    u.charges.pop('择系', None)
    return True


def _listener(b, u, v, sid, eid, args, phase):
    return b.enemy(u) is v and _active(b, u, sid, eid, args, phase)


def enter(b, u, v, sid, eid, args):
    return _listener(b, u, v, sid, eid, args, 'enter') and rage.observe_charges(u)


def after_damage(b, u, v, sid, eid, args, kind, loss, c, reflected):
    if not _listener(b, u, v, sid, eid, args, 'after_damage'):
        return False
    return damage.after_damage(b, u, v, sid, eid, args, kind, loss, c, reflected)


def lethal_damage(b, u, v, sid, eid, args, kind, amount, c):
    if not _listener(b, u, v, sid, eid, args, 'lethal_damage'):
        return amount
    return damage.lethal_damage(b, u, v, sid, eid, args, kind, amount, c)


def after_turn(b, u, v, sid, eid, args):
    # As for 1801/1802, only observe actual attack loss after conversion and
    # shields. Leaving clears this history. A landed 29371 is still required.
    if _listener(b, u, v, sid, eid, args, 'after_turn'):
        if u.temp['技能承伤']:
            u.charges.pop(_UNHURT, None)
        else:
            u.charges[_UNHURT] = u.turn
    return False


def start(b, u, v, sid, eid, args):
    # Roll once per active turn, caching failure too. A refresh or another
    # damage segment must neither reroll nor add a second purgeable effect.
    if (not _listener(b, u, v, sid, eid, args, 'start')
            or u.value('源生战力') != sid or u.temp['源生免伤入场'] == u.entries):
        return False
    u.temp['源生免伤入场'] = u.entries
    u.temp['源生免伤'] = b.chance(args[1] / 100)
    return u.temp['源生免伤']


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if not _listener(b, u, v, sid, eid, args, 'incoming_damage'):
        return amount
    if c is not None and not b._current_attack(c, v, u):
        return amount
    # Glossary 322: true damage is not reducible.
    if eid == 127 and u.value('受伤减半') == sid and kind in ('攻击', '固定', '百分比'):
        return amount // 2
    if (eid == 850 and kind == '攻击' and u.value('源生战力') == sid
            and u.temp['源生免伤入场'] == u.entries and u.temp['源生免伤']
            and not b.attack_immunity_disabled(u)):
        return 0
    if eid != 1984 or kind != '攻击' or u.value(_REDUCTION) != sid:
        return amount
    # Glossary 332: independent multiplier, with the same ignore/ceiling
    # treatment as the independent rate in Effects._damage.
    ceiling = .3 if v.temp['减伤上限'] else 1
    ignore = c.ignore_reduction if c else 0
    return int(amount*(1-min(ceiling, args[1]/100)*(1-ignore)))
