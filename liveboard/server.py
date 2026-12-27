"""Loopback-only local HUD server. Static assets are explicitly allowlisted."""
import argparse
from contextlib import contextmanager
import csv
import io
import json
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not __package__:
    # Support python liveboard/server.py as well as python -m liveboard.server.
    sys.path.insert(0, str(HERE.parent))
from liveboard import reader, web_odds, windows

ASSETS = {'/': 'index.html', '/style.css': 'style.css', '/app.js': 'app.js',
          '/model.js': 'model.js', '/vision.js': 'vision.js', '/mark.svg': 'mark.svg'}
MIME = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml'}
MAX_BYTES = 4 * 1024 * 1024
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
_UTF8_JSON = re.compile(r'application/json(?:[ \t]*;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|"utf-8"))?[ \t]*',
                        re.ASCII | re.IGNORECASE)


def is_montage(data):
    return (33 <= len(data) <= MAX_BYTES
            and data[:16] == b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR'
            and struct.unpack('>II', data[16:24]) == (reader.WIDTH, reader.HEIGHT))


class Engine:
    def __init__(self, scratch):
        self.lock = threading.Lock()
        self.ready = False
        self.command = None
        self.label = ''
        self.error = ''
        if sys.platform == 'darwin' and shutil.which('clang'):
            exe = Path(scratch) / 'hud-vision'
            command = ['clang', '-O2', '-fobjc-arc', '-framework', 'Foundation', '-framework',
                       'Vision', str(HERE / 'vision.m'), '-o', str(exe)]
            try:
                subprocess.run(command, check=True, capture_output=True, timeout=60)
                self.command = [str(exe)]
                self.label = 'Apple Vision'
                return
            except (OSError, subprocess.SubprocessError):
                self.error = '无法编译 Vision，请检查 Xcode 命令行工具。'
        if sys.platform == 'win32':
            helper = (HERE if getattr(sys, 'frozen', False) else HERE.parent / 'build' / 'ocr') / 'WindowsOCR.exe'
            if helper.is_file():
                try:
                    subprocess.run([str(helper), '--check'], check=True, capture_output=True,
                                   creationflags=NO_WINDOW, timeout=8)
                    self.command = [str(helper)]
                    self.label = 'Windows OCR'
                    return
                except (OSError, subprocess.SubprocessError):
                    self.error = '请安装 Windows 简体中文 OCR 语言包，或使用带 chi_sim、eng 的 Tesseract。'
        if shutil.which('tesseract'):
            try:
                langs = subprocess.check_output(['tesseract', '--list-langs'], timeout=8,
                                                 creationflags=NO_WINDOW, stderr=subprocess.STDOUT).decode('utf8', 'replace').splitlines()
                if {'chi_sim', 'eng'} <= set(langs):
                    self.command = ['tesseract', 'stdin', 'stdout', '-l', 'chi_sim+eng', '--psm', '11', 'tsv']
                    self.label = 'Tesseract'
                    self.error = ''
                    return
            except (OSError, subprocess.SubprocessError):
                pass
        if not self.error:
            self.error = ('需要 Apple 命令行开发工具或含简体中文及英文的 Tesseract。'
                          if sys.platform == 'darwin' else '未检测到带 chi_sim、eng 语言包的 Tesseract。')

    def recognize(self, data):
        proc = subprocess.run(self.command, input=data, capture_output=True, creationflags=NO_WINDOW,
                              timeout=12 if self.ready else 60, check=True)
        self.ready = True
        if self.label in ('Apple Vision', 'Windows OCR'):
            return json.loads(proc.stdout)
        return parse_tsv(proc.stdout.decode('utf8'))


def parse_tsv(text):
    lines = []
    for row in csv.DictReader(io.StringIO(text), delimiter='\t', quoting=csv.QUOTE_NONE):
        if row.get('text') and row.get('level') == '5':
            lines.append({'x': int(row['left']) / reader.WIDTH, 'y': int(row['top']) / reader.HEIGHT,
                          'w': int(row['width']) / reader.WIDTH, 'h': int(row['height']) / reader.HEIGHT,
                          'text': row['text']})
    return lines


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(65)

    def log_message(self, fmt, *args):
        # Avoid logging OCR payloads or local file names.
        pass

    def reply(self, code, data, kind='application/json'):
        if isinstance(data, dict):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf8')
        self.send_response(code)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Permissions-Policy', 'camera=(), microphone=(), display-capture=(self)')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; connect-src 'self'; img-src 'self' data: blob:; "
                         "script-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionError, TimeoutError):
            pass

    def host_ok(self):
        return self.headers.get_all('Host') == [self.server.authority]

    def odds(self):
        return getattr(self.server, 'odds', None) or web_odds.WebOdds()

    def do_GET(self):
        if not self.host_ok():
            return self.reply(403, {'error': '仅支持本机访问。'})
        if self.path == '/api/window':
            return self.reply(200, windows.detect())
        if self.path == '/api/info':
            return self.reply(200, {'engine': self.server.engine.label, 'error': self.server.engine.error,
                                    'odds': self.odds().info(),
                                    'gameWindow': windows.detect(), 'key': self.server.key, 'roster': list(reader.roster())})
        if self.path not in ASSETS:
            return self.reply(404, {'error': '无此资源。'})
        asset = HERE / 'web' / ASSETS[self.path]
        return self.reply(200, asset.read_bytes(), MIME[asset.suffix])

    def post_odds(self):
        lengths = self.headers.get_all('Content-Length', [])
        if (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal()
                or len(lengths[0]) > 6 or not 1 <= int(lengths[0]) <= web_odds.MAX_BYTES
                or 'Transfer-Encoding' in self.headers):
            return self.reply(413, {'error': '胜率读数长度不合法。'})
        types = self.headers.get_all('Content-Type', [])
        if len(types) != 1 or not _UTF8_JSON.fullmatch(types[0]) or 'Content-Encoding' in self.headers:
            return self.reply(415, {'error': '仅接收 UTF-8 JSON 读数。'})
        size = int(lengths[0])
        try:
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError
            game, rows = web_odds.decode(raw)
        except (ValueError, RecursionError, OSError):
            return self.reply(400, {'error': '请检查回合顺序和双方血条读数。'})
        return self.reply(200, self.odds().sync(game, rows))

    def do_POST(self):
        if (not self.host_ok() or self.path not in ('/api/read', '/api/odds') or
                self.headers.get_all('Origin') != ['http://' + self.server.authority] or
                self.headers.get_all('X-Hud-Key') != [self.server.key]):
            return self.reply(403, {'error': '请在本机看板中操作。'})
        if self.path == '/api/odds':
            return self.post_odds()
        try:
            size = int(self.headers.get('Content-Length', ''))
        except ValueError:
            size = 0
        if not 33 <= size <= MAX_BYTES:
            return self.reply(413, {'error': '图块长度不合法。'})
        if self.headers.get_content_type() != 'image/png':
            return self.reply(415, {'error': '仅接收本地 PNG 识别区域。'})
        engine = self.server.engine
        if not engine.command:
            return self.reply(503, {'error': engine.error})
        if not engine.lock.acquire(blocking=False):
            return self.reply(429, {'error': '识别器正忙，请关闭多余的看板或稍后再试。'})
        try:
            data = self.rfile.read(size)
            if len(data) != size or not is_montage(data):
                return self.reply(400, {'error': '请使用看板生成的识别区域。'})
            start = time.monotonic()
            try:
                parsed = reader.decode(engine.recognize(data))
            except subprocess.TimeoutExpired:
                return self.reply(504, {'error': '本机 OCR 在限定时间内没有响应，请重新识别。'})
            except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as exc:
                print('本机 OCR 异常', type(exc).__name__, getattr(exc, 'returncode', ''), flush=True)
                return self.reply(422, {'error': '本机 OCR 运行失败，请检查系统语言支持或重新启动看板。'})
            parsed['ms'] = round((time.monotonic() - start) * 1000)
            self.reply(200, parsed)
        finally:
            engine.lock.release()


def make_server(engine, port=0, *, odds=None):
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.authority = '127.0.0.1:' + str(server.server_port)
    server.engine = engine
    server.odds = web_odds.load() if odds is None or getattr(sys, 'frozen', False) else odds
    server.key = secrets.token_urlsafe(24)
    return server


@contextmanager
def board(port=0, open_browser=True, *, odds_model=None, no_odds=False):
    game = windows.detect()
    if game['state'] == 'ok':
        print(f"检测到 {game['count']} 个赛尔号候选窗口，其中 {game['minimized']} 个已最小化。"
              if game['count'] else '暂未检测到赛尔号窗口。打开游戏后，看板欢迎页会自动重试。', flush=True)
    elif game['state'] == 'launcher':
        print('已检测到赛尔号登录器，等待游戏窗口。', flush=True)
    elif game['state'] == 'error':
        print('窗口检测暂不可用，仍可在看板手动选择。', flush=True)
    with tempfile.TemporaryDirectory(prefix='liveboard-') as scratch:
        engine = Engine(scratch)
        reader.roster()
        odds = web_odds.load(odds_model, enabled=not no_odds)
        with make_server(engine, port, odds=odds) as server:
            url = 'http://' + server.authority + '/'
            print('战局看板 ·', engine.label or engine.error, flush=True)
            print('浏览器打开', url, flush=True)
            print('选择窗口后才会读取画面。关闭页面结束共享，终端按 Ctrl+C 停止服务。', flush=True)
            if open_browser:
                webbrowser.open(url)
            yield server


def main():
    parser = argparse.ArgumentParser(description='在本机浏览器中启动战局看板')
    parser.add_argument('--port', type=int, default=0, help='默认自动选择空闲端口')
    parser.add_argument('--no-open', action='store_true', help='只打印网址')
    models = parser.add_mutually_exclusive_group()
    models.add_argument('--odds-model', type=Path, help='本地血条基线 .json 或可信模型 .pt')
    models.add_argument('--no-odds', action='store_true', help='关闭胜率估计')
    args = parser.parse_args()
    with board(args.port, not args.no_open, odds_model=args.odds_model, no_odds=args.no_odds) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print('\n已停止本地识别服务。')


if __name__ == '__main__':
    main()
