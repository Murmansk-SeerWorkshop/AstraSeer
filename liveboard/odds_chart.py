"""Decision-indexed win, draw and loss probabilities for offline playback."""
from math import floor, log10
import sys

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .panels import AQUA, CENTER, DIM, WHITE, font


WIN, DRAW, LOSS = AQUA, '#e8c67b', '#ff8078'
_COLORS = (WIN, DRAW, LOSS)
_BACKGROUND = '#152338'
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def percent(value):
    """Keep a tiny positive probability distinct from zero at display precision."""
    if 0 < value < .001:
        return '<0.1%'
    if .999 < value < 1:
        return '>99.9%'
    return f'{value:.1%}'


def _values(row):
    values = tuple(row.get(key) for key in ('win', 'draw', 'loss'))
    if all(type(v) in (float, int) and 0 <= v <= 1 for v in values):
        return values
    return None


def _font(px, bold=False, numeric=False):
    f = font(px, bold, numeric)
    if sys.platform == 'darwin':
        f.setFamily('Helvetica Neue' if numeric else 'PingFang SC')
    return f


def _label(p, rect, value, *, align=CENTER, numeric=False, px=11, active=False):
    p.setFont(_font(px, active, numeric))
    p.setPen(QColor(WHITE if active else DIM))
    p.drawText(rect, align, str(value))


class OddsChart(QWidget):
    """One x position per recorded decision, including gaps and replacement steps."""
    selected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName('胜平负概率走势')
        self.set_data([], 0)

    def sizeHint(self):
        return QSize(640, 190)

    def set_data(self, decisions: list[dict], index: int):
        self._rows = [(d['turn'], d['phase'], _values(d)) for d in decisions]
        self._runs = []
        for i, (turn, _, values) in enumerate(self._rows):
            if values is not None:
                # Timeline omits missing turns. Keep all decisions within a
                # turn together, but never bridge an unobserved round.
                if i == 0 or self._rows[i-1][2] is None or turn > self._rows[i-1][0]+1:
                    self._runs.append([])
                self._runs[-1].append(i)
        self._hover = -1
        self.setToolTip('')
        self.setCursor(Qt.CursorShape.PointingHandCursor if self._rows else Qt.CursorShape.ArrowCursor)
        self.set_index(index)

    def set_index(self, index: int):
        self._index = min(max(0, index), len(self._rows)-1)
        self.setAccessibleDescription(self._description(self._index))
        self.update()

    def _description(self, i):
        if i < 0:
            return '暂无决策记录'
        turn, phase, values = self._rows[i]
        label = f'第 {turn} 回合 · {phase}    决策 {i+1}/{len(self._rows)}'
        if values is None:
            return label + '\n暂无概率数据'
        win, draw, loss = values
        return label + f'\n胜 {percent(win)}    平 {percent(draw)}    负 {percent(loss)}'

    def _plot(self):
        return QRectF(48, 13, max(1, self.width()-66), self.height()-45)

    def _x(self, plot, i):
        if len(self._rows) <= 1:
            return plot.center().x()
        return plot.left() + i*plot.width()/(len(self._rows)-1)

    def _tag(self, plot):
        turn, phase, _ = self._rows[self._index]
        label = f'{turn} · {phase}'
        width = QFontMetrics(_font(11, True)).horizontalAdvance(label)+16
        x = min(max(self._x(plot, self._index)-width/2, plot.left()-5), self.width()-width-2)
        return QRectF(x, plot.bottom()+7, width, 20), label

    def _nearest(self, pos):
        plot = self._plot()
        if not self._rows or pos.x() < plot.left()-8:
            return -1
        if pos.y() > plot.bottom() and self._tag(plot)[0].contains(pos):
            return self._index
        fraction = min(1., max(0., (pos.x()-plot.left())/plot.width()))
        return round(fraction*(len(self._rows)-1))

    def _select(self, i):
        if i >= 0:
            self.set_index(i)
            self.selected.emit(i)

    def mouseMoveEvent(self, event):
        i = self._nearest(event.position())
        if i != self._hover:
            self._hover = i
            self.setToolTip(self._description(i) if i >= 0 else '')
            self.update()

    def leaveEvent(self, event):
        self._hover = -1
        self.setToolTip('')
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self._select(self._nearest(event.position()))
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            target = self._index-1
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            target = self._index+1
        elif key == Qt.Key.Key_Home:
            target = 0
        elif key == Qt.Key.Key_End:
            target = len(self._rows)-1
        else:
            return super().keyPressEvent(event)
        event.accept()
        if 0 <= target < len(self._rows) and target != self._index:
            self._hover = -1
            self.setToolTip('')
            self._select(target)

    def _axes(self, p, plot):
        for percent in (0, 25, 50, 75, 100):
            y = plot.bottom() - plot.height()*percent/100
            p.fillRect(QRectF(plot.left(), round(y), plot.width(), 1),
                       QColor('#374b62' if percent in (0, 50) else '#293b51'))
            _label(p, QRectF(0, y-9, plot.left()-9, 18), f'{percent}%', align=_RIGHT, numeric=True)
        _label(p, QRectF(0, plot.bottom()+7, plot.left()-9, 20), '回合', align=_RIGHT)
        tag, label = self._tag(plot)
        turn = self._rows[self._index][0]
        # A turn can have several decisions. Label its first tick just once
        # and reserve the current turn's space for its precise phase.
        first, final = self._rows[0][0], self._rows[-1][0]
        interval = (final-first)*58/plot.width()
        scale = 10**floor(log10(max(1, interval)))
        step = next(scale*n for n in (1, 2, 5, 10) if scale*n >= interval)
        last = -100
        for i, (number, _, _) in enumerate(self._rows):
            if i and number == self._rows[i-1][0]:
                continue
            x = self._x(plot, i)
            if number not in (first, final) and (number % step or plot.right()-x < 36):
                continue
            if number == turn or x-last < 36 or tag.left()-21 < x < tag.right()+21:
                continue
            _label(p, QRectF(x-18, tag.top(), 36, tag.height()), number, numeric=True)
            last = x
        p.setPen(QPen(QColor('#84acc8' if self.hasFocus() else '#415a74'), 1))
        p.setBrush(QColor('#283f59'))
        p.drawRoundedRect(tag, 5, 5)
        _label(p, tag, label, active=True)

    def _series(self, p, plot):
        grad = QLinearGradient(plot.topLeft(), plot.bottomLeft())
        grad.setColorAt(0, QColor(83, 225, 191, 36))
        grad.setColorAt(1, QColor(83, 225, 191, 0))
        sparse = plot.width() >= (len(self._rows)-1)*20
        for run in self._runs:
            for channel, color in enumerate(_COLORS):
                points = [QPointF(self._x(plot, i), plot.bottom()-plot.height()*self._rows[i][2][channel])
                          for i in run]
                path = QPainterPath(points[0])
                for point in points[1:]:
                    path.lineTo(point)
                if channel == 0 and len(run) > 1:
                    area = QPainterPath(path)
                    area.lineTo(points[-1].x(), plot.bottom())
                    area.lineTo(points[0].x(), plot.bottom())
                    area.closeSubpath()
                    p.fillPath(area, grad)
                pen = QPen(QColor(color), 2.2 if channel == 0 else 1.8)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.strokePath(path, pen)
                if sparse or len(run) == 1:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(color))
                    for point in points:
                        p.drawEllipse(point, 2.4, 2.4)

    def _cursor(self, p, plot, i, *, current):
        x = self._x(plot, i)
        pen = QPen(QColor('#b7d4eb' if current else '#8da5bf'), 1)
        if not current:
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawLine(QPointF(x, plot.top()-4), QPointF(x, plot.bottom()+4))
        values = self._rows[i][2]
        if values is None:
            return
        for channel, value in enumerate(values):
            at = QPointF(x, plot.bottom()-plot.height()*value)
            # Concentric markers keep tied outcomes visible at 0% and 50%.
            radius = (4.6 if current else 3.6) + values[channel+1:].count(value)*2.5
            if current and channel == 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(83, 225, 191, 42))
                p.drawEllipse(at, radius+3, radius+3)
            p.setPen(QPen(QColor(_BACKGROUND), 1.4))
            p.setBrush(QColor(_COLORS[channel]))
            p.drawEllipse(at, radius, radius)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(self.rect(), QColor(_BACKGROUND))
            if not self._rows:
                _label(p, QRectF(self.rect()), '暂无决策记录', px=13)
                return
            plot = self._plot()
            self._axes(p, plot)
            self._series(p, plot)
            if self._hover >= 0 and self._hover != self._index:
                self._cursor(p, plot, self._hover, current=False)
            self._cursor(p, plot, self._index, current=True)
            if not self._runs:
                box = QRectF(plot.center().x()-72, plot.center().y()-14, 144, 28)
                p.fillRect(box, QColor(_BACKGROUND))
                _label(p, box, '暂无概率数据', px=13)
