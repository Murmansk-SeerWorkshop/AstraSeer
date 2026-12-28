"""Read-only discovery. Only the native picker receives candidate window titles."""
import ctypes
from ctypes import wintypes as wt
import os
import re
import sys


_IGNORE_CLASSES = {
    'cabinetwclass', 'explorewclass', 'consolewindowclass', 'cascadia_hosting_window_class',
    'wechatmainwndforpc', 'weixinmainwndforpc', 'txguifoundation', 'notepad',
}
_IGNORE_TITLES = re.compile(
    r'看板|攻略|贴吧|百科|搜索|哔哩哔哩|记事本|资源管理器|聊天|微信|'
    r'astraseer|seer-pvp-ai|visual studio|pycharm|powershell|terminal|codex|chatgpt', re.I)
_ENGLISH = re.compile(r'seer(?:\.61\.com)?(?:\s*[-—–|]\s*(?:Google Chrome|Microsoft Edge|Mozilla Firefox))?', re.I)
_LAUNCHER = re.compile(r'登录器|登陆器|登入器|登錄器|啟動器|启动器|launcher', re.I)


def _kind(title, class_name):
    if class_name.lower() in _IGNORE_CLASSES or _IGNORE_TITLES.search(title):
        return None
    if '赛尔号' in title or '賽爾號' in title:
        return 'launcher' if _LAUNCHER.search(title) else 'game'
    if _ENGLISH.fullmatch(title.strip()):
        return 'game'
    return None


def _scan(on_game=None):
    """Count game windows separately from the launcher, which can stay open."""
    user = ctypes.WinDLL('user32', use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    user.EnumWindows.argtypes = [callback, wt.LPARAM]
    user.IsWindowVisible.argtypes = user.IsIconic.argtypes = [wt.HWND]
    user.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user.GetWindowTextW.argtypes = user.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    pid = wt.DWORD()
    title = ctypes.create_unicode_buffer(512)
    cls = ctypes.create_unicode_buffer(256)
    result = {'state': 'ok', 'count': 0, 'minimized': 0}

    @callback
    def visit(hwnd, _):
        if not user.IsWindowVisible(hwnd):
            return True
        if not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or pid.value == os.getpid():
            return True
        # A window may disappear mid-scan. Only use the buffers on success.
        if user.GetClassNameW(hwnd, cls, len(cls)) and user.GetWindowTextW(hwnd, title, len(title)):
            kind = _kind(title.value, cls.value)
            if kind == 'game':
                minimized = bool(user.IsIconic(hwnd))
                result['count'] += 1
                result['minimized'] += int(minimized)
                if on_game is not None:
                    on_game(hwnd, title.value, cls.value, minimized)
            elif kind == 'launcher':
                result['state'] = 'launcher'
        return True

    if not user.EnumWindows(visit, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    if result['count']:
        result['state'] = 'ok'
    return result


def detect():
    if sys.platform != 'win32':
        return {'state': 'unsupported', 'count': 0, 'minimized': 0}
    try:
        return _scan()
    except (OSError, AttributeError):
        return {'state': 'error', 'count': 0, 'minimized': 0}
