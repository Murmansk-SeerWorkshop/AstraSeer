"""Rule 5 trial soulmarks for owners 3741 through 3940, SeerAPI 4c7b35c4."""

_DRAIN = '回合初对手异常时攻击命中吸取其体力上限的 1/3。对手用攻击技后，红伤'
_ICE = '攻击计算忽略对手正防御等级，命中后对手仍有强化则尝试冰封'
_GAMMA = '回合初体力较低时攻击先制 +1，较高时'
_LU = '回合初满血免异常、免弱化并攻击必暴，未满时按攻击伤害'
_SWEEP = '回血。战阶末低于 1/3 血时每场一次解除异常和弱化，'

MARKS = {
    1016: (3741, 1317, (1, 50, 20, 40, 50, 200, 400),
           '回合初体力较高时攻击增伤 50%，较低时攻击减伤 50% 并在战阶末回复 200～400',
           '异常时保命解控、使用技能时随机附伤'),
    1120: (3847, 1436, (3, 300, 80, 80, 1, 80, 1),
           _DRAIN+'高于 300 时反弹 80% 并 80% 疲惫，低于 300 时下回合先制 +1、攻击增伤 80%',
           '反伤类型原文与排版有异，暂按百分比。额外行动与累计承伤待核'),
    1620: (3847, 2004, (3, 300, 100, 100, 1, 100, 1),
           _DRAIN+'高于 300 时消回合、等量百分比反伤并疲惫，低于 300 时下回合先制 +1、攻击增伤 100%',
           '额外行动与累计承伤待核'),
    1155: (3886, 1473, (2, 60, 2, 100, 100, 1, 200, 1),
           _ICE, '受击减伤与附伤、冰封失败后下次限伤、无视强化的非攻防交互'),
    1971: (3886, 2341, (60, 1),
           _ICE, '额外减伤及反应、寂杀之魄、肃霜之禁、无视强化的非攻防交互'),
    1165: (3896, 1487, (2, 1, 80, 1),
           '前两次登场首回合免暴伤与弱化。'+_GAMMA+'攻击命中 80% 害怕，失败则消回合。低血攻击另附回合初体力差固伤',
           '抵暴范围、固伤时点与体力差取值待核'),
    1959: (3896, 2375, (1, 0),
           '登场或有替补且禁换时抵首次暴击，此前免弱化，抵挡后解异常并超频 3 回合。'+_GAMMA+'使用攻击后害怕，失败则消回合',
           '超频保命、低血使用时真伤、禁换时转移异常与无替补判定，抵暴联动暂在用招后结算'),
    1203: (3940, 1538, (100, 50, 3, 3, 3, 100, 1),
           _LU+' 50% '+_SWEEP+'下 3 回合攻击先制 +3、增伤 100%',
           '横扫千军按原文取 3 回合，排版写下回合。附伤计入与否、回血顺序待核'),
    1241: (3940, 1578, (100, 100, 3, 3, 3, 100, 1),
           _LU+' 100% '+_SWEEP+'下 3 次所有技能先制 +3、攻击增伤 100%',
           '无效招耗次、附伤计入与否和回血顺序待核'),
}


def _record(b, u, name, triggered=True, **details):
    if triggered:
        b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {name}')
    if b.ledger is not None:
        _, eid, args, *_ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·'+name, bool(triggered), soul=u.soul,
                      eid=eid, args=list(args), **details)


def _clear_bonus(u):
    # Ordinary boosts add (glossary 325). Include every segment in this cast
    # but never multiply unrelated boosts or leak the delta into a later cast.
    if '魂印增伤前值' in u.temp:
        u.temp['增伤'] = u.temp.pop('魂印增伤前值')


def _inflict(b, u, v, status, chance=1, *, later=False):
    # Conversion to 星赐 is a failed trigger too (glossary 319), even if the
    # requested status was already present and would have been extended.
    before = v.status.get(status)
    return b.inflict(u, v, status, chance=chance, later=later) and v.status.get(status) != before


def enter(b, u, v):
    if u.soul not in MARKS:
        return
    _clear_bonus(u)
    if u.soul == 1165 and u.entries <= MARKS[1165][2][0]:
        u.give('免暴伤', 1, removable=False)
        u.give('免弱化', 1, removable=False)
        _record(b, u, '登场免暴伤与弱化')
    elif u.soul == 1959:
        # The engine consumes 抵暴 only on an actual, unblocked critical.
        u.charges['伽玛抵暴'] = u.charges['抵暴'] = 1
        u.give('免弱化', 1, removable=False)
        _record(b, u, '伽玛抵暴')


def start(b, u, v):
    if u.soul not in MARKS:
        return
    a = MARKS[u.soul][2]
    if u.soul == 1016 and v.hp:
        if u.hp > v.hp:
            u.give('魔尊增伤', 1, a[1], removable=False)
        elif u.hp < v.hp:
            u.give('减伤', 1, a[4]/100, removable=False)
            u.give('魔尊回复', 1, removable=False)
            _record(b, u, '魔尊减伤与战阶末回复')
    elif u.soul in (1120, 1620) and v.hp and v.status:
        u.give('天循道吸取', 1, removable=False)
    elif u.soul in (1165, 1959):
        if u.soul == 1959:
            if b.choices(u.side) and not any(isinstance(cmd, str) and cmd.startswith('switch:')
                                             for cmd in b.actions(u.side)):
                enter(b, u, v)
            elif u.charges['伽玛抵暴'] and u.charges['抵暴']:
                u.give('免弱化', 1, removable=False)
        if v.hp and v.hp != u.hp:
            # 1165 desc_formatting_adjustment specifies the opening HP gap.
            u.give('伽玛体力差', 1, v.hp-u.hp, removable=False)
    elif u.soul in (1203, 1241):
        if u.hp == u.maxhp:
            # Keep the soul immunity separate from removable 48 on 24731.
            u.give('固有免控', 1, removable=False)
            u.give('免弱化', 1, removable=False)
            u.give('吕布必暴', 1, removable=False)
            _record(b, u, '满血免异常与弱化、攻击必暴')
        else:
            u.give('吕布回血', 1, a[1], removable=False)
        if u.soul == 1241 and u.charges['横扫千军']:
            u.give('横扫千军', 1, a[4], removable=False)


def priority_bonus(b, u, mid):
    if mid not in u.skills:
        return 0
    if u.soul in (1120, 1620):
        return u.value('天循道先制')
    if u.soul in (1165, 1959) and u.skills[mid].attack and u.value('伽玛体力差') > 0:
        return MARKS[1165][2][1] if u.soul == 1165 else 1
    if u.soul == 1241 or (u.soul == 1203 and u.skills[mid].attack):
        return u.value('横扫千军')
    return 0


def prepare(b, c):
    u = c.user
    if u.soul not in MARKS or not c.move.attack or c.invalid or c.missed:
        return
    _clear_bonus(u)
    percent = 0
    if u.soul == 1016:
        percent = u.value('魔尊增伤')
    elif u.soul in (1120, 1620) and u.value('天循道先制'):
        percent = MARKS[u.soul][2][5]
    elif u.soul in (1155, 1971):
        u.give('无视强化', 1, removable=False)
        _record(b, u, '攻击忽略正防御等级')
    elif u.soul in (1203, 1241):
        if u.value('吕布必暴'):
            c.crit = True
        if u.value('横扫千军'):
            percent = MARKS[u.soul][2][5]
    if percent:
        u.temp['魂印增伤前值'] = u.temp['增伤']
        u.temp['增伤'] += percent/100
        _record(b, u, '攻击增伤', percent=percent)


def after_attack(b, c):
    u = c.user
    if (u.soul in (1203, 1241) and u.value('吕布回血') and c.move.attack
            and not c.invalid and not c.missed and c.damage > 0):
        gained = b.heal(u, c.damage*u.value('吕布回血')//100, skill=False)
        _record(b, u, '按攻击伤害回血', gained, recovered=gained)


def used(b, c):
    u, v = c.user, c.target
    if u.soul not in MARKS:
        return
    _clear_bonus(u)
    if u.soul == 1241 and u.value('横扫千军') and u.spend('横扫千军'):
        if not u.charges['横扫千军']:
            u.effects.pop('横扫千军')
        _record(b, u, '横扫千军耗次', remaining=u.charges['横扫千军'])
    if not c.move.attack or not v.hp or v is not b.enemy(u) or v.entries != c.target_entry:
        return
    # 1959 says 攻击使用后. The remaining branches require a landed attack,
    # including one with zero direct damage (glossaries 431, 432, 598).
    if u.soul != 1959 and (c.invalid or c.missed or (c.hit_muted and not c.bypass)):
        return
    a = MARKS[u.soul][2]
    if u.soul in (1120, 1620) and u.value('天循道吸取'):
        loss = b.drain(u, v, v.maxhp//a[0], skill=False)
        _record(b, u, '攻击命中吸取', loss, loss=loss)
    elif u.soul in (1155, 1971) and v.up:
        applied = _inflict(b, u, v, '冰封')
        _record(b, u, '对手强化时冰封', applied)
    elif u.soul in (1165, 1959):
        gap = u.value('伽玛体力差')
        if gap > 0 and u.soul == 1165:
            loss = b.damage(u, v, gap, '固定')
            _record(b, u, '回合初体力差固伤', loss, gap=gap, loss=loss)
        elif gap < 0:
            chance = a[2]/100 if u.soul == 1165 else 1
            applied = _inflict(b, u, v, '害怕', chance)
            purged = not applied and b.purge(v)
            _record(b, u, '害怕或消回合', applied or purged, fear=applied, purged=purged)


def opponent_used(b, u, c):
    v = c.user
    if not c.move.attack or c.target is not u or u.entries != c.target_entry:
        return
    if u.soul == 1959:
        if (c.blocked and c.invalid and c.crit and not u.charges['抵暴'] and u.spend('伽玛抵暴')):
            immunity = u.effects.get('免弱化')
            if immunity and not immunity.removable:
                del u.effects['免弱化']
            b.cleanse(u)
            applied = b.inflict(u, u, '超频', turns=3)
            _record(b, u, '抵暴解控并超频', overclock=applied)
        return
    if u.soul not in (1120, 1620):
        return
    _, threshold, ratio, chance, priority, _, _ = MARKS[u.soul][2]
    # Glossary 598 assigns zero to a missed or invalid attack. A blocked
    # action with no cast never gets this callback.
    damage = 0 if c.invalid or c.missed else c.damage
    if damage < threshold:
        u.give('天循道先制', 1, priority, later=True, removable=False)
        _record(b, u, '下回合先制与攻击增伤', attack_damage=damage)
    elif damage > threshold and v.hp and v is b.enemy(u) and v.entries == c.user_entry:
        purged = u.soul == 1620 and b.purge(v)
        loss = b.damage(u, v, damage*ratio//100, '百分比', reflected=True)
        # The attacker has used its action, though acted is only set on return.
        tired = bool(v.hp and _inflict(b, u, v, '疲惫', chance/100, later=True))
        _record(b, u, '反伤与疲惫', purged or loss or tired, purged=purged, loss=loss, tired=tired)


def finish(b, u, v):
    if u.soul == 1016 and u.value('魔尊回复'):
        amount = b.rng.randint(*MARKS[1016][2][5:7])
        gained = b.heal(u, amount, skill=False)
        _record(b, u, '魔尊战阶末回复', gained, amount=amount, recovered=gained)
    elif u.soul in (1203, 1241) and not u.memory['已触发横扫千军']:
        divisor, duration, priority = MARKS[u.soul][2][2:5]
        if u.hp*divisor >= u.maxhp:
            return
        u.memory['已触发横扫千军'] = 1
        b.cleanse(u)
        b.clear_stages(u, positive=False)
        if u.soul == 1203:
            u.give('横扫千军', duration, priority, later=True, removable=False)
        else:
            u.charges['横扫千军'] = duration
        _record(b, u, '横扫千军')
