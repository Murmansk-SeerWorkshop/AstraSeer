"""Native offscreen probability chart tests, using synthetic decisions only."""
import importlib.util
import unittest


def decision(turn, phase='出招', win=.7, draw=.1, loss=.2):
    return dict(turn=turn, phase=phase, win=win, draw=draw, loss=loss)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt desktop dependencies')
class OddsChartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from liveboard import odds_chart
        cls.app = QApplication.instance() or QApplication(['odds-chart', '-platform', 'offscreen'])
        cls.ui = odds_chart

    def setUp(self):
        self.chart = self.ui.OddsChart()
        self.chart.resize(450, 120)
        self.addCleanup(self.chart.close)
        self.changes = []
        self.chart.selected.connect(self.changes.append)

    def rendered(self):
        self.chart.show()
        self.app.processEvents()
        return self.chart.grab().toImage()

    def has_ink(self, image, color, x, probability, radius=3):
        plot = self.chart._plot()
        y = plot.bottom()-probability*plot.height()
        scale = image.devicePixelRatio()
        wanted = self.ui.QColor(color).getRgb()[:3]
        for px in range(round((x-radius)*scale), round((x+radius)*scale)):
            for py in range(round((y-radius)*scale), round((y+radius)*scale)):
                rgb = image.pixelColor(px, py).getRgb()[:3]
                if max(abs(a-b) for a, b in zip(rgb, wanted)) <= 30:
                    return True
        return False

    def test_empty_chart_and_external_index_never_signal(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        self.chart.set_data([], 99)
        image = self.rendered()
        self.assertIn('暂无决策', self.chart.accessibleDescription())
        self.assertFalse(self.has_ink(image, self.ui.WIN, self.chart.width()//3, .5))
        QTest.mouseClick(self.chart, Qt.MouseButton.LeftButton, pos=QPoint(225, 60))
        QTest.keyClick(self.chart, Qt.Key.Key_Right)
        self.chart.set_data([decision(1), decision(2)], 999)
        self.assertIn('决策 2/2', self.chart.accessibleDescription())
        self.chart.set_index(-20)
        self.assertIn('决策 1/2', self.chart.accessibleDescription())
        self.assertFalse(self.changes)

    def test_one_decision_is_centered_and_never_extended(self):
        for w, h in ((450, 120), (1000, 300)):
            with self.subTest(width=w):
                self.chart.resize(w, h)
                self.chart.set_data([decision(3)], 0)
                image = self.rendered()
                x = self.chart._plot().center().x()
                for color, value in [(self.ui.WIN, .7), (self.ui.DRAW, .1), (self.ui.LOSS, .2)]:
                    self.assertTrue(self.has_ink(image, color, x, value))
                    self.assertFalse(self.has_ink(image, color, x+60, value))

    def test_a_missing_channel_breaks_all_three_lines(self):
        for invalid in (None, float('nan'), float('inf'), -.1, 1.1, True):
            with self.subTest(invalid=invalid):
                self.chart.set_data([decision(1), decision(2), decision(3, draw=invalid),
                                     decision(4), decision(5)], 2)
                image = self.rendered()
                plot = self.chart._plot()
                self.assertIn('暂无概率', self.chart.accessibleDescription())
                for color, value in [(self.ui.WIN, .7), (self.ui.DRAW, .1), (self.ui.LOSS, .2)]:
                    self.assertTrue(self.has_ink(image, color, plot.left()+plot.width()/8, value))
                    self.assertFalse(self.has_ink(image, color, plot.left()+plot.width()*3/8, value))
                    self.assertFalse(self.has_ink(image, color, plot.left()+plot.width()*5/8, value))

    def test_missing_turn_breaks_lines_but_keeps_same_turn_replacement(self):
        self.chart.set_data([decision(1), decision(1, '补位'), decision(3), decision(4)], 0)
        image = self.rendered()
        plot = self.chart._plot()
        for color, value in [(self.ui.WIN, .7), (self.ui.DRAW, .1), (self.ui.LOSS, .2)]:
            with self.subTest(color=color):
                self.assertTrue(self.has_ink(image, color, plot.left()+plot.width()/6, value))
                self.assertFalse(self.has_ink(image, color, plot.center().x(), value))
                self.assertTrue(self.has_ink(image, color, plot.left()+plot.width()*5/6, value))
        self.chart.set_index(2)
        self.assertIn('第 3 回合 · 出招    决策 3/4', self.chart.accessibleDescription())

    def test_same_turn_steps_have_distinct_hover_and_click_positions(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        self.chart.set_data([decision(5), decision(5, '补位', win=None), decision(6)], 0)
        self.rendered()
        mid = self.chart._plot().center().toPoint()
        QTest.mouseMove(self.chart, QPoint(55, 25))
        QTest.mouseMove(self.chart, mid)
        self.assertIn('第 5 回合 · 补位', self.chart.toolTip())
        self.assertIn('暂无概率', self.chart.toolTip())
        self.assertIn('出招', self.chart.accessibleDescription())
        self.assertFalse(self.changes)
        QTest.mouseClick(self.chart, Qt.MouseButton.LeftButton, pos=mid)
        self.assertIn('决策 2/3', self.chart.accessibleDescription())
        QTest.mouseClick(self.chart, Qt.MouseButton.RightButton, pos=QPoint(55, 30))
        self.assertEqual(self.changes, [1])
        self.chart.set_data([decision(10)], 0)
        self.assertFalse(self.chart.toolTip())
        self.assertIn('胜 70.0%', self.chart.accessibleDescription())

    def test_long_sequence_keyboard_and_endpoints(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        self.chart.set_data([decision(i//2+1, '等待' if i%2 else '出招') for i in range(800)], 0)
        self.rendered()
        for key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_End, Qt.Key.Key_Right,
                    Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home):
            QTest.keyClick(self.chart, key)
        self.assertEqual(self.changes, [1, 799, 798, 799, 0])
        QTest.mouseClick(self.chart, Qt.MouseButton.LeftButton, pos=QPoint(448, 50))
        self.assertEqual(self.changes[-1], 799)
        self.assertIn('第 400 回合 · 等待', self.chart.accessibleDescription())

    def test_zero_is_real_and_clearing_values_drops_previous_lines(self):
        self.chart.set_data([decision(1, win=1, draw=0, loss=0)], 0)
        image = self.rendered()
        x = self.chart._plot().center().x()
        self.assertTrue(self.has_ink(image, self.ui.WIN, x, 1))
        self.assertTrue(self.has_ink(image, self.ui.DRAW, x, 0, radius=8))
        self.assertTrue(self.has_ink(image, self.ui.LOSS, x, 0))
        self.assertIn('平 0.0%', self.chart.accessibleDescription())
        self.chart.set_data([decision(1, loss=None)], 0)
        image = self.rendered()
        self.assertFalse(self.has_ink(image, self.ui.WIN, x, 1))
        self.assertFalse(self.has_ink(image, self.ui.DRAW, x, 0, radius=8))
        self.assertFalse(self.has_ink(image, self.ui.LOSS, x, 0))


if __name__ == '__main__':
    unittest.main()
