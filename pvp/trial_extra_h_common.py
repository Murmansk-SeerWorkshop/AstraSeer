"""Cast and status checks shared by the rules-5 H listeners."""


def actual_use(u, v, c):
    """A regular use can miss or be invalid. An extra action is not a use (331)."""
    return bool(c is not None and u.hp and c.user is u and c.target is v
                and c.user_entry == u.entries and c.target_entry == v.entries
                and not c.bonus and c.id in u.skills)


def landed_attack(u, v, c):
    """A landed attack can deal zero damage (431, 433)."""
    return (actual_use(u, v, c) and c.move.attack
            and (c.bypass or not (c.invalid or c.missed or c.hit_muted)))


def applied(b, u, v, status, chance):
    # As in trial_effects._applied, conversion to 星赐 is a failed trigger (319).
    before = v.status.get('星赐')
    return b.inflict(u, v, status, chance=chance) and v.status.get('星赐') == before


def spend_attack(u, v, c, sid, eid, count):
    """1036/1849. Spend an earlier grant before installing this attack's grant."""
    if not landed_attack(u, v, c):
        return False
    key = f'攻击附伤·{eid}·{sid}'
    previous = u.spend(key)
    if getattr(c, '_trial_h_next_attack', None) == (sid, eid):
        u.charges[key] = count
    return previous


def clear_protection(b, unit):
    shield = b.clear_shield(unit)
    cover = unit.cover
    if cover:
        if hasattr(b, 'clear_cover'):
            b.clear_cover(unit)
        else:
            # Pre-listener engines clear it directly, as in dragon.remove.
            unit.cover = 0
    return shield + cover
