"""Rules-5 trial souls. EIDs with [1, 0] use the reviewed text for amounts."""


MARKS = {
    2117: (4921, 2527, (1, 0),
           '首发消耗上限 20% 加五维并记录，登场调整较低上限对手，战斗阶段结束回复 1/4',
           '非首发和双龙开局、面板不足扣减、抗性槽响应与累加、溢出临时上限和最优系别'),
    2128: (4933, 2539, (1, 0),
           '首发按双攻判正邪，登场改变信仰对象，信仰者每损失 10% 合计体力攻击额外增伤 15%',
           '非首发初始化、双人副位计量、额外减伤、法之意念'),
    2141: (4942, 2546, (1, 0),
           '在场减攻击伤害 50%，回合开始对手有强化则三回合冰呪必暴穿减伤 20%，否则当回合增伤 50%',
           '霜域血装、固定减伤、强化转弱化与忽略弱化、被击败响应'),
    2147: (4947, 2547, (1, 0),
           '攻击无视正双防，攻击准备时对手无强化则下回合攻击先制 +2，按异常判两回合减伤或回血，双方攻击记录低于 200 时下回合增伤 100%',
           '不武、武道、未进入攻击准备的先制判定、使用时附加记录的 50%'),
    2172: (4971, 2577, (1, 0),
           '首回合登场消强化、盾、罩、异常，成功则获得洞天机并封属，战斗阶段结束按对手正先制或强化回复 1/3',
           '后续回合登场需上回合攻击免疫记录、动态减伤、天机与循天机、洞天机的消耗及响应'),
    2144: (4995, 2553, (1, 0),
           '回合开始无强化时己方免疫下次异常，双方出招后对手免百分比则尝试石化并获两回合必中及免攻击、固定、百分比伤害',
           '双防换算与回血附伤、驱逐与系别保护、免秒杀、气吞山河、先手扣 PP、强制命中效果及属性伤害免疫'),
    753: (5000, 1038, (1, 1, 4, 50, 1, 1, 50, 1),
          '免异常免弱化，登场消回合成功令下招无效，回合初体力较高挂必先，战斗阶段末按已损体力 50% 附伤后回 1/4 与随机两招各 1 PP',
          '虚无的原文与排版注释不一致、轮回保命回溯'),
}


def _record(b, u, label, **details):
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + label, True, soul=u.soul,
                      eid=eid, args=list(args), **details)


def _opening(b, u):
    # enter also runs on an active switch during turn one and between turns.
    return b.turn == u.turn == 1 and u.entries == 1 and u.slot == 0


def _dragon(b, u, v):
    stats = ('atk', 'def', 'spa', 'spd', 'spe')
    if _opening(b, u) and not u.memory['极龙记录']:
        cost = u.maxhp // 5
        b.limit_hp(u, u.maxhp - cost, src=u, reason='天堂极龙兽消耗体力上限')
        for key in stats:
            u.base[key] += cost
        u.memory['极龙记录'] = u.maxhp
        _record(b, u, '消耗体力上限提升五项能力', amount=cost)
    if not v.hp or v.maxhp >= u.memory['极龙记录']:
        return
    amount = v.maxhp // 5
    # Do not invent a lower stat cap or reorder the other dragon's initialization.
    if (not amount or min(v.base[k] for k in stats) <= amount
            or (v.soul == 2117 and not v.memory['极龙记录'])):
        b.note(u, '试验 · 魂印 2117 对手面板下限或初始化顺序待核，跳过对手调整')
        return
    b.limit_hp(v, v.maxhp + amount, src=u, reason='天堂极龙兽提升对手体力上限')
    for key in stats:
        v.base[key] -= amount
    _record(b, u, '对手体力上限提高，其他能力等量下降', amount=amount)


def _faith(b, u):
    # 517. A slot's allegiance persists through departure, unlike a field effect.
    if _opening(b, u) and '正邪' not in u.memory:
        u.memory['正邪'] = (u.base['atk'] > u.base['spa']) - (u.base['atk'] < u.base['spa'])
    stance = u.memory['正邪']
    if stance:
        for member in (b.teams[u.side] if stance > 0 else (u,)):
            if not member.memory['消逝']:  # 239, no longer part of this battle
                member.memory['信仰对象'] = u.uid
        _record(b, u, '正气·己方信仰' if stance > 0 else '邪气·自身信仰')


def _divination(b, u, v):
    # No previous turn on turn one. On later turns a zero damage total
    # would not distinguish immunity from a miss, a shield or no attack.
    if u.turn != 1 or not v.hp:
        return
    cleared = int(bool(b.clear_stages(v)))
    cleared += bool(b.clear_shield(v))
    if v.cover:
        v.cover = 0
        cleared += 1
    cleared += bool(b.cleanse(v))
    if cleared:
        u.charges['洞天机'] += cleared
        v.give('封属', 1)
        _record(b, u, '消除后获得洞天机并封属', categories=cleared)


def enter(b, u, v):
    if u.soul == 2117:
        _dragon(b, u, v)
    elif u.soul == 2128:
        _faith(b, u)
    elif u.soul == 2141:
        u.give('减伤', b.limit, .5, removable=False)
    elif u.soul == 2172:
        _divination(b, u, v)
    elif u.soul == 753:
        u.give('固有免控', b.limit, removable=False)
        u.give('免弱化', b.limit, removable=False)
        if v.hp and b.purge(v):
            v.charges['技能无效'] = max(1, v.charges['技能无效'])
            _record(b, u, '元素·下次技能无效')


def start(b, u, v):
    if u.soul == 2141 and v.hp:
        if v.up:
            u.give('冰呪', 3, removable=False)
            _record(b, u, '冰呪')
        else:
            u.temp['增伤'] += .5
            _record(b, u, '当回合攻击伤害提升 50%')
    elif u.soul == 2147:
        if u.status:
            u.give('减伤', 2, .5, removable=False)
        else:
            u.give('盖亚恢复', 2, removable=False)
        _record(b, u, '两回合减伤' if u.status else '两回合战斗阶段结束恢复')
    elif u.soul == 2144 and not u.up:
        party = b.party[u.side]
        party['免异常次数'] = max(1, party.get('免异常次数', 0))
        _record(b, u, '己方免疫下次异常')
    elif u.soul == 753 and 0 < v.hp < u.hp and not u.value('必先'):
        # The rule-5 ordering hook (engine c20be52) checks this flag
        # independently of numerical skill priority and speed.
        u.give('必先', 1, removable=False)
        _record(b, u, '永恒·当回合必先')


def priority_bonus(b, u, mid):
    if u.soul == 2147 and mid in u.skills and u.skills[mid].attack:
        return u.value('盖亚先制')
    return 0


def prepare(b, c):
    u, v = c.user, c.target
    if not c.move.attack or c.invalid or c.missed:
        return
    if u.soul == 2128:
        followers = [p for p in b.teams[u.side]
                     if p.memory['信仰对象'] == u.uid and not p.memory['消逝']]
        cap = sum(p.maxhp for p in followers)
        if cap:
            steps = 10 * sum(p.maxhp - p.hp for p in followers) // cap
            if steps:
                c.multiplier *= 1 + 15 * steps / 100  # 325, independent factor
                _record(b, u, '信仰对象损血增伤', steps=steps)
    elif u.soul == 2141 and u.value('冰呪'):
        c.crit = True
        c.ignore_reduction = max(c.ignore_reduction, .2)  # 567
    elif u.soul == 2147:
        u.give('无视强化', 1, removable=False)
        # Snapshot before critical hits or the move's own purge clears boosts.
        if not v.up:
            u.give('盖亚先制', 1, 2, later=True, removable=False)


def _used(b, u, c):
    if u.soul == 2147 and c.move.attack:
        # 598. A failed attack still counts as an attack with zero damage.
        # c.damage already aggregates all direct hits, excluding attached damage.
        if u.temp['盖亚记录出场'] != u.entries:
            u.temp['盖亚攻击合计'] = 0
            u.temp['盖亚记录出场'] = u.entries
        u.temp['盖亚攻击合计'] += c.damage
    elif u.soul == 2144 and not c.first and c.target.temp['使用技能']:
        v = b.enemy(u)
        if v.hp and b.immune(v, '百分比'):
            applied = b.inflict(u, v, '石化', later=True)
            for key in ('必中', '免攻击', '免固定', '免百分比'):
                u.give(key, 2, removable=False)
            _record(b, u, '对手免百分比·八方真武帝', petrified=applied)


def used(b, c):
    u, v = c.user, c.target
    if (u.hp and b.front(u.side) is u and u.entries == c.user_entry
            and b.enemy(u) is v and v.entries == c.target_entry):
        _used(b, u, c)


def opponent_used(b, u, c):
    if (u.hp and c.target is u and u.entries == c.target_entry
            and c.user is b.enemy(u) and c.user.entries == c.user_entry):
        _used(b, u, c)


def _life(b, u, v):
    # 753 EID 1038. Only the divisor is unique. The two 50s and the 1s
    # do not define an unambiguous schema. Use the explicit text instead.
    amount = (u.maxhp - u.hp) // 2
    if amount and v.hp:
        b.damage(u, v, amount, '百分比')
    if not u.hp:  # Reflected percentage damage can end the effect here.
        return
    b.heal(u, u.maxhp // MARKS[753][2][2], skill=False)
    options = [mid for mid in u.pp if u.pp[mid] < u.skills[mid].pp]
    if options:
        b.pp(u, 1, b.rng.sample(options, 2) if len(options) > 2 else options)
    _record(b, u, '能量与生命')


def finish(b, u, v):
    if not u.hp:
        return
    if u.soul == 2117:
        b.heal(u, u.maxhp // 4, skill=False)
    elif u.soul == 2147:
        if u.value('盖亚恢复'):
            b.heal(u, u.maxhp * 3 // 10, skill=False)
        if u.temp.get('盖亚记录出场') == u.entries:
            total = u.temp['盖亚攻击合计']
            if total < 200:
                u.give('增伤', 1, later=True, removable=False)
            _record(b, u, '双方攻击伤害合计', damage=total)
    elif u.soul == 2172 and v.hp and (v.temp['精灵先制'] > 0 or v.up):
        b.heal(u, u.maxhp // 3, skill=False)
    elif u.soul == 753:
        _life(b, u, v)
