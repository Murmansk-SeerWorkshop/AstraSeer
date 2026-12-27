"""The action vocabulary is fixed at import time and is part of every artifact."""

from ..state import CURRENT_RULES

SKILL_SLOTS = 5
SWITCH_SLOTS = 5
ITEM_START = SKILL_SLOTS + SWITCH_SLOTS
ITEM_IDS = (300701, 300749, 300750, 300751)
ACTION_COUNT = ITEM_START + len(ITEM_IDS)
if CURRENT_RULES >= 5:
    from .. import items
    if tuple(items.ITEM_IDS) != ITEM_IDS:
        raise ValueError('药剂动作表变动，请同步更新策略版本')
else:
    items = None

INVENTORY_MODES = ('none', 'practice', 'mixed') if items else ('none',)
DEFAULT_INVENTORY = INVENTORY_MODES[-1]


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
    return [{str(key): amount for key, amount in row.items()} for row in rows]


def remaining(battle, side):
    if items is None or battle.rules_version < 5:
        return dict.fromkeys(ITEM_IDS, 0)
    return items.remaining(battle, side)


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
    inventory = remaining(battle, side)
    if any(slots[i] in legal and not inventory.get(key)
           for i, key in enumerate(ITEM_IDS, ITEM_START)):
        raise ValueError('规则允许使用缺少库存的药剂')
    return tuple(a if a in legal else None for a in slots)
