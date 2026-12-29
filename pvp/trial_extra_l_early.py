"""Rule 5 trial clauses 860–1876 in group L, after source and phase checks."""
from .soul_fire import matches_status
from .terms import status_name


_ENERGY = '神耀能量'
_CAP = {(372, 685): 5, (574, 866): 6}
_BLESSINGS = ('贤之庇护', '威之庇护', '霸之庇护')


def _energy_cap(u):
    return _CAP.get((u.soul, u.soul_eid), 0) if u.uid == 2987 else 0


def _change_energy(b, u, delta):
    # Glossary 415. soul_group_a_early yields the skill changes to covered
    # clauses. Keep its protection in sync, including on the turn of spending.
    cap = _energy_cap(u)
    if not cap:
        return False
    before = u.memory[_ENERGY]
    layers = min(cap, max(0, before+delta))
    if layers == before:
        return False
    u.memory[_ENERGY] = layers
    for key in ('固有免控', '免弱化'):
        if layers >= 2:
            u.give(key, b.limit, removable=False)
        elif before >= 2 and key in u.effects and not u.effects[key].removable:
            del u.effects[key]
    return True


def priority(b, u, mid, eid, args) -> int:
    if eid != 1774:
        return 0
    # 339/340. Selection is recorded before priorities are computed. Queries
    # without an opposing choice cannot assume an attack from its loadout.
    v = b.enemy(u)
    move = v.skills.get(v.temp.get('选择编号'))
    return int(bool(move and move.attack and v.temp.get('选择技能', True)))


def prepare(b, c, eid, args) -> bool:
    u = c.user
    if eid == 862:
        layers = u.memory[_ENERGY]
        if not layers or not _energy_cap(u) or hasattr(c, '_trial_862_cost'):
            return False
        # A critical can still be invalidated. Postpone the actual payment
        # until hit. At six layers 574 explicitly retains the power increase.
        c.power += layers*args[0]
        cost = 0 if u.soul == 574 and layers == 6 else layers
        c._trial_862_cost = b.turn, cost
        return True
    if eid == 1500:
        low, high, shielded = args
        c.hits = b.rng.randint(low, shielded if u.shield else high)
        return True
    return False


def verdict(b, c, eid, args, ko) -> bool:
    # Award at the skill verdict, before 574's post-KO six-layer reset.
    if eid == 865 and ko and not c.target.hp:
        return _change_energy(b, c.user, args[0])
    return False


def hit(b, c, eid, args) -> bool:
    if (c.invalid or c.missed or c.hit_muted) and not c.bypass:
        return False
    u, v = c.user, c.target
    if eid in (860, 866):
        return _change_energy(b, u, args[0] if eid == 860 or c.crit else args[1])
    if eid == 862:
        turn, cost = c.__dict__.pop('_trial_862_cost', (None, 0))
        return bool(cost and turn == b.turn and u.entries == c.user_entry and _change_energy(b, u, -cost))
    if eid == 914 and matches_status(b, v, status_name(args[0])) and b.chance(args[2]/100):
        v.give('技能无效', args[1], missed_window=v.acted)
        return True
    if eid == 1438 and v.down:
        v.give('封属', args[0], missed_window=v.acted)
        return True
    if eid == 1738:
        # Both sides, both kinds of removal, even if the first succeeds.
        removed = (b.purge(u), b.purge(v), b.clear_stages(u), b.clear_stages(v))
        if not any(removed):
            return False
        b.inflict(u, v, status_name(args[1]), chance=args[0]/100)
        if any(u.memory[key] for key in _BLESSINGS):
            v.give('封属', 1)
        return True
    if eid == 1858:
        count = max(u.up+u.down+len(u.status), u.memory['龙胆'])
        return bool(count and b.damage(u, v, count*args[0], '固定'))
    if eid == 1859:
        purged = b.purge(v)
        if purged or u.memory['龙胆'] >= 7:
            return bool(b.damage(u, v, args[0], '真实') or purged)
    if eid == 1876:
        # As in 1289, the user loses its drops even when the foe is immune.
        gone = b.clear_stages(u, False)
        transferred = False
        for key, amount in gone.items():
            transferred |= b.change(v, -amount, (key,))
        if transferred:
            v.charges['技能无效'] = args[0]
        return bool(gone)
    return False
