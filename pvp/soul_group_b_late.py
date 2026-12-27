"""Trial soulmarks of owners 4125–4219, verified against SeerAPI 4c7b35c4."""
from .catalog import parts
from .state import CONTROL, RESTRICT


MARKS = {
    1356: (4125, 1715, (3, 1, 1, 3, 100, 1, 3, 1),
           '场上异常时加盾清一格 PP，同类先制与增伤，异类回血附伤，随机异常失败战阶末吸取',
           '技能分类、随机异常池、异类结算时点与等量口径待核'),
    2051: (4125, 2470, (1, 0),
           '首招旧日之晷、损失 PP 达标回复，同类先制与增伤，异类按实回附伤，随机异常失败吸取，异常加盾、无异常按盾回血和衰弱判定',
           '旧日之晷无效技能、宙变之殢，技能分类、随机异常池与衰弱时序待核'),
    1357: (4126, 1716, (3, 1, 3, 2, 70, 1, 70, 2),
           '回合初对手麻痹则攻击命中后附伤，战阶末对手未麻痹则下回合先制 +1',
           '主动切换和阵亡的神王血契、神王血盾'),
    1389: (4163, 1753, (100, 3, 25, 30, 50, 1, 1),
           '攻击正伤害后按强化段数附加固伤，有盾时提高系数并尝试石化，未触发全属性 +1',
           '强化被消除或吸取时反制，零伤害与附伤时点待核'),
    1409: (4186, 1778, (250, 100, 25, 50, 150, 300, 1, 2),
           '登场按存活队友加盾，其他队友全阵亡减粉，回合初异常则战阶末回血，否则受击后固伤或扣 PP',
           '异常时克制上限，减粉持续期和受击反制顺序待核'),
    2028: (4186, 2447, (1, 0),
           '按存活或含龙系的己方精灵数登场加盾，按阵亡或含龙系的数量攻击增伤，计两只龙系额外精灵',
           '双龙的独立效果与牺牲、受到异常的回合判定、回血或反击及吸取 PP 与封攻，额外精灵计数待核'),
    1410: (4187, 1781, (2, 50, 300, 1),
           '回合初异常则吸强或随机两种异常，否则减伤 50% 且受攻击伤害大于 300 时令对手失明',
           '随机异常池、多段承伤与失明时点待核'),
    1438: (4219, 1814, (100, 1, 1, 3, 1),
           '战阶末对手烧伤则全属性 -1 并获下回合先制，否则消回合，失败回复并附伤',
           '强化被消除或吸取时反制、灼心之焰，等量口径待核'),
    1992: (4219, 2418, (1, 0),
           '登场灼阳之焰的攻击先制、必暴和命中强化，战阶末烧伤降能力及先制，否则消回合，失败按实回附伤且未满减 PP',
           '天敌攻击时强化、失去强化时反制和续焰，命中与第五扣 PP 顺序待核'),
}

# Same provisional pool as dragon.random_status. No hash-set iteration in RNG input.
_POOL = CONTROL + ('中毒', '烧伤', '流血', '失明', '混乱', '冻伤', '束缚', '寄生')
_NON_RESTRICT = tuple(name for name in _POOL if name not in RESTRICT)


def _record(b, u, label, triggered=True):
    if triggered:
        b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + label, bool(triggered), soul=u.soul, eid=eid, args=list(args))


def _applied(b, u, v, name, chance=1):
    # Glossary 319. A conversion to 星赐 is a failure of the requested status.
    before = v.status.get(name)
    return b.inflict(u, v, name, chance=chance, later=v.acted) and v.status.get(name) != before


def _alive(p):
    return bool(p.hp or (p.reserve and p.reserve.hp))


def _dragon_count(b, u, living):
    # 427/428. The two extra dragons meet the elemental OR condition even
    # after sacrifice. No extra playable slots or survivors are created.
    return 2 + sum(1 for p in b.teams[u.side] if not p.memory['消逝']
                   and (_alive(p) == living or '龙' in parts(p.element)))


def _clear_bonus(u):
    # A departure can skip used() without resetting temp until the next turn.
    if u.soul in (1356, 2051, 2028) and '本招魂印加成前值' in u.temp:
        u.temp['增伤'] = u.temp.pop('本招魂印加成前值')


def enter(b, u, v):
    _clear_bonus(u)
    if u.soul == 1409:
        base, step, reduction = MARKS[1409][2][:3]
        allies = [p for p in b.teams[u.side] if p is not u and not p.memory['消逝']]
        count = sum(map(_alive, allies))
        amount = base + step*count
        u.shield += amount
        _record(b, u, f'登场护盾 +{amount}')
        # Formatted clause explicitly requires a defeated teammate.
        if allies and not count and all(p.out for p in allies):
            u.give('减粉', b.limit, reduction/100, removable=False)
            _record(b, u, f'固定和百分比伤害减少 {reduction}%')
    elif u.soul == 2028:
        amount = 100*_dragon_count(b, u, True)
        u.shield += amount
        _record(b, u, f'登场护盾 +{amount}')
    elif u.soul == 1992:
        u.charges['灼阳之焰'] = 1
        _record(b, u, '获得灼阳之焰')


def start(b, u, v):
    if u.soul in (1356, 2051):
        if u.status or (v.hp and v.status):
            amount = u.maxhp//(MARKS[1356][2][0] if u.soul == 1356 else 3)
            u.shield += amount
            _record(b, u, f'异常护盾 +{amount}')
            if u.soul == 1356 and v.hp:
                b.pp(v, -99, b.rng.sample(list(v.pp), MARKS[1356][2][1]))
        elif u.soul == 2051:
            u.give('洪荒护盾回复', 1, removable=False)
        if u.soul == 2051:
            if not u.charges['本次获得旧日之晷']:
                u.give('洪荒衰弱', 1, removable=False)
            if u.memory['旧日之晷'] and sum(m.pp-u.pp[i] for i, m in u.skills.items()) >= 12:
                b.heal(u, u.maxhp, skill=False)
                b.pp(u, 99)
                _record(b, u, '旧日之晷回复体力和 PP')
    elif u.soul == 1357 and v.hp and '麻痹' in v.status:
        u.give('神王附伤', 1, removable=False)
    elif u.soul == 1409:
        u.give('镇世回复' if u.status else '镇世反击', 1, removable=False)
    elif u.soul == 1410:
        count, reduction, _, _ = MARKS[1410][2]
        if not u.status:
            u.give('减伤', 1, reduction/100, removable=False)
            u.give('迪斯伯德失明', 1, removable=False)
            _record(b, u, f'攻击减伤 {reduction}%')
        elif v.hp and v.up:
            _record(b, u, '吸取能力提升', b.steal(u, v))
        elif v.hp:
            for name in b.rng.sample(_POOL, count):
                _record(b, u, '随机异常·' + name, _applied(b, u, v, name))


def _same_type(u, move):
    # Engine.last_move already points to the current cast at prepare/used.
    # Retain the previous use in field-local charges. As in ancient.same,
    # compare attacks (both categories) with status moves.
    previous = u.skills.get(u.charges['洪荒上次技能'])
    return previous is not None and previous.attack == move.attack


def priority_bonus(b, u, mid):
    if mid not in u.skills:
        return 0
    if u.soul in (1356, 2051) and _same_type(u, u.skills[mid]):
        return MARKS[1356][2][2] if u.soul == 1356 else 1
    if u.soul in (1357, 1438, 1992):
        flame = u.soul == 1992 and u.skills[mid].attack and u.charges['灼阳之焰'] > 0
        return u.value('魂印先制') + int(flame)
    return 0


def prepare(b, c):
    u = c.user
    if c.invalid or c.missed or c.bonus or not c.move.attack:
        return
    _clear_bonus(u)
    if u.soul in (1356, 2051) and _same_type(u, c.move):
        bonus = b.rng.randint(50, 100) if u.soul == 1356 else 50
    elif u.soul == 2028:
        bonus = 10*_dragon_count(b, u, False)
    elif u.soul == 1992 and u.charges['灼阳之焰']:
        c.crit = True
        _record(b, u, '灼阳之焰必暴')
        return
    else:
        return
    # Glossary 325. Ordinary increases add for all direct segments of this
    # cast. Preserve any bonus already present and restore it at used().
    u.temp['本招魂印加成前值'] = u.temp['增伤']
    u.temp['增伤'] += bonus/100
    _record(b, u, f'攻击伤害提升 {bonus}%')


def _target(b, c):
    v = c.target
    return v.hp and v is b.enemy(c.user) and v.entries == c.target_entry


def after_attack(b, c):
    u, v = c.user, c.target
    if (u.soul != 1389 or not c.move.attack or c.invalid or c.missed or c.damage <= 0
            or not _target(b, c)):
        return
    normal, raised, chance, boost = MARKS[1389][2][2:6]
    shielded = u.shield > 0
    n = sum(max(0, level) for level in u.stages.values()) * (raised if shielded else normal)
    if n:
        _record(b, u, '强化附加固伤', b.damage(u, v, n, '固定'))
    if shielded and u.hp and _target(b, c) and not _applied(b, u, v, '石化', chance/100):
        _record(b, u, '石化未触发强化', b.change(u, boost))


def _leonidas(b, c):
    u, v = c.user, c.target
    previous = u.charges['洪荒上次技能']
    same = _same_type(u, c.move)
    u.charges['洪荒上次技能'] = c.id
    if not previous:
        if u.soul == 2051:  # Glossary 453 keeps the layers across switches.
            u.memory['旧日之晷'] = min(5, u.memory['旧日之晷'] + 1)
            u.charges['本次获得旧日之晷'] = 1
            _record(b, u, f"旧日之晷 {u.memory['旧日之晷']} 层")
        return
    if not same:
        _recover_and_damage(b, u, v if _target(b, c) else None)
    if not u.hp or not _target(b, c):
        return
    status = b.rng.choice(_POOL if u.soul == 1356 else _NON_RESTRICT)
    chance = MARKS[1356][2][4]/100 if u.soul == 1356 else 1
    if not _applied(b, u, v, status, chance):
        if u.soul == 1356:
            u.give('洪荒吸取', 1, removable=False)
        elif u.hp and _target(b, c):
            _record(b, u, '随机异常未触发吸取', b.drain(u, v, v.maxhp//3, skill=False))


def used(b, c):
    u, v = c.user, c.target
    _clear_bonus(u)
    if u.soul in (1356, 2051):
        _leonidas(b, c)
    elif c.move.attack and not c.invalid and not c.missed and (not c.hit_muted or c.bypass):
        # Glossaries 431/433. Even full shield absorption can be a hit.
        if u.soul == 1357 and u.value('神王附伤') and _target(b, c):
            _record(b, u, '神王附伤', b.damage(u, v, v.maxhp//MARKS[1357][2][0], '百分比'))
        elif u.soul == 1992 and u.spend('灼阳之焰'):
            b.change(u, 1)
            _record(b, u, '命中消耗灼阳之焰')


def opponent_used(b, u, c):
    v = c.user
    if (c.target is not u or u.entries != c.target_entry or v is not b.enemy(u)
            or v.entries != c.user_entry or not v.hp or not c.move.attack or c.invalid or c.missed
            or (c.hit_muted and not c.bypass and not c.raw and not c.damage)):
        return
    if u.soul == 1409 and u.value('镇世反击'):  # Glossary 466
        chance, low, high, minimum, maximum = MARKS[1409][2][3:]
        if b.chance(chance/100) and b.damage(u, v, b.rng.randint(low, high), '固定'):
            _record(b, u, '镇世固伤反击')
        elif u.hp and _target(b, c) and v.hp:
            _record(b, u, '反击未触发扣 PP', b.pp(v, -b.rng.randint(minimum, maximum)))
    elif u.soul == 1410 and u.value('迪斯伯德失明') and c.damage > MARKS[1410][2][2]:
        _record(b, u, '承伤令对手失明', b.inflict(u, v, '失明', later=True))


def _recover_and_damage(b, u, v):
    # Original texts say 等量. Advanced texts specify 恢复量. The distinction
    # at overheal remains provisional. Advanced [1, 0] gives no numeric ratio.
    actual = u.soul in (2051, 1992)
    amount = u.maxhp//(3 if actual else MARKS[u.soul][2][3])
    gain = b.heal(u, amount, skill=False)
    extra = gain if actual else amount
    loss = b.damage(u, v, extra, '百分比') if v and extra else 0
    _record(b, u, f'回复 {gain} 并附伤 {loss}', gain or loss)


def _anka(b, u, v):
    if '烧伤' in v.status:
        # A single all-stage decrease must not bypass one-use immunity by
        # retrying on individual stats. Only deepen remaining positive stages.
        if b.change(v, -1) and u.soul == 1992:
            for key, level in tuple(v.stages.items()):
                if level >= 0:
                    b.change(v, -1-level, (key,))
        u.give('魂印先制', 1, later=True, removable=False)
        _record(b, u, '烧伤判定下回合先制 +1')
    elif not b.purge(v) and u.hp and v.hp:
        _recover_and_damage(b, u, v)
        if u.soul == 1992 and 0 < u.hp < u.maxhp and v.hp and v is b.enemy(u):
            fifth = next((m.id for m in v.skills.values() if m.fifth), None)
            if fifth is not None:
                b.pp(v, -1, (fifth,))
                for mid in v.pp:
                    if mid != fifth:
                        b.pp(v, min(-1, v.pp[fifth]-v.pp[mid]), (mid,))


def finish(b, u, v):
    if u.soul == 1356 and u.value('洪荒吸取') and v.hp:
        _record(b, u, '战阶末吸取', b.drain(u, v, v.maxhp//MARKS[1356][2][6], skill=False))
    elif u.soul == 2051:
        if u.value('洪荒护盾回复'):
            _record(b, u, '护盾值回复', b.heal(u, u.shield + (v.shield if v.hp else 0), skill=False))
        if u.value('洪荒衰弱') and v.hp:
            _record(b, u, '衰弱', b.inflict(u, v, '衰弱', later=True))
    elif u.soul == 1357 and v.hp and '麻痹' not in v.status:
        u.give('魂印先制', 1, MARKS[1357][2][1], later=True, removable=False)
        _record(b, u, '对手无麻痹，下回合先制 +1')
    elif u.soul == 1409 and u.value('镇世回复'):
        _record(b, u, '战阶末回复', b.heal(u, u.maxhp//3, skill=False))
    elif u.soul in (1438, 1992) and v.hp:
        _anka(b, u, v)
