"""Additional rule-5 trial clauses verified against SeerAPI 4c7b35c4."""
from .trial_extra_e_common import feedback
from .trial_extra_i_common import active, arm


CLAUSES = {
    1134: ('iconHit', 'hit', {30814: (1,), 33471: (1,)}),
    1731: ('iconHit', ('hit', 'after_turn'), {28341: (3, 300, 1)}),
    1812: ('iconHit', 'hit', {35914: ()}),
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
    if eid == 1812 and u.hp and not u.reserve and not b.done and not b.pending:
        grant = getattr(b, 'grant_successor_first_move', None)
        if not grant:
            return False  # Never charge the full cost without the grant API.
        # The cost applies even with no successor. Like 707, the engine
        # checks the retired front and binds the grant to the next entrant.
        b.sacrifice(u)
        grant(u)
        return True
    return False


def after_turn(b, u, v, sid, eid, args):
    if (eid != 1731 or not active(b, u, sid, eid) or u.temp[_MAPLE] or not v.hp
            or not (u.status or v.status or u.down or v.down)):
        return False
    u.temp[_MAPLE] = 1
    loss = b.damage(u, v, args[1], '固定')
    drained = b.pp(v, -args[2])
    return bool(loss or drained)
