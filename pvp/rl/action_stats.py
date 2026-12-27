"""Count actions at decision time. Selection does not imply activation or benefit."""
import numpy as np

from .actions import ACTION_COUNT, ITEM_IDS, ITEM_START


def check_counts(row):
    """Validate a trainer metric before accepting the checkpoint's committed log."""
    n = row.get('decisions' if row['event'] == 'ppo' else 'actor_steps')
    legal, chosen = row.get('legal_counts'), row.get('action_counts')
    if (type(n) is not int or n < 1 or any(not isinstance(a, list) or len(a) != ACTION_COUNT
                                          or any(type(i) is not int or i < 0 for i in a)
                                          for a in (legal, chosen))
            or sum(chosen) != n or any(c > m or m > n for c, m in zip(chosen, legal))):
        raise ValueError('指标的动作槽数量、合法次数或选择计数不一致')
    selected = {str(k): chosen[i] for i, k in enumerate(ITEM_IDS, ITEM_START)}
    if (row.get('item_selections') != selected
            or any(type(v) is not int for v in row['item_selections'].values())):
        raise ValueError('药剂指令计数与动作槽不符')
    if row['event'] == 'ppo':
        used, cancelled = row.get('item_activations'), row.get('item_cancellations')
        if (type(row.get('item_uses')) is not int or row['item_uses'] != sum(selected.values())
                or any(not isinstance(a, dict) or a.keys() != selected.keys()
                       or any(type(i) is not int or i < 0 for i in a.values())
                       for a in (used, cancelled))
                or any(used[k] + cancelled[k] != selected[k] for k in selected)):
            raise ValueError('指标的药剂扣除和中断计数与指令数不符')


class ActionCounts:
    """Aggregate only the caller's chosen perspectives, without retaining game data."""
    def __init__(self):
        self.legal = np.zeros(ACTION_COUNT, dtype=np.int64)
        self.selected = np.zeros_like(self.legal)
        self.debits = np.zeros_like(self.legal)
        self.receipts = 0

    def add(self, legal, labels, *, consumed=None):
        legal, labels = np.asarray(legal), np.asarray(labels)
        if (labels.ndim != 1 or labels.dtype.kind not in 'iu'
                or legal.shape != (len(labels), ACTION_COUNT)
                or not ((legal == 0) | (legal == 1)).all()
                or (labels < 0).any() or (labels >= ACTION_COUNT).any()
                or not legal[np.arange(len(labels)), labels].all()):
            raise ValueError('动作统计需要合法的单侧掩码和动作槽')
        labels = labels.astype(np.int64, copy=False)
        if consumed is not None:
            used = np.asarray(consumed)
            if used.dtype.kind != 'b' or used.shape != labels.shape or (labels[used] < ITEM_START).any():
                raise ValueError('用药回执与实际选择的动作不匹配')
            self.debits += np.bincount(labels[used], minlength=ACTION_COUNT)
            self.receipts += len(labels)
        self.legal += legal.sum(axis=0, dtype=np.int64)
        self.selected += np.bincount(labels, minlength=ACTION_COUNT)

    def report(self):
        def supplies(values):
            return {str(k): int(values[i]) for i, k in enumerate(ITEM_IDS, ITEM_START)}

        result = dict(action_counts=self.selected.tolist(), legal_counts=self.legal.tolist(),
                      item_selections=supplies(self.selected))
        if self.receipts:
            if self.receipts != self.selected.sum():
                raise ValueError('仅收到部分动作的药剂回执')
            result.update(item_activations=supplies(self.debits),
                          item_cancellations=supplies(self.selected-self.debits))
        return result
