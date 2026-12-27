"""Temperature scaling on complete validation games, with equal weight per game."""
import json
from math import isfinite

from .artifacts import CLASSES, file_hash, fingerprint, read_snapshot, unique_fields

FORMAT = 'seer-calibration/1'


def _samples(logits, labels, weights):
    import numpy as np

    x = np.asarray(logits, dtype=np.float64)
    y = np.asarray(labels)
    w = np.ones(len(x)) if weights is None else np.asarray(weights, dtype=np.float64)
    if (not x.size or x.ndim != 2 or x.shape[1] != len(CLASSES)
            or y.shape != (len(x),) or y.dtype.kind not in 'iu' or w.shape != y.shape
            or not np.isfinite(x).all() or not np.isfinite(w).all() or (w <= 0).any()
            or not np.isin(y, range(len(CLASSES))).all()):
        raise ValueError('校准需要有限的三分类输出、有效的结局和正权重')
    return x - x.max(1, keepdims=True), y, w/w.sum()


def _softmax(x):
    import numpy as np

    scaled = np.exp(x)
    return scaled / scaled.sum(1, keepdims=True)


def fit_temperature(logits, labels, weights=None):
    """Minimize weighted NLL in inverse temperature, a convex one-dimensional fit."""
    import numpy as np

    x, y, w = _samples(logits, labels, weights)
    if len(np.unique(y)) < 2:
        raise ValueError('校准样本只有一种结局，请增加独立的验证对局')
    if not np.any(x):
        return 1.
    lo, hi = .1, 10.
    truth = x[np.arange(len(x)), y]
    for _ in range(48):
        beta = (lo + hi) / 2
        derivative = w @ ((_softmax(x * beta) * x).sum(1) - truth)
        if derivative < 0:
            lo = beta
        else:
            hi = beta
    return 2 / (lo + hi)


def metrics(logits, labels, weights=None, *, temperature=1.):
    """Equal-width reliability bins for wins. Class order is loss, draw, win."""
    import numpy as np

    if not .1 <= temperature <= 10.:
        raise ValueError('温度范围应为 0.1 至 10')
    x, y, w = _samples(logits, labels, weights)
    p = _softmax(x / temperature)
    target = np.eye(len(CLASSES))[y]
    nll = -np.log(p[np.arange(len(y)), y].clip(1e-300))
    won = target[:, 2]
    win = p[:, 2]
    groups = np.minimum((win*10).astype(int), 9)
    bins, ece = [], 0.
    for i in range(10):
        index = groups == i
        mass = float(w[index].sum())
        if mass:
            avg = float(w[index] @ win[index] / mass)
            rate = float(w[index] @ won[index] / mass)
            ece += mass * abs(avg-rate)
            bins.append(dict(bin=i, weight=mass, predicted=avg, observed=rate,
                             observations=int(index.sum())))
    return dict(nll=float(w @ nll), brier=float(w @ ((p-target)**2).sum(1)),
                win_brier=float(w @ ((win-won)**2)), win_ece=ece, win_bins=bins)


def summarize_episodes(episodes, *, temperature=1., fit=False):
    """Input (causal logit sequence, final score) per game, no padding or terminal frame."""
    import numpy as np

    rows, labels, weights = [], [], []
    for sequence, score in episodes:
        if not len(sequence) or score not in (-1, 0, 1):
            raise ValueError('结局序列必须来自完整对局')
        rows.extend(sequence)
        labels.extend([int(score)+1] * len(sequence))
        weights.extend([1./len(sequence)] * len(sequence))
    if not rows:
        raise ValueError('未提供对局')
    if fit:
        temperature = fit_temperature(rows, labels, weights)
    return dict(games=len(episodes), observations=len(rows), temperature=float(temperature),
                class_coverage=[CLASSES[i] for i in np.unique(labels)],
                before=metrics(rows, labels, weights),
                after=metrics(rows, labels, weights, temperature=temperature))


def _binding(model):
    version = fingerprint()
    if hasattr(model, 'checkpoint_sha256'):
        if model.metadata['fingerprint'] != version:
            raise ValueError('模型加载后规则发生改变，不能继续校准')
        return model.checkpoint_sha256, version
    return file_hash(model), version


def calibration_record(model, episodes, *, split, seed, against, inventory, bars=None):
    if split != 'validation':
        raise ValueError('仅允许用 validation 的成对整局校准')
    if len(episodes) < 2 or len(episodes) % 2:
        raise ValueError('校准需要完整的换边对局')
    checksum, version = _binding(model)
    result = dict(format=FORMAT, model_sha256=checksum, fingerprint=version,
                  source='simulation', split=split, classes=list(CLASSES), seed=seed,
                  against=against, inventory=inventory, **summarize_episodes(episodes, fit=True))
    if bars is not None:
        if [(len(x), y) for x, y in episodes] != [(len(x), y) for x, y in bars]:
            raise ValueError('完整与精简视角必须来自相同对局和决策时点')
        result['bars'] = summarize_episodes(bars, fit=True)
    return result


def load_temperatures(path, model, views):
    """Both views and the audit digest come from the same calibration snapshot."""
    raw, calibration_sha256 = read_snapshot(path)
    data = json.loads(raw.decode('utf8'), object_pairs_hook=unique_fields)
    checksum, version = _binding(model)
    if (not isinstance(data, dict) or data.get('format') != FORMAT
            or data.get('source') != 'simulation' or data.get('split') != 'validation'
            or data.get('classes') != list(CLASSES)
            or data.get('model_sha256') != checksum or data.get('fingerprint') != version):
        raise ValueError('校准文件与模型、规则或验证分组不匹配')
    result = {}
    for view in views:
        if view not in ('full', 'bars') or view == 'bars' and not isinstance(data.get('bars'), dict):
            raise ValueError('校准文件缺少相应视角')
        t = (data if view == 'full' else data['bars']).get('temperature')
        if type(t) not in (int, float) or not isfinite(t) or not .1 <= t <= 10:
            raise ValueError('校准温度不合法')
        result[view] = float(t)
    return result, calibration_sha256


def load_temperature(path, model, *, view='full'):
    return load_temperatures(path, model, (view,))[0][view]
