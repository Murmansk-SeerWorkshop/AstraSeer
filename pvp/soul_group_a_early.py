"""Rule 5 trial soul branches for owners 2724 through 3378."""
from .soul_group_a_roster import members
from .terms import references, skill_args, trigger_tag


_WINGS = ('神耀每层为第五提升 50 威力、额外减免攻击伤害 8%，2 层免异常和弱化，3 层用招后在场每回合结束后回 1/3，'
          '4 层免疫固定伤害并提供反弹判定，5 层攻击先制 +1')
_WINGS_MISSING = '反弹与其他免疫的先后、第五耗能时点及复活时体力和 PP 的实战口径'
_HAMO = ('满血额外减少攻击伤害 75%，每损失 10% 体力少减 15 个百分点。'
         '回合初体力高于对手则当回合免异常，低于对手则战斗阶段结束回最大体力 1/3')
MARKS = {
    128: (2724, 349, (2, 1, 2), '首次登场前 2 回合免疫异常，逐段致死伤害留 1 点体力，含属性与真实伤害',
          '额外行动与保命、直接归零的交互'),
    372: (2987, 685, (50, 1, 8, 8, 3, 1), '被击败后 50% 随机复活 1 名阵亡队友。' + _WINGS,
          _WINGS_MISSING),
    574: (2987, 866, (100, 1, 8, 8, 3, 1, 60, 3),
          '被击败后随机复活 1 名阵亡队友。' + _WINGS +
          '，6 层攻击增伤 60%、第五免耗能量，击败对手后清空并下回合全技能先制 +3',
          _WINGS_MISSING + '、满层免耗时的计层口径及额外行动和主动退场的击败归属'),
    # EID 715 declares six arguments. The original has exactly four and
    # shares only those fields with the enhanced soul.
    395: (3022, 715, (75, 10, 15, 3), _HAMO, '减伤取整与穿透交互的实战口径'),
    396: (3022, 715, (75, 10, 15, 3, 20, 20),
          _HAMO + '。体力上限 +20%，独立额外减少攻击伤害 20%',
          '预含魂印的面板识别、减伤取整与穿透交互'),
    560: (3237, 853, (300, 50, 1, 1),
          '单招攻击实扣高于 300 时下回合攻击减伤 50%，被击败后将对手体力降至 1、消回合、反转强化',
          '其他受击来源及同时退场的特殊处理'),
    694: (3378, 975, (2, 100, 3, 30, 150, 1),
          '前两次登场当回合封属、下回合封攻，登场首回合对方用招时若为攻击则下次攻击增伤 100%，'
          '对方用属性技则按对手上限 1/3 附伤和回血，每次战斗阶段结束永久增伤 30% 至 150%',
          '非攻击伤害增幅及零伤等特殊消耗判定'),
}

_ENERGY = '神耀能量'


def _record(b, u, name, **details):
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + name, True, soul=u.soul,
                      eid=eid, args=list(args), **details)


def _energy_term(b, c, eid, expected):
    """Bind the energy clause only until the skill implementation takes over."""
    from .trial_effects import covered

    if (c.invalid or c.missed or c.hit_muted) and not c.bypass:
        return
    args = skill_args(c.id, eid, len(expected))
    if trigger_tag(eid) != 'iconHit' or args != expected:
        return
    rows = references()['skills'][str(c.id)]
    flags = covered(c.id, rules_version=b.rules_version)
    if any(code == eid and not done for (code, _), done in zip(rows, flags, strict=True)):
        return args


def _wings_protection(b, u):
    # The 2987 skill set has no other non-removable source of these flags.
    # reset_field clears these on departure. Rebuild from the innate mark.
    for key, threshold in (('固有免控', 2), ('免弱化', 2), ('免固定', 4)):
        if u.memory[_ENERGY] >= threshold:
            u.give(key, b.limit, removable=False)
        elif key in u.effects and not u.effects[key].removable:
            del u.effects[key]


def _set_energy(b, u, layers):
    cap = 5 if u.soul == 372 else 6
    layers = min(cap, layers)
    if layers != u.memory[_ENERGY]:
        u.memory[_ENERGY] = layers
        _wings_protection(b, u)
        b.note(u, f'试验 · 魂印 {u.soul} · 神耀能量 {layers} 层')
        _record(b, u, '神耀能量', layers=layers)


def initialize(b, u, v):
    """396 is permanent. Change the starting panel once, including reserves."""
    if u.soul != 396 or u.entries or not u.hp or u.memory['哈莫上限提升']:
        return
    rate = MARKS[396][2][4]
    full = u.hp == u.maxhp
    u.memory['哈莫上限提升'] = 1
    b.limit_hp(u, u.maxhp * (100 + rate) // 100, src=u, reason='王之哈莫魂印')
    if full:
        b.set_hp(u, u.maxhp, '初始体力', reason='王之哈莫魂印')
    _record(b, u, '体力上限提升', percent=rate)


def enter(b, u, v):
    if u.soul == 128 and u.entries == 1:
        turns, hp, immune_turns = MARKS[128][2]
        u.give('幻影留命', turns, hp, removable=False)
        u.give('固有免控', immune_turns, removable=False)
        _record(b, u, '首次登场免异常与保命')
    elif u.soul in (372, 574) and u.memory[_ENERGY] >= 2:
        _wings_protection(b, u)
    elif u.soul == 694:
        # Use the entrant's clock: between-turn replacement may be a turn
        # ahead of b.turn, and start() will clear its temporary counters.
        u.give('阿尔蒂克首回合', 1, removable=False)
        if u.entries <= MARKS[694][2][0] and v.hp:
            v.give('封属', 1)
            v.give('封攻', 1, later=True)
            _record(b, u, '登场封属及下回合封攻', entry=u.entries)


def lethal_damage(b, u, v, kind, amount, c):
    """363/366. Retain HP per lethal packet, including true damage."""
    if (u.soul != 128 or u.entries != 1 or not (0 < u.hp <= amount) or (c and c.bonus)
            or kind not in ('攻击', '属性', '固定', '百分比', '真实')):
        return
    if floor := u.value('幻影留命'):
        return max(0, u.hp - floor)


def incoming_damage(b, u, v, kind, amount, c):
    """Glossary 332. Only attack damage, recalculated at each incoming segment."""
    if (u.soul not in (372, 574, 395, 396) or kind != '攻击' or not u.hp
            or (c is not None and not b._current_attack(c, v, u))):
        return
    args = MARKS[u.soul][2]
    if u.soul in (372, 574):
        rates = (u.memory[_ENERGY] * args[2],)
    else:
        # The formatted descriptions specify two independent EXTRA reductions
        # for 396. Never pad 395 with the enhanced form's last two values.
        high, interval, decrement = args[:3]
        steps = (u.maxhp - u.hp) * 100 // (u.maxhp * interval)
        rates = (max(0, high - steps * decrement), *args[5:])
    ceiling = 30 if v.temp['减伤上限'] else 100
    ignore = c.ignore_reduction if c else 0
    for rate in rates:
        effective = min(ceiling, rate) * (1 - ignore)
        amount = int(amount * (100 - effective) / 100)
    return amount


def reflect_extra_damage(b, u, v, kind):
    """409. A returning packet can be blocked but must never bounce twice."""
    return u.soul in (372, 574) and kind == '固定' and u.memory[_ENERGY] >= 4


def defeated(b, u, v):
    """Glossary 413. Record revivals even when defeat has already been decided."""
    if (u.soul not in (372, 574, 560) or u.hp or not u.out or u.reserve
            or u.temp['不触发遗愿'] or u.memory['消逝'] or u.temp['主动退场']):
        return
    args = MARKS[u.soul][2]
    if u.soul == 560:
        if v.hp:
            b.set_hp(v, args[2], '体力降低', src=u, reason='大威势明王遗愿')
            b.purge(v)
            b.reverse_up(v)
            _record(b, u, '体力降至 1、消回合与反转')
        return
    # Formatted 372/574 specifies one random already-defeated teammate,
    # excluding 重生之翼. A vanished slot or a waiting reserve cannot return.
    fallen = [p for p in members(b, u.side) if p.uid != 2987 and p.out and not p.hp
              and not p.reserve and p.maxhp > 0]
    if not fallen or not b.chance(args[0] / 100):
        return
    ally = b.rng.choice(fallen) if len(fallen) > 1 else fallen[0]
    # No HP or PP amount is specified. Follow the existing 重生 convention:
    # refill the surviving body's HP, retaining PP and persistent counters.
    b.set_hp(ally, ally.maxhp, '复活', src=u, reason='重生之翼')
    ally.out = False
    ally.reset_turn()
    b.note(u, f'试验 · 魂印 {u.soul} 复活{ally.name}')
    _record(b, u, '复活阵亡队友', slot=ally.slot)


def start(b, u, v):
    if u.soul in (395, 396) and v.hp:
        if u.hp > v.hp:
            u.give('固有免控', 1, removable=False)
            _record(b, u, '回合初体力领先免异常')
        elif u.hp < v.hp:
            u.temp['哈莫回合初低血'] = u.entries


def finish(b, u, v):
    if u.soul in (395, 396) and u.temp.pop('哈莫回合初低血', None) == u.entries:
        b.heal(u, u.maxhp // MARKS[u.soul][2][3], skill=False)
    elif u.soul == 694:
        step, cap = MARKS[694][2][3:5]
        if u.memory['阿尔蒂克增伤'] < cap:
            u.memory['阿尔蒂克增伤'] = min(cap, u.memory['阿尔蒂克增伤'] + step)
            _record(b, u, '阿尔蒂克增伤', percent=u.memory['阿尔蒂克增伤'])


def after_turn(b, u, v):
    # 365: “之后” lasts until leaving. 374: higher layers retain this effect.
    if u.soul in (372, 574) and u.memory[_ENERGY] >= 3 and u.charges['神耀已用招']:
        b.heal(u, u.maxhp // MARKS[u.soul][2][4], skill=False)


def priority_bonus(b, u, mid):
    if u.soul not in (372, 574) or mid not in u.skills:
        return 0
    bonus = u.value('神耀先制')
    if u.memory[_ENERGY] >= 5 and u.skills[mid].attack:
        bonus += MARKS[u.soul][2][5]
    return bonus


def prepare(b, c):
    u = c.user
    if c.invalid or c.missed or c.bonus or not c.move.attack:
        return
    if u.soul in (372, 574) and c.id == 19103 and u.memory[_ENERGY]:
        # Skill effect 862 adds flat power before damage. At six layers 574
        # waives the cost in used() and is assumed to count all six here.
        if args := _energy_term(b, c, 862, (50,)):
            extra = args[0] * u.memory[_ENERGY]
            c.power += extra
            _record(b, u, '正义天启歌威力提升', skill_eid=862, added_power=extra)
    if u.soul == 574 and u.memory[_ENERGY] >= 6:
        bonus = MARKS[574][2][6]
    elif u.soul == 694:
        bonus = u.memory['阿尔蒂克增伤'] + u.charges['阿尔蒂克下次增伤']
    else:
        return
    if bonus:
        # Ordinary increases sum before applying independent multipliers (325).
        c._prior_group_a_bonus = u.temp['增伤']
        u.temp['增伤'] += bonus / 100
        _record(b, u, '攻击增伤', percent=bonus)


def used(b, c):
    u = c.user
    if u.soul not in (372, 574, 694) or c.bonus or u.entries != c.user_entry:
        return
    if hasattr(c, '_prior_group_a_bonus'):
        u.temp['增伤'] = c._prior_group_a_bonus
    if u.soul == 694:
        if c.move.attack and c.damage > 0 and not (c.invalid or c.missed):
            u.charges.pop('阿尔蒂克下次增伤', None)
        return
    u.charges['神耀已用招'] = 1
    layers = u.memory[_ENERGY]
    if c.id == 24640 and (args := _energy_term(b, c, 860, (2,))):
        _set_energy(b, u, layers + args[0])
    elif c.id == 19100 and (args := _energy_term(b, c, 866, (2, 1))):
        _set_energy(b, u, layers + (args[0] if c.crit else args[1]))
    elif c.id == 19103 and _energy_term(b, c, 862, (50,)):
        if u.soul != 574 or layers < 6:
            _set_energy(b, u, 0)
    elif c.id in (24640, 19100, 19103):
        # Registered skills update the energy before this hook. Synchronize
        # the four-layer protection too, without granting or spending again.
        _wings_protection(b, u)


def _reward_wings_ko(b, u):
    _set_energy(b, u, 0)
    u.give('神耀先制', 1, MARKS[574][2][7], later=True, removable=False)


def post_ko(b, u, v):
    """414. Check the surviving owner after the fallen opponent's 413 effects."""
    if (u.soul != 574 or u.memory[_ENERGY] != 6 or not u.hp or u.out or u.memory['消逝']
            or u is not b.front(u.side) or v is not b.enemy(u) or v.hp or not v.out
            or v.reserve or v.memory['消逝'] or v.temp['主动退场'] or v.temp['不触发遗愿']):
        return
    _reward_wings_ko(b, u)


def verdict(b, c, ko):
    u = c.user
    if (u.soul not in (372, 574) or not ko or c.target.hp or c.bonus
            or u.entries != c.user_entry):
        return
    if c.id == 19102 and (args := _energy_term(b, c, 865, (2,))):
        _set_energy(b, u, u.memory[_ENERGY] + args[0])
    elif c.id == 19102:
        _wings_protection(b, u)
    # Engines without the dedicated 414 phase can only confirm skill KOs.
    if u.soul == 574 and u.memory[_ENERGY] == 6:
        from . import registry
        if 'post_ko' not in registry.GROUP_SOUL_PHASES:
            _reward_wings_ko(b, u)


def opponent_used(b, u, c):
    v = c.user
    if u.soul != 560 or not u.hp or not b._current_attack(c, v, u):
        return
    # 598: only the completed attack's credited damage, never incidental loss.
    threshold, reduction = MARKS[560][2][:2]
    if c.damage > threshold:
        u.give('减伤', 1, reduction / 100, later=True, removable=False)
        _record(b, u, '下回合攻击减伤', attack_damage=c.damage)


def opponent_use(b, u, v, c):
    # 476: the current opponent actually uses the move, before invalidation.
    if (u.soul != 694 or not u.value('阿尔蒂克首回合') or c.bonus or not v.hp
            or c.target is not u or c.user is not v or u.entries != c.target_entry
            or v.entries != c.user_entry):
        return
    bonus, divisor = MARKS[694][2][1:3]
    if c.move.attack:
        u.charges['阿尔蒂克下次增伤'] = bonus
        _record(b, u, '下次攻击增伤', percent=bonus)
    else:
        amount = v.maxhp // divisor
        b.damage(u, v, amount, '百分比')
        b.heal(u, amount, skill=False)
