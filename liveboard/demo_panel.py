"""Single-player offline practice and opt-in recording, with a human-only review."""
import re
import sys

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QGridLayout,
                               QLineEdit, QPlainTextEdit, QScrollArea, QSizePolicy, QSpinBox,
                               QStackedWidget, QToolTip, QWidget)

from pvp import catalog
from pvp.session import lineup
from tools import record_demo as cli
from .demo_panel_board import BattleBoard, Fronts
from .demo_panel_session import DemoError, DemoSession
from .panels import AQUA, DIM, GOLD, STYLE, WHITE, button, label, layout, panel


EXTRA = """
QWidget#demo { background:#0c111a; }
QWidget#settings, QWidget#play, QWidget#review { background:transparent; }
QFrame#panel { background:#131e2b; border:1px solid #273747; border-radius:11px; }
QFrame#footer { background:#121d2a; border:1px solid #273747; border-radius:10px; }
QPushButton#member { padding:7px 3px; background:#1a293a; color:#dbe7f4; }
QPushButton#member:hover { border-color:#53e1bf; }
QPushButton#member:checked { background:#153b38; border-color:#368b77; color:#86f2da; }
QPushButton#member:disabled { background:#111b27; color:#8093aa; border-color:#263342; }
QLineEdit:disabled { background:#111b26; border-color:#253142; color:#7b8b9d; }
QCheckBox { spacing:8px; font-size:14px; font-weight:600; }
QPlainTextEdit { color:#dbe7f4; background:#0f1823; padding:10px;
    selection-background-color:#24594c; border:1px solid #273747; border-radius:8px; }
"""
GROUPS = {'train': '训练组', 'validation': '验证组', 'test': '测试组'}


def _combo(options, name):
    field = QComboBox()
    field.setAccessibleName(name)
    for data, text in options.items():
        field.addItem(text, data)
    return field


def _secret(name, placeholder):
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setAccessibleName(name)
    field.setPlaceholderText(placeholder)
    return field


def _note(text):
    widget = label(text, 13, DIM)
    widget.setWordWrap(True)
    return widget


class DemoPanel(QWidget):
    """Only one side is human. The referee never lends a live Battle to a widget."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('离线对练 · 人工示范')
        self.setObjectName('demo')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(STYLE + EXTRA)
        self.resize(1020, 740)
        self.session = None
        self._selection = None
        root = layout(self, margin=18, spacing=12)
        top = layout(horizontal=True, spacing=16)
        root.addLayout(top)
        top.addWidget(label('离线对练', 22, WHITE, True))
        self.mode = label('', 14, AQUA, True)
        top.addWidget(self.mode)
        self.phase = label('', 15, WHITE, True)
        top.addStretch()
        top.addWidget(self.phase)
        self.cancel = button('放弃本局', self._discard, 'close')
        top.addWidget(self.cancel)

        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)
        self.settings = self._page('settings', self._setup)
        self.play = self._page('play', self._battle)
        self.review = self._page('review', self._review)

        footer = panel('footer')
        bottom = layout(footer, horizontal=True, margin=12, spacing=16)
        root.addWidget(footer)
        self.status = _note('')
        bottom.addWidget(self.status, 1)
        self.start = button('开始练习', self._start, 'primary')
        self.submit = button('确认行动', self._submit, 'primary')
        self.save = button('确认并保存', self._save, 'primary')
        self.finish = button('返回开局', self._discard, 'primary')
        for control in (self.start, self.submit, self.save, self.finish):
            bottom.addWidget(control)

        self.split.currentIndexChanged.connect(self._pool)
        self.record.toggled.connect(self._recording)
        self.team_size.valueChanged.connect(self._ready)
        for field in (self.team, self.seed, self.source):
            field.textChanged.connect(self._ready)
        self.confirmed.toggled.connect(self._consent)
        self._discard()

    def _page(self, name, build):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName(name)
        build(page)
        scroll.setWidget(page)
        self.pages.addWidget(scroll)
        return scroll

    def _setup(self, page):
        box = layout(page, horizontal=True, spacing=14)
        options = panel()
        left = layout(options, margin=16, spacing=13)
        box.addWidget(options, 3)
        left.addWidget(label('对局设置', 17, WHITE, True))
        self.split = _combo(GROUPS, '数据分组')
        self.side = _combo({0: '左方', 1: '右方'}, '我方位置')
        self.inventory = _combo({'practice': '四种各一份', 'none': '不带药剂',
                                 'mixed': '随机库存'}, '我方与对方的库存模式')
        self.team_size = QSpinBox()
        self.team_size.setRange(1, 6)
        self.team_size.setValue(3)
        self.team_size.setSuffix(' 只')
        self.team_size.setAccessibleName('每队数量')
        self.seed = _secret('复现种子', '可选，留空随机')
        form = QGridLayout()
        form.setColumnStretch(1, 1)
        form.setSpacing(11)
        left.addLayout(form)
        for i, (text, field) in enumerate((('数据分组', self.split), ('我方位置', self.side),
                                           ('每队数量', self.team_size), ('药剂', self.inventory),
                                           ('复现种子', self.seed))):
            form.addWidget(label(text, 13, DIM), i, 0)
            form.addWidget(field, i, 1)
        left.addWidget(_note('使用标准池首选配置。分组决定可用阵容，对手由系统配队。'))
        left.addSpacing(3)
        left.addWidget(panel('hairline'))
        self.record = QCheckBox('采集本局人工示范')
        left.addWidget(self.record)
        self.source = _secret('匿名来源码', '填写固定的匿名来源码')
        left.addWidget(self.source)
        left.addWidget(_note('同一人请沿用同一码和同一分组，避开姓名与账号。只有完整终局并复核确认后才会保存。'))
        left.addStretch()

        roster = panel()
        box.addWidget(roster, 5)
        right = layout(roster, margin=16, spacing=11)
        title = layout(horizontal=True)
        right.addLayout(title)
        title.addWidget(label('我方阵容', 17, WHITE, True))
        self.count = label('', 14, AQUA, True)
        title.addWidget(self.count)
        title.addStretch()
        self.reset_team = button('清空阵容', lambda: self.team.setText(''), 'flat')
        title.addWidget(self.reset_team)
        right.addWidget(_note('按出场顺序点选，第一只首发。再次点击可移除，全部留空则自动配队。'))
        self.team = QLineEdit()
        self.team.setAccessibleName('我方阵容')
        self.team.setPlaceholderText('也可输入编号或全名，用逗号或空格分隔')
        right.addWidget(self.team)
        self.members = {}
        self.grid = QGridLayout()
        self.grid.setSpacing(8)
        right.addLayout(self.grid, 1)
        for uid in sorted(catalog.DEFAULT):
            control = button('', lambda checked, uid=uid: self._toggle(uid), 'member')
            control.setParent(roster)
            control.setCheckable(True)
            control.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            control.setMaximumHeight(54)
            self.members[uid] = control
        for column in range(3):
            self.grid.setColumnStretch(column, 1)

    def _battle(self, page):
        box = layout(page, spacing=10)
        self.board = BattleBoard()
        self.board.chosen.connect(self._select)
        box.addWidget(self.board, 1)
        self.last = _note('')
        box.addWidget(self.last)

    def _review(self, page):
        box = layout(page, spacing=12)
        self.result = label('', 21, AQUA, True)
        box.addWidget(self.result)
        self.final_fronts = Fronts()
        box.addWidget(self.final_fronts)
        box.addWidget(_note('以下是本方逐步选择，包含受控或被打断后未执行的指令。'))
        self.history = QPlainTextEdit()
        self.history.setAccessibleName('本方操作复核')
        self.history.setReadOnly(True)
        box.addWidget(self.history, 1)
        self.notice = _note('示范含双方配置、库存、结算种子和全部指令，只有我方标记为人工。请仅保存在可信设备上。')
        box.addWidget(self.notice)
        self.confirmed = QCheckBox('我已复核本方操作，确认每一步均由本人选择，同意本地保存')
        box.addWidget(self.confirmed)

    def _message(self, text, color=DIM):
        self.status.setStyleSheet(f'font-size:14px;color:{color}')
        self.status.setText(text)

    def _show(self, page):
        QToolTip.hideText()
        self.pages.setCurrentWidget(page)
        page.verticalScrollBar().setValue(0)
        review = page is self.review and self.session.recording
        self.cancel.setVisible(page is self.play or review)
        self.start.setVisible(page is self.settings)
        self.start.setEnabled(False)
        self.submit.setVisible(page is self.play)
        self.submit.setEnabled(False)
        self.save.setVisible(review)
        self.save.setEnabled(False)
        self.finish.setVisible(page is self.review and not review)

    def _pool(self):
        if self.session is not None:
            return
        arena = cli.TextArena(split=self.split.currentData())
        self._allowed = arena.pool
        self._season = arena.season
        self.team.setText('')
        for control in self.members.values():
            self.grid.removeWidget(control)
            control.hide()
        for i, uid in enumerate(self._allowed):
            control = self.members[uid]
            self.grid.addWidget(control, i // 3, i % 3)
            control.show()
        self._ready()

    def _recording(self):
        active = self.record.isChecked()
        self.source.setEnabled(active)
        if not active:
            self.source.setText('')
        self.start.setText('开始对练' if active else '开始练习')
        self._ready()

    def _lineup(self):
        value = self.team.text().strip()
        selected = lineup(value.replace('、', ' '))
        if value and not selected:
            raise ValueError
        return selected

    def _toggle(self, uid):
        try:
            selected = self._lineup()
        except ValueError:
            self._ready()
            return
        if uid in selected:
            selected.remove(uid)
        else:
            selected.append(uid)
        self.team.setText('，'.join(catalog.profile(i)['name'] for i in selected))

    def _ready(self):
        if self.session is not None:
            return
        record = self.record.isChecked()
        size = self.team_size.value()
        self.mode.setText('人工示范' if record else '自由练习')
        self.phase.setText('准备开局')
        error = ''
        try:
            team = self._lineup()
        except ValueError:
            team = []
            error = '请填写标准池中的完整名称或编号。'
        self.count.setText(f'{len(team)} / {size}' if team else f'自动 · {size} 只')
        for uid, control in self.members.items():
            if uid not in self._allowed:
                continue
            info = catalog.profile(uid)
            chosen = uid in team
            prefix = f'{team.index(uid) + 1}  ' if chosen else ''
            control.setText(prefix + info['name'])
            control.setChecked(chosen)
            control.setToolTip(f"{info['name']} · {info['element']} · {uid}")
            control.setEnabled(chosen or (not error and len(team) < size
                                          and self._season.allows([*team, uid])))
        if not error:
            if any(i not in self._allowed for i in team):
                error = '阵容含本组不可用的精灵，请从下方名单重新选择。'
            elif not self._season.allows(team):
                error = '同队不可重复，且需符合本地赛季分组限制。'
            elif len(team) not in (0, size):
                error = f'请选满 {size} 只，或清空阵容自动配队。'
            elif self.seed.text() and (not re.fullmatch('[0-9]{1,19}', self.seed.text())
                                       or int(self.seed.text()) >= 2**63):
                error = '种子需为 0 至 9223372036854775807 的整数，也可留空。'
            elif record and not re.fullmatch('[A-Za-z0-9_-]{1,80}', self.source.text()):
                error = '请填入 1～80 位匿名来源码，仅限英文字母、数字、短横线和下划线。'
        self.start.setEnabled(not error)
        hint = '本局可在终局复核后保存。' if record else '练习不会创建文件，也不能事后转为示范。'
        self._message(error or hint, GOLD if error else DIM)

    def _start(self):
        if self.session is not None or not self.start.isEnabled():
            return
        try:
            self.session = DemoSession(
                split=self.split.currentData(), side=self.side.currentData(), size=self.team_size.value(),
                inventory=self.inventory.currentData(), team=self._lineup() or None,
                seed=int(self.seed.text()) if self.seed.text() else None,
                source=self.source.text() if self.record.isChecked() else None, opponent='random')
        except DemoError as exc:
            self._message(str(exc), GOLD)
            return
        self._show(self.play)
        # setText also drops QLineEdit undo history.
        for field in (self.team, self.source, self.seed):
            field.setText('')
        for member in self.members.values():
            member.setChecked(False)
            member.setText('')
            member.setToolTip('')
        self.cancel.setText('放弃本局')
        self._refresh()

    def _refresh(self):
        game = self.session
        self._selection = None
        self.submit.setEnabled(False)
        QToolTip.hideText()
        if game.outcome is not None:
            self.board.clear()
            self.last.clear()
            self._show(self.review)
            self.phase.setText('终局复核' if game.recording else '练习结束')
            self.result.setText(f'{game.outcome}   ·   {len(game.history)} 步   ·   {GROUPS[game.split]}')
            self.final_fronts.display(game.view)
            self.history.setPlainText('\n\n'.join(game.history))
            self.notice.setVisible(game.recording)
            self.confirmed.setVisible(game.recording)
            self.confirmed.setChecked(False)
            if game.recording:
                self._message('核对每一步后勾选确认。放弃或关闭窗口将丢弃本局。')
            else:
                self._message('练习已结束，未保存示范。')
            return
        view = game.view
        if view['replacement']:
            phase = '等待补位' if view['wait'] else '补位'
            prompt = '对方需要补位，请选择等待后确认。' if view['wait'] else '请选择接替出场的成员。'
        elif view['wait']:
            phase, prompt = '等待', '本回合没有其他可用行动，请选择等待后确认。'
        else:
            phase, prompt = '出招', '选中一项行动后点击确认。灰色选项当前不可用。'
        self.phase.setText(f"第 {view['turn']} 回合  ·  {phase}")
        self.board.display(view)
        self.last.setText(game.history[-1] if game.history else '')
        self.last.setVisible(bool(game.history))
        self._message(prompt)

    def _select(self, index):
        if self.pages.currentWidget() is not self.play or not 0 <= index < cli.ACTION_COUNT:
            return
        view = self.session.view
        if not view['mask'][index]:
            return
        self._selection = index
        self.board.select(index)
        detail = cli.label(view, index)
        if index < cli.SKILL_SLOTS and not view['wait']:
            me = view['me']
            move = catalog.skill(me['uid'], me['skills'][index]['id'])
            kind = '特殊攻击' if move.special else '物理攻击'
            detail += f'  ·  {kind}  基础威力 {move.power}' if move.attack else '  ·  属性技能'
        self._message(detail, AQUA)
        self.submit.setEnabled(True)

    def _submit(self):
        if self._selection is None or not self.submit.isEnabled():
            return
        index, self._selection = self._selection, None
        self.submit.setEnabled(False)
        try:
            self.session.play(index)
            self._refresh()
        except DemoError as exc:
            self._discard()
            self._message(str(exc), GOLD)

    def _consent(self):
        ready = (self.pages.currentWidget() is self.review and self.session.recording
                 and self.confirmed.isChecked())
        self.save.setEnabled(ready)

    def _save(self):
        if not self.save.isEnabled() or not self.confirmed.isChecked():
            return
        self.confirmed.setChecked(False)
        try:
            self.session.save(confirmed=True)
        except DemoError as exc:
            self._message(str(exc), GOLD)
            return
        self._discard()
        self._message('已通过整局和同目录验收，保存到 .cache/human/records/。', AQUA)

    def _discard(self):
        if self.session is not None:
            self.session.cancel()
        self.session = self._selection = None
        self._show(self.settings)
        self.board.clear()
        self.final_fronts.clear()
        self.last.clear()
        self.history.clear()
        self.result.clear()
        self.confirmed.setChecked(False)
        self._pool()
        self.seed.setText('')
        self.record.setChecked(False)
        self._recording()

    def closeEvent(self, event):
        self._discard()
        super().closeEvent(event)

    def showEvent(self, event):
        if not self.isWindow():
            self.window().installEventFilter(self)
        super().showEvent(event)

    def eventFilter(self, watched, event):
        # A previously hidden tab receives no close event when its host closes.
        # Ignore tab changes, ignored close requests and window-manager minimization.
        if event.type() == QEvent.Type.Hide and not event.spontaneous() and watched is self.window():
            self._discard()
        return super().eventFilter(watched, event)


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    window = DemoPanel()
    window.show()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
