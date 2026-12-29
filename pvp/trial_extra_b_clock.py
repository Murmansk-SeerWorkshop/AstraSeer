"""Rules-5 B timers, reviewed against the 4c7b35c4 skill rows."""
from .oracle import draw as draw_statuses
from .catalog import STAGES
from .peak_terms import stage_change
from .trial_extra_a_common import inflict
from .trial_extra_b_middle import _STATUS_POOL
from .trial_extra_h_common import actual_use


CLAUSES = {
    86: ('iconHit', ('hit', 'opponent_use', 'opponent_used', 'leave'), {20605: (5,)}),
    126: ('iconHit', ('hit', 'turn_end'), {21149: (3, 1)}),
    678: ('iconHit', ('verdict', 'turn_end'), {37644: (2, 2, 1)}),
    771: ('iconHit', ('hit', 'used'), {24700: (3, 50)}),
    1028: ('iconHit', ('hit', 'turn_end'), {28739: (3, -2, 0, -2, 0, -2, -2, 3)}),
    1346: ('iconHit', ('hit', 'start'), {27019: (3, 50, 1, 1)}),
}
_TIMERS = {
    86: '闪避属性技能', 126: '回合末提升攻击速度', 678: '未击败后逐回合提升特攻',
    771: '使用攻击技能随机附异常', 1028: '逐回合弱化失败附伤', 1346: '回合初强化或弱化',
}
_SAVED = '圣洁原闪避率'


def hit(b, c, eid, args):
    # 27019 specifies turn start. The attribute skill 24700 cannot itself
    # be the attack, while 20605 can evade as long as the foe hasn't acted.
    later = eid in (771, 1346) or (eid == 86 and c.target.acted)
    c.user.give(_TIMERS[eid], args[0], c.id, later=later)
    return True


def verdict(b, c, eid, args, ko):
    # Glossary 327. Only the final verdict, after both sides' turn-end effects.
    if ko:
        return False
    c.user.give(_TIMERS[eid], args[0], c.id, later=True)
    return True


def turn_end(b, u, v, sid, eid, args):
    if u.value(_TIMERS[eid]) != sid:
        return False
    if eid == 126:
        return b.change(u, args[1], ('atk', 'spe'))
    if eid == 678:
        return b.change(u, args[2], (STAGES[args[1]],))  # skill_effect_param/2
    if eid == 1028 and v.hp:
        # As in 448, the vector is a single attempt. Partial success counts.
        return (b.change(v, *stage_change(args[1:7]))
                or bool(b.damage(u, v, v.maxhp//args[7], '百分比')))
    return False


def start(b, u, v, sid, eid, args):
    if u.value(_TIMERS[eid]) != sid:
        return False
    # Glossary 319 includes a failed raise even if the probability passed.
    if b.chance(args[1]/100) and b.change(u, args[2]):
        return True
    return bool(v.hp and b.change(v, -args[3]))


def used(b, u, v, sid, eid, args, c):
    # 24700 specifies using an attack, without a second hit requirement.
    if (u.value(_TIMERS[eid]) != sid or not v.hp or not actual_use(u, v, c)
            or not c.move.attack or not b.chance(args[1]/100)):
        return False
    return any([inflict(b, u, v, s) for s in draw_statuses(b, u, _STATUS_POOL)])


def _restore(u):
    if _SAVED not in u.temp:
        return False
    old = u.temp.pop(_SAVED)
    # Keep any later independent replacement or additive bonus.
    if u.temp['闪避'] < 1:
        return False
    value = u.temp['闪避'] - 1 + old
    if value:
        u.temp['闪避'] = value
    else:
        u.temp.pop('闪避', None)
    return True


def opponent_use(b, u, v, sid, eid, args, c):
    if not actual_use(v, u, c):
        return False
    # A previously interrupted use may have missed its opponent_used event.
    _restore(u)
    if (c.move.attack or c.move.sure or c.bypass or c.invalid or v.value('必中')
            or v.value('觉醒') or u.value(_TIMERS[eid]) != sid or u.temp['闪避'] >= 1):
        return False
    # Glossaries 312/419. The engine still checks active sure-hit grants
    # before consulting evasion. Never force a miss or invalidate the skill.
    u.temp[_SAVED] = u.temp['闪避']
    u.temp['闪避'] = 1
    c._trial_b86 = sid
    # A team sure-hit grant or a seal may still change the actual outcome.
    # Report only the final miss, once, in opponent_used.
    return False


def opponent_used(b, u, v, sid, eid, args, c):
    return (getattr(c, '_trial_b86', None) == sid and _restore(u)
            and c.missed and not c.invalid and not c.bypass)


def leave(b, u, v, sid, eid, args, reason):
    # reset_field clears the timer but preserves temp on a same-turn reentry.
    _restore(u)
    return False
