"""Rule-five trial callbacks for 3507, 3516, 3541 and 3550.

3532/841 needs a zero-HP action boundary and a pre-status hook. Neither is
observable from a living front's opponent_used or battle_end callback.
"""

_ICE = '回合初对手未冰封则全技能先制 +1，命中后 50% 冰封，未触发则消回合，攻击时对手冰封则附加其最大体力 1/3'
_DRAIN = '，否则战斗阶段结束时吸取对手最大体力 1/3，按实扣补盾至多到 400'
MARKS = {
    817: (3507, 1104, (50, 3, 1, 1), _ICE,
          '冰封时长、命中抑制与随招顺序的特殊处理'),
    1718: (3507, 2109, (1, 50, 3, 3, 1), _ICE + '，攻击时对手未冰封则改为吸取',
           '未命中、无效、命中抑制与特殊冰封时长'),
    828: (3516, 1113, (300, 3, 3, 1, 50, 1), '回合初有强化加 300 盾' + _DRAIN,
          '盾破附伤、下次对手攻击减伤与护盾叠加口径'),
    1985: (3516, 2411, (1, 0), '回合初有强化加 400 盾' + _DRAIN + '，盾为 400 正整数倍时记录留魂之蛊',
           '护盾击破、消强与封邪之嶂、受粉伤回血、蛊的汲取及阵亡减只、护盾叠加口径'),
    847: (3541, 1133, (1, 100, 2, 2, 1, 3, 1),
          '首登封对手下次攻击、消回合，消除成功则同回合初害怕。回合初过半锁回合，低于一半全技能先制 +1、战斗阶段末回 1/3',
          '切换登场错过回合初的害怕、封攻归属和穿免攻交互'),
    849: (3550, 1128, (3, 3, 1, 10, 10, 10, 30, 1),
          '首登对场下敌方真伤、己方回血各 1/3，再登 1/9。自身满血登场先制 +1，在场免固伤、百分比及异常，'
          '己方每阵亡一只增伤 10%，随招按敌方存活后备数回血并按实回附伤',
          '出战后独立时点、第五击败联动、队友先制、自身入场前和场下免疫、抗性视为 100%、减伤、末位锁回合与禁疗、被击败后效果'),
}


def _record(b, u, name, triggered=True, **details):
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + name, bool(triggered),
                      soul=u.soul, eid=eid, args=list(args), **details)


def _bench(b, side):
    return (p for p in b.teams[side] if p is not b.front(side) and p.hp and not p.memory['消逝'])


def enter(b, u, v):
    if u.soul == 847 and u.entries == 1 and v.hp:
        # As with 1217, model a lock on the current opponent's attack.
        v.charges['封攻'] = max(v.charges['封攻'], MARKS[847][2][0])
        purged = b.purge(v)
        if purged:
            # Entry can precede reset_turn. A mid-turn switch must not delay
            # "当回合开始时" into the following turn or affect a new target.
            u.give('魔灵消回合', 1, v.slot + 1, removable=False)
        _record(b, u, '魔灵首登封攻', purged=purged)
    elif u.soul == 849:
        harm, recovery, priority = MARKS[849][2][:3]
        # Entry to departure only. Do not rewrite the resistance panel.
        for key in ('免固定', '免百分比', '固有免控'):
            u.give(key, b.limit, removable=False)
        if u.hp == u.maxhp:
            u.give('帝君之援', 1, priority, removable=False)
        # Glossary 385. The subsequent 1/9 is explicit in the soulmark text.
        for p in _bench(b, v.side):
            b.damage(u, p, p.maxhp // (harm if u.entries == 1 else 9), '真实')
        for p in _bench(b, u.side):
            b.heal(p, p.maxhp // (recovery if u.entries == 1 else 9), skill=False)
        _record(b, u, '帝君登场', entry=u.entries)


def start(b, u, v):
    if u.soul in (817, 1718):
        if v.hp and '冰封' not in v.status:
            u.give('苍月先制', 1, removable=False)
            _record(b, u, '苍月先制')
    elif u.soul in (828, 1985):
        if u.up:
            # 1985 has opaque [1, 0]. Its shield and drain values are textual.
            points = MARKS[828][2][0] if u.soul == 828 else 400
            u.shield += points
            b.note(u, f'试验 · 魂印 {u.soul} 护盾 +{points}')
            _record(b, u, '莱茵护盾', gained=points)
        else:
            u.give('莱茵吸取', 1, removable=False)
    elif u.soul == 847:
        _, chance, high, low, priority, _, _ = MARKS[847][2]
        if v.hp and u.value('魔灵消回合') == v.slot + 1:
            applied = b.inflict(u, v, '害怕', chance=chance / 100)
            _record(b, u, '魔灵消回合后害怕', applied and '害怕' in v.status)
        if u.hp * high > u.maxhp:
            u.give('锁回合', 1)
            _record(b, u, '魔灵锁回合')
        elif u.hp * low < u.maxhp:
            u.give('魔灵低血', 1, priority, removable=False)
            _record(b, u, '魔灵低血先制')


def priority_bonus(b, u, mid):
    if mid not in u.skills:
        return 0
    if u.soul in (817, 1718):
        return u.value('苍月先制')
    if u.soul == 847:
        return u.value('魔灵低血')
    if u.soul == 849:
        return u.value('帝君之援')
    return 0


def finish(b, u, v):
    if u.soul in (828, 1985) and v.hp:
        if u.value('莱茵吸取'):
            divisor = MARKS[828][2][1] if u.soul == 828 else 3
            loss = b.drain(u, v, v.maxhp // divisor, skill=False)
            if not u.hp:
                return
            # Only the drain's grant is capped. Never shrink an existing shield.
            gained = min(loss, max(0, 400 - u.shield))
            u.shield += gained
            _record(b, u, '莱茵吸取补盾', loss, gained=gained)
        if u.soul == 1985 and v.hp and u.shield > 0 and u.shield % 400 == 0:
            # Glossary 470. Only the persistent count, not the heal reaction.
            if v.memory['留魂之蛊'] < 4:
                v.memory['留魂之蛊'] += 1
                _record(b, u, '留魂之蛊计数', count=v.memory['留魂之蛊'])
    elif u.soul == 847 and u.value('魔灵低血'):
        recovered = b.heal(u, u.maxhp // MARKS[847][2][5], skill=False)
        _record(b, u, '魔灵低血回复', recovered, recovered=recovered)


def prepare(b, c):
    u = c.user
    if u.soul != 849 or c.bonus or not c.move.attack or c.invalid or c.missed:
        return
    # As in trial 1305, use defeated roster slots, excluding vanished units.
    fallen = sum(p.out and not p.memory['消逝'] for p in b.teams[u.side])
    # Ordinary boosts add (325). Refresh only this contribution on a recast.
    u.temp['增伤'] += (fallen - u.temp['帝君之阵']) * MARKS[849][2][4] / 100
    u.temp['帝君之阵'] = fallen
    _record(b, u, '帝君之阵增伤', fallen, fallen=fallen)


def used(b, c):
    u, v = c.user, c.target
    if (c.bonus or not u.hp or u is not b.front(u.side) or u.entries != c.user_entry
            or v is not b.enemy(u) or v.entries != c.target_entry):
        return
    if u.soul == 849:
        count = sum(1 for _ in _bench(b, v.side))
        if count:
            recovered = b.heal(u, u.maxhp * count // MARKS[849][2][5], skill=False)
            if v.hp and recovered:
                b.damage(u, v, recovered, '百分比')
            _record(b, u, '帝君之阵回复与附伤', recovered, recovered=recovered)
        return
    if u.soul not in (817, 1718) or not v.hp or c.invalid or c.missed or (c.hit_muted and not c.bypass):
        return
    args = MARKS[u.soul][2]
    chance, divisor = args[:2] if u.soul == 817 else args[1:3]
    # Glossary 319 includes conversion to 星赐. As in trial_effects._applied,
    # a successful status call alone cannot prove the requested status landed.
    before = v.status.get('星赐')
    applied = b.inflict(u, v, '冰封', chance=chance / 100) and v.status.get('星赐') == before
    _record(b, u, '苍月冰封', applied)
    if not applied:
        b.purge(v)
    # Glossary 367: "然后" checks the resulting status even on a failed roll.
    if c.move.attack and u.hp and v.hp:
        if '冰封' in v.status:
            b.damage(u, v, v.maxhp // divisor, '百分比')
        elif u.soul == 1718:
            b.drain(u, v, v.maxhp // args[3], skill=False)
