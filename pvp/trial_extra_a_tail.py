"""Additional rule-5 trial clauses verified against SeerAPI 4c7b35c4."""
from .trial_extra_e_common import feedback
from .trial_extra_i_common import active, arm


CLAUSES = {
    1134: ('iconHit', 'hit', {30814: (1,), 33471: (1,)}),
    1731: ('iconHit', ('hit', 'after_turn'), {28341: (3, 300, 1)}),
}
_MAPLE = '枫下祈愿已结算'


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1134:
        # Same feedback convention as 1289 and 1876. One actual transfer
        # suffices, even if a different stat is already at the lower cap.
        cleared, transferred = feedback(b, u, v)
        boosted = not transferred and b.change(u, args[0])
        return cleared or boosted
    if eid == 1731:
        # Glossaries 313 and 329. Even a slower cast can benefit this turn.
        return arm(b, u, c.id, eid, args[0])
    return False


def after_turn(b, u, v, sid, eid, args):
    if (eid != 1731 or not active(b, u, sid, eid) or u.temp[_MAPLE] or not v.hp
            or not (u.status or v.status or u.down or v.down)):
        return False
    u.temp[_MAPLE] = 1
    loss = b.damage(u, v, args[1], '固定')
    drained = b.pp(v, -args[2])
    return bool(loss or drained)
