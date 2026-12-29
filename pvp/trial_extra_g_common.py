"""Status resolution for opponent-directed ailments in A and G."""
from .oracle import draw as draw_statuses
from .trial_extra_b_middle import _STATUS_POOL


def inflict(b, u, v, name, *, chance=1):
    # Glossary 319. As in trial_effects._applied, reject 星赐 conversion.
    # Successful 焚烬, 冰封, 感染 and 诅咒 may already have evolved on return.
    before = v.status.get('星赐')
    return b.inflict(u, v, name, chance=chance) and v.status.get('星赐') == before


def random_statuses(b, u, v, count):
    # Same wording and type tag 813 as 786. Follow 1294 for 未触发.
    # Draw once, try both kinds, and never redraw on immunity or conversion.
    applied = False
    if v.hp:
        for name in draw_statuses(b, u, _STATUS_POOL, count):
            applied |= inflict(b, u, v, name)
    return applied
