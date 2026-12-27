"""Rule 5 trial soul branches for owners 2724 through 3378."""
from .terms import references, skill_args, trigger_tag


_WINGS = '神耀能量 2 层免异常和弱化，3 层用招后在场每回合结束后回 1/3，5 层攻击先制 +1'
_WINGS_MISSING = '被击败后复活队友、额外减伤、反弹固伤与第五威力换算'
_HAMO = '回合初体力高于对手则当回合免异常，低于对手则战斗阶段结束回最大体力 1/3'
MARKS = {
    128: (2724, 349, (2, 1, 2), '首次登场前 2 回合免疫异常', '致死伤害留 1 点体力'),
    372: (2987, 685, (50, 1, 8, 8, 3, 1), _WINGS, _WINGS_MISSING),
    574: (2987, 866, (100, 1, 8, 8, 3, 1, 60, 3),
          _WINGS + '，6 层攻击增伤 60%、第五免耗能量，技能击败判定时清空并下回合全技能先制 +3',
          _WINGS_MISSING + '、独立击败后时点'),
    # EID 715 declares six arguments. The original has exactly four and
    # shares only those fields with the enhanced soul.
    395: (3022, 715, (75, 10, 15, 3), _HAMO, '随体力递减的减伤'),
    396: (3022, 715, (75, 10, 15, 3, 20, 20), _HAMO, '随体力递减的减伤、限定体力与减伤'),
    560: (3237, 853, (300, 50, 1, 1),
          '同一在场对手单招攻击实扣高于 300 时下回合攻击减伤 50%',
          '其他来源受击及被击败后置血、消回合与反转'),
    694: (3378, 975, (2, 100, 3, 30, 150, 1),
          '前两次登场当回合封属、下回合封攻，登场首回合对方攻击则下次攻击增伤 100%，'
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
    """Bind only the layer change, yielding to an implemented skill clause."""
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
    # The 2987 skill set has no other non-removable source of either flag.
    # reset_field clears both on departure. Rebuild from the innate mark.
    for key in ('固有免控', '免弱化'):
        if u.memory[_ENERGY] >= 2:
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


def enter(b, u, v):
    if u.soul == 128 and u.entries == 1:
        u.give('固有免控', MARKS[128][2][2], removable=False)
        _record(b, u, '首次登场免异常')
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


def verdict(b, c, ko):
    u = c.user
    if (u.soul not in (372, 574) or not ko or c.target.hp or c.bonus
            or u.entries != c.user_entry):
        return
    if c.id == 19102 and (args := _energy_term(b, c, 865, (2,))):
        _set_energy(b, u, u.memory[_ENERGY] + args[0])
    # A separate post-KO window (414) is unavailable. Limit this to
    # confirmed skill KOs, after applying any 19102 gain at verdict (327).
    if u.soul == 574 and u.memory[_ENERGY] >= 6:
        _set_energy(b, u, 0)
        u.give('神耀先制', 1, MARKS[574][2][7], later=True, removable=False)


def opponent_used(b, u, c):
    v = c.user
    if (u.soul not in (560, 694) or c.bonus or c.target is not u or v is not b.enemy(u)
            or u.entries != c.target_entry or v.entries != c.user_entry
            or not u.hp or u is not b.front(u.side)):
        return
    if u.soul == 560:
        # 598: use only this completed attack's credited damage, never
        # incidental loss or a previous hit, and never infer a death here.
        threshold, reduction = MARKS[560][2][:2]
        if c.move.attack and not (c.invalid or c.missed) and c.damage > threshold:
            u.give('减伤', 1, reduction / 100, later=True, removable=False)
            _record(b, u, '下回合攻击减伤', attack_damage=c.damage)
    elif u.value('阿尔蒂克首回合'):
        # 476: using a skill precedes the check for invalidation.
        bonus, divisor = MARKS[694][2][1:3]
        if c.move.attack:
            u.charges['阿尔蒂克下次增伤'] = bonus
            _record(b, u, '下次攻击增伤', percent=bonus)
        elif v.hp:
            amount = v.maxhp // divisor
            b.damage(u, v, amount, '百分比')
            b.heal(u, amount, skill=False)
