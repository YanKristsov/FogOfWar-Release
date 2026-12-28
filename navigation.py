"""Viewport geometry and pointer controls. No fog or source pixels live here."""

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QStyle, QStyleOptionToolButton,
                               QStylePainter, QToolButton, QWidget)


def fitted_rect(size, bounds):
    if size.isEmpty() or bounds.isEmpty():
        return QRectF()
    scale = min(bounds.width() / size.width(), bounds.height() / size.height())
    rect = QRectF(0, 0, scale * size.width(), scale * size.height())
    rect.moveCenter(bounds.center())
    return rect


class Camera(QObject):
    """Zoom relative to fit, with the focal point stored in original PNG pixels."""

    changed = Signal()
    MAX_STEPS = 15  # Three wheel notches per doubling, up to 32x.

    def __init__(self):
        super().__init__()
        self.size = QSize()
        self.rotation = 0
        self.steps = 0.0
        self.center = QPointF()

    @property
    def zoom(self):
        return 2 ** (self.steps / 3)

    def load(self, size):
        self.size = QSize(size)
        self.rotation = 0
        self.reset()

    def reset(self):
        self.steps = 0.0
        self.center = QPointF(self.size.width() / 2, self.size.height() / 2)
        self.changed.emit()

    def rotate(self, degrees):
        self.rotation = (self.rotation + degrees) % 360 if degrees else 0
        self.changed.emit()

    def transform(self, screen):
        """Turn the drawing around the viewport center, leaving PNG coordinates intact."""
        center = screen.center()
        return (QTransform().translate(center.x(), center.y()).rotate(self.rotation)
                .translate(-center.x(), -center.y()))

    def _view_size(self, screen):
        return screen.size().transposed() if self.rotation % 180 else screen.size()

    def _scale(self, screen):
        size = self._view_size(screen)
        return self.zoom * min(size.width() / self.size.width(), size.height() / self.size.height())

    def _bounded(self, center, screen):
        # Keep small axes centered, and stop scrolling at each PNG edge.
        scale = self._scale(screen)
        size = self._view_size(screen)
        dx = min(self.size.width(), size.width() / scale) / 2
        dy = min(self.size.height(), size.height() / scale) / 2
        return QPointF(max(dx, min(center.x(), self.size.width() - dx)),
                       max(dy, min(center.y(), self.size.height() - dy)))

    def image_rect(self, screen):
        if screen.isEmpty() or self.size.isEmpty():
            return QRectF()
        scale = self._scale(screen)
        origin = screen.center() - self._bounded(self.center, screen) * scale
        return QRectF(origin.x(), origin.y(), self.size.width() * scale, self.size.height() * scale)

    def zoom_by(self, steps, screen, anchor=None):
        target = min(self.MAX_STEPS, max(0.0, self.steps + steps))
        if self.size.isEmpty() or screen.isEmpty() or target == self.steps:
            return
        if target == 0:
            self.reset()
            return
        if anchor is None:
            anchor = screen.center()
        offset = QTransform().rotate(-self.rotation).map(anchor - screen.center())
        focus = self._bounded(self.center, screen) + offset / self._scale(screen)
        self.steps = target
        self.center = self._bounded(focus - offset / self._scale(screen), screen)
        self.changed.emit()

    def pan(self, delta, screen):
        if self.size.isEmpty() or screen.isEmpty() or self.steps == 0:
            return
        delta = QTransform().rotate(-self.rotation).map(delta)
        center = self._bounded(self.center, screen) - delta / self._scale(screen)
        self.center = self._bounded(center, screen)
        self.changed.emit()

    def focus_cell(self, bounds, screen):
        if self.size.isEmpty() or screen.isEmpty():
            return
        # At fit the entire map is already visible. Zoom enough to make the
        # destination clear, preserving any closer view the host is using.
        self.steps = max(3, self.steps)
        while self.steps < self.MAX_STEPS and bounds.width() * self._scale(screen) < 48:
            self.steps = min(self.steps + 1, self.MAX_STEPS)
        self.center = self._bounded(bounds.center(), screen)
        self.changed.emit()

    def focus_area(self, bounds, screen):
        """Keep the complete comment rectangle visible, including after a turn."""
        if self.size.isEmpty() or screen.isEmpty() or bounds.isEmpty():
            return
        size = self._view_size(screen)
        limit = 0.85 * min(size.width() / bounds.width(), size.height() / bounds.height())
        self.steps = self.MAX_STEPS
        while self.steps > 0 and self._scale(screen) > limit:
            self.steps -= 1
        self.center = self._bounded(bounds.center(), screen)
        self.changed.emit()


class Navigation(QObject):
    """Consume only navigation gestures, before they can reach the fog tools."""

    pointer = Signal(object)

    def __init__(self, view, *, preview=False):
        super().__init__(view)
        self.view = view
        self.preview = preview
        self._button = None
        self._last = None
        view.installEventFilter(self)
        if preview:
            view.setCursor(Qt.OpenHandCursor)

    def eventFilter(self, widget, event):
        kind = event.type()
        if kind == QEvent.Wheel:
            if event.buttons() or self._button is not None:
                return True
            screen = widget.viewport()
            if screen.contains(event.position()):
                steps = event.angleDelta().y() / 120 or event.pixelDelta().y() / 80
                if not self.preview and widget.resize_effect(steps):
                    return True
                widget.camera.zoom_by(steps, screen, event.position())
                self.pointer.emit(event.position())
            return True

        if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if self._button is not None:
                return True
            left_pan = event.button() == Qt.LeftButton and (
                self.preview or event.modifiers() & Qt.ShiftModifier
            )
            if event.button() != Qt.MiddleButton and not left_pan:
                return False
            if (event.buttons() == event.button() and not widget.camera.size.isEmpty()
                    and widget.viewport().contains(event.position())):
                self._button = event.button()
                self._last = event.position()
                self._cursor = widget.cursor()
                widget.setCursor(Qt.ClosedHandCursor)
                self.pointer.emit(None)
            return True

        if self._button is None:
            return False
        if kind in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            if kind == QEvent.MouseButtonRelease and event.button() != self._button:
                return True
            if kind == QEvent.MouseButtonRelease or event.buttons() & self._button:
                widget.camera.pan(event.position() - self._last, widget.viewport())
                self._last = event.position()
            if not event.buttons() & self._button:
                self._end_pan()
                self.pointer.emit(event.position())
            return True
        if kind in (QEvent.Hide, QEvent.WindowDeactivate, QEvent.UngrabMouse):
            self._end_pan()
        return False

    def _end_pan(self):
        self._button = self._last = None
        self.view.setCursor(self._cursor)


class TurnButton(QToolButton):
    """Draw the turn arrow even on systems without the ↶ and ↷ glyphs."""

    def paintEvent(self, event):
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        option.text = ""
        with QStylePainter(self) as painter:
            painter.drawComplexControl(QStyle.CC_ToolButton, option)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(option.palette.buttonText(), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.translate(self.width() / 2, self.height() / 2)
            if self.text() == "↷":
                painter.scale(-1, 1)
            arrow = QPainterPath(QPointF(7, 4))
            arrow.cubicTo(7, -8, -7, -8, -7, 4)
            arrow.lineTo(-10, 0)
            arrow.moveTo(-7, 4)
            arrow.lineTo(-3, 1)
            painter.drawPath(arrow)


class ZoomBar(QWidget):
    """Compact controls for exactly one camera."""

    turn_requested = Signal(int)

    def __init__(self, view, fit_text, subject, *, compact=False):
        super().__init__()
        self.view = view
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2 if compact else 4)
        self.turn_left = TurnButton()
        self.turn_right = TurnButton()
        self.reset_turn = QToolButton()
        self.reset_turn.setStyleSheet("font-size: 13px;")
        for button, label, tip, angle in (
            (self.turn_left, "↶", "Повернуть на 90° влево", -90),
            (self.turn_right, "↷", "Повернуть на 90° вправо", 90),
            (self.reset_turn, "0°", "Сбросить поворот", 0),
        ):
            button.setText(label)
            button.setToolTip(f"{tip} — карта {subject}")
            button.setAccessibleName(button.toolTip())
            button.setFixedSize(26 if compact else 30, 30)
            button.clicked.connect(lambda _, a=angle: self.turn_requested.emit(a))
            layout.addWidget(button)
        layout.addSpacing(4)
        self.minus = QToolButton()
        self.plus = QToolButton()
        self.percent = QLabel()
        self.percent.setAlignment(Qt.AlignCenter)
        self.percent.setFixedWidth(48 if compact else 54)
        if compact:
            self.percent.setStyleSheet("font-size: 13px;")
        self.percent.setToolTip("100 % — карта целиком")
        for button, label, tip, steps in (
            (self.minus, "−", "Отдалить", -1), (self.plus, "+", "Приблизить", 1)
        ):
            button.setText(label)
            button.setToolTip(f"{tip} карту {subject}")
            button.setAutoRepeat(True)
            button.setFixedSize(23 if compact else 26, 30)
            button.clicked.connect(lambda _, n=steps: view.camera.zoom_by(n, view.viewport()))
        layout.addWidget(self.minus)
        layout.addWidget(self.percent)
        layout.addWidget(self.plus)
        self.fit = QPushButton(fit_text)
        self.fit.setObjectName("fit")
        if compact:
            self.fit.setAccessibleName(fit_text)
            self.fit.setText(fit_text.replace(" ", "\n", 1))
            self.fit.setFixedHeight(30)
            self.fit.setStyleSheet("QPushButton#fit { padding: 0 2px; font-size: 12px; }")
        self.fit.setToolTip(f"Вернуть общий план {subject}. Туман сохранится.")
        self.fit.clicked.connect(view.camera.reset)
        layout.addWidget(self.fit)
        view.camera.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        camera = self.view.camera
        self.turn_left.setEnabled(not camera.size.isEmpty())
        self.turn_right.setEnabled(not camera.size.isEmpty())
        self.reset_turn.setEnabled(camera.rotation != 0)
        self.percent.setText(f"{camera.zoom:.0%}")
        self.minus.setEnabled(camera.steps > 0)
        self.plus.setEnabled(not camera.size.isEmpty() and camera.steps < camera.MAX_STEPS)
        self.fit.setEnabled(camera.steps > 0)
