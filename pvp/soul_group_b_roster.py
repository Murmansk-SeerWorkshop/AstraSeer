"""Roster queries for rule-5 passives, including ordinary defeated allies."""


def members(b, side):
    # The base branch predates Battle.members. Retain slot numbers for the
    # adjacency clauses even when a vanished member leaves an empty slot.
    if hasattr(b, 'members'):
        return b.members(side)
    return (p for p in b.teams[side] if not p.memory['消逝'])
