"""Rules-5 C clauses with an action boundary or a secondary combat event."""
from .peak_terms import stage_change
from .terms import status_name
from .trial_extra_c_common import MALE
from .trial_extra_i_common import acted, active, arm, key


RULES = {
    523: ('iconHit', ('hit', 'action_end'), {15939: (0, 0, 1, 0, 0, 0)}),
    563: ('iconHit', ('hit', 'after_attack'), {29230: (2,)}),
    600: ('iconHit', ('before_damage', 'hit'), {33891: (1, 100, 50, 7)}),
    690: ('iconHit', ('hit', 'boosts_cleared'), {23771: (3,), 28294: (3,)}),
    724: ('iconHit', ('hit', 'on_attack'), {28882: (4, 50, 1)}),
    764: ('iconHit', ('hit', 'opponent_use'), {25783: (4, 3)}),
    967: ('iconHit', ('hit', 'action_end'), {33994: (35,)}),
}


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid in (523, 967):
        # This is part of the current action, not a purgeable turn effect.
        u.temp[key(c.id, eid)] = (u.entries, v.slot, v.entries)
        return True
    if eid in (563, 690):
        # 29230 is a status move. As with 417, attack benefits start next
        # turn. 690 explicitly says 下3回合 and uses no legacy passive.
        return arm(b, u, c.id, eid, args[0], later=True)
    if eid == 600:
        # Param 5 index 1 is male. Only the other branch rolls at hit.
        return v.uid not in MALE and b.inflict(u, v, status_name(args[3]), chance=args[2]/100)
    if eid in (724, 764):
        return arm(b, u, c.id, eid, args[0], later=acted(v))
    return False


def action_end(b, u, v, sid, eid, args):
    pending = u.temp.pop(key(sid, eid), None)
    if not pending or pending[0] != u.entries:
        return False
    if eid == 523:
        return b.change(u, *stage_change(args))
    # Glossary 437. Read current defenses only for the original target.
    if eid == 967 and pending[1:] == (v.slot, v.entries) and v.hp:
        total = v.stat('def') + v.stat('spd')
        return bool(b.damage(u, v, total*args[0]//100, '百分比'))
    return False


def after_attack(b, u, v, sid, eid, args, c):
    return (eid == 563 and c.move.special and c.damage > 0 and active(b, u, sid, eid)
            and b.inflict(u, v, '烧伤'))


def before_damage(b, u, v, sid, eid, args, c):
    if v.uid not in MALE:
        return False
    # Helper 174. Only for 33891, the ordinary rate query is read-only. Add
    # to its existing factor after the veto and leave extra factors alone.
    from .attack_rules import damage_bonus
    rate = damage_bonus(b, c, u.value('增伤') + u.temp['增伤'])
    if '星赐' in u.status:
        rate += .3
    c.multiplier = c.multiplier / (1 + rate) * (1 + rate + args[1]/100)
    return True


def boosts_cleared(b, u, v, sid, eid, args, removed):
    if eid != 690 or not removed or not active(b, u, sid, eid):
        return False
    # A move that cleared boosts on hit already passed its invalidation
    # check, but acted is set only after the move finishes.
    v.give('封属', 1, missed_window=acted(v))
    return True


def on_attack(b, u, v, sid, eid, args, c):
    # Glossary 466: one landed attack, including zero attack HP loss.
    return (eid == 724 and active(b, u, sid, eid) and b.chance(args[1]/100)
            and bool(b.heal(u, u.maxhp//args[2])))


def opponent_use(b, u, v, sid, eid, args, c):
    # Same added damage tag 60828 as 703. Only the skill category differs.
    return (eid == 764 and c.move.attack and active(b, u, sid, eid)
            and bool(b.damage(u, v, v.maxhp//args[1], '百分比')))
