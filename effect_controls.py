"""Host controls for placement and per-object publication."""

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from effect_panels import Palette
from effects import EFFECT_MODES, EFFECT_NAMES, SCHOOLS, effect_icon
from layer_dialog import LayerPopup, layer_row


class EffectControls(QWidget):
    def __init__(self, view, hint):
        super().__init__()
        self.setObjectName("effects")
        self.layer = layer = view.effects
        self.hint = hint
        layout = QVBoxLayout(self)
        layout.setSpacing(5)
        layout.setContentsMargins(0, 0, 0, 0)

        def row():
            line = QHBoxLayout()
            line.setSpacing(5)
            layout.addLayout(line)
            return line

        header = row()
        self.title = QLabel()
        self.title.setProperty("heading", True)
        header.addWidget(self.title, 1)
        close = QPushButton("×")
        close.setAccessibleName("Закрыть эффекты")
        close.setToolTip("Вернуться к туману (Esc)")
        close.clicked.connect(view.cancel_selection)
        close.setFixedSize(26, 24)
        header.addWidget(close)

        self.palette = Palette(self, layer)
        self.palette.finished.connect(self.return_to_map)
        self.tools = dict(self.palette.tools)
        self.palette_button = QPushButton()
        self.palette_button.setToolTip("Выбрать рисунок для добавления на карту")
        self.palette_button.setIconSize(QSize(24, 24))
        self.palette_button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.palette_button.clicked.connect(self.open_palette)
        layout.addWidget(self.palette_button)
        modes = row()
        for key, title in (("select", "Выбрать"), ("resize", "Размер")):
            button = QPushButton(title)
            modes.addWidget(button, 1)
            self.tools[key] = button
            button.setCheckable(True)
            button.clicked.connect(lambda checked, k=key: layer.choose(k))
        self.tools["select"].setToolTip(
            "Перетащите объект левой кнопкой мыши. Esc отменяет перенос, Ctrl+Z возвращает объект на место."
        )
        self.tools["resize"].setToolTip("Выберите объект и меняйте его размер колесом над картой.")

        self.layers = LayerPopup(self, layer, "Слои эффектов", self.layer_item)
        self.layers_button = self.layers.button
        edit = row()
        edit.addWidget(self.layers_button, 1)
        self.delete_button = QPushButton("Удалить")
        self.delete_button.setObjectName("deleteEffect")
        self.delete_button.setToolTip("Удалить выбранный эффект с карты (Delete)")
        self.delete_button.clicked.connect(layer.delete)
        edit.addWidget(self.delete_button)
        self.visibility = QPushButton()
        self.visibility.clicked.connect(layer.toggle_visible)
        layout.addWidget(self.visibility)
        bulk = row()
        self.show_all = QPushButton("Показать все")
        self.hide_all = QPushButton("Скрыть все")
        self.show_all.clicked.connect(lambda: layer.show_all(True))
        self.hide_all.clicked.connect(lambda: layer.show_all(False))
        for button in (self.show_all, self.hide_all):
            bulk.addWidget(button, 1)
        layer.selection_changed.connect(self.sync)
        self.sync()

    def open_palette(self):
        self.layers.hide()
        self.palette.page(False)
        self.palette.show()
        self.palette.raise_()
        self.palette.activateWindow()

    @staticmethod
    def layer_item(rank, effect):
        state = "Для игроков" if effect.visible else "Только ведущему"
        return layer_row(rank, effect_icon(effect.kind, effect.school), effect.title,
                         f"{effect.title} · X {effect.x:g}, Y {effect.y:g} · {state}")

    def return_to_map(self):
        if self.isVisible():
            self.window().activateWindow()
            self.layer.view.setFocus()

    def hideEvent(self, event):
        self.palette.hide()
        self.layers.hide()
        super().hideEvent(event)

    def sync(self):
        layer = self.layer
        elements = layer.elements
        self.title.setText(f"Эффекты · {len(elements)}")
        for key in ("select", "resize"):
            self.tools[key].setChecked(layer.mode == key)
        placing = layer.mode in EFFECT_NAMES
        school = layer.school if layer.mode == "runes" else ""
        name = SCHOOLS[school] if school else EFFECT_NAMES.get(layer.mode)
        self.palette_button.setText(f"Палитра  ·  {name}" if placing else "＋  Палитра эффектов")
        self.palette_button.setIcon(effect_icon(layer.mode, school) if placing else QIcon())
        self.layers.sync(elements)
        item = layer.selected
        self.visibility.setEnabled(item is not None)
        self.delete_button.setEnabled(item is not None)
        self.visibility.setText("Скрыть элемент" if item and item.visible else "Показать элемент")
        self.visibility.setToolTip("Изменить видимость только выбранного элемента. Туман и затемнение сохранятся.")
        self.show_all.setEnabled(any(not e.visible for e in elements))
        self.hide_all.setEnabled(any(e.visible for e in elements))
        if not layer.active:
            return
        if layer.mode == "resize":
            first = "Выберите элемент. Колесо над картой меняет его размер."
        elif layer.mode == "select":
            first = "Выберите эффект в палитре или перетащите объект на карте."
        else:
            action = {"line": "протяните линию", "area": "растяните область",
                      "item": "щёлкните по карте"}[EFFECT_MODES[layer.mode]]
            first = f"{name} · {action.capitalize()}."
        self.hint.setText(first + "\nПравая кнопка мыши — выбрать клетку. Новые эффекты скрыты.")
