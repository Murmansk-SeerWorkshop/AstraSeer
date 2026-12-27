"""In-memory source and model pickers for the local report viewer."""
from dataclasses import dataclass
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QPlainTextEdit, QSizePolicy

from .odds_input import InputError, text_rows
from .panels import DIM, ROSE, button, label, layout


@dataclass(frozen=True)
class Model:
    path: str | None = None
    calibration: str | None = None
    view: str = 'bars'


class ModelDialog(QDialog):
    def __init__(self, parent, model):
        super().__init__(parent)
        self.setWindowTitle('本地模型')
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(485, 270)
        self.path, self.calibration = model.path, model.calibration
        box = layout(self, margin=20, spacing=14)
        box.addWidget(label('模型设置', 19, bold=True))
        box.addWidget(label('仅打开可信本地文件。训练环境与实战有差异，校准也无法消除差异。', 13, DIM))
        self.weight = self._picker(box, '选择权重', self._choose)
        self.cal = self._picker(box, '选择校准', self._choose_cal, self._clear_cal)
        view = layout(horizontal=True)
        box.addLayout(view)
        view.addWidget(label('输入视图'))
        self.view = QComboBox()
        self.view.addItem('可见读数  ·  bars', 'bars')
        self.view.addItem('完整战报  ·  full', 'full')
        self.view.setCurrentIndex(1 if model.view == 'full' else 0)
        view.addWidget(self.view, 1)
        box.addStretch()
        bottom = layout(horizontal=True)
        box.addLayout(bottom)
        bottom.addWidget(button('移除模型', self._remove, 'flat'))
        bottom.addStretch()
        bottom.addWidget(button('取消', self.reject))
        self.apply = button('加载并复算', self.accept, 'primary')
        bottom.addWidget(self.apply)
        self._update()

    def _picker(self, box, caption, choose, clear=None):
        row = layout(horizontal=True)
        box.addLayout(row)
        pick = button(caption, choose)
        row.addWidget(pick)
        name = label()
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(name, 1)
        if clear:
            self.pick_cal = pick
            self.clear_cal = button('移除', clear, 'flat')
            row.addWidget(self.clear_cal)
        return name

    def _choose(self):
        path = QFileDialog.getOpenFileName(self, '选择可信本地权重', '',
                                           '模型 (*.pt *.json)')[0]
        if path:
            self.path, self.calibration = path, None
            self._update()

    def _choose_cal(self):
        path = QFileDialog.getOpenFileName(self, '选择匹配的校准文件', '', '校准 (*.json)')[0]
        if path:
            self.calibration = path
            self._update()

    def _clear_cal(self):
        self.calibration = None
        self._update()

    def _update(self):
        checkpoint = bool(self.path and Path(self.path).suffix.lower() == '.pt')
        if not checkpoint:
            self.calibration = None
            self.view.setCurrentIndex(0)
        self.weight.setText(Path(self.path).name if self.path else '监督基线 .json  或  模型 .pt')
        self.cal.setText(Path(self.calibration).name if self.calibration else '可选，仅适用于 .pt')
        self.weight.setToolTip(escape(self.weight.text()) if self.path else '')
        self.cal.setToolTip(escape(self.cal.text()) if self.calibration else '')
        self.pick_cal.setEnabled(checkpoint)
        self.clear_cal.setEnabled(bool(self.calibration))
        self.view.setEnabled(checkpoint)
        self.apply.setEnabled(bool(self.path))

    def _remove(self):
        self.path = None
        self._update()
        self.accept()

    def model(self):
        return Model(self.path, self.calibration, self.view.currentData())


class TextDialog(QDialog):
    def __init__(self, parent, rows):
        super().__init__(parent)
        self.setWindowTitle('粘贴或修改战报')
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(560, 340)
        self.rows = []
        box = layout(self, margin=18, spacing=12)
        box.addWidget(label('决策前读数', 19, bold=True))
        box.addWidget(label('仅粘贴同一局、同一观察侧。每行一条，按回合顺序排列。', 13, DIM))
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText('第4回合 我方帝皇之戎 857/957 对方天奔流·东辉 100.0%')
        self.editor.setPlainText('\n'.join(rows))
        box.addWidget(self.editor, 1)
        bottom = layout(horizontal=True)
        box.addLayout(bottom)
        self.warning = label('', 12, ROSE)
        self.warning.setWordWrap(True)
        bottom.addWidget(self.warning, 1)
        bottom.addWidget(button('取消', self.reject))
        bottom.addWidget(button('应用战报', self._apply, 'primary'))
        self.editor.setFocus(Qt.FocusReason.OtherFocusReason)

    def _apply(self):
        try:
            self.rows = text_rows(self.editor.toPlainText())
        except InputError as exc:
            self.warning.setText(str(exc))
            return
        if not self.rows:
            self.warning.setText('请粘贴至少一条决策前读数。')
            return
        self.accept()
