"""Host-only palette for choosing artwork."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QDialog, QGridLayout, QHBoxLayout, QLabel, QLayout,
    QPushButton, QToolButton, QVBoxLayout, QWidget,
)

from effects import EFFECT_MODES, EFFECT_NAMES, SCHOOLS, effect_icon


def _title(text):
    label = QLabel(text)
    label.setProperty("heading", True)
    return label


class Palette(QDialog):
    def __init__(self, parent, layer):
        super().__init__(parent)
        self.layer = layer
        self.setWindowTitle("Палитра эффектов")
        self.setObjectName("effectPalette")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)
        layout.setSizeConstraint(QLayout.SetFixedSize)
        header = QHBoxLayout()
        self.back = QPushButton("← К палитре")
        self.back.clicked.connect(lambda: self.page(False))
        header.addWidget(self.back)
        self.heading = _title("")
        header.addWidget(self.heading)
        header.addStretch()
        self.notice = QLabel("Новые элементы скрыты от игроков")
        self.notice.setObjectName("hint")
        header.addWidget(self.notice)
        layout.addLayout(header)
        self.tools, self.schools = {}, {}
        self.catalogue = self.grid(EFFECT_NAMES, self.tools, 7)
        self.variants = self.grid(SCHOOLS, self.schools, 4)
        layout.addWidget(self.catalogue)
        layout.addWidget(self.variants)
        self.page(False)

    def grid(self, names, buttons, columns):
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        schools = names is SCHOOLS
        for i, (key, name) in enumerate(names.items()):
            button = QToolButton()
            button.setAccessibleName(name)
            button.setCheckable(True)
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            if schools:
                button.setIcon(effect_icon("runes", key))
                button.setIconSize(QSize(84, 84))
                button.setFixedSize(136, 122)
                button.setText(name)
                button.clicked.connect(lambda checked, k=key: self.pick("runes", k))
            else:
                button.setIcon(effect_icon(key))
                button.setIconSize(QSize(50, 50))
                button.setFixedSize(128, 94)
                label = name.replace(" ", "\n", 1) if len(name) > 12 else name
                button.setText("Круг светящихся\nрун…" if key == "runes" else label)
                hint = {"item": "Щёлкните по карте", "line": "Протяните линию",
                        "area": "Растяните область"}[EFFECT_MODES[key]]
                if key == "runes":
                    hint = "Выберите школу магии"
                    button.clicked.connect(lambda: self.page(True))
                else:
                    button.clicked.connect(lambda checked, k=key: self.pick(k))
                button.setToolTip(f"{name} · {hint}")
            buttons[key] = button
            grid.addWidget(button, i // columns, i % columns)
        return page

    def page(self, schools):
        self.heading.setText("Круг светящихся рун" if schools else "Выберите эффект")
        self.back.setVisible(schools)
        self.notice.setVisible(not schools)
        self.catalogue.setVisible(not schools)
        self.variants.setVisible(schools)
        for key, button in self.tools.items():
            button.setChecked(self.layer.mode == key)
        for key, button in self.schools.items():
            button.setChecked(self.layer.school == key)
        if self.isVisible():
            self.adjustSize()

    def pick(self, kind, school=None):
        self.accept()
        self.layer.choose(kind, school)
