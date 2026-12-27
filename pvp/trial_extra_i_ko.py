"""Rule 5. 魂·罪恶支骸 stores one reward for a confirmed defeat."""
from .trial_extra_i_common import key


RULES = {2456: ('iconHit', ('hit', 'after_ko'), {38455: (1,)})}


def hit(b, c, eid, args):
    # As for 2089, refresh a field charge. Glossary 414 follows the hit,
    # so a KO confirmed for this same move is already eligible.
    c.user.charges[key(c.id, eid)] = args[0]
    return True


def after_ko(b, u, v, sid, eid, args, c):
    # A later finishing move can have its own hit effects suppressed.
    # Spend before either recovery, including at full HP or under 禁疗.
    if not u.spend(key(sid, eid)):
        return False
    restored = b.pp(u, 99)
    return bool(b.heal(u, u.maxhp) or restored)
