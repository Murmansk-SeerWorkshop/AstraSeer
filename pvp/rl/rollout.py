"""Deterministic seating and clean episode boundaries for recurrent inference."""
import numpy as np
import torch

from .actions import ACTION_COUNT, DEFAULT_INVENTORY
from .baselines import BASELINES
from .model import bar_only


def _act(model, rows, state, sample):
    x = torch.as_tensor(rows, device=next(model.parameters()).device)
    logits, values, outcomes, state = model.predict_all(x[None], state)
    logp = logits[0].log_softmax(-1)
    index = torch.multinomial(logp.exp(), 1) if sample else logp.argmax(-1, keepdim=True)
    return (index[:, 0].cpu().numpy(), logp.gather(1, index)[:, 0].cpu().numpy(),
            values[0].cpu().numpy(), outcomes[0], state)


@torch.inference_mode()
def play(group, net, plan, opponent, *, split, sample=False,
         inventory=DEFAULT_INVENTORY, season=None, collect_predictions=False, action_stats=None):
    """One trainee per column, with a fresh GRU state for each side of each game."""
    if type(sample) is not bool or sample and split != 'train':
        raise ValueError('训练轨迹只允许使用训练分组')
    if sample and collect_predictions:
        raise ValueError('成对预测记录仅用于离线评估')
    net.eval()
    neural = not isinstance(opponent, str)
    if neural:
        opponent.eval()
    elif opponent not in BASELINES:
        raise ValueError('请提供单侧基线或同版本神经网络')
    rows = group.start(plan, opponent='network' if neural else opponent, split=split,
                       inventory=inventory, season=season)
    on = np.ones(len(plan), dtype=bool)
    history = other_history = sparse_history = None
    record = {k: [] for k in ('rows', 'action', 'logp', 'value', 'reward', 'valid')}
    forecasts = {key: [[] for _ in plan] for key in ('full', 'bars')}
    for _ in range(128):
        action, logp, value, logits, history = _act(net, rows[:, 0], history, sample)
        if neural:
            reply, _, _, _, other_history = _act(opponent, rows[:, 1], other_history, sample)
        else:
            reply = np.zeros_like(action)
        after, reward, done, scores = group.step(np.stack((action, reply), axis=1))
        if action_stats is not None:
            action_stats.add(rows[on, 0, -ACTION_COUNT:], action[on], consumed=group.last_consumed[on])
        if sample:
            for dest, item in zip(record.values(), (rows[:, 0], action, logp, value, reward, on),
                                  strict=True):
                dest.append(item)
        if collect_predictions:
            x = torch.as_tensor(rows[:, 0], device=next(net.parameters()).device)[None]
            _, _, sparse, sparse_history = net.predict_all(bar_only(x), sparse_history,
                                                          allow_empty=True)
            for key, prediction in (('full', logits), ('bars', sparse[0])):
                for i, triple in enumerate(prediction.cpu().tolist()):
                    if on[i]:
                        forecasts[key][i].append(triple)
        if done.all():
            if sample:
                data = {k: np.stack(v) for k, v in record.items()}
                data.update(split='train', outcome=scores.copy())
                return scores, data
            if collect_predictions:
                return scores, {key: [(seq, int(s)) for seq, s in zip(batch, scores, strict=True)]
                                for key, batch in forecasts.items()}
            return scores, None
        rows, on = after, ~done
    raise RuntimeError('50 回合内超过 128 次决策，请检查补位循环')
