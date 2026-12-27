"""Fixed public-information opponents. No Battle, planner fork or private state."""
from random import Random

from .actions import ACTION_COUNT, ITEM_IDS, ITEM_START
from .observation import ENTITY, GLOBAL, MOVE, unpack

BASELINES = ('random', 'damage', 'balanced')
_ITEM = {key: i for i, key in enumerate(ITEM_IDS, ITEM_START)}


def reply_rng(seed):
    """Separate from team, policy, inventory and referee draws."""
    return Random(seed ^ 0x56DE)


def _best(scores, mask):
    import numpy as np
    if not np.any(mask):
        raise ValueError('没有合法动作')
    return int(np.where(mask, scores, -np.inf).argmax())


def _switch(units, active, mask):
    import numpy as np
    edge = units[:6, ENTITY.index('type_out')] - units[:6, ENTITY.index('type_in')]
    health = units[:6, ENTITY.index('hp_fraction')]
    score = np.delete(edge + .4 * health, active)
    return 5 + _best(score, mask[5:ITEM_START])


def damage(row):
    """Use the strongest legal direct move or a favorable counter on replacement."""
    import numpy as np
    _, units, _, moves, _, mask = unpack(row)
    active = units[:6, 0].argmax()
    if mask[:5].any():
        return _best(moves[active, :, MOVE.index('damage_proxy')], mask[:5])
    if mask[5:ITEM_START].any():
        return _switch(units, active, mask)
    return _best(np.ones(ACTION_COUNT), mask)


def balanced(row):
    """A second, deliberately simple heuristic with healing and PP management."""
    _, units, _, moves, context, mask = unpack(row)
    active = units[:6, 0].argmax()
    if context[GLOBAL.index('replacement')] or context[GLOBAL.index('wait')]:
        return damage(row)
    me = units[active]
    hp = me[ENTITY.index('hp_fraction')]
    skills = moves[active]
    attacks = skills[:, MOVE.index('attack')] > 0
    usable = attacks & mask[:5].astype(bool)
    depleted = (attacks & (skills[:, MOVE.index('pp_known')] > 0)
                & (skills[:, MOVE.index('capacity')] > 0)
                & (skills[:, MOVE.index('remaining')] < .2))
    if me[ENTITY.index('control')] and mask[_ITEM[300749]]:
        return _ITEM[300749]
    if mask[_ITEM[300750]] and (me[19:25].min() <= -.5 or (not usable.any() and depleted.any())):
        return _ITEM[300750]
    if mask[_ITEM[300701]] and depleted.sum() >= 2 and hp < .85:
        return _ITEM[300701]
    if hp < .35:
        for key in (300751, 300701, 300749):
            if mask[_ITEM[key]]:
                return _ITEM[key]
    if not usable.any():
        return damage(row)
    enemy = units[6 + units[6:, 0].argmax()]
    health = enemy[ENTITY.index('hp_fraction')]
    power = skills[:, MOVE.index('damage_proxy')]
    priority = skills[:, MOVE.index('priority')]
    return _best(power + priority * (1.5 if health < .3 else .2), usable)


def choose(label, row, rng):
    if label == 'random':
        import numpy as np
        legal = np.flatnonzero(row[-ACTION_COUNT:])
        if not len(legal):
            raise ValueError('没有合法动作')
        return int(rng.choice(legal))
    if label == 'balanced':
        return balanced(row)
    if label == 'damage':
        return damage(row)
    raise ValueError(f'未知的单侧基线 {label!r}')
