"""Held-out, seat-swapped evaluation and optional validation-only probability calibration."""
import argparse
from pathlib import Path
from time import perf_counter

from .actions import DEFAULT_INVENTORY, INVENTORY_MODES
from .artifacts import canonical, file_hash, fingerprint, write_json
from .baselines import BASELINES
from .calibration import calibration_record, load_temperatures, summarize_episodes
from .runtime import configure
from .season import Season


def schedule(seed, pairs):
    if (type(seed) is not int or type(pairs) is not int or pairs < 1
            or seed < 0 or seed + pairs > 2**63):
        raise ValueError('成对评估需要正的对局对数和有效整数种子')
    return [(seed+i, seat) for i in range(pairs) for seat in (0, 1)]


def _interval(values):
    """Bootstrap matched pairs via their empirical distribution, using bounded memory."""
    import numpy as np
    if len(values) < 2:
        return None
    points, counts = np.unique(values, return_counts=True)
    rng = np.random.default_rng(716)
    samples = rng.multinomial(len(values), counts / len(values), size=2000)
    means = samples @ points / len(values)
    return np.quantile(means, [.025, .975]).tolist()


def summarize(scores):
    import numpy as np
    result = np.asarray(scores)
    if (not result.size or result.size % 2 or result.ndim != 1 or result.dtype.kind not in 'iu'
            or not np.isin(result, (-1, 0, 1)).all()):
        raise ValueError('每个种子必须有两个阵营的胜平负结果')
    paired = result.reshape(-1, 2)
    points = (1. + paired.mean(1))/2
    wins = (paired == 1).mean(1)
    return dict(pairs=len(points), wins=int((result == 1).sum()), draws=int((result == 0).sum()),
                losses=int((result == -1).sum()), score=float(points.mean()),
                win_rate=float(wins.mean()), score_ci95=_interval(points),
                win_rate_ci95=_interval(wins), seat_scores=((paired.mean(0)+1)/2).tolist())


def latency(net, args):
    """Single-player forward and softmax, including returning probabilities to CPU."""
    import numpy as np
    import torch
    from .env import Arena

    env = Arena(args.seed, split=args.split, inventory=args.inventory)
    x = torch.as_tensor(env.reset()[0], device=args.device)[None, None]
    elapsed = []
    with torch.inference_mode():
        state = None
        for _ in range(55):
            start = perf_counter()
            logits, _, _, state = net.predict_all(x, state)
            logits.softmax(-1).cpu()
            elapsed.append((perf_counter()-start)*1000)
    return np.percentile(elapsed[5:], [50, 95]).round(4).tolist()


def require_policy(path, device, diagnostic):
    from .model import load_policy, trained
    policy = load_policy(path, device=device)
    if not diagnostic and not trained(policy):
        raise ValueError('评估需要已训练模型，未训练或试验权重仅可用于 validation --diagnostic')
    return policy


def human_agreement(path, net, split, device):
    """Score only voluntary decisions. No update, selection or temperature fitting here."""
    import torch
    from .action_stats import ActionCounts
    from .actions import ACTION_COUNT
    from .demonstrations import human_assignments, read_corpus
    from .optimize import imitation_batch

    if split not in ('validation', 'test'):
        raise ValueError('人工示范的留出评测只支持 validation 或 test')
    corpus, checksum = read_corpus(path)
    human_assignments(getattr(net, 'metadata', {}), corpus, checksum)
    games = [g for g in corpus if g.split == split]
    if not games:
        raise ValueError(f'人工示范没有 {split} 整局')
    count = correct = top3 = forced = 0
    targets, predictions = ActionCounts(), ActionCounts()
    loss = 0.
    with torch.inference_mode():
        for g in games:
            x, labels, valid, _ = imitation_batch(g.episodes, device)
            active = valid & (x[..., -ACTION_COUNT:].sum(-1) > 1)
            logits, _, _ = net(x)
            forced += int(valid.sum() - active.sum())
            if not active.any():
                continue
            pred, target = logits[active], labels[active]
            legal = x[..., -ACTION_COUNT:][active].cpu().numpy()
            targets.add(legal, target.cpu().numpy())
            predictions.add(legal, pred.argmax(-1).cpu().numpy())
            loss += float(torch.nn.functional.cross_entropy(pred, target, reduction='sum'))
            correct += int((pred.argmax(-1) == target).sum())
            top3 += int((pred.topk(3).indices == target[:, None]).any(1).sum())
            count += len(target)
    if not count:
        raise ValueError('没有可评测的自主决策')
    return dict(corpus_sha256=checksum, games=len(games), decisions=count, forced=forced,
                cross_entropy=loss/count, top1=correct/count, top3=top3/count,
                targets=targets.report(), predictions=predictions.report())


def arguments(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('model', type=Path)
    p.add_argument('--against', nargs='+', default=list(BASELINES),
                   help='random、damage、balanced 或兼容的 policy.pt，可多选')
    p.add_argument('--split', choices=('validation', 'test'), default='validation')
    p.add_argument('--inventory', choices=INVENTORY_MODES, default=DEFAULT_INVENTORY)
    p.add_argument('--pairs', type=int, default=32, help='每个对手的独立种子数')
    p.add_argument('--seed', type=int, default=910000)
    p.add_argument('--batch', type=int, default=8, help='每个批次的换边对数')
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--threads', type=int, default=1)
    p.add_argument('--device', choices=['cpu', 'cuda', 'mps'], default='cpu')
    p.add_argument('--demonstrations', type=Path, help='可选，额外报告同一留出分组的人工动作一致率')
    p.add_argument('--diagnostic', action='store_true', help='仅在验证集上诊断流程，允许未训练权重')
    temp = p.add_mutually_exclusive_group()
    temp.add_argument('--fit-temperature', type=Path, help='仅用 validation 写出校准文件')
    temp.add_argument('--calibration', type=Path, help='应用已有校准文件，不拟合参数')
    p.add_argument('--output', type=Path)
    a = p.parse_args(argv)
    if min(a.batch, a.workers, a.threads, a.pairs) < 1 or len(set(a.against)) != len(a.against):
        p.error('批量与数量须为正数，不得重复指定相同对手')
    if (a.split != 'validation' and (a.fit_temperature or a.diagnostic)
            or a.diagnostic and a.fit_temperature):
        p.error('校准只能使用正式模型的 validation 对局，流程诊断不能访问 test')
    paths = [path.resolve() for path in (a.output, a.fit_temperature) if path]
    if len(set(paths)) != len(paths) or any(path.exists() for path in paths):
        p.error('输出路径冲突或文件已存在')
    return a


def main(argv=None):
    a = arguments(argv)
    from .action_stats import ActionCounts
    from .rollout import play
    from .vector import Vector

    plan = schedule(a.seed, a.pairs)
    configure(a.device, a.threads, a.seed)
    net = require_policy(a.model, a.device, a.diagnostic)
    season = Season.load()
    labels = [label if label in BASELINES else 'model-'+file_hash(label) for label in a.against]
    if len(set(labels)) != len(labels):
        raise ValueError('同一对手模型被重复输入')
    report = dict(format='seer-evaluation/1', diagnostic=a.diagnostic, model_sha256=net.checkpoint_sha256,
                  purpose=net.metadata['provenance']['purpose'], split=a.split, seed=a.seed,
                  fingerprint=net.metadata['fingerprint'], season=season.fingerprint, inventory=a.inventory,
                  device=a.device, parameters=sum(p.numel() for p in net.parameters()),
                  inference_ms_p50_p95=latency(net, a), results={})
    if a.demonstrations:
        report['human'] = human_agreement(a.demonstrations, net, a.split, a.device)
    temps = dict(full=1., bars=1.)
    if a.calibration:
        temps, report['calibration_sha256'] = load_temperatures(a.calibration, net, temps)
    records = {view: [] for view in temps}
    with Vector(min(a.workers, 2 * min(a.pairs, a.batch))) as group:
        for name, label in zip(a.against, labels, strict=True):
            rival = name if name in BASELINES else require_policy(name, a.device, a.diagnostic)
            if name not in BASELINES and label != 'model-'+rival.checkpoint_sha256:
                raise ValueError('评估期间对手权重发生变化，请固定对手后再试')
            start = perf_counter()
            scores = []
            tally = ActionCounts()
            forecasts = {view: [] for view in temps}
            for pos in range(0, len(plan), 2*a.batch):
                outcomes, samples = play(group, net, plan[pos:pos+2*a.batch], rival,
                                         split=a.split, inventory=a.inventory, season=season,
                                         collect_predictions=True, action_stats=tally)
                scores.extend(outcomes.tolist())
                for view in temps:
                    forecasts[view].extend(samples[view])
                    if a.fit_temperature:
                        records[view].extend(samples[view])
            summary = summarize(scores)
            metrics = summary.copy()
            metrics.update(seconds=round(perf_counter()-start, 2), outcomes=scores, **tally.report())
            metrics['forecast'] = {view: summarize_episodes(episodes, temperature=temps[view])
                                   for view, episodes in forecasts.items()}
            report['results'][label] = metrics
            print(canonical(dict(opponent=label, **summary)), flush=True)
    if fingerprint() != report['fingerprint']:
        raise ValueError('评估期间规则或数据版本发生变化，未保存结果')
    if a.fit_temperature:
        result = calibration_record(net, records['full'], bars=records['bars'], split=a.split,
                                    seed=a.seed, against=labels, inventory=a.inventory)
        write_json(a.fit_temperature, result)
        report['fitted_calibration_sha256'] = file_hash(a.fit_temperature)
    if a.output:
        write_json(a.output, report)
    else:
        print(canonical(report))
    return report


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError) as error:
        raise SystemExit(str(error)) from error
