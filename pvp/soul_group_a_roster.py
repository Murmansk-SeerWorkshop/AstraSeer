"""Use the battle's active roster, including normally defeated members."""


def members(b, side):
    if hasattr(b, 'members'):
        return b.members(side)
    # Standalone rule-5 engine before fc42db2. Physical slots retain history.
    return (p for p in b.teams[side] if not p.memory['消逝'])
