"""Special modifiers applied at specific points of the direct-damage formula."""
from . import ancient, armor, machines, monica, poluo, registry, rong, serpent, trial_effects, warriors
from .catalog import best_type, effectiveness, same_type, scaled
from .peak_terms import params, with_effect
from .skill_terms import DAMAGE, special_args
from .state import CURRENT_RULES

NO_WEAK = with_effect(760)
TYPE_BONUS = with_effect(1616)


def crit_rate(c):
    u, m = c.user, c.move
    rate = m.crit + u.value('暴击率')
    if u.rules_version>=11 and u.trial_only and c.id in (36687,35741):
        eid = 1413 if c.id==36687 else 1429
        if trial_effects.has(c.id,eid,rules_version=u.rules_version):
            rate = .5 + u.value('暴击率')
    if u.rules_version >= 11 and u.temp['噬梦暴击']:
        rate = u.temp['噬梦暴击']/100 + u.value('暴击率')
    if c.id == 30381:
        rate += min(1, .2*u.uses[c.id])
    if c.id == 32045 and c.allows(696):
        base, step, cap = params(32045, 696)
        rate += min(cap, base + step*max(0, u.uses[c.id]-1))/100
    if c.id == 32907 and not u.memory['辛']:
        rate = .25
    return rate


def power_and_type(b, c):
    u, v, m = c.user, c.target, c.move
    if c.id in (32336, 31570) and c.allows(795):
        step, cap = DAMAGE[c.id][795]
        c.multiplier *= 1 + min(cap, step*u.uses[c.id])/100
    if u.spend('翻倍'):
        c.multiplier *= 1 + params(32911, 1256)[3]/100 if u.uid == 3788 else 2
    if c.id == 32909 and c.allows(1328):
        start, times, increment, cap = special_args(c.id, 1328)
        probability = min(cap, start + increment*max(0, u.uses[c.id]-1))/100
        if b.chance(probability):
            c.multiplier *= times
    if c.id == 32912 and not u.memory['辛'] and c.allows(1437):
        c.multiplier *= 1.5
    registry.move_hook(b, 'power', c)
    element = '神灵' if c.id in (38634, 38635) and u.element == '神灵' else m.element
    if b.rules_version>=11 and getattr(c,'deity',False):
        element='神灵'
    c.factor = effectiveness(element, v.element)
    choosing = b.rules_version >= 6 and (u.temp['珀萝最优系别'] or v.temp['珀萝最优系别'])
    if b.rules_version >= 11 and (u.charges['厄难择系'] or v.charges['厄难择系']):
        choosing = True
    if b.rules_version >= 13 and (u.charges['极龙择系'] == b.turn or v.charges['极龙择系'] == b.turn):
        choosing = True
    if choosing:
        chosen = u.marks['择系'] if u.spend('择系') else None
        c.factor = poluo.factor(u, v, element, c.factor, chosen)
    c.factor = monica.factor(b, c, c.factor)
    if b.rules_version >= 11 and getattr(c, 'reverse_matchup', False):
        c.factor = max(effectiveness(u.element, v.element), effectiveness(v.element, u.element))
    if (b.rules_version >= 11 and v.soul == 2006 and c.factor
            and effectiveness(v.element, u.element) < 1):
        c.factor = 1 / c.factor
    if (b.rules_version >= 11 and u.uid == 3488 and u.up and c.allows(2389)
            and trial_effects.has(c.id, 2389, rules_version=b.rules_version)):
        c.factor = max(1, c.factor)
    if c.id in NO_WEAK or (u.trial_only and trial_effects.has(c.id, 760, rules_version=b.rules_version)):
        c.factor = max(1, c.factor)
    c.multiplier *= 1+.08*monica.shelter(u)
    if c.id in (32519, 38319):
        if c.id == 32519:
            if u.up and c.allows(842):
                c.multiplier *= 1 + DAMAGE[c.id][842][0]/100
        elif c.allows(2425):
            start, group, threshold, step = DAMAGE[c.id][2425]
            count = sum(n <= threshold for p in (u, v) for n in p.pp.values())
            c.multiplier *= 1 + (start+step*(count//group))/100
    if c.id == 38536 and c.allows(882):
        c.power += params(38536, 882)[0]*u.up
    if c.id == 38019 and c.allows(882):
        c.power += params(38019, 882)[0]*u.up
    if c.id == 38538:
        if u.memory['雷辰'] and c.allows(2573):
            c.power += 160
    if c.id in (31091, 38553):
        if c.id == 38553 and c.allows(2590):
            base, step = DAMAGE[c.id][2590]
            c.multiplier *= 1 + (base+step*u.memory['弥沦之镜'])/100
        elif c.id == 31091 and v.status and c.allows(1048):
            c.multiplier *= 1 + DAMAGE[c.id][1048][0]/100
    if not choosing and u.spend('择系'):
        c.factor = best_type((m.element, u.marks['择系']), v.element)
    if b.rules_version>=11 and b.experimental:
        if v.memory['未来链接'] or hasattr(c,'link_factor'):
            from .trial_hunts import linked_multiplier
            c.factor = linked_multiplier(b,c,element)
        c.factor += getattr(c,'link_bonus',0)
    # Glossary 220. Apply the current weapon's floor before opposing caps.
    if (b.rules_version >= 5 and u.trial_only and (u.uid, u.soul, u.soul_eid) == (4515, 1727, 2116)
            and u.memory['霍光形态'] == 1 and c.id in u.skills and b._current_attack(c, u, v)):
        c.factor = max(c.factor, 2 if u.memory['北冥狂刃截止'] >= b.turn else 1)
    if b.rules_version >= 11 and getattr(c,'star_floor',0):
        c.factor = max(c.factor,c.star_floor)
    if b.rules_version >= 11 and getattr(c, 'orders_floor', False):
        c.factor = max(1, c.factor)
    if v.uid == 3586:
        c.factor = min(c.factor, warriors.TYPE_CAP)
    if b.experimental and b.rules_version >= 5:
        from .soul_group_b_special import type_cap
        cap = type_cap(b, c)
        if cap is not None:
            c.factor = min(c.factor, cap)
    stab = ((b.rules_version >= 11 and u.temp['星烁'] >= 1)
            or same_type(u.element, element) or (m.id in TYPE_BONUS and c.factor > 1)
            or (u.uid == 4500 and m.element == '龙'))
    if b.rules_version >= 11 and (u.soul == 1600 or getattr(c,'deity',False)):
        stab = True
    if b.rules_version >= 11 and c.factor > 1 and registry.trial_attack_has(c, 1616, rules_version=b.rules_version):
        stab = True
    if b.rules_version >= 11 and b.party[u.side].get('混沌魔眼') and '混沌' in m.element:
        stab = True
    if b.rules_version >= 11 and c.prophecy == '挫折':
        c.factor = 1
        return False
    return stab


def stats(c, offense, defense, *, rules_version=CURRENT_RULES):
    u, v = c.user, c.target
    # Project stages for this segment only. Preserve the owner's panel rules
    # and leave real stages intact for subsequent actions and critical hits.
    attack_stage = None
    if registry.trial_attack_has(c, 1874, rules_version=rules_version):
        attack_stage = abs
    elif registry.trial_attack_has(c, 1750, rules_version=rules_version):
        attack_stage = lambda n: max(0, n)
    if rules_version >= 11 and getattr(c, 'project_attack', False):
        attack_stage = lambda n: max(0, n)
    if registry.trial_attack_has(c, 2157, rules_version=rules_version):
        bonus = max(0, u.stage(defense))
        attack_stage = lambda n: min(6, n+bonus)
    defense_stage = (lambda n: -abs(n)) if registry.trial_attack_has(c, 1767, rules_version=rules_version) else None
    if ((rules_version >= 11 and u.trial_only and u.uid == 4677 and u.soul == 1879
         and u.soul_eid == 2272) or registry.trial_attack_has(c, 2554, rules_version=rules_version)):
        # Each attack stat carries its own stage and integer rounding.
        attack = sum(u.stat(k, map_stage=attack_stage) for k in ('atk', 'spa'))
    elif c.id == 37920 or (rules_version >= 11 and registry.trial_attack_has(c, 2220, rules_version=rules_version)):
        attack = max(u.stat('atk'), u.stat('spa'))
    else:
        attack = u.stat(offense, map_stage=attack_stage)
    if rules_version >= 11 and getattr(c, 'foe_offense', False):
        attack = max(v.stat('atk'), v.stat('spa'))
    if rules_version >= 11:
        attack += getattr(c, 'borrow_attack', 0)
    if registry.trial_attack_has(c, 2422, rules_version=rules_version):
        attack += u.shield
    if c.id == 38484 and u.stages[offense] < 0:
        attack = scaled(u.base[offense], -u.stages[offense])
    ignore = (c.crit or (c.id == 38074 and c.allows(2327)) or u.value('无视强化')
              or (registry.trial_attack_has(c, 2327, rules_version=rules_version) and c.allows(2327))
              or registry.trial_attack_has(c, 195, rules_version=rules_version)
              or registry.trial_attack_has(c, 494, rules_version=rules_version))
    if rules_version >= 5 and u.trial_only and c.ignore_positive_defense:
        c.ignored_positive_defense = v.stages[defense] > 0
        ignore = ignore or c.ignored_positive_defense
    if rules_version >= 11 and (u.temp['视强化为弱化']==c.id or getattr(c,'review_defense',False)):
        defense_stage = lambda n: -abs(n)
    if rules_version >= 11 and u.charges['无尽八荒']>=2:
        ignore = True
    defense_stat = v.stat(defense, ignore_boost=ignore, map_stage=defense_stage)
    if rules_version>=11 and getattr(c,'mirage',False):
        defense_stat = min(u.stat('def'),u.stat('spd'))
    if c.id == 38393 and v.stages[defense] > 0:
        defense_stat = scaled(v.base[defense], -v.stages[defense])
    if u.spend('破防'):
        defense_stat = max(1, defense_stat*(100-machines.PIERCE)//100)
    # 1304 is timed. 886 is already fixed for this entire attack. If both
    # are present, provisionally use the stronger rate, never a sum.
    percent = (c.ignore_defense or 0) if rules_version >= 5 else 0
    if u.suit == 387:
        percent = max(percent, 15)
    if rules_version >= 4 and u.trial_only:
        timed = u.value('忽略双防')
        if type(timed) is int and 0 < timed <= 100:
            percent = max(percent, timed)
    if percent:
        defense_stat = max(1, defense_stat*(100-percent)//100)
    return attack, defense_stat


def damage_bonus(b, c, increase):
    """Accumulate ordinary increases in order. Apply independent factors to the cast."""
    u, v, m = c.user, c.target, c.move
    increase += .5 if u.lead == '钺' else 0
    if c.crit and not b.legacy_replay:
        increase += u.value('暴击增伤')
    if u.uid == 4354 and u.temp['旧尘'] and not b.legacy_replay:
        increase += .8  # glossary 166, ordinary boost unlike 497
    increase += .5*bool(u.charges['拥君之盾']) + (b.party[u.side].get('继承拥君', 0) >= b.turn)
    # Client helper 174. Ordinary boosts add, extra boosts multiply.
    increase += (ancient.PER_FALLEN/100 if u.soul == 832 else .1)*u.charges['古龙增伤']+u.value('帝录增伤')
    if u.uid == 3673 and c.first:
        increase += serpent.BONUS/100
    if c.id == 38485 and c.allows(2531):
        increase += DAMAGE[c.id][2531][0]*armor.count(b)/100
    if c.id in (36632, 36635) and c.allows(1985):
        scales = u.memory['红色龙鳞'] or u.value('白色龙鳞')
        increase += DAMAGE[c.id][1985][0]*(2 if scales else 1)/100
    if c.id == 32519 and not u.up and c.allows(1152):
        increase += DAMAGE[c.id][1152][0]/100
    if u.uid == 4766 and '武道' in u.marks:
        increase += warriors.GAIA_BOOST*(2 if u.marks['武道'] == '天' else 1)/100
    if c.id == 37511 and c.allows(2214):
        remaining = sum(1 for sid in v.pp if v.pp[sid] and v.skills[sid].attack)
        if remaining < v.memory['蚩庸之锁']:
            increase += params(37511, 2214)[0]/100
    if c.id == 38118 and c.allows(2352):
        increase += params(38118, 2352)[0]*(2 if v.status else 1)/100
    if c.id == 38019 and c.allows(1808) and any(e.removable for e in v.effects.values()):
        increase += params(38019, 1808)[0]/100
    if c.id == 37910 and c.allows(567) and effectiveness(v.element, u.element) > 1:
        c.multiplier *= 2
    if c.id == 31894 and u.up and c.allows(842):
        c.multiplier *= 1 + DAMAGE[c.id][842][0]/100
    if c.id == 38119:
        if c.allows(2353) and not u.shield:
            c.cost = min(u.maxhp*params(38119, 2353)[0]//100, u.hp-1)
        if c.allows(2350):
            c.floor = (u.maxhp-u.hp+c.cost)*params(38119, 2350)[0]*(1 if v.down else 2)//100
    if m.id == 38567 and u.lead == '钺' and c.first and c.allows(2588):
        increase += rong.first_bonus(u.entries)
    if m.id in (36142, 36143) and not u.up and c.allows(1152):
        increase += special_args(m.id, 1152)[0]/100
    if u.trial_only:
        increase += registry.damage_bonus(b, c)
    return increase


def before_damage(b, c):
    u, v, m = c.user, c.target, c.move
    if ((m.id == 38567 and u.lead == '御') or (m.id == 38020 and u.charges['算力限制'])
            or (b.rules_version>=11 and u.temp['森语禁伤'])):
        # Absolute prohibition on direct attack damage, including any floor.
        c.raw = 0
    c.ignore_shield = c.ignore_shield or bool(u.reserve) or (c.id in (37911, 38075) and c.allows(1568))
    if (not c.bonus and v.uid == 4766 and '武道' in v.marks and not c.pierce
            and (v.marks['逆转'] or not b.attack_immunity_disabled(v))):
        warriors.guard(b, c)
        if c.invalid:
            if b.ledger is not None:
                b.ledger.blocked(b, c, '武道抵挡')
            return False
    return True


def pierce_reduction(b, c):
    u = c.user
    if c.ignore_reduction == 1 and b.rules_version >= 11:
        return
    if (b.rules_version >= 11 and c.id == 38418 and not c.bonus and c.allows(2503)
            and trial_effects.has(c.id, 2503, rules_version=b.rules_version)):
        from .knight import marked
        if marked(b, c.target):
            c.ignore_reduction = 1
            return
    if u.spend('穿伤'):
        c.ignore_reduction = special_args(29467, 2586)[1]/100
    elif armor.active(b, u.side, armor.ROCK):
        c.ignore_reduction = .5


def crit_blocked(b, v):
    if v.uid == 3524:
        b.purge(v)
