"""Trial D, owners 4712–4765. The central dispatcher verifies each binding."""
from .catalog import effectiveness
from .soul_group_d_team import party_members


MARKS = {
    1914: (4712, 2315, (250, 250, 70, 1),
           '在场属性技能选择序号为奇数则用招消回合、命中附加 250 点龙系伤害，偶数消强并附加 250 点邪灵系伤害；回合初体力未升则免异常，回合后回 1/3',
           '依赖选招、用招前通知和属性伤害接口，附伤时点及命中封禁待核，未含冥龙之契及无上回合记录时的判定'),
    1919: (4717, 2306, (1, 10, 1),
           '免对手攻击技能并在回合初增上限 1%，实扣攻击或属性伤害或回合初上限占队伍至少一半后转为每回合减上限 10%',
           '逐段解除需受伤通知，属性伤害的归类及临界回合先后顺序待核'),
    1953: (4749, 2369, (1, 3, 1, 1, 100, 1),
           '互克或互弱免异常与弱化，对手微弱时除倍率，克制时阶段末扣各招 1 PP 并回 1/3；对方用招降防速，成功下回合先制增伤，失败闪避并阶段末消回合解异常',
           '吸取 PP 的己方恢复目标、仅部分降级时的判定及同阶段消除顺序'),
    1972: (4761, 2386, (1, 0),
           '开局按特性基础文本计危机感，希望之花回合后成长至 100 转希望；登场 1 回合弹控，未免疫异常则战斗阶段末回 1/3，回合初受克减伤 50%，克制则回 1 PP 且先制 +1',
           '后排成长依赖队伍通知，双特性计数及弹控并存待核，未接秒杀摧花归零 PP 和成熟后的全队效果'),
    1973: (4762, 2378, (1, 0),
           '按对方开局瞬杀特性计咒怨，每层攻伤增减 5%、保底概率 +3%，十层免控制；对手用招时满血双消，否则加盾罩并阶段末回血；技能击败六维 +35、咒怨 +2，被击败时削对手上限 35%',
           '场下秒杀替换、额外目标、多层概率实际算法，缺被击败通知时延至退场削限'),
    1966: (4765, 2376, (3, 1, 1),
           '雷字冠名的前四格用招时点灯、麻痹并回气；按雷辰标记推定四灯回满重置或回合后觉醒 3 回合；回合初解麻痹先制 +1',
           '觉醒属性伤害回复需来源方实扣通知，四灯编码与实战连线、未觉醒离场保留、两种雷伊争夺待核'),
}

# SeerAPI sign/118 records 4 single, 12 double and 24 triple light states.
# Each decimal place is a slot (units = 1st); each nonzero digit is its order.
# Only four full states persist. Treat these as candidates for glossary 444.
_AWAKEN = frozenset((1342, 2134, 3421, 4213))

# Glossary 429: match literal 秒杀 in base descriptions, even in immunities.
# These are the equipped soulmarks in the 120 roster, excluding 1972 itself.
_INSTANT_TEXT = frozenset((1901, 1940, 1973, 2144))


def _note(b, u, label, *, triggered=True):
    _, eid, args, _, _ = MARKS[u.soul]
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, triggered, soul=u.soul, eid=eid, args=list(args))


def _collapse(u):
    # Glossary 318: 免攻 invalidates the cast. 免攻击 only blocks its damage.
    u.memory['黑洞消退'] = 1
    if (guard := u.effects.get('免攻')) and not guard.removable and guard.stop == u.turn+1:
        u.effects.pop('免攻')


def _black_hole(b, u):
    growth, decrease, _ = MARKS[1919][2]
    # Count every original slot, including fallen teammates. Glossary 239
    # excludes vanished units. The local cap primitive never heals the holder.
    total = sum(p.maxhp for p in party_members(b, u.side))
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
        if layers >= 10:
            # Sign 121. Effects._conditional_immunity checks the CONTROL class.
            u.give('免控制类异常', 1, removable=False)


def _reset_lights(u):
    for key in ('雷辰', '雷辰连线', '觉醒截止'):
        u.memory.pop(key, None)
    u.effects.pop('雷辰连成', None)


def leave(b, u, v, reason):
    # As for the other 雷伊, unawakened progress provisionally survives.
    if u.soul == 1966 and u.memory['雷辰'] == 4:
        _reset_lights(u)


def _flower_owner(b, u):
    return (b.rules_version >= 5 and b.experimental and u.trial_only and u.soul == 1972
            and (u.uid, u.soul_eid) == MARKS[1972][:2] and u in party_members(b, u.side))


def _seed_flower(b, u):
    side = b.party[u.side]
    if b.turn != 1 or '危机感' in side or not _flower_owner(b, u):
        return
    # 290 starts at one. All six levels of 瞬杀 contain 秒杀 in pet_effect.
    # 1972 counts traits, whereas 1973 counts creatures bearing 瞬杀.
    crisis = 1 + sum((p.soul in _INSTANT_TEXT) + ('瞬杀' in p.traits)
                     for p in b.teams[1-u.side])
    side['危机感'] = crisis
    side['希望之花'] = 0
    _note(b, u, f'种下希望之花，危机感 {crisis}')


def team_after_turn(b, u, v):
    # 289 and sign 122 describe a side effect with no survival requirement.
    # A team notification and a front's ordinary after_turn may both arrive.
    side = b.party[u.side]
    if ('希望之花' not in side or side.get('希望之花已摧毁') or side.get('希望')
            or side.get('希望之花结算回合') == b.turn or not side.get('危机感')
            or not _flower_owner(b, u)):
        return
    side['希望之花结算回合'] = b.turn
    growth = side['希望之花'] + 2*side['危机感']
    if growth >= 100:
        side.pop('希望之花')
        side['希望'] = 1
        _note(b, u, '希望之花成长至 100，转化为希望')
    else:
        side['希望之花'] = growth
        _note(b, u, f'希望之花成长至 {growth}')


def hope_reduction(b, u, kind):
    """291. Pure rate for a future team hook, pending instant-KO tracking."""
    side = b.party[u.side]
    if (kind in ('攻击', '固定', '百分比') and side.get('希望')
            and not side.get('希望之花已摧毁') and _flower_owner(b, u)):
        return .25
    return 0


def initialize(b, u, v):
    if u.soul == 1914 and b.rules_version >= 13:
        # Glossary 443. Both partners may still be in reserve.
        for mate in b.members(u.side):
            if mate.uid == 4373 and not mate.memory['冥龙之契']:
                bonus = MARKS[u.soul][2][2]
                mate.memory['冥龙之契'] = bonus
                for key in ('atk', 'def', 'spa', 'spd', 'spe'):
                    mate.base[key] += bonus
                b.adjust_hp_stat(mate, bonus, '冥龙之契')
                _note(b, u, f'冥龙之契 · 龙焉全能力 +{bonus}，攻击技能无视护盾')
    elif u.soul == 1972:
        _seed_flower(b, u)
    elif u.soul == 1973 and not u.memory['咒怨已计数']:
        # A zero-star trait still counts. Only apply damage bonuses on entry.
        u.memory['咒怨已计数'] = 1
        # This is the *opening* roster even on the first-entry fallback.
        n = sum('瞬杀' in p.traits for p in b.teams[1-u.side])
        if n:
            u.memory['魔王咒怨'] += n
            _note(b, u, f'对方瞬杀特性带来 {n} 层魔王咒怨')


def enter(b, u, v):
    if u.soul == 1919 and not u.memory['黑洞消退']:
        u.give('免攻', 1, removable=False)
    elif u.soul == 1972:
        if u.entries == 1 and b.turn == 1:
            _seed_flower(b, u)
        # Let reflect_status handle this source. Generic 弹控 short-circuits
        # that hook and cannot distinguish a failed roll from a reflection.
        u.give('琉梦弹控', 1, removable=False)
        u.temp['琉梦登场'] = u.entries
        _note(b, u, '登场免疫并反弹异常')
    elif u.soul == 1966 and u.memory['雷辰'] == 4:
        _reset_lights(u)
    elif u.soul == 1973:
        # The roster and selected traits are fixed. Fallback for older engines
        # that only dispatch initialize to non-trial owners.
        if u.entries == 1:
            initialize(b, u, v)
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
    elif u.soul == 1972:
        # Opening and replacement reset temp before start, but not charges.
        if u.value('琉梦弹控'):
            u.temp['琉梦登场'] = u.entries
        if not v.hp:
            return
        if effectiveness(v.element, u.element) > 1:
            u.give('减伤', 1, .5, removable=False)
            _note(b, u, '遇天敌，攻击减伤 50%')
        if effectiveness(u.element, v.element) > 1:
            b.pp(u, 1)
            u.give('琉梦先制', 1, removable=False)
            _note(b, u, '克制对手，回气与先制 +1')
    elif u.soul == 1973:
        _curse(u)
    elif u.soul == 1966:
        if 0 < u.memory['觉醒截止'] <= u.turn:
            _reset_lights(u)
        if b.cleanse(u, ('麻痹',)):
            u.give('雷伊先制', 1, removable=False)
            _note(b, u, '解除麻痹，先制 +1')


def priority_bonus(b, u, mid):
    if mid in u.skills:
        if u.soul == 1953:
            return u.value('弑神应答')
        if u.soul == 1966:
            return u.value('雷伊先制')
        if u.soul == 1972:
            return u.value('琉梦先制')
    return 0


def damage_bonus(b, u, v, c):
    if u.soul == 1953 and u.value('弑神应答') and b._current_attack(c, u, v):
        return MARKS[1953][2][4] / 100


def selected(b, u, v, command, opposing_command):
    # 442 counts selections on this stay, even if the action is later lost.
    if (u.soul == 1914 and type(command) is int and command in u.skills
            and not b.effective_move(u, command).attack):
        u.charges['虐龙古咒'] += 1
        u.temp['古咒选招'] = command
        u.temp['古咒登场'] = u.entries


def _light(b, u, v, c):
    if c.move.fifth or not c.move.name.startswith('雷') or c.id not in u.skills:
        return
    slot = tuple(u.skills).index(c.id)
    if slot >= 4 or u.memory['雷辰连线'] // 10**slot % 10:
        return
    u.memory['雷辰'] += 1
    u.memory['雷辰连线'] += u.memory['雷辰'] * 10**slot
    _note(b, u, '点亮雷辰·'+'东南西北'[slot])
    b.inflict(u, v, '麻痹')
    b.pp(u, 1)
    if u.memory['雷辰'] == 4:
        if u.memory['雷辰连线'] in _AWAKEN:
            u.give('雷辰连成', 1, removable=False)
        else:
            b.heal(u, u.maxhp, skill=False)
            _reset_lights(u)
            _note(b, u, '雷辰未连成，回复并重置')


def use(b, u, v, c):
    # 476 precedes hit/accuracy. A hit clause such as 37906/959 may purge
    # the foe's reflection later, which would change the result of paralysis.
    if (c.bonus or c.user is not u or c.target is not v or not v.hp
            or c.user_entry != u.entries or c.target_entry != v.entries):
        return
    if (u.soul == 1914 and not c.move.attack and u.temp['古咒登场'] == u.entries
            and u.temp['古咒选招'] == c.id):
        u.temp.pop('古咒选招')
        order = u.charges['虐龙古咒']
        c._dragon_curse = (b.turn, order)
        if order % 2:
            b.purge(v)
            _note(b, u, '虐龙古咒奇数次消回合')
        else:
            b.clear_stages(v)
            _note(b, u, '虐龙古咒偶数次消强')
    elif u.soul == 1966:
        _light(b, u, v, c)


def used(b, c):
    # 442 explicitly places the purge at use. Model the attached damage
    # on a landed skill, before the foe's post-use reaction (432).
    u, v = c.user, c.target
    if u.soul != 1914:
        return
    token = c.__dict__.pop('_dragon_curse', None)
    if (not token or token[0] != b.turn or c.bonus or c.move.attack
            or c.invalid or c.missed or (c.hit_muted and not c.bypass)
            or not u.hp or not v.hp or u is not b.front(u.side) or v is not b.enemy(u)
            or u.entries != c.user_entry or v.entries != c.target_entry):
        return
    packet = getattr(b, 'element_damage', None)
    if packet is None:
        _note(b, u, '缺少属性伤害接口，跳过虐龙古咒附伤', triggered=False)
        return
    index = (token[1]-1) % 2
    element = ('龙', '邪灵')[index]
    loss = packet(u, v, MARKS[1914][2][index], element, reason='虐龙古咒')
    _note(b, u, f'虐龙古咒附加{element}系伤害，实扣 {loss}')


def opponent_use(b, u, v, c):
    if (c.bonus or c.user is not v or c.target is not u or not v.hp
            or c.user_entry != v.entries or c.target_entry != u.entries):
        return
    if u.soul == 1953:
        step, priority = MARKS[1953][2][2:4]
        if b.change(v, -step, ('def', 'spe')):
            u.give('弑神应答', 1, priority, later=True, removable=False)
            _note(b, u, '降低防御速度，下回合先制 +1 与攻击增伤 100%')
        else:
            # 419 excludes sure hits. The engine performs the evade check.
            u.give('闪避攻击', 1, removable=False)
            u.give('弑神消回合', 1, removable=False)
            _note(b, u, '弱化未触发，当回合闪避并在阶段末尝试消回合')
    elif u.soul == 1973:
        if u.hp == u.maxhp:
            b.purge(v)
            b.clear_stages(v)
            _note(b, u, '满体力，消除对手回合效果与强化')
        else:
            amount = (u.maxhp-u.hp)//2
            u.shield += amount
            u.cover += amount
            u.give('咤克斯盾罩回复', 1, removable=False)
            _note(b, u, f'护盾与护罩各增加 {amount}')


def status_immunity(b, u, v, status):
    if u.soul == 1972 and u.value('琉梦弹控'):
        u.charges['琉梦已免疫'] = u.turn


def reflect_status(b, u, v, status):
    if u.soul == 1972 and u.value('琉梦弹控'):
        status_immunity(b, u, v, status)
        return True
    return False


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


def on_attack(b, u, v, c):
    if (u.soul == 1919 and not u.memory['黑洞消退'] and u is c.target
            and c.damage > 0 and b._current_attack(c, v, u)):
        _collapse(u)
        _note(b, u, '首次受到攻击伤害，失去攻击免疫')


def survive_damage(b, u, v, kind, loss):
    # Use confirmed HP loss. The element channel is separate from attack
    # damage, and neither shield absorption nor an attached fixed hit counts.
    if u.soul == 1919 and kind in ('攻击', '属性') and loss and not u.memory['黑洞消退']:
        _collapse(u)
        _note(b, u, f'首次受到{kind}伤害，失去攻击免疫')


def dealt_damage(b, u, v, kind, loss, c):
    # 445. passives.after_loss already heals normal attack damage.
    if u.soul == 1966 and kind == '属性' and loss and u.value('觉醒'):
        b.heal(u, loss, skill=False)


def opponent_used(b, u, c):
    # Fallback for engines without the earlier on_attack event.
    if u.soul == 1919 and not u.memory['黑洞消退']:
        on_attack(b, u, c.user, c)


def finish(b, u, v):
    if u.soul == 1953 and effectiveness(u.element, v.element) > 1:
        loss, divisor = MARKS[1953][2][:2]
        # Glossary 464 defaults to the current move only during an action.
        # No recipient is identified here at the end of the battle phase.
        if v.hp:
            b.pp(v, -loss)
        b.heal(u, u.maxhp//divisor, skill=False)
        _note(b, u, '克制对手，阶段末回复，吸取 PP 的回气目标待核')
    if u.soul == 1953 and u.value('弑神消回合') and v.hp:
        u.effects.pop('弑神消回合')
        if b.purge(v):
            b.cleanse(u)
            _note(b, u, '阶段末消回合成功，解除异常')
    elif u.soul == 1972 and u.temp['琉梦登场'] == u.entries and u.value('琉梦弹控'):
        u.temp.pop('琉梦登场')
        if u.charges['琉梦已免疫'] != u.turn:
            b.heal(u, u.maxhp//3, skill=False)
            _note(b, u, '本次登场未免疫异常，阶段末回复')
    elif u.soul == 1973 and u.value('咤克斯盾罩回复'):
        u.effects.pop('咤克斯盾罩回复')
        b.heal(u, u.shield+u.cover, skill=False)
        _note(b, u, '阶段末按剩余护盾与护罩之和恢复')


def after_turn(b, u, v):
    if u.soul == 1914 and u.charges['龙琰回复回合'] == u.turn:
        u.charges.pop('龙琰回复回合')
        b.heal(u, u.maxhp//3, skill=False)
    elif u.soul == 1972:
        team_after_turn(b, u, v)
    elif u.soul == 1966 and u.due_value('雷辰连成'):
        u.consume_due('雷辰连成')
        b.cleanse(u)
        b.clear_stages(u, False)
        turns = MARKS[1966][2][0]
        u.give('觉醒', turns, later=True, removable=False)
        u.memory['觉醒截止'] = u.turn+1+turns
        _note(b, u, '雷辰连成，下回合起觉醒 3 回合')


def _defeat_limit(b, u, v):
    if (u.soul != 1973 or u.hp or u.reserve or u.temp['咤克斯被击败']
            or u.temp['主动退场'] or u.temp['不触发遗愿'] or u.memory['消逝']):
        return
    # Glossary 326 precedes 327. Consume the window even on simultaneous KOs
    # so a later revival does not manufacture a target for the fallback.
    u.temp['咤克斯被击败'] = 1
    if v.hp:
        b.limit_hp(v, v.maxhp*65//100, src=u, reason='咤克斯被击败')
        _note(b, u, '被击败，对手体力上限降低 35%')


def defeated_at(b, u, v):
    if not u.out and u.temp['已判被击败']:
        _defeat_limit(b, u, v)


def defeated(b, u, v):
    # Engines without a trial defeated_at listener only notify at retirement.
    if u.out:
        _defeat_limit(b, u, v)


def verdict(b, c, ko):
    u, v = c.user, c.target
    if (u.soul == 1973 and ko and u.hp and not v.hp and not v.reserve and not v.temp['主动退场']
            and u is b.front(u.side) and u.entries == c.user_entry):
        u.base = {key: n+35 for key, n in u.base.items()}
        b.limit_hp(u, u.maxhp+35, src=u, reason='咤克斯击败对手')
        u.memory['魔王咒怨'] += 2
        _curse(u)
        _note(b, u, '击败对手，所有能力值 +35、魔王咒怨 +2')
