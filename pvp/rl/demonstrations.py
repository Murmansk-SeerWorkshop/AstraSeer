"""Audit confirmed, complete human games. Never infer decisions from incomplete footage."""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from unicodedata import normalize

from training import SPLITS, Sampler
from ..session import Match
from ..state import CURRENT_RULES
from .actions import ITEM_IDS, commands
from .artifacts import canonical, digest, fingerprint, unique_fields, write_json
from .env import _ObservedBattle, member
from .observation import report_view
from .reports import encode_report
from .season import Season

_REQUIRED = {'game_id', 'source_id', 'split', 'confirmed', 'pool', 'rules_version',
             'setup', 'group_ids', 'steps', 'sides'}
_SETUP = {'left', 'right', 'host', 'seed', 'rules_version'}
_DEFAULTS = dict(limit=50, tie_break='random', turn_end_order='host')
_PARTITIONS = 'seer-human-partitions/1'


def identifier(text):
    """The recorder's anonymous codes are stable across case and width variants."""
    return normalize('NFKC', text).casefold()


def _checksum(text):
    return isinstance(text, str) and len(text) == 64 and not set(text) - set('0123456789abcdef')


def human_assignments(metadata, games=(), checksum=None):
    """Extend only identity-to-split commitments, never labels, reports or action sequences."""
    origin = metadata.get('provenance', {})
    record = origin.get('human_assignments')
    if 'human_assignments' in origin:
        if not isinstance(record, dict) or record.get('format') != _PARTITIONS:
            raise ValueError('人工来源分组摘要版本不合法')
    elif (metadata.get('imitation_epochs') or origin.get('human_games')
          or 'demonstrations_sha256' in origin or 'initial_sha256' in origin):
        # An old warm start may itself have learned from additional unknown corpora.
        legacy = None if 'initial_sha256' in origin else origin.get('demonstrations_sha256')
        record = dict(format=_PARTITIONS, legacy_checksum=legacy)
    if record and 'legacy_checksum' in record:
        if (set(record) != {'format', 'legacy_checksum'}
                or record['legacy_checksum'] is not None and not _checksum(record['legacy_checksum'])):
            raise ValueError('旧权重的人工来源记录不合法')
        if not games:
            return record
        if not _checksum(checksum) or checksum != record['legacy_checksum']:
            raise ValueError('旧权重缺少独立来源分组记录，请使用可核对的原联合示范文件')
        record = None
    if record is None:
        record = dict(format=_PARTITIONS, salt=digest((_PARTITIONS, checksum)),
                      groups={split: [] for split in SPLITS})
    groups, salt = record.get('groups'), record.get('salt')
    if (set(record) != {'format', 'salt', 'groups'} or not _checksum(salt)
            or not isinstance(groups, dict) or set(groups) != set(SPLITS)):
        raise ValueError('人工来源分组摘要缺失')
    assigned = {}
    for split in SPLITS:
        if not isinstance(groups[split], list):
            raise ValueError('人工来源分组记录不合法')
        for token in groups[split]:
            if not _checksum(token) or token in assigned:
                raise ValueError('人工来源分组记录重复或损坏')
            assigned[token] = split
    if ('human_assignments' in origin and 'legacy_checksum' not in origin['human_assignments']
            and (metadata.get('imitation_epochs') or origin.get('human_games'))
            and len(groups['train']) < 2):
        raise ValueError('人工来源分组记录缺少训练来源或局号')
    for game in games:
        for kind, code in (('source', game.source_id), ('game', game.game_id)):
            token = digest((salt, kind, identifier(code)))
            if assigned.setdefault(token, game.split) != game.split:
                raise ValueError('人工示范来源或局号与初始权重的记录跨分组')
    output = {split: [] for split in SPLITS}
    for token in sorted(assigned):
        output[assigned[token]].append(token)
    return dict(format=_PARTITIONS, salt=salt, groups=output)


@dataclass(frozen=True)
class Episode:
    side: int
    actions: tuple
    reports: tuple
    score: int
    potentials: tuple

    def arrays(self):
        """One sequence per perspective. The terminal outcome is only a label."""
        import numpy as np

        return (np.stack([encode_report(r) for r in self.reports]),
                np.asarray(self.actions, dtype=np.int64), self.score)


@dataclass(frozen=True)
class _Identity:
    game_id: str
    source_id: str
    split: str


@dataclass(frozen=True)
class Game(_Identity):
    sides: tuple
    setup: dict
    group_ids: list
    steps: tuple
    winner: int | None

    @property
    def replay_key(self):
        # The same logged game cannot be relabeled under new IDs or a second seat.
        inventory = self.setup.get('inventory', [{}, {}])
        sides = [(self.group_ids[s], [step[key] for step in self.steps],
                  {k: v for k, v in inventory[s].items() if v}, s == self.setup['host'])
                 for s, key in enumerate(('left', 'right'))]
        return digest([self.setup['seed'], sorted(sides, key=canonical)])

    @property
    def episodes(self):
        """Recompute observations from scratch, before consuming either command."""
        battle = _ObservedBattle(**deepcopy(self.setup))
        reports = {s: [] for s in self.sides}
        targets = {s: [] for s in self.sides}
        potentials = {s: [] for s in self.sides}
        for step in self.steps:
            actions = step['left'], step['right']
            for s in self.sides:
                slots = commands(battle, s)
                reports[s].append(report_view(battle, s, slots))
                potentials[s].append(battle.public.potential(s))
                targets[s].append(slots.index(actions[s]))
            battle.public.begin()
            battle.step(*actions)
            battle.refresh()
        if not battle.done or battle.winner != self.winner:
            raise ValueError('示范的单侧重算与已核终局不一致')
        return tuple(Episode(s, tuple(targets[s]), tuple(reports[s]),
                             0 if self.winner is None else (1 if self.winner == s else -1),
                             tuple(potentials[s]))
                     for s in self.sides)


def _validate_setup(setup, groups, split):
    if (not isinstance(setup, dict) or not _SETUP <= setup.keys()
            or setup.keys() - _SETUP - _DEFAULTS.keys() - {'inventory'}
            or any(canonical(setup.get(k, v)) != canonical(v) for k, v in _DEFAULTS.items())
            or type(setup['rules_version']) is not int or setup['rules_version'] != CURRENT_RULES
            or type(setup['seed']) is not int or not 0 <= setup['seed'] < 2**64
            or type(setup['host']) is not int
            or setup['host'] not in (0, 1)):
        raise ValueError('示范需包含当前规则下的标准对局设置')
    if 'inventory' in setup and (CURRENT_RULES < 5 or not isinstance(setup['inventory'], list)
                                 or len(setup['inventory']) != 2
                                 or not all(isinstance(d, dict) for d in setup['inventory'])):
        raise ValueError('药剂库存设置不适用于本规则')
    if not isinstance(groups, list) or len(groups) != 2:
        raise ValueError('必须明确双方配置组号')
    sampler = Sampler(standard_only=True, split=split)
    season = Season.load()
    for key, gids in zip(('left', 'right'), groups, strict=True):
        team = setup[key]
        if (not isinstance(team, list) or not 1 <= len(team) <= 6 or not isinstance(gids, list)
                or len(gids) != len(team) or not all(isinstance(g, str) for g in gids)
                or not all(isinstance(u, dict) for u in team)
                or not season.allows([u.get('uid') for u in team])):
            raise ValueError(f'{key} 阵容或配置组号有误')
        for unit, gid in zip(team, gids, strict=True):
            expected = member(sampler.build(unit['uid'], gid))
            if canonical(unit) != canonical(expected):
                raise ValueError(f'{key} 面板、抗性或技能与首选原始配置不符')


def _check_header(row, expected):
    if (not isinstance(row, dict) or not _REQUIRED <= row.keys()
            or row.keys() - _REQUIRED - {'winner', 'fingerprint'}):
        raise ValueError('示范字段缺失或含未识别的数据')
    if 'fingerprint' in row and row['fingerprint'] != (expected or fingerprint()):
        raise ValueError('示范指纹与本地规则、数据、赛季或模型输入不符，请复核原始操作')
    if (row['confirmed'] is not True or row['pool'] != 'standard'
            or row['split'] not in SPLITS or type(row['rules_version']) is not int
            or row['rules_version'] != CURRENT_RULES):
        raise ValueError('只接受已确认且规则一致的标准整局示范')
    for key in ('game_id', 'source_id'):
        text = row[key]
        if (not isinstance(text, str) or not 1 <= len(text) <= 256 or text.strip() != text
                or not text.isprintable()):
            raise ValueError(f'缺少稳定的 {key}')


def _validate_game(row, expected):
    _check_header(row, expected)
    sides = row['sides']
    if (not isinstance(sides, list) or not 1 <= len(sides) <= 2
            or not all(type(s) is int and s in (0, 1) for s in sides)
            or len(set(sides)) != len(sides)):
        raise ValueError('必须明确人工操作者的阵营且不得重复')
    steps = row['steps']
    if not isinstance(steps, list) or not 1 <= len(steps) <= 128:
        raise ValueError('没有完整的示范动作序列')
    _validate_setup(row['setup'], row['group_ids'], row['split'])
    match = Match(**deepcopy(row['setup']))
    for i, step in enumerate(steps, start=1):
        battle = match.battle
        decision = '补位' if battle.pending else '出招'
        if (battle.done or not isinstance(step, dict) or not {'left', 'right'} <= step.keys()
                or step.keys() - {'left', 'right', 'turn', 'decision'}
                or type(step.get('turn', battle.turn)) is not int
                or step.get('turn', battle.turn) != battle.turn
                or step.get('decision', decision) != decision):
            raise ValueError(f'第 {i} 步时点或字段不符')
        pair = step['left'], step['right']
        for s, cmd in enumerate(pair):
            if type(cmd) not in (int, str) or cmd not in commands(battle, s):
                raise ValueError(f'第 {i} 步阵营 {s} 命令不合法')
        match.play(*pair)
    if not match.battle.done or match.battle.finish_reason == '练习上限':
        raise ValueError('未到完整终局，局部画面或中断记录不得作为整局示范')
    winner = match.battle.winner
    if 'winner' in row and canonical(row['winner']) != canonical(winner):
        raise ValueError('声明的结局与重算不符')
    return Game(row['game_id'], row['source_id'], row['split'], tuple(sides),
                deepcopy(match.setup), deepcopy(row['group_ids']), tuple(deepcopy(steps)), winner)


def _checked(row, expected):
    try:
        return _validate_game(row, expected)
    except (TypeError, KeyError, IndexError, OverflowError) as error:
        raise ValueError(f'无效的整局记录，{error}') from error


def validate_game(row):
    """Return a checked game or raise ValueError, without NumPy or PyTorch."""
    return _checked(row, None)


def read_corpus(path, *, training_only=False):
    """Hash one snapshot. In preflight keep only identities for non-training records."""
    games, ids, keys, sources = [], set(), set(), {}
    expected = None if training_only else fingerprint()
    checksum = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for i, raw in enumerate(stream, start=1):
            checksum.update(raw)
            try:
                line = raw.decode('utf-8-sig' if i == 1 else 'utf8')
                if not line.strip():
                    continue
                row = json.loads(line, object_pairs_hook=unique_fields)
                if isinstance(row, dict) and 'fingerprint' in row and expected is None:
                    expected = fingerprint()
                if training_only and isinstance(row, dict) and row.get('split') != 'train':
                    _check_header(row, expected)
                    game = _Identity(row['game_id'], row['source_id'], row['split'])
                    key = None
                else:
                    game = _checked(row, expected)
                    key = game.replay_key
                gid, source = identifier(game.game_id), identifier(game.source_id)
                if gid in ids or key in keys:
                    raise ValueError('同一局或同一编号重复录入')
                if sources.setdefault(source, game.split) != game.split:
                    raise ValueError('同一来源不能同时出现在多个分组中')
                ids.add(gid)
                if key is not None:
                    keys.add(key)
                games.append(game)
            except ValueError as error:
                raise ValueError(f'第 {i} 行，{error}') from error
    if not games:
        raise ValueError('示范文件没有完整对局')
    return games, checksum.hexdigest()


def read_games(path):
    """Return checked games without requiring NumPy or PyTorch."""
    return read_corpus(path)[0]


def audit(path):
    games, checksum = read_corpus(path)
    summary = {}
    for split in SPLITS:
        selected = [g for g in games if g.split == split]
        commands_used = Counter()
        items = dict.fromkeys(map(str, ITEM_IDS), 0)
        for g in selected:
            for s in g.sides:
                for step in g.steps:
                    action = step[('left', 'right')[s]]
                    commands_used['skill' if isinstance(action, int) else action.split(':')[0]] += 1
                    if isinstance(action, str) and action.startswith('item:'):
                        items[action[5:]] += 1
        summary[split] = dict(games=len(selected), sources=len({identifier(g.source_id) for g in selected}),
                              perspectives=sum(len(g.sides) for g in selected),
                              commands=dict(commands_used), item_selections=items)
    return dict(corpus_sha256=checksum, fingerprint=fingerprint(), groups=summary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('games', type=Path, help='整局人工示范 JSONL')
    parser.add_argument('--output', type=Path, help='仅输出无身份字段的分组摘要')
    args = parser.parse_args(argv)
    try:
        result = audit(args.games)
        if args.output:
            write_json(args.output, result)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(canonical(result))
    return result


if __name__ == '__main__':
    main()
