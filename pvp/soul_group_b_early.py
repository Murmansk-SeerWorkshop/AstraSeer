"""Rule 5 trial soulmarks for owners 3741 through 3940, SeerAPI 4c7b35c4."""

_DRAIN = '回合初对手异常时攻击命中吸取其体力上限的 1/3。对手用攻击技后，红伤'
_ICE = '攻击计算忽略对手正防御等级，命中后对手仍有强化则尝试冰封'
_GAMMA = '回合初体力较低时攻击先制 +1，较高时'
_LU = '回合初满血免异常、免弱化并攻击必暴，未满时按攻击伤害'
_SWEEP = '回血。战阶末低于 1/3 血时每场一次解除异常和弱化，'

MARKS = {
    1016: (3741, 1317, (1, 50, 20, 40, 50, 200, 400),
           '回合初体力较高时攻击增伤 50%、用招时附对方已失体力 20%～40%，较低时攻击减伤 50% 并在战阶末回复 200～400。回合初异常则致死攻击留 1 解控',
           '原文死亡时与排版致死攻击范围有异，多段保命与随机分布待核'),
    1120: (3847, 1436, (3, 300, 80, 80, 1, 80, 1),
           _DRAIN+'高于 300 时反弹 80% 并 80% 疲惫，低于 300 时下回合先制 +1、攻击增伤 80%',
           '反伤类型原文与排版有异，暂按百分比。额外行动与累计承伤待核'),
    1620: (3847, 2004, (3, 300, 100, 100, 1, 100, 1),
           _DRAIN+'高于 300 时消回合、等量百分比反伤并疲惫，低于 300 时下回合先制 +1、攻击增伤 100%',
           '额外行动与累计承伤待核'),
    1155: (3886, 1473, (2, 60, 2, 100, 100, 1, 200, 1),
           _ICE+'，冰封失败则下次攻击承伤上限 200。承伤高于半血额外减 60%，低于半血附等量百分比伤害',
           '暂按盾前正攻击伤害逐段分档、盾后应扣值附伤。过量伤害、限伤顺序与无视强化的非攻防交互待核'),
    1971: (3886, 2341, (60, 1),
           _ICE+'，失败或回合初无魄时附肃霜之禁，限制对方队伍技能伤害，按在场魄数衰减。攻击和属性伤害额外减 60%，减免不足 200 则战阶末双方等量真伤，超过 200 且有魄则冻伤 3 回合。真伤增魄至 3',
           '暂按盾前逐段减免值。跨队限伤依赖队伍事件，同换时魄数、献祭与其他强化交互待核'),
    1165: (3896, 1487, (2, 1, 80, 1),
           '前两次登场首回合免暴伤与弱化。'+_GAMMA+'攻击命中 80% 害怕，失败则消回合。低血攻击另附回合初体力差固伤',
           '抵暴范围、固伤时点与体力差取值待核'),
    1959: (3896, 2375, (1, 0),
           '登场抵首次暴击，此前免弱化，抵挡后解异常并超频 3 回合。超频时致死留 1 解其他异常。有替补但禁换时重置并附加、解除自身异常。'+_GAMMA+'使用攻击后害怕，失败则消回合。低血攻击使用时附体力差 70% 真伤',
           '无替补与异常附加时长待核，抵暴联动在无即时通知时延至后续伤害或用招后结算'),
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


def _inflict(b, u, v, status, chance=1, *, turns=1, later=False):
    # Conversion to 星赐 is a failed trigger too (glossary 319), even if the
    # requested status was already present and would have been extended.
    before = v.status.get(status)
    return (b.inflict(u, v, status, turns=turns, chance=chance, later=later)
            and v.status.get(status) != before)


def enter(b, u, v):
    if u.soul not in MARKS:
        return
    if u.soul == 1165 and u.entries <= MARKS[1165][2][0]:
        u.give('免暴伤', 1, removable=False)
        u.give('免弱化', 1, removable=False)
        _record(b, u, '登场免暴伤与弱化')
    elif u.soul == 1971:
        # reset_field leaves turn-local data intact on a same-turn return.
        u.temp.pop('寂杀待结算', None)
    elif u.soul == 1959:
        # The engine consumes 抵暴 only on an actual, unblocked critical.
        u.charges['伽玛抵暴'] = u.charges['抵暴'] = 1
        # Refreshing a one-turn effect in start would leave a gap when the
        # rival's opening effects run first. End this grant on charge spent.
        u.give('免弱化', b.limit, removable=False)
        _record(b, u, '伽玛抵暴')


def start(b, u, v):
    if u.soul not in MARKS:
        return
    a = MARKS[u.soul][2]
    if u.soul == 1016:
        if u.charges['符文替换']:
            return  # 2395 reads the live condition at each settlement instead.
        if u.status:
            u.give('魔尊保命', 1, a[0], removable=False)
        if v.hp and u.hp > v.hp:
            u.give('魔尊增伤', 1, a[1], removable=False)
        elif u.hp < v.hp:
            u.give('减伤', 1, a[4]/100, removable=False)
            u.give('魔尊回复', 1, removable=False)
            _record(b, u, '魔尊减伤与战阶末回复')
    elif u.soul in (1120, 1620) and v.hp and v.status:
        u.give('天循道吸取', 1, removable=False)
    elif u.soul == 1971 and not u.memory['寂杀之魄']:
        u.give('回合初无魄', 1, removable=False)
    elif u.soul in (1165, 1959):
        if u.soul == 1959:
            if b.choices(u.side) and not any(isinstance(cmd, str) and cmd.startswith('switch:')
                                             for cmd in b.actions(u.side)):
                enter(b, u, v)
                if u.status and v.hp:
                    # 2375 says 附加并解除. Try each through ordinary immunity
                    # (glossary 592), then cleanse the original set even on failure.
                    ailments = u.status.copy()
                    passed = sum(_inflict(b, u, v, name, turns=stop-u.turn)
                                 for name, stop in ailments.items() if stop > u.turn)
                    cleared = b.cleanse(u, ailments)
                    _record(b, u, '禁换附加并解除异常', cleared, passed=passed, cleared=cleared)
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


def _sweep_use(c):
    # Later segments have their own Cast but share this paid skill use.
    return c.user_entry, c.id, c.user.uses[c.id]


def _spend_sweep(b, u):
    if not u.value('横扫千军') or not u.spend('横扫千军'):
        return False
    if not u.charges['横扫千军']:
        u.effects.pop('横扫千军')
    _record(b, u, '横扫千军耗次', remaining=u.charges['横扫千军'])
    return True


def pre_use(b, u, v, c):
    # Glossary 476. This is a paid use, before invalidation and accuracy.
    if (c.bonus or not u.hp or not v.hp or c.user is not u or c.target is not v
            or u.entries != c.user_entry or v.entries != c.target_entry):
        return
    if (u.soul == 1016 and v.hp < v.maxhp
            and (u.value('魔尊增伤') or (u.charges['符文替换'] and u.hp > v.hp))):
        rate = b.rng.randint(*MARKS[1016][2][2:4])
        loss = b.damage(u, v, (v.maxhp-v.hp)*rate//100, '百分比')
        _record(b, u, '用招时按对手已失体力附伤', loss, rate=rate, loss=loss)
    elif u.soul == 1959 and c.move.attack and u.value('伽玛体力差') > 0:
        gap = abs(u.hp-v.hp)
        loss = b.damage(u, v, gap*70//100, '真实')
        _record(b, u, '攻击使用时体力差真伤', loss, gap=gap, loss=loss)
    elif u.soul == 1241:
        # A counter can terminate the move before used(). The final paid
        # attack still owns the bonus even though its last charge is gone.
        u.temp.pop('横扫本招', None)
        if _spend_sweep(b, u):
            u.temp['横扫本招'] = _sweep_use(c)


def _settle_critical(b, u):
    # 2375. Only strike() spends 抵暴. The paired token lets a later
    # segment see that block even before the aggregate Cast reports crit.
    if u.charges['抵暴'] or not u.spend('伽玛抵暴'):
        return
    immunity = u.effects.get('免弱化')
    if immunity and not immunity.removable:
        del u.effects['免弱化']
    b.cleanse(u)
    applied = b.inflict(u, u, '超频', turns=3)
    _record(b, u, '抵暴解控并超频', overclock=applied)


def crit_blocked(b, u, v, c):
    # An unrelated 免暴 leaves the paired charge untouched.
    if u.soul == 1959:
        _settle_critical(b, u)


def _retention(b, u, v, kind, c):
    if u.out or (c and c.bonus) or (kind == '攻击' and c and not b._current_attack(c, v, u)):
        return
    if u.soul == 1016 and u.charges['符文替换'] and u.status and kind == '攻击':
        return '符文替换·异常时保命', MARKS[1016][2][0], None
    if u.soul == 1016 and kind == '攻击' and u.value('魔尊保命'):
        return '魔尊致死攻击留一', u.value('魔尊保命'), None
    if u.soul == 1959 and kind in ('攻击', '属性', '固定', '百分比', '真实'):
        if u.hp:
            _settle_critical(b, u)
        if '超频' in u.status:
            return '超频致死伤害留一', 1, set(u.status) - {'超频'}


def lethal_damage(b, u, v, kind, amount, c):
    # Glossaries 363, 366 and 435. Shields, conversion, sharing and other
    # guards have already settled. The shared resolver performs the HP write.
    if not amount >= u.hp > 0 or not (plan := _retention(b, u, v, kind, c)):
        return
    name, keep, remove = plan
    pending = max(0, u.hp-keep)
    cleared = b.cleanse(u, remove)
    _record(b, u, name, cleared=cleared, kind=kind, prevented=amount-pending)
    return pending


def survive_damage(b, u, v, kind, loss, c):
    # Compatibility for the earlier zero-HP callback. A retained unit is alive.
    if u.hp or loss <= 0 or not (plan := _retention(b, u, v, kind, c)):
        return
    name, keep, remove = plan
    b.set_hp(u, keep, '保命', reason=name)
    cleared = b.cleanse(u, remove)
    _record(b, u, name, cleared=cleared, kind=kind, loss=loss)


def damage_bonus(b, u, v, c):
    """Helper 174 asks once per segment. Only prepare writes an audit row."""
    if not b._current_attack(c, u, v):
        return
    if u.soul == 1016:
        if u.charges['符文替换']:
            return MARKS[1016][2][1]/100 if u.hp > v.hp else 0
        return u.value('魔尊增伤')/100
    if ((u.soul in (1120, 1620) and u.value('天循道先制'))
            or (u.soul in (1203, 1241) and u.value('横扫千军'))
            or (u.soul == 1241 and u.temp.get('横扫本招') == _sweep_use(c))):
        return MARKS[u.soul][2][5]/100


def prepare(b, c):
    u = c.user
    if u.soul not in MARKS or not b._current_attack(c, u, c.target):
        return
    if u.soul in (1155, 1971):
        u.give('无视强化', 1, removable=False)
        _record(b, u, '攻击忽略正防御等级')
    elif u.soul in (1203, 1241) and u.value('吕布必暴'):
        c.crit = True
    if rate := damage_bonus(b, u, c.target, c):
        _record(b, u, '攻击增伤', percent=round(rate*100))


def after_attack(b, c):
    u = c.user
    if (u.soul in (1203, 1241) and u.value('吕布回血') and c.damage > 0
            and b._current_attack(c, u, c.target)):
        gained = b.heal(u, c.damage*u.value('吕布回血')//100, skill=False)
        _record(b, u, '按攻击伤害回血', gained, recovered=gained)


def _extra_reduction(v, amount, c, rate):
    # Glossary 332. This is a separate factor, with the same ceiling and
    # penetration rules as the other independent attack reductions.
    ignore = c.ignore_reduction if c else 0
    if v.temp['减伤上限']:
        rate = min(rate, 30)
    return int(amount*(100-rate*(1-ignore))//100)


def _bypasses_cap(b, v, c, *, uncapped_since=11):
    """Match the ordinary attack caps. 2265 grants penetration at three souls."""
    from . import passives, registry
    return (v.value('穿限') or passives.ignores_caps(c)
            or (b.rules_version >= uncapped_since and getattr(c, 'uncapped', False))
            or (b.rules_version >= 14 and getattr(c, 'ice_pierce', False))
            or registry.trial_attack_has(c, 697, rules_version=b.rules_version))


def _gain_soul(b, u):
    # Glossary 471. Only the counter persists across entries.
    if u.memory['寂杀之魄'] < 3:
        u.memory['寂杀之魄'] += 1
        _record(b, u, '受到真实伤害获得寂杀之魄', layers=u.memory['寂杀之魄'])


def _decay(b, u, v):
    # Glossary 472. A benched owner's retained souls are not in front.
    party = b.party[v.side]
    layers = min(3, u.memory['寂杀之魄']) if u.hp and u is b.enemy(v) else 0
    step = 200 - 50*layers
    remaining = max(0, party.pop('肃霜之禁') - step)
    if remaining:
        party['肃霜之禁'] = remaining
    _record(b, u, '肃霜之禁衰减', remaining=remaining)


def _sanction_owner(b, src):
    if b.rules_version < 5 or not b.experimental or not b.party[src.side].get('肃霜之禁'):
        return
    from .soul_group_b_roster import members
    from .soul_group_b_special import _owner
    foe = b.enemy(src)
    if _owner(foe, 1971):
        return foe
    return next((p for p in members(b, foe.side) if _owner(p, 1971)), None)


def team_cap(b, src, dst, kind, amount, c):
    """After incoming_damage. A native 1971 target already capped in _chill."""
    if (kind not in ('攻击', '属性') or amount <= 0 or not src.hp or not dst.hp
            or src is not b.front(src.side) or dst is not b.enemy(src)
            or src.memory['消逝'] or dst.memory['消逝']
            or (c and not b._current_attack(c, src, dst))):
        return amount
    owner = _sanction_owner(b, src)
    cap = b.party[src.side].get('肃霜之禁', 0)
    if (not owner or owner is dst or amount <= cap
            or (kind == '攻击' and _bypasses_cap(b, src, c))):
        return amount
    _decay(b, owner, src)
    return cap


def _depart(b, old, reason):
    # reset_field keeps temp until the next turn, including both switch hooks.
    if (reason != ('主动' if old.hp else '阵亡') or old.temp.get('肃霜离场') == old.entries
            or not (owner := _sanction_owner(b, old))):
        return
    old.temp['肃霜离场'] = old.entries
    if reason == '阵亡':
        b.party[old.side].pop('肃霜之禁')
        _record(b, owner, '对手阵亡解除肃霜之禁')
    else:
        _decay(b, owner, old)


def team_leave(b, u, reason):
    """Notify before resetting the departing front, including standard units."""
    if u is b.front(u.side):
        _depart(b, u, reason)


def enemy_entry(b, u, v):
    # Fallback for an engine that only notifies the active soul on arrival.
    slot = b.previous[v.side]
    if u.soul != 1971 or slot is None or u is not b.enemy(v) or v is not b.front(v.side):
        return
    old = b.teams[v.side][slot]
    if not old.hp and not old.temp['主动退场']:
        _depart(b, old, '阵亡')
    elif v.temp['已切换']:
        _depart(b, old, '主动')


def leave(b, u, v, reason):
    # Only the deferred retaliation belongs to the outgoing 1971 itself.
    if u.soul == 1971:
        u.temp.pop('寂杀待结算', None)


def _chill(b, u, v, kind, amount, c):
    # The engine distinguishes skill damage (attack or elemental) from
    # additional fixed/percentage damage. Attack penetration only affects red.
    rate = MARKS[1971][2][0]
    adjusted = (_extra_reduction(v, amount, c, rate) if kind == '攻击'
                else amount*(100-rate)//100)
    saved = amount-adjusted
    _record(b, u, '寂杀额外减伤', saved, kind=kind, prevented=saved)
    if 0 < saved < 200:
        # Keep a packet per segment. Immutable values also survive snapshot.fork
        # without a preview adding packets to the real battle.
        u.temp['寂杀待结算'] = u.temp.get('寂杀待结算', ()) + (saved,)
    elif saved > 200 and u.memory['寂杀之魄'] and v.hp:
        applied = _inflict(b, u, v, '冻伤', turns=3)
        _record(b, u, '有魄减伤超过 200 时冻伤', applied)
    cap = b.party[v.side].get('肃霜之禁')
    candidate = (kind=='属性' and c and c.id==29371 and c.user is v and c.target is u
                 and c.id in getattr(b,'review_terms',()))
    if not candidate and cap and adjusted > cap and (kind == '属性' or not _bypasses_cap(b, v, c)):
        adjusted = cap
        _decay(b, u, v)
    return adjusted


def incoming_damage(b, u, v, kind, amount, c):
    if (u.soul not in (1155, 1971, 1959) or amount <= 0 or not u.hp
            or u is not b.front(u.side) or v is not b.enemy(u)):
        return
    if c and (c.bonus or c.user is not v or c.target is not u
              or c.user_entry != v.entries or c.target_entry != u.entries):
        return
    if kind == '真实' and u.soul == 1971:
        _gain_soul(b, u)
        return
    if kind == '攻击' and c and not b._current_attack(c, v, u):
        return
    if u.soul == 1959:
        _settle_critical(b, u)
        return
    if u.soul == 1971 and kind in ('攻击', '属性'):
        return _chill(b, u, v, kind, amount, c)
    if kind != '攻击':
        return
    a = MARKS[1155][2]
    adjusted = amount
    if amount*a[0] > u.maxhp:
        adjusted = _extra_reduction(v, amount, c, a[1])
        _record(b, u, '超过半血额外减伤', amount-adjusted, prevented=amount-adjusted)
    if u.charges['下次冰封限伤'] and not _bypasses_cap(b, v, c):
        u.spend('下次冰封限伤')
        adjusted = min(adjusted, a[6])
        _record(b, u, '消耗冰封限伤', adjusted=adjusted)
    # The same Cast reaches the post-shield callback for this segment.
    # A large hit reduced below half must never trigger both branches.
    if c:
        c._ice_low_hit = amount*a[2] < u.maxhp
    return adjusted


def pending_damage(b, u, v, kind, amount, c):
    """1155. Only the portion left after conversion and shields can respond."""
    if (u.soul != 1155 or kind != '攻击' or not c or not c.__dict__.pop('_ice_low_hit', False)
            or amount <= 0 or not u.hp or not v.hp or not b._current_attack(c, v, u)):
        return
    # 附加 is distinct from 反弹 (409). Allow 弹粉 to return this packet once.
    loss = b.damage(u, v, amount*MARKS[1155][2][3]//100, '百分比')
    _record(b, u, '低于半血附加百分比伤害', loss, loss=loss, pending=amount)
    if not u.hp or not b._current_attack(c, v, u):
        return 0  # Reflection killed the recipient, or this entry is gone.


def used(b, c):
    u, v = c.user, c.target
    if u.soul not in MARKS or c.bonus or c.user_entry != u.entries:
        return
    if u.soul == 1241 and u.temp.pop('横扫本招', None) != _sweep_use(c):
        _spend_sweep(b, u)  # Older rule-5 resolver without the use event.
    if not c.move.attack or not v.hp or v is not b.enemy(u) or v.entries != c.target_entry:
        return
    # 1959 says 攻击使用后. The remaining branches require a landed attack,
    # including one with zero direct damage (glossaries 431, 432, 598).
    # A muted skill can still reach strike(), even against a full shield.
    # Distinguish that case from suppression of the attack itself (glossary 18).
    suppressed = c.hit_muted and not (c.bypass or c.raw or c.damage)
    if u.soul != 1959 and (c.invalid or c.missed or suppressed):
        return
    a = MARKS[u.soul][2]
    if u.soul in (1120, 1620) and u.value('天循道吸取'):
        loss = b.drain(u, v, v.maxhp//a[0], skill=False)
        _record(b, u, '攻击命中吸取', loss, loss=loss)
    elif u.soul in (1155, 1971) and v.up:
        applied = _inflict(b, u, v, '冰封')
        _record(b, u, '对手强化时冰封', applied)
        if u.soul == 1155 and not applied:
            u.charges['下次冰封限伤'] = a[5]
            _record(b, u, '冰封失败获得下次限伤', cap=a[6])
        elif u.soul == 1971 and (not applied or u.value('回合初无魄')):
            b.party[v.side]['肃霜之禁'] = 200
            _record(b, u, '附加肃霜之禁', cap=200)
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


def _same_foe_use(b, u, c):
    return (u.hp and u is b.front(u.side) and c.target is u and u.entries == c.target_entry
            and c.user is b.enemy(u) and c.user.entries == c.user_entry)


def opponent_used(b, u, c):
    v = c.user
    if c.bonus or not c.move.attack or not _same_foe_use(b, u, c):
        return
    if u.soul == 1959:
        # A critical on a later segment consumes 抵暴 but the outer Cast only
        # inherits crit. A block by another effect leaves the charge intact.
        if c.crit:
            _settle_critical(b, u)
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
    elif damage > threshold and v.hp:
        purged = u.soul == 1620 and b.purge(v)
        if not v.hp or not _same_foe_use(b, u, c):
            _record(b, u, '反伤前消回合', purged)
            return
        loss = b.damage(u, v, damage*ratio//100, '百分比', reflected=True)
        # The attacker has used its action, though acted is only set on return.
        tired = bool(v.hp and _same_foe_use(b, u, c)
                     and _inflict(b, u, v, '疲惫', chance/100, later=True))
        _record(b, u, '反伤与疲惫', purged or loss or tired, purged=purged, loss=loss, tired=tired)


def finish(b, u, v):
    if u.soul == 1016 and (u.value('魔尊回复') or (u.charges['符文替换'] and u.hp < v.hp)):
        amount = b.rng.randint(*MARKS[1016][2][5:7])
        gained = b.heal(u, amount, skill=False)
        _record(b, u, '魔尊战阶末回复', gained, amount=amount, recovered=gained)
    elif u.soul == 1971:
        for saved in u.temp.pop('寂杀待结算', ()):
            if not u.hp:
                break
            loss = b.damage(u, v, saved, '真实') if v.hp else 0
            before = u.memory['寂杀之魄']
            own = b.damage(u, u, saved, '真实')
            # Older trial dispatchers filter true damage. Credit this known
            # positive loss only if this exact packet did not already grant it.
            if own and u.memory['寂杀之魄'] == before:
                _gain_soul(b, u)
            _record(b, u, '寂杀战阶末双方真伤', loss or own, loss=loss, own=own)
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
