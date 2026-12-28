"""Measure complete simultaneous steps, including observation and match resets."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing as mp
from random import Random
from time import perf_counter

from .actions import ACTION_COUNT, DEFAULT_INVENTORY, INVENTORY_MODES
from .accelerator import MODES, configured
from .env import Arena


def _start(barrier):
    global _gate
    _gate = barrier


def _worker(seed, steps, inventory, backend):
    import numpy as np
    e = Arena(seed, inventory=inventory, backend=backend)
    rng = Random(seed ^ 0xBABB1E)
    obs = e.reset()
    _gate.wait(timeout=60)
    start = perf_counter()
    games = 0
    for _ in range(steps):
        obs = e.step(*(int(rng.choice(np.flatnonzero(row[-ACTION_COUNT:]))) for row in obs))
        if e.battle.done:
            games += 1
            obs = e.reset()
    return start, perf_counter(), games


def run(workers, steps, seed=42, inventory=DEFAULT_INVENTORY, *, backend=None):
    if min(workers, steps) < 1:
        raise ValueError('进程数和每进程步数必须为正数')
    mode = configured(backend)
    ctx = mp.get_context('spawn')
    with ProcessPoolExecutor(workers, mp_context=ctx, initializer=_start,
                             initargs=(ctx.Barrier(workers),)) as pool:
        jobs = [pool.submit(_worker, seed+i, steps, inventory, mode) for i in range(workers)]
        start, end, games = zip(*(f.result() for f in jobs))
    elapsed = max(end) - min(start)
    return dict(workers=workers, backend=mode, inventory=inventory, steps=workers*steps, games=sum(games),
                seconds=round(elapsed, 3), steps_per_second=round(workers*steps/elapsed, 1))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--steps', type=int, default=2000, help='每进程决策步数')
    parser.add_argument('--workers', type=int, nargs='+', default=[1, 4])
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--inventory', choices=INVENTORY_MODES, default=DEFAULT_INVENTORY)
    parser.add_argument('--backend', choices=MODES, help='训练环境的观测编码方式')
    args = parser.parse_args()
    for n in args.workers:
        print(json.dumps(run(n, args.steps, args.seed, args.inventory, backend=args.backend)), flush=True)
