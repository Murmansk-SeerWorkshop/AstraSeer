"""Private, offline terminal matches. Synthetic practice cannot publish demonstrations."""
import argparse
from contextlib import contextmanager, nullcontext
import getpass
from math import isclose
import os
from pathlib import Path
from random import Random
import re
import secrets
import signal
import sys
from tempfile import TemporaryDirectory
import warnings

from pvp import catalog, items
from pvp.rl.actions import ACTION_COUNT, INVENTORY_MODES, ITEM_START, SKILL_SLOTS
from pvp.rl.artifacts import canonical, digest, fingerprint, write_json
from pvp.rl.baselines import BASELINES, choose
from pvp.rl.demonstrations import identifier, read_games, validate_game
from pvp.rl.env import Arena
from pvp.rl.reports import encode_report
from pvp.session import lineup
from training import SPLITS

DIRECTORY = Path(__file__).resolve().parents[1] / '.cache/human/records'
SIDES = ('左方', '右方')
HUMANS = {'left': (0,), 'right': (1,), 'both': (0, 1)}
CLEAR = '\x1b[2J\x1b[H'


class TextArena(Arena):
    """Use the referee's pre-decision reports without encoding NumPy arrays."""
    def views(self):
        return self.report(0), self.report(1)


class _Opponent:
    """One seat of one game. Only that seat's pre-decision report crosses this boundary."""
    def __init__(self, name, seed, side, predictor=None):
        self.name = name
        self.rng = Random(f'record-demo/{seed}/{side}')
        self.predictor = predictor
        self.state = None

    def __call__(self, view):
        mask = view['mask']
        legal = [i for i, on in enumerate(mask) if on]
        if len(mask) != ACTION_COUNT or not legal or any(type(x) is not bool for x in mask):
            raise ValueError('单侧动作掩码不完整。')
        if self.name == 'first':
            return legal[0]
        if self.name == 'random':
            return self.rng.choice(legal)
        row = encode_report(view)
        if list(row[-ACTION_COUNT:]) != mask:
            raise ValueError('单侧战报无法还原合法掩码。')
        if self.predictor is None:
            index = choose(self.name, row, self.rng)
            if type(index) is not int or index not in legal:
                raise ValueError('基线未返回合法动作。')
            return index
        prediction = self.predictor.predict(row, self.state)
        probs = prediction.probabilities
        if (probs is None or len(probs) != ACTION_COUNT
                or any(not 0 <= p <= 1 or (p and not mask[i]) for i, p in enumerate(probs))
                or not isclose(sum(probs), 1., abs_tol=1e-5)):
            raise ValueError('模型未返回合法的动作分布。')
        self.state = prediction.state
        return max(legal, key=probs.__getitem__)


def _opponents(spec, seed, humans, diagnostic):
    """Resolve dependencies and validate a trusted local checkpoint before the first prompt."""
    predictor = None
    path = None if spec in ('first', *BASELINES) else Path(spec)
    if path is not None and (path.suffix.lower() != '.pt' or path.is_symlink() or not path.is_file()):
        raise ValueError('请选择 first、random、damage、balanced 或可信的本地 .pt 策略。')
    if spec not in ('first', 'random'):
        try:
            import numpy  # noqa: F401
        except ImportError:
            raise ValueError('damage 和 balanced 需要 NumPy，本地策略还需要 PyTorch。') from None
    if path is not None:
        try:
            from pvp.rl.inference import Predictor
            predictor = Predictor.from_checkpoint(path, device='cpu', view='full')
        except ImportError:
            raise ValueError('本地策略需要 NumPy 和 PyTorch。') from None
        except Exception:
            # Checkpoint readers may include private paths and metadata in errors.
            raise ValueError('策略读取失败，请核对文件、模型格式与本地指纹。') from None
        if not diagnostic and not predictor.trained:
            raise ValueError('仅允许正式已训练策略。诊断需使用 --auto --split validation --diagnostic。')
        if diagnostic:
            print(f'validation · 仅诊断 · 策略用途 {predictor.purpose}')
        spec = 'model'
    return {s: _Opponent(spec, seed, s, predictor) for s in (0, 1) if s not in humans}


def _name(unit):
    return catalog.profile(unit['uid'])['name'] + (f"·{unit['lead']}" if unit['lead'] else '')


def _status(unit):
    changes = [f'{catalog.NAMES.get(k, "命中")}{v:+d}' for k, v in unit['stages'].items() if v]
    return ' '.join([*unit['status'], *changes])


def label(view, slot):
    """Resolve one legal slot using only this seat's report, never the opponent's choice."""
    if not view['mask'][slot]:
        return '—'
    if view['wait']:
        return '等待'
    if slot < SKILL_SLOTS:
        row = view['me']['skills'][slot]
        move = catalog.skill(view['me']['uid'], row['id'])
        return f"{move.name}  PP {row['pp']}/{row['max_pp']}  {move.element}  先制 {move.priority:+d}"
    if slot < ITEM_START:
        ally = view['bench'][slot - SKILL_SLOTS]
        return f"换入 {_name(ally)} {ally['hp']}/{ally['max']} {_status(ally)}".rstrip()
    key = items.ITEM_IDS[slot - ITEM_START]
    item = items.ITEMS[key]
    return f"{item.name} ×{view['inventory'][key]}  {item.describe()}"


def render(view):
    me, foe = view['me'], view['enemy']
    phase = '补位' if view['replacement'] else '出招'
    lines = [f"第 {view['turn']} 回合 · {phase}",
             f"我方 {_name(me)} {me['hp']}/{me['max']} {_status(me)}",
             f"对方 {_name(foe)} {foe['pct']:g}% {_status(foe)}"]
    if me['shield'] or me['cover'] or me['reserve_hp']:
        lines.append(f"我方护盾 {me['shield']} · 护罩 {me['cover']} · 副位体力 {me['reserve_hp']}")
    if foe['revealed']:
        names = [catalog.skill(foe['uid'], sid).name for sid in foe['revealed']]
        lines.append('对方已公开技能 ' + '、'.join(names))
    if view['enemy_bench']:
        lines.append('对方曾登场 ' + '、'.join(
            f"{_name(u)} {u['pct']:g}%" for u in view['enemy_bench']))
    for title, key, unit in (('我方', 'own', me), ('对方', 'foe', foe)):
        if unit['last_used']:
            lines.append(f"{title}上步公开使用 " + catalog.skill(unit['uid'], unit['last_used']).name)
        if item := view[key + '_last_item']:
            lines.append(f'{title}上步使用 ' + items.ITEMS[item].name)
    lines.extend(f'{i:2}  {label(view, i)}' for i in range(ACTION_COUNT))
    return '\n'.join(lines)


def _secret(prompt):
    # A non-echoing terminal is essential. getpass normally falls back to plain input.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            answer = getpass.getpass(prompt, stream=sys.stdout).strip()
    except getpass.GetPassWarning as exc:
        raise ValueError('终端无法关闭回显。') from exc
    if answer.lower() in ('q', 'quit'):
        raise EOFError
    return answer


def _interrupt(*_):
    raise KeyboardInterrupt


@contextmanager
def _terminal(shared):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('人工记录需要交互终端，管道和重定向只可用 --auto 练习。')
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        import msvcrt
        api = ctypes.windll.kernel32
        handle = wintypes.HANDLE(msvcrt.get_osfhandle(sys.stdout.fileno()))
        saved = wintypes.DWORD()
        if shared and (not api.GetConsoleMode(handle, ctypes.byref(saved))
                       or not api.SetConsoleMode(handle, saved.value | 5)):
            raise ValueError('双人模式需要支持备用屏的终端。')
        try:
            yield
        finally:
            if shared:
                api.SetConsoleMode(handle, saved.value)
        return
    import termios
    if os.ttyname(0) != os.ttyname(1) or os.tcgetpgrp(0) != os.getpgrp():
        raise ValueError('需在同一前台终端操作，双人模式需支持备用屏。')
    if shared:
        import curses
        try:
            curses.setupterm(fd=sys.stdout.fileno())
        except curses.error as exc:
            raise ValueError('无法确认终端能力。') from exc
        if not all(code in (curses.tigetstr(key) or b'') for key, code in
                   (('smcup', b'?1049h'), ('rmcup', b'?1049l'))):
            raise ValueError('双人模式需要支持备用屏的终端。')
    old = signal.signal(signal.SIGTSTP, _interrupt)
    try:
        yield
    except termios.error as exc:
        raise OSError('终端控制失败。') from exc
    finally:
        signal.signal(signal.SIGTSTP, old)


@contextmanager
def _screen():
    # Keep the shell (including any explicit team arguments) hidden across handoffs.
    try:
        print('\x1b[?1049h' + CLEAR, end='', flush=True)
        yield
    finally:
        print(CLEAR + '\x1b[?1049l', end='', flush=True)


@contextmanager
def _seat(side, shared):
    if shared:
        code = str(1000 + secrets.randbelow(9000))
        if _secret(f'请交给{SIDES[side]}，另一人移开视线。输入交接码 {code} 继续：') != code:
            raise EOFError
    try:
        yield
    finally:
        if shared:
            print(CLEAR, end='', flush=True)


def _choose(side, view, shared):
    with _seat(side, shared):
        print(SIDES[side], render(view), flush=True)
        while True:
            answer = _secret('输入合法槽号 0～13（不回显，q 放弃）：')
            if answer in map(str, range(ACTION_COUNT)) and view['mask'][int(answer)]:
                return int(answer)
            print('该槽当前不可用，请重选。', flush=True)


def _review(side, history, outcome, split, shared):
    with _seat(side, shared):
        for start in range(0, len(history), 8):
            if start:
                _secret('按回车查看下一页，q 放弃：')
                if shared:
                    print(CLEAR, end='')
            print(f'{SIDES[side]}复核 · {split} · {outcome} · 本方选择（含未执行）')
            print(*history[start:start+8], sep='\n', flush=True)
        print('保存内容含双方初始配置、库存和全部私有指令。请确认本侧全程人工选择且记录准确。')
        if _secret('输入大写 SAVE 同意保存，其他输入放弃：') != 'SAVE':
            raise EOFError


def _play(arena, views, humans, opponents):
    """Request both seats against the same pre-step state. Never auto-fill a human turn."""
    history = [[], []]
    steps = []
    while arena.result() is None:
        if len(steps) >= 128:
            raise ValueError('对局超过整局验收步数。')
        slots = [arena.commands(s) for s in (0, 1)]
        # Finish non-human decisions before requesting any input for this step.
        chosen = [None, None]
        for side, opponent in opponents.items():
            chosen[side] = opponent(views[side])
        phase = '补位' if views[0]['replacement'] else '出招'
        turn = views[0]['turn']
        for side in humans:
            view = views[side]
            index = _choose(side, view, len(humans) == 2)
            history[side].append(f"{turn} 回合 {phase} · {_name(view['me'])} · "
                                 f"槽 {index} · {label(view, index)}")
            chosen[side] = index
        step = dict(turn=turn, decision=phase,
                    left=slots[0][chosen[0]], right=slots[1][chosen[1]])
        views = arena.step(*chosen)
        steps.append(step)
    if not steps or arena.battle.finish_reason == '练习上限':
        raise ValueError('对局未到可验收终局。')
    winner = arena.battle.winner
    outcome = '平局' if winner is None else SIDES[winner] + '胜'
    print(f'离线终局 · {outcome} · {len(steps)} 步')
    for side in humans:
        _review(side, history[side], outcome, arena.split, len(humans) == 2)
    return steps


def _directory(target):
    parent = target.parent if target else DIRECTORY
    if parent.is_symlink() or (target and (target.suffix.lower() != '.jsonl' or target.is_symlink())):
        raise ValueError('请在独立记录目录中选择新的普通 .jsonl 文件。')
    if target and target.exists():
        raise FileExistsError
    return parent


def _records(parent):
    for sibling in sorted(parent.iterdir()):
        if sibling.suffix.lower() == '.jsonl':
            if sibling.is_symlink() or not sibling.is_file():
                raise ValueError('记录目录含非普通文件。')
            yield sibling


def _preflight(args):
    """Reject known conflicts before play. Publication must still repeat the joint check."""
    parent = _directory(args.output)
    if not parent.exists():
        return
    if (parent / '.record-demo.lock').exists():
        raise FileExistsError
    source = identifier(args.source_id)
    game_id = identifier(args.game_id) if args.game_id else None
    for sibling in _records(parent):
        for game in read_games(sibling):
            if (identifier(game.game_id) == game_id or
                    (identifier(game.source_id) == source and game.split != args.split)):
                raise ValueError('局号重复或来源跨组。')


def _publish(row, path):
    """One immutable JSONL per game. Jointly check all sibling records under a writer lock."""
    game = validate_game(row)
    target = path or DIRECTORY / (game.replay_key + '.jsonl')
    parent = _directory(target)
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = parent / '.record-demo.lock'
    with lock.open('x'):
        pass  # Keep the exclusive directory entry, not an open Windows handle.
    try:
        if target.exists():
            raise FileExistsError('已有文件，拒绝覆盖。')
        with TemporaryDirectory(dir=parent) as folder:
            corpus = Path(folder) / 'audit.jsonl'
            with corpus.open('x', encoding='utf8') as out:
                for sibling in _records(parent):
                    previous = sibling.read_text(encoding='utf-8-sig')
                    if not previous.strip():
                        raise ValueError('已有记录为空。')
                    out.write(previous + '\n')
                out.write(canonical(row) + '\n')
            read_games(corpus)
        write_json(target, row)
    finally:
        lock.unlink(missing_ok=True)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description='离线人工示范。q、Ctrl+C 或拒绝复核均放弃整局。',
                                     allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--auto', action='store_true', help='自动练习，只打印摘要，禁止保存')
    mode.add_argument('--list', action='store_true', help='列出该分组有首选配置的标准精灵')
    mode.add_argument('--human', choices=HUMANS, help='人工侧 left、right 或 both，默认 left')
    parser.add_argument('--opponent', '--against', metavar='POLICY',
                        help='非人工侧策略 first（默认）、random、damage、balanced 或可信本地 .pt')
    parser.add_argument('--diagnostic', action='store_true',
                        help='仅限 --auto --split validation 用 .pt 练习，可检查非正式权重')
    parser.add_argument('--split', choices=SPLITS, help='人工示范须显式选组')
    parser.add_argument('--seed', type=int, help='非负 63 位整数，未填时人工随机，练习默认 1')
    parser.add_argument('--left', help='左方编号或全名，多个用逗号分隔')
    parser.add_argument('--right', help='右方编号或全名，多个用逗号分隔')
    parser.add_argument('--size', type=int, default=6, help='未指定的队伍抽取 1～6 只')
    parser.add_argument('--inventory', choices=INVENTORY_MODES, default='none')
    parser.add_argument('--source-id', help='稳定匿名来源码，跨局复用，不可跨组')
    parser.add_argument('--game-id', help='可选的唯一匿名局号，默认按对局生成')
    parser.add_argument('--output', type=Path, help='新 .jsonl 文件，默认在 .cache/human/records/')
    args = parser.parse_args(argv)
    if args.opponent is not None and (args.list or args.human == 'both'):
        parser.error('列名单或双人局不能指定非人工策略。')
    if args.diagnostic and not (args.auto and args.split == 'validation'
                                and args.opponent and Path(args.opponent).suffix.lower() == '.pt'):
        parser.error('诊断仅限 --auto --split validation --opponent 本地策略.pt。')
    if args.auto or args.list:
        if any(v is not None for v in (args.source_id, args.game_id, args.output)):
            parser.error('练习或列名单不能使用记录参数。')
    elif not args.source_id or not args.split:
        parser.error('记录前须指定 --split 和匿名 --source-id。')
    for value in (args.source_id, args.game_id):
        if value is not None and not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value):
            parser.error('匿名码只允许 1～80 位 ASCII 字母、数字、短横线和下划线。')
    try:
        seed = args.seed if args.seed is not None else (1 if args.auto else secrets.randbits(63))
        arena = TextArena(seed, split=args.split or 'train', inventory=args.inventory)
        if args.list:
            for uid in arena.pool:
                print(uid, catalog.profile(uid)['name'])
            return 0
        teams = [lineup(value) if value is not None else None for value in (args.left, args.right)]
        views = arena.reset(*teams, size=args.size)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    humans = () if args.auto else HUMANS[args.human or 'left']
    if humans:
        try:
            _preflight(args)
        except FileExistsError:
            parser.error('目标已存在或目录正在写入，请选择新文件或稍后重试。')
        except (OSError, ValueError):
            parser.error('请检查记录目录和文件格式、已有局号及来源所属分组。')
    try:
        policy = 'first' if args.opponent is None else args.opponent
        opponents = _opponents(policy, seed, humans, args.diagnostic)
    except OSError:
        parser.error('无法访问本地策略。')
    except ValueError as exc:
        parser.error(str(exc))
    try:
        shared = len(humans) == 2
        with (_terminal(shared) if humans else nullcontext(),
              _screen() if shared else nullcontext()):
            if humans:
                rival = ' · 对练 ' + next(iter(opponents.values())).name if opponents else ''
                print(f'标准首选 · {args.split} · 人工{"、".join(SIDES[i] for i in humans)}'
                      f'{rival}。q 随时放弃。')
            steps = _play(arena, views, humans, opponents)
    except (KeyboardInterrupt, EOFError):
        print('已放弃整局，未保存。', file=sys.stderr)
        return 1
    except (ValueError, OSError, ImportError, RuntimeError):
        print('交互、策略或结算失败，未保存。请核对前台终端和对练策略。', file=sys.stderr)
        return 1
    if not humans:
        print('自动练习结束，未创建示范。')
        return 0
    row = dict(game_id=args.game_id or digest([arena.setup, steps]), source_id=args.source_id,
               pool='standard', split=args.split, confirmed=True, rules_version=arena.setup['rules_version'],
               fingerprint=fingerprint(), setup=arena.setup, group_ids=arena.group_ids, steps=steps,
               sides=list(humans), winner=arena.battle.winner)
    try:
        path = _publish(row, args.output)
    except FileExistsError:
        parser.error('文件已存在或目录正在写入，拒绝覆盖。')
    except ValueError:
        parser.error('未通过联合验收。请检查已有记录、重复对局或跨组来源。')
    except (OSError, KeyboardInterrupt):
        parser.error('写入或清理中断，请先核对目标文件与目录锁，再决定是否重试。')
    print(f'已通过整局与同目录联合验收，保存到 {path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
