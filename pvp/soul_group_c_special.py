"""Rule-5 trial sigils on the recipient, independent of the skill's annihilation."""
from .soul_group_c_common import members, recorder
from .soul_terms import _verified


STANCE = (4554, 2148, (1, 0),
          '两形态免疫，登场及切形态后下次攻击先制 +1、必中、穿免攻。选招命中附印，自身命中时逐层判圣诰疲惫和邪诲吸取',
          '未选招的免消除与吸取、反向附印、队友触发与高伤减层待核。切形态及湮灭由技能负责')
_record = recorder({1764: STANCE})


def marked_attack(b, u, v, c):
    """u bears the marks, v landed the attack. Call once after the whole cast.

    1764 calls this before adding its own on-hit layer. Other attackers require
    a recipient event in the engine, including when the recipient is standard.
    Glossaries 234, 235 and 466 refer to a hit, not a positive damage segment.
    """
    if (b.rules_version != 5 or not b.experimental or b.done or not u.hp or not v.hp
            or u.memory['消逝'] or v.memory['消逝'] or not b._current_attack(c, v, u)
            or c.id not in v.skills or getattr(c, '_sigils_checked', False)):
        return
    owner = next((p for p in members(b, v.side) if p.trial_only and p.soul == 1764
                  and (p.uid, p.soul_eid) == STANCE[:2]), None)
    if owner is None:
        return
    _verified(1764, STANCE[1], STANCE[2])
    c._sigils_checked = True
    # Keep total stacks intact. Skill-side annihilation subtracts the already
    # tried stacks first. Never erase a count on a switch or a failed roll.
    for mark in ('圣诰', '邪诲'):
        used = mark + '已触发'
        total, spent = u.memory[mark], u.memory[used]
        if not 0 <= spent < total <= 3:
            continue
        for _ in range(total - spent):
            if not u.hp or not v.hp or not b._current_attack(c, v, u):
                return
            u.memory[used] += 1
            if mark == '圣诰':
                b.inflict(v, u, '疲惫', chance=.7)
            elif c.damage:
                b.drain(v, u, c.damage*70//100, '百分比', skill=False)
            _record(b, owner, f'{mark}受击判定 {u.memory[used]}/{total}')
