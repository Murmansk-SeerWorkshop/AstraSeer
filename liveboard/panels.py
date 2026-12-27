"""Native widgets for the battle area, team rosters and right-hand scoreboard."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QStyledItemDelegate, QVBoxLayout, QWidget)
from .session import readiness, STATES

AQUA, GOLD, ROSE = '#53e1bf', '#ffc641', '#ff516c'
WHITE, DIM, EDGE = '#edf2fa', '#92a3b9', '#2a384a'
CENTER = Qt.AlignmentFlag.AlignCenter
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

STYLE = """
QWidget { color:#edf2fa; font-family:'Microsoft YaHei UI'; font-size:13px; }
QWidget#board { background:#090c11; }
QDialog, QMessageBox { background:#0c111a; }
QFrame#bar { background:#10141b; border-bottom:1px solid #272d36; }
QFrame#teams { background:#0a0c11; border-top:1px solid #272d36; }
QWidget#rail { background:#101318; border-left:1px solid #272d36; }
QFrame#hairline { background:#262c36; max-height:1px; min-height:1px; }
QPushButton#compact, QComboBox#compact { padding:4px 7px; font-size:12px; min-height:17px; border-radius:5px; }
QFrame#panel { background:#161f2c; border:1px solid #273444; border-radius:12px; }
QFrame#rule { background:#2a384a; }
QScrollArea, QScrollArea>QWidget>QWidget { background:transparent; border:0; }
QScrollBar:vertical { width:5px; background:transparent; }
QScrollBar::handle:vertical { background:#38505e; border-radius:2px; min-height:24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QPushButton, QComboBox { background:#202d3d; border:1px solid #334459;
    border-radius:7px; padding:6px 13px; min-height:19px; font-weight:500; }
QPushButton:hover, QComboBox:hover { background:#2c3d4f; border-color:#516d86; }
QPushButton:pressed { background:#121c2b; }
QPushButton:disabled { color:#62748b; background:#18222f; border-color:#253343; }
QPushButton#primary { background:#53e1bf; border:1px solid #53e1bf; color:#082923;
    font-weight:700; padding:9px 22px; font-size:14px; }
QPushButton#primary:hover { background:#8ef4da; }
QPushButton#primary:disabled { color:#749993; background:#1c3a39; border-color:#234947; }
QPushButton#flat, QPushButton#close { background:transparent; border:0; padding:5px 9px; color:#c2d0e1; }
QPushButton#flat:hover { background:#263648; color:white; }
QPushButton#close:hover { background:#b44152; color:white; }
QComboBox { padding:5px 10px; }
QComboBox QAbstractItemView, QMenu { background:#1b2635; border:1px solid #37455a;
    selection-background-color:#235850; padding:5px; color:#edf2fa; }
QMenu::item { padding:8px 24px; }
QMenu::item:selected { background:#275247; }
QMenu::item:disabled { color:#77849a; }
QToolTip { background:#203049; color:white; border:1px solid #344661; padding:5px; }
QLineEdit, QSpinBox { background:#172331; color:#edf2fa; border:1px solid #374960;
    border-radius:5px; padding:5px; }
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
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size/40, size/40)
    for color, points in [(AQUA, [(1,31),(20,4),(29,17),(24.5,23),(20,16),(10,31)]),
                          (GOLD, [(15,31),(20,24),(23.5,29),(31.5,17.5),(39,31)])]:
        path = QPainterPath(QPointF(*points[0]))
        for pair in points[1:]:
            path.lineTo(*pair)
        path.closeSubpath()
        p.fillPath(path, QColor(color))
    p.end()
    return pix


class Stage(QWidget):
    """The actual game window occupies a cutout in this area while docked."""
    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.picture = None
        self.occupied = False

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        rect = QRectF(1, 1, w-2, h-2)
        grad = QRadialGradient(w*.5, h*.42, max(w*.56, h*.84))
        grad.setColorAt(0, QColor('#19363e'))
        grad.setColorAt(.64, QColor('#111e2d'))
        grad.setColorAt(1, QColor('#0f1824'))
        p.setPen(QPen(QColor(EDGE), 1))
        p.setBrush(QColor('#0a1019') if self.occupied else QBrush(grad))
        p.drawRoundedRect(rect, 0, 0)
        if self.picture:
            sz = self.picture.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap((w-sz.width())//2, (h-sz.height())//2, sz.width(), sz.height(), self.picture)
        elif not self.occupied:
            p.setPen(QPen(QColor('#1c3040'), 1))
            for x in range(28, w-12, 32):
                for y in range(28, h-12, 32):
                    p.drawPoint(x, y)
            p.setBrush(Qt.BrushStyle.NoBrush)
            mid = QPointF(w/2, h/2)
            r = min(w*.37, h*.43)
            for k in (1, .91, .72):
                p.setPen(QPen(QColor('#244147'), 1, Qt.PenStyle.DotLine if k == .91 else Qt.PenStyle.SolidLine))
                p.drawEllipse(mid, r*k, r*k)
            p.setPen(QPen(QColor('#476976'), 2))
            for x, dx in ((22, 1), (w-22, -1)):
                for y, dy in ((22, 1), (h-22, -1)):
                    p.drawLine(x, y, x+17*dx, y)
                    p.drawLine(x, y, x, y+17*dy)
        p.end()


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
                p.fillRect(box,QColor('#131820'))
                p.setPen(QPen(QColor('#373e49'),1,Qt.PenStyle.DashLine))
                p.drawRect(box)
                text(p,x,top,side,side,f'0{i+1}',int(min(23,side*.28)),'#526072',True,CENTER,True)
                p.fillRect(QRectF(x,bar,side,strip),QColor('#202630'))
                text(p,xx,bar+strip,step,big+6,'—',small,'#46505d',False,CENTER,True)
                continue
            cur,cap = self.health(i)
            down = cur == 'KO'
            image = self._images[i]
            p.fillRect(box,QColor('#19212c'))
            if image:
                p.save()
                p.setOpacity(.27 if down else 1.)
                p.drawPixmap(box,image,QRectF(image.rect()))
                p.restore()
            else:
                text(p,x,top,side,side,pet['name'][:1],int(side*.4),DIM,True,CENTER)
            p.setPen(QPen(QColor(self.tone if active else '#303846'),3 if active else 1))
            p.drawRect(box)
            if down:
                text(p,x,top,side,side,'KO',int(side*.32),WHITE,True,CENTER,True)
            perc = pet.get('pct')
            p.fillRect(QRectF(x,bar,side,strip),QColor('#30333a'))
            if perc:
                p.fillRect(QRectF(x,bar,side*min(100,max(0,perc))/100,strip),QColor(self.tone))
            for j in range(1,max(1,int(side/5))):
                p.fillRect(QRectF(x+side*j/int(side/5),bar,1,strip),QColor('#11151a'))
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
        text(p,w*.44,1,w*.56,22,self.state,12,AQUA if row else DIM,True,right)
        line = min(43,max(27,int(h*.16)))
        base = h-2*line-32
        hero = min(108,int((base-20)*.97))
        value = str(row['turn']).zfill(2) if row else '—'
        text(p,-2,17,w,base-17,value,hero,WHITE if row else '#46505e',True,LEFT,True)
        labels = [('名称已核','名称待核'),('血条已读','血条待核'),('次数已读','次数待核')]
        for i,((valid,waiting),on) in enumerate(zip(labels,self.checks)):
            title = valid if on else waiting
            x = i*(w+8)/3
            ww = (w-16)/3
            p.fillRect(QRectF(x,base,ww,3),QColor(GOLD if on else '#343a44'))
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
            color = GOLD if status in ('待校对','阵容已满','扣血待核') else AQUA if '手动' in status else DIM
            text(p,w-width,y,width,line,status,12,color,False,right)
        p.end()


class Events(QStyledItemDelegate):
    DAMAGE_ROLE = Qt.ItemDataRole.UserRole + 1
    SKILL_ROLE = Qt.ItemDataRole.UserRole + 2
    DAMAGE = {'red': ('红伤', '#ff6b70'), 'pink': ('粉伤', '#ff9cde'), 'true': ('真实伤害', WHITE)}
    SIDES = {'me': ('我方', GOLD), 'enemy': ('对方', ROSE)}
    DAMAGE_HEIGHT = 22
    LINE_HEIGHT = 26

    @classmethod
    def add_skills(cls, item, banners):
        """Keep the observed sequence, including separate uses of the same skill."""
        item.setData(cls.SKILL_ROLE, banners)
        lines = [item.toolTip(), '出手横幅（同帧出现时不判断先后）']
        for i, event in enumerate(banners, 1):
            title, _ = cls.SIDES[event['side']]
            line = f"{i}. {title}  {event['owner']}  {event['name']}"
            if event.get('owner_pending'):
                line += '  精灵待核'
            elif event['source'] == 'matched':
                line += '  待核'
            if event['raw_name'] != event['name']:
                line += f" · 原文「{event['raw_name']}」"
            lines.append(line)
        item.setToolTip('\n'.join(lines))

    @classmethod
    def add_damage(cls, item, hits):
        """Group the observed numbers by recipient, keeping every confirmed hit."""
        totals, details = {}, []
        for side, (title, _) in cls.SIDES.items():
            parts = []
            for kind, (name, _) in cls.DAMAGE.items():
                values = [hit['amount'] for hit in hits if hit['side'] == side and hit['kind'] == kind]
                if not values:
                    continue
                total = sum(values)
                totals.setdefault(side, {})[kind] = total
                line = name + ' ' + ' + '.join(map(str, values))
                parts.append(line + (f' = {total}' if len(values) > 1 else ''))
            if parts:
                details.append(title + '受伤  ' + '  ·  '.join(parts))
        if totals:
            item.setData(cls.DAMAGE_ROLE, totals)
            item.setToolTip('\n'.join([item.toolTip(), *details, '飘字按受伤方合计，实际净扣血需另行核对。']))

    def sizeHint(self, option, index):
        damage = index.data(self.DAMAGE_ROLE) or {}
        banners = index.data(self.SKILL_ROLE) or []
        lines = 2
        if banners:
            _, me, enemy = index.data(Qt.ItemDataRole.UserRole)
            lines = len(banners) + bool(me) + bool(enemy)
        return QSize(180, 10 + self.LINE_HEIGHT * lines + self.DAMAGE_HEIGHT * len(damage))

    def _skill_line(self, painter, w, y, event):
        title, tone = self.SIDES[event['side']]
        matched = event['source'] == 'matched' or event.get('owner_pending')
        painter.fillRect(QRectF(39, y+4, 3, 16), QColor(tone))
        text(painter, 52, y, 50, 23, title + '出手', 11, tone, True)
        text(painter, 106, y, w-110-(32 if matched else 0), 23, event['name'], 13, WHITE, True)
        if matched:
            text(painter, w-30, y, 30, 23, '待核', 11, GOLD, True, CENTER)

    def _damage_line(self, painter, w, y, title, tone, amounts):
        text(painter, 0, y, 49, self.DAMAGE_HEIGHT, title + '受伤', 11, tone, True)
        painter.save()
        painter.setFont(font(12, True))
        metrics = painter.fontMetrics()
        labels = [(f'{name} {amounts[kind]}', color) for kind, (name, color) in self.DAMAGE.items()
                  if kind in amounts]
        widths = [metrics.horizontalAdvance(label) + 2 for label, _ in labels]
        # All three values must fit even on the narrow rail. Never elide a digit.
        painter.translate(52, y)
        painter.scale(min(1., max(1, w-55) / (sum(widths) + 8*(len(widths)-1))), 1.)
        x = 0
        for (label, color), width in zip(labels, widths):
            painter.setPen(QColor(color))
            painter.drawText(QRectF(x, 0, width, self.DAMAGE_HEIGHT), LEFT, label)
            x += width + 8
        painter.restore()

    def paint(self, painter, option, index):
        painter.save()
        painter.translate(option.rect.topLeft())
        w = option.rect.width()
        turn, me, enemy = index.data(Qt.ItemDataRole.UserRole)
        damage = index.data(self.DAMAGE_ROLE) or {}
        text(painter,0,3,35,26,str(turn).zfill(2),16,DIM,True,LEFT,True)
        y = 4
        banners = index.data(self.SKILL_ROLE) or []
        for event in banners:
            self._skill_line(painter, w, y, event)
            y += self.LINE_HEIGHT
        for side, item in (('me', me), ('enemy', enemy)):
            title, tone = self.SIDES[side]
            if item or not banners:
                painter.fillRect(QRectF(39,y+4,3,16),QColor(tone if item else EDGE))
                text(painter,52,y,w-55,23,item or '—',13,WHITE if item else DIM,True)
                y += self.LINE_HEIGHT
            if side in damage:
                self._damage_line(painter, w, y, title, tone, damage[side])
                y += self.DAMAGE_HEIGHT
        painter.fillRect(QRectF(0,option.rect.height()-1,w,1),QColor('#242b35'))
        painter.restore()
