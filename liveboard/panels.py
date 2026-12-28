"""Native widgets for the battle area, team rosters and right-hand scoreboard."""
from html import escape
from itertools import groupby
from math import asin, degrees, sqrt
from pathlib import Path
from random import Random

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainter,
                           QPen, QPixmap, QRadialGradient)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QStyledItemDelegate, QVBoxLayout, QWidget)
from .session import readiness, STATES

ACCENT, GOLD, ROSE = '#80b8ff', '#ffc641', '#ff516c'
HEAL = '#63e699'
WHITE, DIM, EDGE = '#edf2fa', '#99adcc', '#243958'
CENTER = Qt.AlignmentFlag.AlignCenter
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

STYLE = """
QWidget { color:#edf2fa; font-family:'Microsoft YaHei UI'; font-size:13px; }
QWidget#board { background:#01030a; }
QDialog, QMessageBox { background:#080f1e; }
QFrame#bar { background:#030610; border-bottom:1px solid #16253e; }
QFrame#teams { background:#02040b; border-top:1px solid #16253e; }
QWidget#rail { background:#030711; border-left:1px solid #16253e; }
QFrame#hairline { background:#192b46; max-height:1px; min-height:1px; }
QPushButton#compact, QComboBox#compact { padding:4px 7px; font-size:12px; min-height:17px; border-radius:5px; }
QFrame#panel { background:#0c1527; border:1px solid #243958; border-radius:12px; }
QFrame#rule { background:#243958; }
QScrollArea, QScrollArea>QWidget>QWidget { background:transparent; border:0; }
QScrollBar:vertical { width:5px; background:transparent; }
QScrollBar::handle:vertical { background:#34517c; border-radius:2px; min-height:24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QPushButton, QComboBox { background:#152643; border:1px solid #2a456f;
    border-radius:7px; padding:6px 13px; min-height:19px; font-weight:500; }
QPushButton:hover, QComboBox:hover { background:#203c68; border-color:#5384ce; }
QPushButton:pressed { background:#0f1d36; }
QPushButton:disabled { color:#778cad; background:#101b30; border-color:#1e3150; }
QPushButton#primary { background:#80b8ff; border:1px solid #80b8ff; color:#041631;
    font-weight:700; padding:9px 22px; font-size:14px; }
QPushButton#primary:hover { background:#a6d2ff; }
QPushButton#primary:disabled { color:#849cc3; background:#172e50; border-color:#254573; }
QPushButton#flat, QPushButton#close { background:transparent; border:0; padding:5px 9px; color:#c5d5ee; }
QPushButton#flat:hover { background:#183155; color:white; }
QPushButton#close:hover { background:#b44152; color:white; }
QComboBox { padding:5px 10px; }
QComboBox QAbstractItemView, QMenu { background:#0e1c34; border:1px solid #2e4a73;
    selection-background-color:#204579; padding:5px; color:#edf2fa; }
QMenu::item { padding:8px 24px; }
QMenu::item:selected { background:#204579; }
QMenu::item:disabled { color:#8093b3; }
QToolTip { background:#14294d; color:white; border:1px solid #365989; padding:5px; }
QLineEdit, QSpinBox { background:#0c192e; color:#edf2fa; border:1px solid #304e74;
    border-radius:5px; padding:5px; }
QTabBar::tab { color:#b4c7e5; border-bottom:2px solid #243958; }
QTabBar::tab:selected { color:#80b8ff; border-color:#80b8ff; }
QHeaderView::section { border:0; color:#b4c7e5; background:#162947; }
QHeaderView { background:#0c1527; }
QTableWidget, QPlainTextEdit, QTextBrowser { background:#0c1527; alternate-background-color:#111f36;
    selection-background-color:#204579; selection-color:#edf2fa; border:1px solid #243958; }
"""


def layout(parent=None, horizontal=False, margin=0, spacing=8):
    box = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    box.setContentsMargins(margin, margin, margin, margin)
    box.setSpacing(spacing)
    return box


def panel(name='panel'):
    part = QFrame()
    part.setObjectName(name)
    return part


def label(text='', size=13, color=WHITE, bold=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setStyleSheet(f'font-size:{size}px;color:{color};font-weight:{700 if bold else 400}')
    return widget


def button(text, fn=None, name=None):
    widget = QPushButton(text)
    if name:
        widget.setObjectName(name)
    if fn:
        widget.clicked.connect(fn)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def font(px, bold=False, numeric=False):
    f = QFont('Segoe UI' if numeric else 'Microsoft YaHei UI')
    f.setPixelSize(px)
    if bold:
        f.setWeight(QFont.Weight.DemiBold)
    return f


def text(p, x, y, w, h, value, size=13, color=WHITE, bold=False, align=LEFT, numeric=False):
    p.setPen(QColor(color))
    p.setFont(font(size, bold, numeric))
    s = p.fontMetrics().elidedText(str(value), Qt.TextElideMode.ElideRight, max(0, int(w)))
    p.drawText(QRectF(x, y, w, h), align, s)


def pixels(image):
    rgb = image.convert('RGB')
    buf = rgb.tobytes()
    return QPixmap.fromImage(QImage(buf, rgb.width, rgb.height, 3*rgb.width, QImage.Format.Format_RGB888).copy())


def logo(size=42):
    """Render the web mark at the requested desktop or Windows icon size."""
    source = Path(__file__).resolve().parent / 'web' / 'mark.svg'
    renderer = QSvgRenderer(str(source))
    if not renderer.isValid():
        raise ValueError(f'无法读取 AstraSeer 图标 {source}')
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    with QPainter(pix) as painter:
        renderer.render(painter)
    return pix


def _starfield(p, w, h):
    """Paint only the idle sky. Normalized positions keep the stars still on resize."""
    sky = QRadialGradient(w*.55, h*.78, max(.66*w, .83*h))
    sky.setColorAt(0, QColor('#13306d'))
    sky.setColorAt(.52, QColor('#0a1634'))
    sky.setColorAt(1, QColor('#020510'))
    p.fillRect(QRectF(0, 0, w, h), sky)
    rng = Random(2170)
    p.setPen(Qt.PenStyle.NoPen)
    for _ in range(710):
        x, y, light = rng.random(), rng.random(), rng.random()**3
        fade = min(1., ((x-.5)*3.6)**2 + ((y-.5)*2.9)**2)
        p.setBrush(QColor(175, 209, 255, int((68+light*170)*fade)))
        r = .36 + light*.61
        p.drawEllipse(QPointF(x*w, y*h), r, r)

    # A distant planet eclipses the far half of the ring.
    moon = QPointF(.175*w, .258*h)
    r = min(w, h)*.055
    p.save()
    p.translate(moon)
    p.rotate(-22)
    band = QRectF(-2*r, -.32*r, 4*r, .64*r)
    p.setPen(QPen(QColor('#59618aff'), r*.06))
    p.drawArc(band, 0, 180*16)
    shade = QRadialGradient(-r*.15, -r*.55, r*1.57)
    shade.setColorAt(.52, QColor('#04091a'))
    shade.setColorAt(.84, QColor('#102458'))
    shade.setColorAt(.96, QColor('#4486ea'))
    shade.setColorAt(1, QColor('#aad9ff'))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shade)
    p.drawEllipse(QPointF(), r, r)
    p.setPen(QPen(QColor('#b080adff'), r*.06))
    p.drawArc(band, 0, -180*16)
    p.restore()

    # A short meteor trail on the opposite side of the empty sky.
    head, tail = QPointF(.76*w, .29*h), QPointF(.89*w, .12*h)
    trail = QLinearGradient(head, tail)
    trail.setColorAt(0, QColor('#c2dfff'))
    trail.setColorAt(.3, QColor('#6a75a7ff'))
    trail.setColorAt(1, QColor('#00223c72'))
    p.setPen(QPen(trail, 1.2))
    p.drawLine(head, tail)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor('#cee7ff'))
    p.drawEllipse(head, 1.6, 1.6)
    _horizon(p, w, h)

    # Fade the sides into the surrounding panels, leaving the center untouched.
    sides = QLinearGradient(0, 0, w, 0)
    for stop, alpha in ((0, 225), (.10, 98), (.26, 0)):
        color = QColor(1, 3, 10, alpha)
        sides.setColorAt(stop, color)
        sides.setColorAt(1-stop, color)
    p.fillRect(QRectF(0, 0, w, h), sides)


def _horizon(p, w, h):
    """Draw the atmosphere around the same arc as the sun and thin rim."""
    radius = max(w*w/(1.16*h), w)
    horizon = QPointF(w*.56, h*.825 + radius)
    sky_edge = radius + h*.23
    rim = QRadialGradient(horizon, sky_edge)
    for offset, color in ((-.16,'#01040d'), (-.065,'#030a1e'), (-.026,'#0a214f'),
                          (0,'#306bcd'), (.024,'#901958de'), (.095,'#301346e5'), (.23,'#001346e5')):
        rim.setColorAt((radius + offset*h)/sky_edge, QColor(color))
    p.fillRect(QRectF(0, h*.58, w, h*.42), rim)
    p.setBrush(Qt.BrushStyle.NoBrush)
    edge = QLinearGradient(0, 0, w, 0)
    edge.setColorAt(0, QColor('#3c75c3'))
    edge.setColorAt(.68, QColor('#caecff'))
    edge.setColorAt(1, QColor('#438bfc'))
    for width, opacity in ((10, .09), (4, .28), (1.5, .95)):
        p.setOpacity(opacity)
        p.setPen(QPen(edge, width))
        p.drawEllipse(horizon, radius, radius)
    p.setOpacity(1.)
    p.save()
    x = .19*w
    p.translate(horizon + QPointF(x, -sqrt(radius**2 - x**2)))
    p.rotate(degrees(asin(x/radius)))
    p.setPen(Qt.PenStyle.NoPen)
    flare = QRadialGradient(0, 0, 1)
    flare.setColorAt(0, QColor('#ffffff'))
    flare.setColorAt(.08, QColor('#b395cfff'))
    flare.setColorAt(.32, QColor('#404784ff'))
    flare.setColorAt(1, QColor('#001b48e7'))
    p.setBrush(flare)
    for rx, ry in ((.38, .126), (.23, .024), (.055, .016)):
        p.save()
        p.scale(rx*h, ry*h)
        p.drawEllipse(QPointF(), 1, 1)
        p.restore()
    p.setBrush(QColor('#f2faff'))
    p.drawChord(QRectF(-h*.009, -h*.009, h*.018, h*.018), 0, 180*16)
    p.restore()


class Stage(QWidget):
    """The actual game window occupies a cutout in this area while docked."""
    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.picture = None
        self.occupied = False
        self._sky = None

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        with QPainter(self) as p:
            if self.occupied or self.picture:
                self._sky = None
                p.fillRect(self.rect(), QColor('#02040a'))
                if self.picture:
                    sz = self.picture.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
                    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                    p.drawPixmap((w-sz.width())//2, (h-sz.height())//2, sz.width(), sz.height(), self.picture)
                return
            ratio = self.devicePixelRatioF()
            if (self._sky is None or self._sky.size() != self.size()*ratio
                    or self._sky.devicePixelRatio() != ratio):
                self._sky = QPixmap(self.size()*ratio)
                self._sky.setDevicePixelRatio(ratio)
                with QPainter(self._sky) as brush:
                    brush.setRenderHint(QPainter.RenderHint.Antialiasing)
                    _starfield(brush, w, h)
            p.drawPixmap(0, 0, self._sky)


class Team(QWidget):
    """Six persistent positions. Only confirmed observations update the labels."""
    edit = Signal(int)

    def __init__(self, ours):
        super().__init__()
        self.tone, self.side = (GOLD, '我方') if ours else (ROSE, '对方')
        self.slots = [None]*6
        self._photos = [None]*6
        self._images = [None]*6
        self.active = None
        self.setMouseTracking(True)
        self.setMinimumHeight(85)

    def refresh(self, slots, photos, active):
        self.slots = list(slots)
        self.active = active
        for i,pet in enumerate(slots):
            pic = photos.get(pet['name']) if pet else None
            if pic is not self._photos[i]:
                self._photos[i] = pic
                self._images[i] = pixels(pic) if pic is not None else None
        self.update()

    def health(self, i):
        pet = self.slots[i]
        if not pet:
            return '', ''
        est = pet.get('estimate')
        cap = pet.get('max')
        extra = f'/ {cap}' if cap else ''
        if pet.get('hp') == 0 or pet.get('pct') == 0:
            return 'KO', extra
        if pet.get('hp') is not None:
            return str(pet['hp']),extra
        if est:
            return f"≈{est['current']}",f"/ {est['capacity']}"
        if pet.get('pct') is not None:
            digits = pet.get('digits') or 0
            return f"{pet['pct']:.{digits}f}%",''
        return '—', ''

    def _index(self, event):
        return min(5,max(0,int(event.position().x()*6/max(1,self.width()))))

    def mouseMoveEvent(self, event):
        i = self._index(event)
        pet = self.slots[i]
        self.setCursor(Qt.CursorShape.PointingHandCursor if pet else Qt.CursorShape.ArrowCursor)
        if not pet:
            self.setToolTip(f'{self.side} · 第 {i+1} 格，等待出战')
            return
        cur,cap = self.health(i)
        info = [f"{self.side} · {pet['name']}   {cur} {cap}"]
        if pet.get('estimate'):
            est = pet['estimate']
            info.append(f"当前约 {est['low']}–{est['high']}，上限 {est['min']}–{est['max']}")
            info.append(f"已核对 {est['samples']} 次扣血，保留 {est['candidates']} 个可能上限")
        elif pet.get('estimate_state') == 'conflict':
            info.append('扣血记录矛盾，已暂停估算')
        elif self.side == '对方' and pet.get('pct'):
            info.append('当前只读到百分比，等待确认净扣血')
        if self.active != i+1:
            info.append('下场前最后一次读数')
        info.append('点击头像校对本局名称')
        self.setToolTip('\n'.join(info))

    def mouseReleaseEvent(self, event):
        i = self._index(event)
        if event.button() == Qt.MouseButton.LeftButton and self.slots[i]:
            self.edit.emit(i)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        step, h = self.width()/6, self.height()
        name_h = max(14,min(24,round(step*.22)))
        big = max(13,min(29,round(step*.27)))
        small = max(10,min(16,round(step*.16)))
        strip = max(4,min(8,round(step*.07)))
        side = min(step-5,h-(name_h+big+small+strip+12))
        side = max(26,side)
        top = max(1,(h-side-name_h-big-small-strip-10)/2)
        bar = top+side+3
        for i,pet in enumerate(self.slots):
            xx = step*i
            x = xx+(step-side)/2
            box = QRectF(x,top,side,side)
            active = self.active == i+1
            if not pet:
                p.fillRect(box,QColor('#070e1b'))
                p.setPen(QPen(QColor('#263b5b'),1,Qt.PenStyle.DashLine))
                p.drawRect(box)
                text(p,x,top,side,side,f'0{i+1}',int(min(23,side*.28)),'#6984ad',True,CENTER,True)
                p.fillRect(QRectF(x,bar,side,strip),QColor('#111e35'))
                text(p,xx,bar+strip,step,big+6,'—',small,'#597298',False,CENTER,True)
                continue
            cur,cap = self.health(i)
            down = cur == 'KO'
            image = self._images[i]
            p.fillRect(box,QColor('#132546'))
            if image:
                p.save()
                p.setOpacity(.27 if down else 1.)
                p.drawPixmap(box,image,QRectF(image.rect()))
                p.restore()
            else:
                text(p,x,top,side,side,pet['name'][:1],int(side*.4),DIM,True,CENTER)
            p.setPen(QPen(QColor(self.tone if active else '#2f486e'),3 if active else 1))
            p.drawRect(box)
            if down:
                text(p,x,top,side,side,'KO',int(side*.32),WHITE,True,CENTER,True)
            perc = pet.get('pct')
            p.fillRect(QRectF(x,bar,side,strip),QColor('#21314c'))
            if perc:
                p.fillRect(QRectF(x,bar,side*min(100,max(0,perc))/100,strip),QColor(self.tone))
            for j in range(1,max(1,int(side/5))):
                p.fillRect(QRectF(x+side*j/int(side/5),bar,1,strip),QColor('#081225'))
            y = bar+strip
            size = min(big,int((step-1)/(max(2,len(cur))*.63)))
            text(p,xx,y,step,big+5,cur,size,DIM if down else WHITE,True,CENTER,True)
            text(p,xx,y+big+3,step,small+4,cap,small,DIM,False,CENTER,True)
            text(p,xx,h-name_h,step,name_h,pet['name'],max(10,min(15,int(name_h*.7))),
                 self.tone if active else DIM,active,CENTER)
        p.end()


class TeamCount(QWidget):
    def __init__(self):
        super().__init__()
        self.counts = (0,0)
        self.setToolTip('本局已见精灵数，包含已倒下的精灵')

    def paintEvent(self, event):
        p = QPainter(self)
        w,h = self.width(),self.height()
        px = min(40,int(w*.47))
        text(p,0,h*.4-px*.58,w*.42,px*1.3,self.counts[0],px,GOLD,True,CENTER,True)
        text(p,w*.42,h*.4-px*.55,w*.16,px*1.2,'·',px//2,DIM,True,CENTER)
        text(p,w*.58,h*.4-px*.58,w*.42,px*1.3,self.counts[1],px,ROSE,True,CENTER,True)
        text(p,0,h*.4+px*.77,w,18,'已见',11,DIM,False,CENTER)
        p.end()


class Score(QWidget):
    """Round and validation state. Numeric HP lives exclusively on the rosters."""
    def __init__(self):
        super().__init__()
        self.row = None
        self.checks = readiness(None)
        self.state = '等待接入'
        self.setMinimumHeight(155)
        self.setToolTip('金色表示名称已核对、双方血条有读数、我方五个技能次数均已读到。灰色表示缺读或待核。\n'
                        '受控、免控等状态由你在「标记状态」中确认，仅用于本回合当前精灵。')

    def refresh(self, session):
        self.row = session.last
        self.checks = readiness(self.row)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        row, w, h = self.row, self.width(), self.height()
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        text(p,0,1,w*.44,22,'当前回合',14,DIM,True)
        text(p,w*.44,1,w*.56,22,self.state,12,ACCENT if row else DIM,True,right)
        line = min(43,max(27,int(h*.16)))
        base = h-2*line-32
        hero = min(108,int((base-20)*.97))
        value = str(row['turn']).zfill(2) if row else '—'
        text(p,-2,17,w,base-17,value,hero,WHITE if row else '#445d83',True,LEFT,True)
        labels = [('名称已核','名称待核'),('血条已读','血条待核'),('次数已读','次数待核')]
        for i,((valid,waiting),on) in enumerate(zip(labels,self.checks)):
            title = valid if on else waiting
            x = i*(w+8)/3
            ww = (w-16)/3
            p.fillRect(QRectF(x,base,ww,3),QColor(GOLD if on else '#2a4164'))
            text(p,x,base+4,ww,25,title,12,WHITE if on else DIM,True)
        for i,(side,team,tone) in enumerate([('me','我方',GOLD),('enemy','对方',ROSE)]):
            y = base+32+i*line
            pet = row[side] if row else {}
            name = pet.get('name')
            if not name:
                status = '等待识别'
            elif pet.get('slot_pending'):
                status = '待校对'
            elif not pet.get('slot'):
                status = '阵容已满'
            elif pet.get('pct') == 0:
                status = '已倒下'
            elif pet.get('estimate_state') == 'conflict':
                status = '扣血待核'
            elif pet.get('source') not in ('ocr','manual'):
                status = '待校对'
            elif pet.get('condition'):
                status = STATES[pet['condition']] + ' · 手动'
            else:
                status = '已校对' if pet['source'] == 'manual' else '已识别'
            text(p,0,y,34,line,team,12,tone,True)
            width = 84 if '手动' in status else 62
            text(p,37,y,w-37-width,line,name or '—',min(19,int(line*.53)),WHITE,True)
            color = GOLD if status in ('待校对','阵容已满','扣血待核') else ACCENT if '手动' in status else DIM
            text(p,w-width,y,width,line,status,12,color,False,right)
        p.end()


class Events(QStyledItemDelegate):
    DAMAGE_ROLE = Qt.ItemDataRole.UserRole + 1
    SKILL_ROLE = Qt.ItemDataRole.UserRole + 2
    CHANGE_ROLE = Qt.ItemDataRole.UserRole + 3
    DAMAGE = {'red': '#ff6b70', 'pink': '#ff9cde', 'true': WHITE}
    GREEN = HEAL
    SIDES = {'me': ('我方', GOLD), 'enemy': ('对方', ROSE)}
    LINE_HEIGHT = 25

    @staticmethod
    def _amounts(values, gain):
        """Keep all segments in the tooltip. Never turn an unknown amount into zero."""
        if None in values:
            return '回复' if gain else '↓'
        return ('+' if gain else '-') + str(sum(values))

    @classmethod
    def populate(cls, item, turn, log):
        """One compact line per side. Keep each hit and cast available on hover."""
        actions = [' · '.join(log['actions'][s]) for s in cls.SIDES]
        item.setData(Qt.ItemDataRole.UserRole,(turn,*actions))
        totals, changes = {}, {}
        lines = [f'<b>第 {turn} 回合</b>']
        for side,(title,tone) in cls.SIDES.items():
            parts = [f'<b style="color:{tone}">{title}</b>']
            parts.extend(escape(v) for v in log['actions'][side])
            groups = {}
            for kind in cls.DAMAGE:
                hits = [d['amount'] for d in log['damage'] if d['side'] == side and d['kind'] == kind]
                if hits:
                    totals.setdefault(side,{})[kind] = sum(hits)
                    groups[kind] = hits
            heals = [h['amount'] for h in log['heals'] if h['side'] == side]
            # A bar can move several frames before or after its popup. Prefer
            # the popup stream for the whole side and direction in that turn.
            for kind in ('loss','gain'):
                if kind == 'loss' and side in totals:
                    continue
                values = heals if kind == 'gain' else []
                if not values:
                    values = [v for change,v in log['changes'][side] if change == kind]
                if values:
                    groups[kind] = values
                    changes.setdefault(side,{})[kind] = cls._amounts(values,kind == 'gain')
            for kind,values in groups.items():
                gain = kind == 'gain'
                color = cls.GREEN if gain else cls.DAMAGE.get(kind,DIM)
                segments = '  '.join(cls._amounts([v],gain) for v in values)
                if len(values)>1 and None not in values:
                    segments += ' = ' + cls._amounts(values,gain)
                parts.append(f'<b style="color:{color}">{segments}</b>')
            lines.append('  '.join(parts))
        if totals:
            item.setData(cls.DAMAGE_ROLE,totals)
        if changes:
            item.setData(cls.CHANGE_ROLE,changes)
        if log['skills']:
            item.setData(cls.SKILL_ROLE, log['skills'])
            lines.append('出手横幅（同帧出现时不判断先后）')
            for i,event in enumerate(log['skills'],1):
                title,_ = cls.SIDES[event['side']]
                line = f"{i}. {title}  {event['owner']}  {event['name']}"
                if event.get('owner_pending'):
                    line += '  精灵待核'
                elif event['source'] == 'matched':
                    line += '  待核'
                if event['raw_name'] != event['name']:
                    line += f" · 原文「{event['raw_name']}」"
                lines.append(escape(line))
        if totals:
            lines.append('飘字合计可能与实际净扣血不同。')
        item.setToolTip('<div style="white-space:pre">' + '<br>'.join(lines) + '</div>')

    def sizeHint(self, option, index):
        return QSize(180, 8 + 2*self.LINE_HEIGHT)

    def _side_line(self, painter, w, y, side, action, casts, amounts, changes):
        title,tone = self.SIDES[side]
        start = 61 if w < 280 else 69
        painter.fillRect(QRectF(start-37,y+5,3,15),QColor(tone))
        text(painter,start-29,y,26,self.LINE_HEIGHT,title,11,tone,True)
        moves = []
        for name,run in groupby(c['name'] for c in casts):
            count = len(list(run))
            moves.append(name if count == 1 else f'{name} ×{count}')
        detail = ' · '.join(filter(None,(*moves,action)))
        pending = any(c['source']=='matched' or c.get('owner_pending') for c in casts)
        labels = [(f'-{amounts[k]}',color) for k,color in self.DAMAGE.items() if k in amounts]
        if 'loss' in changes:
            labels.append((changes['loss'],DIM))
        if 'gain' in changes:
            labels.append((changes['gain'],self.GREEN))
        if not detail and not labels:
            detail = '—'

        # Preserve every sign and digit. Use narrower spacing before eliding
        # a long list of actions, which is still available in the tooltip.
        painter.save()
        painter.translate(start,y)
        available = max(1,w-start-3)
        for size,gap in ((13,8),(12,5)):
            painter.setFont(font(size,True))
            metrics = painter.fontMetrics()
            widths = [metrics.horizontalAdvance(s)+2 for s,_ in labels]
            fixed = sum(widths) + gap*max(0,len(labels)-1)
            marker = metrics.horizontalAdvance('待核')+gap if pending else 0
            needed = fixed + marker + metrics.horizontalAdvance(detail) + (gap if detail and labels else 0)
            if needed <= available:
                break
        scale = min(1.,max(.76,available/max(1,needed)),
                    available/max(1,fixed+marker+(28 if detail else 0)))
        painter.scale(scale,1)
        end = available/scale
        x = end-fixed if detail else 0
        limit = max(0,end-fixed-marker-(gap if labels else 0))
        if detail:
            text(painter,0,0,limit,self.LINE_HEIGHT,detail,size,WHITE if detail!='—' else DIM,True)
        if pending:
            pos = min(limit,metrics.horizontalAdvance(detail))
            text(painter,pos,0,marker,self.LINE_HEIGHT,'待核',11,GOLD,True,CENTER)
        painter.setFont(font(size,True))
        for (label,color),width in zip(labels,widths):
            painter.setPen(QColor(color))
            painter.drawText(QRectF(x,0,width,self.LINE_HEIGHT),LEFT,label)
            x += width+gap
        painter.restore()

    def paint(self, painter, option, index):
        painter.save()
        painter.translate(option.rect.topLeft())
        w = option.rect.width()
        turn,me,enemy = index.data(Qt.ItemDataRole.UserRole)
        damage = index.data(self.DAMAGE_ROLE) or {}
        changes = index.data(self.CHANGE_ROLE) or {}
        banners = index.data(self.SKILL_ROLE) or []
        text(painter,0,4,24 if w<280 else 29,self.LINE_HEIGHT,str(turn).zfill(2),
             12 if w<280 and turn>=100 else 15,DIM,True,LEFT,True)
        for i,(side,action) in enumerate(zip(self.SIDES,(me,enemy))):
            casts = [b for b in banners if b['side']==side]
            self._side_line(painter,w,4+i*self.LINE_HEIGHT,side,action,casts,
                            damage.get(side,{}),changes.get(side,{}))
        painter.fillRect(QRectF(0,option.rect.height()-1,w,1),QColor('#1d3050'))
        painter.restore()
