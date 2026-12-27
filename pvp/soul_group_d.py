"""Group D of the experimental roster. No global registration or data reads."""
from . import soul_group_d_early, soul_group_d_forms, soul_group_d_late, soul_group_d_middle


_GROUPS = (soul_group_d_early, soul_group_d_middle, soul_group_d_forms, soul_group_d_late)
_HANDLERS = {soul: module for module in _GROUPS for soul in module.MARKS}
MARKS = {soul: module.MARKS[soul] for soul, module in _HANDLERS.items()}


def _hook(b, u, name):
    mark = MARKS.get(u.soul)
    if (mark and b.rules_version >= 5 and b.experimental and u.trial_only and u.hp
            and u is b.front(u.side) and (u.uid, u.soul_eid) == mark[:2]):
        return getattr(_HANDLERS[u.soul], name, None)


def _phase(b, u, v, name):
    hook = _hook(b, u, name)
    if hook and v is b.enemy(u):
        hook(b, u, v)


def enter(b, u, v):
    _phase(b, u, v, 'enter')


def start(b, u, v):
    _phase(b, u, v, 'start')


def finish(b, u, v):
    _phase(b, u, v, 'finish')


def after_turn(b, u, v):
    _phase(b, u, v, 'after_turn')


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
    if (hook and u.entries == c.user_entry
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
    if (hook and c.target is u and c.target_entry == u.entries
            and c.user is b.enemy(u) and c.user.entries == c.user_entry):
        hook(b, u, c)


def verdict(b, c, ko):
    _cast(b, c, 'verdict', ko)
