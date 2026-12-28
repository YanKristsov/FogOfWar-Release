"""Cell-scoped layer dropdown for the three map tools. Rows run top to bottom."""

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout,
)


def layer_row(rank, icon, name, tooltip):
    item = QListWidgetItem(icon, f"{rank}. {name}")
    item.setData(Qt.AccessibleDescriptionRole, tooltip)
    item.setToolTip(tooltip + "\nПотяните за ручку справа, чтобы изменить порядок.")
    return item


class LayerButton(QPushButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("layerButton")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setFixedHeight(28)
        self.setIconSize(QSize(24, 20))
        self.caption = ""

    def describe(self, caption):
        self.caption = caption
        width = self.width() - 34 - (28 if not self.icon().isNull() else 0)
        text = self.fontMetrics().elidedText(caption, Qt.ElideRight, max(1, width))
        self.setText(text.replace("&", "&&"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.describe(self.caption)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(self.palette().buttonText().color(), 1.8, Qt.SolidLine,
                                Qt.RoundCap, Qt.RoundJoin))
            painter.translate(self.width() - 15, self.height() / 2)
            painter.drawPolyline([QPointF(-4, -2), QPointF(0, 2), QPointF(4, -2)])


class LayerRow(QStyledItemDelegate):
    HANDLE = 28
    HEIGHT = 27

    def sizeHint(self, option, index):
        return QSize(120, self.HEIGHT)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = option.rect
        palette = option.palette
        selected = option.state & QStyle.State_Selected
        color = palette.highlightedText().color() if selected else palette.text().color()
        if selected or option.state & QStyle.State_MouseOver:
            painter.setPen(Qt.NoPen)
            painter.setBrush(palette.highlight() if selected else palette.alternateBase())
            painter.drawRoundedRect(r.adjusted(1, 1, -1, -1), 3, 3)
        index.data(Qt.DecorationRole).paint(painter, QRect(r.left()+5, r.top()+3, 24, 21))
        text = r.adjusted(32, 0, -self.HANDLE, 0)
        painter.setPen(color)
        painter.setFont(option.font)
        line = painter.fontMetrics().elidedText(index.data(), Qt.ElideRight, text.width())
        painter.drawText(text, Qt.AlignVCenter | Qt.AlignLeft, line)
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)
        for x in (-3, 3):
            for y in (-6, 0, 6):
                painter.drawEllipse(QPointF(r.right() - self.HANDLE/2 + x, r.center().y() + y), 1.6, 1.6)
        painter.restore()


class LayerList(QListWidget):
    """A drag starts only on the right grip. Commit once on release."""

    picked = Signal(int)
    dropped = Signal(int, int)
    undo = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("layerRows")
        self.setItemDelegate(LayerRow(self))
        self.setUniformItemSizes(True)
        self.setMinimumHeight(1)
        self.setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QListWidget.ScrollPerItem)
        self.scroll_timer = QTimer(self, interval=125)
        self.scroll_timer.timeout.connect(self.scroll_drag)
        self.source = self.target = self.pressed_row = -1

    def cancel(self):
        self.scroll_timer.stop()
        self.source = self.target = self.pressed_row = -1
        self.viewport().unsetCursor()
        self.viewport().update()

    def handle_at(self, point):
        index = self.indexAt(point)
        return index.isValid() and point.x() > self.visualRect(index).right() - LayerRow.HANDLE

    def mousePressEvent(self, event):
        self.cancel()
        if event.button() == Qt.LeftButton:
            self.start = event.position().toPoint()
            self.pressed_row = self.indexAt(self.start).row()
            if self.handle_at(self.start):
                self.source = self.pressed_row
                self.viewport().setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        position = event.position().toPoint()
        if self.source < 0 or not event.buttons() & Qt.LeftButton:
            if not event.buttons():
                self.viewport().setCursor(Qt.OpenHandCursor if self.handle_at(position)
                                          else Qt.PointingHandCursor)
            return
        if self.target < 0 and (position - self.start).manhattanLength() < QApplication.startDragDistance():
            return
        self.update_target(position)
        if not self.scroll_timer.isActive():
            self.scroll_timer.start()

    def scroll_drag(self):
        y = self.pos_drag.y()
        step = -1 if y < 15 else 1 if y > self.viewport().height() - 15 else 0
        if step:
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() + step)
            self.update_target(self.pos_drag)

    def update_target(self, position):
        self.pos_drag = position
        rect = self.viewport().rect()
        y = min(rect.bottom(), max(0, position.y()))
        row = self.indexAt(QPoint(rect.center().x(), y)).row()
        self.target = row if row >= 0 else self.count() - 1
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.target < 0 or self.target == self.source:
            return
        rect = self.visualItemRect(self.item(self.target))
        y = rect.top() + 1 if self.target < self.source else rect.bottom() - 1
        with QPainter(self.viewport()) as painter:
            painter.setPen(QPen(self.palette().highlight().color(), 3))
            painter.drawLine(rect.left(), y, rect.right(), y)

    def mouseReleaseEvent(self, event):
        pos = event.position().toPoint()
        if self.target >= 0:
            self.update_target(pos)
        source, target, pressed = self.source, self.target, self.pressed_row
        self.cancel()
        if event.button() != Qt.LeftButton or not self.viewport().rect().contains(pos):
            return
        if target >= 0:
            if source != target:
                self.dropped.emit(source, target)
        elif pressed >= 0 and self.indexAt(pos).row() == pressed:
            self.picked.emit(pressed)

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and (
                event.key() == Qt.Key_Escape or event.matches(QKeySequence.Undo)):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.source >= 0:
                self.cancel()
            else:
                self.parentWidget().hide()
        elif event.matches(QKeySequence.Undo):
            self.cancel()
            self.undo.emit()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.picked.emit(self.currentRow())
        else:
            super().keyPressEvent(event)

    def hideEvent(self, event):
        self.cancel()
        super().hideEvent(event)


class LayerPopup(QFrame):
    """Drop the list from its panel field, without a separate tool window."""

    def __init__(self, parent, layer, title, make_item):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setObjectName("layerPopup")
        self.layer, self.title, self.make_item = layer, title, make_item
        self.button = LayerButton(parent)
        self.button.setAccessibleName(title)
        self.button.clicked.connect(self.open)
        self.elements = None
        self.indices = ()
        self.cell = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        self.objects = LayerList(self)
        self.objects.setAccessibleName(f"{title} сверху вниз")
        self.objects.picked.connect(self.select)
        self.objects.dropped.connect(self.move_layer)
        self.objects.undo.connect(layer.view.undo)
        layout.addWidget(self.objects)
        self.empty = QLabel("В этой клетке нет слоёв")
        self.empty.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.empty)
        self.footer = QFrame()
        self.footer.setFixedHeight(30)
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(4, 1, 2, 1)
        self.heading = QLabel()
        footer.addWidget(self.heading, 1)
        self.all_button = QPushButton("Все слои")
        self.all_button.setFocusPolicy(Qt.NoFocus)
        self.all_button.clicked.connect(lambda: layer.view.set_layer_cell(None))
        footer.addWidget(self.all_button)
        layout.addWidget(self.footer)
        layer.view.layer_cell_changed.connect(self.filter_changed)

    def filter_changed(self):
        if self.layer.active and self.elements is not None:
            self.sync(self.elements)

    def open(self):
        self.fit_popup()
        self.show()
        self.objects.setFocus(Qt.PopupFocusReason)
        if self.objects.currentItem():
            self.objects.scrollToItem(self.objects.currentItem())

    def mousePressEvent(self, event):
        # A second click on the arrow closes the popup without reopening it.
        point = self.button.mapFromGlobal(event.globalPosition().toPoint())
        self.setAttribute(Qt.WA_NoMouseReplay, self.button.rect().contains(point))
        super().mousePressEvent(event)

    def fit_popup(self):
        screen = self.button.screen().availableGeometry()
        top = self.button.mapToGlobal(QPoint(0, 0))
        below = top.y() + self.button.height()
        width = self.button.width()
        height = 4 + LayerRow.HEIGHT * max(1, min(7, len(self.indices)))
        if self.cell is not None:
            height += self.footer.height()
        x = max(screen.left(), min(top.x(), screen.right() - width + 1))
        y = below if below + height <= screen.bottom() else max(screen.top(), top.y() - height)
        self.setGeometry(x, y, width, height)

    def select(self, row):
        if 0 <= row < len(self.indices):
            index = self.indices[row]
            self.hide()
            self.layer.select(index)
            self.layer.view.setFocus()

    def move_layer(self, source, target):
        if 0 <= source < len(self.indices) and 0 <= target < len(self.indices):
            index = self.indices[source]
            self.layer.select(index)
            self.layer.reorder(index, self.indices[target], self.indices)
            self.objects.setFocus(Qt.PopupFocusReason)

    def sync(self, elements):
        view = self.layer.view
        cell = view.layer_cell
        if self.elements is not elements or self.cell != cell:
            self.elements, self.cell = elements, cell
            self.objects.cancel()
            self.objects.clear()
            rect = view.layer_cell_rect()
            self.indices = tuple(i for i in reversed(range(len(elements)))
                                 if rect is None or self.layer.covers(i, rect))
            for rank, i in enumerate(self.indices, 1):
                self.objects.addItem(self.make_item(rank, elements[i]))
            self.heading.setText(f"Клетка {cell[0]+1}, {cell[1]+1}" if cell else "")
            self.footer.setVisible(cell is not None)
            self.objects.setVisible(bool(self.indices))
            self.empty.setVisible(not self.indices)
            if self.isVisible():
                self.fit_popup()
        row = self.indices.index(self.layer.index) if self.layer.index in self.indices else -1
        self.objects.setCurrentRow(row)
        current = self.objects.currentItem() if row >= 0 else None
        self.button.setIcon(current.icon() if current else QIcon())
        scope = "Слои" if cell is None else "В клетке"
        self.button.describe(current.text() if current else f"{scope} ({len(self.indices)})")
        self.button.setToolTip((self.heading.text() or self.title) + f" · {len(self.indices)}" +
                               "\nПравая кнопка мыши на карте выбирает клетку.\n"
                               "Перетащите ручку справа, чтобы поднять или опустить слой.")
        self.button.setEnabled(bool(elements))
        if not elements:
            self.hide()

