"""In-memory practice and isolated, synthetic confirmation fixtures for the desktop."""
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from liveboard.demo_panel_session import DemoError, DemoSession
from pvp.rl.demonstrations import read_games
from tools import record_demo as cli


class DemoSessions(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.records = self.root / 'records'
        stub = patch.object(cli, 'DIRECTORY', self.records)
        stub.start()
        self.addCleanup(stub.stop)

    @staticmethod
    def start(**kwargs):
        options = dict(split='train', team=[4950], side=0, seed=14, size=1,
                       inventory='practice')
        return DemoSession(**{**options, **kwargs})

    def test_decisions_locked_once_before_exposure_and_bad_inputs_never_advance(self):
        actor = Mock(return_value=0)
        with patch.object(cli, '_opponents', return_value={1: actor}):
            game = self.start()
        self.assertEqual(actor.call_count, 1)
        report, = actor.call_args.args
        self.assertEqual(report['me']['uid'], 4797)
        self.assertNotIn('skills', report['enemy'])
        original = game.view
        for slot in (True, False, 3.0, -1, 14, 5, None):
            with self.subTest(slot=slot), self.assertRaises(DemoError):
                game.play(slot)
        self.assertEqual(game.view, original)
        self.assertEqual(game.history, ())
        self.assertEqual(actor.call_count, 1)
        game.play(10)
        self.assertEqual(actor.call_count, 2)
        self.assertIn('全能恢复药剂', game.history[0])
        self.assertIn('极渊·堕煞', game.history[0])
        with self.assertRaises(DemoError):
            game.play(10)
        self.assertEqual(actor.call_count, 2)

    def test_visibility_context_and_practice_cannot_be_retrofitted(self):
        team = [4950]
        game = self.start(team=team, opponent='random')
        team[0] = 4797
        self.assertFalse(game.recording)
        self.assertIsNone(game.outcome)
        self.assertEqual(game.split, 'train')
        view = game.view
        view['me']['skills'].clear()
        view['enemy']['revealed'].append(38018)
        view['mask'][3] = False
        self.assertTrue(game.view['mask'][3])
        self.assertEqual(game.view['enemy']['revealed'], [])
        self.assertEqual(len(game.view['me']['skills']), 5)
        for key in ('side', 'source', 'opponent', 'team', 'recording', 'split',
                    'history', 'view', 'outcome'):
            with self.subTest(key=key), self.assertRaises(AttributeError):
                setattr(game, key, 'replaced')
        game.play(3)
        self.assertEqual(game.outcome, '我方胜')
        self.assertEqual(game.view['enemy']['revealed'], [])
        self.assertIsInstance(game.history, tuple)
        self.assertIn('钺·破夜黎明', game.history[0])
        self.assertNotIn('极渊·', game.history[0])
        with self.assertRaises(DemoError):
            game.save(confirmed=True)
        with self.assertRaises(DemoError):
            game.play(3)
        self.assertFalse(self.records.exists())

    def test_optional_baselines_require_only_numpy_and_never_fall_back(self):
        for name in ('damage', 'balanced'):
            with self.subTest(name=name):
                if find_spec('numpy') is None:
                    with self.assertRaisesRegex(DemoError, 'NumPy'):
                        self.start(opponent=name)
                else:
                    game = self.start(opponent=name)
                    game.play(3)
                    self.assertEqual(game.outcome, '我方胜')
                    self.assertNotIn('极渊·渎神', game.history[0])
        self.assertFalse(self.records.exists())

    def test_announced_medicine_is_public_but_inventory_is_private(self):
        with patch.object(cli, '_opponents', return_value={1: Mock(return_value=11)}):
            game = self.start()
        game.play(3)
        self.assertIn('修的神奇药水', game.history[0])
        self.assertNotIn('剩余', game.history[0])
        self.assertNotIn('inventory', game.view['enemy'])
        self.assertEqual(game.view['foe_last_item'], 300749)

    def test_public_switch_and_wait_count_as_decisions_without_revealing_back_line(self):
        game = self.start(size=3, seed=1, team=[4950, 3711, 3291])
        self.assertEqual(game.view['enemy_bench'], [])
        game.play(3)
        self.assertTrue(game.view['replacement'])
        self.assertTrue(game.view['wait'])
        self.assertEqual(game.view['mask'], [True] + [False] * 13)
        game.play(0)
        self.assertIn('等待', game.history[1])
        self.assertIn('补位', game.history[1])
        self.assertIn('帝皇之戎', game.history[1])
        self.assertEqual([u['uid'] for u in game.view['enemy_bench']], [3291])
        game.play(10)
        self.assertIn('全能恢复药剂', game.history[2])
        self.assertFalse(game.view['mask'][10])

    def test_replacement_keeps_human_in_control(self):
        game = self.start(size=3, seed=0, team=[4797, 3056, 3711])
        for _ in range(5):
            game.play(1)
        self.assertTrue(game.view['replacement'])
        self.assertEqual([i for i, valid in enumerate(game.view['mask']) if valid], [5, 6])
        game.play(6)
        self.assertIn('补位', game.history[-1])
        self.assertIn('圣光莫妮卡', game.history[-1])

    def test_single_human_publication_is_reviewed_and_roundtrips_cli_audit(self):
        game = self.start(side=1, source='fixture_1')
        self.assertTrue(game.recording)
        with self.assertRaises(DemoError):
            game.save(confirmed=True)
        game.play(3)
        self.assertEqual(game.outcome, '我方胜')
        for bad in (None, 1, 'yes', False):
            with self.subTest(confirmation=bad), self.assertRaises(DemoError):
                game.save(confirmed=bad)
        self.assertFalse(self.records.exists())
        path = game.save(confirmed=True)
        self.assertEqual(path.parent, self.records)
        row = json.loads(path.read_text(encoding='utf8'))
        self.assertEqual(row['fingerprint'], cli.fingerprint())
        record, = read_games(path)
        self.assertEqual((record.sides, record.winner), ((1,), 1))
        self.assertEqual(record.episodes[0].actions, (3,))
        self.assertEqual(record.steps, (dict(turn=1, decision='出招', left=38018, right=38567),))
        self.assertNotIn('极渊·堕煞', game.history[0])
        self.assertEqual(game.view['enemy']['pct'], 0.)
        with patch.object(cli, '_publish') as publish, self.assertRaises(DemoError):
            game.save(confirmed=True)
        publish.assert_not_called()

    def test_cancel_discards_unfinished_or_unpublished_game(self):
        for finished in (False, True):
            game = self.start(source='fixture')
            if finished:
                game.play(3)
            game.cancel()
            game.cancel()
            self.assertEqual(game.history, ())
            self.assertFalse(game.recording)
            with self.assertRaises(DemoError):
                _ = game.view
            with self.assertRaises(DemoError):
                game.play(3)
            with self.assertRaises(DemoError):
                game.save(confirmed=True)
        self.assertFalse(self.records.exists())

    def test_reject_invalid_settings_or_weight_loading_before_decisions(self):
        with patch.object(cli, '_opponents') as create:
            for options in (dict(side=True), dict(side=2), dict(size=0), dict(size=True),
                            dict(team=[4950, 4797]), dict(team=[4950, 4950], size=2),
                            dict(team=[2724]), dict(team=[True]), dict(seed=-1), dict(split='all'),
                            dict(opponent='private.pt'), dict(opponent='model'), dict(source=''),
                            dict(source='非法'), dict(source='private/path'), dict(source='a' * 81)):
                with self.subTest(options=options), self.assertRaises(DemoError):
                    self.start(**options)
            create.assert_not_called()
        self.assertFalse(self.records.exists())

    def test_preflight_conflicts_and_joint_audit_fail_without_exposing_private_data(self):
        left = self.start(source='synthetic')
        right = self.start(source='synthetic', split='validation', seed=7)
        for game in (left, right):
            game.play(3)
        path = left.save(confirmed=True)
        before = path.read_bytes()
        with self.assertRaises(DemoError):
            right.save(confirmed=True)
        with self.assertRaises(DemoError):
            self.start(source='synthetic', split='validation', seed=7)
        self.assertEqual(list(self.records.iterdir()), [path])
        self.assertEqual(path.read_bytes(), before)

    def test_save_cannot_change_destination_or_update_the_opening_fingerprint(self):
        game = self.start(source='fixture')
        game.play(3)
        with patch.object(cli, 'DIRECTORY', self.root / 'elsewhere'), self.assertRaises(DemoError):
            game.save(confirmed=True)
        with patch('pvp.rl.demonstrations.fingerprint', return_value='changed'), self.assertRaises(DemoError):
            game.save(confirmed=True)
        self.assertFalse(list(self.root.iterdir()))

    def test_internal_failures_never_relay_raw_diagnostics_or_publish_corrupt_steps(self):
        secret = 'private/path/secret.pt 4797 hidden command'
        for name in ('_opponents', '_preflight'):
            with patch.object(cli, name, side_effect=RuntimeError(secret)), self.assertRaises(DemoError) as error:
                self.start(source='fixture')
            self.assertNotIn(secret, str(error.exception))
        actor = Mock(side_effect=[0, RuntimeError(secret)])
        with patch.object(cli, '_opponents', return_value={1: actor}):
            game = self.start(source='fixture')
        with self.assertRaises(DemoError) as error:
            game.play(10)
        self.assertNotIn(secret, str(error.exception))
        with self.assertRaises(DemoError):
            game.save(confirmed=True)
        game = self.start(source='fixture')
        game.play(3)
        with patch.object(cli, '_publish', side_effect=OSError(secret)), self.assertRaises(DemoError) as error:
            game.save(confirmed=True)
        self.assertNotIn(secret, str(error.exception))
        self.assertFalse(self.records.exists())

    def test_cleanup_failure_after_atomic_publication_warns_to_check_the_record(self):
        game = self.start(source='fixture')
        game.play(3)
        unlink = Path.unlink

        def fail_lock(path, *args, **kwargs):
            if path.name == '.record-demo.lock':
                raise PermissionError('private details')
            return unlink(path, *args, **kwargs)

        with patch.object(Path, 'unlink', fail_lock), self.assertRaises(DemoError) as error:
            game.save(confirmed=True)
        self.assertIn('可能已', str(error.exception))
        self.assertNotIn('private', str(error.exception))
        path, = self.records.glob('*.jsonl')
        self.assertEqual(len(read_games(path)), 1)
