"""Find reachable training positions and branch only after observing a legal prior history."""
from copy import deepcopy
from dataclasses import dataclass
from random import Random

from .actions import ITEM_IDS, ITEM_START, SKILL_SLOTS
from .baselines import balanced
from .env import Arena, _ObservedBattle
from .inference import _validate
from .observation import unpack
from .trainability import Profile, _CAPABILITIES, _needs

CASES = ('healthy', 'hp', 'pp', 'control', 'ailment', 'stages')


@dataclass(frozen=True)
class Position:
    seed: int
    side: int
    prefix: tuple
    reference: tuple


def conditions(row):
    _, units, _, moves, _, _ = unpack(row)
    return {name for name, active in _needs(units, moves).items() if active}


def coverage_distribution(row):
    """A diagnostic exploration distribution. No speed oracle, future label or opposing stock."""
    _validate(row)
    mask = unpack(row)[-1]
    if not mask.any():
        return None
    weights = mask.astype(float)
    needed = conditions(row)
    # Controlled is a subset of abnormal. Give one extra ticket per distinct purpose.
    for effect in needed - ({'ailment'} if 'control' in needed else set()):
        for slot in _CAPABILITIES[effect]:
            weights[slot] += mask[slot]
    return tuple((weights / weights.sum()).tolist())


def _explore(row, rng):
    """Reach natural damage, status and debuff situations without spending supplies."""
    import numpy as np
    mask = unpack(row)[-1]
    eligible = np.flatnonzero(mask[:SKILL_SLOTS])
    if not len(eligible):
        eligible = np.flatnonzero(mask[:ITEM_START])
    return int(rng.choice(eligible)) if len(eligible) else None


def discover(seed, openings, depth):
    """Prefer few confounding needs and short prefixes. Outcomes never enter this selection."""
    if (not 1 <= openings or not 1 <= depth <= 128 or seed < 0 or seed+openings > 2**63):
        raise ValueError('搜索开局数须为正，深度为 1 至 128 步，种子范围须符合非负 63 位整数')
    positions, ranking = {}, {}
    for k in range(seed, seed+openings):
        arena = Arena(k, split='train', inventory='practice')
        rows = arena.reset()
        rngs = [Random(3*k+s) for s in (0, 1)]
        prefix = []
        for _ in range(depth):
            pair = tuple(_explore(row, rng) for row, rng in zip(rows, rngs, strict=True))
            if None in pair:
                break
            for side, row in enumerate(rows):
                if not unpack(row)[-1][ITEM_START:].all():
                    continue
                active = conditions(row)
                if 'control' in active:
                    active.discard('ailment')
                rank = len(active), len(prefix), k, side
                for key in active or ['healthy']:
                    if key not in ranking or rank < ranking[key]:
                        ranking[key] = rank
                        positions[key] = Position(k, side, tuple(prefix), pair)
            rows = arena.step(*pair)
            if arena.battle.done:
                break
            prefix.append(pair)
    return {key: positions[key] for key in CASES if key in positions}


def restore(position, *, with_items=True):
    """The referee reconstructs the same prefix. The policy receives only its side's reports."""
    side = position.side
    arena = Arena(position.seed, split='train', inventory='practice')
    arena.reset()
    if not with_items:
        arena.setup['inventory'][side] = {}
    arena.battle = _ObservedBattle(**deepcopy(arena.setup), audit=True)
    history = [arena.report(side)]
    for pair in position.prefix:
        arena.step(*pair)
        history.append(arena.report(side))
    return arena, history


def branch(position, action):
    """Measure the supply phase before any attack. Then continue with two single-view policies."""
    arena, history = restore(position)
    battle, side = arena.battle, position.side
    pair = list(position.reference)
    pair[side] = action
    profile = Profile()
    row = arena.observe(side)
    profile.start(battle, [side])
    profile.decision(row, action, side=side)
    before = battle.public.potential(side)
    with profile.item_phase(battle, {side: action}):
        views = arena.step(*pair)
    result = dict(slot=action, legal=bool(history[-1]['mask'][action]),
                  public_change=round(battle.public.potential(side)-before, 8))
    if action >= ITEM_START:
        key = ITEM_IDS[action-ITEM_START]
        result.update(consumed=bool(profile.items[key]['used']), gains=profile.phase_gains)
    steps = len(history)
    while not battle.done:
        if steps >= 128:
            raise ValueError('药剂对照续局超过 128 次决策')
        views = arena.step(*(balanced(view) for view in views))
        steps += 1
    result.update(outcome=arena.result()[side], decisions=steps, finish_reason=battle.finish_reason)
    return result
