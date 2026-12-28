"""Rule 11. Ability, barrier and faith effects with distinct choice and use clocks."""

from .catalog import STAGES
from .oracle import draw
from .state import CONTROL, WEAK, bind_faith, follows


MARKS = {
    885: (
        3584,
        1169,
        (200, 50, 3, 50, 3, 1),
        "开局加200体力上限，双方攻击独立尝试害怕或战阶末百分比伤害",
        "两次失败能否叠加与上限同步当前体力待核",
    ),
    969: (
        3686,
        1265,
        (50, 50, 3, 1, 1),
        "特殊攻击必中、按伤害回复，先手增伤；对方先出手前强化或百分比伤害",
        "先后手截断及多段攻击的恢复时点待核",
    ),
    1113: (
        3840,
        1427,
        (3, 1, 50, 3, 1, 1),
        "未击败随机三项强化、害怕或瘫痪，击败后对方补位触发吸取与强化",
        "双方阵亡、回合结束后击败和换人待核",
    ),
    1458: (
        4239,
        1825,
        (1, 3, 1, 3, 1, 1),
        "回合初按盾生成与回气，战阶末按破盾获得免控和奔涌之潮",
        "盾罩被消耗和禁用是否仍触发待核",
    ),
    1553: (
        4327,
        1912,
        (1, 60, 20, 100, 300, 30, 1),
        "回合初攻击比较和常驻增伤，异常时战神之魂及战魂附体，低伤附真伤",
        "战魂附体以扣气前是否满PP判断，返场重新计时待核",
    ),
    1722: (
        4509,
        2113,
        (3, 1, 1, 2, 1),
        "按体力比、各项等级和当回合攻击伤害独立触发吸取、强化弱化、双异常",
        "随机候选异常范围与三个条件是否同刻取样待核",
    ),
    1761: (
        4246,
        2150,
        (50, 3, 1, 80, 2, 1),
        "先手回合末吸取、成功出手后减伤，回合初有回合效果则先制、焚烬或禁疗",
        "先手受控且未出招时的吸取待核",
    ),
    1781: (
        3705,
        2174,
        (50, 2, 300, 1, 1, 100, 1),
        "先手按速度吸取、后手先制，按己方阵亡数豁免千灭雷翼前若干条件",
        "额外精灵是否计入阵亡及判定顺序待核",
    ),
    1836: (
        4629,
        2230,
        (1, 0),
        "固有与唯一最高PP霜棘先制必中、穿免攻穿限、冻伤或束缚。零体保一仅一次，回合结束后改PP",
        "多段末次、超出标称PP和对方技能结束才保命的细节待核",
    ),
    1952: (
        3766,
        2365,
        (1, 0),
        "攻击命中害怕或吸取，受命中吸强得免伤，击败后继害怕与失败延续",
        "后继异常反弹、连续失败是否反复延续待核",
    ),
    2030: (
        3983,
        2451,
        (1, 0),
        "入场盾、破盾回气、星赎和一次减半重生。异常分档减伤，常态按损气加罩、非致死真伤恢复",
        "重生后参数减半范围、六维取整和盾罩上限待核",
    ),
    2084: (
        4898,
        2506,
        (1, 0),
        "按对方信仰统计增减伤、全员信仰得免疫。非信仰者暴击转信仰，阶段末反馈或回复",
        "同招多段、信仰转移与免暴触发冲突待核",
    ),
}


def initialize(b, u, v):
    b.adjust_hp_stat(u, 200, '燃魂巨兽')


def enter(b, u, v):
    if not u.memory['辰坤重生']:
        u.shield += u.maxhp // 3
        u.charges['辰坤之盾'] = 1


def _wing(b, u, v):
    fallen = sum(not p.hp and not p.reserve for p in b.teams[u.side])
    checks = (u.hp == u.maxhp, u.hp < v.hp, u.up, v.status, v.down)
    u.temp['千灭雷翼'] = tuple(i < fallen or bool(test) for i, test in enumerate(checks))
    if u.temp['千灭雷翼'][0]:
        u.give('必暴', 1, removable=False)


def _star(b, u, v):
    if u.shield and u.charges['辰坤之盾'] and v.temp['已切换']:
        enemy_entry(b, u, v)
    revived = bool(u.memory['辰坤重生'])
    if u.status or (revived and v.status):
        defense = u.stat('def') + u.stat('spd')
        gain, divisor = (3, 5) if revived else (5, 10)
        u.temp['辰坤减攻'] = min(1, defense * gain / (u.maxhp * divisor))
        u.temp['辰坤减粉'] = min(1, u.maxhp * gain / (max(1, defense) * divisor))
    else:
        lost = sum(max(0, v.skills[mid].pp - pp) for mid, pp in v.pp.items())
        cover = lost * v.maxhp // (50 if revived else 100) + u.maxhp // (2 if revived else 3)
        u.temp['辰坤护罩'] = cover
        u.cover += cover


def start(b, u, v):
    if u.soul == 1781:
        _wing(b, u, v)
    elif u.soul == 1553:
        if u.stat('atk') > v.stat('atk'):
            u.temp['先制'] += 1
        if u.stay >= 2:
            u.memory['战神战意'] = min(5, u.memory['战神战意'] + 1)
    elif u.soul == 1458:
        if not u.shield:
            u.shield = u.maxhp // 3
            b.pp(u, 1)
        else:
            u.cover = max(u.cover, v.maxhp // 3)
            b.pp(v, -1)
    elif u.soul == 1761:
        if any(e.removable and e.start <= p.turn < e.stop for p in (u, v) for e in p.effects.values()):
            u.temp['墨纪焚烬'] = 1
            u.temp['先制'] += 1
    elif u.soul == 2084 and all(follows(p, u) for p in b.teams[v.side]):
        u.memory['信仰圆满'] = 1
    elif u.soul == 2030:
        _star(b, u, v)


def immune(b, u, v, kind):
    return u.memory['信仰圆满'] and kind in ('异常', '弱化', '固定', '百分比')


def faith(b, u):
    return sum(follows(p, u) for p in b.teams[1 - u.side])


def damage_bonus(b, u, v, c):
    if u.soul == 2084:
        return faith(b, u) / 5
    if u.soul == 1553:
        return u.memory['战神战意'] / 5
    return (1 if u.hp < v.hp else 0.5) if c.first else 0


def incoming_damage(b, u, v, kind, amount, c):
    if u.soul == 2030:
        if kind == '真实':
            return amount
        return int(amount * (1 - u.temp['辰坤减攻' if kind == '攻击' else '辰坤减粉']))
    if kind == '攻击':
        if c and c.crit:
            u.temp['信仰暴击'] = 1
            if not follows(v, u) and not b.attack_immunity_disabled(u):
                u.temp['信仰抵挡'] += amount
                bind_faith(v, u)
                return 0
        return amount * (10 - faith(b, u)) // 10
    return amount


def _thorns(u, mid):
    return mid in u.skills and (
        (mid == next(iter(u.pp)) and not u.memory['固有霜棘已失']) or u.value('霜棘') == mid
    )


def priority_bonus(b, u, mid):
    return int(_thorns(u, mid))


def sure_hit(b, u, v, c):
    if u.soul == 969:
        return c.move.attack and c.move.special
    return _thorns(u, c.id)


def lethal_damage(b, u, v, kind, amount, c):
    if not u.memory['固有霜棘已失'] and (c or v.temp['使用技能']):
        u.memory['固有霜棘已失'] = 1
        b.cleanse(u)
        return max(0, u.hp - 1)
    return amount


def survive_damage(b, u, v, kind, loss, c):
    if u.hp or not u.shield or u.memory['辰坤重生'] or not u.charges['辰坤之盾']:
        return
    u.memory['辰坤重生'] = 1
    u.charges.pop('辰坤之盾', None)
    u.shield = 0
    for stat in ('atk', 'def', 'spa', 'spd', 'spe'):
        u.base[stat] = max(1, (u.base[stat] + 1) // 2)
    b.limit_hp(u, max(1, (u.maxhp + 1) // 2), src=u, reason='辰坤重生')
    b.set_hp(u, u.maxhp, '复活', reason='辰坤重生')


def after_true(b, u, v):
    if u.hp and u.temp['辰坤护罩']:
        b.heal(u, u.temp['辰坤护罩'], skill=False)
        if b.reverse_up(v):
            b.inflict(u, v, '砥砺')


def selected(b, u, v, mid, other):
    if mid in u.skills and u.skills[mid].attack and (u.value('奔涌之潮') or u.spend('奔涌之潮')):
        u.give('无视强化', 1)
        u.temp['涌潮选择'] = mid


def use(b, u, v, c):
    if u.soul == 1781:
        if c.first:
            b.drain(u, v, u.stat('spe') // 2, skill=False)
        else:
            u.give('先制', 1, 2, later=True, removable=False)
        flags = u.temp.get('千灭雷翼')
        if flags:
            if flags[1]:
                u.shield += 300
            if flags[2]:
                b.change(u, 1)
            if flags[3]:
                b.change(v, -1)
    elif u.soul == 885 and c.move.attack:
        if not b.inflict(u, v, '害怕', chance=0.5):
            u.temp['燃魂附加'] += 1
    elif u.soul == 1761 and c.first:
        u.temp['墨纪先手'] = 1
    elif u.soul == 1836 and _thorns(u, c.id):
        c.thorn = c.uncapped = True


def opponent_use(b, u, v, c):
    if u.soul == 885:
        use(b, u, v, c)
        return True
    if u.hp < v.hp:
        b.change(u, 1)
    if c.first:
        b.damage(u, v, v.maxhp // 3, '百分比')
        if not v.hp:
            b.purge(v)
            c.invalid = True
    return True


def opponent_used(b, u, c):
    if not (c.invalid or c.missed or c.interrupted) and b.steal(u, c.user):
        b.grant_attack_immunity(u, 1)


def used(b, c):
    u, v = c.user, c.target
    landed = not (c.invalid or c.interrupted or c.missed)
    if u.soul == 1781 and u.temp.get('千灭雷翼') and u.temp['千灭雷翼'][4]:
        b.inflict(u, v, '害怕')
    elif u.soul == 1553 and c.move.attack and c.damage < 300:
        b.damage(u, v, u.stat('atk') * 3 // 10, '真实')
    elif u.soul == 1952 and c.move.attack and landed:
        if not b.inflict(u, v, '害怕', chance=1 if u.spend('黑翼补偿') else 0.5):
            u.charges['黑翼补偿'] = 1
            b.drain(u, v, v.maxhp // 3, skill=False)
    elif u.soul == 969 and c.move.attack and c.move.special:
        b.heal(u, c.damage // 2, skill=False)
    elif u.soul == 1458 and u.temp.pop('涌潮选择', None) == c.id:
        b.damage(u, v, u.shield // 2, '百分比')
        b.heal(u, u.cover, skill=False)
    elif u.soul == 1761:
        if u.temp['墨纪先手'] and landed:
            u.give('减伤', 1, 0.5, removable=False)
        if u.temp['墨纪焚烬'] and not b.inflict(u, v, '焚烬', chance=0.8):
            v.give('禁疗', 2, removable=False)
    elif u.soul == 1836 and getattr(c, 'thorn', False):
        if not b.inflict(u, v, '冻伤'):
            b.inflict(u, v, '束缚')
    elif u.soul == 2030 and c.move.attack and u.spend('辰坤石化'):
        b.inflict(u, v, '石化')


def post_ko(b, u, v):
    if u.soul == 1952:
        b.party[v.side]['黑翼恐惧'] = 1
    elif u.soul == 1113:
        b.party[v.side]['战争猎魔'] = 1
        u.temp['猎魔击败'] = 1


def recipient(b, v, team):
    u = b.enemy(v)
    if team.pop('黑翼恐惧', 0) and not b.inflict(u, v, '害怕'):
        for k in STAGES:
            if b.change(v, -1, (k,)):
                b.change(u, 1, (k,))
        team['黑翼恐惧'] = 1
    if team.pop('战争猎魔', 0):
        b.drain(u, v, v.maxhp // 3, skill=False)
        b.change(u, 1)


def shield_broken(b, u, v, kind):
    if u.soul == 1458:
        u.temp['奔涌破盾'] = 1
    elif kind == '盾' and u.spend('辰坤之盾'):
        u.temp['辰坤回气'] = 1


def enemy_entry(b, u, v):
    if u.charges['辰坤之盾'] and u.temp.get('辰坤新敌') != (v.slot, v.entries):
        u.temp['辰坤新敌'] = (v.slot, v.entries)
        if not b.inflict(u, v, '星赎', 3):
            b.inflict(u, u, '砥砺', 3)


def spirit(u):
    u.charges['战魂附体'] = 1
    return True


def finish(b, u, v):
    if u.soul == 1722:
        if u.hp * v.maxhp < v.hp * u.maxhp:
            b.drain(u, v, v.maxhp // 3, skill=False)
        if any(v.stages[k] > u.stages[k] for k in STAGES):
            b.change(u, 1)
            b.change(v, -1)
        if v.temp['造成攻击伤害'] > u.temp['造成攻击伤害']:
            for name in draw(b, u, CONTROL + tuple(sorted(WEAK)), 2):
                b.inflict(u, v, name)
    elif u.soul == 1553 and u.status:
        if u.hp * 5 < u.maxhp * 3:
            b.purge(v)
        spirit(u)
    elif u.soul == 885:
        for _ in range(u.temp['燃魂附加']):
            b.damage(u, v, u.maxhp // 3, '百分比')
    elif u.soul == 1458 and u.temp['奔涌破盾']:
        u.charges['免异常'] += 1
        u.give('奔涌之潮', 1, later=True, removable=False)
    elif u.soul == 2084:
        if u.temp['信仰抵挡']:
            b.damage(u, v, u.temp['信仰抵挡'], '百分比')
        if not u.temp['信仰暴击']:
            b.heal(u, u.maxhp // 4, skill=False)
    elif u.soul == 2030:
        if u.temp['辰坤回气']:
            b.pp(u, 99)
        if u.temp['辰坤减攻'] and not b.inflict(u, v, '星赎'):
            u.charges['辰坤石化'] = 1


def after_turn(b, u, v):
    if u.soul == 1113 and v.hp and not u.temp['猎魔击败']:
        b.change(u, 1, b.rng.sample(STAGES, 3))
        if not b.inflict(u, v, '害怕', chance=0.5):
            b.inflict(u, v, '瘫痪', chance=0.5)
    elif u.soul == 1836:
        for mid in u.pp:
            b.pp(u, b.rng.randint(1, 5) - u.pp[mid], (mid,))
        best = max(u.pp.values())
        if list(u.pp.values()).count(best) == 1:
            u.give('霜棘', 1, max(u.pp, key=u.pp.get), later=True, removable=False)
        else:
            u.give('减伤', 1, 0.25, later=True, removable=False)


def turn_end(b, u, v):
    if u.temp['墨纪先手']:
        b.drain(u, v, v.maxhp // 3, skill=False)


HOOKS = {
    885: dict(initialize=initialize, use=use, opponent_use=opponent_use, finish=finish),
    969: dict(sure_hit=sure_hit, damage_bonus=damage_bonus, used=used, opponent_use=opponent_use),
    1113: dict(after_turn=after_turn, post_ko=post_ko),
    1458: dict(start=start, finish=finish, shield_broken=shield_broken, selected=selected, used=used),
    1553: dict(start=start, finish=finish, used=used, damage_bonus=damage_bonus),
    1722: dict(finish=finish),
    1761: dict(start=start, use=use, used=used, turn_end=turn_end),
    1781: dict(start=start, use=use, used=used),
    1836: dict(
        after_turn=after_turn,
        priority_bonus=priority_bonus,
        sure_hit=sure_hit,
        use=use,
        used=used,
        lethal_damage=lethal_damage,
    ),
    1952: dict(used=used, opponent_used=opponent_used, post_ko=post_ko),
    2030: dict(
        enter=enter,
        start=start,
        enemy_entry=enemy_entry,
        shield_broken=shield_broken,
        finish=finish,
        incoming_damage=incoming_damage,
        survive_damage=survive_damage,
        used=used,
    ),
    2084: dict(
        start=start, finish=finish, damage_bonus=damage_bonus, incoming_damage=incoming_damage, immune=immune
    ),
}
