"""Per-user appearance and save mode. These preferences never go into a .fow."""

from string import Template

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFrame, QGridLayout, QLabel, QPushButton, QVBoxLayout,
)


THEME_KEY = "ui/theme"
SAVE_MODE_KEY = "sessions/saveMode"
THEMES = {"system": "Системная", "light": "Светлая", "dark": "Тёмная"}
SAVE_MODES = {"manual": "Ручное", "auto": "Автоматическое"}


def preference(settings, key, choices):
    value = settings.value(key, type=str)
    return value if value in choices else next(iter(choices))


class SettingsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Настройки — Туман войны")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(16)

        def option(title, choices, current, description):
            row = QGridLayout()
            row.setHorizontalSpacing(20)
            row.setVerticalSpacing(8)
            caption = QLabel(title)
            caption.setProperty("heading", True)
            combo = QComboBox()
            combo.setAccessibleName(title)
            caption.setBuddy(combo)
            combo.setMinimumWidth(204)
            for key, text in choices.items():
                combo.addItem(text, key)
            combo.setCurrentIndex(combo.findData(current))
            hint = QLabel(description)
            hint.setObjectName("hint")
            hint.setWordWrap(True)
            row.addWidget(caption, 0, 0)
            row.setColumnStretch(0, 1)
            row.addWidget(combo, 0, 1)
            row.addWidget(hint, 1, 0, 1, 2)
            layout.addLayout(row)
            return combo, hint

        self.theme_combo, _ = option(
            "Тема", THEMES, parent.theme,
            "Системная тема следует настройкам Windows. Цвета карты и тумана остаются прежними.")
        line = QFrame()
        line.setObjectName("divider")
        line.setFixedHeight(1)
        layout.addWidget(line)
        self.save_combo, self.save_hint = option(
            "Сохранение сессии", SAVE_MODES, parent.save_mode, "")
        self.save_combo.currentIndexChanged.connect(self.update_hint)
        self.update_hint()
        self.theme_combo.currentIndexChanged.connect(parent.change_theme)
        self.save_combo.currentIndexChanged.connect(parent.change_save_mode)
        done = QPushButton("Готово")
        done.setObjectName("open")
        done.setMinimumWidth(102)
        done.clicked.connect(self.accept)
        layout.addWidget(done, 0, Qt.AlignRight)
        self.setFixedWidth(max(492, self.minimumSizeHint().width()))
        self.adjustSize()

    def update_hint(self):
        if self.save_combo.currentData() == "auto":
            text = ("После открытия карты или сессии нажмите «Сохранить». "
                    "Дальше изменения сохраняются автоматически.")
        else:
            text = ("Файл .fow обновляется только по кнопке «Сохранить». "
                    "При выходе несохранённые изменения пропадут.")
        self.save_hint.setText(text)
        self.save_hint.setMinimumHeight(3 * self.save_hint.fontMetrics().height())

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and event.matches(QKeySequence.Undo):
            event.accept()
            return True
        return super().event(event)


# Interface colors only. The map, fog and both player views paint their own pixels.
# Each pair contains the dark and light variant of one UI color.
_COLORS = {
    "window": ("#192330", "#f4f7fb"),
    "text": ("#eef4fa", "#182a3d"),
    "label": ("#b7c4d5", "#43566b"),
    "instruction": ("#c8d6e5", "#334c64"),
    "button": ("#2b3a4d", "#ffffff"),
    "border": ("#394a60", "#c5d2df"),
    "field": ("#101923", "#ffffff"),
    "outline": ("#45566d", "#a9bccf"),
    "hover": ("#287c77", "#d9f1eb"),
    "secondary": ("#222c38", "#e7edf5"),
    "secondary_hover": ("#314255", "#d9e4f0"),
    "secondary_text": ("#d7e7f6", "#2d4960"),
    "icon": ("#add5f5", "#365b79"),
    "accent": ("#87e4cc", "#106d60"),
    "selected": ("#87e4cc", "#156e63"),
    "selected_hover": ("#a7f2df", "#0f5a51"),
    "selected_text": ("#0c3032", "#ffffff"),
    "danger": ("#ffbfab", "#9d3e2d"),
    "danger_hover": ("#663b38", "#fee6df"),
    "disabled": ("#232e3c", "#e9eef4"),
    "inactive_text": ("#8797aa", "#687a8e"),
    "inactive_border": ("#303e50", "#d4dde7"),
    "track": ("#46576b", "#c3d1df"),
    "progress": ("#72d9c0", "#238675"),
    "handle": ("#92eed6", "#116e62"),
    "darkened_bg": ("#443321", "#fff0d6"),
    "darkened_text": ("#ffcd86", "#7f4812"),
    "closed_bg": ("#253347", "#e1eaf4"),
    "closed_text": ("#c1d1e4", "#304c68"),
    "live_bg": ("#153937", "#d6f1e8"),
    "live_text": ("#91e8cd", "#125749"),
    "lost_bg": ("#4a2d2b", "#fce0d9"),
    "lost_text": ("#ffcbaf", "#872e22"),
}


def ui_colors(theme, scheme):
    light = theme == "light" or (theme == "system" and scheme == Qt.ColorScheme.Light)
    return {key: pair[light] for key, pair in _COLORS.items()}


STYLE = Template("""
    QWidget { background: $window; color: $text; font-size: 14px; }
    QLabel { color: $label; }
    QPushButton { background: $button; padding: 9px 14px;
                  border: 1px solid $border; border-radius: 6px; }
    QLabel[heading="true"] { font-size: 16px; font-weight: bold; color: $text; }
    QLabel#welcomeTitle { font-size: 21px; font-weight: bold; color: $text; }
    QLabel#hint { font-size: 13px; }
    QPushButton#open { background: #176860; border-color: #227f74; color: #ffffff; }
    QPushButton:hover { background: $hover; }
    QPushButton#open:hover { background: #287c77; }
    QPushButton#help, QPushButton#settings { background: $secondary; color: $secondary_text;
                                            border-color: $outline; padding: 5px 11px; }
    QPushButton#help:hover, QPushButton#settings:hover {
        background: $secondary_hover; border-color: $accent;
    }
    QPushButton:checked, QPushButton#blackout:checked { background: $selected; color: $selected_text; }
    QPushButton#blackout:hover:checked { background: $selected_hover; }
    QPushButton#hide:checked { background: #ffb799; color: #432b24; }
    QPushButton#fit { font-size: 13px; padding: 6px 5px; }
    QPushButton#fullscreen { padding: 7px 8px; }
    #toolbar QPushButton { padding: 9px 8px; }
    #toolbar QPushButton#marks { padding: 9px 19px 9px 8px; }
    QPushButton#comments, QPushButton#effectsButton, QPushButton#spellsButton,
    QPushButton#propsButton { padding: 6px 7px; }
    QPushButton#views { padding: 4px 19px 4px 9px; font-size: 13px; }
    QPushButton#compare { padding: 4px 11px; font-size: 13px; }
    #effects QPushButton { padding: 4px 6px; font-size: 13px; }
    #props QPushButton { padding: 4px 6px; font-size: 13px; }
    #props QLabel, #props QDoubleSpinBox { font-size: 13px; }
    #props QLabel[heading="true"] { font-size: 16px; }
    #props QDoubleSpinBox { padding: 4px 2px; min-width: 0; }
    #props QPushButton#deleteProp:enabled { color: $danger; }
    #props QPushButton#deleteProp:hover { background: $danger_hover; }
    #propLibrary QListWidget {
        background: $window; border: 0; font-size: 13px; outline: 0;
    }
    #propLibrary QListWidget::item {
        background: $field; border: 1px solid $border; border-radius: 8px;
        padding: 5px; margin: 3px;
    }
    #propLibrary QListWidget::item:hover { background: $hover; border-color: $accent; }
    #propLibrary QListWidget::item:selected {
        background: $secondary; border: 2px solid $accent; color: $text;
    }
    #effectPalette QToolButton {
        background: $field; border: 1px solid $border; border-radius: 8px; font-size: 13px;
    }
    #effectPalette QToolButton:hover { background: $hover; border-color: $accent; }
    #effectPalette QToolButton:checked { background: $secondary; border: 2px solid $accent; }
    QFrame#layerPopup { background: $field; border: 1px solid $outline; border-radius: 3px; }
    QFrame#layerPopup QLabel { background: transparent; color: $label; font-size: 12px; }
    QFrame#layerPopup QPushButton { padding: 3px 6px; font-size: 12px; }
    QListWidget#layerRows {
        background: $field; border: 0; font-size: 12px; outline: 0;
        alternate-background-color: $hover;
        selection-background-color: $selected; selection-color: $selected_text;
    }
    #effects QPushButton#deleteEffect:enabled { color: $danger; }
    #spells QPushButton { padding: 5px 7px; font-size: 13px; }
    #spells QPushButton#spellChoice {
        padding: 6px 19px 6px 8px; text-align: left; font-size: 14px;
    }
    #spells QSpinBox { padding: 5px 4px; font-size: 14px; }
    #spells QPushButton#deleteSpell:enabled { color: $danger; }
    #spells QPushButton#deleteSpell:hover { background: $danger_hover; }
    #spells QToolButton { border: 1px solid $border; }
    #spells QLabel[heading="true"] { font-size: 14px; }
    #spells QPushButton#newSpell, #spells QPushButton#selectSpell { padding: 5px 4px; }
    #spells QPushButton#layerButton, #props QPushButton#layerButton,
    #effects QPushButton#layerButton {
        background: $field; border: 1px solid $outline; padding: 2px 22px 2px 6px;
        text-align: left; font-size: 13px;
    }
    QPushButton#layerButton:hover, QPushButton#layerButton:focus { border-color: $accent; }
    #fogControls QPushButton { padding: 7px 12px; }
    QLabel#comparison { background: #182538; color: #f6f9ff; padding: 4px 9px;
                       border-radius: 5px; font-size: 13px; }
    QPushButton#commentCount { padding: 4px 9px; min-width: 36px; }
    #notes QPushButton { padding: 6px 10px; }
    #notes QPushButton#closeNotes { font-size: 18px; padding: 0px 6px 2px; }
    #notes QPushButton#deleteNote:enabled { color: $danger; }
    #notes QPushButton#deleteNote:hover { background: $danger_hover; }
    #notes QLineEdit, #notes QPlainTextEdit, #notes QListWidget {
        background: $field; color: $text; border: 1px solid $outline; border-radius: 5px;
        selection-background-color: $selected; selection-color: $selected_text; padding: 5px;
    }
    #notes QLineEdit:focus, #notes QPlainTextEdit:focus { border-color: $accent; }
    #notes QListWidget::item { padding: 3px; border-radius: 4px; }
    #notes QListWidget::item:hover { background: $hover; }
    #notes QListWidget::item:selected { background: $selected; color: $selected_text; }
    #notes QWidget#commentActions { background: transparent; }
    #notes QPushButton#removeComment { padding: 2px; }
    #notes QPushButton#removeComment:hover { background: $danger_hover; }
    QMenu#marksMenu { background: $field; color: $text; border: 1px solid $outline; padding: 4px; }
    QMenu#marksMenu::item { padding: 8px 18px 8px 16px; border-radius: 4px; }
    QMenu#marksMenu::icon { left: 8px; }
    QMenu#marksMenu::separator { height: 1px; background: $border; margin: 4px 8px; }
    QMenu#marksMenu::item:selected { background: $selected; color: $selected_text; }
    QComboBox { background: $field; border: 1px solid $outline;
                border-radius: 5px; padding: 6px 8px; }
    QComboBox:hover, QComboBox:focus { border-color: $accent; }
    QComboBox QAbstractItemView { background: $field; color: $text;
                                selection-background-color: #176860; selection-color: white; }
    QFrame#divider { background: $border; }
    QPushButton#reset { color: $danger; }
    QPushButton#reset:hover { background: $danger_hover; }
    QPushButton:disabled, QPushButton#reset:disabled, QToolButton:disabled {
        color: $inactive_text; background: $disabled; border-color: $inactive_border;
    }
    QSpinBox, QDoubleSpinBox {
        background: $field; border: 1px solid $outline; border-radius: 4px;
        padding: 5px 3px; min-width: 62px;
    }
    QToolButton { font-size: 16px; background: $button; border-radius: 4px; }
    QToolButton:hover { background: $hover; }
    QToolButton:pressed { background: #176860; color: white; }
    QSpinBox:focus, QDoubleSpinBox:focus { border-color: $accent; }
    #gridControls QPushButton { padding: 7px 8px; }
    #gridControls QPushButton:checked { background: #ffcd86; color: #392816; }
    QLabel#instruction { color: $instruction; font-size: 13px; }
    QSlider::groove:horizontal { height: 4px; background: $track; }
    QSlider::sub-page:horizontal { background: $progress; }
    QSlider::handle:horizontal { background: $handle; width: 14px;
                                  margin: -5px 0; border-radius: 7px; }
    QCheckBox#startup { spacing: 8px; }
    QCheckBox#startup::indicator:unchecked {
        background: $field; border: 1px solid #8299b2; border-radius: 3px;
    }
    QCheckBox#startup::indicator:unchecked:hover { border-color: $accent; }
""")
