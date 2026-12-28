"""Host-only grid alignment controls."""

from PySide6.QtCore import QEvent, QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox, QCheckBox, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from grid import Tool


class GridControls(QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("gridControls")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(5)
        layout.addLayout(row)
        self.step = QDoubleSpinBox()
        self.step.setMinimum(1)
        self.step.setDecimals(2)
        self.step.returnPressed.connect(self.confirm_step)
        self.step.setToolTip("Сторона квадратной клетки в пикселях исходного PNG")
        self.offset_x = QSpinBox()
        self.offset_y = QSpinBox()
        for box, label in ((self.step, "Клетка, пикс."), (self.offset_x, "Сдвиг X"),
                           (self.offset_y, "Сдвиг Y")):
            box.setAccessibleName(label)
            box.setKeyboardTracking(False)
            box.installEventFilter(self)
            box.valueChanged.connect(self.apply_numbers)
            box.setButtonSymbols(QAbstractSpinBox.NoButtons)
            box.setAlignment(Qt.AlignCenter)
            row.addWidget(QLabel(label))
            adjust = QHBoxLayout()
            adjust.setSpacing(2)
            adjust.addWidget(self.step_button("−", box.stepDown))
            adjust.addWidget(box)
            adjust.addWidget(self.step_button("+", box.stepUp))
            row.addLayout(adjust)
            row.addSpacing(4)
        row.addStretch()
        self.lines = QCheckBox("Показывать сетку ведущему")
        self.lines.setChecked(True)
        self.lines.setToolTip("Служебные линии видны только на карте ведущего")
        self.lines.toggled.connect(self.toggle_lines)

        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.tools = {}
        for tool, label, tip in (
            (Tool.MEASURE, "По двум линиям",
             "Щёлкните по двум соседним вертикальным или горизонтальным линиям сетки на PNG. "
             "Расстояние между ними станет размером клетки"),
            (Tool.ORIGIN, "Начало сетки",
             "Щёлкните по пересечению линий карты. Для точной подгонки используйте + и − рядом со сдвигами X и Y"),
            (Tool.AREA, "Игровая область",
             "Нажмите кнопку и протяните рамку по карте. За её пределами клетки не открываются"),
        ):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setToolTip(tip)
            button.clicked.connect(lambda checked, t=tool: self.pick(t, checked))
            self.tools[tool] = button
            actions.addWidget(button, 1)
        self.full_area = QPushButton("Сбросить границы")
        self.full_area.setToolTip("Расширить границы игровой области до краёв PNG. Туман сохранится.")
        self.full_area.clicked.connect(lambda: view.adjust_grid(area=view.source.rect()))
        actions.addWidget(self.full_area)
        view.grid_changed.connect(self.sync)
        view.tool_changed.connect(self.sync_tool)
        self.sync_tool()

    @staticmethod
    def step_button(text, action):
        button = QToolButton()
        button.setText(text)
        button.setAutoRepeat(True)
        button.setFixedSize(23, 30)
        button.clicked.connect(action)
        return button

    def eventFilter(self, obj, event):
        # An unfinished numeric edit owns Ctrl+Z. Once applied, revert the last map action.
        if (event.type() == QEvent.KeyPress and event.key() == Qt.Key_Z
                and event.modifiers() == Qt.ControlModifier and not obj.lineEdit().isModified()):
            self.view.undo()
            return True
        return super().eventFilter(obj, event)

    def toggle_lines(self, enabled):
        self.view.show_lines = enabled
        self.view.update()

    def pick(self, tool, checked):
        self.view.set_tool(tool if checked else Tool.CELLS)
        if checked:
            self.lines.setChecked(True)
        self.view.setFocus()

    def sync_tool(self):
        self.setVisible(self.view.tool != Tool.BRUSH)
        self.lines.setVisible(self.view.tool != Tool.BRUSH)
        for tool, button in self.tools.items():
            button.setChecked(self.view.tool == tool)

    def sync(self):
        grid = self.view.grid
        width, height = self.view.source.width(), self.view.source.height()
        for box, low, high, value in (
            (self.step, 1, max(width, height), grid.step),
            (self.offset_x, -width, width, grid.x),
            (self.offset_y, -height, height, grid.y),
        ):
            with QSignalBlocker(box):
                box.setRange(low, high)
                box.setValue(value)
        self.full_area.setEnabled(grid.area != self.view.source.rect())

    def apply_numbers(self):
        self.view.adjust_grid(step=self.step.value(), x=self.offset_x.value(), y=self.offset_y.value())

    def confirm_step(self):
        # Enter can explicitly confirm the suggested pitch without changing it.
        if not self.view.grid_configured:
            self.apply_numbers()
