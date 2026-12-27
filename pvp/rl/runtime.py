"""Local training runtime and crash-safe restoration of one run directory."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import platform
from random import Random

from .artifacts import PACKAGE, atomic_writer, canonical, fingerprint, source_hash

STATE_FORMAT = 'seer-training/2'


def configure(device, threads, seed):
    import torch

    if device == 'cuda' and not torch.cuda.is_available():
        raise ValueError('当前 PyTorch 无可用 CUDA 设备')
    if device == 'mps' and not torch.backends.mps.is_available():
        raise ValueError('当前 PyTorch 无可用 MPS 设备')
    if device not in ('cpu', 'cuda', 'mps') or threads < 1 or not 0 <= seed < 2**63:
        raise ValueError('设备、种子或线程数无效')
    torch.set_num_threads(threads)
    if device == 'cuda':
        os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')
    torch.use_deterministic_algorithms(True, warn_only=device == 'mps')
    torch.manual_seed(seed)


def config(hyperparameters, provenance):
    import numpy as np
    import torch

    modules = ('train', 'runtime', 'optimize', 'artifacts', 'vector', 'rollout',
               'baselines', 'demonstrations')
    return dict(hyperparameters=hyperparameters, provenance=provenance,
                fingerprint=fingerprint(), trainer=source_hash([PACKAGE/(k+'.py') for k in modules]),
                torch=str(torch.__version__), numpy=str(np.__version__),
                python=platform.python_version(), platform=platform.system()+'-'+platform.machine())


@contextmanager
def run_lock(folder, resume):
    """Release the advisory lock on process exit, including an interrupted run."""
    folder = Path(folder)
    guard = folder/'.writer.lock'
    if resume and not (folder/'state.pt').is_file():
        raise ValueError('当前目录没有可恢复的 state.pt')
    if not resume and folder.exists() and any(p != guard for p in folder.iterdir()):
        raise ValueError('请使用空目录或通过 --resume 接续检查点')
    folder.mkdir(parents=True, exist_ok=True)
    with guard.open('a+b') as f:
        try:
            if os.name == 'nt':
                import msvcrt
                if not f.tell():
                    f.write(b'0')
                    f.flush()
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError('无法取得训练目录写锁，请检查是否已有进程在运行') from error
        if not resume and any(p != guard for p in folder.iterdir()):
            raise ValueError('训练目录已被占用')
        yield


class Metrics:
    """The state checkpoint owns a verified metrics prefix. Preserve torn suffixes."""

    def __init__(self, folder, prefix=None, *, dry_run=False):
        self.path = Path(folder)/'metrics.jsonl'
        self.h = hashlib.sha256()
        self.size = 0
        if prefix is None:
            return
        raw = self.path.read_bytes()
        self.size = prefix['bytes']
        self.h.update(raw[:self.size])
        if len(raw) < self.size or self.prefix() != prefix:
            raise ValueError('已提交的指标记录与检查点不符')
        if len(raw) > self.size and not dry_run:
            tail = raw[self.size:]
            suffix = hashlib.sha256(tail).hexdigest()[:16]
            preserved = self.path.with_name(f'metrics.uncommitted-{suffix}.jsonl')
            if not preserved.exists():
                with atomic_writer(preserved) as f:
                    f.write(tail)
            if preserved.read_bytes() != tail:
                raise ValueError('未提交的指标记录无法安全保存')
            with atomic_writer(self.path, overwrite=True) as f:
                f.write(raw[:self.size])

    def prefix(self):
        return dict(bytes=self.size, sha256=self.h.hexdigest())

    def emit(self, **event):
        raw = (canonical(event) + '\n').encode()
        with self.path.open('ab') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        self.h.update(raw)
        self.size += len(raw)
        print(raw.decode().strip(), flush=True)


def read_state(path):
    from .model import load_tensors

    state = load_tensors(path)
    required = {'config', 'updates', 'steps', 'imitation_epochs', 'model', 'optimizer',
                'rng', 'torch_rng', 'device_rng', 'history', 'metrics'}
    if (not isinstance(state, dict) or state.get('format') != STATE_FORMAT
            or not required <= state.keys() or not isinstance(state['config'], dict)
            or not isinstance(state['history'], list)
            or any(type(state[k]) is not int or state[k] < 0
                   for k in ('updates', 'steps', 'imitation_epochs'))):
        raise ValueError('当前文件不是受支持的完整训练检查点')
    return state


class Learner:
    def __init__(self, settings, *, initial=None, state=None):
        import torch
        from .model import Policy, load_policy, restore_weights, trained
        from .optimize import History

        self.config = settings
        hp = settings['hyperparameters']
        self.device = hp['device']
        self.rng = Random(hp['seed'])
        self.policy = (load_policy(initial, device=self.device) if initial
                       else Policy().to(self.device))
        if initial and settings['provenance'].get('initial_sha256') != self.policy.checkpoint_sha256:
            raise ValueError('初始策略在读取期间发生变化，请使用同一份固定权重')
        if initial and settings['provenance']['purpose'] == 'training' and not trained(self.policy):
            raise ValueError('不能用快速实验或未训练的权重作为正式训练起点')
        self.opponent = Policy().to(self.device)
        self.history = History(hp['capacity'])
        self.updates = self.steps = self.imitation_epochs = 0
        self.optim = torch.optim.AdamW(self.policy.parameters(), lr=hp['lr'], eps=1e-5)
        if state is None:
            if not hp['imitate']:
                self.history.add(self.policy, 0)
            return
        if state['config'] != settings:
            raise ValueError('超参数、程序、运行环境或数据版本与检查点不符')
        self.updates, self.steps = state['updates'], state['steps']
        self.imitation_epochs = state['imitation_epochs']
        restore_weights(self.policy, state['model'])
        self.optim.load_state_dict(state['optimizer'])
        self.history.entries = state['history']
        complete = self.imitation_epochs == hp['imitate']
        if (self.imitation_epochs > hp['imitate'] or bool(self.history.entries) != complete
                or len(self.history.entries) > hp['capacity'] or self.updates and not complete):
            raise ValueError('模仿进度和历史池不一致')
        last = -1
        for snapshot in self.history.entries:
            if (not last < snapshot['update'] <= self.updates
                    or not 0 <= snapshot['points'] <= snapshot['games']):
                raise ValueError('历史对手池进度或战绩损坏')
            restore_weights(self.opponent, snapshot['weights'])
            last = snapshot['update']
        self.rng.setstate(state['rng'])
        torch.set_rng_state(state['torch_rng'])
        if self.device != 'cpu':
            getattr(torch, self.device).set_rng_state(state['device_rng'])

    def save(self, folder, metrics):
        import torch
        from .model import atomic_save, export

        if self.config['fingerprint'] != fingerprint():
            raise ValueError('本次运行期间规则或数据发生改变，保留上一个检查点')
        device_rng = (None if self.device == 'cpu'
                      else getattr(torch, self.device).get_rng_state())
        data = dict(format=STATE_FORMAT, config=self.config, updates=self.updates, steps=self.steps,
                    imitation_epochs=self.imitation_epochs, model=self.policy.state_dict(),
                    optimizer=self.optim.state_dict(), history=self.history.entries,
                    rng=self.rng.getstate(), torch_rng=torch.get_rng_state(), device_rng=device_rng,
                    metrics=metrics.prefix())
        atomic_save(Path(folder)/'state.pt', data, overwrite=True)
        export(Path(folder)/'policy.pt', self.policy, updates=self.updates,
               imitation_epochs=self.imitation_epochs, provenance=self.config['provenance'],
               overwrite=True)
