"""Version and atomic I/O for local, reproducible training artifacts."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from training import SPLITS, Sampler
from training.sampler import DATA
from ..catalog import DEFAULT
from ..state import CURRENT_RULES
from ..terms import ROOT, source_versions
from .actions import ACTION_COUNT, ITEM_IDS
from .observation import ENTITY, GLOBAL, MOVE, WIDTH
from .season import Season

PACKAGE = Path(__file__).resolve().parent
CLASSES = ('loss', 'draw', 'win')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def read_snapshot(path):
    """Digest the same immutable bytes that the caller will parse."""
    raw = Path(path).read_bytes()
    return raw, hashlib.sha256(raw).hexdigest()


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('JSON 含重复字段')
    return result


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def source_hash(paths):
    """Ignore platform line endings and absolute worktree location."""
    h = hashlib.sha256()
    for path in sorted(paths):
        h.update(path.name.encode())
        h.update(b'\0')
        h.update(path.read_text(encoding='utf8').encode())
        h.update(b'\0')
    return h.hexdigest()


def manifest(*, training_only=False):
    """Fail closed on resolver, public feature, season, core data and partition changes."""
    from .env import member

    exclusions = {'__main__', 'advice', 'cli', 'evidence', 'imitation', 'session', 'trial'}
    # Trial-only resolvers are gated by registry.py, which remains fingerprinted.
    paths = [p for p in PACKAGE.parent.glob('*.py')
             if p.stem not in exclusions and not p.stem.startswith(('trial_', 'soul_group_'))]
    paths += [PACKAGE/name for name in ('actions.py', 'env.py', 'model.py', 'observation.py',
                                       'reports.py', 'season.py')]
    paths += [DATA.parent / 'sampler.py', DATA/'abnormal.json',
              ROOT/'combat.json', ROOT/'effect_refs.json']
    partition, assignments = {}, {}
    for split in (('train',) if training_only else SPLITS):
        sampler = Sampler(standard_only=True, split=split)
        partition[split] = [sampler.build(uid, gid) for uid in sorted(DEFAULT)
                            for gid in sampler.group_ids(uid)]
        for row in partition[split]:
            # Distinct share codes can still collapse to an identical playable build.
            if assignments.setdefault(digest(member(row)), split) != split:
                raise ValueError('同一实际面板及抗性配置不能出现在两个分组')
    return dict(schema='seer-observation/2', rules=CURRENT_RULES, pool='standard-core',
                seerapi=source_versions(), season=Season.load().fingerprint,
                resolver=source_hash(paths), builds=digest(partition),
                roster=digest([r for r in json.loads((ROOT/'facts.json').read_text('utf8'))
                               if r['id'] in DEFAULT]),
                defaults=digest(DEFAULT), features=digest((ENTITY, MOVE, GLOBAL)),
                width=WIDTH, actions=ACTION_COUNT, items=list(ITEM_IDS), classes=list(CLASSES))


def fingerprint():
    return digest(manifest())


@contextmanager
def atomic_writer(path, *, overwrite=False):
    """Publish one complete file in its destination directory, never a partial one."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite and path.exists():
        raise FileExistsError(path)
    tmp = NamedTemporaryFile(dir=path.parent, prefix='.'+path.name+'.', delete=False)
    try:
        with tmp:
            yield tmp
            tmp.flush()
            os.fsync(tmp.fileno())
        if overwrite:
            os.replace(tmp.name, path)
        else:
            os.link(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def write_json(path, value, *, overwrite=False):
    with atomic_writer(path, overwrite=overwrite) as f:
        f.write((canonical(value) + '\n').encode())
