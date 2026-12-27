"""Exercise the local HTTP handler and real HUD timeline without a screen or weights."""
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from liveboard import odds, server, web_odds


GAME = '0123456789abcdef' * 2
POINT = {'turn', 'win', 'draw', 'loss', 'calibrated', 'source', 'message'}


def row(turn, hp=857, pct=95.5):
    return dict(turn=turn, me=dict(name='帝皇之戎', hp=hp, max=957, source='ocr'),
                enemy=dict(name='天奔流·东辉', pct=pct, source='manual', id=4422))


class Probe:
    trained = True
    purpose = 'baseline'
    view = 'bars'

    def __init__(self):
        self.calls = []

    def predict(self, report, state):
        self.calls.append((report, state))
        total = (state or 0) + report['me']['hp']
        win = min(.8, total / 10000)
        return SimpleNamespace(win=win, draw=.1, loss=.9-win, calibrated=state is not None,
                               state=total, probabilities=[1.])


class WebOddsHTTP(unittest.TestCase):
    def setUp(self):
        self.net = Probe()
        self.bind(web_odds.WebOdds(self.net))

    def bind(self, backend):
        # Keep the actual factory and request handlers, replacing only the listening socket.
        engine = SimpleNamespace(label='', error='OCR 不可用', command=None)
        with patch.object(server, 'ThreadingHTTPServer', return_value=SimpleNamespace(server_port=49123)) as bind:
            self.app = server.make_server(engine, odds=backend)
        bind.assert_called_once_with(('127.0.0.1', 0), server.Handler)

    def request(self, body=None, *, code=200, path='/api/odds', headers=None, duplicate=None):
        method = 'GET' if body is None else 'POST'
        fields = {'Host': self.app.authority}
        if body is not None:
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode('utf8')
            fields.update({'Origin': 'http://' + self.app.authority, 'X-Hud-Key': self.app.key,
                           'Content-Type': 'application/json; charset=utf-8', 'Content-Length': len(body)})
        fields.update(headers or {})
        lines = [f'{method} {path} HTTP/1.0', *(f'{k}: {v}' for k, v in fields.items() if v is not None)]
        if duplicate:
            lines.append(f'{duplicate}: {fields[duplicate]}')
        raw = ('\r\n'.join(lines) + '\r\n\r\n').encode('ascii') + (body or b'')
        output = BytesIO()
        sock = SimpleNamespace(makefile=lambda *a: BytesIO(raw), settimeout=lambda n: None, sendall=output.write)
        with patch.object(server.windows, 'detect', return_value={'state': 'ok'}):
            server.Handler(sock, ('127.0.0.1', 54912), self.app)
        head, data = output.getvalue().split(b'\r\n\r\n', 1)
        self.assertEqual(int(head.split()[1]), code, data)
        self.assertIn(b'Cache-Control: no-store', head)
        self.assertIn(b'Content-Type: application/json', head)
        self.assertNotIn(b'Access-Control-Allow-Origin', head)
        result = json.loads(data)
        if method == 'POST':
            visible = json.dumps(result, ensure_ascii=False)
            for private in (self.app.key, GAME, '私密路径', '帝皇之戎', '天奔流·东辉'):
                self.assertNotIn(private, visible)
        return result

    def post(self, rows, game=GAME):
        result = self.request(dict(game=game, rows=rows))
        self.assertEqual(set(result), {'ready', 'message', 'points'})
        self.assertIs(type(result['ready']), bool)
        self.assertIsInstance(result['message'], str)
        for point in result['points']:
            self.assertEqual(set(point), POINT)
            self.assertIs(type(point['calibrated']), bool)
            self.assertIsInstance(point['message'], str)
        return result

    def test_info_and_prediction_expose_only_bars_and_public_odds(self):
        info = self.request(path='/api/info')
        self.assertEqual(info['key'], self.app.key)
        self.assertEqual(set(info['odds']), {'ready', 'message'})
        self.assertIs(info['odds']['ready'], True)
        self.assertIsInstance(info['odds']['message'], str)
        self.assertEqual(info['error'], 'OCR 不可用')
        result = self.post([row(1)])
        self.assertTrue(result['ready'])
        point, = result['points']
        self.assertEqual(self.net.calls, [(dict(turn=1, me=dict(uid=4950, hp=857, max=957),
                                               enemy=dict(uid=4422, pct=95.5)), None)])
        self.assertEqual((point['source'], point['calibrated']), ('baseline', False))
        self.assertAlmostEqual(point['win'], .0857)
        self.assertAlmostEqual(point['win'] + point['loss'] + point['draw'], 1)

    def test_only_same_origin_keyed_post_reaches_timeline(self):
        body = dict(game=GAME, rows=[row(1)])
        self.request(path='/api/info', headers={'Host': 'example.invalid'}, code=403)
        self.request(path='/api/odds', code=404)
        for key, value in (('Host', 'localhost:49123'), ('Origin', 'http://127.0.0.1:49124'),
                           ('Origin', 'https://' + self.app.authority), ('X-Hud-Key', 'invalid')):
            for supplied in (value, None):
                with self.subTest(key=key, value=supplied):
                    self.request(body, headers={key: supplied}, code=403)
        for key in ('Host', 'Origin', 'X-Hud-Key'):
            self.request(body, duplicate=key, code=403)
        self.request(body, path='/api/odds?game=' + GAME, code=403)
        self.assertFalse(self.net.calls)

    def test_size_type_encoding_and_duplicate_keys(self):
        self.assertEqual(web_odds.MAX_BYTES, 65536)
        for length in (None, -1, 'wrong', 0, web_odds.MAX_BYTES + 1):
            self.request(b'{}', headers={'Content-Length': length}, code=413)
        for mime in (None, 'text/plain', 'image/png', 'application/json; charset=utf-16'):
            self.request(b'{}', headers={'Content-Type': mime}, code=415)
        self.request(b'{}', duplicate='Content-Type', code=415)
        self.request(b'{}', duplicate='Content-Length', code=413)
        self.request(b'{}', headers={'Transfer-Encoding': 'chunked'}, code=413)
        self.request(b'{}', headers={'Content-Encoding': 'gzip'}, code=415)
        self.request(b'{}', headers={'Content-Length': 4}, code=400)
        for bad in (b'\xff', b'{', b'[' * 2000 + b']' * 2000,
                    ('{"game":"' + GAME + '","rows":[{"turn":1,"turn":2}]}').encode()):
            self.request(bad, code=400)
        self.assertFalse(self.net.calls)

    def test_invalid_or_post_decision_fields_reject_the_whole_batch(self):
        valid = row(2)
        for field in ('winner', 'phase', 'skills', 'mask', 'inventory', 'bench', 'enemy_bench',
                      'skill_events', 'damage_events', 'heal_events', 'item_events', 'status', 'source'):
            with self.subTest(field=field):
                self.request(dict(game=GAME, rows=[row(1), {**valid, field: None}]), code=400)
        for side, change in (
                ('me', dict(hp=True)), ('me', dict(hp=958)), ('me', dict(hp=1.5)),
                ('me', dict(max=0)), ('me', dict(max=100000)), ('me', dict(estimated=True)),
                ('me', dict(source='matched')), ('me', dict(name=None)), ('me', dict(id=False)),
                ('me', dict(name='名字\n')), ('me', dict(name='名'*33)), ('me', dict(id=100000)),
                ('me', dict(name='../weights.pt')), ('enemy', dict(name='/tmp/model.json')),
                ('enemy', dict(pct=True)), ('enemy', dict(pct=-.01)), ('enemy', dict(pct=100.01)),
                ('enemy', dict(pct=float('nan'))), ('enemy', dict(pct=float('inf'))),
                ('enemy', dict(hp=800)), ('enemy', dict(max=950)), ('enemy', dict(estimate={})),
                ('enemy', dict(source='demo')), ('enemy', dict(id=0)), ('enemy', dict(panel={}))):
            with self.subTest(side=side, change=change):
                bad = {**valid, side: {**valid[side], **change}}
                self.request(dict(game=GAME, rows=[row(1), bad]), code=400)
        self.assertFalse(self.net.calls)

    def test_game_turn_bounds_order_and_required_fields(self):
        for game in (None, 42, GAME.upper(), GAME[:-1], GAME + 'a', 'z'*32):
            self.request(dict(game=game, rows=[]), code=400)
        for body in ([], {}, dict(game=GAME), dict(rows=[]), dict(game=GAME, rows=[], path='私密路径')):
            self.request(body, code=400)
        for rows in (None, {}, [None], [dict(turn=True)], [row(0)], [row(51)], [row(1.0)],
                     [row(1), row(1)], [row(2), row(1)], [dict(turn=1, me=row(1)['me'])]):
            self.request(dict(game=GAME, rows=rows), code=400)
        self.assertFalse(self.net.calls)
        self.assertEqual(len(self.post([row(i) for i in range(1, 51)])['points']), 50)

    def test_unavailable_turns_conflicts_and_trial_pets_break_history(self):
        conflict = row(2)
        conflict['me']['id'] = 4422
        trial = row(2)
        trial['enemy'].update(id=2724, name='幻影蝶')
        for bad in (dict(turn=2), conflict, trial, row(2, hp=0), row(2, pct=0)):
            with self.subTest(bad=bad):
                self.post([])
                self.net.calls.clear()
                points = self.post([row(1), bad, row(3), row(5)])['points']
                self.assertEqual([p['turn'] for p in points], [1, 2, 3, 5])
                self.assertEqual([points[1][k] for k in ('win', 'draw', 'loss')], [None]*3)
                self.assertTrue(points[1]['message'])
                self.assertEqual([(r['turn'], s) for r, s in self.net.calls], [(1, None), (3, None), (5, None)])

    def test_baseline_coverage_gap_has_a_reason_and_can_be_corrected(self):
        self.net._train = frozenset((4950, 4422))
        self.bind(web_odds.WebOdds(self.net))
        for side in ('me', 'enemy'):
            with self.subTest(side=side):
                self.post([])
                self.net.calls.clear()
                missing = row(2)
                missing[side]['name'] = '柯尔霍德'
                if side == 'enemy':
                    missing[side]['id'] = 3432
                points = self.post([row(1), missing, row(3)])['points']
                self.assertEqual([s for _, s in self.net.calls], [None, None])
                self.assertEqual([p['win'] is None for p in points], [False, True, False])
                self.assertIn('模拟基线', points[1]['message'])
                self.assertIn('未覆盖', points[1]['message'])
                missing[side]['id'] = 4950
                issue = self.post([row(1), missing, row(3)])['points'][1]
                self.assertIsNone(issue['win'])
                self.assertNotIn('未覆盖', issue['message'])
                fixed = self.post([row(1), row(2), row(3)])['points']
                self.assertTrue(all(p['win'] is not None for p in fixed))
                self.assertEqual([s for _, s in self.net.calls[-2:]], [857, 1714])

    def test_invalid_bars_or_conflicting_identity_take_priority_over_coverage(self):
        self.net._train = frozenset((4950, 4422))
        self.bind(web_odds.WebOdds(self.net))
        rows = [row(1), row(2), row(3, hp=0), row(4, pct=0)]
        for reading in rows:
            reading['me'].update(name='柯尔霍德', id=3432)
        rows[0]['enemy'].update(name='幻影蝶', id=2724)
        rows[1]['enemy']['id'] = 4950
        points = self.post(rows)['points']
        self.assertEqual(len(points), 4)
        for point in points:
            self.assertIsNone(point['win'])
            self.assertNotIn('未覆盖', point['message'])
        self.assertFalse(self.net.calls)

    def test_corrections_reuse_only_the_unchanged_prefix_and_reset_across_games(self):
        rows = [row(1, 900), row(2, 750), row(3, 660)]
        first = self.post(rows)
        self.assertTrue(first['points'][1]['calibrated'])
        self.assertEqual(self.post(rows), first)
        self.assertEqual(len(self.net.calls), 3)
        rows[1]['me']['hp'] = 700
        fixed = self.post(rows)
        self.assertEqual(fixed['points'][0], first['points'][0])
        self.assertNotEqual(fixed['points'][2], first['points'][2])
        self.assertEqual([s for _, s in self.net.calls], [None, 900, 1650, 900, 1600])
        self.post(rows[:1], 'f' * 32)
        self.assertEqual(self.post(rows), fixed)
        self.assertEqual(self.post([])['points'], [])
        self.post(rows[:1], 'f' * 32)
        self.post(rows[:1])
        self.assertEqual([s for _, s in self.net.calls[5:]], [None, None])

    def test_game_limit_evicts_only_the_least_recent_history(self):
        for key in '01230401':
            self.post([row(1)], key * 32)
        self.assertEqual(len(self.net.calls), 6)

    def test_invalid_predictions_discard_only_the_failed_game(self):
        for win in (float('nan'), .96):
            with self.subTest(win=win):
                self.bind(web_odds.WebOdds(self.net))
                self.net.calls.clear()
                self.post([row(1)])
                self.post([row(1)], 'a' * 32)
                invalid = SimpleNamespace(win=win, draw=.05, loss=.1, state=12, calibrated=True)
                with patch.object(self.net, 'predict', return_value=invalid):
                    bad = self.post([row(1), row(2)])
                self.assertFalse(bad['ready'])
                self.assertEqual(bad['points'], [])
                self.post([row(1), row(2)], 'a' * 32)
                self.post([row(1), row(2)])
                self.assertEqual([s for _, s in self.net.calls], [None, None, 857, None, 857])

    def test_private_readings_are_not_logged_or_written(self):
        writes = []
        logs = StringIO()

        def read_only(path, mode='r', *args, **kwargs):
            if any(flag in mode for flag in 'wax+'):
                writes.append(path)
                raise OSError('禁止写入')
            return original(path, mode, *args, **kwargs)

        original = open
        unknown = row(2)
        unknown['enemy']['name'] = '私密路径'
        with patch('builtins.open', read_only), patch('io.open', read_only), \
                redirect_stderr(logs), redirect_stdout(logs):
            first, second = self.post([row(1), unknown])['points']
            self.post([])
        self.assertIsNotNone(first['win'])
        self.assertIsNone(second['win'])
        self.assertFalse(writes)
        self.assertEqual(logs.getvalue(), '')

    def test_default_factory_and_frozen_app_keep_info_in_sync(self):
        with patch.object(web_odds, 'load', return_value=web_odds.WebOdds(self.net)) as load:
            self.bind(None)
            self.assertTrue(self.request(path='/api/info')['odds']['ready'])
            load.assert_called_once_with()
        injected = web_odds.WebOdds(self.net)
        with patch.object(sys, 'frozen', True, create=True):
            self.bind(injected)
            self.assertFalse(self.request(path='/api/info')['odds']['ready'])
            self.assertEqual(self.post([row(1)])['points'], [])
        self.assertFalse(self.net.calls)

    def test_no_model_and_inference_failure_reveal_nothing(self):
        for backend in (web_odds.WebOdds(), web_odds.WebOdds(self.net)):
            self.bind(backend)
            logs = StringIO()
            with patch.object(self.net, 'predict', side_effect=RuntimeError('私密路径')), \
                    redirect_stdout(logs), redirect_stderr(logs):
                result = self.post([row(1)])
                self.request(dict(game=GAME, rows=[dict(turn=1, secret='私密路径')]), code=400)
            self.assertFalse(result['ready'])
            self.assertTrue(result['message'])
            self.assertEqual(result['points'], [])
            self.assertNotIn('私密路径', logs.getvalue())


class ModelLoading(unittest.TestCase):
    def test_only_deployable_bar_models_are_enabled(self):
        probe = Probe()
        for purpose, view, trained in (('training', 'full', True), ('smoke', 'bars', True),
                                       ('baseline', 'bars', False)):
            probe.purpose, probe.view, probe.trained = purpose, view, trained
            self.assertFalse(web_odds.WebOdds(probe).info()['ready'])
        probe.purpose, probe.view, probe.trained = 'training', 'bars', True
        result = web_odds.WebOdds(probe).sync(GAME, [row(1)])
        self.assertTrue(result['ready'])
        self.assertEqual(result['points'][0]['source'], 'model')

    def test_default_fixed_json_or_explicit_bars_model(self):
        path = Path(__file__).resolve().parents[2] / '.cache' / 'prior' / 'bars.json'
        self.assertEqual(web_odds.DEFAULT_MODEL, path)
        with patch.object(Path, 'is_file', return_value=True), patch.object(Path, 'is_symlink', return_value=False), \
                patch.object(Path, 'resolve', lambda p, **kwargs: p), \
                patch.object(odds, 'load_predictor', return_value=Probe()) as load:
            self.assertTrue(web_odds.load().info()['ready'])
            load.assert_called_once_with(path, view='bars')
            load.reset_mock()
            explicit = path.with_name('explicit.pt')
            self.assertTrue(web_odds.load(explicit).info()['ready'])
            load.assert_called_once_with(explicit, view='bars')

    def test_auto_loading_refuses_redirected_json_or_parent_directories(self):
        path = web_odds.DEFAULT_MODEL
        for link in (path, path.parent, path.parent.parent):
            target = link.with_name('other.pt' if link == path else 'other')

            def resolve(p, **kwargs):
                return target / p.relative_to(link) if p.is_relative_to(link) else p

            with self.subTest(link=link.name), patch.object(Path, 'is_file', return_value=True), \
                    patch.object(Path, 'is_symlink', lambda p: p == link), \
                    patch.object(Path, 'resolve', resolve), patch.object(odds, 'load_predictor') as load:
                self.assertFalse(web_odds.load().info()['ready'])
                load.assert_not_called()

    def test_disabled_missing_frozen_or_missing_dependency_does_not_load(self):
        with patch.object(odds, 'load_predictor') as load:
            with patch.object(Path, 'is_file', return_value=False):
                self.assertFalse(web_odds.load().info()['ready'])
            self.assertFalse(web_odds.load('chosen.pt', enabled=False).info()['ready'])
            with patch.object(sys, 'frozen', True, create=True):
                self.assertFalse(web_odds.load('chosen.pt').info()['ready'])
                self.assertFalse(web_odds.WebOdds(Probe()).info()['ready'])
            with patch.object(web_odds, 'import_module', side_effect=ImportError('私密路径')):
                info = web_odds.load('chosen.pt').info()
                self.assertFalse(info['ready'])
                self.assertNotIn('私密路径', info['message'])
            load.assert_not_called()
