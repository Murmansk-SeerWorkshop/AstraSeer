"""One human seat's decision screen. The caller owns confirmation and play."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QProgressBar, QPushButton, QSizePolicy, QStyle,
                               QStyleOptionButton, QStylePainter, QWidget)

from pvp import catalog, items
from pvp.rl.actions import ACTION_COUNT, ITEM_START, SKILL_SLOTS
from tools.record_demo import _name, _status
from .panels import AQUA, DIM, GOLD, ROSE, STYLE, WHITE, label, layout, panel, text


_STYLE = """
QWidget#battleBoard { background:#0c111a; }
QProgressBar { background:#2a384a; border:0; border-radius:3px; }
QPushButton#action { padding:0; min-height:68px; border-radius:9px; background:#1a2737; }
QPushButton#action:hover, QPushButton#action:focus { background:#24394a; border-color:#7ba1ba; }
QPushButton#action:disabled { background:#121b27; border-color:#222e3e; }
QPushButton#action:checked { background:#143933; border:2px solid #53e1bf; }
"""


def _last(team, item):
    # An announced skill may belong to someone who is no longer in front.
    names = [f"{_name(u)} · {catalog.skill(u['uid'], u['last_used']).name}"
             for u in team if u['last_used']]
    if item is not None:
        names.append(items.ITEMS[item].name)
    return '、'.join(names) or '暂无公开动作'


class _Front(QWidget):
    def __init__(self, title, color):
        super().__init__()
        card = panel()
        layout(self).addWidget(card)
        box = layout(card, margin=12, spacing=6)
        header = layout(horizontal=True, spacing=10)
        box.addLayout(header)
        header.addWidget(label(title, 13, color, True))
        self.name = label('', 17, WHITE, True)
        self.element = label('', 12, DIM)
        self.hp = label('', 16, color, True)
        header.addWidget(self.name)
        header.addWidget(self.element, 1)
        header.addWidget(self.hp)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setRange(0, 1000)
        self.bar.setStyleSheet('QProgressBar::chunk { background:' + color + '; border-radius:3px; }')
        box.addWidget(self.bar)
        self.status, self.last = label(), label('', 13, DIM)
        for line in (self.status, self.last):
            line.setWordWrap(True)
            box.addWidget(line)

    def clear(self):
        for field in (self.name, self.element, self.hp, self.status, self.last):
            field.clear()
        self.bar.setValue(0)

    def display(self, unit, bench, last_item, *, own):
        self.name.setText(_name(unit))
        self.element.setText(unit['element'])
        states = [_status(unit)]
        if own:
            self.hp.setText(f"{unit['hp']}/{unit['max']}")
            level = unit['hp'] / unit['max'] if unit['max'] else 0
            for title, key in (('护盾', 'shield'), ('护罩', 'cover'), ('副位体力', 'reserve_hp')):
                if unit[key]:
                    states.append(f'{title} {unit[key]}')
        else:
            self.hp.setText(f"{unit['pct']:g}%")
            level = unit['pct'] / 100
        self.bar.setValue(round(1000 * level))
        self.status.setText('  ·  '.join(filter(None, states)) or '无异常或能力变化')
        self.last.setText('上步  ' + _last([unit, *bench], last_item))


class Fronts(QWidget):
    """Use the same visibility rules during play and at the terminal review."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(_STYLE)
        row = layout(self, horizontal=True)
        self.me, self.enemy = _Front('我方', AQUA), _Front('对方', ROSE)
        row.addWidget(self.me, 1)
        row.addWidget(self.enemy, 1)

    def clear(self):
        self.me.clear()
        self.enemy.clear()

    def display(self, view):
        self.me.display(view['me'], view['bench'], view['own_last_item'], own=True)
        self.enemy.display(view['enemy'], view['enemy_bench'], view['foe_last_item'], own=False)


class _Action(QPushButton):
    """Keep native keyboard and accessibility behavior, with separate text styles."""
    def __init__(self, slot):
        super().__init__()
        self.slot = slot
        self.setObjectName('action')
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setMinimumWidth(140)

    def nextCheckState(self):
        # Clicking requests a selection. Only the enclosing dialog accepts it.
        pass

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ''
        painter.drawControl(QStyle.ControlElement.CE_PushButton, option)
        if self.text():
            roomy = self.height() >= 88 and self.width() >= 176
            title, line, size = (25, 22, 14) if roomy else (22, 18, 12)
            x, y = 11, (self.height() - title - 2*line) // 2
            width = self.width() - 2*x
            main, sub, accent = WHITE, '#b1c3d6', AQUA if self.slot < ITEM_START else GOLD
            if not self.isEnabled():
                main, sub, accent = '#8093aa', '#74869e', '#74869e'
            text(painter, x, y, 21, title, f'{self.slot:02d}', size, accent, True, numeric=True)
            lines = self.text().splitlines()
            text(painter, x+23, y, width-23, title, lines[0], size+2, main, True)
            for i, detail in enumerate(lines[1:]):
                text(painter, x, y+title+i*line, width, line, detail, size, sub)
        painter.end()


def _action_text(view, slot):
    # Disabled actions keep their own slot information. Nothing is inferred from PP.
    if slot == 0 and view['wait']:
        return '等待\n' + ('等待对方补位' if view['replacement'] else '跳过本回合')
    if slot < SKILL_SLOTS:
        moves = view['me']['skills']
        if slot >= len(moves):
            return '—'
        row = moves[slot]
        move = catalog.skill(view['me']['uid'], row['id'])
        return (f"{move.name}\n{move.element}  ·  先制 {move.priority:+d}\n"
                f"PP {row['pp']}/{row['max_pp']}")
    if slot < ITEM_START:
        index = slot - SKILL_SLOTS
        if index >= len(view['bench']):
            return '—'
        ally = view['bench'][index]
        notes = [ally['element'], _status(ally)]
        if view['replacement'] and view['mask'][slot]:
            notes.append('可补位')
        detail = '  ·  '.join(filter(None, notes))
        return f"{_name(ally)}\n{detail}\nHP {ally['hp']}/{ally['max']}"
    key = items.ITEM_IDS[slot - ITEM_START]
    item = items.ITEMS[key]
    effects = item.describe().replace(' · ', '\n')
    return f"{item.name} ×{view['inventory'][key]}\n{effects}"


class BattleBoard(QWidget):
    """Display a single TextArena.report(side). No referee or policy is retained."""
    chosen = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('battleBoard')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(STYLE + _STYLE)
        box = layout(self, spacing=9)
        self.fronts = Fronts()
        box.addWidget(self.fronts)
        self.revealed, self.seen = label(), label()
        for title, field in (('对方已公开技能', self.revealed), ('对方曾登场', self.seen)):
            row = layout(horizontal=True)
            header = label(title, 13, DIM)
            header.setMinimumWidth(header.fontMetrics().horizontalAdvance('对方已公开技能'))
            row.addWidget(header)
            field.setWordWrap(True)
            row.addWidget(field, 1)
            box.addLayout(row)
        self.buttons = []
        self.bench_title = label('后备', 14, WHITE, True)
        for title, end in ((label('技能', 14, AQUA, True), SKILL_SLOTS),
                           (self.bench_title, ITEM_START), (label('药剂', 14, GOLD, True), ACTION_COUNT)):
            row = layout(horizontal=True)
            box.addLayout(row, 1)
            row.addWidget(title)
            for i in range(len(self.buttons), end):
                action = _Action(i)
                action.clicked.connect(lambda checked=False, slot=i: self.chosen.emit(slot))
                row.addWidget(action, 1)
                self.buttons.append(action)
        self.clear()

    def select(self, index):
        for i, action in enumerate(self.buttons):
            action.setChecked(i == index and action.isEnabled())

    def clear(self):
        self.fronts.clear()
        self.revealed.clear()
        self.seen.clear()
        self.bench_title.setText('后备')
        for action in self.buttons:
            action.setChecked(False)
            action.setEnabled(False)
            action.setText('')
            action.setToolTip('')

    def display(self, view):
        self.clear()
        mask = view['mask']
        if len(mask) != ACTION_COUNT or any(type(on) is not bool for on in mask):
            raise ValueError('单侧动作掩码不完整。')
        enemy = view['enemy']
        self.fronts.display(view)
        self.revealed.setText('、'.join(catalog.skill(enemy['uid'], mid).name
                                      for mid in enemy['revealed']) or '尚未公开')
        self.seen.setText('   ·   '.join(f"{_name(u)} {u['pct']:g}%" for u in view['enemy_bench'])
                          or '暂无其他成员')
        if view['replacement'] and not view['wait']:
            self.bench_title.setText('补位')
        for i, action in enumerate(self.buttons):
            info = _action_text(view, i)
            action.setText(info)
            action.setToolTip(info.replace('\n', ' · '))
            action.setEnabled(mask[i])
