"""Reviewed post-attack branches of trial soulmarks. No standard soul dispatch."""
from dataclasses import dataclass

from .soul_terms import _verified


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
PARTIAL = {
    740: Partial(3425, 1024, (50, 300, 50, 50, 100, 1), _OSCAR+' 50%', _SEAL),
    1030: Partial(3425, 1328, (50, 300, 100, 50, 100, 1), _OSCAR+' 100%', _SEAL),
    881: Partial(3577, 1164, (2, 1, 280, 3, 100, 3, 150, 1),
                 '攻击伤害高于 280 时附加对手最大体力的 1/3 并在下回合封属，低于 280 时吸取 1/3 并在下回合必暴',
                 '光之惩戒形态与圣光祝福'),
    1017: Partial(3739, 1315, (50, 1, 3, 300, 300, 300, 1),
                  '攻击伤害高于 300 时吸取 300 点体力，低于 300 时下回合必暴', '重生、阵亡响应与苍茫树海'),
}


def after_attack(b, c):
    """Model positive attack damage only. Zero-damage cases await live review."""
    u, v = c.user, c.target
    if not u.trial_only or not u.hp or not c.move.attack or c.invalid or c.missed or c.damage <= 0:
        return
    mark = PARTIAL.get(u.soul)
    if not mark or (u.uid, u.soul_eid) != (mark.owner, mark.eid):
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
    else:
        return
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul, eid=mark.eid,
                      args=list(args), attack_damage=c.damage)
