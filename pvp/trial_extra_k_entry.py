"""Victories and the opposing replacement, SeerAPI 326, 327, 386 and 411."""
from .trial_extra_k_basics import inflict


CASES = {
    698: {37914: (100, 23)},
    934: {36131: (2, 2)},
    1090: {35846: (1,), 37340: (2,)},
    1780: {35743: (8, 5, 2, 2, 1000)},
    2027: {36670: (2,)},
    2162: {37392: (22,), 38173: (22,)},
}
PHASES = {
    698: ('hit', 'verdict', 'enemy_entry'),
    934: ('verdict', 'enemy_entry'),
    1090: ('verdict', 'enemy_entry'),
    2027: ('verdict', 'enemy_entry'),
    2162: ('hit', 'after_turn', 'enemy_entry'),
}


def _key(sid, eid):
    return f'击败后继{sid}/{eid}'


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1780:
        loss, shield, uses, priority, cap = args
        party = b.party[u.side]
        if not u.hp or u.reserve or '后继技能强化' in party:
            return False
        b.sacrifice(u)
        if v.hp >= loss:
            b.set_hp(v, v.hp-v.hp//loss, '扣除体力', src=u)
        if b.choices(u.side):
            party['后继护盾'] = party.get('后继护盾', 0) + min(cap, v.maxhp//shield)
            # Same use counter as 707 (c4952c0), without its damage bonus.
            party.update(后继技能强化=uses, 后继技能先制=priority, 后继攻击倍率=1)
        return True
    # Like 1040, the ailment must respect the restriction on the actual cast,
    # which the engine clears before verdict. A blocked refresh leaves an
    # earlier, successful 2162 intact.
    if eid == 698:
        c.__dict__['_trial_698_allowed'] = not u.temp['限制攻效']
        return False
    if u.temp['限制攻效']:
        return False
    u.charges[_key(c.id, eid)] = 1
    return True


def verdict(b, c, eid, args, ko):
    u, v = c.user, c.target
    key = _key(c.id, eid)
    if eid == 698 and not c.__dict__.pop('_trial_698_allowed', False):
        return False
    if not ko or v.hp or v.reserve or v.temp['主动退场'] or b.enemy(u) is not v:
        return False
    u.charges[key] = 1
    v.temp[key] = u.turn + 1
    return True


def after_turn(b, u, v, sid, eid, args):
    # 2162 can mature on another skill or on end-of-turn damage. Bind the
    # current opponent before defeat resolution, without predicting a KO.
    key = _key(sid, eid)
    if u.charges[key]:
        v.temp[key] = u.turn + 1
    return False


def enemy_entry(b, u, v, sid, eid, args):
    key = _key(sid, eid)
    slot = b.previous[v.side]
    if slot is None or not u.charges[key]:
        return False
    fallen = b.teams[v.side][slot]
    # On replacement both fronts already own the incoming turn. The outgoing
    # body's turn-local record survives reset_field, unlike its charges.
    if (not fallen.out or fallen.hp or fallen.temp['主动退场']
            or not fallen.temp['已判被击败'] or fallen.temp[key] != u.turn):
        return False
    u.spend(key)  # Once even if immunity, reflection or empty PP stops it.
    if eid == 934:
        v.give('降先制', *args)
    elif eid == 1090:
        v.give('攻击失效', *args)
    elif eid == 2027:
        return bool(b.pp(v, -args[0]))
    else:
        return inflict(b, u, v, args[0] if eid == 698 else 100, args[-1])
    return True
