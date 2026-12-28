"""Fast path for trusted Arena observations. External reports always use reports.encode_report.

Each side gets only its roster and Public.seen. No opposing Unit crosses this boundary.
The immutable templates below contain only fields keyed by value. Every step gets fresh
output storage, including terminal rows and the empty slots of a short team.
"""
from functools import lru_cache
from operator import itemgetter

from ..catalog import STAGES, scaled, skill
from ..items import remaining
from ..state import CONTROL
from .actions import ITEM_IDS
from .observation import ENTITY, MOVE, PANEL, RESIST, WIDTH, unpack
from .reports import _health, _skill, _write_unit

CONTROL_NAMES = frozenset(CONTROL)
_STAGE_VALUES = itemgetter(*STAGES)
_PANEL_VALUES = itemgetter(*PANEL)


@lru_cache(maxsize=2048)
def _template(uid, element, target, lead, mids, private):
    """Only the species, form, visible moves and type matchup are static."""
    import numpy as np

    parts = unpack(np.zeros(WIDTH, dtype=np.float32))
    unit = dict(uid=uid, element=element, lead=lead, stages=dict.fromkeys(STAGES, 0), status=())
    if private:
        unit.update(hp=0, max=1, reserve_hp=0, shield=0, cover=0,
                    skills=[dict(id=mid, pp=0) for mid in mids])
    else:
        unit.update(pct=0., revealed=mids)
    slot = 0 if private else 6
    _write_unit(parts, slot, unit, False, target)
    metadata = ()
    if private:
        parts[1][slot, -5:-3] = 1  # Arena supplies full panel and resistances.
        # Keep the unrounded proxy until the current attack stage has been applied.
        moves = (skill(uid, mid) for mid in mids)
        metadata = tuple((m.id, max(1, m.pp), _skill(m, element, target)[1]) for m in moves)
    return b''.join(a[slot:slot+1].tobytes() for a in parts[:4]), metadata


@lru_cache(maxsize=512)
def _stats(panel, resist):
    import numpy as np
    values = dict(resist)
    return np.asarray((panel[0]/1200, *(x/600 for x in panel[1:]),
                       *(values.get(k, 0)/100 for k in RESIST)), dtype=np.float32).tobytes()


@lru_cache(maxsize=1024)
def _levels(stages):
    return tuple(x/6 for x in stages)


@lru_cache(maxsize=512)
def _bounds(hits):
    return _health({'hits': hits}, False)[1]


def _private(index, u, active, target, last):
    source, metadata = _template(u.uid, u.element, target, u.lead, tuple(u.skills), True)
    stages = _STAGE_VALUES(u.stages)
    panel = _PANEL_VALUES(u.base)
    atk = scaled(panel[1] + (100 if u.lead == '钺' else 0), stages[0])/600
    spa = scaled(panel[3], stages[2])/600
    private = (panel, u.resist, u.pp, metadata, atk, spa)
    return (index, source, active, u.hp, u.maxhp, u.maxhp, u.maxhp, u.reserve.hp if u.reserve else 0,
            u.shield, u.cover, not CONTROL_NAMES.isdisjoint(u.status), '沉默' in u.status,
            len(u.status), last, stages, private)


def _public(index, seen, active, target, last):
    mids = tuple(seen.moves)
    if last and last not in mids:
        mids += (last,)
    source, _ = _template(seen.uid, seen.element, target, seen.lead, mids, False)
    lo, hi = _bounds(tuple(seen.hits)) if seen.hits else (0, 0)
    return (index, source, active, seen.hp, 0, lo, hi, 0, 0, 0,
            not CONTROL_NAMES.isdisjoint(seen.status), '沉默' in seen.status,
            len(seen.status), last, seen.stages, None)


def _view(b, side, commands):
    pub = b.public
    other = 1-side
    enemies = pub.seen[other]
    foe = pub.active[other]
    target = enemies[foe].element
    own = b.teams[side]
    front = b.index[side]
    rows = [_private(i, u, i == front, target, pub.last.get((side, u.uid), 0))
            for i, u in enumerate(own)]
    rows.extend(_public(i+6, seen, uid == foe, own[front].element, pub.last.get((other, uid), 0))
                for i, (uid, seen) in enumerate(enemies.items()))
    order = 0
    if len(pub.casts) == 2:
        (first, a), (second, c) = pub.casts
        if first != second and a == c:
            order = 1 if first == side else -1
    stock = remaining(b, side)
    context = (b.turn/50, bool(b.pending), commands[0] == 'wait', order,
               pub.loss[side], pub.loss[other], pub.immune[side], pub.immune[other],
               pub.applied[side], pub.applied[other], pub.failed[side], pub.failed[other],
               sum(r[3] > 0 for r in rows[:len(own)])/6, len(enemies)/6,
               sum(row.hp == 0 for row in enemies.values())/6,
               *(stock[key]/10 for key in ITEM_IDS), *(1 for _ in ITEM_IDS),
               *(pub.last_item[s] == key for s in (side, other) for key in ITEM_IDS))
    return tuple(rows), context, tuple(cmd is not None for cmd in commands)


def _python(view):
    import numpy as np
    row = np.zeros(WIDTH, dtype=np.float32)
    ids, entities, skills, moves, context, mask = unpack(row)
    records, global_values, legal = view
    context[:] = global_values
    mask[:] = legal
    for (i, blob, active, hp, cap, lo, hi, reserve, shield, cover,
         controlled, silent, count, last, stages, private) in records:
        base = np.frombuffer(blob, dtype=np.float32)
        ids[i] = base[0]
        unit = entities[i]
        unit[:] = base[1:1+len(ENTITY)]
        skills[i] = base[1+len(ENTITY):6+len(ENTITY)]
        moves[i] = base[6+len(ENTITY):].reshape(5, len(MOVE))
        fraction = (hp/cap if cap else 0.) if i < 6 else hp/10/100
        unit[:5] = active, fraction > 0, fraction, lo/1200, hi/1200
        unit[7:10] = controlled, silent, count/5
        unit[19:25] = _levels(stages)
        if i < 6:
            panel, resist, pp, metadata, atk, spa = private
            unit[25:-5] = np.frombuffer(_stats(panel, tuple(resist.items())), np.float32)
            unit[12:15] = reserve/cap if cap else 0., shield/600, cover/600
            unit[-3] = cap > 0
            for j, (mid, cap_pp, proxy) in enumerate(metadata):
                if moves[i, j, 0]:
                    moves[i, j, 15] = proxy * (spa if moves[i, j, 1] else atk)
                moves[i, j, 16] = pp.get(mid, 0)/cap_pp
        if last:
            moves[i, :, 17] = skills[i] == last
    return row


def encode(b, sides, native):
    """One C++ call for an entire joint step. Action legality stays in the engine."""
    views = tuple(_view(b, side, slots) for side, slots in sides)
    if native is None:
        return tuple(_python(v) for v in views)
    import numpy as np
    raw = native.pack(views, RESIST)
    # Separate arrays avoid retaining a second seat's private observation via .base.
    return tuple(r.copy() for r in np.frombuffer(raw, np.float32).reshape(len(views), WIDTH))
