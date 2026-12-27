"""Local, synthetic Qt integration tests. No screen, player file or training."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch


def reading(turn, hp=857):
    return dict(turn=turn, me=dict(name='帝皇之戎', hp=hp, max=957),
                enemy=dict(name='天奔流·东辉', pct=80.5))


class TestBackend:
    """Only the worker receives this double. Never loaded by the application."""

    __test__ = False

    def __init__(self):
        self.loads, self.sessions, self.calls = [], [], []
        self.started = threading.Event()
        self.gate = threading.Event()
        self.gate.set()

    def field_reports(self):
        return [reading(i) for i in range(1, 9)]

    def load_predictor(self, path, *, calibration=None, view='bars'):
        self.loads.append((path, calibration, view))
        if path == 'broken.pt':
            raise OSError('private filename')
        return path, calibration, view

    def Timeline(self, predictor=None):
        self.sessions.append(predictor)
        backend = self

        class Timeline:
            def sync(self, rows, *, mode):
                backend.calls.append((mode, deepcopy(rows)))
                backend.started.set()
                if not backend.gate.wait(3):
                    raise RuntimeError('timeout')
                if mode == 'text':
                    rows = [reading(int(row[1])) for row in rows]
                return [decision(row, predictor) for row in rows]

        return Timeline()


def decision(row, predictor):
    if row.get('broken'):
        raise ValueError('private input')
    me, enemy = row['me'], row['enemy']
    # Include out-of-order options to exercise ranking. Their top three
    # probabilities must not be re-normalised or treated as win rates.
    choices = [dict(label=name, slot=i, probability=p) for i, name, p in [
        (4, '宇·列卿如阳', .53), (11, '道具 · 修的神奇药水', .13),
        (1, '另一个技能', .09), (5, '切换 · 混元天尊', .25)]]
    data = dict(turn=row['turn'], me=me['name'], enemy=enemy['name'], hp=me['hp'],
                max=me['max'], pct=enemy['pct'], phase='出招',
                source='none', calibrated=False, message='等待可用模型', choices=[],
                win=None, draw=None, loss=None)
    if predictor:
        path, cal, view = predictor
        data.update(source='baseline' if path.endswith('.json') else 'model', calibrated=bool(cal),
                    win=.60, draw=.02, loss=.38, choices=choices if view == 'full' else [],
                    message='')
    data.update(row.get('override', {}))
    return data


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'requires PySide6')
class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from liveboard import odds_panel as ui
        cls.ui = ui
        cls.app = ui.QApplication.instance() or ui.QApplication(['tests', '-platform', 'offscreen'])

    def setUp(self):
        self.fake = TestBackend()
        with patch.object(self.ui.OddsPanel, 'backend', self.fake):
            self.panel = self.ui.OddsPanel()
        from PySide6.QtCore import QEvent
        self.addCleanup(self.app.sendPostedEvents, None, QEvent.Type.DeferredDelete)
        self.addCleanup(self.panel.deleteLater)
        self.addCleanup(self.panel.close)
        self.addCleanup(self.fake.gate.set)
        self.panel.resize(900, 650)
        self.panel.show()
        self.app.processEvents()

    def wait(self, condition=None):
        until = time.monotonic() + 4
        condition = condition or (lambda: self.panel._ticket is None)
        while not condition():
            self.assertLess(time.monotonic(), until)
            self.app.processEvents()
            time.sleep(.002)
        self.app.processEvents()

    def load(self, path='trained.pt', calibration=None, view='full'):
        with patch.object(self.ui, 'ModelDialog') as dialog:
            dialog.return_value.exec.return_value = True
            dialog.return_value.model.return_value = self.ui.Model(path, calibration, view)
            self.panel._settings()
        self.wait()

    def test_field_replay_without_model_does_not_fabricate_odds(self):
        p = self.panel
        self.assertTrue(p.isWindow())
        self.assertFalse(p.isModal())
        self.assertEqual((p.width(), p.height()), (900, 650))
        p.sources['field'].click()
        self.wait()
        self.assertEqual(self.fake.calls[-1][0], 'report')
        self.assertEqual(p.counter.text(), '1 / 8')
        self.assertEqual(p.me.hp.text(), '857 / 957')
        self.assertEqual(p.enemy.hp.text(), '80.5%')
        self.assertIn('仅显示读数', p.notice.text())
        self.assertFalse(self.fake.loads)
        self.assertEqual([s.text() for s in p.scores], ['—']*3)
        self.assertFalse(any(action.pct.text() for action in p.actions))
        p.play.click()
        self.assertTrue(p.playback.isActive())
        p._advance()
        self.assertEqual(p.counter.text(), '2 / 8')
        p.slider.setValue(4)
        self.assertFalse(p.playback.isActive())
        self.assertEqual(p.turn.text(), '第 5 回合')
        p.chart.selected.emit(6)
        self.assertEqual(p.slider.value(), 6)
        p.latest.click()
        self.assertFalse(p.next.isEnabled())
        p.play.click()
        self.assertEqual(p.slider.value(), 0)
        for _ in range(7):
            p._advance()
        self.assertFalse(p.playback.isActive())

    def test_policy_ranking_calibration_and_model_removal(self):
        p = self.panel
        p.follow([reading(1)])
        self.wait()
        self.load('baseline.json', view='bars')
        self.assertIn('模拟训练基线', p.notice.text())
        self.assertIn('未校准', p.notice.text())
        self.assertIn('非实战', p.notice.text())
        self.assertEqual([s.text() for s in p.scores], ['60.0%', '2.0%', '38.0%'])
        self.assertFalse(p.actions[0].pct.text())
        self.load(calibration='offline.json')
        self.assertIn('仅离线校准', p.notice.text())
        self.assertEqual(self.fake.loads[-1], ('trained.pt', 'offline.json', 'full'))
        self.assertEqual([a.kind.text() for a in p.actions], ['技能', '换精灵', '药剂'])
        self.assertEqual([a.name.text() for a in p.actions], ['宇·列卿如阳', '混元天尊', '修的神奇药水'])
        self.assertEqual([a.pct.text() for a in p.actions], ['53.0%', '25.0%', '13.0%'])
        self.load(None, view='bars')
        self.assertEqual(p.scores[0].text(), '—')
        self.assertFalse(p.actions[0].pct.text())
        self.assertEqual(p.me.name.text(), '帝皇之戎')

    def test_follow_reuses_history_for_in_place_edits_and_resets_on_new_list(self):
        p = self.panel
        rows = [reading(1), reading(2)]
        p.follow(rows)
        self.wait()
        for _ in range(100):
            p.follow(rows)
        self.assertEqual(len(self.fake.calls), 1)
        p.prev.click()
        rows.append(reading(3))
        p.follow(rows)
        self.wait()
        self.assertEqual(p.counter.text(), '1 / 3')
        rows[0]['me']['hp'] = 720
        p.follow(rows)
        self.wait()
        self.assertEqual(p.me.hp.text(), '720 / 957')
        self.assertEqual(self.fake.sessions, [None])
        replacement = deepcopy(rows)
        p.follow(replacement)
        replacement.append(reading(4))
        p.follow(replacement)
        self.wait()
        self.assertEqual(self.fake.sessions, [None, None])
        self.assertEqual(p.counter.text(), '4 / 4')
        p.follow([])
        self.assertEqual(p.counter.text(), '0 / 0')
        self.assertFalse(p.play.isEnabled())
        self.assertEqual(p.me.name.text(), '—')

    def test_only_stable_prefix_survives_live_revisions_during_inference(self):
        p = self.panel
        rows = [reading(1), reading(2)]
        p.follow(rows)
        self.wait()
        self.fake.started.clear()
        self.fake.gate.clear()
        rows.append(reading(3))
        p.follow(rows)
        self.wait(self.fake.started.is_set)
        for hp in range(700, 710):
            rows[1]['me']['hp'] = hp
            p.follow(rows)
        self.assertEqual(p.counter.text(), '1 / 1')
        self.assertIn('同步', p.message.text())
        self.fake.gate.set()
        self.wait()
        self.assertEqual(len(self.fake.calls), 3)
        self.assertEqual(p.counter.text(), '3 / 3')
        p.prev.click()
        self.assertEqual(p.me.hp.text(), '709 / 957')

    def test_live_clear_invalidates_slow_task_and_manual_sources_remain_separate(self):
        p = self.panel
        self.fake.gate.clear()
        p.follow([reading(9)])
        self.wait(self.fake.started.is_set)
        stale = p._ticket
        p.follow([])
        p.sources['field'].click()
        p.follow([reading(6)])
        p.worker.ready.emit(stale, [decision(reading(9), None)])
        self.assertEqual(p.counter.text(), '0 / 0')
        self.fake.gate.set()
        self.wait()
        self.assertEqual(p.counter.text(), '1 / 8')
        p.sources['hud'].click()
        self.wait()
        self.assertEqual(p.turn.text(), '第 6 回合')
        p.reset()
        p.follow([reading(7)])
        self.assertEqual(p.counter.text(), '0 / 0')
        p.sources['hud'].click()
        self.wait()
        self.assertEqual(p.turn.text(), '第 7 回合')

    def test_prediction_pause_keeps_readings_and_hides_stale_policy(self):
        p = self.panel
        rows = [reading(1)]
        p.follow(rows)
        self.wait()
        self.load()
        self.assertIn('未校准', p.notice.text())
        p.pause.click()
        self.assertEqual(p.scores[0].text(), '—')
        self.wait()
        self.assertIn('暂停', p.notice.text())
        self.assertNotIn('等待可用模型', p.message.text())
        rows.append(reading(2, 555))
        p.follow(rows)
        self.wait()
        self.assertEqual(p.me.hp.text(), '555 / 957')
        self.assertFalse(p.actions[0].pct.text())
        p.pause.click()
        self.wait()
        self.assertEqual(p.scores[0].text(), '60.0%')
        self.assertEqual(p.counter.text(), '2 / 2')

    def test_missing_or_invalid_prediction_never_leaves_actions(self):
        p = self.panel
        self.load()
        one = reading(1)
        for invalid in (dict(win=None), dict(loss=float('nan')), dict(win=.91),
                        dict(source='none')):
            two = dict(reading(2, 0), override=dict(invalid, message='暂停估计'))
            two['enemy']['pct'] = .01
            p.follow([one, two])
            self.wait()
            self.assertEqual(p.me.hp.text(), '0 / 957')
            self.assertEqual(p.enemy.hp.text(), '<0.1%')
            self.assertEqual(p.scores[0].text(), '—')
            self.assertFalse(p.actions[0].pct.text())
            self.assertEqual(p.message.text(), '暂停估计')
            p.prev.click()
            self.assertEqual(p.scores[0].text(), '60.0%')

    def test_private_errors_clear_results_and_bad_weights_pause_reloads(self):
        p = self.panel
        rows = [reading(1)]
        p.follow(rows)
        self.wait()
        self.load()
        self.load('broken.pt')
        self.assertTrue(p.paused)
        self.assertEqual(p.counter.text(), '0 / 0')
        self.assertFalse(p.actions[0].pct.text())
        self.assertIn('模型加载失败', p.message.text())
        self.assertNotIn('private', p.message.text())
        rows.append(reading(2))
        p.follow(rows)
        self.wait()
        self.assertEqual(len(self.fake.loads), 2)
        self.assertEqual(p.scores[0].text(), '—')
        self.load()
        rows[0]['broken'] = True
        p.follow(rows)
        self.wait()
        self.assertIn('无法分析', p.notice.text())
        self.assertNotIn('private', p.message.text())
        self.assertEqual(p.me.name.text(), '—')
        self.assertEqual(p.scores[0].text(), '—')
        rows[0].pop('broken')
        p.follow(rows)
        self.wait()
        self.assertEqual(p.counter.text(), '2 / 2')

    def test_dialog_constraints_and_recalculate_after_file_change(self):
        p = self.panel
        d = self.ui.ModelDialog(p, self.ui.Model('one.pt', 'cal.json', 'full'))
        with patch.object(self.ui.QFileDialog, 'getOpenFileName', return_value=('two.json', '')):
            d._choose()
        self.assertEqual(d.model(), self.ui.Model('two.json'))
        self.assertFalse(d.view.isEnabled())
        self.assertFalse(d.pick_cal.isEnabled())
        t = self.ui.TextDialog(p, [])
        t._apply()
        self.assertTrue(t.warning.text())
        t.editor.setPlainText('第4回合 我方甲\n第2回合 我方乙')
        t._apply()
        self.assertIn('分局', t.warning.text())
        pasted = ['第1回合 我方帝皇之戎 857/957 对方天奔流·东辉 100.0%', '第2回合 读数']
        t.editor.setPlainText('\n'.join(pasted))
        t._apply()
        self.assertEqual(t.rows, pasted)
        with patch.object(self.ui, 'TextDialog', return_value=t), patch.object(t, 'exec', return_value=True):
            p.sources['text'].click()
        self.wait()
        self.assertEqual(self.fake.calls[-1], ('text', pasted))
        with TemporaryDirectory() as tmp:
            path = Path(tmp, 'local.txt')
            path.write_text(pasted[0], encoding='utf8')
            with patch.object(self.ui.QFileDialog, 'getOpenFileName', return_value=(str(path), '')):
                p.sources['file'].click()
            self.wait()
            self.assertEqual(p.counter.text(), '1 / 1')
            path.write_text('\n'.join(pasted), encoding='utf8')
            p.refresh.click()
            self.wait()
            self.assertEqual(p.counter.text(), '2 / 2')

    def test_integrated_unweighted_timeline_with_real_transcription_and_hud(self):
        from liveboard.session import Session
        from tests.liveboard.test_battle_report import screen
        p = self.ui.OddsPanel(self.panel)
        p.show()
        self.panel = p
        p.sources['field'].click()
        self.wait()
        self.assertEqual(p.counter.text(), '1 / 8')
        self.assertEqual(p.scores[0].text(), '—')
        p._replace('text', ['第4回合 我方帝皇之戎 857/957 对方天奔流·东辉 100.0%'])
        self.wait()
        self.assertEqual(p.me.hp.text(), '857 / 957')
        session = Session()
        session.push(screen(), (None, None), 'image')
        p.follow(session.rows)
        p.sources['hud'].click()
        self.wait()
        self.assertEqual(p.me.hp.text(), '653 / 957')
        self.assertEqual(p.enemy.name.text(), '天奔流·东辉')
        self.assertFalse(any(a.pct.text() for a in p.actions))
        p.close()

    def test_real_file_to_timeline_to_ranked_labels_requires_confirmed_legal_actions(self):
        from tests.liveboard.test_live_odds import Probe, row
        net = Probe()
        net.probs = [0.] * 14
        net.probs[1], net.probs[5], net.probs[11] = .6, .15, .25
        reading = dict(row(1), skills=[dict(slot=2, id=29466, pp=4, max_pp=5)],
                       bench=[dict(uid=3432, hp=1, max=1000)], inventory={'300749': 1},
                       mask=[int(i in (1, 5, 11)) for i in range(14)])
        p = self.ui.OddsPanel(self.panel)
        p.show()
        self.panel = p
        with TemporaryDirectory() as tmp, patch('liveboard.odds.load_predictor', return_value=net):
            path = Path(tmp, 'report.jsonl')
            path.write_text(json.dumps(reading), encoding='utf8')
            self.load()
            p._replace('file', str(path))
            self.wait()
            self.assertEqual([a.kind.text() for a in p.actions], ['技能', '药剂', '换精灵'])
            self.assertIn('星火', p.actions[0].name.text())
            self.assertEqual(p.actions[1].name.text(), '修的神奇药水')
            self.assertIn('柯尔霍德', p.actions[2].name.text())
            self.assertEqual(p.actions[0].pct.text(), '60.0%')
            self.assertNotEqual(p.scores[0].text(), p.actions[0].pct.text())
            del reading['mask']
            path.write_text(json.dumps(reading), encoding='utf8')
            p.refresh.click()
            self.wait()
            self.assertNotEqual(p.scores[0].text(), '—')
            self.assertFalse(p.actions[0].pct.text())
            self.assertIn('合法行动', p.choice_note.text())
            path.write_text('{"turn":', encoding='utf8')
            p.refresh.click()
            self.wait()
            self.assertEqual(p.counter.text(), '0 / 0')
            self.assertIn('第 1 行', p.message.text())
            self.assertEqual(p.scores[0].text(), '—')
        p.close()

    def test_close_and_reopen_does_not_revive_old_rows(self):
        p = self.panel
        p.follow([reading(2)])
        self.wait()
        p.close()
        self.assertEqual(p.counter.text(), '0 / 0')
        p.follow([reading(7)])
        self.assertIsNone(p._ticket)
        p.show()
        self.wait()
        self.assertEqual(p.turn.text(), '第 7 回合')
