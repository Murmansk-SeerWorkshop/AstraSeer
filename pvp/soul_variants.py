"""Rule 11. Alternate signatures selectable on the same owner as a newer mark."""

from .catalog import STAGES
from .soul_closing import _ratio
from .soul_fire import matches_status
from .soul_moons import machine_cap

MARKS = {
    497: (
        3156,
        801,
        (3, 1, 1),
        "全能力下降时消回合控场，对手攻击造成伤害后随机弱化三项",
        "多次行动和非攻击技能伤害口径待核",
    ),
    709: (
        3396,
        994,
        (1, 1, 50, 50, 3, 1),
        "免弱、选招降全属性、血量差增伤和低血补偿",
        "首回合切入和切换时的比较基准待核",
    ),
    819: (
        3506,
        1103,
        (300, 100, 300, 2, 50, 3, 1),
        "按出手前血量决定攻防，300 以上伤害触发冰封或首招加速",
        "多段攻击合计与吸取先后待核",
    ),
    864: (
        3564,
        1151,
        (60, 1, 40, 2, 1),
        "回合初消强六成焚烬或先制，攻击四成增伤失败封属",
        "攻击无效和封属时点待核",
    ),
    886: (
        3592,
        1173,
        (2, 50, 3, 1),
        "满血先制与缺血增伤，攻击未击败必暴，击败吸取补位者",
        "非攻击致死或复活的归属待核",
    ),
    917: (
        3623,
        1201,
        (50, 80, 50, 2, 1, 2, 1),
        "按体力设闪避和减伤，选攻随机强化，选属下回合先制",
        "必中与强化未生效的条件待核",
    ),
    920: (
        3631,
        1207,
        (300, 1, 3, 19, 1, 1),
        "致命反弹并吸取，下回合先制，强化被消触发瘫痪分支",
        "反弹的伤害类别和锁回合时点待核",
    ),
    956: (
        3670,
        1245,
        (50, 1, 100, 1, 1),
        "随机强化或弱化并必暴，记录敌方能力等级变化生成圣辉之羽",
        "回合内先升后降与多重转化待核",
    ),
    984: (
        3705,
        1284,
        (50, 2, 1, 1, 60, 300, 100, 1),
        "先手按速度补伤、后手先制，出招五种效果择一",
        "随机分支权重与技能无效时点待核",
    ),
    993: (
        3716,
        1292,
        (3, 2, 2, 1),
        "按技能类别获得魔盾，阶段末先恢复再按血量附伤",
        "必中贯穿与受疗降低的折算待核",
    ),
    1043: (
        3763,
        1340,
        (20, 20, 3, 1),
        "首回合免异常、攻击转化，按存活和阵亡数增伤闪避，末段比较体力",
        "强制补位首回合与替身口径待核",
    ),
    1045: (
        3766,
        1344,
        (50, 4, 10, 50, 1, 1, 1),
        "攻击命中害怕或吸取并提高概率，击败后补位判害怕或升降",
        "害怕成功后的概率重置与转移待核",
    ),
    1073: (
        3797,
        1375,
        (300, 50, 80, 50, 1, 100, 1),
        "攻击受伤反弹回血，未受伤判害怕，按先后手分配闪避和暴击",
        "多次受击只触发一次的口径待核",
    ),
    1197: (
        3932,
        1528,
        (2, 10, 50, 300, 1, 100, 300, 1),
        "登场封属，300 体力上下分别加速必暴或定额吸取",
        "月照星魂不在可出战名单，联动增伤待核",
    ),
    1245: (
        3983,
        1583,
        (3, 2, 40, 40, 3, 3, 1),
        "前两次登场护盾，按异常状态和双防计算受伤或加罩回体",
        "双防和体力的分母、护罩清除时点待核",
    ),
    1376: (
        4147,
        1737,
        (50, 100, 30, 30, 1, 1, 1),
        "出招后冰封、附伤及回血，阶段末按体力变化强化或加速",
        "低血恢复基数、反弹与禁疗待核",
    ),
    1408: (
        4184,
        1780,
        (1, 1, 500, 500, 5, 500, 500, 1),
        "先后手扣气、机械与次元领域、主动登场五倍耗气、期末双盾",
        "多领域并存与离场时间待核",
    ),
    1466: (
        4246,
        1833,
        (50, 3, 1, 70, 2, 1),
        "按双方回合效果决定攻击先制、焚烬和禁疗，先手减伤和回合末附伤",
        "双方换人和先手未行动待核",
    ),
    1558: (
        4332,
        1917,
        (70, 50, 100, 3, 1),
        "有异常时七成闪避、受伤减半，阶段末麻痹或回血",
        "必中与额外伤害减免待核",
    ),
    1559: (
        4333,
        1918,
        (2, 2, 2, 50, 3, 1, 3, 1),
        "零气技能封效、主动换入时清气，攻击必暴和吸取分支",
        "换入减伤随技能变更、复合属性技待核",
    ),
    1739: (
        4525,
        2120,
        (1, 0),
        "必中、攻击回血或害怕、借防或封属，首次击败触发法天象地",
        "重置与禁疗及击败当轮扣时待核",
    ),
    1797: (
        4589,
        2190,
        (1, 1, 1),
        "登场烧伤，烧伤锁强化或挡攻击，攻击后补烧伤、失明、焚烬",
        "烧伤被转移和多段抵挡待核",
    ),
    2074: (
        4887,
        2494,
        (100, 15, 200, 5, 500, 1),
        "先制上限、阵亡失先，按对手先制计算保底限伤、附伤和回复",
        "穿限与逐段触发、负先制处理待核",
    ),
}


def _zero(b, v):
    slots = [mid for mid, pp in v.pp.items() if pp]
    if slots:
        mid = b.rng.choice(slots)
        b.pp(v, -99, [mid])
        return mid


def enter(b, u, v):
    if u.soul == 1197:
        v.give('封属', 2, removable=False)
        for p in b.members(u.side):
            if p.uid == 3866:
                p.memory['月照增伤'] = min(50, p.memory['月照增伤'] + 10)
    elif u.soul == 1245 and u.entries <= 2:
        u.shield += u.maxhp // 3
    elif u.soul == 1408:
        u.give('机械领域' if v.hp > 500 else '次元领域', 3, removable=False)
    elif u.soul == 1559:
        for mid, pp in v.pp.items():
            if not pp:
                v.give(f'次元封效{mid}', 2, removable=False)
    elif u.soul == 1797 and v.hp == v.maxhp:
        full = sum(bool(n) and n == v.skills[mid].pp for mid, n in v.pp.items())
        b.inflict(u, v, '烧伤', full + 1)


def enemy_entry(b, u, v):
    if not v.temp['已切换']:
        return
    b.grant_next_crit(u, 2)
    mid = _zero(b, v)
    if mid is not None:
        if v.skills[mid].attack:
            v.give(f'次元减伤{mid}', 2, 0.5, removable=False)
        else:
            b.heal(u, u.maxhp // 3, skill=False)


def mute_hit(b, u, v, c):
    return v.value(f'次元封效{c.original_id or c.id}')


def active(u):
    return any(x.removable and x.start <= u.turn < x.stop for x in u.effects.values())


def start(b, u, v):
    mark = u.soul
    if mark == 497 and v.down == len(STAGES):
        b.purge(v)
        b.inflict(u, v, '害怕')
    elif mark == 709:
        if u.temp['选择技能'] and not v.down:
            b.change(v, -1)
        if u.hp > v.hp:
            u.temp['先制'] += 1
            u.temp['潘多拉强化'] = 1
        u.charges.setdefault('战阶体力', u.hp)
    elif mark == 819:
        u.temp['海皇攻'] = u.hp > v.hp
        u.temp['海皇守'] = u.hp < v.hp
    elif mark == 864:
        if v.up:
            b.clear_stages(v)
            b.inflict(u, v, '焚烬', chance=0.6)
        else:
            u.temp['先制'] += 1
    elif mark == 886:
        if u.hp == u.maxhp:
            u.temp['先制'] += 2
        else:
            u.temp['修罗增伤'] = 1
    elif mark == 917:
        u.temp['幽蝶闪避'] = 0.8 if u.hp < v.hp else 0.5
    elif mark == 956:
        u.temp['天马基准'] = v.stages.copy()
        if b.chance(0.5):
            b.change(u, 1)
        else:
            b.change(v, -1)
            u.give('必暴', 1, removable=False)
    elif mark == 1043 and not u.memory['黎明已用']:
        u.memory['黎明已用'] = 1
        u.give('免异常', 1, removable=False)
        u.give('攻击转化', 1, removable=False)
    elif mark == 1197:
        if v.hp < 300:
            u.temp['攻击先制'] += 1
            u.give('必暴', 1, removable=False)
        elif v.hp > 300:
            u.temp['墨影吸取'] = 1
    elif mark == 1245:
        if u.status:
            physical = max(1, u.stat('def') + u.stat('spd'))
            hp = max(1, u.hp)
            u.temp['辰坤红减'] = min(100, 40 * physical // hp)
            u.temp['辰坤粉减'] = min(100, 40 * hp // physical)
        else:
            u.cover += u.maxhp // 3
            u.temp['辰坤罩'] = 1
    elif mark == 1376:
        u.temp['月冕体力'] = u.hp
    elif mark == 1466:
        u.temp['攻击先制'] += int(active(v))
        u.temp['墨纪焚烬'] = active(u)
    elif mark == 1558 and u.status:
        u.give('闪避攻击', 1, 0.7, removable=False)
        u.temp['鲍尔斯减伤'] = 1
    elif mark == 1739:
        if u.up:
            v.give('封属', 1, removable=False)
        else:
            u.temp['法天借防'] = v.stat('def')


def selected(b, u, v, mid, other):
    if mid not in u.skills:
        return
    if u.soul == 709:
        # A manually advanced start can precede the selection window.
        if b._started_turn == b.turn and not v.down:
            b.change(v, -1)
    elif u.skills[mid].attack:
        chosen = b.rng.sample(STAGES, 2)
        b.change(u, 1, chosen)
        if 'spa' in chosen:
            b.change(u, 2, ('atk', 'spe'))
    else:
        u.give('先制', 1, 2, later=True, removable=False)


def damage_bonus(b, u, v, c):
    if u.soul == 709:
        return 0.5 * u.temp['潘多拉强化']
    if u.soul == 819:
        return int(u.temp['海皇攻'])
    if u.soul == 864:
        return int(bool(getattr(c, 'xiang_bonus', False)))
    if u.soul == 886:
        return 0.5 * u.temp['修罗增伤']
    return 0.2 * sum(1 for p in b.members(u.side) if p is not u and p.hp)


def use(b, u, v, c):
    sid = u.soul
    if sid == 819:
        u.charges.pop('惊涛先制', None)
    elif sid == 864 and c.move.attack:
        c.xiang_bonus = b.chance(0.4)
        if not c.xiang_bonus:
            v.give('封属', 2, removable=False)
    elif sid == 984:
        if c.first:
            b.damage(u, v, u.stat('spe') // 2, '百分比')
        else:
            u.give('先制', 1, 2, later=True, removable=False)
        pick = b.rng.randrange(5)
        if pick == 0:
            b.change(v, -1)
        elif pick == 1:
            b.change(u, 1)
        elif pick == 2:
            b.inflict(u, v, '害怕', chance=0.6)
        elif pick == 3:
            u.shield += 300
        else:
            c.crit = True
    elif sid == 993:
        u.give('暗影魔盾' if c.move.attack else '幽冥魔盾', 2, removable=False)
    elif sid == 1073:
        if c.first:
            u.give('闪避攻击', 1, 0.8, removable=False)
            if c.move.attack:
                c.crit |= b.chance(0.5)
        else:
            u.give('先制', 1, later=True, removable=False)
            c.crit |= c.move.attack
    elif sid == 1408:
        if c.first:
            b.pp(v, -1)
        else:
            _zero(b, v)
    elif sid == 1466 and c.first:
        u.temp['墨纪先手'] = 1
    elif sid == 2074 and c.move.attack:
        c.floor = max(c.floor, v.maxhp * (40 + 5 * _ratio(u, v)) // 100)


def opponent_use(b, u, v, c):
    if not c.move.attack:
        return
    if u.soul == 917:
        c.soul_evasion |= b.chance(u.temp['幽蝶闪避'])
    elif u.soul == 1043:
        c.soul_evasion |= b.chance(0.2 * sum(bool(p.out) for p in b.members(v.side) if p is not v))
    elif u.soul == 1559 and v.value(f'次元减伤{c.original_id or c.id}'):
        c.multiplier *= 0.5


def opponent_used(b, u, c):
    if c.damage:
        u.temp['路希受攻'] = 1


def opponent_action_end(b, u, v):
    if u.hp and v.hp and u.temp.pop('路希受攻', 0):
        b.change(v, -1, b.rng.sample(STAGES, 3))


def old_immune(b, u, v, kind):
    return kind == '弱化'


def prevent_removal(b, u, v, kind):
    return kind == '强化' and matches_status(b, v, '烧伤')


def guaranteed(b, u, v, c):
    return True


def wave_priority(b, u, mid):
    return u.charges['惊涛先制']


def extra_attack_reduction(b, u, v, c):
    return 0.5 if u.soul == 917 or u.temp['海皇守'] else 0


def boosts_cleared(b, u, v, removed):
    if not b.inflict(u, v, '瘫痪'):
        b.purge(v)
        v.give('必暴', 1, later=True, removable=False)


def _cap(u, v):
    return max(0, 100 - 15 * _ratio(u, v))


def incoming_damage(b, u, v, kind, amount, c):
    if kind == '攻击':
        if u.soul == 920 and c and c.crit:
            b.damage(u, v, amount, '百分比', reflected=True)
            b.drain(u, v, 300, skill=False)
            u.give('先制', 1, 3, later=True, removable=False)
            return 0
        if u.soul == 1408 and u.value('机械领域'):
            return machine_cap(b, u, v, amount, c, 60)
        if u.soul == 1797 and matches_status(b, u, '烧伤') and not b.attack_immunity_disabled(u):
            return 0
        if u.soul == 2074 and not (c and getattr(c, 'uncapped', False)):
            from .soul_group_b_early import _bypasses_cap

            if not _bypasses_cap(b, v, c):
                return min(amount, u.maxhp * _cap(u, v) // 100)
    if u.soul == 1245 and kind in ('固定', '攻击'):
        key = '辰坤红减' if kind == '攻击' else '辰坤粉减'
        return amount * (100 - u.temp[key]) // 100
    if u.soul == 1558 and u.temp['鲍尔斯减伤']:
        return amount // 2
    return amount


def received(b, u, v, kind, loss, c):
    if kind == '攻击':
        b.heal(u, 2 * (200 - _cap(u, v)), skill=False)


def dealt_damage(b, u, v, kind, loss, c):
    if kind == '攻击' and loss and v.hp:
        b.damage(u, v, 500 * (40 + 5 * _ratio(u, v)) // 100, '固定')


def defeated(b, u, v):
    v.give('失先', 1, missed_window=True, removable=False)


def on_attack(b, u, v, c):
    if u.soul == 819 and c.damage > 300:
        b.inflict(u, v, '冰封')
    if u.soul == 1073 and c.damage and not u.temp['魔眼反弹']:
        u.temp['魔眼反弹'] = 1
        b.damage(u, v, 300, '固定', reflected=True)
        b.heal(u, 300, skill=False)


def used(b, c):
    u, v = c.user, c.target
    attack = c.move.attack
    connected = attack and not (c.invalid or c.missed or c.interrupted)
    if u.soul == 819:
        if c.damage > 300:
            u.charges['惊涛先制'] = 2
        if u.temp['海皇守']:
            b.drain(u, v, v.maxhp // 3, skill=False)
    elif u.soul == 1045 and connected:
        chance = min(1, 0.5 + 0.1 * u.charges['黑翼补正'])
        if b.inflict(u, v, '害怕', chance=chance):
            u.charges.pop('黑翼补正', None)
        else:
            b.drain(u, v, v.maxhp // 4, skill=False)
            u.charges['黑翼补正'] += 1
    elif u.soul == 1197 and connected and u.temp['墨影吸取']:
        b.drain(u, v, 300, skill=False)
    elif u.soul == 1376 and attack:
        if b.inflict(u, v, '冰封', chance=0.5):
            u.give('必暴', 1, later=True, removable=False)
        else:
            amount = v.maxhp * 3 // 10
            b.damage(u, v, amount, '固定')
            if u.hp * 10 < u.maxhp * 3:
                b.heal(u, amount, skill=False)
    elif u.soul == 1466:
        if u.temp['墨纪先手'] and not (c.invalid or c.missed):
            u.give('减伤', 1, 0.5, removable=False)
        if u.temp['墨纪焚烬'] and not b.inflict(u, v, '焚烬', chance=0.7):
            v.give('禁疗', 2, removable=False)
    elif u.soul == 1559 and attack:
        if c.crit:
            _zero(b, v)
        else:
            b.drain(u, v, v.maxhp // 3, skill=False)
    elif u.soul == 1739 and attack:
        if u.value('法天象地'):
            b.drain(u, v, 300, skill=False)
        if not b.heal(u, c.damage, skill=False):
            b.inflict(u, v, '害怕')
    elif u.soul == 1797 and attack:
        b.inflict(u, v, '失明' if matches_status(b, v, '烧伤') else '烧伤')
        if not c.damage or matches_status(b, u, '烧伤'):
            b.inflict(u, v, '焚烬')


def verdict(b, c, ko):
    if ko:
        b.party[c.target.side]['修罗吸取'] = 1
    elif c.move.attack:
        c.user.give('必暴', 1, later=True, removable=False)


def post_ko(b, u, v):
    if u.soul == 1045:
        b.party[v.side]['天马恐惧'] = 1
    elif u.soul == 1739 and not u.memory['法天已用']:
        u.memory['法天已用'] = 1
        b.set_hp(u, u.maxhp, '体力调整', reason='法天象地·君')
        b.pp(u, 99)
        b.cleanse(u)
        for name in ('免异常', '先制', '法天象地'):
            u.give(name, 3, removable=False)


def successor(b, v):
    team = b.party[v.side]
    u = b.enemy(v)
    if team.pop('修罗吸取', 0):
        b.drain(u, v, v.maxhp // 3, skill=False)
    if team.pop('天马恐惧', 0) and not b.inflict(u, v, '害怕', chance=0.5):
        b.change(v, -1)
        b.change(u, 1)


def finish(b, u, v):
    third = u.maxhp // 3
    if u.soul == 709:
        if u.hp * 2 < u.charges['战阶体力']:
            b.heal(u, third, skill=False)
            b.damage(u, v, third, '百分比')
        u.charges['战阶体力'] = u.hp
    elif u.soul == 956:
        if any(v.stages[k] > n for k, n in u.temp.get('天马基准', {}).items()):
            for gate in ('免异常', '免弱化', '攻击转化', '圣辉之羽'):
                u.give(gate, 1, later=True, removable=False)
    elif u.soul == 993:
        b.heal(u, third, skill=False)
        if u.hp < v.hp:
            b.damage(u, v, third, '百分比')
    elif u.soul == 1043:
        if u.hp > v.hp:
            u.give('弹控', 2, removable=False)
        elif u.hp < v.hp:
            b.heal(u, third, skill=False)
            b.damage(u, v, third, '百分比')
    elif u.soul == 1073 and not u.temp['魔眼反弹']:
        b.inflict(u, v, '害怕', chance=0.5)
    elif u.soul == 1376:
        before = u.temp.get('月冕体力', u.hp)
        if u.hp > before:
            b.change(u, 1)
        elif u.hp < before:
            u.give('攻击先制', 1, later=True, removable=False)
    elif u.soul == 1408:
        if u.temp['实受攻击伤害']:
            if u.value('机械领域'):
                u.give('先制', 1, later=True, removable=False)
            elif u.value('次元领域'):
                b.drain(u, v, v.maxhp // 3, skill=False)
        if any(u.value(k) and u.effects[k].stop == u.turn + 1 for k in ('机械领域', '次元领域')):
            u.shield += 500
            u.cover += 500
    elif u.soul == 1558:
        if u.status:
            b.inflict(u, v, '麻痹')
        else:
            b.heal(u, third, skill=False)


def turn_end(b, u, v):
    if u.soul == 1245 and u.temp['辰坤罩'] and not u.cover:
        b.heal(u, u.maxhp // 3, skill=False)
    elif u.soul == 1466 and u.temp['墨纪先手']:
        b.damage(u, v, v.maxhp // 3, '百分比')


HOOKS = {
    497: dict(start=start, opponent_used=opponent_used, opponent_action_end=opponent_action_end),
    709: dict(immune=old_immune, start=start, selected=selected, damage_bonus=damage_bonus, finish=finish),
    819: dict(
        start=start,
        use=use,
        priority_bonus=wave_priority,
        on_attack=on_attack,
        used=used,
        damage_bonus=damage_bonus,
        extra_attack_reduction=extra_attack_reduction,
    ),
    864: dict(start=start, use=use, damage_bonus=damage_bonus),
    886: dict(start=start, damage_bonus=damage_bonus, verdict=verdict),
    917: dict(
        start=start, selected=selected, opponent_use=opponent_use, extra_attack_reduction=extra_attack_reduction
    ),
    920: dict(incoming_damage=incoming_damage, boosts_cleared=boosts_cleared),
    956: dict(start=start, finish=finish),
    984: dict(use=use),
    993: dict(use=use, finish=finish),
    1043: dict(start=start, damage_bonus=damage_bonus, opponent_use=opponent_use, finish=finish),
    1045: dict(used=used, post_ko=post_ko),
    1073: dict(on_attack=on_attack, finish=finish, use=use),
    1197: dict(enter=enter, start=start, used=used),
    1245: dict(enter=enter, start=start, incoming_damage=incoming_damage, turn_end=turn_end),
    1376: dict(start=start, used=used, finish=finish),
    1408: dict(enter=enter, use=use, incoming_damage=incoming_damage, finish=finish),
    1466: dict(start=start, use=use, used=used, turn_end=turn_end),
    1558: dict(start=start, incoming_damage=incoming_damage, finish=finish),
    1559: dict(
        enter=enter, enemy_entry=enemy_entry, opponent_use=opponent_use, mute_hit=mute_hit, used=used
    ),
    1739: dict(start=start, sure_hit=guaranteed, used=used, post_ko=post_ko),
    1797: dict(enter=enter, prevent_removal=prevent_removal, incoming_damage=incoming_damage, used=used),
    2074: dict(
        use=use,
        incoming_damage=incoming_damage,
        received=received,
        dealt_damage=dealt_damage,
        defeated=defeated,
    ),
}
