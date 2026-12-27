"""Rule-5 trial callbacks for owners 3941–4004. Dispatch and version checks live upstream."""

_FEAR = '战阶结束时低于半血令对手害怕，未触发则吸取其最大体力的 1/3'
_MAPLE = '回合开始对手无强化则当回合攻击必暴，有强化则消强成功后烧伤'
_MAPLE_END = '战阶结束时任一方异常则对手全部技能 PP -2'
_RAGE = '回合开始高于半血则增伤，低于半血则攻击正伤后按当前已损体力附伤，先手翻倍'
MARKS = {
    1204: (3941, 1539, (2, 100, 3, 2, 2, 100, 1),
           _FEAR+'，高于半血则随后两回合弹控，中断改在回合结束后判断',
           '黑暗之种与击败、被击败联动，弹控和技能同名效果的重叠时序'),
    1834: (3941, 2220, (2, 2, 1),
           '回合开始高于半血则两回合免异常，'+_FEAR,
           '以害怕反弹异常、秽黯之根和晦暗之因、击败与被击败联动'),
    1218: (3954, 1553, (100, 100, 100, 2, 1), _MAPLE+'，'+_MAPLE_END,
           '烧伤时长、与消强反制及同时点异常结算的顺序待核'),
    1730: (3954, 2122, (100, 100, 100, 2, 300, 1),
           _MAPLE+'，烧伤未触发则消回合，'+_MAPLE_END+'并回血 300',
           '烧伤时长、与消强反制及同时点异常结算的顺序待核'),
    1246: (3986, 1581, (100, 8, 6, 4, 2, 30, 2, 30),
           '自己首发首次登场获 30% 盾，回合开始高于半血免异常和弱化，低于半血获 30% 盾',
           '神秘结界、神印、场下保护及其他首发的神照'),
    1253: (3994, 1590, (100, 50, 50, 2, 50, 2, 50, 1),
           '登场首次攻击判狂怒雷电必暴和 50% 附伤，'+_RAGE+'（50%）',
           '无效与零伤害响应、返场附伤与暴击的概率关联及附伤先后待核'),
    2176: (3994, 2579, (1, 0),
           '登场累计狂怒之雷，按层数赋予必暴次数，满六道转电系并持续必暴，'+_RAGE+'（60%）',
           '满层前消耗与复原系别、鸣銮之罚、致命一击来源计数与技能取消、无效和零伤响应'),
    2098: (4000, 2513, (1, 0),
           '末位存活时对手用招后全部技能 PP +1，登场和回合开始检测首位、末位死亡后免百分比、固定伤害',
           '阵亡即时响应、场下指定限制、黄金万象、相邻与隔位效果、全队损血增伤'),
    1260: (4004, 1596, (100, 50, 2, 100, 2, 50, 100, 1),
           '神圣雷电首攻正伤后判麻痹，战阶结束低于半血麻痹未触发则消回合，高于半血下回合增伤 50%～100%',
           '神圣雷电无视免伤、无效与零伤害响应、随机增伤分布'),
    2121: (4004, 2532, (1, 0),
           '登场叠神圣之霆与荣光之裁，攻击后耗霆判麻痹，战阶结束高于半血下次攻击增伤 50%、低于半血麻痹，部分麻痹响应',
           '荣光之裁抵免和状态判定、对手下次行动限制、完整免疫及受麻痹记录、技能联动与未命中消耗'),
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


def _team_immunity(b, u):
    # A KO may be noticed only at the next available hook. Reapply after reset_field.
    for slot, kind in ((0, '百分比'), (-1, '固定')):
        key = '薇尔诗免'+kind
        if not _alive(b.teams[u.side][slot]):
            u.memory[key] = 1
        if u.memory[key] and not u.value('免'+kind):
            u.give('免'+kind, b.limit, removable=False)
            _record(b, u, key)


def _judgment(v, count):
    # Glossary 547. Only the persistent stack is available here.
    v.memory['荣光之裁'] = min(3, v.memory['荣光之裁'] + count)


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
        u.memory['狂怒之雷'] = min(6, u.memory['狂怒之雷'] + 1)
        u.charges['狂怒必暴'] = 1 + u.memory['狂怒之雷']//3
        if u.memory['狂怒之雷'] == 6 and u.element != '电':
            u.element = '电'
        _record(b, u, '狂怒之雷与必暴次数')
    elif u.soul == 2098:
        _team_immunity(b, u)
    elif u.soul == 2121:
        u.temp['初始麻痹'] = u.status.get('麻痹', 0)
        count = min(6, 1 + u.memory['神圣之霆增量'])
        u.charges['神圣之霆'] = count
        if v.hp:
            _judgment(v, count)
        _record(b, u, f'神圣之霆 {count} 道')


def start(b, u, v):
    if u.soul == 1834 and u.hp * 2 > u.maxhp:
        u.give('固有免控', MARKS[1834][2][1], removable=False)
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


def _paralyze(b, u, v, *, later=False):
    # A failed application alone is not proof of immunity. Observe only the
    # explicit protection on these attempts, not a duplicate or conversion.
    immune = b.immune(v, '异常') or v.value('弹控')
    eligible = not u.temp['限制攻效'] and b.party[u.side].get('圣语空心', 0) < b.turn
    applied = _applied(b, u, v, '麻痹', later=later)
    if not applied and immune and eligible:
        u.temp['圣光麻痹被免疫'] = 1
    return applied


def _dark_end(b, u, v):
    if u.low and v.hp:
        if not _applied(b, u, v, '害怕', later=True):
            divisor = MARKS[1204][2][2] if u.soul == 1204 else 3
            _record(b, u, '害怕未触发吸取', b.drain(u, v, v.maxhp//divisor, skill=False))
        else:
            _record(b, u, '低体力害怕')
    elif u.soul == 1204 and u.hp*2 > u.maxhp:
        turns = MARKS[1204][2][3]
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
        if u.temp['圣光麻痹被免疫'] or u.status.get('麻痹', 0) > u.temp['初始麻痹']:
            u.temp['圣光净化'] = u.entries


def after_turn(b, u, v):
    # 1204's formatted description moves *only* an interrupted check here.
    if u.soul == 1204 and not u.temp['暗王战阶已判'] and not v.hp:
        _dark_end(b, u, v)
    elif u.soul == 2121 and u.temp.pop('圣光净化', None) == u.entries:
        changed = b.cleanse(u)
        if v.hp:
            changed += int(b.purge(v))
            changed += len(b.clear_stages(v))
        _record(b, u, '麻痹响应净化与双消', changed)


def prepare(b, c):
    u = c.user
    if not c.move.attack or c.invalid or c.missed or c.bonus:
        return
    bonus = 0
    if u.soul in (1218, 1730) and u.value('枫眠必暴'):
        c.crit = True
    elif u.soul in (1253, 2176):
        if u.soul == 1253 and (rate := u.charges.pop('狂怒雷电', 0)):
            c._rage_lightning = b.chance(rate/100)
            c.crit |= c._rage_lightning
            _record(b, u, '狂怒雷电必暴', c._rage_lightning)
        elif u.soul == 2176:
            charged = u.spend('狂怒必暴')
            if charged or u.memory['狂怒之雷'] == 6:
                c.crit = True
                _record(b, u, '消耗狂怒必暴' if charged else '满层狂怒之雷必暴')
        bonus = u.value('雷电增伤') * (2 if c.first else 1)
    elif u.soul == 1260:
        c._holy_lightning = u.charges.pop('神圣雷电', 0)
        bonus = u.value('神圣雷电增伤')
    elif u.soul == 2121 and u.spend('圣光增伤'):
        bonus = 50
    if bonus:
        # Ordinary bonuses are additive (helper 174), including later segments.
        # Save the old value on the cast, not on a target that could switch.
        c._lightning_base = u.temp['增伤']
        u.temp['增伤'] += bonus/100
        _record(b, u, f'本招增伤 {bonus}%')


def after_attack(b, c):
    u, v = c.user, c.target
    if not c.move.attack or c.invalid or c.missed or c.damage <= 0 or not v.hp:
        return
    if u.soul == 1253 and getattr(c, '_rage_lightning', False):
        amount = c.damage * MARKS[1253][2][2] // 100
        _record(b, u, '狂怒雷电附伤', b.damage(u, v, amount, '百分比'))
    if u.soul in (1253, 2176) and u.hp and v.hp and u.value('雷电附伤'):
        rate = u.value('雷电附伤') * (2 if c.first else 1)
        amount = (u.maxhp-u.hp) * rate // 100
        _record(b, u, '已损体力附伤', b.damage(u, v, amount, '百分比'))
    elif u.soul == 1260 and (rate := getattr(c, '_holy_lightning', 0)):
        _record(b, u, '神圣雷电麻痹', _applied(b, u, v, '麻痹', rate/100))


def used(b, c):
    u, v = c.user, c.target
    if u.soul in (1253, 2176, 1260, 2121) and hasattr(c, '_lightning_base'):
        u.temp['增伤'] = c.__dict__.pop('_lightning_base')
    if (u.soul != 2121 or not c.move.attack or c.invalid or c.missed or c.bonus
            or not u.charges['神圣之霆']):
        return
    count = u.charges['神圣之霆']
    if count < 6:
        del u.charges['神圣之霆']
    if not v.hp or v is not b.enemy(u) or v.entries != c.target_entry:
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
