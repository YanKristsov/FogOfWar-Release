"""Host-only placement, stacking and editing of Pathfinder areas."""

from functools import lru_cache

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QActionGroup, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox, QHBoxLayout, QLabel, QMenu, QPushButton, QSizePolicy, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from grid import Grid
from grid_controls import GridControls
from layer_dialog import LayerPopup, layer_row
from navigation import TurnButton
from spell_areas import MAX_FEET, NAMES, VISIBILITY, Spell, outline


_COMPASS = ("Вправо", "Вниз вправо", "Вниз", "Вниз влево",
            "Влево", "Вверх влево", "Вверх", "Вверх вправо")


@lru_cache(maxsize=32)
def _thumbnail(kind, angle):
    image = QPixmap(72, 72)
    grid = Grid(image.rect(), 8)
    image.fill(Qt.transparent)
    x, y = (3, 3) if kind == "emanation" else (4, 4)
    size = 2 if kind == "emanation" else 1
    shape = Spell(kind, x, y, 15, angle, size, size)
    path = outline(shape, grid, grid.area)
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#24344a"))
        painter.drawRoundedRect(image.rect(), 12, 12)
        bounds = path.boundingRect()
        painter.translate(36, 36)
        scale = 52 / max(bounds.width(), bounds.height())
        painter.scale(scale, scale)
        painter.translate(-bounds.center())
        painter.setBrush(QColor("#876943"))
        pen = QPen(QColor("#ffda78"), 3)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawPath(path)
    return QIcon(image)


def _number(name, maximum):
    box = QSpinBox()
    box.setRange(1, maximum)
    box.setKeyboardTracking(False)
    box.setAccessibleName(name)
    box.setToolTip(name)
    return box


class Choice(QPushButton):
    """Only explicit menu actions can change a template or publish it."""

    def __init__(self, label, select):
        super().__init__()
        self.setObjectName("spellChoice")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setAccessibleName(label)
        self.setToolTip(label)
        menu = QMenu(self)
        menu.setObjectName("marksMenu")
        self.setMenu(menu)
        self.group = QActionGroup(menu)
        self.group.triggered.connect(lambda action: select(action.data()))
        self.options = {}
        self.actions_by_key = {}

    def display(self, options, value):
        if self.options != options:
            self.options = options
            self.menu().clear()
            self.actions_by_key.clear()
            for key, name in options.items():
                action = self.menu().addAction(name)
                action.setData(key)
                action.setCheckable(True)
                self.group.addAction(action)
                self.actions_by_key[key] = action
        self.setText(options.get(value, "Новая область"))
        self.setEnabled(bool(options))
        for key, action in self.actions_by_key.items():
            action.setChecked(value == key)


class SpellControls(QWidget):
    def __init__(self, view, hint):
        super().__init__()
        self.setObjectName("spells")
        self.layer = layer = view.spells
        self.hint = hint
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        def row(parent=None):
            line = QHBoxLayout(parent)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            if parent is None:
                layout.addLayout(line)
            return line

        header = row()
        header.setSpacing(4)
        self.title = QLabel()
        self.title.setProperty("heading", True)
        header.addWidget(self.title, 1)
        self.select = QPushButton("Выбрать")
        self.select.setObjectName("selectSpell")
        self.select.setCheckable(True)
        self.select.setToolTip("Выберите клетку на карте, затем область в списке слоёв")
        self.select.clicked.connect(layer.choose_cell)
        header.addWidget(self.select)
        self.new = QPushButton("+ Новая")
        self.new.setObjectName("newSpell")
        self.new.setToolTip("Начать новую область. Сначала её видит только ведущий.")
        self.new.clicked.connect(lambda: layer.select(-1))
        header.addWidget(self.new)
        close = QPushButton("×")
        close.setFixedSize(26, 24)
        close.setToolTip("Закрыть панель и оставить области на карте (Esc)")
        close.clicked.connect(view.cancel_selection)
        header.addWidget(close)

        choose = row()
        choose.setSpacing(5)
        self.layers = LayerPopup(self, layer, "Слои заклинаний", self.layer_item)
        self.layers_button = self.layers.button
        choose.addWidget(self.layers_button, 1)
        self.delete = QPushButton("Удалить")
        self.delete.setObjectName("deleteSpell")
        self.delete.setToolTip("Удалить выбранную область")
        self.delete.clicked.connect(layer.delete)
        choose.addWidget(self.delete)

        shape = row()
        self.kind = Choice("Выберите форму для новой области", layer.start_shape)
        shape.addWidget(self.kind, 1)
        self.feet = _number("Размер в футах с шагом 5 футов", MAX_FEET)
        self.feet.setMinimum(5)
        self.feet.setSingleStep(5)
        self.feet.setSuffix(" фт")
        self.feet.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.feet.setAlignment(Qt.AlignCenter)
        self.feet.setFixedWidth(78)
        self.feet.valueChanged.connect(self.change_size)
        self.minus = GridControls.step_button("−", self.feet.stepDown)
        self.plus = GridControls.step_button("+", self.feet.stepUp)
        self.minus.setToolTip("Уменьшить область на 5 футов")
        self.plus.setToolTip("Увеличить область на 5 футов")
        size = QHBoxLayout()
        size.setSpacing(3)
        for widget in (self.minus, self.feet, self.plus):
            size.addWidget(widget)
        shape.addLayout(size)

        self.details = QStackedWidget()
        self.details.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        layout.addWidget(self.details)
        self.corner = QLabel("Центр — ближайший угол клетки")
        self.corner.setObjectName("hint")
        self.details.addWidget(self.corner)
        self.footprint = QWidget()
        self.details.addWidget(self.footprint)
        footprint = row(self.footprint)
        footprint.addWidget(QLabel("Существо"), 1)
        self.columns = _number("Ширина существа в клетках", 1)
        self.rows = _number("Высота существа в клетках", 1)
        self.columns.valueChanged.connect(lambda value: layer.edit(width=value))
        self.rows.valueChanged.connect(lambda value: layer.edit(height=value))
        footprint.addWidget(self.columns)
        footprint.addWidget(QLabel("×"))
        footprint.addWidget(self.rows)

        self.direction = QWidget()
        self.details.addWidget(self.direction)
        direction = row(self.direction)
        self.bearing = Choice("Направление на экране ведущего", self.change_bearing)
        direction.addWidget(self.bearing, 1)
        for icon, delta, label in (("↶", -45, "влево"), ("↷", 45, "вправо")):
            button = TurnButton()
            button.setText(icon)
            button.setFixedSize(34, 30)
            button.setToolTip(f"Повернуть область на 45° {label}")
            button.setAccessibleName(button.toolTip())
            button.clicked.connect(lambda _, d=delta: layer.edit(angle=(layer.current.angle + d) % 360))
            direction.addWidget(button)

        audience = row()
        audience.addWidget(QLabel("Показ"))
        self.visibility = Choice("Видимость этой области. Сам туман не меняется.",
                                 lambda mode: layer.edit(visibility=mode))
        audience.addWidget(self.visibility, 1)
        layout.addStretch()
        layer.selection_changed.connect(self.sync)

    def change_size(self, value):
        feet = ((value + 2) // 5) * 5
        if feet != value:
            with QSignalBlocker(self.feet):
                self.feet.setValue(feet)
        self.layer.edit(feet=feet)

    def hideEvent(self, event):
        self.layers.hide()
        super().hideEvent(event)

    @staticmethod
    def layer_item(rank, spell):
        angle = spell.angle if spell.kind in ("line", "cone") else 0
        name = NAMES[spell.kind]
        size = f" · {spell.feet} фт"
        state = VISIBILITY[spell.visibility]
        return layer_row(rank, _thumbnail(spell.kind, angle), name + size,
                         f"{name}{size} · {state} · {angle}°")

    def change_bearing(self, angle):
        self.layer.edit(angle=(angle - self.layer.view.camera.rotation) % 360)

    def sync(self):
        layer = self.layer
        if not layer.active:
            return
        spell = layer.current
        self.title.setText("Заклинания")
        self.select.setChecked(layer.selecting)
        self.layers.sync(layer.items)
        self.delete.setEnabled(layer.index >= 0)
        self.kind.display(NAMES, spell.kind)
        self.visibility.display(VISIBILITY, spell.visibility)
        bearings = {i*45: name for i, name in enumerate(_COMPASS)}
        angle = (spell.angle + layer.view.camera.rotation) % 360
        if angle % 45:
            bearings[angle] = f"По курсору · {angle}°"
        self.bearing.display(bearings, angle)
        with QSignalBlocker(self.feet), QSignalBlocker(self.columns), QSignalBlocker(self.rows):
            self.feet.setValue(spell.feet)
            self.minus.setEnabled(spell.feet > self.feet.minimum())
            self.plus.setEnabled(spell.feet < self.feet.maximum())
            self.columns.setMaximum(len(layer.view._mark_grid.columns)-1)
            self.rows.setMaximum(len(layer.view._mark_grid.rows)-1)
            self.columns.setValue(spell.width)
            self.rows.setValue(spell.height)
        self.details.setCurrentWidget({"burst": self.corner, "emanation": self.footprint}.get(
            spell.kind, self.direction))
        if layer.selecting:
            action = "Щёлкните по клетке и выберите нужную область в списке слоёв."
        elif spell.kind == "burst":
            action = "Щёлкните у пересечения линий сетки, чтобы задать центр взрыва."
        elif spell.kind == "emanation":
            action = "Щёлкните по клетке или обведите все клетки существа."
        else:
            action = "Протяните от клетки заклинателя в нужную сторону."
        self.hint.setText(action + "\nСмена формы начнёт новую область. Правая кнопка мыши — выбрать клетку.")
