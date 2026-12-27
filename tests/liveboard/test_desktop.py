"""Offscreen tests of the native shell. No real window capture or relocation."""
import importlib.util
import sys
import unittest
from unittest.mock import patch, Mock


@unittest.skipUnless(sys.platform == 'win32' and importlib.util.find_spec('PySide6') and
                     importlib.util.find_spec('PIL'), 'Windows desktop dependencies')
class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from liveboard import desktop
        cls.d = desktop
        cls.app = desktop.QApplication.instance() or desktop.QApplication(['tests', '-platform', 'offscreen'])
        cls.app.setStyleSheet(desktop.STYLE)

    def setUp(self):
        self.choices = [dict(hwnd=52, title='赛尔号', minimized=False)]
        for obj, attr, value in [(self.d.dock, 'candidates', self.choices),
                                 (self.d.windows, 'detect', dict(state='launcher'))]:
            stub = patch.object(obj, attr, return_value=value)
            stub.start()
            self.addCleanup(stub.stop)
        self.view = self.d.Board()
        self.addCleanup(self.view.close)

    def test_no_automatic_capture(self):
        self.assertTrue(self.view.connect_game.isEnabled())
        self.assertIsNone(self.view.target)
        self.assertFalse(self.view.busy)
        self.choices[0]['minimized'] = True
        self.view.check_game()
        self.assertIn('最小化', self.view.title.text())
        self.assertFalse(self.view.connect_game.isEnabled())
        self.choices.clear()
        self.view.check_game()
        self.assertIn('登录器', self.view.hint.text())

    def test_fixed_slots_hp_label_and_clean_rail(self):
        from tests.liveboard.test_session import frame
        v = self.view
        self.assertEqual([len(team.slots) for team in v.teams],[6,6])
        self.assertFalse(v.loss_btn.isEnabled())
        for i in range(2):
            data = frame(3+i,hp=740-30*i,pp=5-i)
            data['enemy']['pct'] = 100-i*25
            v.session.push(data,(None,None),'image')
        v._render()
        self.assertTrue(v.loss_btn.isEnabled())
        self.assertEqual(v.teams[0].health(0),('710','/ 800'))
        self.assertEqual(v.teams[1].health(0),('75.0%',''))
        self.assertEqual(v.teams[1].health(1),('',''))
        self.assertTrue(v.session.set_loss(v.session.last,250))
        v._render()
        self.assertEqual(v.teams[1].health(0),('≈750','/ 1000'))
        self.assertIn('PP -1',v.session.last['summary'])
        self.assertEqual(v.session.last['skills'][0]['pp'],4)
        for i in range(v.log.count()):
            item=v.log.item(i)
            for token in ('PP','710','75.0%','750'):
                self.assertNotIn(token,item.text()+item.toolTip())
        v.session.push(frame(5,hp=0),(None,None),'image')
        v._render()
        self.assertEqual(v.teams[0].health(0)[0],'KO')
        self.assertEqual(v.teams[0].health(1),('',''))

    def test_noisy_names_show_pending_instead_of_full_and_do_not_inflate_counts(self):
        from concurrent.futures import Future
        from tests.liveboard.test_session import hud
        v = self.view
        for raw in ('无极圣武','L100无圣武','fr无圣武','羌圣武','无'):
            result = Future()
            result.set_result((hud(2,raw),(None,None),25,10,False))
            for _ in range(2):
                v._finish(result,v.generation,'live')
            self.assertEqual(v.seen.counts,(1,1))
        self.assertIn('校对我方名称',v.message.text())
        self.assertNotIn('阵容已满',v.message.text())
        self.assertTrue(v.correct_me.isEnabled())
        self.assertNotIn('换上',v.log.item(0).toolTip())
        self.assertEqual(v.teams[0].health(0),('1425','/ 1425'))
        self.assertEqual(v.teams[1].health(0),('73.9%',''))
        result = Future()
        result.set_result((hud(19,'圣光莫妮卡',522,1078),(None,None),25,10,False))
        v._finish(result,v.generation,'image')
        self.assertEqual(v.seen.counts,(2,1))
        self.assertEqual(v.teams[0].health(1),('522','/ 1078'))
        self.assertIn('换上 圣光莫妮卡',v.log.item(0).toolTip())

    def test_pending_enemy_offers_the_correct_menu_even_at_six(self):
        from concurrent.futures import Future
        from tests.liveboard.test_session import hud
        from liveboard.reader import read_pet
        v = self.view
        for i,raw in enumerate(('无极圣武','帝皇之戎','迹','帝皇之御','帝皇铠甲','圣光莫妮卡','帝皇之'),1):
            data = hud(i,'无极圣武')
            data['enemy'].update(read_pet(raw))
            result = Future()
            result.set_result((data,(None,None),25,10,False))
            v._finish(result,v.generation,'image')
        self.assertEqual(v.seen.counts,(1,6))
        self.assertIn('校对对方名称',v.message.text())
        self.assertNotIn('阵容已满',v.message.text())
        self.assertTrue(v.correct_enemy.isEnabled())
        self.assertIsNone(v.teams[1].active)
        self.assertNotIn('换上',v.log.item(0).toolTip())
        with patch.object(self.d.QInputDialog,'getItem',return_value=('天启帝君', True)):
            v.correct('enemy')
        self.assertIn('已满',v.message.text())
        self.assertEqual(v.seen.counts,(1,6))
        with patch.object(self.d.QInputDialog,'getItem',return_value=('帝皇之御', True)):
            v.correct('enemy')
        self.assertEqual(v.teams[1].active,4)
        self.assertIn('已校对',v.message.text())

    def test_manual_status_dialog_current_observation_and_undo(self):
        from tests.liveboard.test_session import frame
        from liveboard.desktop import StateDialog
        v = self.view
        self.assertFalse(v.state_btn.isEnabled())
        v.session.push(frame(),(None,None),'image')
        v._render()
        self.assertTrue(v.state_btn.isEnabled())
        dialog = StateDialog(v,v.session.last)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.values(), {'me':'unknown','enemy':'unknown'})
        for key,flag in [('me','controlled'),('enemy','immune')]:
            field = dialog.fields[key]
            field.setCurrentIndex(field.findData(flag))
        with patch.object(self.d, 'StateDialog', return_value=dialog), \
                patch.object(dialog,'exec',return_value=self.d.QDialog.DialogCode.Accepted):
            v.mark_state()
        self.assertEqual(v.session.last['me']['condition'],'controlled')
        self.assertIn('免控',v.log.item(0).toolTip())
        self.assertEqual(v.score.checks,(False,True,False))
        v.session.clear()
        v._render()
        self.assertFalse(v.state_btn.isEnabled())

    def test_small_and_full_size_layouts_do_not_hide_rosters_or_controls(self):
        v=self.view
        v.show()
        for width,height in [(900,570),(1066,600),(1366,768),(1920,1080)]:
            v.resize(width,height)
            self.app.processEvents()
            self.assertEqual((v.width(),v.height()),(width,height))
            self.assertGreater(v.stage.width(),width*.65)
            self.assertGreaterEqual(v.stage.height(),height*.61)
            self.assertTrue(all(t.isVisible() and t.height()>=85 for t in v.teams))
            self.assertGreaterEqual(v.log.height(),55)
            self.assertGreaterEqual(v.rail.width(),260)

    def test_correction_dialog_references_only_observed_drops(self):
        from tests.liveboard.test_health import shot
        from liveboard.desktop import LossDialog
        v = self.view
        for data in (shot(100),shot(75),shot(22,name='备用')):
            v.session.push(data,(None,None),'image')
        v._render()
        d = LossDialog(v,v.session.rows)
        self.addCleanup(d.close)
        self.assertEqual(d.choice.count(),1)
        self.assertFalse(d.apply.isEnabled())
        self.assertIn('天奔流·东辉',d.choice.currentText())
        d.loss.setValue(250)
        self.assertTrue(d.apply.isEnabled())
        self.assertIs(d.selected(),v.session.rows[1])

    def test_text_arena_is_offline_and_playable(self):
        self.view.open_pvp()
        game = self.view.arena_view
        self.addCleanup(game.close)
        self.assertIn('帝皇之戎', game.names[0].text())
        self.assertIn('柯尔霍德', game.names[1].text())
        self.assertEqual(game.move[0].count(), 7)
        self.assertIsNone(self.view.target)
        game.advance.click()
        self.assertEqual(len(game.match.steps), 1)
        self.assertIn('第 1 回合', game.events.toPlainText())
        game.undo.click()
        self.assertEqual(len(game.match.steps), 0)
        game.rebuild(left=[4950], right=[4946], seed=8, limit=1)
        game.move[0].setCurrentIndex(game.move[0].findData(38568))
        game.advance.click()
        self.assertEqual(game.match.steps[0]['commands'][0], 38568)
        self.assertFalse(game.advance.isEnabled())
        self.assertTrue(game.undo.isEnabled())

    def test_text_arena_replacement_undo_and_damage_trace(self):
        from liveboard.text_arena import Arena
        game = Arena()
        self.addCleanup(game.close)
        game.rebuild(left=[4950], right=[dict(uid=4510, panel={'hp':1600}),3432,3586],seed=42)
        for q, command in zip(game.move, [38567,28318]):
            q.setCurrentIndex(q.findData(command))
        game.advance.click()
        self.assertIn('补位', game.advance.text())
        self.assertFalse(game.move[0].isEnabled())
        self.assertEqual(game.move[1].count(), 2)
        game.details.click()
        self.assertIn('净扣血', game.events.toPlainText())
        game.move[1].setCurrentIndex(game.move[1].findData('switch:2'))
        game.advance.click()
        self.assertEqual(game.match.battle.turn, 2)
        self.assertTrue(game.move[0].isEnabled())
        game.undo.click()
        self.assertIn('补位', game.advance.text())
        self.assertEqual(game.move[1].count(), 2)

    def test_offline_terms_default_to_current_move_and_can_find_soul(self):
        from liveboard.text_arena import Arena
        game = Arena()
        self.addCleanup(game.close)
        game.move[0].setCurrentIndex(game.move[0].findData(38567))
        self.assertTrue(hasattr(game, 'open_terms'))
        game.open_terms()
        lookup = game.term_view
        self.assertIn('钺·破夜黎明', lookup.content.toPlainText())
        self.assertIn('[200, 1, 25, 100]', lookup.content.toPlainText())
        lookup.kind.setCurrentIndex(lookup.kind.findData('soul'))
        lookup.code.setValue(2149)
        self.assertIn('2552', lookup.content.toPlainText())
        self.assertFalse(game.match.steps)

    def test_custom_moves_advanced_stats_and_import_are_preserved(self):
        from liveboard.text_arena import Formation, Arena
        game = Arena()
        self.addCleanup(game.close)
        game.rebuild(left=[dict(uid=4950, moves=[38569, 38566, 29467, 38567],
                                panel={'hp': 890})], right=[3432])
        self.assertIn('890', game.names[0].text())
        self.assertGreaterEqual(game.move[0].findData(38569), 0)
        cfg = Formation(game.match.setup, game)
        self.addCleanup(cfg.close)
        cfg.tie_break.setCurrentIndex(cfg.tie_break.findData('random'))
        cfg.turn_end_order.setCurrentIndex(cfg.turn_end_order.findData('host'))
        result = cfg.settings()
        self.assertEqual((result['tie_break'], result['turn_end_order']), ('random', 'host'))
        self.assertEqual(result['left'][0]['panel'], {'hp': 890})
        self.assertEqual(result['left'][0]['moves'][:2], [38569,38566])
        game.rebuild(**result)
        self.assertIn('890', game.names[0].text())
        self.assertEqual(game.match.battle.tie_break, 'random')
        self.assertEqual(game.match.battle.turn_end_order, 'host')

    def test_reference_without_capture_and_untrusted_ocr(self):
        from liveboard.reference import current
        self.view.open_reference()
        dialog = self.view.ref_view
        self.addCleanup(dialog.close)
        self.assertIsNone(self.view.target)
        self.assertEqual(dialog.actor.currentData(),4950)
        self.assertEqual(dialog.table.rowCount(),4)
        self.assertIn('0/12',dialog.report.toPlainText())
        dialog.all_rows.setChecked(True)
        self.assertEqual(dialog.table.rowCount(),10)
        row = dict(turn=6,me=dict(id=4950,source='ocr',pct=73.04),
                   enemy=dict(id=4422,source='manual',pct=100))
        self.assertEqual(current(row).foe,4422)
        dialog.all_rows.setChecked(False)
        dialog.refresh(current(row))
        self.assertEqual(dialog.table.item(0,0).text(),'00:01:09')
        self.assertIn('钺·破夜黎明',dialog.table.item(0,4).text())
        self.assertIn('t=69',dialog.link.text())
        row['enemy']['source']='unverified'
        self.assertIsNone(current(row).foe)
        row['me']['source']='candidate'
        self.assertIsNone(current(row))
        row['me'].update(source='manual',pct=0)
        self.assertIsNone(current(row))
        dialog.refresh(None)
        self.assertIn('浏览',dialog.context.text())

    def test_reference_cannot_change_arena_commands_or_turn(self):
        self.view.open_pvp()
        game = self.view.arena_view
        self.addCleanup(game.close)
        before = game.match.battle.snapshot()
        actions = [m.currentData() for m in game.move]
        game.open_reference()
        dialog = game.ref_view
        self.addCleanup(dialog.close)
        dialog.actor.setCurrentIndex(dialog.actor.findData(4661))
        self.assertEqual(dialog.table.rowCount(),0)
        self.assertFalse(dialog.copy.isEnabled())
        dialog.all_rows.setChecked(True)
        self.assertEqual(dialog.table.rowCount(),5)
        self.assertEqual(before,game.match.battle.snapshot())
        self.assertEqual(actions,[m.currentData() for m in game.move])

    def test_scaled_placement_and_size_rejection(self):
        area = self.d.QRect(20, 30, 1050, 640)
        dock = Mock()
        dock.place.side_effect = lambda *args: args
        cutout, physical = self.d.placement(dock, area, (-2560, 0), 1.25)
        self.assertEqual(physical, (-2535, 38, 1312, 800))
        self.assertTrue(cutout.contains(area.center()))
        dock.place.side_effect = None
        dock.place.return_value = (0, 0, 1900, 1000)
        with self.assertRaises(OSError):
            self.d.placement(dock, area, (0, 0), 1)

    def _attach(self):
        target = Mock()
        target.place.return_value = (20, 30, 976, 579)
        target.geometry.return_value = target.place.return_value, (960, 540)
        stage = patch.object(self.view, '_stage_geometry',
                             return_value=(self.d.QRect(20, 30, 1000, 600), (0, 0), 1))
        stage.start()
        self.addCleanup(stage.stop)
        with patch.object(self.d.dock, 'Dock', return_value=target):
            self.view.attach()
        self.view._arrange()
        self.assertTrue(self.view.bounds)
        self.assertEqual(self.view.discovery.interval(), 200)
        return target

    def test_tracks_real_client_size_and_updates_cutout_without_moving_game(self):
        target = self._attach()
        self.assertIn('960 × 540', self.view.badge.text())
        previous = self.view.generation
        target.geometry.return_value = (20, 30, 816, 489), (800, 450)
        self.view.check_game()
        self.assertEqual(self.view.bounds, (20, 30, 816, 489))
        self.assertIn('800 × 450', self.view.badge.text())
        self.assertFalse(self.view.mask().contains(self.d.QPoint(400, 300)))
        self.assertTrue(self.view.mask().contains(self.d.QPoint(870, 300)))
        self.assertFalse(self.view.paused)
        self.assertGreater(self.view.generation, previous)
        stable = self.view.generation
        self.view.check_game()
        self.assertEqual(self.view.generation, stable)
        target.place.assert_called_once()
        target.geometry.return_value = (20, 30, 816, 489), (798, 448)
        self.view.check_game()
        self.assertIn('798 × 448', self.view.badge.text())

    def test_cover_follows_attach_pause_suspend_and_windowed_mode(self):
        v = self.view
        v.cover = Mock()
        target = self._attach()
        v.cover.sync.assert_not_called()
        with patch.object(v, 'isFullScreen', return_value=True), patch.object(v, 'isVisible', return_value=True):
            v._sync_cover()
            v.cover.sync.assert_called_with(int(v.winId()),target.hwnd)
            self.assertTrue(v.cover_timer.isActive())
            v.toggle_pause()
            v._sync_cover()
            self.assertTrue(v.cover_timer.isActive())
            v._suspend_window('等待')
            self.assertFalse(v.cover_timer.isActive())
            v.cover.release.assert_called()
            v._arrange()
            self.assertTrue(v.cover_timer.isActive())
        v.cover.reset_mock()
        v._sync_cover()
        self.assertFalse(v.cover_timer.isActive())
        v.cover.release.assert_called_once()

    def test_realigns_outside_change_after_drag_settles(self):
        target = self._attach()
        target.geometry.return_value = (400, 100, 816, 489), (800, 450)
        self.view.check_game()
        target.geometry.return_value = (540, 150, 816, 489), (800, 450)
        self.view.check_game()
        self.assertIsNone(self.view.bounds)
        target.place.assert_called_once()
        target.place.return_value = (20, 30, 816, 489)
        target.geometry.side_effect = [target.geometry.return_value, (target.place.return_value, (800, 450))]
        self.view.check_game()
        target.place.assert_called_with(20, 30, 1000, 600, preserve_size=True)
        self.assertEqual(self.view.bounds, target.place.return_value)
        self.assertFalse(self.view.paused)

    def test_restore_after_minimize_respects_manual_pause_and_drops_old_read(self):
        target = self._attach()
        for paused in (False, True):
            self.view.paused = paused
            before = self.view.generation
            target.geometry.side_effect = self.d.dock.WindowUnavailable('请还原游戏窗口。')
            self.view.check_game()
            self.assertIs(self.view.target, target)
            self.assertIsNone(self.view.bounds)
            self.assertTrue(self.view.mask().isEmpty())
            late = Mock()
            self.view._finish(late, before, 'live')
            late.result.assert_not_called()
            target.geometry.side_effect = None
            self.view.check_game()
            self.assertEqual(self.view.bounds, target.place.return_value)
            self.assertEqual(self.view.paused, paused)
            with patch.object(self.view, '_submit') as submit:
                self.view._sample()
                self.assertEqual(submit.called, not paused)
        target.alive.return_value = False
        target.geometry.side_effect = OSError()
        self.view.check_game()
        self.assertIsNone(self.view.target)
        self.assertEqual(self.view.discovery.interval(), 1200)
        target.restore.assert_called_once()

    def test_in_flight_reading_ignored_after_detach(self):
        self.view.target = target = Mock()
        prior = self.view.generation
        self.view.disconnect_game()
        target.restore.assert_called_once()
        late = Mock()
        self.view._finish(late, prior, 'live')
        late.result.assert_not_called()
        self.assertFalse(self.view.session.rows)
        self.assertFalse(self.view.busy)


if __name__ == '__main__':
    unittest.main()
