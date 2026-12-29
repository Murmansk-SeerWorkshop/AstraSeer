"""38526 / 2561. Team-wide random ailment pool, SeerAPI glossary 565."""

CURSES = ('诅咒', '烈焰诅咒', '致命诅咒', '虚弱诅咒')


def initialize(b, u):
    if b.rules_version < 11 or not u.trial_only or u.uid != 3683 or u.element != '混沌暗影':
        return
    from .soul_arrivals import carries

    if carries(u, 38526, 2561, ()):
        u.element = '暗影'
        u.memory['混沌剥离'] = 1
        b.party[u.side]['堕灵神谕'] = 1
        b.note(u, '剥离混沌系，本方获得堕灵神谕')


def enter(b, u, v):
    if b.rules_version < 11 or u.uid != 3683 or not u.memory['混沌剥离'] or not v.hp:
        return
    from .state import control_names

    if not set(control_names(b)).intersection(v.status):
        v.charges['封属'] = max(1, v.charges['封属'])
        b.note(u, '混沌君临诏使对手下次属性技能无效')


def draw(b, src, pool, count=None):
    """Draw once before attempts. Do not rewrite a specifically named curse."""
    if count == 0:
        return []
    if b.rules_version >= 11 and b.experimental and b.party[src.side].get('堕灵神谕') and '诅咒' in pool:
        return b.rng.sample(CURSES, min(len(CURSES), (1 if count is None else count) + 1))
    if count is None:  # Preserve choice vs sample and legacy random streams.
        return [b.rng.choice(pool)]
    return b.rng.sample(pool, count)
