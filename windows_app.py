"""Native Windows dashboard with explicit web and offline compatibility modes."""
import argparse
import runpy
import sys

from liveboard import server
import start


# Only these bundled entry points may be invoked by the menu. Never treat the
# executable as a Python interpreter or run a script next to the executable.
TOOLS = {
    path: path[:-3].replace('/', '.') for path in (
        'legacy/play.py', 'legacy/learn.py', 'legacy/build_events.py', 'data/roster/import_roster.py',
        'replays/fit.py', 'replays/visible.py', 'replays/make_view.py',
        'replays/preview/extract.py', 'liveboard/server.py',
    )
}


def run_tool(args):
    if args == ['-m', 'unittest', '-v', *start.TESTS]:
        import unittest
        return unittest.main(module=None, argv=args[1:])
    if not args or args[0] not in TOOLS:
        raise SystemExit('未找到内置工具。')
    sys.argv = args
    if args[0] == 'liveboard/server.py':
        return server.main()
    runpy.run_module(TOOLS[args[0]], run_name='__main__', alter_sys=True)


def main():
    if sys.argv[1:2] == ['--tool']:
        return run_tool(sys.argv[2:])
    pvp = sys.argv[1:2] == ['--pvp']
    parser = argparse.ArgumentParser(description='赛尔号战局看板与离线练习，使用 --pvp 进入巅峰文字模拟器')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--menu', action='store_true', help='直接进入离线菜单')
    modes.add_argument('--web', action='store_true', help='使用原来的浏览器看板')
    parser.add_argument('--no-open', action='store_true', help='只启动网页服务，不打开浏览器')
    parser.add_argument('--port', type=int, default=0, help='本机看板端口，默认自动选择')
    args = parser.parse_args([] if pvp else None)
    if not (pvp or args.menu or args.web or args.no_open or args.port):
        from liveboard.desktop import run
        return run()
    if getattr(sys, 'frozen', False) and sys.stdout.isatty():
        import ctypes
        console = ctypes.windll.kernel32.GetConsoleWindow
        console.restype = ctypes.c_void_p
        hwnd = console()
        if hwnd:
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), 5)
    if pvp:
        from pvp.cli import main as play_pvp
        return play_pvp(sys.argv[2:])
    if args.menu:
        return start.main()
    with server.board(args.port, not args.no_open) as app:
        app.serve_forever()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        print('\n已退出。')
