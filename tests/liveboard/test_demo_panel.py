"""Offscreen inputs to the local referee. Never import or save a real user's games."""
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


@unittest.skipUnless(find_spec('PySide6'), 'PySide6 is optional')
class DemoPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(['demo-tests', '-platform', 'offscreen'])

    def setUp(self):
        from tools import record_demo
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.records = self.root / 'records'
        private = patch.object(record_demo, 'DIRECTORY', self.records)
        private.start()
        self.addCleanup(private.stop)
        from liveboard.demo_panel import DemoPanel
        self.panel = DemoPanel()
        self.addCleanup(self.panel.close)
        self.panel.show()
        self.app.processEvents()

    def start_game(self, *, source='', seed=14, side=0, team='帝皇之戎', size=1,
                   split='train', inventory='practice'):
        panel = self.panel
        panel.record.setChecked(bool(source))
        if source:
            panel.source.setText(source)
        panel.seed.setText(str(seed))
        for box, value in ((panel.split, split), (panel.side, side), (panel.inventory, inventory)):
            index = box.findData(value)
            self.assertGreaterEqual(index, 0)
            box.setCurrentIndex(index)
        panel.team_size.setValue(size)
        panel.team.setText(team)
        panel.start.click()
        self.app.processEvents()
        self.assertIsNotNone(panel.session, panel.status.text())
        self.assertEqual(panel.session.recording, bool(source))
        self.assertIsNone(panel.session.outcome)
        self.assertFalse(panel.session.history)
        self.assertFalse(panel.save.isEnabled())

    def play(self, slot):
        panel = self.panel
        before = panel.session.history
        self.assertEqual([panel.board.buttons[i].isEnabled() for i in range(14)],
                         list(panel.session.view['mask']))
        self.assertFalse(panel.submit.isEnabled())
        panel.board.buttons[slot].click()
        self.assertEqual(panel.session.history, before)
        self.assertIsNone(panel.session.outcome)
        self.assertTrue(panel.submit.isEnabled())
        panel.submit.click()
        self.app.processEvents()
        self.assertIsNotNone(panel.session, panel.status.text())
        self.assertEqual(len(panel.session.history), len(before) + 1)

    def visible_text(self):
        from PySide6.QtWidgets import (QAbstractButton, QLabel, QLineEdit, QListWidget,
                                       QPlainTextEdit, QTextEdit, QWidget)
        fields = []
        for widget in self.panel.findChildren(QWidget):
            if not widget.isVisible():
                continue
            fields.extend((widget.accessibleName(), widget.accessibleDescription(),
                           widget.toolTip(), widget.statusTip()))
            if isinstance(widget, (QAbstractButton, QLabel)):
                fields.append(widget.text())
            elif isinstance(widget, QLineEdit):
                fields.append(widget.displayText())
            elif isinstance(widget, QListWidget):
                fields.extend(widget.item(i).text() for i in range(widget.count()))
            elif isinstance(widget, (QPlainTextEdit, QTextEdit)):
                fields.append(widget.toPlainText())
        return '\n'.join(fields)

    def test_practice_requires_submission_and_cannot_be_saved(self):
        panel = self.panel
        self.assertFalse(panel.record.isChecked())
        self.assertFalse(panel.source.isEnabled())
        self.start_game()
        panel.board.buttons[5].click()  # No bench. Invalid clicks may not select a slot.
        self.play(3)
        self.assertTrue(panel.session.outcome)
        self.assertEqual(panel.final_fronts.enemy.hp.text(), '0%')
        self.assertTrue(panel.finish.isVisible())
        self.assertFalse(panel.save.isEnabled())
        panel.save.click()
        panel.finish.click()
        self.assertIsNone(panel.session)
        self.assertFalse(panel.final_fronts.enemy.hp.text())
        self.assertFalse(list(self.root.iterdir()))

    def test_private_opponent_choice_is_absent_even_after_interrupted_move(self):
        # The referee can replay 29107, but the KO prevented its public banner.
        from tools.record_demo import TextArena
        reference = TextArena(14, inventory='practice')
        reference.reset([4950], None, size=1)
        self.start_game(source='private-fixture')
        self.assertEqual(self.panel.session.view['enemy']['uid'], 4797)
        self.assertIn('极渊DS-001', self.visible_text())
        self.assertEqual(self.panel.board.fronts.enemy.hp.text(), '100%')
        for finished in (False, True):
            if finished:
                self.play(3)
                self.assertTrue(self.panel.session.outcome)
                self.assertIn('钺·破夜黎明', self.panel.session.history[0])
            enemy = self.panel.session.view['enemy']
            self.assertFalse(enemy['revealed'])
            for key in ('hp', 'max', 'panel', 'inventory', 'skills', 'resist'):
                self.assertNotIn(key, enemy)
            text = self.visible_text() + '\n'.join(self.panel.session.history)
            for private in ('极渊·凋尸', '29107', 'private-fixture', str(reference.setup['seed']),
                            reference.group_ids[0][0], reference.group_ids[1][0], str(self.root)):
                self.assertNotIn(private, text)

    def test_wait_requires_a_separate_choice_before_revealing_the_replacement(self):
        panel = self.panel
        self.start_game(team='4950,3711,3291', size=3)
        self.play(3)
        self.assertTrue(panel.session.view['replacement'])
        self.assertTrue(panel.session.view['wait'])
        self.assertEqual(list(panel.session.view['mask']), [True] + [False] * 13)
        self.assertFalse(panel.session.view['enemy_bench'])
        for hidden in ('灭战神决·盖亚', '圣光灵神', '极渊·凋尸'):
            self.assertNotIn(hidden, self.visible_text())
        self.play(0)
        self.assertIn('等待', panel.session.history[1])
        self.assertEqual(panel.session.view['enemy']['uid'], 4766)
        self.assertNotIn('圣光灵神', self.visible_text())
        self.play(10)
        self.assertIn('全能恢复药剂', panel.session.history[2])
        self.assertFalse(panel.board.buttons[10].isEnabled())
        self.play(5)
        self.assertEqual(panel.session.view['me']['uid'], 3711)
        self.assertFalse(list(self.root.iterdir()))

    def test_player_selects_replacement_without_automatic_bench_choice(self):
        self.start_game(seed=9, team='4797,3711,3291', size=3, inventory='none')
        self.play(1)
        view = self.panel.session.view
        self.assertTrue(view['replacement'])
        self.assertEqual([i for i, legal in enumerate(view['mask']) if legal], [5, 6])
        self.play(6)
        self.assertEqual(self.panel.session.view['me']['uid'], 3291)
        self.assertIn('补位', self.panel.session.history[1])

    def test_controlled_player_can_select_a_legal_cure_and_sees_depleted_inventory(self):
        from tools.record_demo import TextArena
        reset = TextArena.reset

        def controlled(arena, *args, **kwargs):
            reset(arena, *args, **kwargs)
            arena.battle.front(0).status['石化'] = 3
            arena.battle.refresh()
            return arena.views()

        with patch.object(TextArena, 'reset', controlled):
            self.start_game()
        board = self.panel.board
        self.assertIn('石化', board.fronts.me.status.text())
        self.assertIn('解除异常状态', board.buttons[11].toolTip())
        self.play(11)
        self.assertNotIn('石化', board.fronts.me.status.text())
        self.assertFalse(board.buttons[11].isEnabled())
        self.assertIn('×0', board.buttons[11].text())
        self.assertFalse(list(self.root.iterdir()))

    def test_cancel_midgame_and_close_after_review_discard_unpublished_games(self):
        panel = self.panel
        self.start_game(source='cancel-test', team='4950,3711,3291', size=3)
        self.play(3)
        panel.cancel.click()
        self.assertIsNone(panel.session)
        self.assertFalse(list(self.root.iterdir()))
        self.start_game(source='cancel-test')
        self.play(3)
        panel.confirmed.setChecked(True)
        self.assertTrue(panel.save.isEnabled())
        panel.close()
        self.app.processEvents()
        self.assertIsNone(panel.session)
        self.assertFalse(list(self.root.iterdir()))

    def save_confirmed(self):
        panel = self.panel
        self.assertTrue(panel.session.outcome)
        self.assertFalse(panel.confirmed.isChecked())
        self.assertFalse(panel.save.isEnabled())
        before = set(self.records.glob('*.jsonl'))
        panel.save.click()
        panel.confirmed.setChecked(True)
        self.assertTrue(panel.save.isEnabled())
        self.assertEqual(set(self.records.glob('*.jsonl')), before)
        panel.save.click()
        self.app.processEvents()
        self.assertIsNone(panel.session, panel.status.text())
        self.assertTrue(panel.status.text())
        self.assertNotIn(str(self.root), panel.status.text())
        saved, = set(self.records.glob('*.jsonl')) - before
        return saved

    def test_reviewed_games_roundtrip_with_real_split_fingerprint_and_human_side(self):
        from pvp.rl.artifacts import fingerprint
        from pvp.rl.demonstrations import read_games
        from tools.merge_demos import merge
        for split, side in (('train', 0), ('validation', 1), ('test', 1)):
            self.start_game(source='fixture-' + split, split=split, side=side)
            for _ in range(128):
                if self.panel.session.outcome:
                    break
                mask = self.panel.session.view['mask']
                self.play(3 if mask[3] else mask.index(True))
            expected_steps = len(self.panel.session.history)
            path = self.save_confirmed()
            row = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(row['fingerprint'], fingerprint())
            self.assertIs(row['confirmed'], True)
            self.assertEqual(row['source_id'], 'fixture-' + split)
            self.assertEqual(row['pool'], 'standard')
            game, = read_games(path)
            self.assertEqual((game.split, game.sides), (split, (side,)))
            self.assertEqual(len(game.steps), expected_steps)
            self.assertTrue(all(game.group_ids))
            self.assertEqual(game.episodes[0].actions[0], 3)
            self.assertEqual(game.setup['inventory'][side]['300701'], 1)
            if side == 0:
                self.assertEqual(game.steps[0]['right'], 29107)
        corpus = self.root / 'joint.jsonl'
        result = merge([self.records], corpus)
        self.assertEqual(result['groups'], dict(train=1, validation=1, test=1))
        self.assertEqual(len(read_games(corpus)), 3)

    def test_duplicate_publication_never_overwrites_an_accepted_game(self):
        panel = self.panel
        self.start_game(source='first-source')
        self.play(3)
        path = self.save_confirmed()
        original = path.read_bytes()
        self.start_game(source='other-source')
        self.play(3)
        panel.confirmed.setChecked(True)
        self.assertTrue(panel.save.isEnabled())
        panel.save.click()
        self.app.processEvents()
        self.assertTrue(panel.status.text())
        self.assertNotIn('other-source', panel.status.text())
        self.assertNotIn(str(path), panel.status.text())
        self.assertEqual(list(self.records.iterdir()), [path])
        self.assertEqual(path.read_bytes(), original)

    def test_click_lineup_preserves_order_and_rebuilds_each_group_without_gaps(self):
        from pvp.session import lineup
        from tools.record_demo import TextArena
        p = self.panel
        for split in ('train', 'test', 'validation', 'train'):
            p.split.setCurrentIndex(p.split.findData(split))
            self.app.processEvents()
            enabled = [uid for uid, control in p.members.items() if control.isVisible()]
            self.assertEqual(enabled, list(TextArena(split=split).pool))
            self.assertEqual(len({p.members[i].y() for i in enabled}), (len(enabled) + 2) // 3)
        for uid in (4950, 3711, 3291):
            p.members[uid].click()
        self.assertEqual(lineup(p.team.text()), [4950, 3711, 3291])
        self.assertFalse(p.members[4797].isEnabled())
        p.members[4950].click()
        self.assertFalse(p.start.isEnabled())
        self.assertTrue(p.members[4797].isEnabled())
        p.members[4797].click()
        p.start.click()
        self.assertEqual(p.session.view['me']['uid'], 3711)
        self.assertEqual([u['uid'] for u in p.session.view['bench']], [3291, 4797])

    def test_settings_reject_bad_seed_incomplete_or_wrong_group_and_nonanonymous_sources(self):
        p = self.panel
        self.assertTrue(p.start.isEnabled())
        p.split.setCurrentIndex(p.split.findData('validation'))
        for text in ('3711,4950,3291', '4950,4950,4950', '4950', '，，', 'unknown'):
            p.team.setText(text)
            self.assertFalse(p.start.isEnabled(), text)
        p.reset_team.click()
        p.record.setChecked(True)
        for source in ('', 'a@b.net', '不能使用姓名', 'x' * 81):
            p.source.setText(source)
            self.assertFalse(p.start.isEnabled())
        p.source.setText('ok_123')
        for seed in ('-1', '1.5', str(2**63), '1' * 512):
            p.seed.setText(seed)
            self.assertFalse(p.start.isEnabled())
        p.seed.setText(str(2**63 - 1))
        self.assertTrue(p.start.isEnabled())
        self.assertFalse(list(self.root.iterdir()))

    def test_cancel_clears_unsubmitted_choice_and_redacted_fields_even_from_undo(self):
        p = self.panel
        self.start_game(source='private-A')
        for field in (p.seed, p.source, p.team):
            field.undo()
            self.assertFalse(field.text())
        self.assertFalse(any(b.isChecked() for b in p.members.values()))
        p.board.buttons[3].click()
        self.assertTrue(p.board.buttons[3].isChecked())
        self.assertIn('威力 160', p.status.text())
        p.board.buttons[11].click()
        self.assertTrue(p.board.buttons[11].isChecked())
        self.assertFalse(p.board.buttons[3].isChecked())
        self.assertFalse(p.session.history)
        p.cancel.click()
        self.assertFalse(p.submit.isEnabled())
        self.assertFalse(p.record.isChecked())
        self.assertFalse(p.history.toPlainText())
        for control in p.board.buttons:
            self.assertFalse(control.text() or control.toolTip() or control.isChecked())
        self.start_game()
        self.assertFalse(p.submit.isEnabled())
        self.assertFalse(p.session.history)
        self.assertFalse(list(self.root.iterdir()))

    def test_regular_wait_is_not_reported_as_a_replacement(self):
        from unittest.mock import PropertyMock
        from liveboard.demo_panel_session import DemoSession
        self.start_game()
        p = self.panel
        only_wait = dict(p.session.view, mask=[True] + [False]*13, wait=True, replacement=False)
        with patch.object(DemoSession, 'view', new_callable=PropertyMock, return_value=only_wait):
            p._refresh()
            self.assertIn('等待', p.status.text())
            self.assertNotIn('补位', p.status.text() + p.phase.text())
            self.assertFalse(p.submit.isEnabled())

    def test_closing_a_reusable_parent_discards_pending_review_and_consent(self):
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        host = QWidget()
        self.addCleanup(host.close)
        p = self.panel
        QVBoxLayout(host).addWidget(p)
        self.addCleanup(p.setParent, None)
        host.show()
        self.start_game(source='private-B')
        self.play(3)
        p.confirmed.setChecked(True)
        self.assertTrue(p.save.isEnabled())
        host.close()
        host.show()
        self.app.processEvents()
        self.assertIsNone(p.session)
        self.assertFalse(p.history.toPlainText())
        self.assertFalse(p.confirmed.isChecked() or p.save.isEnabled())
        self.assertFalse(list(self.root.iterdir()))

    def test_hiding_a_tab_keeps_play_but_closing_its_host_drops_even_a_hidden_choice(self):
        from PySide6.QtWidgets import QTabWidget, QWidget
        tabs = QTabWidget()
        self.addCleanup(tabs.close)
        p = self.panel
        tabs.addTab(p, '练习')
        self.addCleanup(p.setParent, None)
        tabs.addTab(QWidget(), '其他')
        tabs.show()
        self.start_game()
        p.board.buttons[3].click()
        self.assertTrue(p.submit.isEnabled())
        tabs.setCurrentIndex(1)
        self.app.processEvents()
        self.assertIsNotNone(p.session)
        tabs.close()
        tabs.show()
        tabs.setCurrentIndex(0)
        self.app.processEvents()
        self.assertIsNone(p.session)
        self.assertFalse(p.submit.isEnabled())
        self.assertNotIn('钺·破夜黎明', self.visible_text())

    def test_module_entry_can_practice_without_numpy_and_torch(self):
        program = """
import runpy, sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

sys.modules.update(torch=None, numpy=None)
app = QApplication(['entry-check', '-platform', 'offscreen'])
started = []
def check():
    panel, = [w for w in app.topLevelWidgets() if w.isVisible()]
    panel.start.click()
    started.append(panel.session is not None and not panel.session.recording)
    panel.close()
QTimer.singleShot(0, check)
QTimer.singleShot(5000, app.quit)
try:
    runpy.run_module('liveboard.demo_panel', run_name='__main__')
except SystemExit as result:
    assert result.code == 0
assert started == [True]
"""
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', program],
                                cwd=Path(__file__).resolve().parents[2], timeout=30,
                                encoding='utf8', capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
