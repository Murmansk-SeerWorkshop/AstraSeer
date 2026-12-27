"""Offscreen tests with a controllable, model-free inference backend."""
import importlib.util
import threading
import time
import unittest
import weakref
from unittest.mock import patch


class Backend:
    def __init__(self):
        self.loads, self.sessions, self.calls, self.threads = [], [], [], set()
        self.started = threading.Event()
        self.release = threading.Event()
        self.release.set()
        self.fail = None

    def load_predictor(self, path, *, calibration, view):
        self.threads.add(threading.get_ident())
        self.loads.append((path, calibration, view))
        if self.fail == 'load':
            raise ValueError('private path')
        return len(self.loads)

    def Timeline(self, predictor=None):
        self.sessions.append(predictor)
        backend = self

        class History:
            def sync(self, rows, *, mode):
                backend.threads.add(threading.get_ident())
                backend.calls.append((mode, rows))
                backend.started.set()
                if not backend.release.wait(3) or backend.fail == 'sync':
                    raise ValueError('private data')
                self.result = [dict(row=row) for row in rows]
                return self.result

        timeline = History()
        self.history = weakref.ref(timeline)
        return timeline

    def field_reports(self):
        self.threads.add(threading.get_ident())
        return [{'turn': 2}]


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'requires PySide6')
class OddsWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(['tests', '-platform', 'offscreen'])

    def setUp(self):
        from liveboard.odds_worker import OddsWorker
        self.backend = Backend()
        self.worker = OddsWorker(backend=self.backend)
        self.addCleanup(self.worker.deleteLater)
        self.addCleanup(self.backend.release.set)
        self.ready, self.failed = [], []
        self.worker.ready.connect(lambda n, rows: self.ready.append((n, rows, threading.get_ident())))
        self.worker.failed.connect(lambda n, error: self.failed.append((n, error)))

    def wait(self, done):
        end = time.monotonic() + 3
        while not done():
            self.assertLess(time.monotonic(), end, 'timeout waiting for odds worker')
            self.app.processEvents()
            time.sleep(.002)

    def submit(self, rows=None, mode='hud', session=1, **options):
        n = self.worker.submit(rows, mode=mode, session=session, **options)
        self.wait(lambda: any(r[0] == n for r in self.ready + self.failed))
        return n

    def test_cache_scope_and_model_free_snapshot_isolation(self):
        data = [{'nested': [1]}, {'nested': [2]}]
        n = self.submit(data)
        self.assertEqual(self.ready, [(n, [{'row': r} for r in data], threading.get_ident())])
        self.ready[0][1][0]['row']['nested'].clear()
        self.assertEqual(self.backend.history().result[0]['row']['nested'], [1])
        self.submit(data)
        self.submit(data, path='a')
        self.submit(data, path='a', session=2)
        self.submit(['round'], mode='text', path='a', session=2)
        self.submit(data, path='a', view='full', calibration='c')
        self.submit(data, path='a', view='full', calibration='c', reload=True)
        self.assertEqual(self.backend.loads, [('a', None, 'bars'), ('a', 'c', 'full'), ('a', 'c', 'full')])
        self.assertEqual(self.backend.sessions, [None, 1, 1, 1, 2, 3])
        self.assertEqual(len(self.backend.threads), 1)
        self.assertNotIn(threading.get_ident(), self.backend.threads)

    def test_busy_drops_intermediate_requests_and_keeps_pending_reload(self):
        self.backend.release.clear()

        def send(rows, **opts):
            return self.worker.submit(rows, mode='hud', session=1, path='a', **opts)

        first = send([])
        self.wait(self.backend.started.is_set)
        send([], reload=True)
        for i in range(25):
            send([{'turn': i}])
        latest = [{'value': [7]}]
        last = send(latest)
        self.assertGreater(last, first)
        latest[0]['value'].clear()
        self.backend.release.set()
        self.wait(lambda: self.ready)
        self.assertEqual(self.backend.calls, [('hud', []), ('hud', [{'value': [7]}])])
        self.assertEqual(self.backend.sessions, [1, 2])
        self.assertEqual([n for n, *_ in self.ready], [last])

    def test_cancel_forgets_running_and_queued_snapshots_then_resumes(self):
        self.backend.release.clear()
        self.worker.submit(['old'], mode='text', session=1)
        self.wait(self.backend.started.is_set)
        history = self.backend.history
        self.worker.submit(['queued'], mode='text', session=1)
        self.worker.cancel()
        self.backend.release.set()
        new = self.submit(['new'], mode='text')
        self.assertIsNone(history())
        self.assertEqual([n for n, *_ in self.ready], [new])
        self.assertEqual(self.backend.calls, [('text', ['old']), ('text', ['new'])])
        self.worker.cancel()
        self.wait(lambda: self.backend.history() is None)

    def test_failures_are_private_and_never_reuse_bad_instances(self):
        for failure in ('load', 'sync', None):
            self.backend.fail = failure
            self.submit([], path='private path')
        self.assertEqual(len(self.failed), 2)
        self.assertTrue(all(msg and 'private' not in msg for _, msg in self.failed))
        self.assertEqual(self.backend.sessions, [2, 3])
        self.assertEqual(len(self.ready), 1)

    def test_file_and_field_are_read_in_background_and_do_not_share_history(self):
        def load(path):
            self.assertEqual(path, 'a')
            self.backend.threads.add(threading.get_ident())
            return 'report', [{'turn': 1}]

        with patch('liveboard.odds_input.load_rows', load):
            self.submit('a', mode='file')
        self.submit(mode='field')
        self.assertEqual(self.backend.calls, [('report', [{'turn': 1}]), ('report', [{'turn': 2}])])
        self.assertEqual(self.backend.sessions, [None, None])
        self.assertNotIn(threading.get_ident(), self.backend.threads)

    def test_only_safe_file_errors_include_the_line_number(self):
        from liveboard.odds_input import InputError
        safe = '第 3 行 JSON 格式错误。'
        with patch('liveboard.odds_input.load_rows', side_effect=[InputError(safe), OSError('private')]):
            self.submit('private', mode='file')
            self.submit('private', mode='file')
        self.assertEqual(self.failed[0][1], safe)
        self.assertNotIn('private', self.failed[1][1])
        self.assertFalse(self.ready)

    def test_closing_while_busy_never_joins_or_publishes_to_a_deleted_parent(self):
        from PySide6.QtCore import QEvent, QObject
        from liveboard.odds_worker import OddsWorker
        owner = QObject()
        worker = OddsWorker(owner, backend=self.backend)
        self.backend.release.clear()
        worker.ready.connect(lambda *args: self.ready.append(args))
        worker.submit(['old'], mode='text', session=1)
        self.wait(self.backend.started.is_set)
        owner.deleteLater()
        start = time.monotonic()
        self.app.sendPostedEvents(owner, QEvent.Type.DeferredDelete)
        self.assertLess(time.monotonic() - start, 1)
        self.backend.release.set()
        self.wait(lambda: self.backend.history() is None)
        self.assertFalse(self.ready)
