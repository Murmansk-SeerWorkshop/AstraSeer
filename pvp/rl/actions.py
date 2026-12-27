"""The action vocabulary is fixed at import time and is part of every artifact."""

from .. import items
from ..items import ITEM_IDS

SKILL_SLOTS = 5
SWITCH_SLOTS = 5
ITEM_START = SKILL_SLOTS + SWITCH_SLOTS
ACTION_COUNT = ITEM_START + len(ITEM_IDS)
INVENTORY_MODES = ('none', 'practice', 'mixed')
DEFAULT_INVENTORY = 'mixed'


def inventory_for_game(mode, rng):
    if mode not in INVENTORY_MODES:
        raise ValueError('当前规则不支持该药剂库存模式')
    selected = rng.choice(('none', 'practice', 'random')) if mode == 'mixed' else mode
    if selected == 'none':
        return None
    if selected == 'practice':
        rows = items.practice_inventory()
    else:
        # Deliberately small, synthetic quantities. Not estimates of player inventory.
        rows = [{key: rng.randrange(3) for key in ITEM_IDS} for _ in range(2)]
    return items.normalize(rows)


def commands(battle, side):
    """Original team order minus the current front. Never renumber a disabled slot."""
    if type(side) is not int or side not in (0, 1):
        raise ValueError('阵营须为 0 或 1')
    legal = battle.actions(side)
    if legal == ['wait']:
        return ('wait',) + (None,) * (ACTION_COUNT - 1)
    slots = list(battle.front(side).skills)
    slots += [None] * (SKILL_SLOTS - len(slots))
    slots.extend(f'switch:{i}' for i in range(len(battle.teams[side])) if i != battle.index[side])
    slots += [None] * (ITEM_START - len(slots))
    slots.extend(f'item:{key}' for key in ITEM_IDS)
    if len(slots) != ACTION_COUNT or set(legal) - set(slots):
        raise ValueError('规则引擎动作表已经变化，请同步策略动作词表')
    inventory = items.remaining(battle, side)
    if any(slots[i] in legal and not inventory.get(key)
           for i, key in enumerate(ITEM_IDS, ITEM_START)):
        raise ValueError('规则允许使用缺少库存的药剂')
    return tuple(a if a in legal else None for a in slots)
