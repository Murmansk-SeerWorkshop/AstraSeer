"""Optional trial soulmarks for group A. Registration belongs to trial_souls."""
from . import soul_group_a_early, soul_group_a_middle, soul_group_a_late, soul_group_a_tail
from .soul_group_a_roster import members


_GROUPS = (soul_group_a_early, soul_group_a_middle, soul_group_a_late, soul_group_a_tail)
_OWNERS = {sid: group for group in _GROUPS for sid in group.MARKS}
MARKS = {sid: group.MARKS[sid] for sid, group in _OWNERS.items()}


def _handler(b, u, phase):
    """Dispatch by soul ID, never by a possibly shared owner or EID alone."""
    mark = MARKS.get(u.soul)
    if (not mark or b.rules_version != 5 or not b.experimental or not u.trial_only or u.memory['消逝']
            or (u.uid, u.soul_eid) != mark[:2]):
        return
    if phase in ('initialize', 'team_entry', 'after_heal'):
        if u not in members(b, u.side):
            return
    elif u is not b.front(u.side):
        return
    if not u.hp and phase not in ('defeated', 'leave', 'team_entry', 'after_heal'):
        return
    return getattr(_OWNERS[u.soul], phase, None)


def _phase(b, u, v, phase, *payload):
    handler = _handler(b, u, phase)
    if handler and v is b.enemy(u):
        return handler(b, u, v, *payload)


def initialize(b, u, v):
    _phase(b, u, v, 'initialize')


def team_entry(b, u, v, entrant):
    # A defeated 849 still belongs to the roster. Its own entry is handled
    # by enter, and the benefit must never follow an opposing replacement.
    if u.soul == 849 and entrant is b.front(u.side) and entrant is not u:
        _phase(b, u, v, 'team_entry', entrant)


def defeated(b, u, v):
    if (not u.hp and u.out and not u.reserve and not u.memory['消逝']
            and not u.temp['不触发遗愿']):
        _phase(b, u, v, 'defeated')


def post_ko(b, u, v):
    # Glossary 414. The opposing owner's 413 must have finished first.
    if u.soul == 574 and not v.hp and v.out and not v.reserve:
        _phase(b, u, v, 'post_ko')


def leave(b, u, v, reason):
    _phase(b, u, v, 'leave', reason)


def after_extra_damage(b, u, v, kind, loss):
    if kind in ('固定', '百分比') and loss > 0:
        _phase(b, u, v, 'after_extra_damage', kind, loss)


def after_heal(b, u, v, target, gain):
    # 470 can survive its source's departure. The healed member need not be
    # the current front, but must still belong to the opposing roster.
    if (u.soul == 1985 and gain > 0 and target.hp and target.side != u.side
            and target.memory['留魂之蛊'] and target in members(b, 1-u.side)):
        _phase(b, u, v, 'after_heal', target, gain)


def blocks_opponent_heal(b, u, v):
    return bool(u.soul == 849 and _phase(b, u, v, 'blocks_opponent_heal'))


def incoming_damage(b, u, v, kind, amount, c):
    if kind in ('攻击', '固定', '百分比') and amount > 0:
        return _phase(b, u, v, 'incoming_damage', kind, amount, c)


def lethal_damage(b, u, v, kind, amount, c):
    if amount >= u.hp > 0 and kind in ('攻击', '固定', '百分比', '真实', '属性'):
        return _phase(b, u, v, 'lethal_damage', kind, amount, c)


def shield_broken(b, u, v, kind):
    _phase(b, u, v, 'shield_broken', kind)


def boosts_cleared(b, u, v, removed):
    if removed:
        _phase(b, u, v, 'boosts_cleared', removed)


def blocks_status(b, u, v, status):
    # status_immunity is an after-the-fact notification, not a veto.
    return bool(_phase(b, u, v, 'blocks_status', status))


def reflect_extra_damage(b, u, v, kind):
    # The engine filters silent and reflected packets before this decision.
    return bool(_phase(b, u, v, 'reflect_extra_damage', kind))


def enter(b, u, v):
    _phase(b, u, v, 'enter')


def start(b, u, v):
    _phase(b, u, v, 'start')


def finish(b, u, v):
    _phase(b, u, v, 'finish')


def turn_end(b, u, v):
    _phase(b, u, v, 'turn_end')


def after_turn(b, u, v):
    _phase(b, u, v, 'after_turn')


def priority_bonus(b, u, mid):
    handler = _handler(b, u, 'priority_bonus')
    return handler(b, u, mid) if handler and mid in u.skills else 0


def _same_pair(b, c):
    # An expelled unit can return to the very same slot during a cast.
    return (c.user is b.front(c.user.side) and c.user.entries == c.user_entry
            and c.target is b.enemy(c.user) and c.target.entries == c.target_entry)


def use(b, u, v, c):
    # Glossary 476. These are actual uses, before accuracy or invalidation.
    if c.user is u and c.target is v and v.hp and not c.bonus and _same_pair(b, c):
        _phase(b, u, v, 'use', c)


def opponent_use(b, u, v, c):
    if c.user is v and c.target is u and v.hp and not c.bonus and _same_pair(b, c):
        _phase(b, u, v, 'opponent_use', c)


def on_attack(b, u, v, c):
    if b._current_attack(c, v, u):
        _phase(b, u, v, 'on_attack', c)


def before_impact(b, u, v, c):
    if (u.soul == 1718 and c.user is u and c.target is v and v.hp and not c.bonus
            and not c.invalid and not c.missed and _same_pair(b, c)):
        _phase(b, u, v, 'before_impact', c)


def damage_bonus(b, u, v, c):
    if v.hp and b._current_attack(c, u, v):
        return _phase(b, u, v, 'damage_bonus', c)


def prepare(b, c):
    handler = _handler(b, c.user, 'prepare')
    if handler and c.target.hp and b._current_attack(c, c.user, c.target):
        handler(b, c)
        if c.user.soul in (849, 1756):
            # The standalone engine at 13c2dda does not query group bonuses.
            # Keep that engine's modifier local to the cast, never the turn.
            from . import trial_effects
            if not hasattr(trial_effects, 'events') and not hasattr(c, '_a_prior_bonus'):
                c._a_prior_bonus = c.user.temp['增伤']
                c.user.temp['增伤'] += damage_bonus(b, c.user, c.target, c) or 0


def after_attack(b, c):
    handler = _handler(b, c.user, 'after_attack')
    if handler and c.damage > 0 and b._current_attack(c, c.user, c.target):
        handler(b, c)


def used(b, c):
    # A use can be invalid or displace the foe. The owner's counters and
    # cast-local cleanup still run. Targeted effects check the foe's entry.
    if hasattr(c, '_a_prior_bonus'):
        c.user.temp['增伤'] = c.__dict__.pop('_a_prior_bonus')
    handler = _handler(b, c.user, 'used')
    if handler and not c.bonus and c.user.entries == c.user_entry:
        handler(b, c)


def opponent_used(b, u, c):
    handler = _handler(b, u, 'opponent_used')
    if handler and c.target is u and not c.bonus and _same_pair(b, c):
        handler(b, u, c)


def verdict(b, c, ko):
    handler = _handler(b, c.user, 'verdict')
    if handler and not c.bonus and _same_pair(b, c):
        handler(b, c, ko)
