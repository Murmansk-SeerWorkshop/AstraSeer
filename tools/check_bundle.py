"""Inspect the built executable before allowing it to replace the previous release."""
from pathlib import Path
import sys

from .check_public import Blocked, entries, validate_name
from .public_assets import ASSETS

PROJECTS = {'pvp', 'liveboard', 'tests', 'tools', 'replays', 'data'}
BLOCKED_IMPORTS = {'training', 'legacy', 'torch', 'stable_baselines3', 'sb3_contrib',
                   'transformers', 'tensorflow', 'onnxruntime', 'safetensors'}
ARTIFACTS = ('.pt', '.pth', '.ckpt', '.onnx', '.safetensors', '.npz', '.npy', '.h5',
             '.joblib', '.pkl', '.pickle', '.gguf', '.mlmodel', '.tar', '.7z', '.rar')
HELPER = 'liveboard/WindowsOCR.exe'


def review_files(paths):
    expected = {*ASSETS, HELPER}
    missing = expected - set(paths)
    if missing:
        raise Blocked(f'缺少公开资源 {sorted(missing)}')
    for path in paths:
        low = path.casefold()
        if (low.split('/')[0] in BLOCKED_IMPORTS or low.endswith(ARTIFACTS)
                or low.endswith('.zip') and low != 'base_library.zip'
                or low.endswith(('weights.json', 'policy.json', 'model.json'))
                or low.split('/')[0] in PROJECTS and path not in expected):
            raise Blocked('发布包包含未经审核的资源 ' + path)


def review_modules(names, tracked):
    for name in names:
        package = name.partition('.')[0].casefold()
        if package in BLOCKED_IMPORTS:
            raise Blocked('发布包包含私有依赖 ' + name)
        if package in PROJECTS:
            module = name.replace('.', '/')
            validate_name(module + '.py')
            if module + '.py' not in tracked and module + '/__init__.py' not in tracked:
                raise Blocked('发布包含未纳入公开版本的模块 ' + name)


def check(exe):
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(exe))
    paths = {key.replace('\\', '/'): key for key in archive.toc}
    review_files(paths)
    tracked = entries()
    for path in ASSETS:
        if path not in tracked or archive.extract(paths[path]) != Path(path).read_bytes():
            raise Blocked('发布包中的资源与公开源码不符 ' + path)
    modules = archive.open_embedded_archive('PYZ.pyz').toc
    review_modules(modules, tracked)
    print(f'已核对 {len(ASSETS)} 份公开资源和 {len(modules)} 个归档模块。')


if __name__ == '__main__':
    try:
        check(sys.argv[1])
    except Blocked as exc:
        sys.exit(str(exc))
