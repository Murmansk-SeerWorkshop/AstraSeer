"""Non-modal local decision replay. Run with python -m liveboard.odds_panel."""
from copy import deepcopy
from html import escape
from math import isclose
import sys

from PySide6.QtCore import QSignalBlocker, QTimer, Qt
from PySide6.QtWidgets import (QApplication, QFileDialog, QProgressBar, QSizePolicy,
                               QSlider, QWidget)

from .odds_chart import DRAW, LOSS, WIN, OddsChart, percent
from .odds_dialogs import Model, ModelDialog, TextDialog
from .odds_worker import MODEL_ERROR, OddsWorker
from .panels import CENTER, DIM, STYLE, WHITE, button, label, layout, panel


_EXTRA = """
QWidget#oddsPanel { background:#0c131f; }
QFrame#report { background:#152338; border:1px solid #283b51; border-radius:12px; }
QFrame#notice { background:#101d2c; border:1px solid #26394e; border-radius:9px; }
QFrame#divider { background:#2d4056; }
QPushButton { padding:6px 10px; }
QPushButton#source { border:1px solid transparent; background:transparent; color:#cad7e6; }
QPushButton#source:hover { background:#202d3d; }
QPushButton#source:checked { background:#193b39; color:#68f1cb; border-color:#315e54; }
QPushButton#source:disabled { color:#798ba2; }
QPushButton#play { background:#53e1bf; color:#072923; border-color:#53e1bf; font-weight:700; }
QPushButton#play:hover { background:#8ef4da; }
QPushButton#play:disabled { background:#1e383e; border-color:#1e383e; color:#81a0ab; }
QPlainTextEdit { border:1px solid #374960; border-radius:7px; padding:10px;
    background:#131f30; selection-background-color:#25675e; font-size:14px; }
QSlider::groove:horizontal { height:5px; background:#2c3e56; border-radius:2px; }
QSlider::sub-page:horizontal { background:#53e1bf; border-radius:2px; }
QSlider::handle:horizontal { background:#e5faf7; width:13px; margin:-4px 0; border-radius:6px; }
QSlider::handle:horizontal:disabled { background:#516276; }
"""

_SOURCES = {'hud': '跟随看板', 'file': '打开战报', 'text': '粘贴文本', 'field': '归山老犬示例'}
_HEADINGS = {'hud': '看板', 'file': '本地战报', 'text': '简明文本', 'field': '示例 · 归山老犬'}
_FIELDS = ('win', 'draw', 'loss')


def _probability(value):
    return type(value) in (float, int) and 0 <= value <= 1


def _display(row, enabled):
    """Keep plots, numbers and actions behind the same availability checks."""
    values = [row.get(k) for k in _FIELDS]
    if (enabled and row.get('source') in ('baseline', 'model')
            and all(map(_probability, values)) and isclose(sum(values), 1, abs_tol=1e-5)):
        return row
    return dict(row, win=None, draw=None, loss=None, choices=[])


def _stable(previous, rows, decisions):
    """A correction can invalidate the whole turn, including its first reading."""
    if not decisions:
        return []
    for index, row in enumerate(rows):
        if index == len(previous) or row != previous[index]:
            changed = [row] + previous[index:index+1]
            if not all(isinstance(x, dict) and type(x.get('turn')) is int for x in changed):
                return []
            cutoff = min(x['turn'] for x in changed)
            return [item for item in decisions if item['turn'] < cutoff]
    return decisions


def _line(text='', size=13, color=WHITE, bold=False):
    # A long OCR name or message must never widen the window.
    item = label(text, size, color, bold)
    item.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return item


def _bar(color, height=6):
    bar = QProgressBar()
    bar.setFixedHeight(height)
    bar.setRange(0, 1000)
    bar.setTextVisible(False)
    bar.setStyleSheet(f"""
        QProgressBar {{ background:#2e4056; border:0; border-radius:{height//2}px; }}
        QProgressBar::chunk {{ background:{color}; border-radius:{height//2}px; }}
    """)
    return bar


def _divider():
    rule = panel('divider')
    rule.setFixedHeight(1)
    return rule


class _Side:
    def __init__(self, box, name, color):
        top = layout(horizontal=True, spacing=10)
        box.addLayout(top)
        top.addWidget(label(name, 13, color, True))
        self.name = _line('', 17, bold=True)
        top.addWidget(self.name, 1)
        self.hp = label('', 14, WHITE, True)
        top.addWidget(self.hp)
        self.bar = _bar(color, 7)
        self.bar.setAccessibleName(name + '体力')
        box.addWidget(self.bar)

    def show(self, name, hp, ratio):
        self.name.setText(name or '—')
        self.name.setToolTip(escape(name or ''))
        self.hp.setText(hp)
        value = round(ratio*1000) if ratio is not None else 0
        self.bar.setValue(max(1, min(999, value)) if ratio and 0 < ratio < 1 else value)


class _Choice:
    def __init__(self, box, rank):
        row = layout(horizontal=True)
        box.addLayout(row)
        row.addWidget(label(f'0{rank}', 13, DIM, True))
        self.kind = label('', 12, WIN)
        row.addWidget(self.kind)
        self.name = _line('', 15, bold=True)
        row.addWidget(self.name, 1)
        self.pct = label('', 15, WHITE, True)
        row.addWidget(self.pct)
        self.bar = _bar('#83bdfb', 5)
        self.bar.setAccessibleName(f'第 {rank} 项策略选择概率')
        box.addWidget(self.bar)

    def show(self, action):
        if action:
            slot = action['slot']
            self.kind.setText('技能' if slot < 5 else '换精灵' if slot < 10 else '药剂')
            name = action['label']
            if slot >= 5:
                name = name.removeprefix('切换 · ' if slot < 10 else '道具 · ')
            self.name.setText(name)
            self.name.setToolTip(escape(name))
            self.pct.setText(percent(action['probability']))
            self.bar.setValue(round(1000*action['probability']))
        else:
            self.kind.clear()
            self.name.setText('—')
            self.name.setToolTip('')
            self.pct.clear()
            self.bar.setValue(0)


class OddsPanel(QWidget):
    """One active report. Pass Session.rows on the UI thread after stable updates."""

    backend = None  # Optional injection for offline UI tests.

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle('战报回放 · 胜平负走势')
        self.setObjectName('oddsPanel')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        style = STYLE.replace('Microsoft YaHei UI', 'PingFang SC') if sys.platform == 'darwin' else STYLE
        self.setStyleSheet(style + _EXTRA)
        self.resize(980, 680)
        self.setMinimumSize(820, 580)

        self.worker = OddsWorker(self, backend=self.backend)
        self.worker.ready.connect(self._ready)
        self.worker.failed.connect(self._failed)
        self.playback = QTimer(self, interval=1500)
        self.playback.timeout.connect(self._advance)
        self.model = Model()
        self.paused = False
        self._closed = False
        self._ticket = None
        self._session = 0
        self._mode = self._rows = self._live = None
        self._sent = None
        self._replaced = False
        self._decisions = []
        self._index = self._target = -1

        box = layout(self, margin=18, spacing=12)
        self._toolbar(box)
        self._notice(box)
        self._match(box)
        body = layout(horizontal=True, spacing=12)
        box.addLayout(body, 1)
        self._history(body)
        self._suggestions(body)
        self.message = _line('', 13, DIM)
        self.message.setWordWrap(True)
        self.message.setFixedHeight(36)
        box.addWidget(self.message)
        self._transport(box)
        self._clear()

    def _toolbar(self, box):
        row = layout(horizontal=True, spacing=4)
        box.addLayout(row)
        row.addWidget(label('战报回放', 21, WHITE, True))
        row.addSpacing(15)
        self.sources = {}
        for key, title in _SOURCES.items():
            item = button(title, name='source')
            item.setCheckable(True)
            item.clicked.connect(lambda _, k=key: self._choose(k))
            self.sources[key] = item
            row.addWidget(item)
        self.sources['hud'].setEnabled(False)
        self.sources['hud'].setToolTip('在看板中接收当前局的稳定读数')
        self.sources['field'].setToolTip('独立回放已转录的八回合战报')
        row.addStretch()
        row.addWidget(button('模型设置', self._settings))
        row.addWidget(button('重置', self.reset, 'flat'))

    def _notice(self, box):
        strip = panel('notice')
        box.addWidget(strip)
        row = layout(strip, horizontal=True, margin=7)
        row.addSpacing(5)
        self.notice = _line('', 14, DRAW, True)
        row.addWidget(self.notice, 1)
        self.pause = button('暂停预测', self._toggle_prediction, 'compact')
        self.refresh = button('重新计算', self._refresh, 'compact')
        row.addWidget(self.pause)
        row.addWidget(self.refresh)

    def _match(self, box):
        card = panel('report')
        box.addWidget(card)
        row = layout(card, horizontal=True, margin=17, spacing=24)
        left, middle, right = layout(spacing=10), layout(spacing=2), layout(spacing=10)
        row.addLayout(left, 1)
        row.addLayout(middle)
        row.addLayout(right, 1)
        self.me = _Side(left, '我方', WIN)
        self.enemy = _Side(right, '对方', LOSS)
        self.turn = label('', 17, WHITE, True)
        self.turn.setMinimumWidth(110)
        self.phase = label('', 13, DIM)
        for item in (self.turn, self.phase):
            item.setAlignment(CENTER)
            middle.addWidget(item)

    def _history(self, body):
        card = panel('report')
        body.addWidget(card, 3)
        box = layout(card, margin=16, spacing=10)
        title = layout(horizontal=True)
        box.addLayout(title)
        title.addWidget(label('胜平负走势', 16, bold=True))
        title.addStretch()
        self.chart_note = label('', 12, DIM)
        title.addWidget(self.chart_note)
        numbers = layout(horizontal=True)
        box.addLayout(numbers)
        self.scores = []
        for caption, color in zip('胜平负', (WIN, DRAW, LOSS)):
            pair = layout(horizontal=True, spacing=8)
            numbers.addLayout(pair, 1)
            pair.addWidget(label(caption, 14, color, True))
            value = label('', 25, color, True)
            self.scores.append(value)
            pair.addWidget(value, 1)
        box.addWidget(_divider())
        self.chart = OddsChart()
        self.chart.selected.connect(self._seek)
        box.addWidget(self.chart, 1)

    def _suggestions(self, body):
        card = panel('report')
        body.addWidget(card, 2)
        box = layout(card, margin=17, spacing=9)
        box.addWidget(label('行动建议', 16, bold=True))
        box.addWidget(label('策略选择概率  ·  非单招胜率', 13, DRAW))
        box.addWidget(_divider())
        self.actions = []
        for rank in range(1, 4):
            box.addStretch()
            self.actions.append(_Choice(box, rank))
        box.addStretch()
        self.choice_note = _line('', 12, DIM)
        box.addWidget(self.choice_note)

    def _transport(self, box):
        row = layout(horizontal=True, spacing=8)
        box.addLayout(row)
        self.origin = label('', 13, DIM)
        row.addWidget(self.origin)
        self.counter = label('', 14, WHITE, True)
        row.addWidget(self.counter)
        row.addSpacing(6)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName('按决策回放')
        self.slider.valueChanged.connect(self._seek)
        self.slider.sliderPressed.connect(self._stop)
        row.addWidget(self.slider, 1)
        row.addSpacing(6)
        self.prev = button('上一步', lambda: self._seek(self._index-1))
        self.play = button('播放', self._toggle_play, 'play')
        self.next = button('下一步', lambda: self._seek(self._index+1))
        self.latest = button('最新', lambda: self._seek(len(self._decisions)-1))
        for item in (self.prev, self.play, self.next, self.latest):
            row.addWidget(item)

    def follow(self, rows: list[dict]):
        """Sync a whole Session, including in-place edits. Manual replay stays pinned."""
        previous = self._live
        self._live = rows
        self.sources['hud'].setEnabled(True)
        if self._closed or self._mode not in (None, 'hud'):
            return
        if self._mode == 'hud' and self._rows == rows:
            # An equal copy needs no inference. Its first later change still
            # belongs to a fresh Session if the original list was replaced.
            self._replaced |= previous is not rows
            return
        if (previous is not rows or self._replaced or not rows or self._rows is None
                or len(rows) < len(self._rows)):
            self._replace('hud', deepcopy(rows))
            return
        old = self._rows
        # Session mutates individual rows in place. Reuse immutable snapshots
        # of unchanged readings, never a caller-owned nested list or dict.
        self._rows = [old[i] if i < len(old) and row == old[i] else deepcopy(row)
                      for i, row in enumerate(rows)]
        self._updating(_stable(old, self._rows, self._decisions))
        if self._ticket is None:
            self._queue()

    def _buttons(self):
        for key, item in self.sources.items():
            item.setChecked(key == self._mode)
        self.sources['text'].setText('修改文本' if self._mode == 'text' else '粘贴文本')
        self.pause.setEnabled(bool(self.model.path))
        self.pause.setText('恢复预测' if self.paused else '暂停预测')
        self.refresh.setEnabled(self._has_input() or bool(self.model.path))

    def _choose(self, mode):
        self._buttons()
        self._stop()
        if mode == 'hud':
            self._replace('hud', deepcopy(self._live or []))
        elif mode == 'file':
            path = QFileDialog.getOpenFileName(
                self, '打开可信本地单局战报', '', '战报 (*.jsonl *.ndjson *.json *.txt)')[0]
            if path:
                self._replace('file', path)
        elif mode == 'text':
            dialog = TextDialog(self, self._rows if self._mode == 'text' else [])
            if dialog.exec():
                self._replace('text', dialog.rows)
            dialog.deleteLater()
        else:
            self._replace('field', None)

    def _settings(self):
        self._stop()
        dialog = ModelDialog(self, self.model)
        if dialog.exec():
            self.model = dialog.model()
            self.paused = False
            self._submit(reload=True)
        dialog.deleteLater()

    def _toggle_prediction(self):
        self.paused = not self.paused
        self._submit()

    def _refresh(self):
        self._session += 1
        self._submit()

    def _has_input(self):
        return bool(self._rows) or self._mode == 'field'

    def _replace(self, mode, rows):
        self._session += 1
        self._replaced = False
        self._sent = None
        self._mode, self._rows = mode, rows
        self._target = -1 if mode == 'hud' else 0
        if self._has_input():
            self._submit()
        else:
            self.worker.cancel()
            self._ticket = None
            self._clear()

    def _submit(self, *, reload=False):
        self._clear('正在后台读取战报并更新决策…' if self._has_input() else '正在检查本地模型…')
        self._queue(reload=reload)

    def _queue(self, *, reload=False):
        model = Model() if self.paused else self.model
        self._sent = self._rows
        self._ticket = self.worker.submit(
            self._rows or [], mode=self._mode if self._has_input() else 'hud',
            session=self._session, path=model.path, calibration=model.calibration,
            view=model.view, reload=reload, snapshot=True)

    def _updating(self, stable):
        if stable:
            self._publish(stable, updating=True)
            self._message('正在同步看板，只显示未受修订影响的历史决策。', DRAW)
        else:
            self._clear('正在同步看板读数…')

    def _ready(self, number, result):
        if number != self._ticket:
            return
        self._ticket = None
        if self._sent is not self._rows:
            # New readings arrived during inference. Never display the
            # invalidated suffix. Coalesce all changes into one next job.
            self._updating(_stable(self._sent, self._rows, result))
            self._queue()
            return
        if not result:
            self._clear('没有可展示的决策，请核对战报格式和回合。' if self._has_input() else '')
            return
        self._publish(result)

    def _publish(self, result, *, updating=False):
        enabled = bool(self.model.path) and not self.paused
        self._decisions = [_display(row, enabled) for row in result]
        last = len(result)-1
        cursor = last if self._target < 0 else min(self._target, last)
        with QSignalBlocker(self.slider):
            self.slider.setRange(0, last)
        self.chart.set_data(self._decisions, cursor)
        target = self._target
        self._show(cursor)
        if updating:
            self._target = target

    def _failed(self, number, error):
        if number != self._ticket:
            return
        self._ticket = None
        if error == MODEL_ERROR:
            self.paused = True
        elif self._sent is not self._rows:
            self._queue()
            return
        self._clear(error, failed=True)

    def _clear(self, message='', *, failed=False):
        self._stop()
        self._decisions = []
        self._index = -1
        with QSignalBlocker(self.slider):
            self.slider.setRange(0, 0)
        self.chart.set_data([], -1)
        self._buttons()
        self._show(-1)
        if failed:
            self.notice.setText('暂时无法分析  ·  已清空旧结果')
        if message:
            self._message(message, LOSS if failed else DIM)

    def _message(self, text, color):
        self.message.setText(text)
        self.message.setStyleSheet(f'font-size:13px;color:{color};')
        self.message.setAccessibleDescription(text)

    def _show(self, index):
        self._index = index
        count = len(self._decisions)
        if count:
            self._target = -1 if index == count-1 else index
        with QSignalBlocker(self.slider):
            self.slider.setValue(max(0, index))
        self.chart.set_index(index)
        self.slider.setEnabled(count > 1)
        self.prev.setEnabled(index > 0)
        self.play.setEnabled(count > 1)
        self.next.setEnabled(0 <= index < count-1)
        self.latest.setEnabled(self.next.isEnabled())
        self.origin.setText(_HEADINGS.get(self._mode, '决策'))
        self.counter.setText(f'{index+1} / {count}')
        row = self._decisions[index] if count else {}
        self.turn.setText(f"第 {row['turn']} 回合" if row else '等待战报')
        self.phase.setText(row['phase'] if row else '—')
        hp, limit, pct = (row.get(k) for k in ('hp', 'max', 'pct'))
        self.me.show(row.get('me'), f"{hp if hp is not None else '—'} / {limit or '—'}",
                     hp/limit if limit and hp is not None else None)
        self.enemy.show(row.get('enemy'), percent(pct/100) if pct is not None else '—',
                        pct/100 if pct is not None else None)
        for score, key in zip(self.scores, _FIELDS):
            score.setText(percent(row[key]) if row.get(key) is not None else '—')
        self.chart_note.setText('点击图表定位决策' if count > 1 else '')
        self._advice(row)

    def _advice(self, row):
        if self.paused:
            status = '预测已暂停  ·  仅显示读数'
        elif not self.model.path:
            status = '未加载模型  ·  仅显示读数'
        elif row.get('source') in ('baseline', 'model'):
            kind = '模拟训练基线' if row['source'] == 'baseline' else '模拟训练模型'
            calibrated = '仅离线校准' if row.get('calibrated') else '未校准'
            status = f'{kind}  ·  {calibrated}  ·  非实战胜率'
        else:
            status = '本地模型  ·  暂无预测  ·  非实战胜率'
        self.notice.setText(status)
        choices = sorted((a for a in row.get('choices', ())
                          if _probability(a.get('probability')) and type(a.get('slot')) is int
                          and 0 <= a['slot'] < 14 and a.get('label')),
                         key=lambda a: -a['probability'])
        for i, action in enumerate(self.actions):
            action.show(choices[i] if i < len(choices) else None)
        if choices:
            note = '按原始概率排序，最多显示三项'
        elif row.get('win') is None or row.get('phase') == '等待':
            note = '当前没有可用建议'
        elif self.model.view == 'bars':
            note = '血条视图不提供行动建议'
        else:
            note = '需要战报中已确认的合法行动列表'
        self.choice_note.setText(note)
        if not row:
            hint = ('等待看板推送稳定读数。' if self._mode == 'hud' else
                    '打开单局战报、粘贴决策前读数，或选择归山老犬示例开始回放。')
        elif self.paused:
            note = row.get('message', '').removesuffix('等待可用模型').rstrip(' ·')
            hint = note or '回放与读数更新仍可使用。点击「恢复预测」可重算当前战报。'
        elif row.get('message'):
            hint = row['message']
        elif not self.model.path:
            hint = '在「模型设置」中选择可信本地权重后，可计算当前战报的模拟胜平负。'
        elif row.get('win') is None:
            hint = '本步无法预测，请检查战报中是否缺少必要的决策前读数。'
        else:
            hint = '仅依据决策前可见信息推演。图中每一步对应一次决策，同一回合可以有多步。'
        self._message(hint, DRAW if row and row.get('win') is None and self.model.path else DIM)

    def _stop(self):
        self.playback.stop()
        self.play.setText('播放')

    def _seek(self, index):
        self._stop()
        if 0 <= index < len(self._decisions):
            self._show(index)

    def _toggle_play(self):
        if self.playback.isActive():
            self._stop()
        elif len(self._decisions) > 1:
            if self._index == len(self._decisions)-1:
                self._show(0)
            self.play.setText('暂停')
            self.playback.start()

    def _advance(self):
        if 0 <= self._index < len(self._decisions)-1:
            self._show(self._index+1)
        if self._index >= len(self._decisions)-1:
            self._stop()

    def reset(self):
        """Discard the active report. Following resumes only on explicit selection."""
        self._live = None
        self._replace('idle', None)
        self._message('战报已清空。可选择「跟随看板」重新同步，或打开另一局战报。'
                      if self.sources['hud'].isEnabled() else '战报已清空。请选择单局战报或示例。', DIM)

    def closeEvent(self, event):
        self._closed = True
        self._live = None
        self._replace(None, None)
        super().closeEvent(event)

    def showEvent(self, event):
        self._closed = False
        if self._live is not None and self._mode is None:
            self.follow(self._live)
        super().showEvent(event)


def main():
    app = QApplication(sys.argv)
    window = OddsPanel()
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
