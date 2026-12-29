"""Rule 11. Use an observed skill without changing the caster or its active bar.

An echo reuses only the source's move and reviewed clauses. It does not copy
the opponent's soulmark, equipment, selection-time priority or PP account.
"""

from . import trial_effects

ROOTS = {28767: 1619, 29484: 1619, 36303: 1894}


def enabled(b, u, mid):
    return (
        b.experimental
        and b.rules_version >= 11
        and u.trial_only
        and mid in ROOTS
        and mid in u.skills
        and trial_effects.has(mid, ROOTS[mid], rules_version=b.rules_version)
    )


def choose(b, u, mid):
    if not enabled(b, u, mid):
        return
    if mid == 36303:
        slot = u.charges['解析槽']
        if not 1 <= slot <= len(b.teams[1 - u.side]):
            return
        owner = b.teams[1 - u.side][slot - 1]
        source = owner.memory['解析技能']
    else:
        owner = b.enemy(u)
        if not owner.temp['使用技能']:
            return
        source = owner.temp.get('实际使用', owner.last_move)
    # Do not recursively dispatch a second echo, even if both players chose it.
    if source in ROOTS or source not in owner.skills:
        return
    if mid != 36303 and not b.chance(0.5):
        return
    return owner.slot, owner.skills[source]


def verified(b, c):
    slot = getattr(c, 'echo_slot', None)
    if type(slot) is not int or not enabled(b, c.user, c.original_id):
        return False
    members = b.teams[1 - c.user.side]
    return (
        0 <= slot < len(members)
        and c.move is members[slot].skills.get(c.id)
        and c.id not in ROOTS
        and not c.bonus
    )


def activate(b, c, echo):
    u, v = c.user, c.target
    if echo:
        c.echo_slot = echo[0]
        eid = ROOTS[c.pp_slot]
        if eid == 1894 and c.move.attack:
            c.multiplier *= 1.5
        trial_effects._record(b, c, '试验·再现', eid, (), True)
        from .terms import references

        rows = references()['skills'].get(str(c.id), ())
        flags = trial_effects.covered(c.id, rules_version=b.rules_version)
        omitted = [str(row[0]) for row, ok in zip(rows, flags) if not ok]
        if omitted:
            b.note(u, '试验 · 再现未接入词条 ' + '、'.join(omitted) + '，已跳过')
    elif c.id in (28767, 29484) and enabled(b, u, c.id):
        b.heal(u, u.maxhp // 2, skill=True)
        b.change(v, -1)
        trial_effects._record(b, c, '试验·复制失败', 1619, (), True)


def _puppet(b, c):
    return (
        c.pp_slot == 29484
        and not c.bonus
        and enabled(b, c.user, 29484)
        and trial_effects.has(29484, 1673, rules_version=b.rules_version)
        and (c.id == 29484 or verified(b, c))
    )


def prepare(b, c):
    # The floor belongs to an actual attack. Never manufacture a flat-damage
    # packet on a status-only turn. The lethal branch is settled after landing.
    if _puppet(b, c) and c.allows(1673):
        c.puppet_ko = b.chance(0.1)
        if not c.puppet_ko:
            c.floor = max(255, c.floor)


def landed(b, c):
    u, v = c.user, c.target
    if (
        c.interrupted
        or c.bonus
        or ((c.invalid or c.missed or c.hit_muted) and not c.bypass)
        or b.front(u.side) is not u
        or v is not b.enemy(u)
        or u.entries != c.user_entry
        or v.entries != c.target_entry
    ):
        return
    if c.pp_slot == 36303 and enabled(b, u, 36303):
        if verified(b, c):
            if not c.move.attack:
                b.pp(u, 1, [mid for mid in u.skills if mid != 36303])
        elif c.id == 36303:
            b.damage(u, v, 300, '真实')
            b.heal(u, 300, skill=True)
            trial_effects._record(b, c, '试验·无解析', 1894, (), True)
    elif _puppet(b, c):
        ko = c.puppet_ko if hasattr(c, 'puppet_ko') else b.chance(0.1)
        result = bool(ko and v.hp and b.ko(u, v, instant=True))
        trial_effects._record(
            b, c, '试验·人偶与杀意', 1673, (10, 255), result or (not ko and c.move.attack and c.raw >= 255)
        )
