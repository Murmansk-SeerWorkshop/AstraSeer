"""Rule 5 trial soul callbacks. The five [1, 0] arrays are opaque.

Values below come from the descriptions and glossaries in SeerAPI 4c7b35c4.
The caller verifies owner, EID and the complete argument tuple.
"""

MARKS = {
    2009: (4800, 2436, (1, 0),
           '攻击穿免攻、无视护盾承伤及对手正防御等级',
           '英雄之耀及武诛、双方登场砥砺与亮节或威怯'),
    2033: (4840, 2454, (1, 0),
           '基础攻击减伤15%，攻击增伤及战斗阶段结束回血各15%（任一方有PP≤1时翻倍），'
           '回合初未全强则全属性+1且阶段末回1PP，全强则当回合锁强化',
           '低PP时减伤翻倍与免异常、全强攻击时消回合与吸强化、同名减伤叠加'),
    2038: (4853, 2456, (1, 0),
           '对手有曝时登场回满体力与PP并弹控，回合初每句唱词减伤15%，'
           '眷颂在回合结束后按实际使用的对应技能计句',
           '永沐附曝、主动切换出招及计句、唱词联动、破黯穿穹、余晖与同名减伤叠加'),
    2046: (4861, 2468, (1, 0),
           '首发建白幕并按首招颜色染幕，登场补对方白幕，任一方变色时在场涂蝶回合结束后回复1/3体力与各招1PP',
           '后排开局建幕、各幕的全队登场效果'),
    2097: (4911, 2516, (1, 0),
           '回合初体力较高则全属性+1并回4PP，较低则当回合全技能先制+1且无视对手正防御等级',
           '骑士决斗、落败、末位以速度抵挡致死伤害'),
}

# Each of the four matching moves has one zero-argument inherent clause.
# 38173 (2378) obtains a random verse. It has no matching verse of its own.
_VERSES = {38171: 2372, 29215: 2373, 29216: 2374, 38172: 2375}
# 2391 uses skill_effect_param/30 (side), /31 (colour). Only these three
# legal move names contain a colour. 色孽 changes the foe's field on hit.
_DYES = {38226: 4, 38227: 3, 38228: 2}


def _active(b, u):
    return b.rules_version >= 5 and u.trial_only and u.hp > 0 and b.front(u.side) is u


def _note(b, u, label):
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul,
                      eid=u.soul_eid, args=list(MARKS[u.soul][2]))


def _set_curtain(b, side, colour):
    party = b.party[side]
    if party.get('幕') and party['幕'] != colour:
        party['幕变化回合'] = b.turn
    party['幕'] = colour
    party['幕记录'] = party.get('幕记录', 0) | (1 << colour)


def _reduction(u, percent):
    # A timed skill reduction is a separate effect. Unit.give would replace
    # its amount, clock and purge policy when the two share a key.
    if percent and '减伤' not in u.effects:
        u.give('减伤', 1, percent/100, removable=False)


def enter(b, u, v):
    if not _active(b, u):
        return
    if u.soul == 2009:
        # 560. The guard check precedes prepare. Reserve one extra charge
        # for move_rules.pierces and restore only that charge on use.
        u.charges['穿免攻'] += 1
    elif u.soul == 2033:
        _reduction(u, 15)
    elif u.soul == 2038 and v.hp and v.memory['曝']:
        b.heal(u, u.maxhp, skill=False)
        b.pp(u, 99)
        u.give('弹控', 1, removable=False)
        _note(b, u, '朝曦')
    elif u.soul == 2046:
        # Only the initial front receives this hook at battle opening.
        # Do not re-dye an existing field on a switch or replacement.
        if u.slot == 0 and u.turn == 1 and u.entries == 1:
            _set_curtain(b, u.side, 1)
            dye = _DYES.get(next(iter(u.skills)))
            if dye:
                _set_curtain(b, u.side, dye)
        if not b.party[v.side].get('幕'):
            _set_curtain(b, v.side, 1)


def start(b, u, v):
    if not _active(b, u):
        return
    if u.soul == 2033:
        _reduction(u, 15)
        # 315 includes accuracy. Decide which branch to keep before +1.
        if u.up == len(u.stages):
            u.give('锁强化', 1, removable=False)
        else:
            b.change(u, 1)
            u.give('星礼回气', 1, removable=False)
    elif u.soul == 2038:
        u.temp['回合初唱词'] = u.memory['唱词']
        _reduction(u, 15*u.memory['唱词'])
    elif u.soul == 2097 and v.hp:
        if u.hp > v.hp:
            b.change(u, 1)
            b.pp(u, 4)
        elif u.hp < v.hp:
            u.give('骑士先制', 1, removable=False)
            u.give('无视强化', 1, removable=False)


def priority_bonus(b, u, mid):
    if u.soul == 2097 and _active(b, u) and mid in u.skills:
        return u.value('骑士先制')
    return 0


def _xingli_percent(u, v):
    return 30 if any(pp <= 1 for p in (u, v) for pp in p.pp.values()) else 15


def prepare(b, c):
    u, v = c.user, c.target
    if (not _active(b, u) or not c.move.attack or c.invalid or c.missed or not v.hp
            or b.enemy(u) is not v or u.entries != c.user_entry or v.entries != c.target_entry):
        return
    if u.soul == 2009:
        # 372. Bypass shield absorption without removing the shield.
        c.ignore_shield = True
        if not v.value('武诛'):
            u.give('无视强化', 1, removable=False)
        _note(b, u, '无视护盾承伤')
    elif u.soul == 2033:
        # Ordinary damage increases are additive in Battle.strike. Sample
        # PP after paying for the move and restore the previous value in used.
        percent = _xingli_percent(u, v)
        c._xingli_prior = u.temp['增伤']
        u.temp['增伤'] += percent/100
        _note(b, u, f'攻击增伤 {percent}%')


def used(b, c):
    u = c.user
    if not _active(b, u) or u.entries != c.user_entry:
        return
    # 4800 learns no inherent pierce (699/2331). A piercing regular attack
    # always spent one charge, even on a miss. Status moves never spend one.
    if u.soul == 2009 and c.move.attack and c.pierce and not c.bonus:
        u.charges['穿免攻'] += 1
    elif u.soul == 2033 and hasattr(c, '_xingli_prior'):
        u.temp['增伤'] = c._xingli_prior
        del c._xingli_prior


def finish(b, u, v):
    if u.soul == 2033 and _active(b, u):
        b.heal(u, u.maxhp*_xingli_percent(u, v)//100, skill=False)
        if u.value('星礼回气'):
            b.pp(u, 1)


def after_turn(b, u, v):
    if not _active(b, u):
        return
    if u.soul == 2038:
        # Use is recorded before accuracy/validity checks (476). A switched
        # opponent may already have used a skill before leaving the field.
        verse = _VERSES.get(u.last_move)
        if (verse and u.temp['使用技能'] == 1 and u.memory['唱词'] == u.temp.get('回合初唱词')
                and not any(p.temp['使用技能'] for p in b.teams[v.side])):
            u.memory['唱词'] += 1
            u.memory[f'唱词{verse}'] += 1
            _note(b, u, f'眷颂 · 获得唱词 {verse}')
    elif u.soul == 2046 and not u.temp['幕已回复']:
        # 2391 writes the same turn marker even when a later dye restores
        # an old colour. Initial creation of a white field is not a change.
        if any(party.get('幕变化回合') == b.turn for party in b.party):
            u.temp['幕已回复'] = 1
            b.heal(u, u.maxhp//3, skill=False)
            b.pp(u, 1)
            _note(b, u, '幕变色回复')
