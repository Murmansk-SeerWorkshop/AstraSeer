"""Explicit, version-pinned bindings for reviewed soulmark effect_args.

SeerAPI gives ordered integer arrays without a machine-readable field schema.
Only use positions consistent with the reviewed descriptions and glossary.
In particular, do not assume that all 1s are turns or all 100s are chances.
Refuse new arrays until their positions and semantics have been checked.
"""
from dataclasses import dataclass

from .terms import soul_args


def _verified(soul, eid, reviewed):
    args = soul_args(soul, eid, len(reviewed))
    if args != reviewed:
        raise ValueError(f'魂印 {soul} / EID {eid} 参数变更，未核对 {args}')
    return args


@dataclass(frozen=True)
class Sorensen:
    lock_turns: int
    healing_divisor: int
    guard_chance: float
    reduction: float


def sorensen():
    # /soulmark/728. Both occurrences of 50 must be reviewed together.
    turns, _, divisor, chance, reduction, _ = _verified(728, 1011, (2, 1, 3, 50, 50, 1))
    return Sorensen(turns, divisor, chance / 100, reduction / 100)


@dataclass(frozen=True)
class Guardian:
    expel_chance: float
    share_percent: int
    loss_step: int
    damage_divisor: int
    mark_turns: int
    dodge: float


def guardian():
    # /soulmark/1061, /glossary_entry/403. The two 100s remain opaque.
    chance, _, share, step, divisor, _, turns, dodge = _verified(
        1061, 1357, (50, 100, 60, 20, 4, 100, 3, 6))
    return Guardian(chance / 100, share, step, divisor, turns, dodge / 100)
