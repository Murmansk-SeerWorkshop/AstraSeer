"""Offline simulator dialog. Does not import capture code or interact with a game window."""
import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout, QGridLayout,
                               QHBoxLayout, QMessageBox, QPlainTextEdit, QSpinBox, QWidget)
from pvp.advice import rank
from pvp.catalog import data, loadout, NAMES, profile, skill
from pvp.session import Match, LABELS, describe, outcome, summary
from pvp.state import Unit
from .panels import AQUA, DIM, GOLD, ROSE, STYLE, button, label, layout, panel

EXTRA = """
QPlainTextEdit { background:#101823; color:#d3e3f0; border:1px solid #2a384a;
                 padding:10px; border-radius:9px; font-size:14px; }
QComboBox { min-height:22px; }
QLabel { background:transparent; }
"""


def member(value):
    return {'uid': value} if isinstance(value, int) else deepcopy(value)


def spinner(lower, upper, value):
    widget = QSpinBox()
    widget.setRange(lower, upper)
    widget.setValue(value)
    return widget


def controls(dialog, confirm):
    row = QHBoxLayout()
    row.addStretch()
    row.addWidget(button('取消', dialog.reject, 'flat'))
    row.addWidget(button(confirm, dialog.accept, 'primary'))
    return row


class Loadout(QDialog):
    def __init__(self, item, parent):
        super().__init__(parent)
        self.item = member(item)
        self.uid = self.item['uid']
        row = profile(self.uid)
        u = Unit(side=0, slot=0, **self.item)
        self.setWindowTitle('调整配招与面板')
        box = layout(self, margin=20, spacing=13)
        box.addWidget(label(row['name']+'  ·  '+row['element'], 19, AQUA, True))
        grid = QFormLayout()
        grid.setSpacing(9)
        box.addLayout(grid)
        self.soul = QComboBox()
        for entry in row['souls']:
            self.soul.addItem(f"{entry['name']}    {entry['id']}", entry['id'])
        self.soul.setCurrentIndex(self.soul.findData(u.soul))
        grid.addRow('魂印', self.soul)
        self.slots = []
        for i, mid in enumerate(u.pp):
            select = QComboBox()
            for raw in row['skills']:
                m = skill(self.uid, raw['id'])
                if m.fifth == (i == 4):
                    kind = ('特攻' if m.special else '物攻') if m.attack else '属性'
                    select.addItem(f'{m.name}   ·   {kind} {m.power}    先制 {m.priority:+d}    PP {m.pp}', m.id)
            select.setCurrentIndex(select.findData(mid))
            self.slots.append(select)
            grid.addRow('第五技能' if i == 4 else f'技能 {i+1}', select)
        box.addWidget(label('实战面板   ·   留在 0 时按当前配置计算', 13, DIM))
        stats = QGridLayout()
        self.stats = {}
        for i, (key, text) in enumerate(NAMES.items()):
            control = spinner(0, 99999, self.item.get('panel', {}).get(key, 0))
            self.stats[key] = control
            stats.addWidget(label(text), i//3, i%3*2)
            stats.addWidget(control, i//3, i%3*2+1)
        box.addLayout(stats)
        self.soul.currentIndexChanged.connect(self.defaults)
        box.addLayout(controls(self, '应用配招'))

    def defaults(self):
        advanced = self.soul.currentData() == profile(self.uid)['souls'][-1]['id']
        for select, m in zip(self.slots, loadout(self.uid, advanced=advanced)):
            select.setCurrentIndex(select.findData(m.id))

    def settings(self):
        item = {**self.item, 'moves': [q.currentData() for q in self.slots], 'soul': self.soul.currentData()}
        item['panel'] = {key: q.value() for key, q in self.stats.items() if q.value()}
        return item

    def accept(self):
        try:
            Unit(side=0, slot=0, **self.settings())
        except ValueError as exc:
            QMessageBox.warning(self, '请检查配招', str(exc))
            return
        super().accept()


class Formation(QDialog):
    def __init__(self, setup, parent):
        super().__init__(parent)
        self.setWindowTitle('新对战 · 阵容与配招')
        self.rows = []
        self.items = {}
        box = layout(self, margin=20, spacing=14)
        box.addWidget(label('各选 1 至 6 只精灵，第一只出战。帝皇之戎首发为钺，后备为御。', 14))
        line = QHBoxLayout()
        box.addLayout(line)
        for side, key in enumerate(('left', 'right')):
            board = panel()
            grid = QGridLayout(board)
            grid.setSpacing(8)
            line.addWidget(board)
            grid.addWidget(label(LABELS[side], 16, (AQUA,ROSE)[side], True), 0, 0, 1, 3)
            slots = []
            self.rows.append(slots)
            for i in range(6):
                q = QComboBox()
                slots.append(q)
                q.addItem('空位', None)
                for uid, row in data().items():
                    q.addItem(row['name'], uid)
                if i < len(setup[key]):
                    x = member(setup[key][i])
                    self.items[side, i, x['uid']] = x
                    q.setCurrentIndex(q.findData(x['uid']))
                edit = button('配招', lambda checked=False, s=side, j=i: self.edit(s, j))
                edit.setEnabled(bool(q.currentData()))
                q.currentIndexChanged.connect(lambda index, btn=edit: btn.setEnabled(index > 0))
                grid.addWidget(label(str(i+1), color=DIM), i+1, 0)
                grid.addWidget(q, i+1, 1)
                grid.addWidget(edit, i+1, 2)
        config = QHBoxLayout()
        box.addLayout(config)
        self.seed = spinner(-2147483647, 2147483647, setup['seed'])
        self.limit = spinner(1, 1000, setup['limit'])
        self.host = QComboBox()
        self.host.addItems(LABELS)
        self.host.setCurrentIndex(setup['host'])
        for title, control in [('随机种子', self.seed), ('回合上限', self.limit), ('房主方', self.host)]:
            config.addWidget(label(title, color=DIM))
            config.addWidget(control, 1)
        order = QHBoxLayout()
        box.addLayout(order)
        self.tie_break, self.turn_end_order = QComboBox(), QComboBox()
        for title, control, key, choices in [
                ('同先制同速', self.tie_break, 'tie_break', [('房主先手', 'host'), ('随机先手', 'random')]),
                ('回合结束时', self.turn_end_order, 'turn_end_order', [('先手方优先', 'initiative'), ('房主优先', 'host')])]:
            for name, code in choices:
                control.addItem(name, code)
            control.setCurrentIndex(control.findData(setup.get(key, choices[0][1])))
            control.setToolTip('公开资料的顺序有分歧。默认按端游对战百科，可切换规则对照，所选规则随回放保存。')
            order.addWidget(label(title, color=DIM))
            order.addWidget(control, 1)
        box.addLayout(controls(self, '开始新对战'))

    def edit(self, side, index):
        uid = self.rows[side][index].currentData()
        if uid:
            key = side, index, uid
            dialog = Loadout(self.items.get(key, uid), self)
            if dialog.exec():
                self.items[key] = dialog.settings()

    def settings(self):
        teams = [[self.items.get((s, i, q.currentData()), q.currentData())
                  for i, q in enumerate(slots) if q.currentData()] for s, slots in enumerate(self.rows)]
        return dict(left=teams[0], right=teams[1], seed=self.seed.value(),
                    tie_break=self.tie_break.currentData(), turn_end_order=self.turn_end_order.currentData(),
                    host=self.host.currentIndex(), limit=self.limit.value())

    def accept(self):
        try:
            Match(**self.settings())
        except ValueError as exc:
            QMessageBox.warning(self, '请检查队伍', str(exc))
            return
        super().accept()


class Arena(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('巅峰文字模拟器 · 离线练习')
        self.setStyleSheet(STYLE+EXTRA)
        self.resize(984, 688)
        self.setMinimumSize(800, 525)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        box = layout(self, margin=18, spacing=13)
        bar = layout(horizontal=True)
        box.addLayout(bar)
        bar.addWidget(label('巅峰文字模拟器', 20, bold=True))
        self.turn = label('', 15, GOLD, True)
        bar.addWidget(self.turn)
        bar.addStretch()
        bar.addWidget(button('实战对照', self.open_reference))
        bar.addWidget(button('阵容与配招', self.configure))
        bar.addWidget(button('打开回放', self.load))
        self.save_btn = button('保存回放', self.save)
        bar.addWidget(self.save_btn)
        teams = layout(horizontal=True, spacing=12)
        box.addLayout(teams)
        self.names, self.state, self.bench, self.move = [], [], [], []
        for side, color in enumerate((AQUA, ROSE)):
            card = panel()
            teams.addWidget(card, 1)
            stack = layout(card, margin=14, spacing=7)
            name = label('', 16, color, True)
            self.names.append(name)
            stack.addWidget(name)
            state = label()
            state.setWordWrap(True)
            state.setMinimumHeight(37)
            self.state.append(state)
            stack.addWidget(state)
            others = label('', 12, DIM)
            others.setWordWrap(True)
            self.bench.append(others)
            stack.addWidget(others)
            stack.addStretch()
            picker = QComboBox()
            picker.setMinimumContentsLength(12)
            picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.move.append(picker)
            stack.addWidget(picker)
        strip = layout(horizontal=True)
        box.addLayout(strip)
        strip.addWidget(label('回合记录', 15, bold=True))
        strip.addWidget(label('★ 预选一回合推演首选。可手动更改双方出招。', 12, DIM))
        strip.addStretch()
        self.seed = label('', 12, DIM)
        strip.addWidget(self.seed)
        self.events = QPlainTextEdit()
        self.events.setReadOnly(True)
        box.addWidget(self.events, 1)
        controls_row = layout(horizontal=True)
        box.addLayout(controls_row)
        controls_row.addWidget(label('按公开机制模拟  ·  不操作游戏  ·  默认未计装备', 12, DIM))
        controls_row.addStretch()
        controls_row.addWidget(button('重开', self.restart))
        self.undo = button('退回一回合', self.back)
        self.advance = button('结算本回合', self.step, 'primary')
        controls_row.addWidget(self.undo)
        controls_row.addWidget(self.advance)
        self.rebuild()

    def configure(self):
        dialog = Formation(self.match.setup, self)
        if dialog.exec():
            self.rebuild(**dialog.settings())

    def restart(self):
        self.rebuild(**self.match.setup)

    def rebuild(self, **settings):
        self.match = Match(**settings)
        self.show_log()
        self.update_match()

    def open_reference(self):
        from .reference import offline, open_view
        open_view(self, offline(self.match.battle))

    def update_match(self):
        b = self.match.battle
        if getattr(self, 'ref_view', None) and self.ref_view.isVisible():
            from .reference import offline
            self.ref_view.refresh(offline(b))
        self.turn.setText(outcome(b) if b.done else f'第 {b.turn} 回合')
        self.seed.setText(f'{LABELS[b.order[0]]}房主   ·   种子 {b.seed}   ·   上限 {b.limit} 回合')
        self.seed.setToolTip('同先制同速' + ('房主先手' if b.tie_break == 'host' else '随机先手') +
                             '，回合结束时' + ('先手方优先' if b.turn_end_order == 'initiative' else '房主优先'))
        for side in (0, 1):
            u = b.front(side)
            self.names[side].setText(f'{LABELS[side]}    {u.name}     {u.hp} / {u.maxhp}')
            detail = summary(u).split('  ')[2:]
            self.state[side].setText('  '.join(detail) or f'{u.element}系  ·  魂印 {u.soul}  ·  当前无状态')
            self.state[side].setToolTip('   '.join(f'{name} {u.stat(k)}' for k, name in NAMES.items() if k != 'hp'))
            bench = [f'{p.name} {p.hp}' for p in b.teams[side] if p is not u]
            self.bench[side].setText('后备   '+('  /  '.join(bench) or '无'))
            q = self.move[side]
            q.clear()
            ranked = rank(b, side)
            for action in b.actions(side):
                q.addItem(('★  ' if action == ranked[0].command else '     ') + describe(b, side, action), action)
            if ranked:
                q.setCurrentIndex(q.findData(ranked[0].command))
            else:
                q.addItem('本局结束')
            q.setEnabled(not b.done)
        self.undo.setEnabled(bool(self.match.steps))
        self.save_btn.setEnabled(bool(self.match.steps))
        self.advance.setEnabled(not b.done)

    def step(self):
        self.match.play(*(q.currentData() for q in self.move))
        self.show_step(self.match.steps[-1])
        self.update_match()

    def show_step(self, step):
        lines = [f"\n—— 第 {step['turn']} 回合 ——", *step['events']]
        self.events.appendPlainText('\n'.join(lines))

    def show_log(self):
        self.events.setPlainText('\n'.join(self.match.battle.opening))
        for step in self.match.steps:
            self.show_step(step)

    def back(self):
        m = Match(**self.match.setup)
        for step in self.match.steps[:-1]:
            m.play(*step['commands'])
        self.match = m
        self.show_log()
        self.update_match()

    def save(self):
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        path, _ = QFileDialog.getSaveFileName(self, '保存文字回放', f'巅峰推演-{stamp}.json',
                                               '对战记录 (*.json)')
        if path:
            try:
                self.match.save(path)
                self.events.appendPlainText('已保存回放   '+path)
            except FileExistsError:
                QMessageBox.information(self, '文件已存在', '为保留旧回放，请选择新的文件名。')
            except OSError as exc:
                QMessageBox.warning(self, '无法保存', str(exc))

    def load(self):
        path, _ = QFileDialog.getOpenFileName(self, '选择回放或阵容', '', '对战记录 (*.json)')
        if path:
            try:
                x = json.loads(Path(path).read_text(encoding='utf-8-sig'))
                if not isinstance(x, dict):
                    raise ValueError('请选择模拟器保存的 JSON 回放或阵容。')
                if 'format' not in x:
                    self.rebuild(**x)
                    return
                self.match = Match.replay(x)
                self.show_log()
                self.events.appendPlainText('模拟回放一致性校验通过，未与实机比对。可退回任意回合重新选招。')
                self.update_match()
            except (OSError, ValueError, TypeError, KeyError) as exc:
                QMessageBox.warning(self, '回放校验失败', str(exc))
