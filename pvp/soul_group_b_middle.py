"""Rule-5 trial callbacks for owners 3941–4004. Dispatch and version checks live upstream."""
from .soul_group_b_roster import members

_FEAR = '战阶结束时低于半血令对手害怕，未触发则吸取其最大体力的 1/3'
_MAPLE = '回合开始对手无强化则当回合攻击必暴，有强化则消强成功后烧伤'
_MAPLE_END = '战阶结束时任一方异常则对手全部技能 PP -2'
_RAGE = '回合开始高于半血则增伤，低于半血则攻击命中后按当前已损体力附伤，先手翻倍'
MARKS = {
    1204: (3941, 1539, (2, 100, 3, 2, 2, 100, 1),
           _FEAR+'，高于半血则随后两回合弹控，中断延后判断，已有黑暗之种成长扣气、后继清气和被击败害怕',
           '黑暗之种赋予、成熟等级 4 与 5 的来源冲突、非技能击败和弹控重叠时序待核'),
    1834: (3941, 2220, (2, 2, 1),
           '高于半血起手免异常并反弹害怕，'+_FEAR+'，秽黯之根命中附真伤、击败清后继 PP，被击败害怕及晦暗之因清气和诅咒，已有晦暗之因成长吸气',
           '成长和成熟减疗待公共接线，标记赋予收割、非技能击败与吸气选槽待核'),
    1218: (3954, 1553, (100, 100, 100, 2, 1), _MAPLE+'，'+_MAPLE_END,
           '烧伤时长、与消强反制及同时点异常结算的顺序待核'),
    1730: (3954, 2122, (100, 100, 100, 2, 300, 1),
           _MAPLE+'，烧伤未触发则消回合，'+_MAPLE_END+'并回血 300',
           '烧伤时长、与消强反制及同时点异常结算的顺序待核'),
    1246: (3986, 1581, (100, 8, 6, 4, 2, 30, 2, 30),
           '自身首发获 30% 盾，回合开始高于半血免异常和弱化，低于半血获 30% 盾，在场时对手主动切换叠神印并于战阶结束附真伤',
           '放逐数量分布、神印场下与返场时点、神谕体力判定时点待核'),
    1253: (3994, 1590, (100, 50, 50, 2, 50, 2, 50, 1),
           '登场首次攻击判狂怒雷电必暴和 50% 附伤，'+_RAGE+'（50%）',
           '首攻无效消耗、返场附伤与暴击的概率关联及附伤先后待核'),
    2176: (3994, 2579, (1, 0),
           '狂怒之雷登场必暴、消耗战斗系、零伤叠层、满六转电系，换宠及攻击叠鸣銮之罚，暴击后消耗附伤，'+_RAGE+'（60%，部分三来源也翻倍）',
           '鸣銮濒死响应及场下联动、完整暴击来源和多段必暴、技能取消与早退时点待核'),
    2098: (4000, 2513, (1, 0),
           '首位存活按全队损血增伤，末位存活对手用招后回气，相邻存活受攻击或属性伤害回血并溢出反真，隔位存活登场双方免一次异常；相应阵亡免疫，死亡发放黄金万象',
           '场下指定限制范围与黄金万象消费时点、属性伤害逐包时点、站位及团队损血口径待核'),
    1260: (4004, 1596, (100, 50, 2, 100, 2, 50, 100, 1),
           '神圣雷电首攻命中后判麻痹，战阶结束低于半血麻痹未触发则消回合，高于半血下回合增伤 50%～100%',
           '神圣雷电无视免伤、首攻无效消耗、随机增伤分布'),
    2121: (4004, 2532, (1, 0),
           '登场叠神圣之霆与荣光之裁，对手下次攻击时异常转三倍麻痹、属性时麻痹一回合，攻击后耗霆判麻痹，战阶结束高血增伤 50%、低血麻痹，部分麻痹响应',
           '荣光之裁抵免和状态判定、麻痹反弹计免疫、技能联动、无效消耗及转化时长待核'),
}


def _record(b, u, label, triggered=True):
    if triggered:
        b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        _, eid, args, *_ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·'+label, bool(triggered), soul=u.soul, eid=eid, args=list(args))


def _applied(b, u, v, name, chance=1, *, later=False):
    # Glossary 319. inflict returns True also for conversion into 星赐.
    before = v.status.get(name)
    return b.inflict(u, v, name, chance=chance, later=later) and v.status.get(name) != before


def _alive(p):
    return not p.memory['消逝'] and bool(p.hp or (p.reserve and p.reserve.hp))


def _dark_pair(b, u, v):
    # A persistent effect can outlive the active owner. Both slots must
    # still belong to the battle, even for a read-only healing query.
    return (b.rules_version >= 5 and b.experimental and u.trial_only and u.soul in (1204, 1834)
            and (u.uid, u.soul_eid) == MARKS[u.soul][:2] and v.side != u.side and v.hp
            and u in members(b, u.side) and v in members(b, v.side))


def darkness_heal_reduction(b, u, v):
    # Glossary 260. Re-evaluate after harvesting instead of leaving a timer
    # that would overwrite an unrelated healing modifier or survive harvest.
    if u.soul == 1834 and v.memory['晦暗之因'] >= 5 and _dark_pair(b, u, v):
        return 25
    return 0


def tick_darkness(b, u, v):
    """Team after-turn hook. The opposing carrier, not the planter, must be active."""
    if v is not b.enemy(u) or not _dark_pair(b, u, v) or v.temp['暗王标记已判']:
        return
    if u.soul == 1204:
        # The owner-specific formatting and skill 33695 agree on four
        # growing turns. Glossary 116 instead says five. Never create a seed.
        if '黑暗之种' not in v.memory or v.memory['黑暗之种附加回合'] >= b.turn:
            return
        v.temp['暗王标记已判'] = 1
        if v.memory['黑暗之种'] < 4:
            b.pp(v, -1, [b.rng.choice(list(v.pp))])
            v.memory['黑暗之种'] += 1
            _record(b, u, f'黑暗之种成长至 {v.memory["黑暗之种"]} 级')
        else:
            _record(b, u, '黑暗之种成熟全招扣气', b.pp(v, -1))
    elif 0 < v.memory['晦暗之因'] < 5:
        # As in 1905, transfer only actual PP loss to corresponding slots.
        v.temp['暗王标记已判'] = 1
        before = v.pp.copy()
        b.pp(v, -1)
        if u.hp and u is b.front(u.side):
            ids = [own for own, foe in zip(u.pp, before) if v.pp[foe] < before[foe]]
            if ids:
                b.pp(u, 1, ids)
        v.memory['晦暗之因'] += 1
        _record(b, u, f'晦暗之因成长至 {v.memory["晦暗之因"]} 级')


def _neighbors(b, u, distance):
    # Treat positions as a line, without wrapping or collapsing empty slots.
    return (p for p in members(b, u.side) if abs(p.slot-u.slot) == distance)


def _team_immunity(b, u):
    # A KO may be noticed only at the next available hook. Reapply after reset_field.
    team = b.teams[u.side]
    for slots, effect in (((team[0],), '免百分比'), ((team[-1],), '免固定'),
                          (_neighbors(b, u, 1), '免弱化'), (_neighbors(b, u, 2), '固有免控')):
        key = '薇尔诗'+effect
        if any(not p.memory['消逝'] and not _alive(p) for p in slots):
            u.memory[key] = 1
        if u.memory[key] and not u.value(effect):
            u.give(effect, b.limit, removable=False)
            _record(b, u, key)


def _fallen(p):
    return p.out and not p.memory['消逝'] and not _alive(p)


def _poet(b, u):
    return (b.rules_version >= 5 and b.experimental and u.trial_only and u.soul == 2098
            and (u.uid, u.soul_eid) == MARKS[2098][:2] and u is b.front(u.side)
            and bool(u.hp) and not u.out and not u.memory['消逝'])


def blocks_weakening(b, u):
    """A pure query between snapshots. A reserve still awaiting takeover is alive."""
    return _poet(b, u) and any(_fallen(p) and not p.reserve for p in _neighbors(b, u, 1))


def blocks_status(b, u, v, status):
    # A zero-HP ally may still be saved. Only a confirmed defeat qualifies
    # between the normal entry/start snapshots. Keep this query pure.
    return (u.soul == 2098 and bool(u.hp) and u is b.front(u.side)
            and any(_fallen(p) for p in _neighbors(b, u, 2)))


def incoming_damage(b, u, v, kind, amount, c):
    if (u.soul != 2098 or not u.hp or amount <= 0 or kind not in ('百分比', '固定')
            or (c and c.bonus) or u is not b.front(u.side)):
        return
    first_or_last = 0 if kind == '百分比' else -1
    if _fallen(b.teams[u.side][first_or_last]):
        key = '免'+kind
        u.memory['薇尔诗'+key] = 1
        u.give(key, b.limit, removable=False)
        _record(b, u, f'阵亡后即时{key}')
        return 0


def damage_bonus(b, u, v, c):
    if u.soul == 2098 and u.hp and _alive(b.teams[u.side][0]) and b._current_attack(c, u, v):
        team = list(members(b, u.side))
        total = sum(p.maxhp for p in team)
        lost = sum(p.maxhp-p.hp for p in team)
        return (100*lost//total)/100


def _adjusted_heal(b, u, v, amount):
    # Effects.heal returns the capped HP gain. Mirror its rate adjustments for
    # overflow without reading ledger state, including when auditing is off.
    from . import effects, passives
    if u.value('湮灭') or u.value('星火之灼') or passives.heal_block(b, u):
        return 0
    # At full HP a blocked heal and an entirely overflowing one both return
    # zero. Reuse only the engine's read-only immunity queries in this case.
    if u.hp == u.maxhp and (trial := getattr(effects, 'trial', None)):
        if trial.invoke(b, v, 'blocks_opponent_heal') or trial.invoke(b, v, 'blocks_heal'):
            return 0
    if '星赎' in u.status:
        amount *= 1.3
    half = 50 if v.value('抑疗') or v.value('减疗') else 0
    rate = u.value('受疗降低')
    if type(rate) is not int or not 0 < rate <= 100:
        rate = 0
    if u.memory['晦暗之因'] >= 5:
        from .soul_group_b_special import heal_reduction
        rate = max(rate, heal_reduction(b, u))
    if half or rate:
        amount = amount * (100-max(half, rate)) / 100
    return max(0, int(passives.adjust_healing(b, u, amount)))


def on_attack(b, u, v, c):
    if (not _poet(b, u) or c.damage <= 0 or not b._current_attack(c, v, u)
            or getattr(c, '_poet_heal_checked', False)):
        return
    c._poet_heal_checked = True
    _neighbor_heal(b, u, v)


def element_loss(b, u, v, loss):
    """One positive HP loss from a direct elemental skill packet, with no Cast."""
    if (type(loss) is int and loss > 0 and _poet(b, u) and v is b.enemy(u)
            and v.hp and not v.out and not v.memory['消逝']):
        _neighbor_heal(b, u, v)


def _neighbor_heal(b, u, v):
    if (u.temp['薇尔诗恢复中'] or v.temp['薇尔诗恢复中']
            or not any(_alive(p) for p in _neighbors(b, u, 1))):
        return
    u.temp['薇尔诗恢复中'] = 1
    try:
        entries = u.entries, v.entries
        base = u.maxhp//3
        missing = u.maxhp-u.hp
        overflow = max(0, _adjusted_heal(b, u, v, base) - missing)
        healed = b.heal(u, base, skill=False)
        reflected = 0
        # Immediate post-heal drains can reduce HP again before heal returns.
        if (healed == missing and u.hp and v.hp and overflow*26//100 and v is b.enemy(u)
                and not u.memory['消逝'] and not v.memory['消逝']
                and u is b.front(u.side) and entries == (u.entries, v.entries)):
            reflected = b.damage(u, v, overflow*26//100, '真实', reflected=True)
        _record(b, u, f'相邻存活回血 {healed}、溢出反真 {reflected}', healed or reflected)
    finally:
        u.temp.pop('薇尔诗恢复中', None)


def _clear_random(b, u, v, count):
    ids = b.rng.sample(list(v.pp), min(count, len(v.pp)))
    _record(b, u, f'随机清空 {len(ids)} 个技能 PP', b.pp(v, -99, ids))


def verdict(b, c, ko):
    u, v = c.user, c.target
    if (u.soul not in (1204, 1834) or not ko or not u.hp or v.hp or v.reserve
            or v.temp['主动退场'] or not b.choices(v.side)
            or c.bonus or ((c.invalid or c.missed) and not c.bypass)
            or v is not b.enemy(u) or v.entries != c.target_entry or u.entries != c.user_entry):
        return
    if u.soul == 1204:
        # Glossary 116 explicitly starts a seed at level zero.
        count = MARKS[1204][2][4] if '黑暗之种' in v.memory else 0
    else:
        count = min(5, u.memory['秽黯之根'])
    if count:
        u.charges['暗王后继清气'] = count
        _record(b, u, f'下只出战清气 {count} 个技能')


def defeated(b, u, v):
    if u.hp or not u.out or u.reserve or u.temp['不触发遗愿'] or u.memory['消逝']:
        return
    if u.soul == 2098:
        holders = [p for p in members(b, u.side) if p is not u and _alive(p)]
        for p in holders:
            p.marks['黄金万象'] = 1
        _record(b, u, f'黄金万象 {len(holders)} 只', holders)
    elif (v.hp and not u.temp['主动退场']
          and (u.soul == 1834 or (u.soul == 1204 and '黑暗之种' in v.memory))):
        _record(b, u, '被击败害怕', _applied(b, u, v, '害怕', later=True))
        if u.soul == 1834 and (count := min(5, v.memory['晦暗之因'])):
            _clear_random(b, u, v, count)
            for _ in range(count):
                _record(b, u, '晦暗之因诅咒', _applied(b, u, v, '诅咒', .2, later=True))


def enemy_entry(b, u, v):
    if not v.hp or v is not b.enemy(u):
        return
    if u.soul in (1204, 1834):
        if count := u.charges.pop('暗王后继清气', 0):
            _clear_random(b, u, v, count)
    elif u.soul == 1246 and v.stay == 1 and v.temp['已切换'] and v.temp['神印登场'] != v.entries:
        v.temp['神印登场'] = v.entries
        v.memory['神印'] = min(3, v.memory['神印'] + 1)
        _record(b, u, '主动切换叠神印')
    elif u.soul == 2176:
        # Track the actual opposing pair. Do not mark either opening leads or
        # the opponent of an owner that switched in at the same time.
        previous = b.previous[v.side]
        if previous is not None and u.charges['狂怒对位'] == previous+1 and previous != v.slot:
            old = b.teams[v.side][previous]
            if old.hp and not old.memory['消逝'] and u.charges['狂怒必暴']:
                _penalty(b, u, old, u.charges['狂怒必暴'])
        u.charges['狂怒对位'] = v.slot+1


def reflect_status(b, u, v, status):
    # A skill can cover the next-turn timer and be purged before it starts.
    # The purge event only lists active timers. Keep the inherent one usable.
    if u.soul == 1204:
        return bool(u.value('魂印弹控'))
    # Glossary 409. Conversion of non-fear statuses is owned by reflect_as.
    return u.soul == 1834 and status == '害怕' and bool(u.value('暗王反弹'))


def purged(b, u, v, removed):
    # A longer skill effect may have covered a shorter inherent timer. Restore
    # only the still-live part of that timer after the skill is cleared.
    if u.soul == 2098 and '免弱化' in removed and u.memory['薇尔诗免弱化']:
        u.give('免弱化', b.limit, removable=False)
    elif u.soul in (1204, 1246):
        key = '弹控' if u.soul == 1204 else '免弱化'
        timer = u.effects.get('魂印'+key)
        if key in removed and timer and timer.stop > u.turn:
            u.give(key, timer.stop-max(timer.start, u.turn), later=timer.start > u.turn, removable=False)
            _record(b, u, '保留魂印'+key)


def _judgment(v, count):
    # Glossary 547. Only the persistent stack is available here.
    v.memory['荣光之裁'] = min(3, v.memory['荣光之裁'] + count)


def _gain_rage(u):
    u.memory['狂怒之雷'] = min(6, u.memory['狂怒之雷'] + 1)
    if u.memory['狂怒之雷'] == 6:
        # Commit even if a temporary override already displays 电 this turn.
        u.element = '电'


def _penalty(b, u, v, count):
    before = v.memory['鸣銮之罚']
    v.memory['鸣銮之罚'] = min(3, before+count)
    _record(b, u, f'鸣銮之罚 {v.memory["鸣銮之罚"]} 层', v.memory['鸣銮之罚'] != before)


def enter(b, u, v):
    if u.soul == 1246 and u.slot == 0 and u.entries == 1:
        u.shield += u.maxhp * MARKS[1246][2][5] // 100
        _record(b, u, '神照')
    elif u.soul in (1253, 1260):
        # Glossaries 57 and 548. One chance on the first prepared attack per entry.
        name = '狂怒雷电' if u.soul == 1253 else '神圣雷电'
        u.charges[name] = MARKS[u.soul][2][0 if u.entries == 1 else 1]
        _record(b, u, '召唤'+name)
    elif u.soul == 2176:
        # Glossary 605 keeps the layers on departure, not the next-attack flags.
        _gain_rage(u)
        u.charges['狂怒必暴'] = 1 + u.memory['狂怒之雷']//3
        u.charges['狂怒对位'] = v.slot+1
        _record(b, u, '狂怒之雷与必暴次数')
    elif u.soul == 2098:
        _team_immunity(b, u)
        if b.rules_version>=11:
            u.marks.pop('白皑免疫',None)
            u.charges.pop('白皑入口',None)
        if any(_alive(p) for p in _neighbors(b, u, 2)):
            if b.rules_version>=11:
                u.charges['白皑入口']=1
            for p in (u, v):
                if p.hp:
                    p.memory['重生免异常'] = 1
            _record(b, u, '隔位存活双方免一次异常')
    elif u.soul == 2121:
        u.temp.pop('圣光麻痹被免疫', None)
        u.temp['初始麻痹'] = u.status.get('麻痹', 0)
        u.temp['圣光初始尝试'] = len(v.attempts)
        count = min(6, 1 + u.memory['神圣之霆增量'])
        u.charges['神圣之霆'] = count
        if v.hp:
            _judgment(v, count)
            v.charges['圣光攻击转化'] = u.entries
            v.charges['圣光属性麻痹'] = u.entries
            v.charges['圣光未用技能'] = u.entries
        _record(b, u, f'神圣之霆 {count} 道')


def start(b, u, v):
    if u.soul == 1834 and u.hp * 2 > u.maxhp:
        u.give('固有免控', MARKS[1834][2][1], removable=False)
        u.give('暗王反弹', MARKS[1834][2][1], removable=False)
        _record(b, u, '两回合免异常')
    elif u.soul in (1218, 1730) and v.hp:
        if not v.up:
            u.give('枫眠必暴', 1, removable=False)
            _record(b, u, '当回合攻击必暴')
        elif b.clear_stages(v) and u.hp and v.hp:
            # The formatted 1730 entry nests the fallback under successful removal.
            burned = _applied(b, u, v, '烧伤')
            _record(b, u, '消强后烧伤', burned)
            if u.soul == 1730 and not burned:
                _record(b, u, '烧伤未触发消回合', b.purge(v))
    elif u.soul == 1246:
        divisor, shield = MARKS[1246][2][6:]
        if u.hp * divisor > u.maxhp:
            u.give('固有免控', 1, removable=False)
            u.give('魂印免弱化', 1, removable=False)
            if not u.value('免弱化'):
                u.give('免弱化', 1, removable=False)
            _record(b, u, '神启免异常及弱化')
        elif u.hp * divisor < u.maxhp:
            u.shield += u.maxhp * shield // 100
            _record(b, u, '神启护盾')
    elif u.soul in (1253, 2176):
        # Use a non-purgeable field timer. Leaving and returning cannot reuse
        # this start check. Glossary 416 still reads the loss at the later hit.
        if u.hp*2 != u.maxhp:
            key = '雷电附伤' if u.low else '雷电增伤'
            rate = MARKS[1253][2][6 if u.low else 4] if u.soul == 1253 else 60
            u.give(key, 1, rate, removable=False)
            _record(b, u, key+f' {rate}%')
    elif u.soul == 2098:
        _team_immunity(b, u)
    elif u.soul == 2121:
        u.temp['初始麻痹'] = u.status.get('麻痹', 0)
        u.temp['圣光初始尝试'] = len(v.attempts)


def _paralyze(b, u, v, *, later=False):
    # A failed application alone is not proof of immunity. Observe only the
    # explicit protection on these attempts, not a duplicate or conversion.
    immune = b.immune(v, '异常') or v.value('弹控')
    eligible = not u.temp['限制攻效'] and b.party[u.side].get('圣语空心', 0) < b.turn
    applied = _applied(b, u, v, '麻痹', later=later)
    if not applied and immune and eligible:
        u.temp['圣光麻痹被免疫'] = 1
    return applied


def opponent_use(b, u, v, c):
    # Glossaries 476 and 310. The next use precedes invalidation and accuracy.
    if (u.soul != 2121 or c.bonus or not v.hp or c.user is not v or c.target is not u
            or c.user_entry != v.entries or c.target_entry != u.entries):
        return
    key = '圣光攻击转化' if c.move.attack else '圣光属性麻痹'
    if v.charges.pop(key, None) != u.entries:
        return
    if c.move.attack:
        # Like other simultaneous conversions to one status, keep the longest.
        remaining = max(v.status.values(), default=v.turn)-v.turn
        changed = remaining > 0 and b.convert_status(v, '麻痹', turns=remaining*3, later=True)
        _record(b, u, '对手首次攻击异常转三倍麻痹', changed)
    else:
        _record(b, u, '对手首次属性麻痹', _paralyze(b, u, v, later=True))


def _dark_end(b, u, v):
    if u.low and v.hp:
        if not _applied(b, u, v, '害怕', later=True):
            divisor = MARKS[1204][2][2] if u.soul == 1204 else 3
            _record(b, u, '害怕未触发吸取', b.drain(u, v, v.maxhp//divisor, skill=False))
        else:
            _record(b, u, '低体力害怕')
    elif u.soul == 1204 and u.hp*2 > u.maxhp:
        turns = MARKS[1204][2][3]
        u.give('魂印弹控', turns, later=True, removable=False)
        old = u.effects.get('弹控')
        if not old or old.stop < u.turn + 1 + turns:
            # A shorter skill timer may still be protecting this phase.
            active = bool(u.value('弹控'))
            u.give('弹控', turns+int(active), later=not active, removable=False)
            _record(b, u, '两回合弹控')


def finish(b, u, v):
    if u.soul in (1204, 1834):
        u.temp['暗王战阶已判'] = 1
        _dark_end(b, u, v)
    elif u.soul in (1218, 1730) and (u.status or (v.hp and v.status)):
        args = MARKS[u.soul][2]
        paid = b.pp(v, -args[3]) if v.hp else 0
        healed = b.heal(u, args[4], skill=False) if u.soul == 1730 else 0
        _record(b, u, '异常扣气与回血' if u.soul == 1730 else '异常扣气', paid or healed)
    elif u.soul == 1246 and v.hp and v.temp.pop('神印登场', None) == v.entries:
        if layers := min(3, v.memory['神印']):
            amount = u.maxhp // MARKS[1246][2][layers]
            _record(b, u, f'神印 {layers} 层真伤', b.damage(u, v, amount, '真实'))
    elif u.soul == 1260:
        args = MARKS[1260][2]
        if u.low and v.hp:
            if not _applied(b, u, v, '麻痹', args[3]/100, later=True):
                _record(b, u, '麻痹未触发消回合', b.purge(v))
            else:
                _record(b, u, '低体力麻痹')
        elif u.hp*2 > u.maxhp:
            percent = b.rng.randint(*args[5:7])
            u.give('神圣雷电增伤', 1, percent, later=True, removable=False)
            _record(b, u, f'下回合增伤 {percent}%')
    elif u.soul == 2121:
        if u.low and v.hp:
            _record(b, u, '低体力麻痹', _paralyze(b, u, v, later=True))
        elif u.hp*2 > u.maxhp:
            u.charges['圣光增伤'] = 1
            _record(b, u, '下次攻击增伤 50%')
        # Glossaries 367, 412. Independent check at battle end, before expiry.
        # Older engines lack status_event. Do not count a conversion (310)
        # as an infliction solely because the paralysis deadline increased.
        received = (not u.temp['初始麻痹'] and '麻痹' in u.status
                    and any(s == '麻痹' for s, _ in v.attempts[u.temp['圣光初始尝试']:]))
        if (u.temp['圣光麻痹被免疫'] or u.temp.get('圣光受到麻痹') == u.entries
                or received):
            u.temp['圣光净化'] = u.entries
            u.temp['圣光净化目标'] = v.slot
            u.temp['圣光净化登场'] = v.entries


def turn_end(b, u, v):
    # Only the original rival's next idle turn. A missed or invalid skill
    # was used and leaves this listener armed for a later turn.
    if (u.soul == 2121 and v.hp and not v.temp['使用技能']
            and v.charges.get('圣光未用技能') == u.entries):
        del v.charges['圣光未用技能']
        v.give('圣光攻击先制上限', 1, later=True, removable=False)
        _record(b, u, '未用招对手下回合攻击先制不高于零')


def after_turn(b, u, v):
    # 1204's formatted description moves *only* an interrupted check here.
    if u.soul == 1204 and not u.temp['暗王战阶已判'] and not v.hp:
        _dark_end(b, u, v)
    elif u.soul == 2121 and u.temp.pop('圣光净化', None) == u.entries:
        slot = u.temp.pop('圣光净化目标', None)
        entry = u.temp.pop('圣光净化登场', None)
        changed = b.cleanse(u)
        if v.hp and v is b.enemy(u) and v.slot == slot and v.entries == entry:
            changed += int(b.purge(v))
            if u.hp and v.hp and v is b.enemy(u) and v.entries == entry:
                changed += len(b.clear_stages(v))
        _record(b, u, '麻痹响应净化与双消', changed)


def _rage_sources(b, c, *, preparing):
    u = c.user
    # Glossaries 605, 607. Count independent, observable guarantees before
    # they collapse into c.crit. A random crit result is not another source.
    if not hasattr(c, '_rage_source'):
        count = u.memory['狂怒之雷']
        c._rage_charged = u.spend('狂怒必暴')
        c._rage_source = count == 6 or bool(count and u.element == '电战斗' and b.override_element(u, '电'))
    # A missed or invalid attack skips prepare but 2655 still needs its observed sources.
    # Re-evaluate on prepare if it does run, without spending a second charge.
    if preparing or not hasattr(c, '_rage_triple'):
        grants = b.party[u.side]
        known = sum((c._rage_charged, c._rage_source, bool(u.value('必暴')), bool(u.value('觉醒')),
                     grants.get('辛之印记', 0) >= b.turn, bool(grants.get('下次命中必暴'))))
        if b.rules_version >= 6:
            from .trial_extra_j_rage import source_count
            known = source_count(b, c, c._rage_charged, c._rage_source)
        c._rage_count = known
        c._rage_triple = known >= 3
        if preparing and (c._rage_charged or c._rage_source):
            c.crit = True
            _record(b, u, f'狂怒必暴，已识别 {known} 个来源')


def _rage_factor(c):
    return 2 if c.first or getattr(c, '_rage_triple', False) else 1


def pre_use(b, u, v, c):
    """Glossary 476. Spending precedes reactions, accuracy and invalidation."""
    if (not c.move.attack or c.bonus or not u.hp or not v.hp or c.user is not u or c.target is not v
            or u.entries != c.user_entry or v.entries != c.target_entry or v is not b.enemy(u)
            or u is not b.front(u.side)):
        return
    if u.soul == 2176:
        _rage_sources(b, c, preparing=False)
        if c._rage_source:
            u.charges['狂怒待判'] = 1
    elif u.soul == 2121 and u.charges['神圣之霆']:
        # Spend after the actual use. A move can exit before the used hook,
        # for example because a response replaced the target.
        u.charges['圣光本招目标'] = v.slot+1
        u.charges['圣光本招登场'] = v.entries


def prepare(b, c):
    u = c.user
    if not c.move.attack or c.invalid or c.missed or c.bonus:
        return
    bonus = 0
    if u.soul in (1218, 1730) and u.value('枫眠必暴'):
        c.crit = True
    elif u.soul in (1253, 2176):
        c._lightning_ready = True
        if u.soul == 1253 and (rate := u.charges.pop('狂怒雷电', 0)):
            c._rage_lightning = b.chance(rate/100)
            c.crit |= c._rage_lightning
            _record(b, u, '狂怒雷电必暴', c._rage_lightning)
        elif u.soul == 2176:
            _rage_sources(b, c, preparing=True)
        bonus = u.value('雷电增伤') * _rage_factor(c)
    elif u.soul == 1260:
        c._lightning_ready = True
        c._holy_lightning = u.charges.pop('神圣雷电', 0)
        bonus = u.value('神圣雷电增伤')
    elif u.soul == 2121 and u.spend('圣光增伤'):
        bonus = 50
    if bonus:
        # Ordinary bonuses are additive (helper 174), including later segments.
        # Keep the previous value on the owner: leave/action_end can run
        # without used when a reaction aborts the cast or forces a switch.
        u.temp['雷电原增伤'] = u.temp['增伤']
        c._lightning_bonus = True
        u.temp['增伤'] += bonus/100
        _record(b, u, f'本招增伤 {bonus}%')


def _restore_bonus(u):
    if u.soul in (1253, 2176, 1260, 2121) and '雷电原增伤' in u.temp:
        u.temp['增伤'] = u.temp.pop('雷电原增伤')


def leave(b, u, v, reason):
    _restore_bonus(u)


def _lightning_hit(b, c):
    u, v = c.user, c.target
    if u.soul == 1253 and c.damage and getattr(c, '_rage_lightning', False):
        amount = c.damage * MARKS[1253][2][2] // 100
        _record(b, u, '狂怒雷电附伤', b.damage(u, v, amount, '百分比'))
    if u.soul in (1253, 2176) and u.hp and v.hp and u.value('雷电附伤'):
        rate = u.value('雷电附伤') * _rage_factor(c)
        amount = (u.maxhp-u.hp) * rate // 100
        _record(b, u, '已损体力附伤', b.damage(u, v, amount, '百分比'))
    elif u.soul == 1260 and (rate := getattr(c, '_holy_lightning', 0)):
        _record(b, u, '神圣雷电麻痹', _applied(b, u, v, '麻痹', rate/100))


def after_attack(b, c):
    if c.damage > 0 and c.target.hp and b._current_attack(c, c.user, c.target):
        _lightning_hit(b, c)


def _rage_used(b, c):
    u, v = c.user, c.target
    u.charges.pop('狂怒待判', None)
    # Before the use hook was added, invalid or missed casts skipped prepare.
    # Keep the direct-callback path equivalent when the source is absent.
    if not hasattr(c, '_rage_source'):
        _rage_sources(b, c, preparing=False)
    if c._rage_source and not c.damage:
        _gain_rage(u)
        _record(b, u, f'零攻击伤害后狂怒之雷 {u.memory["狂怒之雷"]} 道')
    if not c.damage or not v.hp or not b._current_attack(c, u, v):
        return
    if c._rage_source:
        _penalty(b, u, v, 1)
    if b.rules_version < 6 and c.crit and v.memory['鸣銮之罚']:
        u.charges['鸣銮伤害'] = c.damage
        u.charges['鸣銮目标'] = v.slot
        u.charges['鸣銮登场'] = v.entries


def action_end(b, u, v):
    _restore_bonus(u)
    if not u.hp:
        return
    if u.soul == 2121 and (slot := u.charges.pop('圣光本招目标', 0)):
        entry = u.charges.pop('圣光本招登场')
        _spend_thunder(b, u, v, slot-1, entry)
        return
    if u.soul == 2176 and u.charges.pop('狂怒待判', 0):
        _gain_rage(u)
        _record(b, u, '攻击提前结束，狂怒之雷增加')
    # Glossary 437. Use one aggregate attack total, never a per-packet hit.
    if u.soul != 2176 or not (damage := u.charges.pop('鸣銮伤害', 0)):
        return
    slot = u.charges.pop('鸣銮目标')
    entry = u.charges.pop('鸣銮登场')
    if u.hp and v.hp and v.slot == slot and v.entries == entry and v.memory['鸣銮之罚']:
        v.memory['鸣銮之罚'] -= 1
        _record(b, u, '消耗鸣銮之罚附伤', b.damage(u, v, damage*20//100, '百分比'))


def used(b, c):
    u, v = c.user, c.target
    if not c.move.attack or c.bonus or not u.hp or c.user_entry != u.entries:
        return
    if (u.soul == 1834 and v.hp and b._current_attack(c, u, v) and u.memory['秽黯之根']
            and (not c.hit_muted or c.bypass or c.raw or c.damage)):
        amount = 80 * min(5, u.memory['秽黯之根'])
        _record(b, u, '秽黯之根附真伤', b.damage(u, v, amount, '真实'))
    if getattr(c, '_lightning_bonus', False):
        _restore_bonus(u)
    if u.soul == 2176:
        _rage_used(b, c)
    if (getattr(c, '_lightning_ready', False) and not c.damage and v.hp and b._current_attack(c, u, v)):
        _lightning_hit(b, c)
    if u.soul == 2121:
        u.charges.pop('圣光本招目标', None)
        u.charges.pop('圣光本招登场', None)
        _spend_thunder(b, u, v, v.slot, c.target_entry)


def _spend_thunder(b, u, v, slot, entry):
    if not u.hp or not u.charges['神圣之霆']:
        return
    count = u.charges['神圣之霆']
    if count < 6:
        del u.charges['神圣之霆']
    if not v.hp or v is not b.enemy(u) or v.slot != slot or v.entries != entry:
        return
    # Glossary 546. Each failed application adds one layer. Limit the bonus
    # to five because each entry already grants one of the six possible stacks.
    hits = sum(_paralyze(b, u, v) for _ in range(count))
    if hits:
        u.memory['神圣之霆增量'] = min(5, u.memory['神圣之霆增量'] + hits)
    if count > hits:
        _judgment(v, count-hits)
    _record(b, u, f'神圣之霆麻痹 {hits}/{count} 次')


def opponent_used(b, u, c):
    # Glossary 432 checks a use, independent of accuracy and attack type.
    if u.soul == 2098 and c.target is u and _alive(b.teams[u.side][-1]):
        _record(b, u, '末位存活回气', b.pp(u, 1))
