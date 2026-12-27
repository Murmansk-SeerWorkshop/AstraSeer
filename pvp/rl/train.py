"""Train on complete standard games. Use --dry-run to inspect without writing or updating."""
import argparse
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter

from .actions import ACTION_COUNT, DEFAULT_INVENTORY, INVENTORY_MODES
from .artifacts import canonical, write_json
from .demonstrations import human_assignments, read_corpus
from .runtime import Learner, Metrics, config, configure, console_config, read_state, run_lock

DEFAULTS = dict(seed=47, threads=1, episodes=32, batch=8, epochs=3, imitate=0, lr=.0004,
                snapshot=5, capacity=8, device='cpu', inventory=DEFAULT_INVENTORY, clip=.2,
                entropy=.012, outcome_weight=.25, sparse_weight=.5, target_kl=.03)
OPPONENT_PERCENT = dict(random=5, damage=10, balanced=20, latest=20, history=45)


def argument_parser(*, preview=False, description=__doc__):
    p = argparse.ArgumentParser(description=description)
    p.add_argument('output', type=Path, nargs='?' if preview else None, metavar='RUN',
                   help='新的空目录，建议放在 .cache/ 下')
    source = p.add_mutually_exclusive_group()
    source.add_argument('--initial', type=Path, help='兼容的 policy.pt，只载入模型权重')
    source.add_argument('--resume', action='store_true', help='恢复完整训练状态和随机流')
    p.add_argument('--demonstrations', type=Path, help='已人工确认的整局 JSONL')
    p.add_argument('--updates', required=not preview, type=int,
                   help='目标累计 PPO 更新次数，0 表示只模仿')
    p.add_argument('--dry-run', action='store_true', help='验证配置和数据，不写文件或执行优化')
    p.add_argument('--purpose', choices=('training', 'quick'),
                   help='默认 training，快速实验指定 quick，恢复时沿用原用途')
    p.add_argument('--workers', type=int, default=1, help='CPU 对战进程数，默认 1')
    p.add_argument('--save-every', type=int, default=1, help='PPO 检查点间隔，默认每次')
    for name, default in DEFAULTS.items():
        choices = dict(device=('cpu', 'cuda', 'mps'), inventory=INVENTORY_MODES).get(name)
        helptext = '有人工示范时默认 3 轮，否则 0' if name == 'imitate' else f'默认 {default}'
        p.add_argument('--' + name.replace('_', '-'), type=type(default), choices=choices, help=helptext)
    return p


def arguments(argv):
    return argument_parser().parse_args(argv)


def validate_hyperparameters(hp):
    if (hp.keys() != DEFAULTS.keys() or any(type(hp[k]) is not type(d) for k, d in DEFAULTS.items())
            or min(hp['threads'], hp['episodes'], hp['batch'], hp['epochs'],
                   hp['snapshot'], hp['capacity']) < 1
            or hp['device'] not in ('cpu', 'cuda', 'mps') or hp['inventory'] not in INVENTORY_MODES
            or hp['imitate'] < 0 or not 0 <= hp['seed'] < 2**63
            or not 0 < hp['lr'] < 1 or not 0 < hp['clip'] < 1
            or not 0 <= hp['entropy'] <= 1 or not 0 < hp['outcome_weight'] <= 1
            or not 0 <= hp['sparse_weight'] <= 1 or not 0 < hp['target_kl'] <= 1):
        raise ValueError('设备、种子、学习率、批量、损失权重或更新参数不合法')


def _resolve(a, state, *, require_progress=False):
    original = state['config']['hyperparameters'] if state is not None else {}
    hp = {}
    for key, default in DEFAULTS.items():
        supplied = getattr(a, key)
        if key == 'imitate' and a.demonstrations:
            default = 3
        hp[key] = original.get(key, default) if supplied is None else supplied
    validate_hyperparameters(hp)
    if min(a.workers, a.save_every) < 1 or a.updates < 0 or not (a.updates or hp['imitate']):
        raise ValueError('进程、存档间隔或目标轮数不合法')
    if state is not None:
        if (hp != original or state['updates'] > a.updates
                or (require_progress or not a.dry_run) and state['updates'] == a.updates
                and state['imitation_epochs'] == hp['imitate']):
            raise ValueError('接续时超参数须一致且累计目标须高于已有进度')
    return hp


def _sources(a, hp, state, initial, *, training_only=False):
    previous = state['config']['provenance'] if state is not None else {}
    meta = dict(previous)
    meta['purpose'] = a.purpose or previous.get('purpose', 'training')
    if meta['purpose'] not in ('training', 'quick'):
        raise ValueError('不可接续未训练或烟测模型')
    inherited = dict(provenance=previous)
    if initial is not None:
        inherited = initial.metadata
        meta['initial_sha256'] = initial.checkpoint_sha256
        meta['human_assignments'] = human_assignments(inherited)
    games = []
    heldout = 0
    if a.demonstrations:
        if not hp['imitate']:
            raise ValueError('提供人工示范时需指定正的模仿轮数')
        corpus, meta['demonstrations_sha256'] = read_corpus(
            a.demonstrations, training_only=training_only)
        meta['human_assignments'] = human_assignments(inherited, corpus, meta['demonstrations_sha256'])
        games = [g for g in corpus if g.split == 'train']
        heldout = len(corpus) - len(games)
        if not games:
            raise ValueError('示范文件没有可用于训练的完整人工对局')
        meta['human_games'] = len(games)
    elif hp['imitate'] > (state['imitation_epochs'] if state is not None else 0):
        raise ValueError('仍有人工模仿轮次待完成，请提供完全相同的 --demonstrations 文件')
    if state is not None and previous != meta:
        raise ValueError('接续时不能更换人工示范或初始策略')
    return games, meta, heldout


def prepare(a, hp, state, *, training_fingerprint=None):
    """Shared source, model, optimizer, RNG and journal validation, without a step."""
    from .model import load_policy
    initial = load_policy(a.initial) if a.initial else None
    games, provenance, heldout = _sources(
        a, hp, state, initial, training_only=training_fingerprint is not None)
    configure(hp['device'], hp['threads'], hp['seed'])
    settings = config(hp, provenance, training_fingerprint=(
        training_fingerprint if state is None else None))
    learner = Learner(settings, state=state, initial=initial)
    logs = Metrics(a.output or Path('.'), state['metrics'] if state else None,
                   dry_run=a.dry_run or training_fingerprint is not None, expected=state)
    return learner, games, logs, heldout


def opponent_kind(draw):
    """One opponent family per PPO iteration, not a new adversary each turn."""
    if not 0 <= draw < 1:
        raise ValueError('对手采样值应在 [0, 1) 范围内')
    cutoff = 0
    for name, probability in OPPONENT_PERCENT.items():
        cutoff += probability
        if draw < cutoff/100:
            return name
    raise ValueError('对手配比不足 100%')


def _opponent(learner):
    name = opponent_kind(learner.rng.random())
    if name == 'latest':
        return 'latest', learner.policy, None
    if name != 'history':
        return name, name, None
    index = learner.history.choose(learner.rng)
    entry = learner.history.entries[index]
    learner.opponent.load_state_dict(entry['weights'])
    return f"snapshot-{entry['update']}", learner.opponent, index


def sample_iteration(learner, group, hp, *, action_stats=None):
    """Collect one fresh on-policy batch without changing weights or the score table."""
    from .rollout import play

    label, opponent, index = _opponent(learner)
    plan = [(learner.rng.getrandbits(63), (i+learner.updates) % 2) for i in range(hp['episodes'])]
    began = perf_counter()
    scores, data = play(group, learner.policy, plan, opponent, split='train',
                        inventory=hp['inventory'], sample=True, action_stats=action_stats)
    return label, index, scores, data, perf_counter()-began


def _iteration(learner, group, hp):
    from .action_stats import ActionCounts
    from .optimize import ppo

    began = perf_counter()
    tally = ActionCounts()
    label, index, scores, data, duration = sample_iteration(learner, group, hp, action_stats=tally)
    selections = tally.report()
    n = int(data['valid'].sum())
    if len(selections['action_counts']) != ACTION_COUNT or sum(selections['action_counts']) != n:
        raise ValueError('采样动作计数与有效训练步数不符')
    metrics = ppo(learner.policy, learner.optim, data, **{k: hp[k] for k in
                  ('epochs', 'batch', 'device', 'clip', 'entropy',
                   'outcome_weight', 'sparse_weight', 'target_kl')})
    if index is not None:
        learner.history.record(index, scores)
    learner.updates += 1
    learner.steps += n
    if learner.updates % hp['snapshot'] == 0:
        learner.history.add(learner.policy, learner.updates)
    return dict(event='ppo', update=learner.updates, opponent=label, steps=learner.steps,
                games=len(scores), wins=int((scores == 1).sum()), draws=int((scores == 0).sum()),
                losses=int((scores == -1).sum()), score=float((scores.mean()+1)/2),
                decisions=n, **selections, item_uses=sum(selections['item_selections'].values()),
                sampling_steps_per_second=round(n/duration, 2),
                seconds=round(perf_counter()-began, 3), history=learner.history.table(), **metrics)


def main(argv=None):
    a = arguments(argv)
    lock = nullcontext() if a.dry_run else run_lock(a.output, a.resume)
    with lock:
        state = read_state(a.output/'state.pt') if a.resume else None
        hp = _resolve(a, state)
        learner, games, logs, _ = prepare(a, hp, state)
        settings = learner.config
        del state
        if a.dry_run:
            report = dict(dry_run=True, updates=learner.updates, target=a.updates,
                          imitation_epochs=learner.imitation_epochs, config=settings,
                          parameters=sum(p.numel() for p in learner.policy.parameters()))
            print(canonical(dict(report, config=console_config(settings))))
            return report
        from .optimize import imitate_epoch
        from .vector import Vector
        if not a.resume:
            write_json(a.output/'config.json', settings)
            logs.emit(event='init', config=settings)
            learner.save(a.output, logs)
        while learner.imitation_epochs < hp['imitate']:
            start = perf_counter()
            stats = imitate_epoch(learner.policy, learner.optim, games, batch=hp['batch'],
                                  device=hp['device'], outcome_weight=hp['outcome_weight'],
                                  sparse_weight=hp['sparse_weight'])
            learner.imitation_epochs += 1
            if learner.imitation_epochs == hp['imitate']:
                learner.history.add(learner.policy, 0)
            logs.emit(event='imitation', epoch=learner.imitation_epochs,
                      seconds=round(perf_counter()-start, 3), **stats)
            learner.save(a.output, logs)
        if learner.updates < a.updates:
            with Vector(min(a.workers, hp['episodes'])) as group:
                while learner.updates < a.updates:
                    logs.emit(**_iteration(learner, group, hp))
                    if learner.updates == a.updates or learner.updates % a.save_every == 0:
                        learner.save(a.output, logs)
        return dict(updates=learner.updates, imitation_epochs=learner.imitation_epochs,
                    steps=learner.steps)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError) as error:
        raise SystemExit(str(error)) from error
