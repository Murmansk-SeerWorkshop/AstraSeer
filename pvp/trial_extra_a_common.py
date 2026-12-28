"""Shared operations for the reviewed rule-5 A rows."""


def inflict(b, u, v, name, *, turns=1, chance=1, later=False):
    # Glossary 319. A successful conversion to 星赐 is a failed attempt
    # at the requested status, even when an older instance is still active.
    previous = v.status.get(name)
    return (b.inflict(u, v, name, turns, chance, later=later)
            and v.status.get(name) != previous)


def clear_pp(b, v, count):
    # Same pool as primitives.drain_pp, including fifth and empty slots.
    slots = b.rng.sample(list(v.pp), min(count, len(v.pp)))
    return bool(b.pp(v, -99, slots))


def streak_percent(u, base, step, cap):
    # The engine has counted this use. Using another move resets the streak.
    return min(cap, base + step * max(0, u.streak - 1))
