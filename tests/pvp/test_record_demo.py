"""Synthetic terminal input only. No human data is collected or retained."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from importlib.util import find_spec
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import warnings

from pvp.rl.demonstrations import read_games
from tools import record_demo as demo

NUMPY = find_spec('numpy') is not None
TORCH = NUMPY and find_spec('torch') is not None


class Recorder(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / 'one.jsonl'

    def run_cli(self, *args, answers=(), auto=False, reject_handoff=False):
        stream = io.StringIO()
        values = iter(answers)

        def ask(prompt, **kwargs):
            if auto:
                self.fail('自动练习不得询问或确认人工决策')
            if '交接码' in prompt:
                return 'wrong' if reject_handoff else re.search(r'\d{4}', prompt)[0]
            if '下一页' in prompt:
                return ''
            answer = next(values)
            if isinstance(answer, BaseException):
                raise answer
            return answer

        with (redirect_stdout(stream), redirect_stderr(stream),
              patch.object(demo, '_terminal'), patch.object(demo.getpass, 'getpass', ask)):
            try:
                code = demo.main(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, stream.getvalue()

    def play(self, *args, path=None, answers=('3', 'SAVE'), source='fixture-A', split='train'):
        return self.run_cli('--source-id', source, '--split', split, '--seed', '9',
                            '--left', '帝皇之戎', '--right', '4797', '--output', str(path or self.path),
                            *args, answers=answers)

    def test_confirmed_record_is_single_standard_game_with_only_the_human_side(self):
        code, text = self.play('--inventory', 'practice')
        self.assertEqual(code, 0, text)
        game, = read_games(self.path)
        self.assertEqual(game.sides, (0,))
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['fingerprint'], demo.fingerprint())
        self.assertEqual(game.split, 'train')
        self.assertEqual(game.winner, 0)
        self.assertEqual(game.steps, (dict(turn=1, decision='出招', left=38567, right=38018),))
        self.assertEqual(game.episodes[0].actions, (3,))
        self.assertEqual(game.setup['inventory'][1]['300749'], 1)
        self.assertTrue(all(game.group_ids))
        self.assertNotIn(game.group_ids[0][0], text)
        self.assertNotIn('极渊·堕煞', text)  # Baseline was KO'd before it could act.
        self.assertNotIn(str(game.setup['seed']), text)
        self.assertNotIn('fixture-A', text)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_dual_control_requires_both_reviews_and_no_seat_sees_the_other_action(self):
        answers = ('3', '3', 'SAVE', 'SAVE')
        code, text = self.play('--human', 'both', answers=answers)
        self.assertEqual(code, 0, text)
        game, = read_games(self.path)
        self.assertEqual(game.sides, (0, 1))
        self.assertEqual(game.steps[0]['right'], 38019)
        self.assertEqual(game.episodes[1].actions, (3,))
        self.assertEqual(text.count('\x1b[?1049h'), 1)
        self.assertEqual(text.count('\x1b[?1049l'), 1)
        frames = [block for block in text.split(demo.CLEAR) if '回合' in block]
        self.assertEqual(len(frames), 4)
        for frame in (frames[0], frames[2]):
            self.assertNotIn('极渊·荡世', frame)
        for frame in (frames[1], frames[3]):
            self.assertNotIn('钺·破夜黎明', frame)
        self.assertIn('极渊·荡世', frames[3])

    def test_bad_handoff_or_interruption_restores_screen_without_revealing_another_seat(self):
        code, text = self.run_cli('--split', 'train', '--source-id', 'fixture-A',
                                  '--human', 'both', '--output', str(self.path), reject_handoff=True)
        self.assertNotEqual(code, 0)
        self.assertNotIn('我方', text)
        self.assertIn(demo.CLEAR + '\x1b[?1049l', text)
        code, text = self.play('--human', 'both', answers=('3', KeyboardInterrupt()))
        self.assertNotEqual(code, 0)
        self.assertEqual(text.count('\x1b[?1049l'), 1)
        self.assertFalse(list(self.root.iterdir()))

    def test_cancel_eof_invalid_actions_and_second_player_refusal_never_publish(self):
        for answers in (('q',), (EOFError(),), (KeyboardInterrupt(),), ('3', ''),
                        ('3', 'yes'), ('3', EOFError()), ('14', '-1', '5', '10', 'q')):
            with self.subTest(answers=answers):
                self.assertNotEqual(self.play(answers=answers)[0], 0)
                self.assertFalse(list(self.root.iterdir()))
        code, _ = self.play('--human', 'both', answers=('3', '3', 'SAVE', 'no'))
        self.assertNotEqual(code, 0)
        self.assertFalse(list(self.root.iterdir()))

    def test_wrong_slots_reprompt_and_right_only_never_labels_left(self):
        code, text = self.play('--human', 'right', answers=('0',) * 4 + ('SAVE',))
        self.assertEqual(code, 0, text)
        game, = read_games(self.path)
        self.assertEqual(game.sides, (1,))
        self.assertEqual([x.side for x in game.episodes], [1])
        code, text = self.play(path=self.root / 'next.jsonl',
                               answers=('x', '4.0', '-1', '5', '11', '3', 'SAVE'))
        self.assertEqual(code, 0, text)
        game, = read_games(self.root / 'next.jsonl')
        self.assertEqual(game.episodes[0].actions, (3,))

    def test_recorded_steps_include_inventory_and_separate_replacement(self):
        code, text = self.run_cli('--source-id', 'fixture-A', '--split', 'train', '--seed', '9',
                                  '--left', '4950,3711', '--right', '4797,4500,3056',
                                  '--inventory', 'practice', '--output', str(self.path),
                                  answers=('3', '0', '10', '5', *['0'] * 8, 'SAVE'))
        self.assertEqual(code, 0, text)
        game, = read_games(self.path)
        self.assertEqual(game.steps[1]['decision'], '补位')
        self.assertEqual(game.steps[1]['left'], 'wait')
        self.assertEqual(game.steps[1]['right'], 'switch:1')
        self.assertEqual(game.steps[2]['left'], 'item:300701')
        self.assertEqual(game.steps[3]['left'], 'switch:1')

    def test_noninteractive_pipe_cannot_claim_a_human_game(self):
        proc = subprocess.run([sys.executable, '-S', '-B', '-X', 'utf8', '-m', 'tools.record_demo',
                               '--source-id', 'fixture-A', '--split', 'train', '--output', str(self.path)],
                              input='3\nSAVE\n', capture_output=True, encoding='utf8',
                              cwd=Path(__file__).resolve().parents[2])
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn('Traceback', proc.stderr)
        self.assertFalse(self.path.exists())

    def test_no_getpass_echo_fallback(self):
        def insecure(*args, **kwargs):
            warnings.warn('echo', demo.getpass.GetPassWarning)
            return '3'
        with patch.object(demo.getpass, 'getpass', insecure), self.assertRaises(ValueError):
            demo._secret('槽位')

    def test_automatic_is_repeatable_and_has_no_write_or_side_labels(self):
        for split in ('train', 'validation', 'test'):
            args = ('--auto', '--split', split, '--seed', '29', '--size', '2', '--inventory', 'mixed')
            result = self.run_cli(*args, auto=True)
            self.assertEqual(result[0], 0, result[1])
            self.assertEqual(result, self.run_cli(*args, auto=True))
            self.assertNotIn('confirmed', result[1])
            self.assertNotIn('source_id', result[1])
        for opts in (('--output', str(self.path)), ('--source-id', 'fixture'), ('--human', 'left')):
            self.assertNotEqual(self.run_cli('--auto', *opts, auto=True)[0], 0)
        self.assertFalse(list(self.root.iterdir()))

    def test_random_uses_its_own_seed_and_never_labels_or_reveals_the_opponent(self):
        code, text = self.play('--opponent', 'random')
        self.assertEqual(code, 0, text)
        row = json.loads(self.path.read_text(encoding='utf8'))
        self.assertEqual(set(row), {'game_id', 'source_id', 'pool', 'split', 'confirmed',
                                    'rules_version', 'fingerprint', 'setup', 'group_ids',
                                    'steps', 'sides', 'winner'})
        self.assertEqual(row['fingerprint'], demo.fingerprint())
        self.assertEqual(row['sides'], [0])
        self.assertEqual(row['steps'], [dict(turn=1, decision='出招', left=38567, right=38019)])
        self.assertEqual([ep.side for ep in read_games(self.path)[0].episodes], [0])
        self.assertNotIn('极渊·荡世', text)

    def test_stdlib_practice_and_dependency_failures_never_publish(self):
        script = """
import sys
from tools import record_demo
for opponent in ('first', 'random'):
    assert record_demo.main(['--auto', '--opponent', opponent, '--seed', '9', '--size', '2']) == 0
assert 'torch' not in sys.modules and 'numpy' not in sys.modules
for name in ('balanced', 'damage', sys.argv[1]):
    try:
        record_demo.main(['--auto', '--opponent', name])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError('optional dependencies missing')
"""
        model = self.root / 'private.pt'
        model.touch()
        result = subprocess.run([sys.executable, '-S', '-B', '-X', 'utf8', '-c', script, str(model)],
                                capture_output=True, encoding='utf8', cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('NumPy', result.stderr)
        self.assertIn('PyTorch', result.stderr)
        self.assertNotIn(str(model), result.stderr)
        self.assertEqual(list(self.root.iterdir()), [model])

    def test_opponent_conflicts_fail_before_input_and_auto_never_takes_record_options(self):
        for options in (('--human', 'both'), ('--list',), ('--auto', '--output', str(self.path)),
                        ('--auto', '--source-id', 'fixture'), ('--auto', '--game-id', 'fixture'),
                        ('--auto', '--split', 'validation', '--diagnostic')):
            self.assertEqual(self.run_cli(*options, '--opponent', 'random', auto=True)[0], 2)
        for value in ('unknown', str(self.root / 'missing.pt'), str(self.root / 'unsafe.pkl'), ''):
            self.assertEqual(self.play('--opponent', value, answers=())[0], 2)
        self.assertFalse(list(self.root.iterdir()))

    @unittest.skipUnless(NUMPY, '需要 NumPy')
    def test_heuristics_are_reproducible_and_never_publish_automatic_games(self):
        for name in ('damage', 'balanced'):
            with self.subTest(name=name), patch.object(demo, '_publish') as publish:
                args = ('--auto', '--opponent', name, '--seed', '29', '--inventory', 'practice',
                        '--size', '3')
                result = self.run_cli(*args, auto=True)
                self.assertEqual(result[0], 0, result[1])
                self.assertEqual(result, self.run_cli(*args, auto=True))
                publish.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))
        code, text = self.play('--opponent', 'balanced')
        self.assertEqual(code, 0, text)
        game, = read_games(self.path)
        self.assertEqual(game.sides, (0,))
        self.assertEqual(game.steps[0]['right'], 38020)

    @unittest.skipUnless(TORCH, '需要 PyTorch 和 NumPy')
    def test_real_checkpoint_diagnostic_is_validation_only_without_recording_or_training(self):
        import torch
        from pvp.rl.model import Policy, export

        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(47)
            net = Policy().eval()
        for purpose in ('untrained', 'quick', 'training', 'smoke'):
            model = self.root / (purpose + '.pt')
            # Synthetic counters exercise provenance independently of the update count.
            export(model, net, updates=int(purpose in ('quick', 'smoke')), provenance={'purpose': purpose})
            opts = ('--opponent', str(model))
            code, text = self.play(*opts, answers=())
            self.assertEqual(code, 2, text)
            self.assertIn('已训练', text)
            self.assertNotIn(str(model), text)
            self.assertEqual(self.run_cli('--auto', *opts, auto=True)[0], 2)
        self.assertEqual(self.play(*opts, '--diagnostic', split='validation', answers=())[0], 2)
        for split in ('train', 'test'):
            self.assertEqual(self.run_cli('--auto', '--diagnostic', '--split', split, *opts)[0], 2)
        with patch.object(demo, '_publish') as publish:
            args = ('--auto', '--split', 'validation', '--diagnostic', '--size', '1', *opts)
            code, text = self.run_cli(*args, auto=True)
            self.assertEqual(code, 0, text)
            self.assertIn('未创建示范', text)
            self.assertIn('诊断', text)
            self.assertIn('smoke', text)
            self.assertNotIn(str(model), text)
            publish.assert_not_called()
        model.write_bytes(b'bad checkpoint')
        code, text = self.play(*opts, answers=())
        self.assertEqual(code, 2, text)
        self.assertNotIn(str(model), text)
        self.assertFalse(list(self.root.glob('*.jsonl')))

    @unittest.skipUnless(NUMPY, '需要 NumPy')
    def test_model_decides_before_input_without_storing_path_scores_or_model_side(self):
        model = self.root / 'private.pt'
        model.touch()
        predictor = Mock(trained=True, purpose='training')
        predictor.predict.return_value = SimpleNamespace(
            probabilities=(0., 0., 0., .5, .5) + (0.,) * 9, state=object())
        with patch('pvp.rl.inference.Predictor.from_checkpoint', return_value=predictor) as load:
            code, text = self.play('--opponent', str(model))
            self.assertEqual(code, 0, text)
            load.assert_called_once_with(model, device='cpu', view='full')
            predictor.predict.assert_called_once()
            predictor.predict.side_effect = RuntimeError('private details')
            code, error = self.play('--opponent', str(model), answers=(), path=self.root / 'abort.jsonl')
            self.assertEqual(code, 1, error)
        row = json.loads(self.path.read_text(encoding='utf8'))
        self.assertEqual(row['sides'], [0])
        self.assertEqual(row['steps'][0]['right'], 38019)
        self.assertNotIn('极渊·荡世', text)
        self.assertNotIn('private', text + error + str(row))
        self.assertEqual(list(self.root.glob('*.jsonl')), [self.path])

    def test_split_and_roster_constraints_fail_before_input(self):
        for opts in (('--left', '2724'), ('--right', '4950,4950'), ('--seed', '-1'),
                     ('--size', '7'), ('--left', '3711', '--split', 'validation'),
                     ('--left', '4903,4354,3432,4766')):
            with self.subTest(opts=opts):
                code, _ = self.run_cli('--auto', *opts, auto=True)
                self.assertNotEqual(code, 0)
        code, text = self.run_cli('--list', '--split', 'validation', auto=True)
        self.assertEqual(code, 0)
        self.assertIn('4950', text)
        self.assertNotIn('3711', text)

    def test_partial_unconfirmed_or_tampered_games_cannot_be_published(self):
        self.assertEqual(self.play()[0], 0)
        row = json.loads(self.path.read_text(encoding='utf8'))
        for fields in (dict(confirmed=False), dict(steps=[]), dict(group_ids=[]), dict(winner=1)):
            with self.assertRaises(ValueError):
                demo._publish({**row, **fields}, self.root / 'rejected.jsonl')
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_validate_all_siblings_and_refuse_cross_split_source_or_renamed_replay(self):
        self.assertEqual(self.play('--game-id', 'test-one')[0], 0)
        original = self.path.read_bytes()
        target = self.root / 'next.jsonl'
        for opts in (dict(source='fixture-B'), dict(split='test')):
            code, _ = self.play('--game-id', 'test-new', path=target, **opts)
            self.assertNotEqual(code, 0)
            self.assertFalse(target.exists())
        self.assertNotEqual(self.play('--game-id', 'test-one', path=target,
                                      split='test', source='fixture-C')[0], 0)
        self.assertEqual(self.play(path=target, split='test', source='fixture-B')[0], 0)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(read_games(target)[0].split, 'test')
        broken = self.root / 'bad.jsonl'
        broken.write_text('{', encoding='utf8')
        self.assertNotEqual(self.play(path=self.root / 'third.jsonl',
                                      split='validation', source='fixture-C')[0], 0)
        self.assertEqual(set(self.root.iterdir()), {self.path, target, broken})

    def test_preflight_detects_known_conflicts_before_asking_for_a_move(self):
        self.assertEqual(self.play('--game-id', 'existing')[0], 0)
        other = self.root / 'other.jsonl'
        self.assertNotEqual(self.play(answers=())[0], 0)
        self.assertNotEqual(self.play('--game-id', 'existing', path=other, answers=())[0], 0)
        with self.assertRaisesRegex(ValueError, '局号重复'):
            demo._preflight(SimpleNamespace(output=other, game_id='EXISTING', source_id='anon', split='train'))
        with self.assertRaisesRegex(ValueError, '来源跨组'):
            demo._preflight(SimpleNamespace(output=other, game_id=None, source_id='FiXtUrE-a', split='test'))
        self.assertNotEqual(self.play(path=other, split='validation', answers=())[0], 0)
        self.assertNotEqual(self.play(path=self.root / 'data.txt', answers=())[0], 0)
        self.assertFalse(other.exists())

    def test_default_directory_is_only_created_after_final_confirmation(self):
        target = self.root / 'private' / 'records'
        args = ('--split', 'test', '--source-id', 'synthetic', '--seed', '9',
                '--left', '4950', '--right', '4797')
        with patch.object(demo, 'DIRECTORY', target):
            self.assertNotEqual(self.run_cli(*args, answers=('3', 'no'))[0], 0)
            self.assertFalse(target.exists())
            self.assertEqual(self.run_cli(*args, answers=('3', 'SAVE'))[0], 0)
        path, = target.iterdir()
        game, = read_games(path)
        self.assertEqual(path.name, game.replay_key + '.jsonl')
        self.assertEqual(game.split, 'test')

    def test_refuse_existing_path_lock_and_interrupted_publication(self):
        self.path.write_bytes(b'private')
        self.assertNotEqual(self.play()[0], 0)
        self.assertEqual(self.path.read_bytes(), b'private')
        self.path.unlink()
        lock = self.root / '.record-demo.lock'
        lock.touch()
        self.assertNotEqual(self.play()[0], 0)
        self.assertEqual(list(self.root.iterdir()), [lock])
        lock.unlink()
        with patch('pvp.rl.artifacts.os.link', side_effect=OSError('unavailable')):
            self.assertNotEqual(self.play()[0], 0)
        self.assertFalse(list(self.root.iterdir()))

    def test_no_saving_through_symlinks_or_reading_linked_siblings(self):
        other = self.root / 'other'
        other.mkdir()
        try:
            self.path.symlink_to(other / 'private')
        except OSError:
            self.skipTest('此账户不能创建符号链接')
        self.assertNotEqual(self.play()[0], 0)
        self.assertNotEqual(self.play(path=self.root / 'next.jsonl')[0], 0)
        self.assertTrue(self.path.is_symlink())
        self.assertFalse(list(other.iterdir()))
        self.assertEqual(set(self.root.iterdir()), {self.path, other})

    def test_cleanup_error_after_commit_does_not_report_an_unsaved_game(self):
        unlink = Path.unlink
        def fail_lock(path, *args, **kwargs):
            if path.name == '.record-demo.lock':
                raise PermissionError('fixture')
            return unlink(path, *args, **kwargs)
        with patch.object(Path, 'unlink', fail_lock):
            code, text = self.play()
        self.assertNotEqual(code, 0)
        self.assertEqual(len(read_games(self.path)), 1)
        self.assertIn('核对目标', text)


class PublicView(unittest.TestCase):
    def test_stdlib_opponents_respect_wait_replacement_sparse_slots_and_exhausted_items(self):
        arena = demo.TextArena(9, inventory='practice')
        arena.reset([4950, 3711, 3291], [4797, 3056, 3586])
        left, right = arena.step(3, 3)
        for name in ('first', 'random'):
            bot = demo._Opponent(name, 9, 1)
            self.assertEqual(bot(left), 0)
            self.assertIn(bot(right), (5, 6))
        _, right = arena.step(0, 6)
        self.assertEqual(right['mask'][5:10], [False, True, False, False, False])
        left, right = arena.step(10, 11)
        self.assertFalse(left['mask'][10])
        self.assertFalse(right['mask'][11])
        for side, view in enumerate((left, right)):
            a, b = (demo._Opponent('random', 9, side) for _ in range(2))
            samples = [a(view) for _ in range(80)]
            self.assertEqual(samples, [b(view) for _ in range(80)])
            self.assertEqual(set(samples), {i for i, allowed in enumerate(view['mask']) if allowed})

    @unittest.skipUnless(NUMPY, '需要 NumPy')
    def test_heuristics_use_only_single_report_and_choose_legal_medicine_under_control(self):
        arena = demo.TextArena(9, inventory='practice')
        left, right = arena.reset([4950], [4797])
        for name in ('damage', 'balanced'):
            self.assertEqual(demo._Opponent(name, 9, 0)(left), 3)
            self.assertEqual(demo._Opponent(name, 9, 1)(right), 4)
        arena.battle.front(1).status['石化'] = 3
        arena.battle.refresh()
        self.assertEqual(demo._Opponent('balanced', 9, 1)(arena.report(1)), 11)

    @unittest.skipUnless(NUMPY, '需要 NumPy')
    def test_model_receives_single_observation_and_separate_state_including_wait_and_replacement(self):
        import numpy as np
        from pvp.rl.reports import encode_report

        arena = demo.TextArena(9, inventory='practice')
        views = arena.reset([4950, 3711, 3291], [4797, 3056, 3586])
        predictor = Mock()
        bots = [demo._Opponent('model', 9, side, predictor) for side in (0, 1)]
        states = [None, None]
        for actions in ((3, 3), (0, 6), (10, 11)):
            for side in (0, 1):
                slot = actions[side]
                probs = tuple(float(i == slot) for i in range(14))
                new = object()
                predictor.predict.return_value = SimpleNamespace(state=new, probabilities=probs)
                self.assertEqual(bots[side](views[side]), slot)
                row, state = predictor.predict.call_args.args
                np.testing.assert_array_equal(row, encode_report(views[side]))
                self.assertIs(state, states[side])
                states[side] = new
            views = arena.step(*actions)
        self.assertEqual(predictor.predict.call_count, 6)

    @unittest.skipUnless(NUMPY, '需要 NumPy')
    def test_missing_malformed_or_masked_probabilities_abort_without_fallback(self):
        view, _ = demo.TextArena(9, inventory='none').reset([4950], [4797])
        predictor = Mock()
        bot = demo._Opponent('model', 9, 0, predictor)
        for probs in (None, [1.], [0.] * 14, [float('nan')] + [0.] * 13,
                      [0.] * 13 + [1.], [-1., 2.] + [0.] * 12):
            predictor.predict.return_value = SimpleNamespace(state=object(), probabilities=probs)
            with self.subTest(probs=probs), self.assertRaises(ValueError):
                bot(view)
            self.assertIsNone(predictor.predict.call_args.args[1])

    def test_interrupted_move_and_unseen_bench_are_absent_and_switch_slots_stay_sparse(self):
        arena = demo.TextArena(9, inventory='practice')
        left, right = arena.reset([4950, 3711, 3291], [4797, 3056, 3586])
        view = demo.render(left)
        self.assertNotIn('极渊·荡世', view)
        self.assertNotIn('圣甲·盖亚', view)
        self.assertNotIn(str(right['me']['hp']), view)
        self.assertIn('全能恢复药剂', view)
        left, right = arena.step(3, 3)
        self.assertNotIn('极渊·荡世', demo.render(left))
        self.assertIn('等待', demo.render(left))
        self.assertEqual([i for i, x in enumerate(right['mask']) if x], [5, 6])
        left, right = arena.step(0, 6)
        self.assertIn('战之狂热·英卡洛斯', demo.render(left))
        self.assertNotIn('圣甲·盖亚', demo.render(left))
        self.assertFalse(right['mask'][5])
        self.assertIn('圣甲·盖亚', demo.label(right, 6))

    def test_control_does_not_hide_legal_medicine_or_expose_its_remaining_stock(self):
        arena = demo.TextArena(9, inventory='practice')
        arena.reset([4950], [4797])
        arena.battle.front(1).status['石化'] = 3
        arena.battle.refresh()
        right = arena.report(1)
        self.assertIn('石化', demo.render(right))
        self.assertIn('修的神奇药水', demo.label(right, 11))
        left, right = arena.step(10, 11)
        self.assertIn('修的神奇药水', demo.render(left))
        self.assertFalse(right['mask'][11])
        self.assertFalse(left['mask'][10])
        altered = deepcopy(left)
        altered['enemy'].update(inventory={300749: 123}, panel={'hp': 54321},
                                skills=[{'id': 38019}], hp=123)
        self.assertEqual(demo.render(left), demo.render(altered))
