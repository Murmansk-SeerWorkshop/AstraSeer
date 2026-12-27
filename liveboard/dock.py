"""Place a real, independent game window in the board's opening (physical pixels)."""
import ctypes as ct
from concurrent.futures import Future
from ctypes import wintypes as wt
from contextlib import contextmanager
from functools import lru_cache
import os
import struct
import sys
import threading

from . import windows


def candidates():
    """Native picker only. No handles or titles are sent to the web UI."""
    if sys.platform != 'win32':
        return []
    found = []

    def add(hwnd, title, cls, minimized):
        found.append((minimized, cls != 'UnityWndClass', hwnd, title))

    windows._scan(add)
    return [dict(hwnd=h, title=t, minimized=m) for m, _, h, t in sorted(found)]


class _Placement(ct.Structure):
    _fields_ = [('length', wt.UINT), ('flags', wt.UINT), ('show', wt.UINT),
                ('min', wt.POINT), ('max', wt.POINT), ('normal', wt.RECT)]


@lru_cache(maxsize=1)
def _api():
    if sys.platform != 'win32':
        raise OSError('窗口停靠需要 Windows。')
    u, g, dwm = (ct.WinDLL(lib, use_last_error=True) for lib in ('user32', 'gdi32', 'dwmapi'))
    h, i, p = wt.HANDLE, ct.c_int, ct.c_void_p
    # Handles and pointers cannot use ctypes' default 32-bit int conversion.
    for f, restype, *args in (
        (u.GetClassNameW, i, h, wt.LPWSTR, i), (u.GetWindowTextW, i, h, wt.LPWSTR, i),
        (u.GetWindowThreadProcessId, wt.DWORD, h, p),
        (u.GetForegroundWindow, h), (u.GetWindowLongW, ct.c_long, h, i),
        (u.WindowFromPoint, h, wt.POINT), (u.GetAncestor, h, h, wt.UINT),
        (u.IsIconic, i, h), (u.IsZoomed, i, h), (u.IsWindowVisible, i, h),
        (u.IsHungAppWindow, i, h), (u.GetWindowRect, i, h, p), (u.GetClientRect, i, h, p),
        (u.GetWindowPlacement, i, h, p), (u.SetWindowPlacement, i, h, p),
        (u.SetWindowPos, i, h, h, i, i, i, i, wt.UINT),
        (u.GetWindowRgn, i, h, h), (u.ClientToScreen, i, h, p),
        (u.GetLayeredWindowAttributes, i, h, p, p, p),
        (u.GetWindow, h, h, wt.UINT), (u.SetThreadDpiAwarenessContext, h, h),
        (u.PrintWindow, i, h, h, wt.UINT),
        (u.GetDC, h, h), (u.ReleaseDC, i, h, h),
        (dwm.DwmGetWindowAttribute, ct.c_long, h, wt.DWORD, p, wt.DWORD),
        (g.CreateRectRgn, h, i, i, i, i), (g.RectInRegion, i, h, p),
        (g.CreateCompatibleDC, h, h), (g.DeleteDC, i, h),
        (g.CreateDIBSection, h, h, ct.c_char_p, wt.UINT, p, h, wt.DWORD),
        (g.SelectObject, h, h, h), (g.DeleteObject, i, h),
        (g.BitBlt, i, h, i, i, i, i, h, i, i, wt.DWORD),
    ):
        f.argtypes, f.restype = args, restype
    return u, g, dwm


@contextmanager
def _physical():
    u = _api()[0]
    old = u.SetThreadDpiAwarenessContext(-4)  # PER_MONITOR_AWARE_V2
    try:
        yield u
    finally:
        if old:
            u.SetThreadDpiAwarenessContext(old)


def _check(ok):
    if not ok:
        raise OSError('无法访问游戏窗口，请检查窗口状态与权限。')
    return ok


def _identity(hwnd):
    u = _api()[0]
    cls, title = ct.create_unicode_buffer(256), ct.create_unicode_buffer(512)
    pid = wt.DWORD()
    tid = u.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    if not tid or pid.value == os.getpid() or not u.GetClassNameW(hwnd, cls, len(cls)):
        return None, False
    game = u.GetWindowTextW(hwnd, title, len(title)) and windows._kind(title.value, cls.value) == 'game'
    return (pid.value, tid, cls.value), bool(game)


def _rect(hwnd, client=False):
    u = _api()[0]
    r = wt.RECT()
    _check((u.GetClientRect if client else u.GetWindowRect)(hwnd, ct.byref(r)))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def _fit(outer, client, target, preserve_size=False):
    x, y, w, h = target
    cw, ch = client[2:]
    if cw <= 0 or ch <= 0:
        raise WindowUnavailable('等待游戏窗口恢复正常大小。')
    bw, bh = outer[2] - cw, outer[3] - ch
    # Preserve the client's aspect ratio, excluding the title bar and resize borders.
    scale = min((w - bw) / cw, (h - bh) / ch)
    if preserve_size:
        scale = min(1, scale)
    width, height = round(cw * scale), round(ch * scale)
    if width < 320 or height < 180:
        raise OSError('游戏区域过小，请放大看板。')
    return x, y, width + bw, height + bh


def _cloaked(hwnd):
    # DWMWA_CLOAKED includes windows hidden on another virtual desktop.
    flags = wt.DWORD()
    return (_api()[2].DwmGetWindowAttribute(hwnd, 14, ct.byref(flags), ct.sizeof(flags)) == 0
            and bool(flags.value))


def _transparent(hwnd):
    alpha, flags = ct.c_ubyte(), wt.DWORD()
    return (_api()[0].GetLayeredWindowAttributes(hwnd, None, ct.byref(alpha), ct.byref(flags))
            and flags.value & 2 and not alpha.value)  # LWA_ALPHA, constant opacity zero


def _visible(hwnd, box):
    """Require an unobstructed client area for the BitBlt fallback only."""
    u, g, _ = _api()
    pt = wt.POINT()
    _check(u.ClientToScreen(hwnd, ct.byref(pt)))
    l, t, r, b = (v + off for v, off in zip(box, (pt.x, pt.y, pt.x, pt.y)))
    if _cloaked(hwnd):
        return False
    other = hwnd
    seen = set()
    while True:
        other = u.GetWindow(other, 3)  # GW_HWNDPREV, towards the front
        if not other:
            return True
        if other in seen or len(seen) > 512:
            return False
        seen.add(other)
        if not u.IsWindowVisible(other) or u.IsIconic(other):
            continue
        x, y, w, h = _rect(other)
        if w <= 0 or h <= 0 or x >= r or y >= b or x + w <= l or y + h <= t:
            continue
        if _cloaked(other) or _transparent(other):
            continue
        region = _check(g.CreateRectRgn(0, 0, 0, 0))
        try:
            local = wt.RECT(l-x, t-y, r-x, b-y)
            if not u.GetWindowRgn(other, region) or g.RectInRegion(region, ct.byref(local)):
                return False
        finally:
            g.DeleteObject(region)


def _bitmap(hwnd, box, render):
    """Read only the selected client window. Never use a desktop DC."""
    from PIL import Image
    u, g, _ = _api()
    x, y, right, bottom = box
    w, h = right - x, bottom - y
    header = struct.pack('<IiiHHIIiiII', 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ct.c_void_p()
    src = _check(u.GetDC(hwnd))
    dst = bmp = old = None
    try:
        dst = _check(g.CreateCompatibleDC(src))
        bmp = _check(g.CreateDIBSection(src, header, 0, ct.byref(bits), None, 0))
        old = _check(g.SelectObject(dst, bmp))
        if render:
            # A client DC alone can contain stale GDI pixels for a DXGI swap chain.
            _check(u.PrintWindow(hwnd, dst, 3))  # PW_CLIENTONLY | PW_RENDERFULLCONTENT
        else:
            _check(g.BitBlt(dst, 0, 0, w, h, src, x, y, 0x00CC0020))  # SRCCOPY
        _check(g.GdiFlush())
        raw = (ct.c_ubyte * (4*w*h)).from_address(bits.value)
        return Image.frombytes('RGB', (w, h), raw, 'raw', 'BGRX')
    finally:
        if old:
            g.SelectObject(dst, old)
        if bmp:
            g.DeleteObject(bmp)
        if dst:
            g.DeleteDC(dst)
        u.ReleaseDC(hwnd, src)


def _pixels(hwnd, box, whole, validate):
    # PrintWindow renders only the selected client, even under a transparent
    # overlay. Its output starts at (0, 0) regardless of the requested ROI.
    try:
        image = _bitmap(hwnd, whole, True)
        if image.getpixel((0, 0)) != (0, 0, 0) or image.getbbox():
            return image if box == whole else image.crop(box)
    except OSError:
        pass
    # A client DC can contain stale pixels when covered. Recheck the target
    # after a slow/failed PrintWindow and guard both sides of the copy.
    validate()
    if not _visible(hwnd, box):
        raise OSError('游戏未返回画面，备用采集需要无遮挡。请将游戏切到前台。')
    image = _bitmap(hwnd, box, False)
    if not _visible(hwnd, box):
        raise OSError('备用采集时窗口被遮挡，跳过本帧。')
    if image.getpixel((0, 0)) == (0, 0, 0) and not image.getbbox():
        raise OSError('未取得游戏画面，请切换到窗口模式。')
    return image


class WindowUnavailable(OSError):
    """Temporary state. Keep the original placement so monitoring can resume."""


def _tray_on_top(u, board):
    """Explorer can re-raise the taskbar *after* the foreground changes."""
    try:
        x, y, w, h = _rect(board)
    except OSError:
        return False
    if min(w, h) <= 0:
        return False
    hit = u.WindowFromPoint(wt.POINT(x + w // 2, y + h - 5))
    if not hit or hit == board:
        return False
    root = u.GetAncestor(hit, 2)  # GA_ROOT
    if not root or root == board:
        return False
    cls = ct.create_unicode_buffer(128)
    return (u.GetClassNameW(root, cls, len(cls)) and
            cls.value in ('Shell_TrayWnd', 'Shell_SecondaryTrayWnd'))


class FullscreenCover:
    """Raise only our masked board while the game or board has focus."""
    # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
    _flags = 0x213

    def __init__(self):
        self._pinned = self._focus = None

    def release(self):
        if self._pinned:
            u = _api()[0]
            if not u.SetWindowPos(self._pinned, -2, 0, 0, 0, 0, self._flags):
                return
            self._pinned = self._focus = None

    def sync(self, board, game):
        u = _api()[0]
        if self._pinned and self._pinned != board:
            self.release()
            if self._pinned:
                return
        focus = u.GetForegroundWindow()
        if (not board or not game or focus not in (board, game) or
                any(u.IsIconic(h) or not u.IsWindowVisible(h) for h in (board, game))):
            self.release()
            return
        if not self._pinned and u.GetWindowLongW(board, -20) & 8:  # WS_EX_TOPMOST
            return  # Not ours to undo.
        if focus == self._focus and not _tray_on_top(u, board):
            return
        if u.SetWindowPos(board, -1, 0, 0, 0, 0, self._flags):
            self._pinned, self._focus = board, focus


class Dock:
    """Non-owning placement. Call restore on disconnect, close or setup failure."""
    def __init__(self, hwnd):
        self.hwnd = int(hwnd)
        self._lock = threading.Lock()
        self._saved = None
        self._pending = None
        self._last_size = None
        self._id, game = _identity(self.hwnd)
        if not game:
            raise OSError('请选择赛尔号游戏窗口。')

    def alive(self):
        return _identity(self.hwnd) == (self._id, True)

    def _ready(self, u):
        if not self.alive():
            raise OSError('游戏窗口已关闭或已切换标签。')
        if u.IsIconic(self.hwnd) or not u.IsWindowVisible(self.hwnd):
            raise WindowUnavailable('请还原游戏窗口，看板会自动恢复。')
        if _cloaked(self.hwnd):
            raise WindowUnavailable('请切回游戏所在的桌面。')
        if u.IsHungAppWindow(self.hwnd):
            raise WindowUnavailable('游戏窗口暂时没有响应。')

    def place(self, x, y, w, h, *, preserve_size=False):
        with self._lock, _physical() as u:
            hwnd = self.hwnd
            self._ready(u)
            if self._saved is None:
                saved = _Placement(length=ct.sizeof(_Placement))
                _check(u.GetWindowPlacement(hwnd, ct.byref(saved)))
                self._saved = saved
            if u.IsZoomed(hwnd):
                normal = _Placement.from_buffer_copy(self._saved)
                normal.show = 4  # SW_SHOWNOACTIVATE
                _check(u.SetWindowPlacement(hwnd, ct.byref(normal)))
            target = _fit(_rect(hwnd), _rect(hwnd, True), (x, y, w, h), preserve_size)
            # HWND_TOP, SWP_NOACTIVATE | SWP_NOOWNERZORDER. Never change styles or parent.
            _check(u.SetWindowPos(hwnd, None, *target, 0x0010 | 0x0200))
            return _rect(hwnd)

    def bounds(self):
        return self.geometry()[0]

    def geometry(self):
        """Read physical dimensions without blocking the UI on PrintWindow."""
        with _physical() as u:
            self._ready(u)
            outer = _rect(self.hwnd)
            size = _rect(self.hwnd, True)[2:]
            if min(size) <= 0:
                raise WindowUnavailable('等待游戏窗口恢复正常大小。')
            return outer, size

    def _snapshot(self, box, client):
        # PrintWindow is synchronous and may block on a nonresponsive game.
        # Allow only one outstanding request and never publish a late frame.
        if self._pending is not None and self._pending.is_alive():
            raise OSError('正在等待游戏窗口响应。')
        result = Future()
        expired = threading.Event()

        def read():
            try:
                with _physical() as u:
                    def validate():
                        if expired.is_set():
                            raise OSError('已跳过超时的采集。')
                        self._ready(u)
                        if _rect(self.hwnd, True) != client:
                            raise OSError('窗口正在变化，跳过本帧。')

                    image = _pixels(self.hwnd, box, client, validate)
                    validate()
                    result.set_result(image)
            except Exception as error:
                result.set_exception(error)

        self._pending = threading.Thread(target=read, daemon=True)
        self._pending.start()
        self._pending.join(timeout=.25)
        if not result.done():
            expired.set()
            raise OSError('游戏窗口响应较慢，已跳过本帧。')
        return result.result()

    def capture(self, roi=None):
        with self._lock, _physical() as u:
            self._ready(u)
            client = _rect(self.hwnd, True)
            _, _, w, h = client
            box = tuple(map(int, roi)) if roi is not None else (0, 0, w, h)
            l, t, r, b = box
            if not (0 <= l < r <= w and 0 <= t < b <= h):
                raise OSError('采集区域超出游戏窗口。')
            image = self._snapshot(box, client)
            if roi is None:
                # PrintWindow can render only the old extent into a larger
                # bitmap even after GetClientRect is stable. That partial HUD
                # can still yield a valid turn and our HP, but no opponent.
                old = self._last_size
                if old and (w > old[0] or h > old[1]):
                    visible = image.getbbox()
                    if visible and visible[2:] == (min(w,old[0]), min(h,old[1])):
                        raise WindowUnavailable('窗口正在重绘，跳过本帧。')
                self._last_size = w,h
            return image

    def restore(self):
        with self._lock:
            if self._saved is None:
                return
            with _physical() as u:
                # A browser tab can change without invalidating the original placement.
                if _identity(self.hwnd)[0] == self._id:
                    _check(u.SetWindowPlacement(self.hwnd, ct.byref(self._saved)))
                self._saved = None
