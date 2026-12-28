"""Window discovery reports counts only, even on a desktop with other apps."""
import os
import sys
import unittest
from unittest.mock import patch

from liveboard import windows


class GameWindows(unittest.TestCase):
    def test_client_and_active_browser_tab(self):
        for title in ('赛尔号', '賽爾號', '赛尔号互通版',
                      '4399赛尔号 - Google Chrome', 'SEER - Microsoft Edge', 'seer.61.com'):
            with self.subTest(title=title):
                self.assertEqual(windows._kind(title, 'Chrome_WidgetWin_1'), 'game')
        self.assertEqual(windows._kind('赛尔号', 'UnityWndClass'), 'game')
        self.assertEqual(windows._kind('淘米赛尔号登录器', 'Chrome_WidgetWin_0'), 'launcher')

    def test_exclude_non_game_windows(self):
        for title, cls in [('赛尔号', 'CabinetWClass'), ('赛尔号', 'ConsoleWindowClass'),
                           ('赛尔号', 'WeChatMainWndForPC'), ('赛尔号', 'CASCADIA_HOSTING_WINDOW_CLASS'),
                           ('赛尔号 - Visual Studio Code', 'Chrome_WidgetWin_1'),
                           ('巅峰看板 · 赛尔号', ''), ('赛尔号战局看板', ''),
                           ('赛尔号 - 百度搜索', ''), ('赛尔号攻略 - Google Chrome', ''),
                           ('GitHub - Yozakur4/AstraSeer · 赛尔号 PvP', 'Chrome_WidgetWin_1'),
                           ('赛尔号 · seer-pvp-ai', ''), ('Overseer', ''), ('', '')]:
            with self.subTest(title=title, cls=cls):
                self.assertIsNone(windows._kind(title, cls))

    @patch.object(windows.sys, 'platform', 'win32')
    def test_error(self):
        with patch.object(windows, '_scan', side_effect=OSError('unavailable')):
            self.assertEqual(windows.detect(), {'state': 'error', 'count': 0, 'minimized': 0})

    def test_other_platforms(self):
        with patch.object(windows.sys, 'platform', 'darwin'):
            self.assertEqual(windows.detect(), {'state': 'unsupported', 'count': 0, 'minimized': 0})

    @unittest.skipUnless(sys.platform == 'win32', 'Win32 only')
    def test_native_enumeration(self):
        result = windows.detect()
        self.assertIn(result['state'], ('ok', 'launcher'))
        self.assertGreaterEqual(result['count'], result['minimized'])
        self.assertGreaterEqual(result['minimized'], 0)

    @unittest.skipUnless(sys.platform == 'win32', 'Win32 only')
    @patch('liveboard.windows.ctypes.WinDLL')
    def test_native_callback_filters_and_counts(self, dll):
        user = dll.return_value
        titles = {1: '赛尔号', 2: '赛尔号 - Google Chrome', 3: '赛尔号', 4: '赛尔号',
                  5: '其他应用', 6: '赛尔号登录器'}

        def process(hwnd, pid):
            pid._obj.value = os.getpid() if hwnd == 3 else os.getpid() + 1
            return 1

        def title(hwnd, buf, size):
            buf.value = titles[hwnd]
            return len(buf.value)

        user.EnumWindows.side_effect = lambda visit, arg: all(visit(h, arg) for h in titles)
        user.IsWindowVisible.side_effect = lambda h: h != 4
        user.GetWindowThreadProcessId.side_effect = process
        user.GetClassNameW.return_value = 1
        user.GetWindowTextW.side_effect = title
        user.IsIconic.side_effect = lambda h: h == 2
        self.assertEqual(windows.detect(), {'state': 'ok', 'count': 2, 'minimized': 1})
        self.assertEqual(user.GetWindowTextW.call_count, 4)
        titles = {6: '赛尔号登录器'}
        self.assertEqual(windows.detect(), {'state': 'launcher', 'count': 0, 'minimized': 0})
        titles.clear()
        self.assertEqual(windows.detect(), {'state': 'ok', 'count': 0, 'minimized': 0})


if __name__ == '__main__':
    unittest.main()
