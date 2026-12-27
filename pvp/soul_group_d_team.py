"""Rule 5 roster queries, preserving the original slots of present members."""


def party_members(b, side):
    if hasattr(b, 'members'):
        return b.members(side)
    # The D-group worktree base (13c2dda) predates Battle.members.
    return (p for p in b.teams[side] if not p.memory['消逝'])
