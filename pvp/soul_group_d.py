"""Group D of the experimental roster. No global registration or data reads."""
from . import soul_group_d_early, soul_group_d_forms, soul_group_d_late, soul_group_d_middle


_GROUPS = (soul_group_d_early, soul_group_d_middle, soul_group_d_forms, soul_group_d_late)
_HANDLERS = {soul: module for module in _GROUPS for soul in module.MARKS}
MARKS = {soul: module.MARKS[soul] for soul, module in _HANDLERS.items()}


def _hook(b, u, name):
    mark = MARKS.get(u.soul)
    if (not mark or b.done or b.rules_version < 5 or not b.experimental or not u.trial_only
            or (u.uid, u.soul_eid) != mark[:2]):
        return
    roster_event = (name == 'initialize' or (name == 'team_after_turn' and u.soul == 1972)
                    or (name == 'status_attempt' and u.soul == 2038))
    if roster_event:
        if not 0 <= u.slot < len(b.teams[u.side]) or u is not b.teams[u.side][u.slot]:
            return
        if name == 'initialize' and (b.turn != 1 or u.entries):
            return
    elif u is not b.front(u.side):
        return
    if not u.hp and name not in ('defeated_at', 'defeated', 'leave', 'survive_damage', 'team_after_turn'):
        return
    if name in ('defeated_at', 'defeated') and (
            u.hp or u.reserve or u.temp['不触发遗愿'] or u.temp['主动退场']
            or u.out != (name == 'defeated') or (not u.out and not u.temp['已判被击败'])):
        return
    if name != 'leave' and u.memory['消逝']:
        return
    return getattr(_HANDLERS[u.soul], name, None)


def _phase(b, u, v, name, *payload):
    hook = _hook(b, u, name)
    if hook and v is b.enemy(u):
        return hook(b, u, v, *payload)


def initialize(b, u, v):
    _phase(b, u, v, 'initialize')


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


def team_after_turn(b, u, v):
    if u.soul == 1972:
        _phase(b, u, v, 'team_after_turn')


def defeated_at(b, u, v):
    _phase(b, u, v, 'defeated_at')


def defeated(b, u, v):
    _phase(b, u, v, 'defeated')


def leave(b, u, v, reason):
    _phase(b, u, v, 'leave', reason)


def enemy_entry(b, u, v):
    if v.hp:
        _phase(b, u, v, 'enemy_entry')


def action_end(b, u, v):
    _phase(b, u, v, 'action_end')


def selected(b, u, v, command, opposing_command):
    _phase(b, u, v, 'selected', command, opposing_command)


def purged(b, u, v, removed):
    if isinstance(removed, dict) and removed:
        _phase(b, u, v, 'purged', removed)


def reflect_status(b, u, v, status):
    return _phase(b, u, v, 'reflect_status', status)


def status_immunity(b, u, v, status):
    _phase(b, u, v, 'status_immunity', status)


def status_attempt(b, u, v, status, chance):
    """Enemy executing a non-reflected status clause, before the roll."""
    if (u.soul in (2038, 2144) and v.hp and not v.memory['消逝']
            and type(chance) in (int, float) and 0 <= chance <= 1):
        _phase(b, u, v, 'status_attempt', status, chance)


def immune(b, u, v, kind):
    return _phase(b, u, v, 'immune', kind)


def blocks_status(b, u, v, status):
    # 31ff41d. Reflection has already been considered. A pure query must
    # not consume other protections or count a separate immunity event.
    if status and u.soul in (2033, 2162):
        return bool(immune(b, u, v, '异常'))


def free_pp(b, u, v, mid):
    if mid in u.skills:
        return _phase(b, u, v, 'free_pp', mid)


def _current(c, user, target):
    return (not c.bonus and c.user is user and c.target is target
            and c.user_entry == user.entries and c.target_entry == target.entries)


def _packet(c, user, target):
    return c is None or (_current(c, user, target) and not c.missed and not c.invalid)


def use(b, u, v, c):
    if _current(c, u, v) and v.hp:
        _phase(b, u, v, 'use', c)


def opponent_use(b, u, v, c):
    if _current(c, v, u) and v.hp:
        _phase(b, u, v, 'opponent_use', c)


def on_attack(b, u, v, c):
    if b._current_attack(c, v, u):
        _phase(b, u, v, 'on_attack', c)


def damage_bonus(b, u, v, c):
    if v.hp and b._current_attack(c, u, v):
        return _phase(b, u, v, 'damage_bonus', c)


def extra_damage_bonus(b, u, v, kind):
    if kind in ('固定', '百分比'):
        return _phase(b, u, v, 'extra_damage_bonus', kind)


def before_extra_damage(b, u, v, kind, amount):
    if kind in ('固定', '百分比') and amount > 0:
        return _phase(b, u, v, 'before_extra_damage', kind, amount)


def incoming_damage(b, u, v, kind, amount, c):
    if (kind in ('攻击', '固定', '百分比') and amount > 0
            and _packet(c, v, u)):
        return _phase(b, u, v, 'incoming_damage', kind, amount, c)


def before_hp_loss(b, u, v, kind, amount, c):
    """Final amount after shields and sharing. Distinct from ordinary reductions."""
    if (kind in ('攻击', '固定', '百分比', '属性', '真实') and amount > 0
            and _packet(c, v, u)):
        return _phase(b, u, v, 'before_hp_loss', kind, amount, c)


def lethal_damage(b, u, v, kind, amount, c):
    """Central post-shield endpoint. No second before_hp_loss dispatch needed."""
    if amount >= u.hp > 0:
        return before_hp_loss(b, u, v, kind, amount, c)


def damage_immunity(b, u, v, kind, amount):
    if kind in ('攻击', '固定', '百分比', '属性') and amount > 0:
        _phase(b, u, v, 'damage_immunity', kind, amount)


def survive_damage(b, u, v, kind, loss):
    if kind in ('攻击', '固定', '百分比', '属性', '真实') and loss > 0 and not u.out:
        _phase(b, u, v, 'survive_damage', kind, loss)


def dealt_damage(b, u, v, kind, loss, c):
    if (kind in ('攻击', '固定', '百分比', '属性', '真实') and loss > 0
            and _packet(c, u, v)):
        _phase(b, u, v, 'dealt_damage', kind, loss, c)


def priority_bonus(b, u, mid):
    hook = _hook(b, u, 'priority_bonus')
    return hook(b, u, mid) if hook and mid in u.skills else 0


def _cast(b, c, name, *args):
    # A displacement can return the very same object, with a new entry number.
    # KO checks and lethal-attack reactions still need the original fallen target.
    u, v = c.user, c.target
    hook = _hook(b, u, name)
    # A use can still restore the attacker's cast-local flags after an expel.
    # The used hooks check target identity before touching the opponent.
    if (hook and not c.bonus and u.entries == c.user_entry
            and (name == 'used' or (v is b.enemy(u) and v.entries == c.target_entry))):
        hook(b, c, *args)


def prepare(b, c):
    if c.move.attack and c.target.hp and not (c.invalid or c.missed):
        _cast(b, c, 'prepare')


def after_attack(b, c):
    if c.move.attack and c.damage > 0 and not (c.invalid or c.missed):
        _cast(b, c, 'after_attack')


def used(b, c):
    _cast(b, c, 'used')


def opponent_used(b, u, c):
    hook = _hook(b, u, 'opponent_used')
    if hook and _current(c, b.enemy(u), u):
        hook(b, u, c)


def verdict(b, c, ko):
    _cast(b, c, 'verdict', ko)
