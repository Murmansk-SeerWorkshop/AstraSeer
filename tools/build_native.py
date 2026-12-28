"""Build the optional training encoder for this checkout and interpreter."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from pvp.rl.accelerator import MODULE, SOURCE, _load, extension_path, select


def build():
    try:
        from setuptools import Distribution, Extension
    except ImportError as exc:
        raise SystemExit('构建需要 setuptools，请在训练虚拟环境安装。') from exc
    extension_path.cache_clear()
    dest = extension_path()
    dest.parent.mkdir(exist_ok=True, parents=True)
    flags = (['/O2', '/std:c++17', '/fp:precise'] if sys.platform == 'win32'
             else ['-std=c++17', '-O3', '-fno-fast-math', '-ffp-contract=off'])
    ext = Extension(MODULE, [str(SOURCE)], language='c++', extra_compile_args=flags)
    dist = Distribution(dict(name='seer-observations', ext_modules=[ext]))
    with TemporaryDirectory(dir=dest.parent) as tmp:
        command = dist.get_command_obj('build_ext')
        command.build_lib = tmp
        command.build_temp = str(Path(tmp) / 'objects')
        command.ensure_finalized()
        command.run()
        Path(command.get_ext_fullpath(MODULE)).replace(dest)
    _load.cache_clear()
    select('cpp')
    print(f'已构建并检查观测布局 {dest}')


if __name__ == '__main__':
    build()
