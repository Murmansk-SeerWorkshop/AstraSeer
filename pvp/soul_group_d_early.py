"""Trial D, owners 4712–4765. The central dispatcher verifies each binding."""
from .catalog import effectiveness


MARKS = {
    1914: (4712, 2315, (250, 250, 70, 1),
           '连续在场回合初体力未升时当回合免异常，回合结束后回最大体力 1/3',
           '虐龙古咒的选招计数、消除与系别伤害，冥龙之契及无上回合记录时的判定'),
    1919: (4717, 2306, (1, 10, 1),
           '免对手攻击技能并在回合初增上限 1%，受到正攻击伤害或回合初上限占队伍至少一半后转为每回合减上限 10%',
           '其他技能伤害来源、受伤即时解除及临界回合先后顺序'),
    1953: (4749, 2369, (1, 3, 1, 1, 100, 1),
           '双方互克或互弱时免异常、弱化，对手微弱时攻击伤害除以该系数，克制时战斗阶段末扣对手各招 1 PP 并回体力 1/3',
           '吸取 PP 的己方恢复目标，对方使用技能时降防速及成败分支'),
    1972: (4761, 2386, (1, 0),
           '登场 1 回合弹控，回合内换入且双方无异常尝试时阶段末回 1/3，回合初受克减伤 50%，克制则回 1 PP 且先制 +1',
           '希望之花、危机感、希望，异常尝试结果及开局或补位后未免疫的回复'),
    1973: (4762, 2378, (1, 0),
           '首次登场按对方瞬杀计咒怨，每层攻伤增减 5% 且按每层 3% 判定攻击下限，技能击败时六维 +35、咒怨 +2',
           '场下秒杀替换、额外目标、多层概率实际算法与免控，对方用招前消除或盾罩及回血，被击败时削上限'),
    1966: (4765, 2376, (3, 1, 1),
           '回合开始解除麻痹，解除时当回合所有技能先制 +1',
           '雷辰的用招前点亮、麻痹与回气、连线判定、回血重置及觉醒'),
}


def _note(b, u, label):
    _, eid, args, _, _ = MARKS[u.soul]
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul, eid=eid, args=list(args))


def _collapse(u):
    # Glossary 318: 免攻 invalidates the cast. 免攻击 only blocks its damage.
    u.memory['黑洞消退'] = 1
    if (guard := u.effects.get('免攻')) and not guard.removable and guard.stop == u.turn+1:
        u.effects.pop('免攻')


def _black_hole(b, u):
    growth, decrease, _ = MARKS[1919][2]
    # Count every original slot, including fallen teammates. Glossary 239
    # excludes vanished units. The local cap primitive never heals the holder.
    total = sum(p.maxhp for p in b.teams[u.side] if not p.memory['消逝'])
    if not u.memory['黑洞消退'] and u.maxhp*2 >= total:
        _collapse(u)
    if u.memory['黑洞消退']:
        rate = -decrease
    else:
        rate = growth
        u.give('免攻', 1, removable=False)
    b.limit_hp(u, u.maxhp*(100+rate)//100, src=u, reason='原始黑洞')
    _note(b, u, f'体力上限 {rate:+d}% 至 {u.maxhp}')


def _curse(u):
    # Glossary 292 gives the per-layer values. The [1, 0] array is opaque.
    # Enter can precede start, or run mid-turn, so refresh only our own bonus.
    if layers := u.memory['魔王咒怨']:
        bonus = layers*5/100
        u.temp['增伤'] += bonus - u.temp['咒怨增伤']
        u.temp['咒怨增伤'] = bonus
        u.give('减伤', 1, bonus, removable=False)


def enter(b, u, v):
    if u.soul == 1919 and not u.memory['黑洞消退']:
        u.give('免攻', 1, removable=False)
    elif u.soul == 1972:
        u.give('弹控', 1, removable=False)
        u.temp['琉梦登场'] = u.entries
        _note(b, u, '登场免疫并反弹异常')
    elif u.soul == 1973:
        # The roster and selected traits are fixed. Materialize the opening
        # count once, at the first available hook, including zero-star traits.
        if u.entries == 1:
            n = sum('瞬杀' in p.traits for p in b.teams[1-u.side])
            if n:
                u.memory['魔王咒怨'] += n
                _note(b, u, f'对方瞬杀特性带来 {n} 层魔王咒怨')
        _curse(u)


def start(b, u, v):
    if u.soul == 1914:
        # Field counters reset on departure. No comparison with an invented
        # baseline on the first turn or across a skipped turn.
        if (u.charges['龙琰记录回合'] == u.turn-1 and
                u.hp <= u.charges['龙琰回合初体力']):
            u.give('固有免控', 1, removable=False)
            u.charges['龙琰回复回合'] = u.turn
            _note(b, u, '回合初体力未升，免疫异常')
        u.charges['龙琰记录回合'] = u.turn
        u.charges['龙琰回合初体力'] = u.hp
    elif u.soul == 1919:
        _black_hole(b, u)
    elif u.soul == 1953 and v.hp:
        own = effectiveness(u.element, v.element)
        foe = effectiveness(v.element, u.element)
        if (own > 1 and foe > 1) or (0 < own < 1 and 0 < foe < 1):
            u.give('固有免控', 1, removable=False)
            u.give('免弱化', 1, removable=False)
            _note(b, u, '互克或互弱，免疫异常与能力下降')
    elif u.soul == 1972 and v.hp:
        if effectiveness(v.element, u.element) > 1:
            u.give('减伤', 1, .5, removable=False)
            _note(b, u, '遇天敌，攻击减伤 50%')
        if effectiveness(u.element, v.element) > 1:
            b.pp(u, 1)
            u.give('琉梦先制', 1, removable=False)
            _note(b, u, '克制对手，回气与先制 +1')
    elif u.soul == 1973:
        _curse(u)
    elif u.soul == 1966 and b.cleanse(u, ('麻痹',)):
        u.give('雷伊先制', 1, removable=False)
        _note(b, u, '解除麻痹，先制 +1')


def priority_bonus(b, u, mid):
    if mid in u.skills:
        if u.soul == 1966:
            return u.value('雷伊先制')
        if u.soul == 1972:
            return u.value('琉梦先制')
    return 0


def prepare(b, c):
    u, v = c.user, c.target
    if not v.hp or not c.move.attack or c.invalid or c.missed:
        return
    if u.soul == 1953:
        factor = effectiveness(v.element, u.element)
        if 0 < factor < 1:
            c.multiplier /= factor
            _note(b, u, f'对手微弱，攻击伤害 ÷{factor:g}')
    elif u.soul == 1973 and u.memory['魔王咒怨']:
        # 292. Model one roll with additive layer probabilities, as in monica.blocked.
        chance = min(1, u.memory['魔王咒怨']*3/100)
        if b.chance(chance, cast=c, check='curse_floor'):
            c.floor = max(c.floor, v.maxhp)
            _note(b, u, '魔王咒怨提升攻击伤害下限')


def opponent_used(b, u, c):
    if (u.soul == 1919 and not u.memory['黑洞消退'] and u is c.target
            and u.entries == c.target_entry and c.move.attack and c.damage > 0):
        _collapse(u)
        _note(b, u, '首次受到攻击伤害，失去攻击免疫')


def finish(b, u, v):
    if u.soul == 1953 and effectiveness(u.element, v.element) > 1:
        loss, divisor = MARKS[1953][2][:2]
        # Glossary 464 defaults to the current move only during an action.
        # No recipient is identified here at the end of the battle phase.
        if v.hp:
            b.pp(v, -loss)
        b.heal(u, u.maxhp//divisor, skill=False)
        _note(b, u, '克制对手，阶段末回复，吸取 PP 的回气目标待核')
    elif u.soul == 1972 and u.temp['琉梦登场'] == u.entries and u.value('弹控'):
        # No attempts from either side also rules out reflected attempts.
        # reset_turn clears both the per-entry witness and the attempt lists.
        if not any(p.attempts for team in b.teams for p in team):
            b.heal(u, u.maxhp//3, skill=False)
            _note(b, u, '本次登场未遇异常，阶段末回复')


def after_turn(b, u, v):
    if u.soul == 1914 and u.charges['龙琰回复回合'] == u.turn:
        u.charges.pop('龙琰回复回合')
        b.heal(u, u.maxhp//3, skill=False)


def verdict(b, c, ko):
    u, v = c.user, c.target
    if (u.soul == 1973 and ko and u.hp and not v.hp and not v.reserve and not v.temp['主动退场']
            and u is b.front(u.side) and u.entries == c.user_entry):
        u.base = {key: n+35 for key, n in u.base.items()}
        b.limit_hp(u, u.maxhp+35, src=u, reason='咤克斯击败对手')
        u.memory['魔王咒怨'] += 2
        _note(b, u, '击败对手，所有能力值 +35、魔王咒怨 +2')
