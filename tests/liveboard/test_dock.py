"""Exercise docking and capture against synthetic Win32 calls only."""
import ctypes as ct
import threading
import unittest
from unittest.mock import ANY, Mock, patch

from liveboard import dock


class Docking(unittest.TestCase):
    def setUp(self):
        self.u, self.g, self.dwm = Mock(), Mock(), Mock()
        api = patch.object(dock, '_api', return_value=(self.u, self.g, self.dwm))
        identity = patch.object(dock, '_identity', return_value=((12, 22, 'UnityWndClass'), True))
        api.start()
        self.identity = identity.start()
        self.addCleanup(api.stop)
        self.addCleanup(identity.stop)
        self.u.IsWindowVisible.return_value = 1
        self.u.IsIconic.return_value = self.u.IsHungAppWindow.return_value = self.u.IsZoomed.return_value = 0
        self.u.GetWindow.return_value = None
        self.dwm.DwmGetWindowAttribute.return_value = 1
        self.target = dock.Dock(42)

    def test_picker_prefers_visible_unity(self):
        def visit(add):
            add(1, '赛尔号', 'UnityWndClass', True)
            add(2, '赛尔号 - Google Chrome', 'Chrome_WidgetWin_1', False)
            add(3, '赛尔号', 'UnityWndClass', False)
        with patch.object(dock.sys, 'platform', 'win32'), patch.object(dock.windows, '_scan', visit):
            self.assertEqual([c['hwnd'] for c in dock.candidates()], [3, 2, 1])

    def test_fullscreen_covers_taskbar_only_while_playing_without_focus_steal(self):
        cover = dock.FullscreenCover()
        self.u.GetWindowLongW.return_value = 0
        self.u.GetForegroundWindow.return_value = 42
        cover.sync(8,42)
        self.u.SetWindowPos.assert_called_once_with(8,-1,0,0,0,0,0x213)
        cover.sync(8,42)
        self.assertEqual(self.u.SetWindowPos.call_count,1)
        self.u.GetForegroundWindow.return_value = 9
        cover.sync(8,42)
        self.u.SetWindowPos.assert_called_with(8,-2,0,0,0,0,0x213)
        cover.release()
        self.assertEqual(self.u.SetWindowPos.call_count,2)
        self.u.GetForegroundWindow.return_value = 8
        cover.sync(8,42)
        self.u.GetForegroundWindow.return_value = 42
        cover.sync(8,42)
        self.u.SetWindowPos.assert_called_with(8,-1,0,0,0,0,0x213)
        cover.release()
        self.u.SetWindowPos.assert_called_with(8,-2,0,0,0,0,0x213)
        self.assertTrue(all(c.args[0]==8 for c in self.u.SetWindowPos.call_args_list))
        self.u.SetForegroundWindow.assert_not_called()

    def test_fullscreen_preserves_preexisting_topmost_and_skips_minimized(self):
        cover = dock.FullscreenCover()
        self.u.GetForegroundWindow.return_value = 42
        self.u.GetWindowLongW.return_value = 8
        cover.sync(8,42)
        cover.release()
        self.u.SetWindowPos.assert_not_called()
        self.u.GetWindowLongW.return_value = 0
        self.u.IsIconic.return_value = 1
        cover.sync(8,42)
        self.u.SetWindowPos.assert_not_called()

    def test_failed_cover_is_retried_and_released_on_handle_change(self):
        cover = dock.FullscreenCover()
        self.u.GetForegroundWindow.return_value = 42
        self.u.GetWindowLongW.return_value = 0
        self.u.SetWindowPos.side_effect = [0,1,1,1]
        cover.sync(8,42)
        cover.sync(8,42)
        cover.sync(9,42)
        self.assertEqual([(x.args[0],x.args[1]) for x in self.u.SetWindowPos.call_args_list],
                         [(8,-1),(8,-1),(8,-2),(9,-1)])

    def test_fullscreen_reasserts_if_shell_rises_after_focus_change(self):
        self.u.GetForegroundWindow.return_value = 42
        self.u.GetWindowLongW.return_value = 0
        self.u.WindowFromPoint.return_value = 10
        self.u.GetAncestor.return_value = 11
        def name(hwnd, buf, size):
            buf.value = 'Shell_SecondaryTrayWnd'
            return len(buf.value)
        self.u.GetClassNameW.side_effect = name
        cover = dock.FullscreenCover()
        with patch.object(dock, '_rect', return_value=(-1920,0,1920,1080)):
            cover.sync(8,42)
            cover.sync(8,42)
            self.assertEqual(self.u.SetWindowPos.call_count,2)
            point = self.u.WindowFromPoint.call_args.args[0]
            self.assertTrue(-1920 < point.x < 0 and 1020 < point.y < 1080)
        self.assertTrue(all(call.args[0]==8 for call in self.u.SetWindowPos.call_args_list))

    def test_restore_exact_placement_once_after_resize(self):
        self.u.IsZoomed.return_value = 1
        def snapshot(h, p):
            p._obj.show = 3
            p._obj.normal.left = 101
            return True
        self.u.GetWindowPlacement.side_effect = snapshot
        with patch.object(dock, '_rect', side_effect=[(0, 0, 1296, 759), (0, 0, 1280, 720), (8, 12, 976, 579)]):
            self.assertEqual(self.target.place(8, 12, 976, 600), (8, 12, 976, 579))
        self.u.SetWindowPos.assert_called_once_with(42, None, 8, 12, 976, 579, 0x210)
        self.target.restore()
        self.target.restore()
        placements = [args[1]._obj for args, _ in self.u.SetWindowPlacement.call_args_list]
        self.assertEqual([(p.show, p.normal.left) for p in placements], [(4, 101), (3, 101)])

    def test_fit_preserves_aspect_and_optional_smaller_client(self):
        frame, client = (40, 60, 818, 647), (0, 0, 800, 600)
        self.assertEqual(dock._fit(frame, client, (4, 6, 1318, 947)), (4, 6, 1218, 947))
        self.assertEqual(dock._fit(frame, client, (4, 6, 1318, 947), True), (4, 6, 818, 647))
        self.assertEqual(dock._fit(frame, client, (4, 6, 658, 527), True), (4, 6, 658, 527))
        with self.assertRaises(dock.WindowUnavailable):
            dock._fit(frame, (0, 0, 0, 0), (4, 6, 1318, 947))

    @patch.object(dock, '_rect', return_value=(0,0,960,540))
    def test_growing_client_rejects_old_print_extent_until_repainted(self, rect):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow not installed')
        small = Image.new('RGB',(960,540),'navy')
        partial = Image.new('RGB',(1680,945),'black')
        partial.paste(small)
        full = Image.new('RGB',partial.size,'navy')
        with patch.object(self.target,'_snapshot',side_effect=[small,partial,partial,full]):
            self.assertIs(self.target.capture(),small)
            rect.return_value = (0,0,1680,945)
            for _ in range(2):
                with self.assertRaisesRegex(OSError,'重绘'):
                    self.target.capture()
            self.assertIs(self.target.capture(),full)

    def test_never_touch_reused_or_minimized_window(self):
        self.u.IsIconic.return_value = 1
        with self.assertRaises(OSError):
            self.target.place(0, 0, 960, 540)
        self.u.SetWindowPos.assert_not_called()
        self.identity.return_value = ((777, 22, 'UnityWndClass'), True)
        self.assertFalse(self.target.alive())
        self.target._saved = dock._Placement()
        self.target.restore()
        self.u.SetWindowPlacement.assert_not_called()

    @patch.object(dock, '_pixels')
    @patch.object(dock, '_rect', return_value=(0, 0, 1280, 720))
    def test_capture_restricts_client_and_rechecks_title(self, rect, pixels):
        with self.assertRaises(OSError):
            self.target.capture((0, 0, 1281, 100))
        pixels.assert_not_called()
        box = (50, 60, 420, 130)
        self.assertIs(self.target.capture(box), pixels.return_value)
        pixels.assert_called_once_with(42, box, (0, 0, 1280, 720), ANY)
        self.identity.side_effect = [(self.target._id, True), (self.target._id, False)]
        with self.assertRaises(OSError):
            self.target.capture()

    @patch.object(dock, '_bitmap')
    @patch.object(dock, '_rect', return_value=(0, 0, 1280, 720))
    def test_direct_render_ignores_overlay_but_fallback_requires_clear_view(self, rect, bitmap):
        self.u.GetWindow.side_effect = [99]
        self.u.GetWindowRgn.return_value = 0
        self.assertIs(self.target.capture(), bitmap.return_value)
        self.u.GetWindow.assert_not_called()
        bitmap.assert_called_once_with(42, rect.return_value, True)
        bitmap.reset_mock()
        bitmap.side_effect = [OSError()]
        with self.assertRaisesRegex(OSError, '遮挡'):
            self.target.capture()
        bitmap.assert_called_once_with(42, rect.return_value, True)
        self.u.GetWindow.side_effect = [99, None, 99, None]
        self.u.GetWindowRgn.return_value = 2
        self.g.RectInRegion.return_value = 0
        bitmap.side_effect = [OSError(), Mock()]
        self.target.capture()
        bitmap.assert_called_with(42, (0, 0, 1280, 720), False)
        self.assertEqual(self.g.DeleteObject.call_count, 3)

    @patch.object(dock, '_bitmap', side_effect=[OSError(), Mock()])
    @patch.object(dock, '_rect', return_value=(0, 0, 1280, 720))
    def test_fallback_drops_frame_when_covered_during_copy(self, rect, bitmap):
        self.u.GetWindow.side_effect = [None, 99]
        self.u.GetWindowRgn.return_value = 0
        with self.assertRaisesRegex(OSError, '遮挡'):
            self.target.capture()
        self.assertEqual(bitmap.call_count, 2)

    def test_zero_area_and_fully_transparent_do_not_hide_client(self):
        def opacity(hwnd, key, alpha, flags):
            flags._obj.value, alpha._obj.value = 2, 0
            return True
        self.u.GetLayeredWindowAttributes.side_effect = opacity
        self.u.GetWindow.side_effect = [91, 92, None]
        with patch.object(dock, '_rect', side_effect=[(8, 9, 0, 0), (0, 0, 2559, 1440)]):
            self.assertTrue(dock._visible(42, (0, 0, 1600, 900)))
        self.u.GetWindowRgn.assert_not_called()

    @patch.object(dock, '_bitmap')
    def test_hidden_or_resized_target_cannot_publish_frame(self, bitmap):
        with patch.object(dock, '_cloaked', return_value=True):
            with self.assertRaisesRegex(OSError, '桌面'):
                self.target.capture()
        self.u.IsIconic.return_value = 1
        with self.assertRaisesRegex(OSError, '还原'):
            self.target.capture()
        bitmap.assert_not_called()
        self.u.IsIconic.return_value = 0
        with patch.object(dock, '_rect', side_effect=[(0, 0, 1280, 720), (0, 0, 800, 450)]):
            with self.assertRaisesRegex(OSError, '变化'):
                self.target.capture()

    @patch.object(dock, '_bitmap', side_effect=OSError())
    @patch.object(dock, '_rect', return_value=(0, 0, 1280, 720))
    def test_failed_render_rechecks_identity_before_fallback(self, rect, bitmap):
        self.identity.side_effect = [(self.target._id, True), (self.target._id, False)]
        with self.assertRaisesRegex(OSError, '切换'):
            self.target.capture()
        bitmap.assert_called_once_with(42, rect.return_value, True)

    @patch.object(dock, '_rect', return_value=(0, 0, 640, 360))
    @patch.object(dock, '_bitmap')
    def test_full_content_crop_and_black_fallback(self, bitmap, rect):
        box = (6, 7, 8, 9)
        normal, black = Mock(), Mock()
        black.getpixel.return_value = (0, 0, 0)
        black.getbbox.return_value = None
        bitmap.return_value = normal
        self.assertIs(self.target.capture(box), normal.crop.return_value)
        normal.crop.assert_called_once_with(box)
        bitmap.assert_called_once_with(42, (0, 0, 640, 360), True)
        for failure in (black, OSError()):
            bitmap.side_effect = [failure, normal]
            self.assertIs(self.target.capture(box), normal)
            bitmap.assert_called_with(42, box, False)
        bitmap.side_effect = [black, black]
        with self.assertRaisesRegex(OSError, '窗口模式'):
            self.target.capture(box)

    @patch.object(dock, '_rect', return_value=(0, 0, 640, 360))
    @patch.object(dock, '_bitmap')
    def test_hung_capture_does_not_queue_more_requests(self, bitmap, rect):
        signal = threading.Event()
        def slow_failure(*args):
            signal.wait(2)
            raise OSError()
        bitmap.side_effect = slow_failure
        try:
            with self.assertRaisesRegex(OSError, '跳过'):
                self.target.capture((0, 0, 20, 30))
            with self.assertRaisesRegex(OSError, '等待'):
                self.target.capture((0, 0, 20, 30))
            self.assertEqual(bitmap.call_count, 1)
        finally:
            signal.set()
            self.target._pending.join(1)
        self.assertEqual(bitmap.call_count, 1)  # No fallback for an expired capture.

    def test_pixels_are_top_down_rgb_and_dc_is_released(self):
        try:
            import PIL
        except ImportError:
            self.skipTest('Pillow not installed')
        raw = (ct.c_ubyte * 8)(0, 0, 255, 0, 255, 0, 0, 0)
        def dib(hdc, header, usage, bits, section, offset):
            bits._obj.value = ct.addressof(raw)
            return 23
        self.g.CreateDIBSection.side_effect = dib
        image = dock._bitmap(42, (0, 0, 1, 2), True)
        self.u.PrintWindow.assert_called_once_with(42, self.g.CreateCompatibleDC.return_value, 3)
        self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(image.getpixel((0, 1)), (0, 0, 255))
        self.g.BitBlt.return_value = 0
        with self.assertRaises(OSError):
            dock._bitmap(42, (1, 2, 2, 4), False)
        self.assertEqual(self.g.DeleteObject.call_count, 2)
        self.assertEqual(self.g.DeleteDC.call_count, 2)
        self.assertEqual(self.u.ReleaseDC.call_count, 2)


if __name__ == '__main__':
    unittest.main()
