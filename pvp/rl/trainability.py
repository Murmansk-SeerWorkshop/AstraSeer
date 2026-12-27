"""Count only decisions from a training perspective. Post-action facts stay with the referee."""
from collections import Counter
from contextlib import contextmanager

from ..catalog import STAGES
from ..items import ITEMS, remaining
from ..state import CONTROL
from .actions import ACTION_COUNT, ITEM_IDS, ITEM_START, SKILL_SLOTS
from .artifacts import CLASSES
from .input_quality import Inputs
from .observation import ENTITY, GLOBAL, MOVE, unpack

_CAPABILITIES = {
    effect: {ITEM_START+i for i, key in enumerate(ITEM_IDS)
             if getattr(ITEMS[key], 'ailment' if effect == 'control' else effect)}
    for effect in ('hp', 'pp', 'control', 'ailment', 'stages')
}
_SLOT_NAMES = ('skill:1/wait', *(f'skill:{i+1}' for i in range(1, SKILL_SLOTS)),
               *(f'bench:{i+1}' for i in range(ITEM_START-SKILL_SLOTS)),
               *(f'item:{i}' for i in ITEM_IDS))


def _ratio(n, total):
    return round(n/total, 6) if total else None


def _needs(entities, moves):
    active = int(entities[:6, 0].argmax())
    row, skills = entities[active], moves[active]
    pp = ((skills[:, MOVE.index('pp_known')] > 0) & (skills[:, MOVE.index('capacity')] > 0)
          & (skills[:, MOVE.index('remaining')] < 1))
    return dict(hp=row[ENTITY.index('hp_known')] and row[ENTITY.index('hp_fraction')] < 1,
                pp=pp.any(), control=row[ENTITY.index('control')],
                ailment=row[ENTITY.index('ailments')],
                stages=any(row[ENTITY.index(k)] < 0 for k in STAGES))


def _state(battle, seat, key):
    unit = battle.front(seat)
    return (remaining(battle, seat)[key], unit.hp, sum(unit.pp.values()),
            set(unit.status), {k for k, level in unit.stages.items() if level < 0})


class Profile:
    """Labels are indexed by original action slots, including forced replacements and waits."""
    def __init__(self):
        self.inputs = Inputs(labeled=True)
        self.slots = [dict(index=i, action=_SLOT_NAMES[i], legal=0, selected=0,
                           voluntary_legal=0, voluntary_selected=0) for i in range(ACTION_COUNT)]
        self.actions = {name: dict(legal=0, selected=0, voluntary=0, forced=0)
                        for name in ('skill', 'switch', 'replacement', 'wait', 'item')}
        self.items = {key: dict(name=ITEMS[key].name, used=0, cancelled=0, no_gain=0)
                      for key in ITEM_IDS}
        self.effects = {k: dict(needed=0, available_at_need=0, chosen_at_need=0,
                                effective=0, amount=0) for k in _CAPABILITIES}
        self.phase_gains = dict.fromkeys(_CAPABILITIES, 0)
        self.outcomes = [dict.fromkeys(CLASSES, 0) for _ in range(2)]
        self.finishes = Counter()
        self.by_inventory = {}
        self._inventory = {}

    def start(self, battle, sides):
        """Use only the designated player's known starting quantities."""
        self._inventory.clear()
        for s in sides:
            stock = remaining(battle, s).values()
            mode = 'none' if not any(stock) else 'all_one' if all(v == 1 for v in stock) else 'other'
            group = self.by_inventory.setdefault(mode, dict(perspectives=0, decisions=0,
                voluntary=0, legal_items=0, selected_items=0, outcomes=dict.fromkeys(CLASSES, 0)))
            group['perspectives'] += 1
            self._inventory[s] = group

    def decision(self, row, action, *, side=None):
        self.inputs.add(row, action)
        _, units, _, moves, context, mask = unpack(row)
        waiting = bool(context[GLOBAL.index('wait')])
        replacement = bool(context[GLOBAL.index('replacement')])
        voluntary = int(mask.sum()) > 1
        offered = set()
        for i, slot in enumerate(self.slots):
            if not mask[i]:
                continue
            slot['legal'] += 1
            slot['voluntary_legal'] += int(voluntary)
            if i < SKILL_SLOTS:
                kind = 'wait' if waiting else 'skill'
            elif i < ITEM_START:
                kind = 'replacement' if replacement else 'switch'
            else:
                kind = 'item'
            offered.add(kind)
            if i == action:
                slot['selected'] += 1
                slot['voluntary_selected'] += int(voluntary)
                self.actions[kind]['selected'] += 1
                self.actions[kind]['voluntary' if voluntary else 'forced'] += 1
        for kind in offered:
            self.actions[kind]['legal'] += 1
        if side is not None:
            bucket = self._inventory[side]
            bucket['decisions'] += 1
            bucket['voluntary'] += int(voluntary)
            bucket['legal_items'] += int('item' in offered)
            bucket['selected_items'] += int(action >= ITEM_START)
        if not waiting and not replacement:
            for key, needed in _needs(units, moves).items():
                if needed:
                    entry, slots = self.effects[key], _CAPABILITIES[key]
                    entry['needed'] += 1
                    entry['available_at_need'] += int(any(mask[i] for i in slots))
                    entry['chosen_at_need'] += int(action in slots)

    def _receipt(self, key, before, after):
        stock, hp, pp, status, stages = before
        bag, current, moves, conditions, lowered = after
        entry = self.items[key]
        if stock == bag:
            entry['cancelled'] += 1
            return
        if stock != bag+1:
            raise ValueError('药剂阶段的库存变化与已选动作不一致')
        entry['used'] += 1
        cleared = status - conditions
        gains = dict(hp=max(0, current-hp), pp=max(0, moves-pp),
                     control=len(cleared.intersection(CONTROL)), ailment=len(cleared),
                     stages=len(stages-lowered))
        changed = False
        for effect, amount in gains.items():
            # Keep raw changes for single-item counterfactuals. A mixed phase can
            # only credit capabilities of the selected supply in aggregate stats.
            self.phase_gains[effect] += amount
            if amount and ITEM_START + ITEM_IDS.index(key) in _CAPABILITIES[effect]:
                self.effects[effect]['effective'] += 1
                self.effects[effect]['amount'] += amount
                changed = True
        entry['no_gain'] += int(not changed)

    @contextmanager
    def item_phase(self, battle, labels):
        """Only while re-playing after rollout, before opposing attacks can alter the receipt."""
        selected = {side: ITEM_IDS[index-ITEM_START] for side, index in labels.items()
                    if index >= ITEM_START}
        if not selected:
            yield
            return
        if battle.ledger is None or battle.phase_observer is not None:
            raise ValueError('药剂复核需要独立的审计回放')
        before = {}

        def read(b, phase):
            if phase == '使用药剂':
                before.update({s: _state(b, s, key) for s, key in selected.items()})
            elif b.phase == '使用药剂':
                for s, key in selected.items():
                    self._receipt(key, before.pop(s), _state(b, s, key))
                selected.clear()

        battle.phase_observer = read
        try:
            yield
            if selected:
                raise ValueError('未观察到完整的药剂结算阶段，请核对规则版本')
        finally:
            battle.phase_observer = None

    def finish(self, battle, scores):
        if not battle.done:
            raise ValueError('重算未到整局终点')
        self.finishes[battle.finish_reason] += 1
        for side, score in scores.items():
            expected = 0 if battle.winner is None else 1 if side == battle.winner else -1
            if expected != score:
                raise ValueError('重算终局与该侧胜平负标签不一致')
            self.outcomes[side][CLASSES[score+1]] += 1
            self._inventory[side]['outcomes'][CLASSES[score+1]] += 1

    def report(self):
        n = self.inputs.size
        rows = [dict(slot, legal_fraction=_ratio(slot['legal'], n),
                     selected_fraction=_ratio(slot['selected'], n),
                     selected_when_legal=_ratio(slot['selected'], slot['legal']),
                     voluntary_selected_when_legal=_ratio(slot['voluntary_selected'],
                                                          slot['voluntary_legal']))
                for slot in self.slots]
        for i, key in enumerate(ITEM_IDS, ITEM_START):
            entry = self.items[key]
            if entry['used'] + entry['cancelled'] != rows[i]['selected']:
                raise ValueError('药剂选择数量与已复核的消耗和中断数不一致')
        return dict(inputs=self.inputs.report(), slots=rows, actions=self.actions,
                    effects=self.effects, items={str(k): v for k, v in self.items.items()},
                    perspectives_by_side=[sum(outcome.values()) for outcome in self.outcomes],
                    outcomes={k: sum(o[k] for o in self.outcomes) for k in CLASSES},
                    outcomes_by_side=self.outcomes, finish_reasons=dict(self.finishes),
                    by_starting_inventory=self.by_inventory)
