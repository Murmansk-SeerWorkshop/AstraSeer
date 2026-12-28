"""Trial owners 4258–4344. Timings and constants from SeerAPI 4c7b35c4."""
from .catalog import STAGES
from .state import control_names


# [1, 0] is opaque. Do not interpret either position as a chance or duration.
MARKS = {
    2139: (4258, 2545, (1, 0),
           '开局召唤执行者加五项能力、攻击必中，部分免伤复制和源式阵列。崩坏按红伤40%附真伤双倍回并分档封招，光垒回气或降先制',
           '全队开局与混合配招必中需接线，其他免伤来源、阵列冷却及多段残血基数待核'),
    1499: (4275, 1861, (1, 0),
           '恒随机强化和盾罩或清一格PP并禁疗，界随机弱化或回复与先制，对手主动切入时补恒且界两项同发',
           '恒与界的随机分布、双换和多次清PP顺序待核'),
    1509: (4288, 1874, (2, 1),
           '在场庇护的解控记录与回血、降先制与护罩、禁换与护盾，首回合开庇护失先及限定回气，离场计时',
           '解放技能附效、离场继承时长及首回合回气条件待核'),
    1555: (4329, 1913, (50, 1, 3, 1),
           '首回合对方强化时减伤封属，能力差达标开启结界必中回气，按战阶末体力升平降获得必暴、攻击先制或回复',
           '能力差与发动时点、非必中属性配招及无回合初快照时的比较'),
    1735: (4329, 2126, (1, 0),
           '首回合对方强化时减三类伤害封属，能力差达标解异常开幕必中回气。体力上升则攻击必暴弱化或属性技沉默，否则回复附伤与先制',
           '能力差与发动时点、非必中属性配招、命中前弱化时点及无回合初快照时的比较'),
    1569: (4344, 1928, (1, 1, 50, 50, 150, 5),
           '回合开始时随机2项能力+1，体力低于对方时改为3项，被击败后给当前对手附加鬼火缠绕',
           '鬼火伤害时点、攻击取值及同归时的双体接替顺序待核'),
}


def _record(b, u, label, **details):
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul, eid=u.soul_eid,
                      args=list(MARKS[u.soul][2]), **details)


def _seal(v, key, turns, *, later=False):
    # A soul seal cannot truncate a previously applied seal. Preserve an
    # overlapping skill marker's purge semantics if both use the same key.
    old = v.effects.get(key)
    if old and old.stop >= v.turn + int(later):
        old.start = min(old.start, v.turn + int(later))
        old.stop = max(old.stop, v.turn + int(later) + turns)
    else:
        v.give(key, turns, later=later, removable=False)


def _sure_attacks(u, turns, *, later=False):
    # The shared flag also makes status moves sure hit. Only use it where
    # that cannot change a status move, including on a custom loadout.
    if all(m.attack or m.sure for m in u.skills.values()):
        _seal(u, '必中', turns, later=later)


def _executors(b, u, count):
    # 556 changes the owner's panel by the difference in executor count.
    old = u.memory['执行者']
    if old == count:
        return
    for key in ('atk', 'def', 'spa', 'spd', 'spe'):
        u.base[key] += (count-old)*8
    if b.rules_version >= 9:
        b.adjust_hp_stat(u, (count-old)*8, '执行者', raise_current='执行者' not in u.memory)
    u.memory['执行者'] = count
    _record(b, u, '执行者', previous=old, count=count)


def initialize(b, u, v):
    # The opening event includes reserves. Entry is a compatibility fallback
    # only. Re-entering or transferring the drones never summons a second set.
    if u.soul == 2139 and '执行者' not in u.memory:
        _executors(b, u, 5)


def sure_attack(u):
    return bool((u.soul == 2139 and u.memory['执行者'])
                or (u.soul == 1555 and u.value('倪克斯结界'))
                or (u.soul == 1735 and u.value('谧夜之幕')))


def _copyable(b, v):
    # Only copy unambiguous soul-derived immunity. Equipment, active skill
    # buffs, resistance and the rival's copied timers are not soul sources.
    if not v.hp or v.memory['消逝'] or v is not b.front(v.side):
        return ()
    identity = v.uid, v.soul, v.soul_eid
    if identity in ((3291, 622, 903), (3550, 849, 1128)):
        return ('固定', '百分比')
    # Glossaries 232/233. Read the actual form, not an overlapping timed
    # immunity, and never transfer the accompanying status protection.
    if identity == (4554, 1764, 2148):
        return {0: ('固定',), 1: ('百分比',)}.get(v.memory['形态'], ())
    # 2149 and 1165 protect against critical damage alone. Neither grants
    # 抵暴 (which cancels a hit) or immunity to every attack.
    if identity == (4950, 2149, 2552) and v.reserve:
        return ('暴伤',)
    if (identity == (3896, 1165, 1487) and v.entries <= 2 and v.value('免暴伤')
            and not v.effects['免暴伤'].removable):
        return ('暴伤',)
    if identity == (4000, 2098, 2513):
        team = b.teams[v.side]
        return tuple(kind for slot, kind in ((0, '百分比'), (-1, '固定'))
                     if v.memory['薇尔诗免'+kind] or (team[slot].out and not team[slot].memory['消逝']))
    return ()


def _copy_immunity(b, u, v):
    if u.memory['执行者'] <= 1 or u.temp['场上执行者已领']:
        return
    if kinds := _copyable(b, v):
        for kind in kinds:
            _seal(u, '免'+kind, 1)
        u.temp['执行者免伤'] = u.entries
        u.temp['场上执行者已领'] = 1
        _record(b, u, '执行者复制免伤', kinds=list(kinds))


def _end_copy(b, u):
    if u.temp.pop('执行者免伤', None) == u.entries and u.memory['执行者'] > 1:
        _executors(b, u, u.memory['执行者']-1)


def _array(b, u):
    # Glossary 559. Switching cannot hide an earlier cast by the same side.
    if (u.memory['执行者'] >= 5 or u.memory['源式阵列截止'] >= b.turn
            or all(any(p.temp['使用技能'] for p in team) for team in b.teams)):
        return
    _executors(b, u, u.memory['执行者']+1)
    cooldown = min(4, 1+u.memory['源式阵列冷却'])
    u.memory['源式阵列冷却'] = cooldown
    u.memory['源式阵列截止'] = b.turn + cooldown
    _record(b, u, '源式阵列', cooldown=cooldown)


def _collapse(b, c):
    # Glossaries 432, 557 and 598. An invalidated or missed attack was still
    # used, but deals zero attack damage. Other damage is not part of c.damage.
    u, v = c.user, c.target
    if (getattr(c, '_source_collapse', False) or not v.hp or v.memory['消逝']
            or v is not b.enemy(u) or v.entries != c.target_entry):
        return
    c._source_collapse = True
    damage = 0 if c.invalid or c.missed else c.damage
    amount = damage * 40 // 100
    if amount:
        paid = b.damage(u, v, amount, '真实', reason='源式崩坏')
        if u.hp and not u.memory['消逝'] and u is b.front(u.side) and u.entries == c.user_entry:
            b.heal(u, paid * 2, skill=False)
    key = '封攻' if damage > 300 else '封属'
    current = v.hp and not v.memory['消逝'] and v is b.enemy(u) and v.entries == c.target_entry
    if current:
        _seal(v, key, 2)
    _record(b, u, '源式崩坏', attack_damage=damage, seal=key if current else None)


def opponent_used(b, u, c):
    if u.soul != 2139 or not c.move.attack or getattr(c, '_source_barrier', False):
        return
    c._source_barrier = True
    if not c.invalid and not c.missed and c.damage > 300:
        if c.user.hp:
            c.user.give('降先制', 1, later=True, removable=False)
            _record(b, u, '源式光垒 · 对手下回合先制-1')
    else:
        # Do not pay another entry's delayed PP if a forced switch intervenes.
        u.temp['源式光垒'] = u.entries


def after_turn(b, u, v):
    if u.soul != 2139:
        return
    _end_copy(b, u)
    if u.temp.pop('源式光垒', None) == u.entries:
        for mid, move in u.skills.items():
            b.pp(u, move.pp * 40 // 100, [mid])
        _record(b, u, '源式光垒 · 恢复各技能上限40%的PP')
    if u.memory['执行者']:
        _array(b, u)


def _constant(b, u, v, *, switch=False):
    # Glossary 145. A fresh 200-point protection must not shrink a larger one.
    u.temp['命运之轮·恒'] = u.entries
    first = not u.temp['命运之轮·已强化'] if switch else b.rng.randrange(2) == 0
    if first:
        u.temp['命运之轮·已强化'] = 1
        b.change(u, 1)
        u.shield, u.cover = max(u.shield, 200), max(u.cover, 200)
        _record(b, u, '命运之轮·恒 · 强化与盾罩')
    if (switch or not first) and v.hp:
        slot = b.rng.choice(list(v.pp))
        b.pp(v, -99, [slot])
        _seal(v, '禁疗', 1)
        _record(b, u, '命运之轮·恒 · 清PP与技能禁疗', move=slot)


def enemy_entry(b, u, v):
    # Only a wheel which already ran at turn start can complete its result.
    # A debuff applied to the outgoing front is not a debuff on its replacement.
    entry = v.slot, v.entries
    if (u.soul == 1499 and v.hp and v.temp['已切换'] and u.temp.get('命运之轮·补恒') != entry
            and u.temp.get('命运之轮·恒') == u.entries):
        u.temp['命运之轮·补恒'] = entry
        _constant(b, u, v, switch=True)


def _boundary(b, u, v):
    # Only an active switch sets 已切换. Neither a KO replacement nor expulsion
    # should grant the double result. The entry comparison excludes double swaps.
    both = v.temp['已切换'] and u.temp.get('命运之轮·恒') == u.entries
    choice = None if both else b.rng.randrange(2)
    if (both or choice == 0) and v.hp:
        b.change(v, -1)
        v.give('命运之轮·易伤', 1, 30, later=True, removable=False)
        _record(b, u, '命运之轮·界 · 全属性下降')
    if both or choice == 1:
        b.heal(u, u.maxhp // 3, skill=False)
        u.give('命运之轮·界', 1, later=True, removable=False)
        _record(b, u, '命运之轮·界 · 回复与下回合先制')


_BLESSINGS = ('贤之庇护', '威之庇护', '霸之庇护')


def _release(u):
    opened = tuple(key for key in _BLESSINGS if u.memory[key])
    for key in _BLESSINGS:
        u.memory.pop(key, None)
    u.memory.pop('图腾免控记录', None)
    u.charges.pop('图腾回气', None)
    return opened


def release_blessings(b, c):
    """35442/1739 can claim the active blessings once, inside its hit handler.

    An empty tuple is the no-blessing skill branch. None means not a valid
    claim (including repeated dispatch), so never grant a second fallback.
    """
    u, v = c.user, c.target
    if (b.rules_version < 5 or not b.experimental or not u.trial_only or not u.hp
            or u.memory['消逝'] or (u.uid, u.soul, u.soul_eid) != (4288, 1509, 1874)
            or c.id != 35442 or c.id not in u.skills or c.bonus or not c.move.fifth
            or getattr(c, 'interrupted', False) or getattr(c, 'segment', 0)
            or u is not b.front(u.side) or v is not b.enemy(u)
            or u.entries != c.user_entry or v.entries != c.target_entry
            or (not c.bypass and (c.hit_muted or c.invalid or c.missed))
            or getattr(c, '_totem_released', False)):
        return None
    c._totem_released = True
    u.memory['图腾已用第五'] = 1
    return _release(u)


def enter(b, u, v):
    if u.soul == 2139:
        initialize(b, u, v)
        if u.memory['执行者']:
            _sure_attacks(u, b.limit)
        return
    if u.soul != 1509:
        return
    last = u.memory.pop('图腾离场回合', u.memory['图腾在场回合'])
    if not last or u.turn - last >= MARKS[1509][2][0]:
        _release(u)
        u.memory.pop('图腾已用第五', None)
        _record(b, u, '启动龙械图腾')
    u.memory['图腾在场回合'] = u.turn


def leave(b, u, v, reason):
    if u.soul == 1509:
        # A voluntary switch uses this turn. A final KO normally happens
        # after this turn's battle-end benefits have already been applied.
        u.memory['图腾离场回合'] = u.turn + int(reason in ('阵亡', '献祭'))
        u.charges.pop('图腾回气', None)
    elif u.soul == 2139:
        _end_copy(b, u)


def defeated(b, u, v):
    if u.soul == 2139 and u.memory['执行者']:
        _end_copy(b, u)
        count = u.memory['执行者']
        b.party[u.side]['执行者'] = count
        _executors(b, u, 0)
        _record(b, u, '执行者转移至场上', count=count)
    elif u.soul == 1569 and v.hp and not v.memory['消逝'] and not u.temp['主动退场']:
        # Glossaries 163 and 413. Track only the affected slot's current
        # entry. No tick on the retirement turn and no re-targeting on KO.
        _, _, ratio, _, _, turns = MARKS[1569][2]
        v.give('鬼火缠绕', turns, u.slot+1, later=True, removable=False)
        amount = u.stat('atk')*ratio//100
        v.give('鬼火伤害', turns, amount, later=True, removable=False)
        v.give('鬼火易伤', turns, 0, later=True, removable=False)
        _record(b, u, '鬼火缠绕', turns=turns, amount=amount)


def _totem_start(b, u):
    u.memory['图腾在场回合'] = u.turn
    if u.memory['威之庇护']:
        u.cover += 300
        _record(b, u, '威之庇护 · 护罩+300')
    if u.memory['霸之庇护']:
        u.shield += 300
        _record(b, u, '霸之庇护 · 护盾+300')


def _totem_finish(b, u, v):
    # Glossaries 178–181. Test before PP recovery. Each blessing's opening
    # effect fires once, independently of its recurring benefit.
    controls = control_names(b)
    meets = (any(key in u.status for key in controls), u.down,
             any(not m.fifth and not u.pp[mid] for mid, m in u.skills.items()))
    opened = [key for key, ok in zip(_BLESSINGS, meets) if ok and not u.memory[key]]
    for key in opened:
        u.memory[key] = 1
        if key == '贤之庇护':
            active = [s for s in controls if s in u.status]
            b.cleanse(u, controls)
            cleared = [s for s in active if s not in u.status]
            chosen = b.rng.sample(cleared, 3) if len(cleared) > 3 else cleared
            u.memory['图腾免控记录'] = sum(1 << controls.index(s) for s in chosen)
        elif key == '威之庇护' and v.hp:
            v.give('降先制', 1, later=True, removable=False)
        elif key == '霸之庇护' and v.hp:
            v.give('禁换', 1, later=True)
        _record(b, u, '开启'+key)
    if opened and u.stay <= 1:
        if v.hp:
            _seal(v, '失先', 1, later=True)
        if not u.memory['图腾已用第五']:
            u.charges['图腾回气'] = 1
    if u.memory['贤之庇护']:
        b.heal(u, 300, skill=False)
    if u.charges['图腾回气']:
        b.pp(u, 1)


def _nyx_start(b, u, v):
    u.temp['倪克斯登场次数'] = u.entries
    u.temp['倪克斯初血'] = u.hp
    if u.stay == 1 and v.hp and v.up:
        u.give('减伤', 1, .5, removable=False)
        if u.soul == 1735:
            u.give('减粉', 1, .5, removable=False)
        _seal(v, '封属', 1, later=True)
        _record(b, u, '首回合减伤与下回合封属')


def _night(b, u, v):
    # Glossaries 160, 222, 315. Use the absolute difference of six signed
    # stage sums, so opposing gains cannot both count towards a threshold.
    advanced = u.soul == 1735
    key = '谧夜之幕' if advanced else '倪克斯结界'
    first = not u.charges['倪克斯已判'] and (advanced or u.stay <= 1)
    if first:
        u.charges['倪克斯已判'] = 1
        gap = abs(sum(u.stages.values()) - sum(v.stages.values()))
        if v.hp and gap >= (12 if advanced else MARKS[1555][2][2]):
            if advanced:
                b.cleanse(u)
            else:
                v.give('倪克斯失先', 2, later=True, removable=False)
            turns = 3 if advanced else 2
            u.give(key, turns, later=not advanced, removable=False)
            _sure_attacks(u, turns, later=not advanced)
            _record(b, u, key, gap=gap)
    if u.value(key):
        b.pp(u, 99 if advanced else MARKS[1555][2][3])


def _nyx_finish(b, u, v):
    _night(b, u, v)
    # No synthetic HP comparison on a mid-turn entry or same-turn return.
    if u.temp.get('倪克斯登场次数') != u.entries:
        return
    initial = u.temp['倪克斯初血']
    if u.hp > initial:
        u.give('倪克斯体力上升', 1, later=True, removable=False)
        _record(b, u, '体力上升 · 下回合攻击必暴')
    elif u.soul == 1735:
        amount = u.maxhp // 3
        b.heal(u, amount, skill=False)
        if v.hp:
            b.damage(u, v, amount, '百分比')
        if u.hp:
            u.give('倪克斯先制', 1, later=True, removable=False)
        _record(b, u, '体力未上升 · 回复与等量附伤、下回合先制')
    elif u.hp == initial:
        u.give('倪克斯先制', 1, later=True, removable=False)
        _record(b, u, '体力持平 · 下回合攻击先制')
    else:
        b.heal(u, u.maxhp // 3, skill=False)
        _record(b, u, '体力下降 · 回复')


def start(b, u, v):
    if u.soul == 2139:
        _copy_immunity(b, u, v)
    elif u.soul == 1499:
        _constant(b, u, v)
    elif u.soul == 1509:
        _totem_start(b, u)
    elif u.soul in (1555, 1735):
        _nyx_start(b, u, v)
    elif u.soul == 1569 and v.hp:
        count = 3 if u.hp < v.hp else 2
        keys = b.rng.sample(STAGES, count)
        b.change(u, 1, keys)
        _record(b, u, f'随机{count}项强化', stages=keys)


def finish(b, u, v):
    if u.soul == 1499:
        _boundary(b, u, v)
    elif u.soul == 1509:
        _totem_finish(b, u, v)
    elif u.soul in (1555, 1735):
        _nyx_finish(b, u, v)


def priority_bonus(b, u, mid):
    if u.soul == 1499:
        return u.value('命运之轮·界')
    if u.soul == 1735 or (u.soul == 1555 and u.skills[mid].attack):
        return u.value('倪克斯先制')
    return 0


def pre_use(b, u, v, c):
    # Formatted clause says 使用时. A miss or invalidation after a paid use
    # cannot roll this back. The same cast may still enter prepare.
    if (u.soul == 1735 and u.value('倪克斯体力上升') and c.move.attack and v.hp
            and not getattr(c, '_nyx_lowered', False)):
        c._nyx_lowered = True
        b.change(v, -1)
        _record(b, u, '倪克斯 · 攻击使用时弱化')
    elif u.soul == 1509 and c.id == 35442:
        # Usage already happened even if a reaction interrupts the cast.
        # Keep the blessings available until the actual hit.
        u.memory['图腾已用第五'] = 1
        u.charges.pop('图腾回气', None)


def prepare(b, c):
    u, v = c.user, c.target
    if (u.soul in (1555, 1735) and u.value('倪克斯体力上升') and c.move.attack
            and not c.invalid and not c.missed):
        c.crit = True
        pre_use(b, u, v, c)  # Fallback for engines without a pre-use hook.
        _record(b, u, '倪克斯 · 攻击必暴')


def used(b, c):
    u, v = c.user, c.target
    if u.soul == 2139 and c.move.attack:
        _collapse(b, c)
    elif u.soul == 1509 and c.id == 35442:
        # 1739 is a hit effect. Using the fifth ends the PP benefit even
        # when no blessing is released. Skill-side rewards belong elsewhere.
        u.memory['图腾已用第五'] = 1
        u.charges.pop('图腾回气', None)
        release_blessings(b, c)
    elif (u.soul == 1735 and not c.move.attack and u.value('倪克斯体力上升')
          and v.hp and v is b.enemy(u) and v.entries == c.target_entry):
        b.inflict(u, v, '沉默')
