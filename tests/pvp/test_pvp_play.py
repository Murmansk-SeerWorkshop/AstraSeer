"""Public offline interface and reproducibility. Never contact a running game."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pvp import Battle


class ManualActions(TestCase):
    def test_listing_leaves_state_entropy_and_previous_log_untouched(self):
        b = Battle([4950, 4766], [3432, 4946], seed=4)
        before = b.snapshot(), b.rng.getstate(), b.log[:]
        original = list(b.actions(0))
        self.assertIn('switch:1', original)
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))
        b.rng.random()
        self.assertEqual(original, list(b.actions(0)))

    def test_no_disabled_skill_or_blocked_switch(self):
        b = Battle([4950, 4766], [3432, 4946])
        u = b.front(0)
        u.pp.update(dict.fromkeys(u.pp, 0))
        u.give('禁换', 1)
        self.assertEqual(list(b.actions(0)), [38568])

    def test_default_prompts_both_sides_in_engine_order(self):
        from pvp.cli import main
        with patch('builtins.input', side_effect=['', '1']) as ask, redirect_stdout(io.StringIO()) as out:
            main(['--limit', '1'])
        self.assertEqual(ask.call_count, 2)
        self.assertIn('请手动选择双方动作', out.getvalue())
        self.assertNotIn('★', out.getvalue())


class PeakMode(TestCase):
    def test_limits_are_per_side_and_count_mixed_slots_once(self):
        from pvp.session import Match
        left = [dict(uid=4000), 3311, 4903, 3432, 4766, 4950]
        right = [4186, 4800, 4903, 3432, 4766, 4950]
        match = Match(left, right, experimental=True, peak_mode=True)
        free = Match(left, right, experimental=True)
        self.assertIs(match.setup['peak_mode'], True)
        self.assertNotIn('peak_mode', free.setup)
        for m in (match, free):
            m.play('switch:1', 'switch:1', switch_first=0)
        self.assertEqual(match.opening_trace, free.opening_trace)
        self.assertEqual(match.steps, free.steps)
        self.assertEqual(match.battle.rng.getstate(), free.battle.rng.getstate())

    def test_reject_excess_before_opening_and_explain_each_side(self):
        with patch.object(Battle, 'trigger', side_effect=AssertionError('opening ran')):
            with self.assertRaises(ValueError) as err:
                Battle([dict(uid=4000), 3311, 4930], [4903, 3432, 4766, 3056],
                       experimental=True, peak_mode=True)
        for label in ('我方', '限 2', '薇尔诗', '圣光灵神', '对方', '限 3', '圣甲·盖亚'):
            self.assertIn(label, str(err.exception))
        for team in ([4186, 4800, 4000], [3311, 4930, 3516]):
            with self.subTest(team=team), self.assertRaisesRegex(ValueError, '对方.*限 2'):
                Battle([4950], team, experimental=True, peak_mode=True)
        with self.assertRaisesRegex(ValueError, '我方.*限 3'):
            Battle([4903, 3432, 4766, 3056], [4950], peak_mode=True)

    def test_mode_is_explicit_and_does_not_restrict_existing_saves(self):
        from pvp.session import Match
        for bad in (None, 0, 1, 'false'):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, '巅峰模式'):
                Match(peak_mode=bad)
        for entry in (Match, Battle):
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, 'peak_mode'):
                entry([dict(uid=4950, peak_mode=True)], [4946])
        with patch('pvp.draft.rules._TABLE', Path('nonexistent-season.json')):
            with self.assertRaisesRegex(ValueError, '赛季快照'):
                Match(peak_mode=True)
            for version in (1, 13, 14):
                m = Match([4186, 4800, 4000], [4950], experimental=True, rules_version=version)
                m.play('switch:1', 38566)
                with TemporaryDirectory() as folder:
                    path = Path(folder) / 'free.json'
                    m.save(path)
                    saved = json.loads(path.read_text('utf8'))
                self.assertNotIn('peak_mode', saved['setup'])
                if version == 1:
                    del saved['setup']['rules_version']
                self.assertEqual(Match.replay(saved, experimental=True).steps, m.steps)


class Play(TestCase):
    def run_cli(self, *argv):
        from pvp.cli import main
        with redirect_stdout(io.StringIO()) as out:
            main(list(argv))
        return out.getvalue()

    def test_references_via_cli(self):
        self.assertIn('局部',self.run_cli('--audit'))
        self.assertIn('钺·破夜黎明',self.run_cli('--examples','帝皇之戎'))
        self.assertIn('无为觉者',self.run_cli('--examples','4661'))

    def test_peak_mode_cli_rejects_overflow_and_records_the_choice(self):
        from pvp.session import Match
        args = ('--peak-mode', '--auto', '--limit', '1', '--right', '4950')
        with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as rejected:
            self.run_cli(*args, '--left', '4000,3311,4800')
        self.assertEqual(rejected.exception.code, 2)
        self.assertIn('限 2', err.getvalue())
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'peak.json'
            self.run_cli(*args, '--left', '4000,3311', '--save', str(path))
            saved = json.loads(path.read_text('utf8'))
            self.assertIs(saved['setup']['peak_mode'], True)
            replay = Match.replay(saved, experimental=True)
            self.assertIs(replay.battle.peak_mode, True)
            self.assertEqual(replay.setup, saved['setup'])
            self.assertIn('校验通过', self.run_cli('--experimental', '--replay', str(path)))
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                self.run_cli('--experimental', '--replay', str(path), '--peak-mode')
            self.assertIn('回放按原对战', err.getvalue())

    def test_catalog_roster_and_moves_provide_ids_and_custom_names(self):
        self.assertIn('4950', self.run_cli('--list'))
        moves = self.run_cli('--skills', '帝皇之戎')
        self.assertIn('38568', moves)
        self.assertIn('御·幻羽神涤', moves)
        self.assertIn('38553', self.run_cli('--skills', '3432'))

    def test_auto_replay_validates_full_trace_and_refuses_overwrite(self):
        from pvp.session import Match
        with TemporaryDirectory() as folder:
            path = Path(folder)/'模拟.json'
            report = self.run_cli('--auto','--left','帝皇之戎,4766','--right','3432，4946',
                                  '--seed','789','--limit','3','--save',str(path))
            self.assertIn('帝皇之戎', report)
            self.assertIn('校验通过', self.run_cli('--replay',str(path)))
            data = json.loads(path.read_text('utf8'))
            self.assertTrue(data['steps'])
            self.assertEqual(data['setup']['left'], [4950, 4766])
            game = Match.replay(data)
            self.assertTrue(game.battle.done)
            with self.assertRaises(FileExistsError):
                game.save(path)
            data['steps'][0]['events'].append('并未发生')
            with self.assertRaisesRegex(ValueError, '第 1 回合'):
                Match.replay(data)

    def test_load_custom_setup_use_hotseat_and_exit(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'指定配招.json'
            path.write_text(json.dumps(dict(left=[{'uid':4950,'moves':[38569,38566,29466,38567]}],
                                            right=[4766], seed=4, limit=2)), encoding='utf8')
            with patch('builtins.input', side_effect=['1','1','q']):
                s = self.run_cli('--setup', str(path), '--both')
            self.assertIn('卫·极光圣芒', s)
            self.assertIn('战·破元归衍', s)
            self.assertIn('第 2 回合', s)

    def test_optional_lead_replacement_and_compact_display(self):
        from pvp.session import Match, summary, describe
        m = Match(left=[4950, 4766], right=[4946], limit=2)
        self.assertIn('副位', summary(m.battle.front(0)))
        self.assertIn('御·幻羽神涤', describe(m.battle, 0, 38566))
        self.assertIn('盖亚', describe(m.battle, 0, 'switch:1'))
        self.assertIn('PP', describe(m.battle, 0, 38568))
        self.assertIn('跳过', describe(m.battle, 0, 'wait'))
