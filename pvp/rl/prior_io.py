"""Strict, bounded JSON for the supervised bar prior. No serialized executable objects."""
import json
from math import isfinite, log
from pathlib import Path

from training import Sampler
from training.sampler import DATA
from ..catalog import DEFAULT, profile
from ..state import CURRENT_RULES
from ..terms import combat, references, source_versions
from .artifacts import CLASSES, ENCODER_SOURCES, PACKAGE, canonical, digest, source_hash, write_json
from .prior_features import FEATURES, IDS
from .prior_fit import L2, PSEUDOCOUNT
from .season import Season

FORMAT = 'seer-bars-prior/1'
MAX_BYTES = 65536
PHASES = ('train', 'calibration', 'validation')
LIMITS = (128, 64, 128)
MIN_DRAWS = (8, 2, 4)


def specification():
    """Do not use artifacts.manifest: that manifest opens the formal holdout."""
    season = Season.load()
    eligible, builds = {}, {}
    for split in ('train', 'validation'):
        sampler = Sampler(0, standard_only=True, templates=False, split=split)
        eligible[split] = [r['sprite_id'] for r in sampler.coverage() if r['groups']]
        builds[split] = [sampler.build(uid, group) for uid in eligible[split]
                         for group in sampler.group_ids(uid)]
    if (any(uid not in DEFAULT for ids in eligible.values() for uid in ids)
            or not set(eligible['validation']) <= set(eligible['train'])
            or {b['group_id'] for b in builds['train']} & {b['group_id'] for b in builds['validation']}):
        raise ValueError('标准配置范围或分组不符')
    excluded = {'__main__', 'advice', 'cli', 'evidence', 'imitation', 'session'}
    paths = [f for f in PACKAGE.parent.glob('*.py')
             if f.stem not in excluded and not f.stem.startswith(('trial', 'soul_group_'))]
    paths += [PACKAGE/(name+'.py') for name in (
        'actions', 'baselines', 'env', 'observation', 'reports', 'season', 'calibration',
        'prior', 'prior_io', 'prior_features', 'prior_games', 'prior_train', 'prior_fit')]
    paths += ENCODER_SOURCES
    paths += [DATA.parent/'sampler.py', DATA/'abnormal.json']
    standard = [profile(uid) for uid in sorted(DEFAULT)]
    refs = references()
    bindings = {k: refs['skills'][k] for k in combat()['skills']}
    souls = {str(s['id']): refs['souls'][str(s['id'])] for r in standard for s in r['souls']}
    return dict(source='simulation', pool='standard-core', purpose='baseline', view='bars',
                rules=CURRENT_RULES, season=season.fingerprint, versions=source_versions(),
                eligible=eligible, builds=digest(builds), resolver=source_hash(paths),
                catalog=digest([DEFAULT, standard, combat(), bindings, souls]),
                teams=6, inventory='mixed', policies=['balanced', 'damage'],
                splits=['train', 'validation', 'validation'], classes=list(CLASSES),
                features=list(FEATURES), smoothing=PSEUDOCOUNT, l2=L2)


def _unique(entries):
    result = dict(entries)
    if len(result) != len(entries):
        raise ValueError('权重文件的 JSON 字段重复')
    return result


def _fields(obj, names):
    if type(obj) is not dict or set(obj) != set(names):
        raise ValueError('权重文件字段缺失或包含未知字段')


def _number(n, low, high, *, integer=False):
    if (type(n) not in ((int,) if integer else (int, float))
            or not low <= n <= high or not isfinite(n)):
        raise ValueError('权重、温度或验证统计含无效数值')
    return n


def _validate_samples(samples):
    _fields(samples, PHASES)
    for i, name in enumerate(PHASES):
        row = samples[name]
        _fields(row, ('seed', 'pairs', 'games', 'reports', 'left'))
        pairs = _number(row['pairs'], 1, 4096, integer=True)
        games = _number(row['games'], pairs*2, pairs*2, integer=True)
        _number(row['reports'], 2*games, 256*games, integer=True)
        _number(row['seed'], 0, 2**63-1, integer=True)
        if (row['seed'] != samples['train']['seed'] + i*10000
                or samples['train']['seed'] > 2**63-30000 or row['reports']%2
                or type(row['left']) is not list or len(row['left']) != 3
                or sum(_number(n, 0, games, integer=True) for n in row['left']) != games):
            raise ValueError('换边样本、分组种子或胜平负计数不符')


def _constant(samples):
    # A decision and its opposite perspective always carry equal weights.
    train, hold = samples['train'], samples['validation']
    p = (train['left'][1]+PSEUDOCOUNT)/(train['games']+3*PSEUDOCOUNT)
    q = hold['left'][1]/hold['games']
    return dict(win_ece=abs(p-q)/2, nll=-q*log(p)-(1-q)*log((1-p)/2),
                brier=1 + p*p + (1-p)**2/2 - 2*q*p - (1-q)*(1-p))


def _validate_metrics(metrics, samples):
    _fields(metrics, ('model', 'constant', 'raw', 'opening', 'upper95'))
    for key in ('model', 'constant', 'raw', 'opening'):
        row = metrics[key]
        _fields(row, ('brier', 'nll', 'win_ece'))
        _number(row['brier'], 0, 2)
        _number(row['nll'], 0, 700)
        _number(row['win_ece'], 0, 1)
    for key, reference in _constant(samples).items():
        if abs(metrics['constant'][key]-reference) > 1e-8:
            raise ValueError('训练常量与留出局统计不符')
    _fields(metrics['upper95'], ('brier', 'nll'))
    for key, upper in metrics['upper95'].items():
        _number(upper, -700, 1500)
        if upper+1e-9 < metrics['model'][key]-metrics['constant'][key]:
            raise ValueError('验收差异与区间不符')


def validate(data, spec):
    _fields(data, ('format', 'spec', 'temperature', 'weights', 'samples', 'metrics'))
    if data['format'] != FORMAT or canonical(data['spec']) != canonical(spec):
        raise ValueError('基线来源、格式、规则、赛季、配置或特征版本不匹配，请重新生成')
    weights = data['weights']
    if type(weights) is not list or len(weights) != len(FEATURES):
        raise ValueError('模型特征维度不符')
    for row in weights:
        if (type(row) is not list or len(row) != 3
                or abs(sum(_number(x, -60, 60) for x in row)) > 1e-7):
            raise ValueError('模型三分类系数不合法')
    if any(any(row) for uid, row in zip(IDS, weights[-len(IDS):])
           if uid not in spec['eligible']['train']):
        raise ValueError('未参与拟合的精灵不能有独立系数')
    if not any(any(row) for row in weights[1:]):
        raise ValueError('缺少有效预测系数')
    _number(data['temperature'], .1, 10)
    _validate_samples(data['samples'])
    _validate_metrics(data['metrics'], data['samples'])


def insufficiency(data):
    """Recompute status on load. No stored trained/calibrated flag is trusted."""
    problems = []
    for name, minimum, draws in zip(PHASES, LIMITS, MIN_DRAWS):
        row = data['samples'][name]
        if row['pairs'] < minimum or row['left'][1] < draws or min(row['left']) < 1:
            problems.append(name+' 换边对数或结局覆盖不足')
    metrics = data['metrics']
    if any(bound >= 0 for bound in metrics['upper95'].values()):
        problems.append('Brier 或 NLL 相对常量的改善证据不足')
    if metrics['model']['win_ece'] > .08:
        problems.append('胜率校准误差偏大')
    return '，'.join(problems)


def publish(path, payload, spec, *, overwrite=False):
    data = dict(format=FORMAT, spec=spec, **payload)
    if canonical(specification()) != canonical(spec):
        raise ValueError('采样期间规则或配置发生变化，请重跑')
    validate(data, spec)
    record = dict(data, checksum=digest(data))
    if len(canonical(record).encode('utf8'))+1 > MAX_BYTES:
        raise ValueError('权重文件过大')
    write_json(path, record, overwrite=overwrite)


def load(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError('需要本地普通 JSON 文件')
    with path.open('rb') as f:
        raw = f.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError('权重文件过大')
    try:
        data = json.loads(raw.decode('utf8'), object_pairs_hook=_unique)
        if type(data) is not dict or data.pop('checksum', None) != digest(data):
            raise ValueError('权重校验失败，请检查文件是否完整')
        validate(data, specification())
    except (RecursionError, OverflowError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('无效的基线 JSON 文件') from exc
    return data
