"""Spawn-safe CPU simulators. No model weights or PyTorch in child processes."""
import multiprocessing as mp
from random import Random
from traceback import format_exc

import numpy as np

from training import SPLITS
from .actions import ACTION_COUNT, DEFAULT_INVENTORY, INVENTORY_MODES
from .baselines import BASELINES, choose
from .env import Arena

GAMMA = .997


def _potential(e, seat):
    # Use last visible bars only. No reserves, unseen max HP or off-field updates.
    lost = [sum(1-r.hp/1000 for r in seen.values()) for seen in e.battle.public.seen]
    return .15*(lost[1-seat] - lost[seat])


class _Games:
    def start(self, plan, opponent, split, inventory, season):
        self.opponent = opponent
        self.games = []
        pairs = []
        for seed, side in plan:
            e = Arena(seed, split=split, inventory=inventory, season=season)
            views = e.reset()
            self.games.append((e, side, Random(seed ^ 0x56DE)))
            pairs.append((views[side], views[1-side]))
        self.rows = np.asarray(pairs)
        self.done = np.zeros(len(plan), dtype=bool)
        self.scores = np.zeros(len(plan), dtype=np.int8)
        return (self.rows,)

    def step(self, actions):
        reward = np.zeros(len(self.games), dtype=np.float32)
        for i, (env, side, rng) in enumerate(self.games):
            if self.done[i]:
                continue
            before = _potential(env, side)
            action, reply = map(int, actions[i])
            other = self.rows[i, 1]
            if self.opponent != 'network':
                reply = choose(self.opponent, other, rng)
            views = env.step(reply, action) if side else env.step(action, reply)
            if env.battle.done:
                self.done[i] = True
                self.scores[i] = env.result()[side]
                reward[i] = self.scores[i] - before
                # Padding is masked out of all losses and has a legal no-op.
                self.rows[i] = 0
                self.rows[i, :, -ACTION_COUNT] = 1
            else:
                self.rows[i] = views[side], views[1-side]
                reward[i] = GAMMA * _potential(env, side) - before
        return self.rows, reward, self.done, self.scores


def _worker(pipe):
    local = _Games()
    try:
        while True:
            msg = pipe.recv()
            if msg is None:
                return
            op, args = msg
            try:
                pipe.send((True, getattr(local, op)(*args)))
            except Exception:
                pipe.send((False, format_exc()))
                return
    except (EOFError, BrokenPipeError):
        return
    finally:
        pipe.close()


class Vector:
    def __init__(self, workers):
        if type(workers) is not int or workers < 1:
            raise ValueError('进程数必须为正数')
        self.workers = workers
        self._mask = None
        self._closed = False
        self.pipes, self.processes = [], []
        self.local = _Games() if workers == 1 else None

    def __enter__(self):
        if self._closed or self.pipes:
            raise RuntimeError('并行环境不可重复打开')
        if self.local is None:
            ctx = mp.get_context('spawn')
            try:
                for _ in range(self.workers):
                    parent, child = ctx.Pipe()
                    proc = ctx.Process(target=_worker, args=(child,), daemon=True)
                    proc.start()
                    child.close()
                    self.processes.append(proc)
                    self.pipes.append(parent)
            except BaseException:
                self.close()
                raise
        return self

    def _map(self, op, rows, *args):
        if self._closed or self.local is None and not self.pipes:
            raise RuntimeError('请在 with Vector(...) 上下文中运行')
        if self.local is not None:
            # Locally the buffers will be reused on the next decision.
            return tuple(v.copy() for v in getattr(self.local, op)(rows, *args))
        for pipe, sl in zip(self.pipes, self.slices):
            pipe.send((op, (rows[sl], *args)))
        parts = []
        for pipe in self.pipes[:len(self.slices)]:
            if not pipe.poll(120):
                raise TimeoutError('对战工作进程响应超时')
            ok, data = pipe.recv()
            if not ok:
                raise RuntimeError(data)
            parts.append(data)
        return tuple(np.concatenate(arrays) for arrays in zip(*parts))

    def start(self, plan, *, opponent, split, inventory=DEFAULT_INVENTORY, season=None):
        if (not plan or any(type(seat) is not int or seat not in (0, 1) or type(seed) is not int
                            or not 0 <= seed < 2**63 for seed, seat in plan)):
            raise ValueError('需要有效的整数种子和阵营对局计划')
        if opponent not in (*BASELINES, 'network'):
            raise ValueError('未知对手')
        if split not in SPLITS or inventory not in INVENTORY_MODES:
            raise ValueError('未知的分组或药剂模式')
        workers = min(len(plan), self.workers)
        self.slices = [slice(i*len(plan)//workers, (i+1)*len(plan)//workers) for i in range(workers)]
        self._network = opponent == 'network'
        rows, = self._map('start', plan, opponent, split, inventory, season)
        self._mask = rows[..., -ACTION_COUNT:].astype(bool)
        return rows

    def step(self, actions):
        if self._mask is None:
            raise RuntimeError('请先开局')
        if not isinstance(actions, np.ndarray) and any(
                isinstance(v, (bool, np.bool_)) for v in np.array(actions, dtype=object).flat):
            raise ValueError('布尔值不能作为动作槽')
        indices = np.asarray(actions)
        if (indices.shape != self._mask.shape[:2] or indices.dtype.kind not in 'iu'
                or (indices < 0).any() or (indices >= ACTION_COUNT).any()):
            raise ValueError('每局须提交两个整数动作槽')
        # Reject the entire batch before dispatch so no worker advances on invalid input.
        needed = 2 if self._network else 1
        legal = np.take_along_axis(self._mask, indices[..., None], axis=2)
        if not legal[:, :needed].all():
            raise ValueError('尝试提交掩码外的动作')
        result = self._map('step', indices)
        self._mask = None if result[2].all() else result[0][..., -ACTION_COUNT:].astype(bool)
        return result

    def close(self):
        self._closed = True
        self._mask = None
        for pipe in self.pipes:
            try:
                pipe.send(None)
            except (OSError, EOFError):
                pass
            pipe.close()
        for proc in self.processes:
            proc.join(3)
            if proc.is_alive():
                proc.terminate()
                proc.join()
        self.pipes.clear()
        self.processes.clear()

    def __exit__(self, *exc):
        self.close()
