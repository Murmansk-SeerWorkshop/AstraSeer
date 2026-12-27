"""One frozen training batch and independent causal replay. No optimizer entry points."""
import numpy as np
import torch

from .action_stats import ActionCounts
from .actions import ACTION_COUNT, commands
from .baselines import choose, reply_rng
from .diagnose import Openings
from .env import Arena, _ObservedBattle
from .input_quality import Inputs, source_counts
from .model import bar_only
from .observation import report_view, unpack
from .optimize import imitation_batch, imitation_objective, ppo_batch, ppo_objective
from .reports import encode_report
from .train import sample_iteration
from .trainability import Profile, _CAPABILITIES, _needs
from .vector import GAMMA, Vector


class _RecordingVector(Vector):
    """Keep neural replies after both actions commit, solely for local re-simulation."""
    def start(self, plan, *, opponent, split, **kwargs):
        if split != 'train':
            raise ValueError('预检只允许训练开局')
        self.plan, self.rival, self.replies = plan, opponent, []
        return super().start(plan, opponent=opponent, split=split, **kwargs)

    def step(self, actions):
        result = super().step(actions)
        if self.rival == 'network':
            self.replies.append(actions[:, 1].copy())
        return result


def _replay_sample(profile, group, data, inventory):
    openings, count = None, 0
    for col, (seed, side) in enumerate(group.plan):
        other = 1-side
        arena = Arena(seed, split='train', inventory=inventory)
        arena.reset()
        if openings is None:
            openings = Openings(arena)
        openings.record(arena)
        arena.battle = _ObservedBattle(**arena.setup, audit=True)
        profile.start(arena.battle, [side])
        views = arena.views()
        rng = reply_rng(seed)
        for t in range(int(data['valid'][:, col].sum())):
            row = data['rows'][t, col]
            if arena.battle.done or not np.array_equal(row, views[side]):
                raise ValueError('采样观测与独立重算的决策前单侧观测不同')
            action = int(data['action'][t, col])
            profile.decision(row, action, side=side)
            reply = (int(group.replies[t][col]) if group.rival == 'network'
                     else choose(group.rival, views[other], rng))
            before = arena.battle.public.potential(side)
            with profile.item_phase(arena.battle, {side: action}):
                views = arena.step(reply, action) if side else arena.step(action, reply)
            after = (arena.result()[side] if arena.battle.done else
                     GAMMA * arena.battle.public.potential(side))
            if np.float32(after-before) != data['reward'][t, col]:
                raise ValueError('采样回报与独立重算的公开势能和终局不一致')
            count += 1
        profile.finish(arena.battle, {side: int(data['outcome'][col])})
    result = openings.report()
    result['openings'] = result.pop('matched_openings')
    return result, count


def _bars(result, rows):
    # No legal actions can be inferred from the bar-only projection.
    for row in bar_only(torch.from_numpy(rows)).numpy():
        result.add(row)


def choice_signal(batch):
    """Selected-logit derivative of PPO's unaveraged gain at ratio one, without backward."""
    active = batch.active
    actions = batch.actions[active].cpu().numpy()
    advantage = batch.advantages[active].cpu().numpy().astype(float)
    logp = batch.old_logp[active].cpu().numpy().astype(float)
    signal = advantage * (-np.expm1(logp))
    if not np.isfinite(signal).all() or (logp > 0).any():
        raise ValueError('出招信号或实际选择的概率不合法')

    def summarize(values):
        values = np.asarray(values, dtype=float)
        return dict(n=len(values), positive=int((values > 0).sum()), negative=int((values < 0).sum()),
                    mean_abs=float(np.abs(values).mean()) if len(values) else None)

    available = dict.fromkeys(_CAPABILITIES, 0)
    selected = {k: [] for k in available}
    # Only chosen, non-forced actions have a sampled selected-logit term.
    rows = batch.rows[active].cpu().numpy()
    for row, action, term in zip(rows, actions, signal, strict=True):
        _, units, _, moves, _, mask = unpack(row)
        for effect, need in _needs(units, moves).items():
            slots = _CAPABILITIES[effect]
            if need and any(mask[i] for i in slots):
                available[effect] += 1
                if action in slots:
                    selected[effect].append(term)
    return dict(slots=[summarize(signal[actions == i]) for i in range(ACTION_COUNT)],
                at_need={k: dict(summarize(vals), available=available[k]) for k, vals in selected.items()})


@torch.inference_mode()
def simulation(learner, hp, workers):
    """Use the trainer's opponent draw, unpaired seats, sampled actions and episode count."""
    workers = min(workers, hp['episodes'])
    if not learner.history.entries:
        # An actual run would take its first snapshot *after* the pending imitation epochs.
        learner.history.add(learner.policy, 0)
    tally = ActionCounts()
    with _RecordingVector(workers) as group:
        opponent, _, _, data, elapsed = sample_iteration(learner, group, hp, action_stats=tally)
    net = learner.policy.train()
    batch = ppo_batch(data, hp['device'])
    kl, losses = [], []
    for idx in torch.randperm(hp['episodes'], device=hp['device']).split(hp['batch']):
        terms = ppo_objective(net, batch, idx, **{key: hp[key] for key in
                              ('clip', 'entropy', 'outcome_weight', 'sparse_weight')})
        if terms is None:
            continue
        if not torch.isfinite(torch.stack(terms)).all():
            raise ValueError('PPO 前向损失出现非有限值')
        kl.append(float(terms.kl))
        losses.append(float(terms.loss))
    if not kl or max(kl) > hp['target_kl']:
        raise ValueError('冻结策略的 GRU 整局重算未通过训练端 KL 检查')
    profile, bars = Profile(), Inputs()
    sampling, replayed = _replay_sample(profile, group, data, hp['inventory'])
    valid = data['valid']
    n, padding = int(valid.sum()), int((~valid).sum())
    if replayed != n or int(batch.active.sum()) != profile.inputs.voluntary:
        raise ValueError('自主选择的数量与实际策略损失掩码不一致')
    _bars(bars, data['rows'][valid])
    forward = dict(actor_steps=int(batch.active.sum()), batches=len(kl),
                   choice_signal=choice_signal(batch),
                   max_kl=max(kl), mean_batch_loss=sum(losses)/len(losses))
    throughput = dict(workers=workers, steps=n, padding_steps=padding,
                      padding_fraction=round(padding/(n+padding), 6),
                      trajectory_bytes=sum(a.nbytes for a in data.values() if isinstance(a, np.ndarray)),
                      seconds=round(elapsed, 6), steps_per_second=round(n/elapsed, 2))
    result = dict(profile.report(), games=hp['episodes'], opponent=opponent, bars=bars.report(),
                  replayed_steps=replayed, forward=forward)
    counts = tally.report()
    if (counts['action_counts'] != [s['selected'] for s in result['slots']]
            or counts['legal_counts'] != [s['legal'] for s in result['slots']]
            or counts['item_activations'] != {k: r['used'] for k, r in result['items'].items()}):
        raise ValueError('训练端动作统计、扣药数量与独立重算不一致')
    return result, sampling, throughput


def _replay_human(profile, game, episodes):
    battle = _ObservedBattle(**game.setup, audit=True)
    profile.start(battle, game.sides)
    for t, step in enumerate(game.steps):
        labels = {}
        for episode in episodes:
            side = episode.side
            slots = commands(battle, side)
            row = encode_report(episode.reports[t])
            if (slots[episode.actions[t]] != step[('left', 'right')[side]]
                    or not np.array_equal(row, encode_report(report_view(battle, side, slots)))):
                raise ValueError('人工示范的决策前观测或动作在独立重算时不一致')
            labels[side] = episode.actions[t]
            profile.decision(row, labels[side], side=side)
        battle.public.begin()
        with profile.item_phase(battle, labels):
            battle.step(step['left'], step['right'])
        battle.refresh()
    profile.finish(battle, {e.side: e.score for e in episodes})


@torch.inference_mode()
def human(net, games, hp):
    """One forward-only epoch, preserving the real game's perspective grouping."""
    if not games or any(g.split != 'train' for g in games):
        raise ValueError('人工预检只允许经过整局验收的训练分组')
    net.train()
    profile, bars = Profile(), Inputs()
    losses, count = [], 0
    # Avoid changing the continuation draw when already-completed demonstrations
    # are rechecked alongside an explicit --resume.
    rng = torch.Generator().set_state(torch.get_rng_state())
    for block in torch.randperm(len(games), generator=rng).split(hp['batch']):
        episodes = []
        for i in block.tolist():
            current = games[i].episodes
            _replay_human(profile, games[i], current)
            episodes.extend(current)
        tensors = imitation_batch(episodes, hp['device'], with_returns=True)
        _bars(bars, tensors[0][tensors[2]].cpu().numpy())
        terms = imitation_objective(net, tensors, outcome_weight=hp['outcome_weight'],
                                    sparse_weight=hp['sparse_weight'])
        if terms is None:
            continue
        if not torch.isfinite(torch.stack(terms[:5])).all():
            raise ValueError('模仿前向损失出现非有限值')
        losses.append(float(terms[0]))
        count += len(terms[-1])
    if not count or count != profile.inputs.voluntary:
        raise ValueError('示范没有自主决策或数量与策略损失掩码不一致')
    forward = dict(actor_steps=count, batches=len(losses), mean_batch_loss=sum(losses)/len(losses))
    return dict(profile.report(), **source_counts(games), bars=bars.report(),
                replayed_steps=profile.inputs.size, forward=forward)
