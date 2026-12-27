"""Single-flight local odds analysis. Only the GUI thread touches Qt."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import local

from PySide6.QtCore import QObject, QTimer, Signal, Slot

MODEL_ERROR = '模型加载失败，请核对权重类型、校准文件和运行依赖后恢复预测。'


class _Analysis(local):
    """Owned by the inference thread. Never return the timeline's mutable rows."""

    def __init__(self, backend):
        self.backend = backend
        self.reset()

    def reset(self):
        self.config = self.source = self.predictor = self.timeline = None

    def run(self, number, rows, mode, session, config):
        error = '胜率分析组件暂不可用，请检查本地运行环境。'
        try:
            if self.backend is None:
                from . import odds
                self.backend = odds
            error = '无法读取战报，请检查来源和文件格式。'
            source = (session, mode, rows if mode == 'file' else None)
            if mode == 'file':
                from .odds_input import InputError, load_rows
                try:
                    mode, rows = load_rows(rows)
                except InputError as exc:
                    error = str(exc)  # fixed message and optional line number
                    raise
            elif mode == 'field':
                mode, rows = 'report', self.backend.field_reports()
            source += (mode,)
            if config != self.config:
                error = MODEL_ERROR
                path, calibration, view, _ = config
                self.timeline = self.predictor = None
                if path is not None:
                    self.predictor = self.backend.load_predictor(path, calibration=calibration, view=view)
                self.config = config
            error = ('简明文本无效，请逐行核对回合、标准精灵名及体力格式。'
                     if mode == 'text' and self.predictor is None
                     else '胜率分析失败，请核对决策前读数、回合与输入视图。')
            if self.timeline is None or self.source != source:
                self.timeline = self.backend.Timeline(predictor=self.predictor)
                self.source = source
            return number, deepcopy(self.timeline.sync(rows, mode=mode)), ''
        except Exception:
            # Never publish raw backend errors or reuse a partly updated history.
            self.reset()
            return number, None, error


class OddsWorker(QObject):
    ready = Signal(int, object)
    failed = Signal(int, str)

    def __init__(self, parent=None, *, backend=None):
        super().__init__(parent)
        self._number = self._revision = 0
        self._pending = self._running = None
        self._analysis = _Analysis(backend)
        self._pool = pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='odds')
        self._timer = QTimer(self, interval=12)
        self._timer.timeout.connect(self._poll)
        # The window never waits for torch. Python joins the executor before
        # interpreter shutdown, and the inference thread never accesses Qt.
        self.destroyed.connect(lambda *_: pool.shutdown(wait=False, cancel_futures=True))

    def submit(self, rows=None, *, mode, session, path=None, calibration=None,
               view='bars', reload=False, snapshot=False):
        """Copy caller data unless the GUI already owns a read-only snapshot."""
        self._number += 1
        # A coalesced reload still invalidates the old model for the next sample.
        if reload:
            self._revision += 1
        config = (path, calibration, view, self._revision)
        job = (self._number, rows if snapshot else deepcopy(rows), mode, session, config)
        if self._running is not None:
            self._pending = job
        else:
            self._running = self._pool.submit(self._analysis.run, *job)
            self._timer.start()
        return self._number

    def cancel(self):
        """Forget this session. An in-flight call finishes on its detached cache."""
        self._number += 1
        self._pending = None
        self._pool.submit(self._analysis.reset)

    @Slot()
    def _poll(self):
        if not self._running.done():
            return
        if self._pending is not None:
            self._running = self._pool.submit(self._analysis.run, *self._pending)
            self._pending = None
            return
        self._timer.stop()
        number, result, error = self._running.result()
        self._running = None
        if number == self._number:
            if error:
                self.failed.emit(number, error)
            else:
                self.ready.emit(number, result)
