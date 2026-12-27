"""Offline import boundaries for exported HUD rows and one-sided reports."""
import json
from pathlib import Path
import tempfile
import unittest

from liveboard.odds_input import InputError, load_rows, text_rows
from liveboard.reader import read_banner
from liveboard.session import Session
from tests.liveboard.test_battle_report import screen


def lines(*rows):
    return ''.join(json.dumps(r, ensure_ascii=False, allow_nan=False) + '\n' for r in rows)


class OddsPanelInput(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)

    def load(self, data, suffix='.jsonl'):
        path = self.directory / ('私有路径' + suffix)
        path.write_bytes(data if isinstance(data, bytes) else data.encode('utf8'))
        return load_rows(path)

    def test_session_export_same_turn_popups_correction_and_repeated_timestamp(self):
        session = Session()
        frame = screen()
        frame.update(banners=[read_banner('enemy', ['静默'], '天奔流·东辉')],
                     popups=[dict(side='me', kind='red', amount=204)] * 2,
                     heals=[dict(side='enemy', amount=25)])
        self.assertEqual(session.push(frame, (object(), object()), 'image'), 'added')
        second = screen()
        second['me']['hp'] = 600
        self.assertEqual(session.push(second, (None, None), 'image'), 'added')
        self.assertTrue(session.mark_state('enemy', 'immune'))
        session.last['at'] = session.rows[0]['at']
        # desktop.export prints the unmodified rows as UTF-8 JSONL.
        mode, rows = self.load('\ufeff\r\n' + lines(*session.rows))
        self.assertEqual((mode, rows), ('hud', session.rows))
        self.assertEqual(len(rows[0]['damage_events']), 2)
        self.assertEqual(rows[0]['skill_events'][0]['name'], '静默')
        self.assertEqual(rows[1]['enemy']['condition'], 'immune')

    def test_web_and_partial_rows_preserve_order_without_deduplication(self):
        web = dict(screen(), schema='battle-screen-v1', source='video', media_time=2.5,
                   events=[dict(side='neutral', text='首次记录', value='')])
        another = dict(web, events=[], media_time=3.5)
        self.assertEqual(self.load(lines(web, another, another)), ('hud', [web, another, another]))
        row = dict(turn=4, enemy=dict(pct=70))
        self.assertEqual(self.load(lines(row)), ('hud', [row]))

    def test_single_side_report_view_with_switch_and_json_list(self):
        # Build genuine report_view dictionaries without NumPy or a training run.
        from pvp.rl.actions import commands
        from pvp.rl.env import _ObservedBattle
        from pvp.rl.observation import report_view

        battle = _ObservedBattle(left=[4950, 3311], right=[4422], seed=7)
        first = report_view(battle, 0, commands(battle, 0))
        battle.switch(0, 1)
        battle.refresh()
        second = report_view(battle, 0, commands(battle, 0))
        payload = json.dumps([first, second], ensure_ascii=False, indent=2)
        expected = json.loads(payload)
        self.assertEqual(self.load(payload, '.json'), ('report', expected))
        self.assertEqual(self.load(lines(first, second)), ('report', expected))
        self.assertEqual(self.load(json.dumps(first, indent=2), '.json'), ('report', expected[:1]))
        opposite = report_view(battle, 1, commands(battle, 1))
        with self.assertRaises(ValueError):
            self.load(lines(first, opposite))

    def test_single_report_rejects_hidden_fields_results_and_invalid_ids(self):
        report = dict(turn=4, me=dict(uid=4950, hp=857, max=957), enemy=dict(uid=4422, pct=100.))
        self.assertEqual(self.load(lines(report)), ('report', [report]))
        for change in (dict(winner=1), dict(enemy=dict(uid=4422, hp=800)),
                       dict(enemy_bench=[dict(uid=3311, panel={})]),
                       dict(enemy=dict(uid=4422, pct=110)), dict(me=dict(uid=4950, hp=850, max=100)),
                       dict(me=dict(uid=True)), dict(enemy=dict(name='未确认')),
                       dict(turn=51), dict(turn=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.load(lines({**report, **change}))
        with self.assertRaises(ValueError):
            self.load(lines(screen(), report))

    def test_detects_match_boundaries_and_time_reversal(self):
        for first, second in (
                ({}, dict(turn=3)),
                (dict(game_id='一'), dict(game_id='二')),
                ({}, dict(summary='首次记录 · 我方释放技能')),
                ({}, dict(events=[dict(side='neutral', text='首次记录')])),
                (dict(source='video', media_time=10), dict(source='video', media_time=9)),
                (dict(at='2026-12-27T08:00:05Z'), dict(at='2026-12-27T08:00:04+00:00'))):
            with self.subTest(second=second), self.assertRaises(ValueError):
                self.load(lines({**screen(), **first}, {**screen(), **second}))

    def test_text_only_strips_blanks_and_preserves_duplicates(self):
        sample = '第4回合 我方帝皇之戎 857/957 对方天奔流·东辉 100.0%'
        raw = '\ufeff  ' + sample + '\r\n\t\n' + sample + '  \n'
        self.assertEqual(text_rows(raw), [sample, sample])
        self.assertEqual(text_rows(' \n\t'), [])
        self.assertEqual(self.load(raw, '.txt'), ('text', [sample, sample]))

    def test_paste_rejects_new_game_but_preserves_unlabelled_lines(self):
        previous = '第４回合 我方使用修'
        for boundary in ('\n第 1 回合', '\r回合：1', '；【1回合】', ' 第１回合'):
            with self.subTest(boundary=boundary), self.assertRaisesRegex(InputError, '分局导入'):
                text_rows(previous + boundary + ' 对方受控')
        self.assertEqual(text_rows(previous + '\n我方免控2回合'), [previous, '我方免控2回合'])

    def test_invalid_input_is_atomic_and_messages_are_private(self):
        for bad in ('\n', '[]', 'null', '{}', '{"turn": true}', '{"turn": 1, "me": []}',
                    '{"turn":1,"turn":2,"enemy":{"pct":10}}',
                    '{"turn":1,"enemy":{"pct":NaN}}', '{"turn":1,"enemy":{"pct":1e309}}',
                    lines(screen()) + '\n{"私密内容":\n', b'\xff', '[' * 2000 + ']' * 2000):
            with self.subTest(size=len(bad)), self.assertRaises(InputError) as err:
                self.load(bad)
            self.assertNotIn('私密内容', str(err.exception))
            self.assertNotIn('私有路径', str(err.exception))
        with self.assertRaises(ValueError) as err:
            load_rows(self.directory / '私有路径')
        self.assertNotIn('私有路径', str(err.exception))
        with self.assertRaisesRegex(ValueError, '第 3 行'):
            self.load(lines(screen()) + '\nnot-json\n')

    def test_limits_and_empty_files(self):
        for data, suffix in ((' ' * (4 * 1024 * 1024 + 1), '.jsonl'),
                             ('x\n' * 4097, '.txt'), ('  \n', '.txt'),
                             ('x\x00y', '.txt'), ('[]', '.json')):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                self.load(data, suffix)


if __name__ == '__main__':
    unittest.main()
