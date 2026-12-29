"""Rule 11. Compare turn snapshots and use the active slot's PP only at the proper window."""

from .catalog import effectiveness
from .trial_extra_c_common import male

MARKS = {
    697: (
        3383,
        982,
        (2, 0),
        "体力比较消回合免异常，击败回满体力和气，奇迹之力走通用判定",
        "奇迹之力与其他倍数增伤合并顺序待核",
    ),
    856: (3554, 1145, (1, 1, 3, 1), "速度命中弱化与攻击实损分支先制或免疫", "战阶结束后补伤的时点待核"),
    921: (
        3627,
        1205,
        (50, 50, 1),
        "命中前消回合，按先手一方获得免弱化或免异常与增减伤",
        "未命中、动作失效与多段触发点待核",
    ),
    1149: (
        3880,
        1467,
        (25, 50, 300, 300, 3, 1),
        "天敌增减伤，回合初附盾罩，对方出手流程结束时缺盾或罩回复与附伤",
        "多次出手流程与盾罩叠加待核",
    ),
    1597: (
        4372,
        1958,
        (100, 1, 30, 1, 30, 120, 1),
        "登场首命中前睡眠，按性别施加迷阵、判定强化与解除后的禁换失先易伤",
        "体力药剂反转，双换解除时点待核",
    ),
    1645: (
        4430,
        2031,
        (200, 50, 2, 1),
        "按上限差增加威力，攻击回血，击败封后继一次属性或未击败强化特攻",
        "多段、未命中和同归于尽时点待核",
    ),
    1717: (
        4503,
        2108,
        (2, 2, 0, 100, 1),
        "回合初强化，未强化禁换，任一方用招后零气附流血或回满和禁附加",
        "技能附加效果的排除范围、连续触发待核",
    ),
    1826: (
        4620,
        2213,
        (1, 0),
        "出战点烛扣气与前一只回气，按实扣量分支；最低非零、最高气触发先制、命中、穿免和威力",
        "回气分配、扣气不足十时保留一点和并列处理待核",
    ),
    1846: (
        4646,
        2244,
        (1, 30, 300, 0, 150, 150, 600, 1),
        "体力比较减先制、免异常或减伤。高伤次回合免气限制，零气后永久抬高伤害下限",
        "伤害下限与限伤及多段顺序待核",
    ),
    1912: (
        4709,
        2314,
        (2, 100, 1),
        "半血以下用招尝试麻痹，失败交换血量百分比，击败时传递异常",
        "百分比取整、继承异常是否绕过免疫待核",
    ),
    1948: (
        4745,
        2354,
        (40, 50, 1),
        "读取队友部分击败特性，记录猎物、消耗魂层，按体力比较触发真伤、增粉和可继承击败效果",
        "依赖专属层数、变身、重启自身入场的击败效果和猎物变更待核",
    ),
    2175: (
        4974,
        2585,
        (1, 0),
        "对方攻击时减伤并按300分界；属性技能瘫痪、消回合和混乱。自身瘫痪转换超频",
        "麻痹类抗性和多段实受值待核",
    ),
}

# Some KO clauses also require a resource unique to the original owner.
# Those still generate a hunting soul, but never fabricate those resources.
VICTORIES = frozenset(
    (574, 697, 796, 951, 1113, 1645, 1713, 1727, 1733, 1751, 1805, 1834, 1886, 1912, 1939, 1952, 1973, 2127)
)


def _steal(b, u, v):
    u.charges['烛'] = 1
    previous = b.previous_member(u.side)
    target = tuple(previous.pp) if previous and previous.hp else ()
    spent = 0
    for i, mid in enumerate(v.pp):
        n = max(0, -b.pp(v, -2, [mid]))
        spent += n
        if n and i < len(target):
            b.pp(previous, n, [target[i]])
    if spent >= 10:
        b.pp(u, 99)
        b.pp(v, 99)
    else:
        v.give('保留首气', b.limit, removable=False)
        if not b.inflict(u, v, '烧伤'):
            for mid in v.pp:
                b.pp(v, 1 - v.pp[mid], [mid])


def _quarry(b, u):
    return next((p for p in b.members(1 - u.side) if p.memory['狩杀之的'] and p.hp), None)


def enter(b, u, v):
    if u.soul == 1826:
        _steal(b, u, v)
    elif u.soul == 1597:
        u.charges['灵狐首招'] = 1
        if male(b, v):
            v.charges['失心迷阵'] = 1
    else:
        powers = tuple(sorted({p.soul for p in b.members(u.side) if p is not u and p.soul in VICTORIES}))
        u.charges['狩杀之魂'] = len(powers)
        u.marks['猎魂'] = powers
        if not _quarry(b, u) and v.hp:
            mark(b, u, v)


def mark(b, u, v):
    if not v.hp or v.memory['狩杀之的']:
        return
    for p in b.teams[v.side]:
        p.memory.pop('狩杀之的', None)
    v.memory['狩杀之的'] = 1
    if v is b.front(v.side):
        old = v.maxhp
        # 286 specifies a 60% deduction. Track the actual rounded loss.
        cap = old - old*60//100 if b.rules_version >= 13 else old*2//5
        b.limit_hp(v, max(1, cap), src=u, reason='狩杀之的')
        v.memory['狩杀暂扣'] += old - v.maxhp
        v.shield += v.hp
        v.cover += v.hp


def remove_limits(b):
    for team in b.teams:
        for p in team:
            if n := p.memory.pop('狩杀暂扣', 0):
                b.adjust_hp_stat(p, n, '狩杀之的归还', raise_current=False)


def first_pp(u, mid):
    return bool(u.pp.get(mid)) and u.pp[mid] == min(n for n in u.pp.values() if n)


def mute_hit(b, u, v, c):
    key = c.original_id or c.id
    old = c.pp_before_use if c.pp_before_use is not None else v.pp.get(key)
    return bool(u.charges['烛'] and old and old >= max(v.pp.values()))


def before_impact(b, u, v, c):
    if u.soul == 1597:
        if u.spend('灵狐首招') and not b.inflict(u, v, '睡眠'):
            b.purge(v)
    elif c.user is u:
        if c.move.attack:
            b.purge(v)
        if c.first:
            u.give('免弱化', 1, removable=False)
            u.temp['弗里德先手'] = 1
    elif c.first:
        u.give('免异常', 1, removable=False)
        u.temp['弗里德后手'] = 1


def start(b, u, v):
    if u.soul == 1597:
        if v.charges['失心迷阵']:
            b.change(u, 1, ('def', 'spd', 'acc'))
            u.temp['狐御'] = 1
        else:
            b.change(v, -1, ('def', 'spd', 'acc'))
            u.temp['狐袭'] = 1
    elif u.soul == 1149:
        u.shield += 300
        u.cover += 300
    elif u.soul == 856:
        b.change(v, -1, ('spe', 'acc'))
    elif u.soul == 1948 and u.charges['狩杀之魂']:
        if target := _quarry(b, u):
            u.temp['猎物槽'] = target.slot + 1
            u.temp['狩杀威力'] = v.hp >= target.hp
            u.temp['狩杀增幅'] = v.hp <= target.hp
    elif u.soul == 697 and u.hp < v.hp and b.purge(v):
        u.charges['免异常'] += 2
    elif u.soul == 1846:
        if u.hp > v.hp:
            u.give('免弱化异常', 1, removable=False)
            v.give('降先制', 1, removable=False)
        elif u.hp < v.hp:
            u.give('免异常', 1, removable=False)
            u.temp['时钟减伤'] = 1
    elif u.soul == 1645 and u.hp < v.hp:
        u.temp['极光威力'] = min(200, abs(u.maxhp - v.maxhp))
    elif u.soul == 1717:
        b.change(u, 2, ('atk', 'def'))
    elif u.soul == 1912:
        u.temp['预言麻痹'] = u.low


def _hunt(b, u, v, c):
    strong, weak = u.temp['狩杀威力'], u.temp['狩杀增幅']
    if not ((strong and weak) or ((strong or weak) and u.spend('狩杀之魂'))):
        return
    if strong:
        p = b.teams[v.side][u.temp['猎物槽'] - 1]
        b.damage(u, v, c.power, '真实')
        if p is not v and p.hp:
            b.damage(u, p, min(c.power, max(0, p.hp - 1)), '真实')
    if weak:
        u.temp['猎魂增粉'] = 1


def use(b, u, v, c):
    if u.soul == 1912 and u.temp['预言麻痹'] and not b.inflict(u, v, '麻痹') and u.hp and v.hp:
        left, right = u.hp * v.maxhp // u.maxhp, v.hp * u.maxhp // v.maxhp
        b.set_hp(u, max(1, right), '交换体力', reason='原始预言')
        b.set_hp(v, max(1, left), '交换体力', src=u, reason='原始预言')
    elif c.move.attack:
        if u.soul == 1826 and not u.charges['烛']:
            old = c.pp_before_use if c.pp_before_use is not None else u.pp.get(c.id)
            key = c.original_id or c.id
            if old and all(not pp or old <= pp for mid, pp in u.pp.items() if mid != key):
                c.ignore_positive_defense = c.thorn = True
            if old and old >= max(u.pp.values()):
                c.ignore_shield = True
                c.power *= 2
        elif u.soul == 1948:
            _hunt(b, u, v, c)
        elif u.soul == 1846:
            c.floor = max(c.floor, u.memory['时钟最低伤害'])
        elif u.soul == 1645:
            c.power += u.temp['极光威力']


def incoming_damage(b, u, v, kind, amount, c):
    if u.soul == 1846 and u.temp['时钟减伤']:
        return amount * 7 // 10
    if kind == '攻击':
        if u.soul == 921 and u.temp['弗里德后手']:
            return amount // 2
        if u.soul == 1597 and u.temp['狐御']:
            return amount * 7 // 10
        if u.soul == 1149 and effectiveness(v.element, u.element) > 1:
            return amount * 3 // 4
        if u.soul == 2175 and u.temp['髓影减伤']:
            return amount * 3 // 4
    return amount


def damage_bonus(b, u, v, c):
    if u.soul == 1149:
        return 0.5 if effectiveness(u.element, v.element) > 1 else 0
    if u.soul == 1948:
        return u.memory['猎魂厉魇'] / 10
    if u.soul == 921:
        return 0.5 * int(c.first or bool(u.temp['弗里德先手']))
    return 0.3 * u.temp['狐袭']


def _bleed(b, u, v):
    if 0 in u.pp.values() and not b.inflict(u, v, '流血'):
        b.pp(u, 99)
        v.give('技能命中失效', 1, later=True, removable=False)


def opponent_use(b, u, v, c):
    if c.move.attack:
        u.temp['髓影减伤'] = 1
    elif not b.inflict(u, v, '瘫痪', 1 + u.charges['髓影延长']):
        b.purge(v)
        b.inflict(u, v, '混乱')
    return True


def opponent_used(b, u, c):
    if u.soul == 1717:
        _bleed(b, u, c.user)
    elif c.move.attack:
        if u.temp['实受攻击伤害'] > 300:
            b.inflict(u, c.user, '瘫痪', 1 + u.charges['髓影延长'])
        elif u.temp['实受攻击伤害'] < 300:
            b.heal(u, u.maxhp // 4, skill=False)


def opponent_action_end(b, u, v):
    if u.hp and (not u.shield or not u.cover):
        b.heal(u, u.maxhp // 3, skill=False)
        b.damage(u, v, u.maxhp // 3, '百分比')


def used(b, c):
    u, v = c.user, c.target
    if u.soul == 1717:
        _bleed(b, u, v)
    elif u.soul == 1846:
        if c.damage > 300:
            u.give('时钟豁免', 1, later=True, removable=False)
        if u.pp.get(c.original_id or c.id) == 0:
            u.memory['时钟最低伤害'] = min(600, 150 + u.memory['时钟最低伤害'])
    elif c.move.attack:
        b.heal(u, c.damage // 2, skill=False)


def allow_zero_pp(b, u, v, mid):
    return u.value('时钟豁免')


def verdict(b, c, ko):
    if c.move.attack:
        if ko:
            b.party[c.target.side]['极光封属'] = 1
        else:
            b.change(c.user, 2, ('spa',))


def _transfer(b, u, v):
    if '麻痹' in v.status:
        b.party[v.side]['预言传递'] = {k: v.remaining(stop) for k, stop in v.status.items()}


def post_ko(b, u, v):
    if u.soul == 1912:
        _transfer(b, u, v)
        return
    if u.soul == 697:
        b.heal(u, u.maxhp, skill=False)
        b.pp(u, 99)
        return
    for sid in u.marks.get('猎魂', ()):
        if sid == 697:
            b.heal(u, u.maxhp, skill=False)
            b.pp(u, 99)
        elif sid == 951:
            u.memory['猎魂厉魇'] += 1
        elif sid == 1113:
            b.party[v.side]['战争猎魔'] = 1
        elif sid == 1645:
            b.party[v.side]['极光封属'] = 1
        elif sid == 1733 and v.status:
            u.give('先制', b.limit, 1 + u.value('先制'), removable=False)
        elif sid == 1751:
            b.grant_attack_immunity(u, 1)
        elif sid == 1912:
            _transfer(b, u, v)
        elif sid == 1939 and not u.memory['猎魂法天']:
            u.memory['猎魂法天'] = 1
            b.set_hp(u, u.maxhp, '体力调整', reason='法天象地·君')
            b.pp(u, 99)
            b.cleanse(u)
            u.give('免异常', 3, removable=False)
            u.give('先制', 3, removable=False)
        elif sid == 1952:
            b.party[v.side]['黑翼恐惧'] = 1


def finish(b, u, v):
    if u.soul == 1717:
        if not u.up:
            v.give('禁换', 1, later=True, removable=False)
    elif '瘫痪' in u.status:
        turns = 2 * u.remaining(u.status['瘫痪'])
        b.cleanse(u, ['瘫痪'])
        if turns and b.inflict(u, u, '超频', turns):
            u.charges['髓影延长'] = 1


def turn_end(b, u, v):
    key = '免攻击' if u.temp['实受攻击伤害'] else '先制'
    u.give(key, 1, 1 if key == '免攻击' else 3, later=True, removable=False)


def after_turn(b, u, v):
    if '烧伤' in v.status and u.spend('烛'):
        b.cleanse(v, ['烧伤'])
        b.inflict(u, v, '焚烬')


def maze(b, u):
    v = b.enemy(u)
    if u.charges['失心迷阵'] and not (u.up or u.down or v.up or v.down):
        u.charges.pop('失心迷阵', None)
        for key in ('禁换', '失先', '失心易伤'):
            u.give(key, 1, later=True, removable=False)


HOOKS = {
    697: dict(start=start, post_ko=post_ko),
    856: dict(start=start, turn_end=turn_end),
    921: dict(before_impact=before_impact, incoming_damage=incoming_damage, damage_bonus=damage_bonus),
    1149: dict(
        start=start,
        damage_bonus=damage_bonus,
        incoming_damage=incoming_damage,
        opponent_action_end=opponent_action_end,
    ),
    1597: dict(
        enter=enter,
        before_impact=before_impact,
        start=start,
        damage_bonus=damage_bonus,
        incoming_damage=incoming_damage,
    ),
    1645: dict(start=start, use=use, used=used, verdict=verdict),
    1717: dict(start=start, finish=finish, used=used, opponent_used=opponent_used),
    1826: dict(enter=enter, after_turn=after_turn, use=use, mute_hit=mute_hit),
    1846: dict(start=start, use=use, used=used, incoming_damage=incoming_damage, allow_zero_pp=allow_zero_pp),
    1912: dict(start=start, use=use, post_ko=post_ko),
    1948: dict(enter=enter, start=start, use=use, post_ko=post_ko, damage_bonus=damage_bonus),
    2175: dict(
        opponent_use=opponent_use, opponent_used=opponent_used, incoming_damage=incoming_damage, finish=finish
    ),
}
