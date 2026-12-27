"""Rule-5 trial soulmarks, group B. Registration and _verified live upstream."""
from . import soul_group_b_early, soul_group_b_middle, soul_group_b_late, soul_group_b_tail


_PARTS = (soul_group_b_early, soul_group_b_middle, soul_group_b_late, soul_group_b_tail)
_BY_MARK = {sid: part for part in _PARTS for sid in part.MARKS}
MARKS = {sid: part.MARKS[sid] for sid, part in _BY_MARK.items()}


def _handler(b, u, phase):
    if (b.rules_version < 5 or not b.experimental or not u.trial_only or b.front(u.side) is not u
            or (u.memory['消逝'] and phase != 'leave')
            or (not u.hp and phase not in ('defeated', 'leave', 'survive_damage'))):
        return None
    part = _BY_MARK.get(u.soul)
    if part and (u.uid, u.soul_eid) == MARKS[u.soul][:2]:
        return getattr(part, phase, None)
    return None


def _phase(b, u, v, name, *payload):
    if v is b.enemy(u) and (callback := _handler(b, u, name)):
        return callback(b, u, v, *payload)


def enter(b, u, v):
    _phase(b, u, v, 'enter')


def start(b, u, v):
    _phase(b, u, v, 'start')


def finish(b, u, v):
    _phase(b, u, v, 'finish')


def after_turn(b, u, v):
    _phase(b, u, v, 'after_turn')


def turn_end(b, u, v):
    _phase(b, u, v, 'turn_end')


def action_end(b, u, v):
    _phase(b, u, v, 'action_end')


def defeated(b, u, v):
    if not u.hp and u.out and not u.reserve and not u.temp['不触发遗愿'] and not u.memory['消逝']:
        _phase(b, u, v, 'defeated')


def leave(b, u, v, reason):
    _phase(b, u, v, 'leave', reason)


def enemy_entry(b, u, v):
    if v.hp:
        _phase(b, u, v, 'enemy_entry')


def reflect_status(b, u, v, status):
    return _phase(b, u, v, 'reflect_status', status)


def boosts_cleared(b, u, v, removed):
    if removed:
        _phase(b, u, v, 'boosts_cleared', removed)


def purged(b, u, v, removed):
    if removed:
        _phase(b, u, v, 'purged', removed)


def incoming_damage(b, u, v, kind, amount, c):
    if (amount > 0 and (c is None or not c.bonus)
            and (kind != '攻击' or c is None or b._current_attack(c, v, u))):
        return _phase(b, u, v, 'incoming_damage', kind, amount, c)


def survive_damage(b, u, v, kind, loss, c):
    # This is the zero-HP window before survival passives, not a second
    # incoming_damage event. A shield or conversion can still stop the latter.
    if (loss > 0 and not u.hp and not u.out and not u.reserve and not u.memory['消逝']
            and not u.temp['不触发遗愿'] and not u.temp['主动退场'] and not (c and c.bonus)):
        _phase(b, u, v, 'survive_damage', kind, loss, c)


def pre_use(b, u, v, c):
    if (not c.bonus and v.hp and c.user is u and c.target is v
            and c.user_entry == u.entries and c.target_entry == v.entries):
        _phase(b, u, v, 'pre_use', c)


def damage_bonus(b, u, v, c):
    if v.hp and b._current_attack(c, u, v):
        return _phase(b, u, v, 'damage_bonus', c)


def opponent_use(b, u, v, c):
    if (not c.bonus and v.hp and c.user is v and c.target is u
            and c.user_entry == v.entries and c.target_entry == u.entries):
        _phase(b, u, v, 'opponent_use', c)


def on_attack(b, u, v, c):
    if b._current_attack(c, v, u):
        _phase(b, u, v, 'on_attack', c)


def priority_bonus(b, u, mid):
    if mid in u.skills and (callback := _handler(b, u, 'priority_bonus')):
        return callback(b, u, mid)
    return 0


def _current_target(b, c):
    return c.target is b.enemy(c.user) and c.target.entries == c.target_entry


def _attack(b, c, phase):
    if (c.move.attack and not c.bonus and not c.invalid and not c.missed and c.user_entry == c.user.entries
            and _current_target(b, c) and (callback := _handler(b, c.user, phase))):
        callback(b, c)


def prepare(b, c):
    if c.target.hp:
        _attack(b, c, 'prepare')


def after_attack(b, c):
    if c.damage > 0:
        _attack(b, c, 'after_attack')


def used(b, c):
    # A target can already be gone. Individual handlers still need to settle
    # the owner's counters and restore any cast-local damage modifiers.
    if not c.bonus and c.user_entry == c.user.entries and (callback := _handler(b, c.user, 'used')):
        callback(b, c)


def verdict(b, c, ko):
    if (not c.bonus and c.user_entry == c.user.entries and _current_target(b, c)
            and (c.bypass or not (c.invalid or c.missed))
            and (callback := _handler(b, c.user, 'verdict'))):
        callback(b, c, ko)


def opponent_used(b, u, c):
    if (not c.bonus and c.target is u and c.user is b.enemy(u) and c.target_entry == u.entries
            and c.user_entry == c.user.entries and (callback := _handler(b, u, 'opponent_used'))):
        callback(b, u, c)
