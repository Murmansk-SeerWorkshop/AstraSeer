"""Versioned trial soulmark branches. No standard soul dispatch."""
from dataclasses import dataclass, replace

from . import (soul_group_a, soul_group_a_special, soul_group_b, soul_group_c,
               soul_group_d, soul_group_d_special)
from .catalog import effectiveness
from .soul_terms import _verified
from .state import CURRENT_RULES


@dataclass(frozen=True)
class Partial:
    owner: int
    eid: int
    expected: tuple
    active: str
    missing: str


# Use the soulmark and owner as well as the EID. EIDs can be shared by forms.
_OSCAR = '按攻击伤害的 50% 回血，实回不足 300 时下回合回血比例翻倍，攻击伤害提升'
_SEAL = '属性技能失效与第五联动'
_V2 = {
    740: Partial(3425, 1024, (50, 300, 50, 50, 100, 1), _OSCAR+' 50%', _SEAL),
    1030: Partial(3425, 1328, (50, 300, 100, 50, 100, 1), _OSCAR+' 100%', _SEAL),
    881: Partial(3577, 1164, (2, 1, 280, 3, 100, 3, 150, 1),
                 '攻击伤害高于 280 时附加对手最大体力的 1/3 并在下回合封属，低于 280 时吸取 1/3 并在下回合必暴',
                 '光之惩戒形态与圣光祝福'),
    1017: Partial(3739, 1315, (50, 1, 3, 300, 300, 300, 1),
                  '攻击伤害高于 300 时吸取 300 点体力，低于 300 时下回合必暴', '重生、阵亡响应与苍茫树海'),
}

_V3 = {
    **_V2,
    881: replace(_V2[881], active='光之惩戒形态所有技能先制 +1。'+_V2[881].active,
                 missing='形态免弱化、克制系数下限与圣光祝福'),
    1810: Partial(4605, 2203, (1, 5, 10, 1, 60, 30, 1),
                  '战斗每开始 1 回合攻击技能威力 +5，每开始 10 回合所有技能先制 +1',
                  '视强化为弱化与固定、百分比伤害增减'),
    1930: Partial(4732, 2346, (5, 5, 5, 7),
                  '每有 1 只其他存活队友，攻击伤害额外提升 5%，并按攻击伤害的 5% 回血',
                  '承伤减免、皮皮一系加成与神羽'),
}

_JETRO = '对手克制自身时，攻击伤害乘以对手对自身的克制倍数，最高 2 倍'
_JETRO_MISSING = '受击减伤与回合开始的能力比较及后续效果'
_V4 = {
    **_V3,
    1583: Partial(4358, 1942, (1, 3, 2, 1, 3, 1), _JETRO, _JETRO_MISSING),
    1905: Partial(4358, 2304, (1, 20, 2, 1, 3, 1, 1), _JETRO, _JETRO_MISSING),
    1579: Partial(4355, 1940, (100, 2, 2, 1), '体力低于最大体力的一半时全技能先制 +2',
                  '闪避、诫罚之刻与宽恕之刻'),
    1848: Partial(4648, 2236, (3, 3), '攻击技能必定打出致命一击',
                  '星海之浸与首次抵挡致死伤害'),
    1879: Partial(4677, 2272, (1, 0), '特殊攻击技能先制 +1',
                  '合并双攻、物理攻击吸取、星启、异常免疫与星盘'),
}

_CANG = '有护盾时所有技能先制 +1'
_AFTER_PENDING = '攻击后结算顺序暂定，零攻击伤害时的响应及'
_V5 = {
    **_V4,
    1999: Partial(4808, 2425, (1, 0),
                  '本次在场首回合攻击先制 +3，攻击后吸取对手最大体力的 50%，每回合分别减 1 和 10 个百分点，最多减 3 次',
                  _AFTER_PENDING+'递减回血、消回合与流血、回合初体力比较、入魅与必中'),
    1014: Partial(3740, 1316, (400, 1, 250, 1, 25, 25, 100, 1), _CANG,
                  '登场加盾、攻击递增伤害与战斗阶段结束效果'),
    1932: Partial(3740, 2343, (1, 1, 1), _CANG,
                  '登场加盾、护盾限伤、永恒之水、蚀砚之泪、免耗 PP 与战斗阶段结束效果'),
    821: Partial(3512, 1106, (2, 2, 2, 1, 2, 50, 1), '首次登场前两回合所有技能先制 +2',
                 '免异常、保命与反伤、被击败后保护下只精灵'),
    1727: Partial(4515, 2116, (1, 0), '北冥之刃和北冥狂刃共有的攻击必暴',
                  '武器升级、附加真伤及强击、无罔、威破形态'),
    1482: Partial(4258, 1845, (80, 300, 1, 1, 1, 1),
                  '归零强袭按攻击伤害的 80% 分别附加百分比伤害和回血，低于 300 下回合封属、高于 300 封攻',
                  _AFTER_PENDING+'归零诡雷、归零屏障'),
    1849: Partial(4649, 2237, (3, 3, 3, 3),
                  '物攻后恢复自身最大体力的 1/3，特攻后附加自身最大体力 1/3 的百分比伤害',
                  _AFTER_PENDING+'星火之灼、双攻取较高值'),
    1690: Partial(4163, 2077, (1, 100, 3, 30, 70, 70, 1, 1),
                  '攻击后按自身能力提升总段数每级附加 30 点固定伤害',
                  _AFTER_PENDING+'登场双防、解除异常、消强反制、护盾吸取与石化及未触发强化'),
}


_GROUPS = (soul_group_a, soul_group_a_special, soul_group_b, soul_group_c,
           soul_group_d, soul_group_d_special)
_BY_SOUL = {}
for _group in _GROUPS:
    for _soul, _row in _group.MARKS.items():
        if _soul in _V5:
            raise ValueError(f'试验魂印 {_soul} 重复注册')
        _V5[_soul] = Partial(*_row)
        _BY_SOUL[_soul] = _group


def get_hook(b, u, phase, allow_dead=False):
    """Resolve a partial soul for the active trial slot, never by EID alone."""
    if (b.rules_version < 5 or not u.trial_only or not b.experimental
            or u is not b.front(u.side) or (not u.hp and not allow_dead)):
        return None
    group = _BY_SOUL.get(u.soul)
    if group is None:
        return None
    mark = _V5[u.soul]
    if (u.uid, u.soul_eid) != (mark.owner, mark.eid):
        return None
    hook = getattr(group, phase, None)
    if hook:
        _verified(u.soul, mark.eid, mark.expected)
    return hook


def enter(b, u, v):
    if hook := get_hook(b, u, 'enter'):
        hook(b, u, v)


def start(b, u, v):
    if hook := get_hook(b, u, 'start'):
        hook(b, u, v)


def finish(b, u, v):
    if hook := get_hook(b, u, 'finish'):
        hook(b, u, v)


def after_turn(b, u, v):
    if hook := get_hook(b, u, 'after_turn'):
        hook(b, u, v)


def partial_for(rules_version):
    if rules_version >= 5:
        return _V5
    if rules_version >= 4:
        return _V4
    if rules_version >= 3:
        return _V3
    return _V2 if rules_version == 2 else {}


PARTIAL = partial_for(CURRENT_RULES)


def _mark(b, u):
    if u.trial_only and u.hp:
        mark = partial_for(b.rules_version).get(u.soul)
        if mark and (u.uid, u.soul_eid) == (mark.owner, mark.eid):
            return mark


def _teammates(b, u):
    # Count roster slots, not reserve bodies. The three special species in
    # soulmark 1930 (皮皮, 比波, 波克尔) are outside the 120-pet roster.
    return sum(p is not u and p.hp > 0 and not p.memory['消逝'] for p in b.teams[u.side])


def _mishuli_decay(u):
    # Soul 1999 gives the values in its text, not in the opaque [1, 0].
    # stay includes this turn and resets upon leaving the field.
    return min(3, max(0, u.stay - 1))


def priority_bonus(b, u, mid):
    """Pure query. Priority is also requested when displaying available moves."""
    if hook := get_hook(b, u, 'priority_bonus'):
        return hook(b, u, mid) if mid in u.skills else 0
    if b.rules_version < 3 or u.uid not in (3577, 4605, 4355, 4677, 4808, 3740, 3512) or mid not in u.skills:
        return 0
    mark = _mark(b, u)
    if not mark:
        return 0
    args = _verified(u.soul, mark.eid, mark.expected)
    if u.uid == 3577:
        return args[1]  # Soul 881, glossary 436: all moves, including status.
    if u.uid == 4355:
        return args[2] if u.hp*args[1] < u.maxhp else 0
    if u.uid == 4677:
        # 1879 describes +1 explicitly, its [1, 0] is not a parameter schema.
        return int(u.skills[mid].attack and u.skills[mid].special)
    if u.uid == 4808:
        return 3 - _mishuli_decay(u) if u.skills[mid].attack else 0
    if u.uid == 3740:
        return int(u.shield > 0)
    if u.uid == 3512:
        return args[2] if u.entries == 1 and u.stay <= args[1] else 0
    turns, step = args[2:4]
    return b.turn//turns * step


def prepare(b, c):
    """Apply standing soul bonuses before move-specific power modifiers."""
    u = c.user
    if hook := get_hook(b, u, 'prepare'):
        if b._current_attack(c, u, c.target) and c.target.hp:
            hook(b, c)
        return
    if u.uid not in (4605, 4732, 4358, 4648, 4515) or not c.move.attack or c.invalid or c.missed:
        return
    mark = _mark(b, u)
    if not mark:
        return
    args = _verified(u.soul, mark.eid, mark.expected)
    if u.uid == 4605:
        # The clock in soulmark 1810 counts battle turns, including time off field.
        turns, step = args[:2]
        bonus = b.turn//turns * step
        c.power += bonus
        label = f'攻击威力 +{bonus}'
    elif u.uid == 4732:
        bonus = _teammates(b, u) * args[1]
        if not bonus:
            return
        c.multiplier *= 1 + bonus/100
        label = f'攻击伤害额外提升 {bonus}%'
    elif u.uid == 4358:
        # Soulmarks 1583 and 1905 specify the opponent's type, not this move's.
        factor = min(2, effectiveness(c.target.element, u.element))
        if factor <= 1:
            return
        c.multiplier *= factor
        label = f'天敌增伤 ×{factor:g}'
    elif u.uid in (4648, 4515):
        # Both weapons of 4515 guarantee critical strikes (glossaries 217 and 218).
        # Set the cast flag only. The engine still resolves critical immunity.
        c.crit = True
        label = '攻击必定致命一击'
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul, eid=mark.eid,
                      args=list(args), power=c.power, multiplier=c.multiplier)


def after_attack(b, c):
    """Model positive attack damage only. Zero-damage cases await live review."""
    u, v = c.user, c.target
    if not c.move.attack or c.invalid or c.missed or c.damage <= 0:
        return
    if hook := get_hook(b, u, 'after_attack'):
        if b._current_attack(c, u, v):
            hook(b, c)
        return
    mark = _mark(b, u)
    if not mark or u.uid not in (3425, 3577, 3739, 4732, 4808, 4258, 4649, 4163):
        return
    args = _verified(u.soul, mark.eid, mark.expected)
    if u.uid == 3425:
        percent, threshold, bonus = args[:3]
        ratio = percent*(2 if u.value('圣灵回复翻倍') else 1)
        recovered = b.heal(u, c.damage*ratio//100, skill=False)
        label = '攻击回血'
        if recovered < threshold:
            u.give('圣灵回复翻倍', 1, later=True, removable=False)
            u.give('增伤', 1, bonus/100, later=True, removable=False)
            label += '与下回合加成'
    elif u.uid == 3577:
        threshold, divisor = args[2:4]
        if c.damage > threshold:
            b.damage(u, v, v.maxhp//divisor, '百分比')
            # Share the normal marker so a longer active seal is not shortened.
            v.give('封属', 1, later=True)
            label = '附伤与下回合封属'
        elif c.damage < threshold:
            b.drain(u, v, v.maxhp//args[5])
            u.give('必暴', 1, later=True)
            label = '吸取与下回合必暴'
        else:
            return
    elif u.uid == 3739:
        high, amount, low = args[3:6]
        if c.damage > high:
            b.drain(u, v, amount, '固定')
            label = '攻击后固定吸取'
        elif c.damage < low:
            u.give('必暴', 1, later=True)
            label = '下回合必暴'
        else:
            return
    elif u.uid == 4732:
        ratio = _teammates(b, u) * args[2]
        if not ratio:
            return
        b.heal(u, c.damage*ratio//100, skill=False)
        label = f'按攻击伤害的 {ratio}% 回血'
    elif u.uid == 4808:
        ratio = 50 - 10*_mishuli_decay(u)
        b.drain(u, v, v.maxhp*ratio//100, skill=False)
        label = f'吸取对手最大体力的 {ratio}%'
    elif u.uid == 4258:
        # Glossary 138 bases both effects on the attack, not on the extra damage dealt.
        ratio, threshold = args[:2]
        amount = c.damage*ratio//100
        b.damage(u, v, amount, '百分比')
        b.heal(u, amount, skill=False)
        label = '归零强袭'
        if c.damage != threshold:
            seal = '封属' if c.damage < threshold else '封攻'
            v.give(seal, 1, later=True)
            label += '与下回合' + seal
    elif u.uid == 4649:
        if c.move.special:
            b.damage(u, v, u.maxhp//args[3], '百分比')
            label = '特殊攻击附伤'
        else:
            b.heal(u, u.maxhp//args[2], skill=False)
            label = '物理攻击回血'
    elif u.uid == 4163:
        levels = sum(n for n in u.stages.values() if n > 0)
        if not levels:
            return
        b.damage(u, v, levels*args[3], '固定')
        label = '能力提升附加固定伤害'
    else:
        return
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul, eid=mark.eid,
                      args=list(args), attack_damage=c.damage)
