"""Rule-5 trial sigils on the recipient, independent of the skill's annihilation."""
from .soul_group_c_common import active, members, recorder
from .soul_terms import _verified


STANCE = (4554, 2148, (1, 0),
          '两形态免疫，登场及切形态后下次攻击先制 +1、必中、穿免攻。选招命中附印，受击逐层判疲惫和吸取。对方未选技能时锁强化与回合',
          '免消除及吸取后的反向附印待拦截入口。同名锁定重叠、选招后才登场的免消除与高伤减层待核')
_STANCE_MARKS = {1764: STANCE}
_record = recorder(_STANCE_MARKS)


def selected(b, u, v, command, opposing_command):
    """Use the locked side choice, not a replacement's empty skill slot."""
    if (not active(b, u, _STANCE_MARKS) or b.enemy(u) is not v or not v.hp
            or not isinstance(opposing_command, str) or b.done):
        return
    u.temp['圣邪未选招'] = u.entries
    for key in ('锁强化', '锁回合'):
        if key not in u.effects:
            u.give(key, 1, removable=False)
            u.effects[key]._trial_soul = u.soul


def prevent_removal(b, u, v, kind, opponent_selected):
    """1764. Before removing a real effect and before the engine's lock test.

    The side may have changed its active unit since selecting a skill. A
    missing choice on the replacement must not license a reverse sigil.
    """
    if opponent_selected is None and u.entries and u.temp['圣邪未选招'] == u.entries:
        opponent_selected = False
    if (opponent_selected is not False or b.done or not active(b, u, _STANCE_MARKS)
            or b.enemy(u) is not v or not v.hp or v.memory['消逝']
            or u.memory['形态'] not in (0, 1)):
        return False
    if kind == '强化':
        if not u.up:
            return False
    elif kind == '回合':
        if not any(effect.removable for effect in u.effects.values()):
            return False
    else:
        return False
    lock = '锁'+kind
    if u.value(lock) and getattr(u.effects[lock], '_trial_soul', None) != u.soul:
        return False
    key = ('邪诲', '圣诰')[u.memory['形态']]
    if v.memory[key] < 3:
        v.memory[key] += 1
        _record(b, u, f'免疫{kind}消除或吸取，为对手附加{key}')
    else:
        _record(b, u, f'免疫{kind}消除或吸取，{key}已满')
    return True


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
