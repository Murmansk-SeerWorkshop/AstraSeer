"""Versioned trial soulmark branches. No standard soul dispatch."""
from dataclasses import dataclass, replace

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


def partial_for(rules_version):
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


def priority_bonus(b, u, mid):
    """Pure query. Priority is also requested when displaying available moves."""
    if b.rules_version < 3 or u.uid not in (3577, 4605) or mid not in u.skills:
        return 0
    mark = _mark(b, u)
    if not mark:
        return 0
    args = _verified(u.soul, mark.eid, mark.expected)
    if u.uid == 3577:
        return args[1]  # Soul 881, glossary 436: all moves, including status.
    turns, step = args[2:4]
    return b.turn//turns * step


def prepare(b, c):
    """Apply standing soul bonuses before move-specific power modifiers."""
    u = c.user
    if u.uid not in (4605, 4732) or not c.move.attack or c.invalid or c.missed:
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
    else:
        bonus = _teammates(b, u) * args[1]
        if not bonus:
            return
        c.multiplier *= 1 + bonus/100
        label = f'攻击伤害额外提升 {bonus}%'
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul, eid=mark.eid,
                      args=list(args), power=c.power, multiplier=c.multiplier)


def after_attack(b, c):
    """Model positive attack damage only. Zero-damage cases await live review."""
    u, v = c.user, c.target
    if not c.move.attack or c.invalid or c.missed or c.damage <= 0:
        return
    mark = _mark(b, u)
    if not mark or u.uid == 4605:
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
    else:
        return
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul, eid=mark.eid,
                      args=list(args), attack_damage=c.damage)
