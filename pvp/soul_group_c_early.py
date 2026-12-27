"""Rule 5 trial callbacks for six species. The caller verifies owner, EID and args."""
from .catalog import STAGES
from .state import ATTACHED, CONTROL
from .soul_group_c_common import active, attack_bonus, current_cast, members, recorder


# SeerAPI 4c7b35c4. Keep the full arrays, including opaque flags. In particular
# 101 in mark 2080 is not a probability and [1, 0] carries no damage thresholds.
_LIGHT = ('群辉加护对回合效果闪避，被命中后每个异类技能回血120，攻击命中记录承伤并令对手下回合失先、禁换，'
          '群芳按队友首次出战计层，被击败时按层回气')
_FLOWERS = '仅附伤致死或当招复活时的群辉结算与群芳后继附伤'
MARKS = {
    1588: (4364, 1950, (100, 120, 1), _LIGHT, _FLOWERS),
    2080: (4364, 1950, (101, 120, 1),
           _LIGHT + '，群辉闪避按次数吸取，双方用招后各受1固伤，对手未减血时叠加攻伤',
           _FLOWERS + '、其他来源的闪避计次与固伤、百分比增伤'),
    1601: (4377, 1964, (),
           '奇数回合登场开泳馆必中、战阶末回血300，偶数开舞台攻伤额外提升130%、战阶末回气1，均5回合',
           '其他场地互斥与技能换场联动'),
    1638: (4421, 2020, (2, 30, 4, 2, 1, 1),
           '登场首回合免异常并令对手攻击命中效果失效，回合初依状态先制+2，命中降能并强化或战阶末补偿，龙胆免异常、弱化真伤与异常吸取',
           '满龙胆免耗 PP'),
    2085: (4444, 2507, (1, 0),
           '登场转化有效附属异常为4回合诅咒，对诅咒目标穿减、回合结束后阻遗愿，按双方攻伤及登场第五PP为4对0触发魑、魅、魉',
           '其他第五PP组合、魍、其他致死时点、非攻击伤害穿减及换对手判定'),
    1678: (4468, 2057, (11, 37, 221, 1, 221, 1),
           '首次登场臣服，永昌玺登场加2、战阶末增减、击败归零，按方数增伤、附伤、回血、回气、4方免控制、禁换及君临必暴、默认配招必中、真伤与到期代价',
           '常驻免臣服、上回合主动切换加玺、同名免控区间重叠、5方限先、携带非必中属性技时的君临必中与专属技能联动'),
    1716: (4502, 2106, (3, 1),
           '每次登场首回合攻击无视对手双防强化，被击败时反转对手强化',
           '其他强化交互、对手先制上限'),
}


_record = recorder(MARKS)


def _grant(u, key, turns, *, later=False, removable=False):
    # The engine stores one timer per label. Preserve the existing timer's
    # purge flag when merging, otherwise give() would drop its entire interval.
    old = u.effects.get(key)
    if old and old.stop > u.turn:
        removable = old.removable
    u.give(key, turns, later=later, removable=removable)


def _fifth_pp(u):
    return next((u.pp[mid] for mid, move in u.skills.items() if move.fifth), None)


def _ghost(b, u, name):
    # 510, 511, 513. 魅 uses the existing damage guard interpretation.
    key = {'魑': '鬼祰·魑', '魅': '免攻击', '魉': '穿限'}[name]
    _grant(u, key, 2)
    _record(b, u, '鬼祰·' + name)


def enter(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.soul in (1588, 2080):
        # Glossaries 498/499 and both descriptions agree. The formatted
        # description of 1588 alone swaps the two names.
        u.charges['群辉加护'] = 1
        u.charges['群芳加护'] = sum(p is not u and p.entries > 0 for p in members(b, u.side))
        if u.soul == 2080:
            attack_bonus(u, 0)
        _record(b, u, f'群辉加护，群芳加护 {u.charges["群芳加护"]} 层')
    elif u.soul == 1601:
        # These fields end with the holder's stay. Between-turn replacements
        # already have the incoming turn on the unit, ahead of b.turn.
        if u.value('灵籁泳馆') or u.value('星璨舞台'):
            return
        field = '灵籁泳馆' if u.turn % 2 else '星璨舞台'
        u.give(field, 5, removable=False)
        if field == '灵籁泳馆':
            u.give('必中', 5, removable=False)
        _record(b, u, field + ' 5 回合')
    elif u.soul == 1638:
        # Glossary 177. No bench callback: account for completed turns away
        # when this owner returns, once, before the next stack can be earned.
        if u.memory['龙胆']:
            away = max(0, u.turn - 1 - u.memory['龙胆结算回合'])
            u.memory['龙胆'] = max(0, u.memory['龙胆'] - away)
            u.memory['龙胆结算回合'] = u.turn - 1
        u.give('固有免控', 1, removable=False)
        u.give('龙胆压制', 1, removable=False)
        _record(b, u, '登场免异常、压制攻击命中效果')
    elif u.soul == 2085 and v.hp:
        # Conversion does not run the inflict / reflection pipeline (310).
        if v.status:
            b.convert_status(v, '诅咒', ATTACHED, turns=4)
        elif _fifth_pp(u) == 4 and _fifth_pp(v) == 0:
            # 516 names four distinct ghosts. With no loss, ordering cannot
            # affect the result. Do not infer a PP value for a missing fifth.
            for name in ('魑', '魅', '魉'):
                _ghost(b, u, name)
        if '诅咒' in v.status:
            u.charges['鬼帝穿减目标'] = v.slot + 1
            _record(b, u, '对诅咒目标无视攻击减伤')
    elif u.soul == 1678:
        attack_bonus(u, 0)
        u.charges['永昌玺'] = 2
        _record(b, u, '获得 2 方永昌玺')
        if u.entries == 1 and v.hp and v.soul != 1678:
            b.inflict(u, v, '臣服')
    elif u.soul == 1716:
        u.give('无视强化', 1, removable=False)
        u.give('迹限先', 1, MARKS[1716][2][0], removable=False)
        _record(b, u, '登场首回合无视双防强化')


def start(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.soul == 1638:
        if u.up or u.down or u.status:
            u.give('龙胆先制', 1, MARKS[1638][2][0], removable=False)
        if u.memory['龙胆'] >= 7:
            u.give('固有免控', 1, removable=False)
    elif u.soul == 2080:
        attack_bonus(u, 20 * u.charges['群芳攻伤'])
    elif u.soul == 1678:
        n = u.charges['永昌玺']
        u.give('回合初永昌玺', 1, n, removable=False)
        attack_bonus(u, MARKS[1678][2][0] * n)
        if n >= 4:
            # One timer per name. Do not retime a pending skill grant or
            # change a longer independent interval's purge behavior.
            old = u.effects.get('免控制类异常')
            if old is None or old.stop <= u.turn:
                u.give('免控制类异常', 1, removable=False)
        if n >= 6:
            if v.hp:
                _grant(v, '禁换', 1, later=True)
            if not u.charges['已君临']:
                u.charges['已君临'] = 1
                u.give('君临天下', 6, removable=False)
                # Each segment gets a fresh Cast. A flag on the first Cast
                # alone leaves subsequent hits (36387, EID 31) rolling crits.
                _grant(u, '必暴', 6)
                # 188 grants sure hit to attacks alone. The shared flag is
                # safe when every equipped status move is already sure hit.
                if all(m.attack or m.sure for m in u.skills.values()):
                    _grant(u, '必中', 6)
                _record(b, u, '开启君临天下 6 回合')


def priority_bonus(b, u, mid):
    if u.soul == 1638 and active(b, u, MARKS) and mid in u.skills:
        return u.value('龙胆先制')
    return 0


def blocks_status(b, u, v, status):
    """Pure pre-infliction query. A post-immunity notification cannot block status."""
    return (u.soul == 1678 and active(b, u, MARKS) and v is b.enemy(u)
            and (status == '臣服' or (status in CONTROL and u.value('回合初永昌玺') >= 4)))


def opponent_use(b, u, v, c):
    if (not active(b, u, MARKS) or not v.hp or c.user is not v or c.target is not u
            or not current_cast(b, c) or c.invalid):
        return
    if u.soul == 1638 and c.move.attack and u.value('龙胆压制'):
        # The resolver consumes one charge for this attack before accuracy,
        # including blocked attacks. Don't stack on a pre-existing charge.
        v.charges['命中失效'] = max(1, v.charges['命中失效'])
    elif u.soul in (1588, 2080) and u.charges['群辉加护']:
        # opponent_used is skipped at zero HP. Keep an integer snapshot,
        # never a reference to the cast or a replacement unit.
        if c.move.attack:
            u.temp['群辉待验'] = (u.entries, v.slot, v.entries, u.temp['技能承伤'])
        # 313 / 419. Let the shared resolver check sure hits and invalidation.
        # Include status moves, exclude timers that have not started yet.
        if any(e.removable and e.start <= v.turn < e.stop for e in v.effects.values()):
            u.temp.setdefault('群辉原闪避', u.temp['闪避'])
            u.temp['闪避'] = 1


def _restore_dodge(u):
    old = u.temp.pop('群辉原闪避', None)
    if old is not None:
        u.temp['闪避'] = old
        return True
    return False


def _front(b, u, v):
    # Death and departure may receive the last body at zero HP.
    return (b.rules_version == 5 and b.experimental and u.trial_only and u.soul in MARKS
            and (u.uid, u.soul_eid) == MARKS[u.soul][:2] and b.front(u.side) is u
            and v is b.enemy(u) and not u.memory['消逝'])


def leave(b, u, v, reason):
    # Expulsion can bypass opponent_used. temp survives a same-turn re-entry.
    if u.soul in (1588, 2080) and _front(b, u, v):
        u.temp.pop('群辉待验', None)
        _restore_dodge(u)


def _spend_light(b, u, v):
    # Glossary 498 uses the team's turn record, not just the last segment.
    if not u.spend('群辉加护'):
        return
    b.party[u.side]['群辉伤害'] = u.temp['技能承伤']
    if v.hp:
        _grant(v, '失先', 1, later=True)
        _grant(v, '禁换', 1, later=True, removable=True)
    _record(b, u, f'消耗群辉加护，记录技能承伤 {u.temp["技能承伤"]}')


def opponent_action_end(b, u, v):
    if u.soul not in (1588, 2080) or not _front(b, u, v):
        return
    snapshot = u.temp.pop('群辉待验', None)
    if (not u.hp and not u.out and not u.temp['主动退场'] and snapshot
            and snapshot[:3] == (u.entries, v.slot, v.entries)
            and u.temp['技能承伤'] > snapshot[3]):
        _spend_light(b, u, v)


def defeated(b, u, v):
    # The ordinary active() check requires positive HP. Here the engine has
    # retired the last body but has not yet selected a successor (326).
    if (u.soul not in (1588, 2080, 1716) or not _front(b, u, v)
            or u.hp or not u.out or u.reserve or u.temp['不触发遗愿'] or u.temp['主动退场']):
        return
    if u.soul == 1716:
        if v.hp and b.reverse_up(v):
            _record(b, u, '被击败反转强化')
    elif stacks := u.charges.pop('群芳加护', 0):
        for ally in members(b, u.side):
            if ally is not u and ally.hp:
                b.pp(ally, stacks)
        _record(b, u, f'消耗群芳加护 {stacks} 层为场下精灵回气')


def prepare(b, c):
    u, v = c.user, c.target
    if (not active(b, u, MARKS) or not v.hp or not c.move.attack or not current_cast(b, c)
            or c.invalid or c.missed):
        return
    if u.soul == 1601 and u.value('星璨舞台'):
        c.multiplier *= 2.3  # formatted soulmark 1601, glossary 325
        _record(b, u, '星璨舞台攻伤额外提升 130%')
    elif u.soul == 2085:
        if u.charges['鬼帝穿减目标'] == v.slot + 1:
            c.ignore_reduction = 1
        if u.value('鬼祰·魑'):
            c.multiplier *= 2


def _flowers(b, u, v):
    limit = u.charges['群芳加护']
    if not limit or not u.hp or not v.hp:
        return
    before = v.hp
    b.damage(u, u, 1, '固定', reason='群芳加护')
    b.damage(u, v, 1, '固定', reason='群芳加护')
    if v.hp >= before and u.hp and u.charges['群芳攻伤'] < limit:
        u.charges['群芳攻伤'] += 1
        attack_bonus(u, 20 * u.charges['群芳攻伤'])
        _record(b, u, '群芳加护攻击伤害提升 20%')


def _dragon(b, u, v):
    _, amount, divisor, *_ = MARKS[1638][2]
    keys = STAGES if u.value('龙胆六项') else b.rng.sample(STAGES, 3)
    before = v.stages.copy()
    b.change(v, -1, keys)
    lost = [key for key in keys if v.stages[key] < before[key]]
    if lost:
        b.change(u, 1, lost)
    else:
        u.give('龙胆补偿', 1, removable=False)
    # “然后” is independent of the previous success, glossary 367.
    if u.up and u.memory['龙胆'] < 7:
        u.memory['龙胆'] += 1
        u.give('获得龙胆', 1, removable=False)
        if u.memory['龙胆'] == 7:
            u.give('固有免控', 1, removable=False)
        _record(b, u, f'龙胆 {u.memory["龙胆"]} 枚')
    if u.down:
        u.give('龙胆六项', 1, later=True, removable=False)
        b.damage(u, v, amount * u.down, '真实', reason='能力下降')
    if u.status and v.hp:
        b.drain(u, v, v.maxhp // divisor, skill=False)


def used(b, c):
    u, v = c.user, c.target
    if not active(b, u, MARKS) or not current_cast(b, c):
        return
    if u.soul == 2080:
        _flowers(b, u, v)
    elif u.soul == 1638 and v.hp and not (c.invalid or c.missed):
        _dragon(b, u, v)
    elif u.soul == 2085 and c.move.attack and c.damage > 200:
        _ghost(b, u, '魉')
    elif u.soul == 1678 and c.move.attack and v.hp:
        _, fixed, _, _, true, _ = MARKS[1678][2]
        n = u.value('回合初永昌玺')
        if n >= 2:
            b.damage(u, v, n * fixed, '固定', reason='永昌玺')
        if v.hp and u.value('君临天下'):
            b.damage(u, v, true, '真实', reason='君临天下')


def opponent_used(b, u, c):
    v = c.user
    if (not active(b, u, MARKS) or u is not c.target or u.entries != c.target_entry
            or c.bonus):
        return
    # A cast can displace its own user. Restore the target even in that case.
    guarded = u.soul in (1588, 2080) and _restore_dodge(u)
    if u.soul in (1588, 2080):
        u.temp.pop('群辉待验', None)
    if not current_cast(b, c):
        return
    if u.soul in (1588, 2080):
        if (u.soul == 2080 and u.charges['群辉加护'] and c.missed and not c.invalid):
            # Only guaranteed dodges have a known source. Later ordinary misses
            # benefit from the existing count without incrementing it.
            if guarded:
                u.charges['群辉闪避'] += 1
            if v.hp and (n := u.charges['群辉闪避']):
                b.drain(u, v, MARKS[2080][2][1] * n, '固定', skill=False)
                _record(b, u, f'群辉闪避累计 {n} 次吸取')
        if u.charges['群辉加护'] and not (c.invalid or c.missed):
            kind = c.move.attack, c.move.special
            count = sum((m.attack, m.special) != kind for m in v.skills.values())
            b.heal(u, count * MARKS[u.soul][2][1], skill=False)
            if c.move.attack:
                _spend_light(b, u, v)
        if u.soul == 2080:
            _flowers(b, u, v)
    elif u.soul == 2085 and c.move.attack:
        # 598. 201..299 earns both effects, and a missed attack deals zero.
        if c.damage < 300:
            _ghost(b, u, '魑')
        if c.damage > 200:
            _ghost(b, u, '魅')


def finish(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.soul == 1601:
        if u.value('灵籁泳馆'):
            b.heal(u, 300, skill=False)
        elif u.value('星璨舞台'):
            b.pp(u, 1)
    elif u.soul == 1638 and u.value('龙胆补偿'):
        for key, stage in tuple(u.stages.items()):
            if stage < 0:
                b.change(u, -2 * stage, (key,))
    elif u.soul == 1678:
        delta = -1 if v.temp['使用技能'] else 1
        n = max(0, min(6, u.charges['永昌玺'] + delta))
        u.charges['永昌玺'] = n
        _record(b, u, f'永昌玺 {n} 方')
        # Check the opening count even when the current count just changed.
        if u.value('回合初永昌玺') >= 3:
            heal, pp = MARKS[1678][2][2:4]
            b.heal(u, heal, skill=False)
            b.pp(u, pp, [mid for mid in u.pp if not u.pp[mid]])


def turn_end(b, u, v):
    if u.soul == 1638 and active(b, u, MARKS) and u.memory['龙胆']:
        u.memory['龙胆结算回合'] = u.turn
        if u.value('获得龙胆'):
            u.give('固有免控', 2, later=True, removable=False)


def after_turn(b, u, v):
    if not active(b, u, MARKS) or v is not b.enemy(u):
        return
    # 329 precedes 326. Setting this flag during the cast would also
    # suppress a surviving target's 堕世 revival before the defeat window.
    if (u.soul == 2085 and u.charges['鬼帝穿减目标'] == v.slot + 1 and not v.hp
            and not v.out and not v.reserve and not v.temp['主动退场']
            and not v.memory['消逝'] and not v.temp['不触发遗愿']):
        v.temp['不触发遗愿'] = 1
        _record(b, u, '诅咒目标无法触发被击败效果')
    elif (u.soul == 1678 and u.value('君临天下')
            and u.effects['君临天下'].stop == u.turn + 1):
        b.pp(u, -99)
        b.set_hp(u, 1, '减少', reason='君临天下结束')
        _grant(u, '禁换', 1, later=True)
        _record(b, u, '君临天下结束')


def verdict(b, c, ko):
    u = c.user
    if u.soul == 1678 and ko and active(b, u, MARKS) and not c.target.hp and current_cast(b, c):
        u.charges['永昌玺'] = 0
        _record(b, u, '击败对手清空永昌玺')
