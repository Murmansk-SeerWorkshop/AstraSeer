"""Supervised simulation prior. NumPy is needed for simulation and fitting only."""
from dataclasses import dataclass
from time import perf_counter

from . import calibration
from .prior_features import advance, read
from .prior_fit import PSEUDOCOUNT, fit
from .prior_games import pairs


@dataclass
class _Batch:
    x: object
    y: object
    w: object
    games: object
    openings: list
    counts: dict


def _batch(split, seed, count):
    """Use final scores only as targets. Both sides together weigh one per game."""
    import numpy as np

    features, labels, weights, games, openings = [], [], [], [], []
    outcomes = [0, 0, 0]
    for i, pair in enumerate(pairs(split, seed, count)):
        if len(pair) != 2:
            raise ValueError('需要完整换边对')
        for seat, (views, score) in enumerate(pair):
            if (type(score) is not int or score not in (-1, 0, 1) or len(views) != 2
                    or not views[0] or len(views[0]) != len(views[1])):
                raise ValueError('需要完整对局、双方等长观测和有效结局')
            outcomes[score+1] += 1
            for sequence, target in zip(views, (score+1, 1-score)):
                state = None
                openings.append(len(features))
                weight = .5/len(sequence)
                for report in sequence:
                    row, state = advance(read(report), state)
                    features.append(row)
                    labels.append(target)
                    weights.append(weight)
                    games.append(2*i + seat)
    if sum(outcomes) != 2*count:
        raise ValueError('缺少完整换边对局')
    counts = dict(seed=seed, pairs=count, games=2*count, reports=len(labels), left=outcomes)
    return _Batch(np.asarray(features), np.asarray(labels), np.asarray(weights),
                  np.asarray(games), openings, counts)


def _metrics(z, y, w):
    result = calibration.metrics(z, y, w)
    return {k: result[k] for k in ('brier', 'nll', 'win_ece')}


def _losses(z, y):
    import numpy as np

    z = z-z.max(axis=1, keepdims=True)
    p = np.exp(z)
    p /= p.sum(axis=1, keepdims=True)
    return {'brier': ((p-np.eye(3)[y])**2).sum(axis=1),
            'nll': -np.log(p[np.arange(len(y)), y].clip(1e-300))}


def _compare(batch, raw, temperature, constant):
    """Predeclared acceptance check. One independent unit is a seat-swapped seed."""
    import numpy as np

    y, w = batch.y, batch.w
    z = raw / temperature
    base = np.broadcast_to(constant, z.shape)
    first = batch.openings
    result = dict(constant=_metrics(base, y, w), raw=_metrics(raw, y, w),
                  model=_metrics(z, y, w), opening=_metrics(z[first], y[first], None),
                  upper95={})
    baseline = _losses(base, y)
    for key, losses in _losses(z, y).items():
        by_pair = np.bincount(batch.games//2, weights=w*(losses-baseline[key]))/2
        # Upper endpoint of a normal-approximation two-sided interval for
        # model minus baseline. Never treat individual frames as independent.
        margin = 1.96*by_pair.std(ddof=1)/np.sqrt(len(by_pair)) if len(by_pair) > 1 else 100.
        result['upper95'][key] = float(by_pair.mean() + margin)
    return result


def train(seed, train_pairs, calibration_pairs, validation_pairs, progress=None):
    import numpy as np

    if (type(seed) is not int or not 0 <= seed <= 2**63-30000
            or any(type(n) is not int or not 1 <= n <= 4096
                   for n in (train_pairs, calibration_pairs, validation_pairs))):
        raise ValueError('每阶段需要 1～4096 对，起始种子须为非负 63 位整数并预留 30000')
    counts = {}

    def collect(name, start, n):
        t = perf_counter()
        batch = _batch('train' if name == 'train' else 'validation', start, n)
        counts[name] = batch.counts
        if progress:
            progress(name, batch.counts, perf_counter()-t)
        return batch

    sample = collect('train', seed, train_pairs)
    if len(np.unique(sample.y)) < 2:
        raise ValueError('训练只有一种结果，不能拟合，请增加换边对数')
    coef = fit(sample.x, sample.y, sample.w)
    freq = np.bincount(sample.y, weights=sample.w, minlength=3) + PSEUDOCOUNT
    constant = np.log(freq/freq.sum())
    del sample
    temp = collect('calibration', seed+10000, calibration_pairs)
    temperature = float(calibration.fit_temperature(temp.x @ coef, temp.y, temp.w))
    del temp
    hold = collect('validation', seed+20000, validation_pairs)
    metrics = _compare(hold, hold.x @ coef, temperature, constant)
    return dict(samples=counts, metrics=metrics, temperature=temperature, weights=coef.tolist())
