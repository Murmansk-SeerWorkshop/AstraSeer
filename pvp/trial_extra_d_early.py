"""Rule 5. Earlier D clauses that need an equipped listener as well as a hit."""
from .catalog import STAGES, parts
from .terms import combat, status_name
from .trial_extra_a_common import inflict


CLAUSES = {
    (27554, 166, (3, 5, 100, -2)): ('hit', 'opponent_use'),
    (22585, 187, (5, 3)): ('hit', 'opponent_use'),
    (24299, 187, (3, 3)): ('hit', 'opponent_use'),
    (22637, 406, (5, 100, 150)): ('hit', 'on_attack'),
    (37559, 524, (3, 3)): ('hit', 'defeated'),
    (27523, 613, (5, 3)): ('hit', 'opponent_use'),
    (28647, 702, (2,)): ('hit', 'used'),
    (29050, 702, (2,)): ('hit', 'used'),
    (37558, 727, ()): ('hit', 'turn_end', 'leave'),
    (29160, 783, (3, 3)): ('hit', 'boosts_cleared'),
    (37000, 818, ()): ('prepare', 'hit', 'after_damage'),
    (25939, 1085, (3, 300, 300)): ('hit', 'after_damage'),
    (25513, 1181, (3, 80, 20, 1)): ('hit', 'used'),
}
_KEYS = {
    166: '对手属性降命中', 187: '对手属性回血', 406: '受击定额回复',
    524: '被击败疲惫', 613: '火系攻击无效', 702: '暴击回满',
    783: '失强附伤', 1085: '荒芜之界附伤', 1181: '随招失明或弱化',
}
_LOSS_ENTRY, _LOSS = '逆流龙叹入场', '逆流龙叹承伤'
_RESPONDING = '荒芜之界附伤中'


def _current(user, target, c):
    return (c is not None and not c.bonus and c.user is user and c.target is target
            and c.id in user.skills and c.user_entry == user.entries
            and c.target_entry == target.entries)


def turn_end(b, u, v, sid, eid, args):
    # 330: observe this unit's end-of-turn stages, before after_turn and KO.
    # No activation or combat change until a later second-moving hit.
    if eid == 727:
        u.marks['归星化魄'] = dict(sid=sid, entry=u.entries, turn=u.turn, stages=u.stages.copy())
    return False


def leave(b, u, v, sid, eid, args, reason):
    # Field history must not remain visible on the bench or after reentry.
    u.marks.pop('归星化魄', None)
    return False


def after_damage(b, u, v, sid, eid, args, kind, loss, c, reflected):
    # Helper 169. Unqualified damage means attack damage. Observe actual
    # loss after protection, excluding immunity, conversion and zero HP loss.
    if (kind != '攻击' or not u.hp or not v.hp or type(loss) is not int or loss <= 0
            or (c is not None and (not _current(v, u, c) or not b._current_attack(c, v, u)))):
        return False
    if eid == 818 and not reflected:
        # Glossaries 409, 412. Observe only, before this turn's action. The
        # turn-local counters survive a forced return, so bind the entry too.
        if u.temp[_LOSS_ENTRY] != u.entries:
            u.temp[_LOSS_ENTRY] = u.entries
            u.temp[_LOSS] = 0
        u.temp[_LOSS] += loss
        return False
    if (eid != 1085 or u.value(_KEYS[eid]) != sid or loss >= args[1]
            or u.temp[_RESPONDING]):
        return False
    # Tag 60828. The new fixed packet is not itself a reflection.
    u.temp[_RESPONDING] = 1
    try:
        return bool(b.damage(u, v, args[2], '固定', reason='荒芜之界'))
    finally:
        u.temp.pop(_RESPONDING, None)


def prepare(b, c, eid, args):
    u = c.user
    if eid != 818 or u.temp[_LOSS_ENTRY] != u.entries or not u.temp[_LOSS]:
        return False
    # Freeze before this attack can itself cause HP loss.
    c._trial_818 = (u.turn, u.temp[_LOSS])
    return True


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if not u.hp or not _current(u, v, c):
        return False
    if eid == 727:
        old = u.marks.get('归星化魄')
        if (c.first or not old or old['sid'] != c.id or old['turn'] != u.turn-1
                or old['entry'] != u.entries or old['stages'] == u.stages):
            return False
        u.stages.update(old['stages'])
        return True
    if eid == 818:
        # Same 51801 feedback group as 580 and 855. Spend before dispatch.
        if b.rules_version >= 11 and not c.move.attack and u.temp[_LOSS_ENTRY] == u.entries:
            turn, amount = u.turn, u.temp[_LOSS]
        else:
            turn, amount = c.__dict__.pop('_trial_818', (None, 0))
        return bool(turn == u.turn and v.hp and amount and b.damage(
            u, v, amount, '百分比', reflected=True, reason='逆流龙叹'))
    # 313. 702 explicitly starts next turn. 1181 includes this use, as on
    # 1255. The remaining timers extend when the opponent has already acted.
    u.give(_KEYS[eid], args[0], c.id, later=eid == 702, missed_window=eid != 1181 and v.acted)
    return True


def opponent_use(b, u, v, sid, eid, args, c):
    # 476. A use occurs before accuracy and invalidation, even for a miss.
    if not _current(v, u, c) or u.value(_KEYS[eid]) != sid:
        return False
    if c.move.attack:
        # skill_effect_param 22 points to element_type 3 (fire).
        # As in H's veto, let a prior ban spend its own charge. Setting
        # c.invalid first would short-circuit the engine's 技能无效 check.
        if (eid == 613 and not c.invalid and not v.value('技能无效') and not v.charges['技能无效']
                and not v.value('封攻') and not v.charges['封攻']
                and combat()['elements'][str(args[1])] in parts(c.move.element)):
            c.invalid = True
            return True
    elif eid == 166:
        return b.chance(args[2]/100) and b.change(v, args[3], (STAGES[args[1]],))
    elif eid == 187:
        return bool(b.heal(u, u.maxhp//args[1]))
    return False


def on_attack(b, u, v, sid, eid, args, c):
    # 466. Once per landed attack, even with several segments or zero loss.
    return (eid == 406 and u.value(_KEYS[eid]) == sid and _current(v, u, c)
            and c.move.attack and not c.invalid and not c.missed
            and b.chance(args[1]/100) and bool(b.heal(u, args[2])))


def defeated(b, u, v, sid, eid, args):
    # Same KO gate as 37559's preceding 587. Consume before status callbacks.
    if (eid != 524 or u.due_value(_KEYS[eid]) != sid or u.hp or u.reserve or not v.hp
            or u.temp['主动退场'] or u.temp['不触发遗愿'] or u.memory['消逝']):
        return False
    u.consume_due(_KEYS[eid])
    return b.inflict(u, v, '疲惫', args[1], later=True)


def boosts_cleared(b, u, v, sid, eid, args, removed):
    # 434. Removing boosts by stealing them reports the same single event.
    return (eid == 783 and u.value(_KEYS[eid]) == sid and v.hp > 0
            and any(key in STAGES and n > 0 for key, n in removed.items())
            and bool(b.damage(u, v, v.maxhp//args[1], '百分比')))


def used(b, u, v, sid, eid, args, c):
    if not _current(u, v, c) or u.value(_KEYS[eid]) != sid:
        return False
    if eid == 702:
        return bool(c.move.attack and c.crit and not c.invalid and not c.missed
                    and b.heal(u, u.maxhp))
    if eid == 1181 and v.hp:
        # 319. A resisted, reflected or converted status also takes the fallback.
        return (inflict(b, u, v, status_name(args[2]), chance=args[1]/100)
                or b.change(v, -args[3]))
    return False
