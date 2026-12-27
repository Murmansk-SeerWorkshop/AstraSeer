"""Merge private offline games once, validating the exact bytes to be published."""
import argparse
import os
from pathlib import Path
import re
import stat
import sys

from pvp.rl.artifacts import atomic_writer, canonical
from pvp.rl.demonstrations import read_games
from training import SPLITS


def _plain_path(path):
    """Reject links in the path, including a broken destination and Windows junctions."""
    path = Path(path).absolute()
    # macOS exposes its temporary directories under these system aliases.
    if sys.platform == 'darwin' and path.parts[1:2] in (('var',), ('tmp',)):
        path = Path('/private', *path.parts[1:])
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError('输入或输出路径中存在链接。')
    return path


def _identity(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('输入必须是无其他硬链接的普通文件。')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _sources(inputs, output):
    files = {}
    for path in inputs:
        if path.is_dir():
            # A case-insensitive volume can spell the same directory more than one way.
            if any(p.exists() and p.samefile(path) for p in output.resolve().parents):
                raise ValueError('请将合并文件放在输入记录目录以外。')
            selected = sorted(p for p in path.iterdir() if p.suffix.lower() == '.jsonl')
            if not selected:
                raise ValueError('输入目录没有 JSONL 记录。')
        else:
            selected = [path]
        for source in selected:
            if source.suffix.lower() != '.jsonl':
                raise ValueError('输入必须是 .jsonl 文件或记录目录。')
            if os.path.lexists(source.parent / '.record-demo.lock'):
                raise ValueError('记录目录已上锁，请在结束记录后合并。')
            identity = _identity(source.lstat())
            if source in files:
                raise ValueError('重复指定了输入文件。')
            files[source] = identity
    if not files:
        raise ValueError('请指定至少一份示范。')
    return files


def _copy_records(source, identity, candidate):
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    flags |= getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(source, flags), 'r', encoding='utf-8-sig') as stream:
        if _identity(os.fstat(stream.fileno())) != identity:
            raise ValueError('读取前输入文件发生变化。')
        count = 0
        for line in stream:
            # utf-8-sig has already stripped the only allowed BOM. Do not let
            # read_games silently strip a second one at the start of the corpus.
            if line.startswith('\ufeff'):
                raise ValueError('文件含多余的 UTF-8 字节顺序标记。')
            if line.strip():
                # Keep the original JSON, including optional fingerprints and duplicate
                # keys. Only read_games may decide whether the record is acceptable.
                candidate.write((line.rstrip('\n') + '\n').encode('utf8'))
                count += 1
        if not count:
            raise ValueError('某份输入没有完整记录。')


def merge(inputs, output):
    """Return anonymous counts after a successful no-overwrite publish."""
    output = _plain_path(output)
    if output.suffix.lower() != '.jsonl':
        raise ValueError('输出必须是新的 .jsonl 文件。')
    if output.exists():
        raise FileExistsError
    inputs = tuple(_plain_path(path) for path in inputs)
    files = _sources(inputs, output)
    with atomic_writer(output) as candidate:
        for source, identity in files.items():
            _copy_records(source, identity, candidate)
        # atomic_writer uses delete=False. The flushed file can be reopened on Windows.
        candidate.flush()
        try:
            games = read_games(candidate.name)
        except (ValueError, RecursionError) as error:
            # The original exception may contain a private configuration or identifier.
            line = re.match(r'第 [0-9]+ 行，', str(error))
            prefix = line[0] if line else ''
            raise ValueError(prefix + '联合验收失败，请核对完整性、版本指纹、重复对局及来源分组。') from None
        for game in games:
            if any(not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value)
                   for value in (game.game_id, game.source_id)):
                raise ValueError('局号或来源码不符合匿名记录格式。')
        if files != _sources(inputs, output):
            raise ValueError('合并期间输入文件发生变化。')
    return dict(files=len(files), games=len(games),
                groups={s: sum(g.split == s for g in games) for s in SPLITS})


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog='python -m tools.merge_demos', allow_abbrev=False,
        description='合并并联合验收匿名整局示范。将所有分组一同传入，已有文件不会覆盖。')
    parser.add_argument('inputs', nargs='+', metavar='FILE_OR_DIR',
                        help='JSONL 文件或记录目录。目录按文件名排序，只读取直接子文件。')
    parser.add_argument('--output', required=True, action='append', metavar='NEW.jsonl',
                        help='只指定一个新文件，须位于作为参数传入的目录外。')
    args, unknown = parser.parse_known_intermixed_args(argv)
    if unknown:
        parser.error('存在未知参数。')
    if len(args.output) != 1:
        parser.error('请只指定一个输出文件。')
    try:
        summary = merge(args.inputs, args.output[0])
    except FileExistsError:
        parser.error('输出已存在或与输入冲突，拒绝覆盖。')
    except (OSError, UnicodeError):
        parser.error('读写或清理失败。请先核对目标文件及残留临时文件，再检查权限、UTF-8 编码和硬链接支持。')
    except ValueError as error:
        parser.error(str(error))
    print(canonical(summary))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
