"""Single-seat desktop practice and reviewed demonstrations, independent of Qt."""
from copy import deepcopy
from pathlib import Path
import re
import secrets
from types import SimpleNamespace

from pvp import catalog, items
from tools import record_demo as cli


class DemoError(ValueError):
    """A message suitable for display without private referee diagnostics."""


def _history_line(before, slot, after):
    """The human choice may have been interrupted. Only report announced rival actions."""
    phase = '补位' if before['replacement'] else '出招'
    parts = [f"第 {before['turn']} 回合 {phase}", cli._name(before['me']),
             f'我方选择槽 {slot}  {cli.label(before, slot)}']
    for foe in (after['enemy'], *after['enemy_bench']):
        if foe['last_used'] is not None:
            move = catalog.skill(foe['uid'], foe['last_used'])
            parts.append(f"对方{cli._name(foe)}公开使用{move.name}")
    if after['foe_last_item'] is not None:
        parts.append('对方使用' + items.ITEMS[after['foe_last_item']].name)
    foe = after['enemy']
    parts.append(f"对方{cli._name(foe)} {foe['pct']:g}%")
    return ' · '.join(parts)


class DemoSession:
    """Keep both command streams private. Only a reviewed, complete game may be saved."""

    __slots__ = ('__side', '__split', '__source', '__directory', '__fingerprint', '__arena',
                 '__bot', '__locked', '__view', '__steps', '__history', '__outcome', '__saved')

    def __init__(self, *, split, side, size, inventory, seed=None, team=None,
                 source=None, opponent='first'):
        if type(side) is not int or side not in (0, 1):
            raise DemoError('请选择我方阵营。')
        if type(size) is not int or not 1 <= size <= 6:
            raise DemoError('每方人数应为 1 至 6。')
        if type(split) is not str or split not in cli.SPLITS:
            raise DemoError('请选择有效的配置分组。')
        if type(opponent) is not str or opponent not in ('first', 'random', 'damage', 'balanced'):
            raise DemoError('请选择内置对练方式。')
        if source is not None and (type(source) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', source)):
            raise DemoError('匿名来源码仅允许 1～80 位英文字母、数字、短横线和下划线。')
        if team is not None and (type(team) not in (list, tuple) or len(team) != size
                                 or any(type(uid) is not int for uid in team)):
            raise DemoError('我方手选阵容人数应与每方人数一致。')
        self.__side, self.__split, self.__source = side, split, source
        self.__steps, self.__history = [], ()
        self.__outcome, self.__saved = None, False
        if self.recording:
            try:
                self.__directory = cli.DIRECTORY
                cli._preflight(SimpleNamespace(output=None, game_id=None, source_id=source, split=split))
                self.__fingerprint = cli.fingerprint()
            except Exception:
                raise DemoError('记录预检失败，请检查匿名来源分组、已有记录和目录锁。') from None
        try:
            seed = secrets.randbits(63) if seed is None else seed
            self.__arena = cli.TextArena(seed, split=split, inventory=inventory)
            teams = [None, None]
            if team is not None:
                teams[side] = tuple(team)
            views = self.__arena.reset(*teams, size=size)
        except Exception:
            raise DemoError('无法开局，请核对分组、我方名单、赛季限制和练习设置。') from None
        try:
            self.__bot = cli._opponents(opponent, seed, (side,), False)[1 - side]
            self.__prepare(views)
        except Exception:
            hint = '该模式需要 NumPy。' if opponent in ('damage', 'balanced') else ''
            raise DemoError('对练初始化失败。' + hint) from None

    @property
    def view(self) -> dict:
        if self.__view is None:
            raise DemoError('本局已放弃。')
        return deepcopy(self.__view)

    @property
    def history(self) -> tuple[str, ...]:
        return self.__history

    @property
    def outcome(self) -> str | None:
        return self.__outcome

    @property
    def recording(self) -> bool:
        return self.__source is not None

    @property
    def split(self) -> str:
        return self.__split

    def __prepare(self, views):
        """Lock the other seat before returning control, including replacement and wait."""
        result = self.__arena.result()
        if result is None:
            rival = views[1 - self.__side]
            index = self.__bot(rival)
            if type(index) is not int or not 0 <= index < cli.ACTION_COUNT or not rival['mask'][index]:
                raise ValueError
            self.__locked = index
        else:
            self.__locked = None
            self.__outcome = {1: '我方胜', -1: '对方胜', 0: '平局'}[result[self.__side]]
        self.__view = views[self.__side]

    def play(self, index):
        if self.__arena is None or self.outcome is not None:
            raise DemoError('当前没有可操作的对局。')
        before = self.__view
        if type(index) is not int or not 0 <= index < cli.ACTION_COUNT or not before['mask'][index]:
            raise DemoError('该槽当前不可用，请重新选择。')
        try:
            if len(self.__steps) >= 128:
                raise ValueError
            pair = [self.__locked, self.__locked]
            pair[self.__side] = index
            step = dict(turn=before['turn'], decision='补位' if before['replacement'] else '出招',
                        left=self.__arena.commands(0)[pair[0]], right=self.__arena.commands(1)[pair[1]])
            self.__prepare(self.__arena.step(*pair))
            self.__steps.append(step)
            self.__history += (_history_line(before, index, self.__view),)
        except Exception:
            # The referee or the rival RNG may already have advanced. A retry could
            # pair an old observation with a different decision.
            self.cancel()
            raise DemoError('本步结算未完成，已放弃整局，未保存。') from None

    def save(self, *, confirmed) -> Path:
        if not self.recording or self.__saved:
            raise DemoError('仅未保存的记录局可提交。')
        if self.outcome is None or not self.__steps:
            raise DemoError('请完成整局后再提交。')
        if confirmed is not True:
            raise DemoError('请先复核并确认本方全程由人工操作。')
        arena = self.__arena
        if cli.DIRECTORY != self.__directory or arena.battle.finish_reason == '练习上限':
            raise DemoError('记录环境已变化或未到完整终局，无法提交。')
        try:
            row = dict(game_id=cli.digest([arena.setup, self.__steps]), source_id=self.__source,
                       split=self.split, confirmed=True, pool='standard', sides=[self.__side],
                       rules_version=arena.setup['rules_version'], fingerprint=self.__fingerprint,
                       setup=arena.setup, group_ids=arena.group_ids, steps=self.__steps,
                       winner=arena.battle.winner)
            path = cli._publish(row, None)
        except FileExistsError:
            raise DemoError('对局文件已存在或记录目录正在写入，未覆盖已有文件。') from None
        except OSError:
            raise DemoError('写入或清理异常，示范可能已保存。请先核对记录文件和目录锁。') from None
        except Exception:
            raise DemoError('提交失败，请核对重复对局、来源分组、规则版本及记录目录。') from None
        self.__saved = True
        return path

    def cancel(self):
        """Drop private state and permanently disable publication, even after a review."""
        self.__arena = self.__bot = self.__locked = self.__view = self.__source = None
        self.__steps.clear()
        self.__history = ()
        self.__outcome = None
