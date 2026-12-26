"""Read-only local reference for both native windows. No capture, player or input hooks."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
                               QHeaderView, QLineEdit, QMessageBox, QPlainTextEdit, QTabWidget,
                               QTableWidget, QTableWidgetItem, QWidget)
from pvp import imitation as im
from pvp.evidence import audit, stamp
from .panels import AQUA, DIM, GOLD, STYLE, button, label, layout

EXTRA = """
QTabWidget::pane { border:0; }
QTabBar::tab { padding:10px 16px; color:#9fb1c2; border-bottom:2px solid #293544; }
QTabBar::tab:selected { color:#53e1bf; border-color:#53e1bf; }
QTableWidget, QPlainTextEdit { background:#101823; alternate-background-color:#151f2c;
    selection-background-color:#21423f; selection-color:#edfcfa; border:1px solid #293647;
    border-radius:8px; padding:5px; }
QPlainTextEdit { padding:14px; font-size:14px; }
QHeaderView::section { border:0; color:#a3b8cd; background:#202d3d; padding:8px; }
QHeaderView { background:#101823; }
QCheckBox { color:#bfd0e2; }
"""


def current(row):
    """Use the last confirmed name, avoiding fuzzy OCR matches for a new subject."""
    if not row or row['me'].get('source') not in ('ocr','manual'):
        return None
    me, foe = row['me'], row['enemy']
    values = [p.get('pct') for p in (me,foe)]
    if not all(type(x) in (int,float) and 0 < x <= 100 for x in values):
        return None
    other = foe.get('id') if foe.get('source') in ('ocr','manual') else None
    try:
        return im.Scene(me.get('id'),row['turn'],max(1,round(values[0])),other,max(1,round(values[1])))
    except ValueError:
        return None


def offline(battle):
    u,v = battle.front(0),battle.front(1)
    if battle.done or not u.hp or not v.hp or battle.turn > 999:
        return None
    return im.Scene(u.uid,battle.turn,max(1,round(100*u.hp/u.maxhp)),v.uid,max(1,round(100*v.hp/v.maxhp)))


def open_view(parent, scene):
    try:
        if not getattr(parent, 'ref_view', None):
            parent.ref_view = Reference(parent)
        view = parent.ref_view
        view.refresh(scene, opening=True)
        view.showNormal()
        view.raise_()
        view.activateWindow()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        QMessageBox.warning(parent,'无法读取实战资料',str(exc))


def table(headers):
    t = QTableWidget(0,len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(38)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return t


def put_row(t,i,values,highlight):
    for j,value in enumerate(values):
        item = QTableWidgetItem(str(value))
        item.setToolTip(str(value))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if j == highlight:
            item.setForeground(QColor(AQUA))
        t.setItem(i,j,item)


class Reference(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.model = im.history()
        self.scene = None
        self.links = []
        self.setWindowTitle('圣皇实战对照')
        self.setStyleSheet(STYLE+EXTRA)
        self.resize(872,578)
        self.setMinimumSize(738,445)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint,True)
        box = layout(self,margin=19,spacing=9)
        head = layout(horizontal=True)
        box.addLayout(head)
        head.addWidget(label('圣皇实战对照',20,bold=True))
        head.addStretch()
        head.addWidget(label('归山老犬   /   2026-12-25   /   AlphaSeer',13,DIM))
        tabs = QTabWidget()
        box.addWidget(tabs,1)
        main = QWidget()
        tabs.addTab(main,'出招片段')
        stack = layout(main,spacing=10)
        bar = layout(horizontal=True)
        stack.addSpacing(3)
        stack.addLayout(bar)
        self.actor = QComboBox()
        for uid in sorted(self.model.actions,key=lambda u:(u!=4950,im.name(u))):
            self.actor.addItem(im.name(uid),uid)
        bar.addWidget(self.actor)
        self.focus = button('跟随我方',self.follow)
        bar.addWidget(self.focus)
        bar.addStretch()
        self.all_rows = QCheckBox('包含只有横幅读数的片段')
        bar.addWidget(self.all_rows)
        self.context = label('',14,AQUA,True)
        self.context.setWordWrap(True)
        stack.addWidget(self.context)
        self.counts = label('',13,DIM)
        self.counts.setWordWrap(True)
        stack.addWidget(self.counts)
        self.table = table(['播放位置','分段 / 回合','我方体力','选招时对手','左方技能横幅','对方体力'])
        for col,width in ((0,95),(1,108),(2,80),(5,86)):
            self.table.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(col,width)
        stack.addWidget(self.table,1)
        line = layout(horizontal=True)
        stack.addLayout(line)
        self.link = QLineEdit()
        self.link.setReadOnly(True)
        line.addWidget(self.link,1)
        self.copy = button('复制时间链接',self.copy_url)
        line.addWidget(self.copy)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setPlainText(audit())
        tabs.addTab(self.report,'实机核对和复测')
        d = im.corpus()
        self.misses = table(['分段 / 回合','我方精灵','录像横幅','首选预测','常用招基线'])
        self.misses.setRowCount(len(d.test))
        for i,x in enumerate(d.test):
            uid = x.scene.actor
            counts = self.model.observed(uid)
            choices = self.model.compare(x.scene)
            baseline = min(counts,key=lambda k:(-counts[k],k)) if counts else None
            desc = [f'{x.segment} / {x.scene.turn}',im.name(uid),im.move(uid,x.skill),
                    im.move(uid,choices[0].skill) if choices else '缺样本',
                    im.move(uid,baseline) if baseline else '缺样本']
            put_row(self.misses,i,desc,3 if desc[2]==desc[3] else 2)
        tabs.addTab(self.misses,'留出回合复算')
        note = label('只展示录像中读到的出招。可能有误读，不代表本回合可用、最优或由 AI 自动选择。',12,GOLD)
        note.setWordWrap(True)
        box.addWidget(note)
        self.actor.currentIndexChanged.connect(self.populate)
        self.all_rows.toggled.connect(self.populate)
        self.table.itemSelectionChanged.connect(self.show_link)
        self.refresh(None)

    def refresh(self, scene, opening=False):
        previous = self.scene
        self.scene = scene
        self.focus.setEnabled(bool(scene and scene.actor in self.model.actions))
        if self.focus.isEnabled() and (opening or previous is None or self.actor.currentData()==previous.actor):
            self.follow()
        else:
            self.populate()

    def follow(self):
        if self.scene:
            i = self.actor.findData(self.scene.actor)
            if i >= 0 and i != self.actor.currentIndex():
                self.actor.setCurrentIndex(i)
                return
        self.populate()

    def populate(self):
        actor = self.actor.currentData()
        scene = self.scene
        rows = list(self.model.actions[actor])
        pairs = {x.frame:x for x in self.model.pairs if x.scene.actor==actor}
        counts = self.model.observed(actor)
        summary = '   /   '.join(f'{im.move(actor,k)} ×{n}' for k,n in counts.most_common())
        self.counts.setText(f'学习段共 {len(rows)} 条，局面清楚 {len(pairs)} 条    ·    '+summary)
        if not self.all_rows.isChecked():
            rows = [r for r in rows if r['frame'] in pairs]
        if scene and scene.actor==actor:
            self.context.setText(f'第 {scene.turn} 回合   ·   我方 {scene.hp}%   对   {im.name(scene.foe)} '
                                 f'{scene.foe_hp}%    /    按局面相似程度排列')
            rows.sort(key=lambda r: -im.similarity(scene,pairs[r['frame']].scene)
                      if r['frame'] in pairs else 0)
        elif scene and scene.actor not in self.model.actions:
            self.context.setText(f'{im.name(scene.actor)}暂无样本，当前浏览 {im.name(actor)}。')
        else:
            self.context.setText('浏览学习段   ·   按录像时间排列，体力由画面估读，回合为估计值')
        self.links = []
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for i,r in enumerate(rows):
            x = pairs.get(r['frame'])
            sec = x.before if x else r['sec']
            link = f'https://www.bilibili.com/video/{im.SOURCE["bvid"]}/?t={sec}'
            self.links.append(link)
            values = [stamp(sec), f"{r['segment']} / {r['turn']}", f'{x.scene.hp}%' if x else '—',
                      im.name(x.scene.foe) if x else '仅横幅', im.move(actor,r['skill']),
                      f'{x.scene.foe_hp}%' if x else '—']
            put_row(self.table,i,values,4)
        if rows:
            self.table.selectRow(0)
        else:
            self.context.setText('没有可核对的出招前读数，可勾选上方选项查看仅有横幅的片段。')
        self.show_link()

    def show_link(self):
        i = self.table.currentRow()
        valid = 0 <= i < len(self.links)
        self.link.setText(self.links[i] if valid else '')
        self.copy.setEnabled(valid)
        self.copy.setText('复制时间链接')

    def copy_url(self):
        if self.link.text():
            QApplication.clipboard().setText(self.link.text())
            self.copy.setText('已复制')
