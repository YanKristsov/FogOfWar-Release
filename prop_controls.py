"""Import, thumbnail library and controls for one placed copy."""

from pathlib import Path

from PySide6.QtCore import QRectF, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from layer_dialog import LayerPopup, layer_row
from prop_models import MAX_SIZE, Asset
from navigation import fitted_rect


class Library(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Каталог предметов")
        self.setObjectName("propLibrary")
        self.resize(608, 345)
        self.setMinimumSize(372, 272)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 16)
        self.title = QLabel()
        self.title.setProperty("heading", True)
        layout.addWidget(self.title)
        hint = QLabel("Выберите рисунок. Каждый щелчок по карте поставит новую копию.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.list = QListWidget()
        self.list.setAccessibleName("Загруженные предметы")
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setMovement(QListWidget.Static)
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setIconSize(QSize(100, 84))
        self.list.setGridSize(QSize(138, 124))
        self.list.setUniformItemSizes(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.itemClicked.connect(self.pick)
        self.list.itemActivated.connect(self.pick)
        layout.addWidget(self.list, 1)
        self.assets = ()
        self.icons = []

    def update_assets(self, assets):
        if assets is self.assets:
            return
        self.assets = assets
        self.title.setText(f"Каталог предметов  ·  {len(assets)}")
        self.list.clear()
        self.icons.clear()
        for asset in assets:
            image = asset.image
            # A fixed canvas keeps captions aligned for very tall or wide art.
            thumbnail = QPixmap(200, 168)
            thumbnail.fill(Qt.transparent)
            with QPainter(thumbnail) as painter:
                painter.setRenderHint(QPainter.SmoothPixmapTransform)
                painter.drawImage(fitted_rect(image.size(), QRectF(4, 4, 192, 160)), image)
            icon = QIcon(thumbnail)
            icon.addPixmap(thumbnail, QIcon.Selected)
            self.icons.append(icon)
            name = self.list.fontMetrics().elidedText(Path(asset.name).stem, Qt.ElideMiddle, 114)
            item = QListWidgetItem(icon, name)
            item.setSizeHint(QSize(136, 122))
            item.setToolTip(f"{asset.name}  ·  {image.width()} × {image.height()}")
            item.setTextAlignment(Qt.AlignCenter)
            self.list.addItem(item)
        if not assets:
            self.hide()

    def pick(self, item):
        if self.isVisible():
            row = self.list.row(item)
            self.accept()
            self.parent().layer.choose(row)


class NumberBox(QDoubleSpinBox):
    def textFromValue(self, value):
        return super().textFromValue(value).rstrip("0").rstrip(self.locale().decimalPoint())


def _input(name, low, high, suffix):
    box = NumberBox()
    box.setAccessibleName(name)
    box.setDecimals(2)
    box.setRange(low, high)
    box.setSingleStep(1)
    box.setSuffix(suffix)
    box.setAlignment(Qt.AlignCenter)
    box.setButtonSymbols(QAbstractSpinBox.NoButtons)
    box.setKeyboardTracking(False)
    box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    return box


class PropControls(QWidget):
    def __init__(self, view, hint):
        super().__init__()
        self.setObjectName("props")
        self.hint = hint
        self.layer = layer = view.props
        self.library = Library(self)
        self.library.finished.connect(self.return_to_map)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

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
        close.setFixedSize(26, 24)
        close.setAccessibleName("Закрыть предметы")
        close.setToolTip("Вернуться к туману (Esc)")
        close.clicked.connect(view.cancel_selection)
        header.addWidget(close)

        self.load_button = QPushButton("Загрузить…")
        self.load_button.setToolTip("Выберите один или несколько файлов PNG или WebP")
        self.load_button.clicked.connect(self.import_files)
        layout.addWidget(self.load_button)

        self.catalogue = QPushButton()
        self.catalogue.setIconSize(QSize(30, 26))
        self.catalogue.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.catalogue.clicked.connect(self.open_library)
        layout.addWidget(self.catalogue)

        mode = row()
        self.place = QPushButton("Расставить")
        self.place.setToolTip("Каждый щелчок добавляет копию выбранного рисунка")
        self.place.clicked.connect(lambda: layer.choose(layer.asset))
        self.select = QPushButton("Выбрать")
        self.select.setToolTip("Щёлкните по предмету. Перетащите его, угол рамки или жёлтый кружок.")
        self.select.clicked.connect(lambda: layer.select(layer.index))
        for button in (self.place, self.select):
            button.setCheckable(True)
            mode.addWidget(button, 1)

        instances = row()
        self.layers = LayerPopup(self, layer, "Слои предметов", self.layer_item)
        self.layers_button = self.layers.button
        instances.addWidget(self.layers_button, 1)
        self.delete = QPushButton("Удалить")
        self.delete.setObjectName("deleteProp")
        self.delete.clicked.connect(layer.delete)
        self.delete.setToolTip("Удалить выбранную копию с карты (Delete)")
        instances.addWidget(self.delete)

        details = row()
        self.size_box = _input("Размер предмета", 1, MAX_SIZE, " пикс.")
        self.size_box.setToolTip("Длина большей стороны в пикселях карты. Пропорции сохраняются.")
        self.size_box.valueChanged.connect(lambda value: layer.edit(size=value))
        self.angle_box = _input("Поворот предмета", -360, 360, "°")
        self.angle_box.setToolTip("Угол вокруг центра предмета в градусах по часовой стрелке")
        self.angle_box.valueChanged.connect(lambda value: layer.edit(angle=value))
        for label, box, stretch in (("Размер", self.size_box, 6), ("Угол", self.angle_box, 5)):
            details.addWidget(QLabel(label))
            details.addWidget(box, stretch)
            box.returnPressed.connect(view.setFocus)
        layout.addStretch()
        layer.selection_changed.connect(self.sync)
        self.sync()

    def import_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Загрузить предметы", "", "Предметы (*.png *.webp *.PNG *.WEBP)")
        if files:
            self.load_files([Path(name) for name in files])

    def load_files(self, files):
        try:
            self.layer.add_assets(Asset.from_path(path) for path in files)
        except (ValueError, OSError, MemoryError) as exc:
            detail = str(exc) if isinstance(exc, ValueError) else "Проверьте файлы и доступную память."
            QMessageBox.warning(self, "Предметы", f"Не удалось добавить предметы. {detail}")
            return
        if len(files) > 1:
            self.open_library()
        else:
            self.return_to_map()

    def open_library(self):
        self.layers.hide()
        self.library.list.setCurrentRow(self.layer.asset)
        self.library.show()
        self.library.raise_()
        self.library.activateWindow()
        self.library.list.setFocus()

    def layer_item(self, rank, piece):
        asset = self.layer.state.assets[piece.asset]
        position = f"X {piece.x:.0f}   Y {piece.y:.0f}"
        return layer_row(rank, self.library.icons[piece.asset], Path(asset.name).stem,
                         f"{asset.name} · {position} · {piece.size:g} пикс. · {piece.angle:g}°")

    def return_to_map(self):
        if self.isVisible():
            self.window().activateWindow()
            self.layer.view.setFocus()

    def hideEvent(self, event):
        self.library.hide()
        self.layers.hide()
        super().hideEvent(event)

    def sync(self):
        layer = self.layer
        assets, pieces = layer.state.assets, layer.state.pieces
        self.title.setText(f"Предметы · {len(pieces)}")
        self.library.update_assets(assets)
        self.layers.sync(pieces)
        self.catalogue.setEnabled(bool(assets))
        if assets:
            name = assets[layer.asset].name
            label = self.catalogue.fontMetrics().elidedText(Path(name).stem, Qt.ElideMiddle, 125)
            self.catalogue.setText(f"Каталог ({len(assets)})  ·  {label}".replace("&", "&&"))
            self.catalogue.setToolTip(f"Выбрать рисунок из каталога. Сейчас выбран {name}")
            self.catalogue.setIcon(self.library.icons[layer.asset])
        else:
            self.catalogue.setIcon(QIcon())
            self.catalogue.setText("Каталог пуст")
            self.catalogue.setToolTip("Нажмите «Загрузить…» и выберите файлы PNG или WebP")
        self.place.setEnabled(bool(assets))
        self.select.setEnabled(bool(pieces))
        self.place.setChecked(layer.placing)
        self.select.setChecked(not layer.placing and bool(pieces))
        piece = layer.selected
        self.delete.setEnabled(piece is not None)
        for box in (self.size_box, self.angle_box):
            box.setEnabled(piece is not None)
        with QSignalBlocker(self.size_box), QSignalBlocker(self.angle_box):
            for box, value in ((self.size_box, piece.size if piece else None),
                               (self.angle_box, piece.angle if piece else None)):
                box.setSpecialValueText("" if piece else "—")
                box.setValue(value if piece else box.minimum())
        if not layer.active:
            return
        if not assets:
            first = "Нажмите «Загрузить…» и выберите файлы PNG или WebP."
        elif layer.placing:
            first = "Щёлкните по карте для каждой копии. «Выбрать» — изменить."
        else:
            first = "Угол рамки меняет размер, жёлтый кружок — поворот."
        self.hint.setText(first + "\nПравая кнопка мыши — выбрать клетку для списка слоёв.")
