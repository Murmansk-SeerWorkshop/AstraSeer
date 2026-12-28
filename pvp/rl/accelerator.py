"""Optional, local CPU extension. Importing or running the simulator never starts a build."""
import hashlib
import importlib.util
import os
import platform
from functools import lru_cache
from pathlib import Path
import sysconfig

from .observation import SHAPES

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'native' / 'observations.cpp'
MODULE = '_seer_observations'
MODES = ('auto', 'python', 'cpp', 'reference')


@lru_cache(None)
def extension_path():
    # Do not load binaries from PATH or from another interpreter/toolchain layout.
    if platform.python_implementation() != 'CPython':
        raise ImportError('C++ 加速需要 CPython')
    version = hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:20]
    return (ROOT / 'build' / 'native' / sysconfig.get_platform() / platform.machine() / version
            / (MODULE + sysconfig.get_config_var('EXT_SUFFIX')))


@lru_cache(maxsize=1)
def _load():
    path = extension_path()
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(MODULE, path)
    if spec is None or spec.loader is None:
        raise ImportError(f'无法加载 {path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, 'layout', None)) or not callable(getattr(mod, 'pack', None)):
        raise ImportError('C++ 编码器缺少必要的接口')
    if mod.layout() != SHAPES:
        raise ImportError('C++ 观测布局与当前规则不匹配')
    return mod


def select(mode):
    if mode not in MODES:
        raise ValueError('SEER_ENCODER 应为 auto、python、cpp 或 reference')
    if mode in ('reference', 'python'):
        return None
    error = None
    try:
        mod = _load()
        if mod is not None:
            return mod
    except (OSError, ImportError) as exc:
        error = exc
    if mode == 'cpp':
        raise RuntimeError('C++ 编码器不可用，请先运行 python -m tools.build_native') from error
    return None


def configured(backend):
    mode = os.environ.get('SEER_ENCODER', 'auto') if backend is None else backend
    if select(mode) is not None:
        return 'cpp'
    return 'python' if mode == 'auto' else mode
