"""Reviewed rules-5 trial clauses from the F assignment, SeerAPI 4c7b35c4.

The trial compiler checks source ownership, labels and slot order. A match here
requires the reviewed skill and its exact arguments together, even for EIDs
also found in standard kits. Secondary events require a specific activation.
"""
from .catalog import STAGES, parts
from .peak_terms import stage_change
from .terms import combat, status_name
from .trial_bindings import resolve


_RATE = ('prepare', 'damage_bonus')
_DOTS = ('烧伤', '中毒', '冻伤')

# EID -> phases, {skill ID: original argument tuple}.
_CLAUSES = {
    148: ('hit', {37555: (5, 100, -3)}),
    429: ('hit', {30948: (150, 100, 350)}),
    479: ('hit', {
        22197: (200, 300, 200, 1),
        24750: (250, 400, 250, 1),
        26429: (350, 500, 350, 1),
        38252: (320, 320, 320, 1),
    }),
    496: ('hit', {37391: ()}),
    513: (('prepare', 'hit'), {37300: ()}),
    548: ('hit', {37382: (400,)}),
    594: ('hit', {36129: (300, 100, 7), 37132: (260, 100, 7)}),
    633: ('hit', {38064: (1, 100, 100)}),
    660: ('hit', {30134: (0, 100)}),
    671: ('hit', {31480: (100,)}),
    774: ('hit', {32178: (3,)}),
    807: ('hit', {19102: ()}),
    837: ('hit', {28659: (300, 100, 500)}),
    870: ('hit', {28602: (200,), 37375: (240,)}),
    931: ('hit', {33691: (2,), 37132: (2,)}),
    978: ('hit', {37906: (), 38055: ()}),
    982: ('hit', {25581: (50, 0, 8), 30872: (40, 7, 10)}),
    988: ('hit', {30786: (1,)}),
    1017: ('hit', {31616: ()}),
    1038: ('hit', {32396: (300,), 38526: (400,)}),
    1084: ('hit', {33751: (200,)}),
    1088: ('hit', {37132: (260, 3)}),
    1108: ('prepare', {35067: (1, 1)}),
    1124: ('hit', {32587: (2, 100), 33470: (2, 100)}),
    1136: ('hit', {30949: (2, 3)}),
    1146: ('hit', {31404: (1, 60)}),
    1180: ('hit', {30810: (2,), 32670: (2,)}),
    1190: ('hit', {30855: (0, 0, 0, -2, -2, -2)}),
    1198: (_RATE, {37304: (100,)}),
    1217: ('hit', {31140: (1,)}),
    1225: ('hit', {36745: (3,)}),
    1238: ('hit', {25679: (1, 222)}),
    1254: ('hit', {38054: ()}),
    1289: ('hit', {26949: (1,)}),
    1302: ('hit', {25899: (1, 50)}),
    1317: ('hit', {31580: (4,), 38161: (2,)}),
    1350: ('hit', {33693: (1,)}),
    1357: (_RATE, {32664: (60,)}),
    1366: ('hit', {38274: (33, 33, 99)}),
    1397: ('hit', {28726: (1, 2)}),
    1472: (_RATE, {37684: (50,)}),
    1515: ((*_RATE, 'hit'), {
        37645: (1000, 100, 1000, 2, 50),
        38419: (1700, 170, 1700, 4, 17),
    }),
    1523: ('hit', {37908: (350,)}),
    1529: ('hit', {33889: (200,)}),
    1591: ('hit', {34906: (10, 1)}),
    1639: ('prepare', {35377: ()}),
    1659: ('hit', {38042: (250, 350, 350, 450)}),
    1727: (('hit', 'incoming_damage', 'on_attack'), {27723: (80, 30, 1, 100)}),
    1740: ('hit', {35439: (150,), 37094: (150,)}),
    1791: ('hit', {35794: (50, 600, 100)}),
    1823: ('hit', {
        28648: (100, 6, 100, 10, 1, -2, 0, -2, 0, -2, 0),
        37304: (100, 1, 100, 27, 0, 0, 1, 1, 1, -1, 1),
    }),
    1843: ('hit', {36574: (280, 100, 15), 38384: (250, 100, 6)}),
    1856: ('hit', {29056: (1,), 29211: (1,), 29464: (1,)}),
    2126: ('invalid', {37218: ()}),
    2165: ('hit', {37300: (300,)}),
    2176: ('hit', {29369: (100, 43)}),
    2200: ('hit', {37928: (30, 8)}),
    2482: ('hit', {29528: (1, 30), 38407: (1, 30)}),
}

TAGS = {eid: 'iconInherent' if eid in (1639, 2126) else 'iconHit' for eid in _CLAUSES}


def compile_clause(sid: int, eid: int, args: tuple) -> str | tuple[str, ...] | None:
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    row = _CLAUSES.get(eid)
    if row and row[1].get(sid) == args:
        return row[0]
    return None


def _source(b, u, v, sid, eid, args, phase):
    stages = resolve(compile_clause, TAGS, b.rules_version, sid, eid, args)
    return ((stages == phase or isinstance(stages, tuple) and phase in stages)
            and b.rules_version >= 5 and u.trial_only and sid in u.skills
            and u is b.front(u.side) and v is b.enemy(u))


def _matches(b, c, eid, args, phase):
    return (_source(b, c.user, c.target, c.id, eid, args, phase)
            and c.user_entry == c.user.entries and c.target_entry == c.target.entries)


def prepare(b, c, eid, args) -> bool:
    if not c.move.attack or c.missed or c.invalid or not _matches(b, c, eid, args, 'prepare'):
        return False
    if c.hit_muted and not c.bypass and TAGS[eid] != 'iconInherent':
        return False
    u, v = c.user, c.target
    if eid == 513:
        if not any(name in u.status for name in _DOTS) or getattr(c, '_trial_513', False):
            return False
        c._trial_513 = True
        c.power *= 2
        return True
    if eid == 1108:
        extra = u.up*args[0] + v.down*args[1]
        c.hits += extra
        return bool(extra)
    if eid == 1639 and u.up:
        c.crit = True
        return True
    if (eid == 1198 and not v.down) or (eid == 1357 and not c.first):
        bonus = args[0]
    elif eid == 1472 and u.up:
        bonus = args[0]*(2 if c.first else 1)
    elif eid == 1515 and v.maxhp > args[0]:
        bonus = args[1]
    else:
        return False
    # Helper 174. Only the explicit 额外提升 in glossary 325 multiplies
    # ordinary increases. These rates share the sum with soul and timed buffs.
    c._trial_f_rate = b.turn, c.id, eid, bonus/100
    return True


def damage_bonus(b, u, v, sid, eid, args, c):
    if (not _source(b, u, v, sid, eid, args, 'damage_bonus') or not u.hp or not v.hp
            or not b._current_attack(c, u, v) or c.id != sid or not c.allows(eid)):
        return 0
    rate = getattr(c, '_trial_f_rate', None)
    return rate[3] if rate and rate[:3] == (b.turn, sid, eid) else 0


def _attack_key(b, u, v, sid, c):
    # The engine creates a fresh Cast for each segment of the same use.
    return sid, b.turn, u.entries, v.slot, v.entries, c.id, v.uses[c.id]


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if (kind != '攻击' or amount <= 0 or not u.hp
            or not _source(b, u, v, sid, eid, args, 'incoming_damage')
            or not b._current_attack(c, v, u) or c.id not in v.skills):
        return amount
    use = _attack_key(b, u, v, sid, c)
    if u.temp.get('日月安属本招') != use:
        if not u.spend('日月安属反弹'):
            return amount
        if v.uses[c.id]:
            u.temp['日月安属本招'] = use
    # 409. Spend before returning a percentage packet. Resistances and cover
    # apply to the attacker and the reflected amount cannot bounce again.
    b.damage(u, v, amount*args[3]//100, '百分比', reflected=True, reason='日月安属反弹')
    return 0


def on_attack(b, u, v, sid, eid, args, c) -> bool:
    # The last packet has been handled. Cleanup alone is not another trigger.
    if (_source(b, u, v, sid, eid, args, 'on_attack') and b._current_attack(c, v, u)
            and u.temp.get('日月安属本招') == _attack_key(b, u, v, sid, c)):
        del u.temp['日月安属本招']
    return False


def invalid(b, c, eid, args) -> bool:
    if not c.invalid or not c.user.hp or not _matches(b, c, eid, args, 'invalid'):
        return False
    # 37218 does not make the status conditional on successful removal.
    v = c.target
    purged = b.purge(v)
    cleared = b.clear_stages(v)
    return bool(_applied(b, c.user, v, 22) or cleared or purged)  # 焚烬


def _applied(b, src, dst, code, chance=100):
    # Glossary 319. As in trial_effects, conversion to 星赐 fails the requested
    # status, while immediate expiry of a successfully applied status counts.
    before = dst.status.get('星赐')
    applied = b.inflict(src, dst, status_name(code), chance=chance/100)
    return applied and dst.status.get('星赐') == before


def _stages(b, recipient, steps):
    # Param 0 is a signed six-stat vector. Weakness immunity should not block
    # positive changes in the same fallback (37304).
    changed = False
    for step in dict.fromkeys(steps):
        if step:
            keys = tuple(key for key, n in zip(STAGES, steps) if n == step)
            changed |= b.change(recipient, step, keys)
    return changed


def hit(b, c, eid, args) -> bool:
    if ((c.missed or c.invalid or c.hit_muted) and not c.bypass
            or not _matches(b, c, eid, args, 'hit')):
        return False
    u, v = c.user, c.target
    if eid == 148 and not c.first:
        stage, chance, step = args
        return b.chance(chance/100) and b.change(v, step, (STAGES[stage],))
    if eid in (429, 837, 1366):
        # Both counters include this use. Only 429 resets with a different move.
        count = u.streak if eid == 429 else u.uses[c.id]
        base, step, cap = args
        amount = min(cap, base+step*max(0, count-1))
        if eid == 1366:
            return bool(b.damage(u, v, c.damage*amount//100, '百分比'))
        apply = b.damage if eid == 429 else b.drain
        return bool(apply(u, v, amount, '固定'))
    if eid == 479 and u.hp:
        # Same EID as 28324. The existing resolver retains 1 HP even at equality.
        cost, damage, threshold, floor = args
        before = u.hp
        remaining = floor if before <= threshold else before-cost
        if remaining != before:
            b.set_hp(u, remaining, '消耗')
        return bool(b.damage(u, v, damage, '固定') or remaining != before)
    if eid == 496 and c.crit:
        return bool(b.heal(u, u.maxhp))
    if eid == 513:
        # 37300 runs 2165 first, so this also clears newly transferred ailments.
        return bool(b.cleanse(u, _DOTS))
    if eid in (548, 660) and b.clear_stages(v):
        # 660 uses skill_effect_param/10 index 0 (opponent's boosts).
        b.heal(u, args[0] if eid == 548 else u.maxhp*args[1]//100)
        return True
    if (eid == 594 and c.damage < args[0]) or (eid == 1843 and c.damage > args[0]):
        return _applied(b, u, v, args[2], args[1])
    # 633 uses skill_effect_param/12 index 1 (strictly above).
    if (eid == 633 and c.damage > args[1]) or (eid == 671 and v.status):
        return bool(b.heal(u, c.damage*args[-1]//100))
    if eid == 774 and u.hp > v.hp:
        return bool(b.damage(u, v, v.maxhp//args[0], '百分比'))
    if eid == 807 and v.memory['上次伤害']:
        return bool(b.damage(u, v, v.memory['上次伤害'], '固定'))
    if eid == 870:
        return bool(b.drain(u, v, args[0], '固定'))
    if eid == 931 and b.steal(u, v):
        # Glossary 434, skill_effect_param/27 index 2. Include the fifth slot.
        b.pp(v, -99, b.rng.sample(list(v.pp), min(args[0], len(v.pp))))
        return True

    if eid == 978:
        # Glossaries 316, 434. Both operations use the original boosts.
        # 1683 protects against clearing and stealing, not reversal.
        can_steal = not (u.value('禁止强化') or v.value('锁强化'))
        turned = b.reverse_up(v)
        if not turned:
            return b.steal(u, v)
        if can_steal:
            for key, amount in turned.items():
                b.change(u, amount, (key,))
        return True
    if eid == 982:
        base, code, step = args
        return _applied(b, u, v, code, base+step*u.up)
    if eid in (988, 1217) and b.clear_stages(v):
        if eid == 988:
            v.give('技能无效', args[0], later=True)
        else:
            v.charges['封攻'] = args[0]
        return True
    if eid == 1017:
        shield = b.clear_shield(u)
        if shield:
            b.damage(u, v, shield, '固定')
        return bool(shield)
    if eid == 1038:
        down = b.clear_stages(u, False)
        for key, amount in down.items():
            b.change(u, 2*amount, (key,))
        # Merely clearing negative levels under 禁止强化 grants no shield.
        if any(u.stages[key] > 0 for key in down):
            u.shield += args[0]
        return bool(down)
    if eid == 1084:
        return bool(b.damage(u, v, args[0]*(2 if v.status else 1), '固定'))
    if (eid == 1088 and c.damage > args[0]) or (eid == 1225 and v.down):
        return bool(b.drain(u, v, v.maxhp//args[-1]))
    if eid in (1124, 1190) and b.purge(v):
        if eid == 1124:
            u.give('额外增伤', args[0], args[1]/100, later=True)
        else:
            b.change(v, *stage_change(args))
        return True
    if eid == 1136 and u.hp*args[0] > u.maxhp:
        return bool(b.damage(u, v, u.hp//args[1], '百分比'))
    if eid == 1146:
        groups = (u.up+v.up)//args[0]
        return bool(groups and b.damage(u, v, groups*args[1], '固定'))
    if eid == 1180 and b.steal(u, v):
        u.give('必暴', args[0], later=True)
        return True

    if eid in (1238, 1397):
        # 25679 uses element 222. As for 充电, check both parts of a dual type.
        step, condition = args
        double = (combat()['elements'][str(condition)] not in parts(v.element)
                  if eid == 1238 else u.hp*condition < u.maxhp)
        return b.change(u, step*(2 if double else 1))
    if eid == 1254 and c.first:
        return b.purge(v)
    if eid == 1289:
        # Same EID as 25892. Remove all drops, but a lock requires at least
        # one successful transfer, even when the target is immune or capped.
        gone = b.clear_stages(u, False)
        transferred = False
        for key, amount in gone.items():
            transferred |= b.change(v, -2*amount, (key,))
        if transferred:
            v.charges['技能无效'] = args[0]
        return bool(gone)
    if eid == 1302:
        step, chance = args
        doubled = b.chance(chance/100)
        changed = b.change(u, step*(2 if doubled else 1))
        if not doubled:
            changed |= b.steal(u, v)
        return changed
    if eid == 1317 and not c.first:
        return bool(b.heal(u, u.maxhp//args[0]))
    if eid == 1350:
        reversed_stages = b.reverse_down(u)
        # Clearing a drop under 禁止强化 does not turn it into a boost.
        if any(u.stages[key] > 0 for key in reversed_stages):
            v.give('封攻', args[0], later=True)
        return bool(reversed_stages)
    if eid == 1515 and v.maxhp < args[2]:
        # skill_effect_param/2 maps 2 to special attack and 4 to speed.
        return bool(b.damage(u, v, u.stat(STAGES[args[3]])*args[4]//100, '百分比'))
    if eid == 1523 and b.purge(v):
        b.drain(u, v, args[0], '固定')
        return True
    if eid == 1529 and b.clear_stages(v):
        b.damage(u, v, args[0], '真实')
        return True

    if eid == 1591:
        if v.hp and b.chance(args[0]/100):
            b.ko(u, v, instant=True)  # Glossary 354. A later revival does not undo the KO action.
            return True
        return b.change(u, args[1])
    if eid == 1659:
        if c.crit:
            return bool(b.drain(u, v, b.rng.randint(*args[2:]), '固定'))
        return bool(b.damage(u, v, b.rng.randint(*args[:2]), '固定'))
    if eid == 1727:
        if not _applied(b, u, v, args[1], args[0]):
            # Only 27723 grants this charge. Refresh without stacking (972).
            u.charges['日月安属反弹'] = args[2]
        return True
    if eid == 1740:
        # Inspect immunity before the fixed hit can consume it. A cover or
        # resistance reducing the damage to zero does not qualify.
        immune = b.immune(v, '固定')
        count = sum(not m.fifth and u.pp[m.id] < m.pp for m in u.skills.values())
        loss = count and b.damage(u, v, count*args[0], '固定')
        extra = immune and b.damage(u, v, 200, '真实')
        return bool(loss or extra)
    if eid == 1791:
        shields = b.clear_shield(u) + b.clear_shield(v)
        if shields:
            rate = args[2] if shields > args[1] else args[0]
            b.damage(u, v, shields*rate//100, '百分比')
            return True
    if eid == 1823:
        if _applied(b, u, v, args[1], args[0]) or _applied(b, u, v, args[3], args[2]):
            return True
        return _stages(b, (u, v)[args[4]], args[5:])
    if eid == 1856:
        extra = tuple(max(0, -u.stages[key]) for key in STAGES)
        changed = b.change(u, args[0])
        return _stages(b, u, extra) or changed
    if eid == 2165 and v.status:
        # As in ice.battle_end, transfer the existing timers without rolling
        # another application. Keep the longer expiry on a name collision.
        count = len(v.status)
        for name, expiry in v.status.items():
            u.status[name] = max(u.status.get(name, 0), expiry)
        old = tuple(v.status)
        v.status.clear()
        for name in old:
            b.status_removed(v, name, '转移')
        b.drain(u, v, count*args[0], '固定')
        return True
    if eid == 2176:
        if _applied(b, u, v, args[1], args[0]):
            return True
        # Use loadout order on equal power. Zero PP does not remove a move
        # from the comparison, and the fifth can be the strongest attack.
        best = max((m for m in v.skills.values() if m.attack), key=lambda m: m.power, default=None)
        return bool(best and b.pp(v, -99, (best.id,)))
    if eid == 2200:
        own = _applied(b, u, u, args[0])
        foe = _applied(b, u, v, args[0])
        if own and foe:
            return True
        return _applied(b, u, v, args[1]) or own or foe
    if eid == 2482:
        count = b.cleanse(u)
        if count:
            b.heal(u, u.maxhp*(count//args[0])*args[1]//100)
            return True
    return False
