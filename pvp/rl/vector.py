"""Spawn-safe CPU simulators. No model weights or PyTorch in child processes."""
import multiprocessing as mp
import os
from traceback import format_exc

import numpy as np

from training import SPLITS
from ..items import remaining
from .actions import ACTION_COUNT, DEFAULT_INVENTORY, INVENTORY_MODES, ITEM_IDS, ITEM_START
from .baselines import BASELINES, choose, reply_rng
from .env import Arena
from .observation import WIDTH
from .accelerator import configured

GAMMA = .997


# Bounded per-worker scratch space. Larger plans continue to work via the pipe.
SHARED_GAMES = 32
TRANSPORTS = ('auto', 'shared', 'pipe')


def _allocate(ctx, workers):
    return [ctx.RawArray('f', SHARED_GAMES * 2 * WIDTH) for _ in range(workers)]


def _buffer(raw):
    if raw is not None:
        return np.frombuffer(raw, np.float32).reshape(-1, 2, WIDTH)


class _Games:
    def __init__(self, backend, raw=None):
        self.backend = backend
        self.buffer = _buffer(raw)

    def start(self, plan, opponent, split, inventory, season):
        self.opponent = opponent
        self.games = []
        self.shared = self.buffer is not None and len(plan) <= len(self.buffer)
        self.rows = (self.buffer[:len(plan)] if self.shared
                     else np.empty((len(plan), 2, WIDTH), dtype=np.float32))
        for i, (seed, side) in enumerate(plan):
            e = Arena(seed, split=split, inventory=inventory, season=season, backend=self.backend)
            views = e.reset()
            self.games.append((e, side, reply_rng(seed)))
            self.rows[i] = views[side], views[1-side]
        self.done = np.zeros(len(plan), dtype=bool)
        self.scores = np.zeros(len(plan), dtype=np.int8)
        return (self.rows,)

    def step(self, actions):
        reward = np.zeros(len(self.games), dtype=np.float32)
        consumed = np.zeros(len(self.games), dtype=bool)
        for i, (env, side, rng) in enumerate(self.games):
            if self.done[i]:
                continue
            before = env.battle.public.potential(side)
            action, reply = map(int, actions[i])
            other = self.rows[i, 1]
            if self.opponent != 'network':
                reply = choose(self.opponent, other, rng)
            if action >= ITEM_START:
                key = ITEM_IDS[action-ITEM_START]
                stock = remaining(env.battle, side)[key]
            views = env.step(reply, action) if side else env.step(action, reply)
            if action >= ITEM_START:
                debit = stock - remaining(env.battle, side)[key]
                if debit not in (0, 1) or bool(debit) != (env.battle.public.last_item[side] == key):
                    raise ValueError('本方药剂库存变化与执行消息不一致')
                consumed[i] = bool(debit)
            if env.battle.done:
                self.done[i] = True
                self.scores[i] = env.result()[side]
                reward[i] = self.scores[i] - before
                # Padding is masked out of all losses and has a legal no-op.
                self.rows[i] = 0
                self.rows[i, :, -ACTION_COUNT] = 1
            else:
                self.rows[i] = views[side], views[1-side]
                reward[i] = GAMMA * env.battle.public.potential(side) - before
        return self.rows, reward, self.done, self.scores, consumed


def _worker(pipe, backend, raw):
    local = _Games(backend, raw)
    try:
        while True:
            msg = pipe.recv()
            if msg is None:
                return
            op, args = msg
            try:
                result = getattr(local, op)(*args)
                # Send only the completion signal and small receipts after writing both views.
                pipe.send((True, (None, *result[1:]) if local.shared else result))
            except Exception:
                pipe.send((False, format_exc()))
                return
    except (EOFError, BrokenPipeError):
        return
    finally:
        pipe.close()


class Vector:
    def __init__(self, workers, *, backend=None, transport=None):
        if type(workers) is not int or workers < 1:
            raise ValueError('进程数必须为正数')
        self.backend = configured(backend)
        self._transport = os.environ.get('SEER_TRANSPORT', 'auto') if transport is None else transport
        if self._transport not in TRANSPORTS:
            raise ValueError('SEER_TRANSPORT 应为 auto、shared 或 pipe')
        self.transport = 'local' if workers == 1 else 'pipe'
        self.buffers = []
        self.workers = workers
        self._mask = None
        self._closed = False
        self.pipes, self.processes = [], []
        self.local = _Games(self.backend) if workers == 1 else None

    def __enter__(self):
        if self._closed or self.pipes:
            raise RuntimeError('并行环境不可重复打开')
        if self.local is None:
            ctx = mp.get_context('spawn')
            try:
                raw = [None] * self.workers
                if self._transport != 'pipe':
                    try:
                        raw = _allocate(ctx, self.workers)
                    except (OSError, ImportError, MemoryError):
                        if self._transport == 'shared':
                            raise
                self.buffers = [_buffer(block) for block in raw]
                for block in raw:
                    parent, child = ctx.Pipe()
                    proc = ctx.Process(target=_worker, args=(child, self.backend, block), daemon=True)
                    try:
                        proc.start()
                    except BaseException:
                        parent.close()
                        raise
                    finally:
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
        for pipe, sl, buf in zip(self.pipes, self.slices, self.buffers):
            if not pipe.poll(120):
                raise TimeoutError('对战工作进程响应超时')
            ok, data = pipe.recv()
            if not ok:
                raise RuntimeError(data)
            if data[0] is None:
                data = (buf[:sl.stop-sl.start], *data[1:])
            parts.append(data)
        # This copy is intentional. No worker receives the next command before it finishes,
        # and histories saved by the learner never point at a worker's mutable scratch space.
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
        if self.buffers:
            fits = [buf is not None and sl.stop-sl.start <= len(buf)
                    for sl, buf in zip(self.slices, self.buffers)]
            self.transport = 'shared' if all(fits) else 'mixed' if any(fits) else 'pipe'
        self._network = opponent == 'network'
        self.last_consumed = None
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
        # Public receipt after both choices commit. Never an observation or a training label.
        self.last_consumed = result[4]
        return result[:4]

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
        self.buffers.clear()

    def __exit__(self, *exc):
        self.close()
