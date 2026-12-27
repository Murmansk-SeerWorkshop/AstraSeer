"""Rules 5 trial callbacks for seven verified soulmarks, SeerAPI 4c7b35c4."""
from .catalog import parts
from .soul_group_c_common import active, attack_bonus, current_cast, recorder


# Only read numeric positions corroborated by the descriptions. In particular
# [1, 0] is an opaque switch pair, not a duration, level or probability.
MARKS = {
    1745: (4532, 2136, (2, 3, 0, 1, 3, 100, 100, 1),
           '登场两回合无视正双防，首登附痕。用招后按双方先制和、攻击承伤及技能类别弱化、护队、附伤或回血',
           '对方先制上限、痕的限制与消耗、阵亡反转与刻、后继异常'),
    1764: (4554, 2148, (1, 0),
           '圣谕免异常与固定伤害，邪魇免弱化与百分比伤害。登场或形态改变后下次攻击先制 +1、必中、穿免攻，选招攻击命中叠对应印记',
           '切换依赖技能写入形态，免消除与吸取、反向附印、印记受击效果与消耗、湮灭'),
    1791: (4586, 2175, (1, 1, 40, 40, 3, 1),
           '按技能位置结算仐先制与无视正双防、叵命中吸气、卌使用后吸血、卪击败削上限及后续攻防。单方持有且在场时回合初结算空元之录',
           '仐忽略自身弱化、叵免 PP 限制、乂、卌减伤、卪叠加、场下和双方持有时的消逝、空元之诗与空元之渎'),
    1805: (4599, 2193, (2, 2, 4, 0, 1, 40, 1),
           '命起与魂落各两层起，己方低威力攻击后转层并尝试睡眠，未触发则附伤。未击败按层数回血、回气及护队',
           '对方用招前的命起与免攻、未解析的随机威力招、出战免疫与击败后状态转移'),
    1806: (4600, 2197, (1, 0),
           '仅首发开局时为其他队友分别授予 3 级未来链接',
           '非首发初始化、受击系数和消耗、未来奇点与指令、主动下场同步、阵亡清除和补偿'),
    1824: (4618, 2216, (300, 100, 1),
           '自己使用攻击或对方攻击命中后附窥目并固定吸取 300，已有窥目则解放并转诅咒或尝试害怕',
           '对方龙系及窥目视作龙系时的克制、本系系数与属性技能使用时免异常'),
    1829: (4622, 2217, (1, 0),
           '回合初烧伤。回合结束后对仍烧伤的对手按旧战意附真伤，再按场下火系数叠战意。每层攻击增伤 5%、固定及百分比减伤 4%',
           '烧伤时禁疗、命运庇护与其他减伤的独立叠加'),
}


_record = recorder(MARKS)


def _guard_team(b, u):
    party = b.party[u.side]
    party['免异常次数'] = max(1, party.get('免异常次数', 0))


def _passive(u, key, value=1):
    # Leave independently timed skill effects intact. Refresh the standing
    # effect on each new turn and entry, so a switch clears it normally.
    if key not in u.effects:
        u.give(key, 1, value, removable=False)
        # A pre-existing one-turn immunity can have identical timing. Only
        # withdraw an effect that was granted by this particular soul.
        u.effects[key]._trial_soul = u.soul


def _drop_passive(u, key):
    effect = u.effects.get(key)
    if (getattr(effect, '_trial_soul', None) == u.soul and not effect.removable
            and effect.start == u.turn and effect.stop == u.turn+1):
        del u.effects[key]


_IMMUNITIES = (('固有免控', '免固定'), ('免弱化', '免百分比'))
_SIGILS = ('圣诰', '邪诲')


def _form(u, *, grant):
    # Glossaries 232–235. The skill handler owns changes to 形态. All seven
    # non-attack moves of 4554 already have must_hit in the pinned learnset.
    form = u.memory['形态']
    u.temp['圣邪当前形态'] = form
    for key in _IMMUNITIES[form]:
        _passive(u, key)
    if grant:
        u.charges['圣邪先制'] = 1
        u.charges['穿免攻'] = max(1, u.charges['穿免攻'])
    if u.charges['圣邪先制']:
        _passive(u, '必中')


def _stance_used(b, c, current):
    u, v = c.user, c.target
    old = u.temp['圣邪当前形态']
    if old != u.memory['形态']:
        for key in _IMMUNITIES[old]:
            _drop_passive(u, key)
        _form(u, grant=True)
        _record(b, u, '切换形态')
    if not c.move.attack:
        return
    # The engine consumes 穿免攻 before accuracy. Do not spend it twice.
    if u.spend('圣邪先制'):
        _drop_passive(u, '必中')
    if current and u.temp['选择技能'] and not c.invalid and not c.missed:
        key = _SIGILS[u.memory['形态']]
        if v.memory[key] < 3:
            v.memory[key] += 1
            _record(b, u, f'为对手附加{key}')


def _resolve_pages(b, u):
    # Glossaries 239 and 240. A bench-wide death hook is still needed for
    # immediate settlement. Do not guess who receives a contested body.
    if any(p.soul == 1791 and p.hp for p in b.teams[1-u.side]):
        return
    for team in b.teams:
        for p in team:
            if (p is b.front(p.side) or not p.out or p.hp or p.reserve
                    or p.memory['消逝'] or p.maxhp <= 0):
                continue
            gain = min(p.maxhp, u.maxhp)//10
            p.memory['消逝'] = 1
            p.maxhp = 0  # As in 2105, limit_hp has a floor of 1 for living units.
            b.note(p, '消逝')
            u.memory['空妄诗章'] = min(12, u.memory['空妄诗章']+1)
            if gain:
                b.limit_hp(u, u.maxhp+gain, reason='空元之录')
            _record(b, u, '空元之录')


def _standing_bonus(u):
    # Ordinary boosts add. A forced same-turn return can reuse temp, even
    # though it clears effects. Only replace this mark's previous bonus.
    if u.soul == 1791 and u.memory['卪']:
        percent = 10
        _passive(u, '减伤', .1)
    elif u.soul == 1829 and u.memory['战意']:
        percent = u.memory['战意']*5
        _passive(u, '减粉', u.memory['战意']*4/100)
    else:
        return
    attack_bonus(u, percent)


def enter(b, u, v):
    if not active(b, u, MARKS):
        return
    args = MARKS[u.soul][2]
    if u.soul == 1745:
        u.give('无视强化', args[0], removable=False)
        if u.entries == 1 and v.hp:
            v.memory['痕'] = 1
        _record(b, u, '登场无视强化')
    elif u.soul == 1764:
        u.memory.setdefault('形态', 0)
        _form(u, grant=True)
        _record(b, u, '登场形态与下次攻击')
    elif u.soul in (1791, 1829):
        _standing_bonus(u)
    elif u.soul == 1805 and u.entries == 1:
        u.memory['命起'], u.memory['魂落'] = args[:2]
        _record(b, u, '命起与魂落各两层')
    elif u.soul == 1806 and b.turn == 1 and u.entries == 1 and u.slot == 0:
        # An entry hook cannot represent a benched source at initialization.
        for p in b.teams[u.side]:
            if p is not u and p.hp and not p.memory['消逝']:
                p.memory['未来链接'] = 3
                _record(b, u, f'为{p.name}附加 3 级未来链接')


def start(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.soul == 1764:
        _form(u, grant=False)
    elif u.soul == 1791:
        _standing_bonus(u)
        _resolve_pages(b, u)
    elif u.soul == 1829:
        _standing_bonus(u)
        if v.hp:
            b.inflict(u, v, '烧伤')


def after_turn(b, u, v):
    if not active(b, u, MARKS) or u.soul != 1829:
        return
    old = u.memory['战意']
    if old and v.hp and '烧伤' in v.status:
        b.damage(u, v, old*10, '真实', reason='战意')
    # No living-only qualifier in the source. Vanished members cease to exist.
    fire = sum('火' in parts(p.element) for p in b.teams[u.side]
               if p is not u and not p.memory['消逝'])
    u.memory['战意'] = min(20, old+2+fire)
    _record(b, u, f'战意 {u.memory["战意"]} 层')


def priority_bonus(b, u, mid):
    if not active(b, u, MARKS) or mid not in u.skills:
        return 0
    if u.soul == 1764:
        return int(u.skills[mid].attack and u.charges['圣邪先制'] > 0)
    if u.soul == 1791 and mid == next(iter(u.skills)):
        return MARKS[1791][2][0]
    return 0


def prepare(b, c):
    u = c.user
    if (not active(b, u, MARKS) or u.soul != 1791 or not c.move.attack or c.invalid or c.missed
            or c.id != next(iter(u.skills)) or not current_cast(b, c)):
        return
    if '无视强化' not in u.effects:
        _passive(u, '无视强化')
        _record(b, u, '仐无视正双防')


def _runes(b, c, current):
    u, v = c.user, c.target
    slot = tuple(u.skills).index(c.id)+1
    args = MARKS[1791][2]
    if slot == 1:
        _drop_passive(u, '无视强化')
    elif slot == 2 and current and not c.invalid and not c.missed:
        # Glossary 464: with no stated recipient, credit the move in use.
        taken = -b.pp(v, -args[1])
        if taken:
            b.pp(u, taken, (c.id,))
            _record(b, u, '叵吸取 PP')
    elif slot == 4 and current:
        b.drain(u, v, v.maxhp*args[2]//100, skill=False)
        _record(b, u, '卌吸取体力')


def _trace_used(b, c, current):
    u, v = c.user, c.target
    _, _, low, levels, high, fixed, heal, _ = MARKS[1745][2]
    # Glossaries 339/340. Use the locked priorities, never a post-hit preview.
    n = u.temp['精灵先制'] + v.temp['精灵先制']
    if n <= low:
        if u.temp['技能承伤']:
            _guard_team(b, u)
        elif current:
            b.change(v, -levels)
        else:
            return
    elif n >= high:
        if not c.move.attack:
            b.heal(u, n*heal, skill=False)
        elif current:
            b.damage(u, v, n*fixed, '固定')
        else:
            return
    else:
        return
    _record(b, u, f'先制总和 {n}')


def _sleep(b, c):
    # Glossaries 241/242. 37131 has unknown random power (604) in this engine.
    u, v = c.user, c.target
    _, _, _, base, step, power, _ = MARKS[1805][2]
    n = u.memory['魂落']
    if c.id == 37131 or n < step or (c.power or c.move.power) > base+n*power:
        return
    u.memory['魂落'] -= step
    u.memory['命起'] += step
    # Glossary 319 includes immunity and conversion (in particular 星赐).
    before = v.status.get('星赐')
    if not b.inflict(u, v, '睡眠') or v.status.get('星赐') != before:
        b.damage(u, v, v.maxhp//3, '百分比')
    _record(b, u, '魂落转命起')


def _gaze(b, u, v):
    amount, chance, _ = MARKS[1824][2]
    if not v.memory.pop('窥目', 0):
        v.memory['窥目'] = 1
        b.drain(u, v, amount, '固定', skill=False)
        _record(b, u, '附加窥目并吸取')
    else:
        if v.status:
            b.convert_status(v, '诅咒')
        else:
            b.inflict(u, v, '害怕', chance=chance/100)
        _record(b, u, '解放窥目')


def used(b, c):
    u, v = c.user, c.target
    if not active(b, u, MARKS) or not current_cast(b, c) or c.id not in u.skills:
        return
    current = v.hp > 0
    if u.soul == 1745:
        _trace_used(b, c, current)
    elif u.soul == 1764:
        _stance_used(b, c, current)
    elif u.soul == 1791:
        _runes(b, c, current)
    elif u.soul == 1805 and current and c.move.attack:
        _sleep(b, c)
    elif u.soul == 1824 and current and c.move.attack:
        _gaze(b, u, v)


def opponent_used(b, u, c):
    # Glossary 466 requires a hit for the defender. Shielding all damage
    # doesn't invalidate a hit. The attacker's own use is handled separately.
    v = c.user
    if (active(b, u, MARKS) and u.soul == 1824 and v.hp and current_cast(b, c)
            and c.target is u and c.move.attack and not c.invalid and not c.missed):
        _gaze(b, u, v)


def verdict(b, c, ko):
    u = c.user
    # Suppression of an iconHit clause alone does not invalidate a soul verdict.
    if not active(b, u, MARKS) or not current_cast(b, c) or c.invalid or c.missed:
        return
    if u.soul == 1791 and ko and c.move.fifth and not c.target.hp:
        b.limit_hp(u, u.maxhp*80//100, reason='卪')
        u.memory['卪'] = 1
        _record(b, u, '卪削减体力上限')
    elif u.soul == 1805 and not ko:
        up, down = u.memory['命起'], u.memory['魂落']
        if up >= down:
            b.heal(u, u.maxhp//4, skill=False)
        if down >= up:
            b.pp(u, 1)
        if up == down:
            _guard_team(b, u)
        _record(b, u, '未击败时按命起与魂落结算')
