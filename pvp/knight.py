"""SeerAPI 524/525. A duel is shared, a defeat belongs to the departing pet."""


def _enabled(b):
    return b.rules_version >= 11 and b.experimental


def lost(b, u):
    return bool(_enabled(b) and u.memory['骑士落败'] and any(p is not u and p.hp for p in b.members(u.side)))


def marked(b, u):
    return bool(u.charges['骑士决斗'] or lost(b, u))


def enter(b, u):
    if (
        not _enabled(b)
        or (u.uid, u.soul, u.soul_eid) != (4911, 2097, 2516)
        or not u.hp
        or u is not b.front(u.side)
    ):
        return
    v = b.enemy(u)
    if not v.hp or marked(b, u) or marked(b, v):
        return
    for p in (u, v):
        p.charges['骑士决斗'] = 1
        p.charges['决斗待转招'] = 1
        b.cleanse(p)
    b.note(u, '发起骑士决斗，双方下次使用技能转为第五技能')


def leave(b, sides, *, expelled=False):
    """Snapshot both exits. Clear both participants before either successor enters."""
    if not _enabled(b):
        return
    departing = [b.front(s) for s in sides if b.front(s).charges['骑士决斗']]
    if not departing:
        return
    for s in (0, 1):
        p = b.front(s)
        p.charges.pop('骑士决斗', None)
        p.charges.pop('决斗待转招', None)
    if expelled:
        return
    for p in departing:
        p.memory['骑士落败'] = 4 if p.uid == 4911 else -1
        team = b.party[p.side]
        team['危机感'] = team.get('危机感', 1) + 1
        b.note(p, '骑士决斗落败，己方危机感 +1')


def at_death(b):
    if not _enabled(b):
        return
    fallen = [s for s in b.order if not b.front(s).hp and not b.front(s).reserve and not b.front(s).out]
    if fallen:
        leave(b, fallen)


def tick(b):
    # Debit a completed round only after the KO hooks of that round.
    if _enabled(b):
        for side in (0, 1):
            u = b.front(side)
            if u.memory['骑士落败'] > 0 and u.temp.get('骑士落败计时') == b.turn:
                u.memory['骑士落败'] -= 1


def convert(b, u, selected):
    """The selected move determined priority. The executed slot pays its PP."""
    if not _enabled(b) or not (u.charges['骑士决斗'] or (b.enemy(u).uid == 4911 and lost(b, u))):
        return selected
    fifth = next((m.id for m in u.skills.values() if m.fifth), None)
    if fifth is None or fifth not in b.actions(u.side):
        b.note(u, '骑士决斗中没有可选第五技能，无法使用技能')
        return None
    if u.charges.pop('决斗待转招', 0):
        b.note(u, '骑士决斗，技能转为第五技能')
        return fifth
    return selected
