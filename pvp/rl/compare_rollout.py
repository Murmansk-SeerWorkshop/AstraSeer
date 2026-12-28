"""Compare warm CPU rollouts with identical weights, RNG and both seats. Never optimize."""
import argparse
from hashlib import sha256
import json
from statistics import median
from time import perf_counter

import numpy as np

from .accelerator import configured
from .actions import ACTION_COUNT, DEFAULT_INVENTORY, INVENTORY_MODES
from .env import Arena
from .eval import schedule
from .vector import Vector


class _Trace(Vector):
    """Keep both seats in this diagnostic only. The learner still receives its usual batch."""
    def start(self, *args, **kwargs):
        rows = super().start(*args, **kwargs)
        self.inputs, self.outputs = [rows], []
        return rows

    def step(self, actions):
        result = super().step(actions)
        self.inputs.append(result[0])
        self.outputs.append((actions, *result[1:], self.last_consumed))
        return result


def _digest(arrays):
    h = sha256()
    for array in arrays:
        h.update(str((array.dtype.str, array.shape)).encode('ascii'))
        h.update(np.ascontiguousarray(array).view(np.uint8))
    return h.hexdigest()


def _check(group, data):
    valid = data['valid']
    checks = {k: _digest([v]) for k, v in data.items() if isinstance(v, np.ndarray)}
    checks['both_views'] = _digest(group.inputs)
    checks['both_commands_and_receipts'] = _digest(v for step in group.outputs for v in step)
    choices = np.stack([row[..., -ACTION_COUNT:].sum(-1) > 1 for row in group.inputs[:-1]])
    decisions = (choices & valid[..., None]).sum(axis=(0, 1))
    return checks, int(valid.sum()), decisions


def compare(*, pairs=48, batch=12, workers=4, seed=47, repeats=2, inventory=DEFAULT_INVENTORY,
            require_cpp=False):
    import torch
    from .model import Policy
    from .rollout import play
    from .runtime import configure

    if min(pairs, batch, workers, repeats) < 1 or not 0 <= seed <= 2**63-pairs:
        raise ValueError('对数、批量、进程和重复次数必须为正，种子范围不能超出 63 位')
    workers = min(workers, 2*min(batch, pairs))
    fastest = configured('cpp' if require_cpp else 'auto')
    configure('cpu', 1, seed)
    net = Policy().eval()
    original = [value.clone() for value in net.state_dict().values()]
    rng = torch.get_rng_state()
    season = Arena(seed, backend='reference').season
    kwargs = dict(split='train', sample=True, inventory=inventory, season=season)
    modes = [('reference', 'pipe'), ('python', 'pipe')]
    if workers > 1:
        modes.append(('python', 'auto'))
    if fastest == 'cpp':
        modes.append(('cpp', 'pipe'))
        if workers > 1:
            modes.append(('cpp', 'auto'))
    reference, timings = {}, {}
    for r in range(repeats):
        for mode, transport in (modes if r % 2 == 0 else reversed(modes)):
            elapsed = 0.
            steps = 0
            decisions = np.zeros(2, dtype=np.int64)
            actual = set()
            with _Trace(workers, backend=mode, transport=transport) as group:
                torch.set_rng_state(rng)
                play(group, net, schedule(1001, workers), net, **kwargs)
                torch.set_rng_state(rng)
                for start in range(0, pairs, batch):
                    plan = schedule(seed + start, min(batch, pairs - start))
                    begin = perf_counter()
                    _, data = play(group, net, plan, net, **kwargs)
                    elapsed += perf_counter() - begin
                    actual.add(group.transport)
                    checks, n, counts = _check(group, data)
                    expected = reference.setdefault(start, checks)
                    if checks != expected:
                        diff = sorted(k for k in checks.keys() | expected.keys()
                                      if checks.get(k) != expected.get(k))
                        raise RuntimeError(f'{mode}/{transport} 第 {start + 1} 对起出现差异 {diff}')
                    steps += n
                    decisions += counts
            if any(not torch.equal(a, b) for a, b in zip(original, net.state_dict().values(), strict=True)):
                raise RuntimeError('诊断期间网络参数发生了变化')
            timings.setdefault((mode, transport, tuple(sorted(actual))), []).append(elapsed)
    baseline = median(next(iter(timings.values())))
    results = []
    for (mode, requested, actual), times in timings.items():
        t = median(times)
        results.append(dict(encoder=mode, requested=requested, transports=list(actual),
                            seconds=[round(x, 6) for x in times], steps_per_second=round(steps/t, 1),
                            voluntary_both_per_second=round(int(decisions.sum())/t, 1),
                            relative_speed=round(baseline/t, 3)))
    return dict(seed=seed, games=2*pairs, batch_pairs=batch, workers=workers, inventory=inventory,
                steps=steps, voluntary_by_seat=decisions.tolist(), matches_reference=True,
                optimizer_steps=0, results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--pairs', type=int, default=48)
    parser.add_argument('--batch', type=int, default=12)
    parser.add_argument('--seed', type=int, default=47)
    parser.add_argument('--repeats', type=int, default=2)
    parser.add_argument('--inventory', choices=INVENTORY_MODES, default=DEFAULT_INVENTORY)
    parser.add_argument('--require-cpp', action='store_true', help='本机没有可加载的扩展时立即报错')
    print(json.dumps(compare(**vars(parser.parse_args())), indent=2))


if __name__ == '__main__':
    main()
