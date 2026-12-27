"""Recurrent PPO, supervised human decisions and prioritized fictitious self-play."""
from typing import NamedTuple

import numpy as np
import torch
from torch.nn import functional as F

from .action_stats import ActionCounts
from .actions import ACTION_COUNT
from .model import bar_only
from .observation import WIDTH
from .vector import GAMMA


class History:
    """Frozen CPU opponents. Win/loss statistics always use the learner's perspective."""

    def __init__(self, capacity=8):
        if type(capacity) is not int or capacity < 1:
            raise ValueError('历史池至少保留一个快照')
        self.capacity = capacity
        self.entries = []

    def add(self, policy, update):
        if (type(update) is not int or update < 0
                or self.entries and update <= self.entries[-1]['update']):
            raise ValueError('快照更新序号须递增')
        weights = {k: v.detach().cpu().clone() for k, v in policy.state_dict().items()}
        self.entries.append(dict(update=update, games=0, points=0., weights=weights))
        self.entries = self.entries[-self.capacity:]

    def record(self, index, results):
        if not len(results) or not np.isin(results, (-1, 0, 1)).all():
            raise ValueError('历史对手需要完整胜平负结果')
        row = self.entries[index]
        row['games'] += len(results)
        row['points'] += sum((float(x)+1)/2 for x in results)

    def table(self):
        result = []
        for row in self.entries:
            p = (1 + row['points'])/(2 + row['games'])
            result.append(dict(update=row['update'], games=row['games'],
                               points=row['points'], weight=max(.05, (1-p)**2)))
        return result

    def choose(self, rng):
        if not self.entries:
            raise ValueError('历史池尚无快照')
        weights = [r['weight'] for r in self.table()]
        return rng.choices(range(len(weights)), weights)[0]


def advantages(rewards, values, valid, gamma=GAMMA, lam=.96):
    """GAE for complete episodes. Every column terminates at its last true step."""
    if (values.ndim != 2 or not len(values) or rewards.shape != values.shape
            or valid.shape != values.shape or valid.dtype != torch.bool
            or not valid[0].all() or (valid[1:] & ~valid[:-1]).any()
            or not 0 <= gamma <= 1 or not 0 <= lam <= 1):
        raise ValueError('每列必须是无间断的完整对局')
    future = torch.zeros_like(values[0])
    trace = torch.zeros_like(future)
    result = torch.zeros_like(values)
    for i in reversed(range(len(values))):
        delta = rewards[i] + gamma*future - values[i]
        trace = torch.where(valid[i], delta + gamma*lam*trace, 0.)
        future = torch.where(valid[i], values[i], 0.)
        result[i] = trace
    return result, torch.where(valid, result + values, 0.)


def _classification(logits, outcome, valid):
    # Equal total weight for each episode, irrespective of decisions or replacements.
    targets = (outcome.long()+1).expand_as(valid)
    nll = F.cross_entropy(logits.transpose(1, 2), targets, reduction='none')
    weight = valid / valid.sum(0)
    loss = (nll * weight).sum(0).mean()
    accuracy = ((logits.argmax(-1) == targets) * weight).sum(0).mean()
    return loss, accuracy


def _heads(net, rows, outcomes, valid, sparse_weight):
    logits, value, forecast, _ = net.predict_all(rows)
    nll, accuracy = _classification(forecast, outcomes, valid)
    if sparse_weight:
        # Sparse reports train only the outcome head and the shared encoder.
        _, _, sparse, _ = net.predict_all(bar_only(rows), allow_empty=True)
        sparse_nll, _ = _classification(sparse, outcomes, valid)
        auxiliary = (nll + sparse_weight * sparse_nll) / (1 + sparse_weight)
    else:
        auxiliary = nll
    return logits, value, auxiliary, nll.detach(), accuracy.detach()


def _update(net, optim, loss):
    if not torch.isfinite(loss):
        raise FloatingPointError('损失出现非有限值，未执行更新')
    optim.zero_grad(set_to_none=True)
    loss.backward()
    norm = torch.nn.utils.clip_grad_norm_(net.parameters(), .5, error_if_nonfinite=True)
    optim.step()
    return norm


def _check_batch(rows, actions, valid, outcomes):
    if (rows.ndim != 3 or rows.shape[-1] != WIDTH or actions.shape != rows.shape[:2]
            or valid.shape != actions.shape or valid.dtype != torch.bool
            or actions.dtype != torch.long or not torch.isfinite(rows).all()
            or outcomes.shape != (rows.shape[1],) or outcomes.dtype not in (torch.int8, torch.long)
            or (outcomes < -1).any() or (outcomes > 1).any()
            or (actions < 0).any() or (actions >= ACTION_COUNT).any()):
        raise ValueError('轨迹形状、动作或终局标签不合法')
    legal = rows[..., -ACTION_COUNT:]
    if (not ((legal == 0) | (legal == 1)).all()
            or not legal.gather(-1, actions[..., None]).squeeze(-1)[valid].all()):
        raise ValueError('轨迹包含掩码外动作')


class PPOBatch(NamedTuple):
    rows: torch.Tensor
    actions: torch.Tensor
    old_logp: torch.Tensor
    valid: torch.Tensor
    outcomes: torch.Tensor
    active: torch.Tensor
    advantages: torch.Tensor
    returns: torch.Tensor


class PPOObjective(NamedTuple):
    loss: torch.Tensor
    policy_loss: torch.Tensor
    entropy: torch.Tensor
    kl: torch.Tensor
    clip_fraction: torch.Tensor
    value_mse: torch.Tensor
    outcome_nll: torch.Tensor
    outcome_accuracy: torch.Tensor


def ppo_batch(data, device):
    """Validate, mask and normalize once, before any optimization."""
    if data.get('split') != 'train':
        raise ValueError('PPO 只接受训练分组的现场采样')
    x, actions, old, base, rewards, valid, outcomes = (
        torch.as_tensor(data[k], device=device)
        for k in ('rows', 'action', 'logp', 'value', 'reward', 'valid', 'outcome'))
    _check_batch(x, actions, valid, outcomes)
    if any(t.shape != valid.shape or not torch.isfinite(t[valid]).all() for t in (old, base, rewards)):
        raise ValueError('轨迹存在非有限值或形状不符')
    active = valid & (x[..., -ACTION_COUNT:].sum(-1) > 1)
    adv, returns = advantages(rewards, base, valid)
    if not active.any():
        raise ValueError('本批无自主决策')
    chosen = adv[active]
    scale = chosen.std(unbiased=False)
    if scale > 1e-6:
        adv = (adv - chosen.mean()) / scale
    return PPOBatch(x, actions, old, valid, outcomes, active, adv, returns)


def ppo_objective(net, batch, idx, *, clip, entropy, outcome_weight, sparse_weight):
    """One forward pass, shared with the read-only training preview."""
    x, actions, old, valid, outcomes, active, adv, returns = batch
    take = active[:, idx]
    if not take.any():
        return None
    keep = valid[:, idx]
    logits, value, auxiliary, nll, accuracy = _heads(
        net, x[:, idx], outcomes[idx], keep, sparse_weight)
    logp = logits[take].log_softmax(-1)
    selected = actions[:, idx][take].unsqueeze(1)
    delta = logp.gather(1, selected).squeeze(1) - old[:, idx][take]
    ratio = delta.exp()
    kl = (ratio-1-delta).mean()
    if not torch.isfinite(kl):
        raise FloatingPointError('策略概率变化非有限')
    gain = adv[:, idx][take]
    actor = -torch.minimum(ratio*gain, ratio.clamp(1-clip, 1+clip)*gain).mean()
    ent = -(logp.exp()*logp).sum(-1).mean()
    critic = ((value-returns[:, idx])[keep]**2).mean()
    loss = actor + .5*critic + outcome_weight*auxiliary - entropy*ent
    clipped = ((ratio-1).abs() > clip).float().mean()
    return PPOObjective(loss, actor, ent, kl, clipped, critic, nll, accuracy)


def ppo(net, optim, data, *, epochs, batch, device, clip=.2, entropy=.012,
        outcome_weight=.25, sparse_weight=.5, target_kl=.03):
    """Shuffle whole matches. Replay from the initial recurrent state each epoch."""
    if (min(epochs, batch) < 1 or not 0 < clip < 1 or not 0 <= entropy <= 1
            or not 0 < outcome_weight <= 1 or not 0 <= sparse_weight <= 1
            or not 0 < target_kl <= 1):
        raise ValueError('PPO 参数不合法')
    net.train()
    prepared = ppo_batch(data, device)
    valid, active = prepared.valid, prepared.active
    stats = []
    stopped = False
    for _ in range(epochs):
        for idx in torch.randperm(valid.shape[1], device=device).split(batch):
            terms = ppo_objective(net, prepared, idx, clip=clip, entropy=entropy,
                                  outcome_weight=outcome_weight, sparse_weight=sparse_weight)
            if terms is None:
                continue
            if terms.kl > target_kl:
                if not stats:
                    raise ValueError('开始更新时概率已偏离现场策略，请重新采样完整对局')
                stopped = True
                break
            norm = _update(net, optim, terms.loss)
            stats.append(torch.stack((*terms, norm)).detach())
        if stopped:
            break
    means = torch.stack(stats).mean(0).cpu().tolist()
    names = (*PPOObjective._fields, 'grad_norm')
    return dict(zip(names, means, strict=True), actor_steps=int(active.sum()),
                forced_steps=int(valid.sum()-active.sum()), batches=len(stats), kl_stop=stopped)


def imitation_batch(episodes, device, *, with_returns=False):
    """Pad each human perspective to the longest in this minibatch."""
    lengths = [len(e.actions) for e in episodes]
    shape = max(lengths), len(episodes)
    x = np.zeros((*shape, WIDTH), dtype=np.float32)
    x[..., -ACTION_COUNT] = 1
    actions = np.zeros(shape, dtype=np.int64)
    valid = np.zeros(shape, dtype=bool)
    returns = np.zeros(shape, dtype=np.float32) if with_returns else None
    scores = np.zeros(len(episodes), dtype=np.int64)
    for i, episode in enumerate(episodes):
        stop = lengths[i]
        x[:stop, i], actions[:stop, i], scores[i] = episode.arrays()
        valid[:stop, i] = True
        if with_returns:
            # The shaped rewards telescope to gamma**remaining * score - Phi(t).
            discounts = GAMMA ** np.arange(stop-1, -1, -1)
            returns[:stop, i] = scores[i] * discounts - episode.potentials
    tensors = tuple(torch.as_tensor(a, device=device) for a in (x, actions, valid, scores))
    _check_batch(*tensors)
    if with_returns:
        return *tensors, torch.as_tensor(returns, device=device)
    return tensors


def imitation_objective(net, tensors, *, outcome_weight, sparse_weight):
    x, actions, valid, scores, target = tensors
    active = valid & (x[..., -ACTION_COUNT:].sum(-1) > 1)
    if not active.any():
        return None
    logits, value, auxiliary, nll, accuracy = _heads(net, x, scores, valid, sparse_weight)
    selected, labels = logits[active], actions[active]
    actor = F.cross_entropy(selected, labels)
    critic = ((value[valid] - target[valid])**2).mean()
    loss = actor + .5*critic + outcome_weight*auxiliary
    return loss, actor, critic, nll, accuracy, selected.detach(), labels


def imitate_epoch(net, optim, games, *, batch, device, outcome_weight=.25, sparse_weight=.5):
    """Warm-start from explicit human choices. Keep all perspectives of one game together."""
    if not games or batch < 1 or any(g.split != 'train' for g in games):
        raise ValueError('模仿只允许经过整局验收的训练分组')
    net.train()
    total, count, correct, stats = 0., 0, 0, []
    tally = ActionCounts()
    for block in torch.randperm(len(games)).split(batch):
        episodes = [e for index in block.tolist() for e in games[index].episodes]
        tensors = imitation_batch(episodes, device, with_returns=True)
        terms = imitation_objective(net, tensors, outcome_weight=outcome_weight,
                                    sparse_weight=sparse_weight)
        if terms is None:
            continue
        loss, actor, critic, nll, accuracy, selected, labels = terms
        x, _, valid, _, _ = tensors
        legal = x[..., -ACTION_COUNT:]
        active = valid & (legal.sum(-1) > 1)
        tally.add(legal[active].cpu().numpy(), labels.cpu().numpy())
        norm = _update(net, optim, loss)
        total += float(actor.detach()) * len(labels)
        correct += int((selected.argmax(-1) == labels).sum())
        count += len(labels)
        stats.append(torch.stack((nll, accuracy, critic, norm)).detach())
    if not count:
        raise ValueError('示范没有自主决策')
    means = torch.stack(stats).mean(0).cpu().tolist()
    return dict(zip(('outcome_nll', 'outcome_accuracy', 'value_mse', 'grad_norm'), means, strict=True),
                cross_entropy=total/count, train_agreement=correct/count, actor_steps=count,
                **tally.report())
