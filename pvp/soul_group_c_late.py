"""Rule 5 trial callbacks for seven soulmarks, SeerAPI 4c7b35c4."""
from dataclasses import replace
from .soul_group_c_common import active, attack_bonus, current_cast, recorder


_OPHELIA = '唯一存活时登场限一次回满体力和 PP，第五转为本系特攻'
_STARS = '，已有命运晨星每层攻伤增减 10%，回合结束时减一层'
_MISSING = '队伍及自身支援、晨星生成与免控、粉伤增减、免秒杀及第五技能词条'
MARKS = {
    1839: (4633, 2238, (1, 3, 1, 1, 200, 1),
           '回合初按对方异常和弱化分判先制、用招后定额吸取、降速和攻击限伤，对方用招后寄生、流血及失败补偿',
           '整招多段累计限伤与其他限伤的独立叠加'),
    1841: (4636, 2242, (30, 50, 25, 3),
           '回合初反转弱化成功回 30%，原无弱化时攻伤提升 50%、承受攻伤减少 25%',
           '被击败后消强、消回合及己方必暴'),
    1845: (4644, 2231, (1, 0),
           '先手命中按四种构造去重，守备缺项减伤与攻击回气，激发增伤与攻击先制',
           '无法行动时的额外行动、构造原技能效果与实际生效判据'),
    1847: (4647, 2235, (3, 3, 50, 35, 25, 50, 100),
           '天敌登场与用攻击后挂星芳之缠，已缠时自身攻击追加百分比伤害，回合初比体力减伤或回合结束后回血',
           '星芳之缠输出降幅原参和文字有异，队友受益、火系解缠真伤及逐段判定'),
    1898: (4697, 2298, (100, 100, 350, 1),
           '命中无异常目标附加失明或失神，已有异常且结算时满 PP 转睡眠，回合结束后回血 350、回复后低于半血下回合先制 +1',
           '高体力下回合使用技能时固伤、已异常且 PP 非满的有争议分支'),
    1901: (4706, 2291, (1, 0), _OPHELIA + '（初始威力 0）' + _STARS, _MISSING),
    1940: (4706, 2344, (1, 0), _OPHELIA + '（初始威力 160）' + _STARS + '并按余层回血', _MISSING),
}

# Skills 37354 / 28725 / 28726 / 37357 carry hit effects 2149..2152.
# Record eligibility for the soul only. The skill clauses belong to the skill table.
_STRUCTURES = {37354: '构造I', 28725: '构造II', 28726: '构造III', 37357: '构造IV'}


_record = recorder(MARKS)


def _attack_reduction(u, percent):
    # The current engine has a single timed reduction slot, also used by 599.
    # Keep a skill's independent duration and removability if that slot is busy.
    old = u.effects.get('减伤')
    if percent and (not old or old.stop <= u.turn):
        u.give('减伤', 1, percent / 100, removable=False)


def _alone(b, u):
    return not any(p is not u and not p.memory['消逝'] and (p.hp or (p.reserve and p.reserve.hp))
                   for p in b.teams[u.side])


def enter(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.temp['魂印攻伤百分数']:
        attack_bonus(u, 0)
    if u.soul == 1847 and v.hp:
        from .catalog import effectiveness
        if effectiveness(u.element, v.element) > 1:
            v.give('星芳之缠', MARKS[1847][2][0], removable=False)
            _record(b, u, '天敌登场附加星芳之缠')
    elif u.soul in (1901, 1940) and not u.memory['赫星黎明转化'] and _alone(b, u):
        u.memory['赫星黎明转化'] = 1
        b.heal(u, u.maxhp, skill=False)
        b.pp(u, 99)
        # 13747 and 13748 have the same PP, priority, accuracy and ordered
        # effects as 28886. Keep its action/PP key and the shared Skill intact.
        # Glossary 357. The opaque (1, 0) does not encode either attack panel.
        fifth = u.skills[28886]
        # advice.fork shares this lookup with the original until a form changes.
        u.skills = u.skills.copy()
        u.skills[28886] = replace(fifth, attack=True, special=True, element=u.element,
                                  power=160 if u.soul == 1940 else 0, crit=.0625)
        _record(b, u, '终梦·赫星黎明转为本系特殊攻击')


def start(b, u, v):
    if not active(b, u, MARKS):
        return
    args = MARKS[u.soul][2]
    if u.soul == 1839 and v.hp:
        power = sum(m.power for m in u.skills.values() if m.attack)
        if not v.status:
            u.give('腐坏先制', 1, args[0], removable=False)
            u.give('腐坏吸取', 1, power, removable=False)
            _record(b, u, f'先制 +{args[0]}，用招后吸取 {power}')
        if not v.down:
            b.change(v, -args[1], ('spe',))
            if power and '承伤上限' not in u.effects:
                u.give('承伤上限', 1, power, removable=False)
                _record(b, u, f'攻击承伤上限 {power}')
    elif u.soul == 1841:
        if u.down:
            reversed_keys = b.reverse_down(u)
            if any(u.stages[key] > 0 for key in reversed_keys):
                b.heal(u, u.maxhp * args[0] // 100, skill=False)
                _record(b, u, '反转弱化后回复')
        else:
            attack_bonus(u, args[1])
            _attack_reduction(u, args[2])
            _record(b, u, '无弱化时提升攻击伤害')
    elif u.soul == 1845:
        count = sum(bool(u.charges[key]) for key in _STRUCTURES.values())
        if count < 2:
            _attack_reduction(u, 10 * (len(_STRUCTURES) - count))
            u.give('德莱赫默守备', 1, removable=False)
        else:
            attack_bonus(u, 15 * count)
            u.give('德莱赫默激发', 1, removable=False)
        _record(b, u, f'德莱赫默持有 {count} 种构造')
    elif u.soul == 1847 and v.hp:
        if u.hp > v.hp:
            _attack_reduction(u, args[2])
        elif u.hp < v.hp:
            u.give('星芳回复', 1, args[3], removable=False)
            _record(b, u, '回合结束后回复')
    elif u.soul in (1901, 1940) and u.memory['命运晨星']:
        layers = u.memory['命运晨星']
        attack_bonus(u, 10 * layers)
        _attack_reduction(u, layers * 10)
        _record(b, u, f'命运晨星 {layers} 层')


def priority_bonus(b, u, mid):
    if not active(b, u, MARKS) or mid not in u.skills:
        return 0
    if u.soul == 1839:
        return u.value('腐坏先制')
    if u.soul == 1845 and u.skills[mid].attack:
        return u.value('德莱赫默激发')
    if u.soul == 1898:
        return u.value('华光先制')
    return 0


def _applied(b, u, v, name):
    # Glossary 319. A conversion to 星赐 is not the requested result.
    before = v.status.get(name, 0)
    return b.inflict(u, v, name) and v.status.get(name, 0) > before


def opponent_used(b, u, c):
    v = c.user
    if u.soul != 1839 or not active(b, u, MARKS) or not v.hp or u is not c.target or not current_cast(b, c):
        return
    down, ailment = bool(u.down), bool(u.status)
    multiplier = 2 if down and ailment else 1
    heal, step = MARKS[1839][2][-2:]
    if down and not _applied(b, u, v, '寄生'):
        b.heal(u, heal * multiplier, skill=False)
        _record(b, u, '寄生未触发，回复体力')
    if ailment and not _applied(b, u, v, '流血'):
        # b.shorten would immediately expire a one-turn ailment.
        for name, stop in u.status.items():
            u.status[name] = max(u.turn + 1, stop - step * multiplier)
        _record(b, u, '流血未触发，缩短自身异常至至少 1 回合')


def used(b, c):
    u, v = c.user, c.target
    if not active(b, u, MARKS) or not current_cast(b, c):
        return
    hit = c.bypass or not (c.invalid or c.missed)
    if u.soul == 1845 and c.first and c.id in _STRUCTURES and hit and (c.bypass or not c.hit_muted):
        key = _STRUCTURES[c.id]
        if not u.charges[key]:
            u.charges[key] = 1
            _record(b, u, '德莱赫默获得' + key)
    if not v.hp:
        return
    if u.soul == 1839 and u.value('腐坏吸取'):
        b.drain(u, v, u.value('腐坏吸取'), '固定', skill=False)
    elif u.soul == 1847 and c.move.attack:
        args = MARKS[1847][2]
        # Resolve an older mark before this use refreshes it. Glossary 268
        # agrees with the sixth parameter. The fifth is disputed (25 vs 50).
        if v.value('星芳之缠') and c.damage > 0 and not c.invalid and not c.missed:
            b.damage(u, v, c.damage * args[5] // 100, '百分比', reason='星芳之缠')
        if u.hp and v.hp:
            v.give('星芳之缠', args[1], removable=False)
            _record(b, u, '使用攻击后附加星芳之缠')
    elif u.soul == 1898 and hit:
        if not v.status:
            chance = MARKS[1898][2][0 if c.move.attack else 1] / 100
            b.inflict(u, v, '失明' if c.move.attack else '失神', chance=chance)
        elif u.pp[c.id] == c.move.pp:
            b.convert_status(v, '睡眠')


def turn_end(b, u, v):
    # Glossary 351. Off-field support events need separate engine hooks.
    if active(b, u, MARKS) and u.soul in (1901, 1940) and u.memory['命运晨星'] > 0:
        u.memory['命运晨星'] -= 1
        if u.soul == 1940:
            u.temp['晨星递减'] = u.entries


def after_turn(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.soul == 1845 and u.value('德莱赫默守备'):
        b.pp(u, 1, [m.id for m in u.skills.values() if m.attack])
    elif u.soul == 1847 and u.value('星芳回复'):
        b.heal(u, u.maxhp * u.value('星芳回复') // 100, skill=False)
    elif u.soul == 1898:
        heal, priority = MARKS[1898][2][2:]
        b.heal(u, heal, skill=False)
        if u.low:
            u.give('华光先制', 1, priority, later=True, removable=False)
            _record(b, u, f'下回合技能先制 +{priority}')
    elif u.soul == 1940 and u.temp.pop('晨星递减', None) == u.entries and u.memory['命运晨星']:
        b.heal(u, 100 * u.memory['命运晨星'], skill=False)
