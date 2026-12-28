"""Cell-side exits and stairs. Player views get only public, fully revealed entries."""

import sys

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF


EXIT_TYPES = {
    "public": ("Видимый игрокам", "#45ee8b"),
    "private": ("Только ведущему", "#ffbe80"),
    "stairs_public": ("Лестница — видна игрокам", "#b579ff"),
    "stairs_private": ("Лестница — только ведущему", "#ffe34d"),
}
STAIRS = ("stairs_public", "stairs_private")
SIDES = {"top": "Верхняя сторона", "right": "Правая сторона",
         "bottom": "Нижняя сторона", "left": "Левая сторона"}
INK = QColor("#101b27")


def _stairs(painter, kind, center, width, height, angle=0):
    """Draw the same three steps in the menu and along the inside of a cell edge."""
    painter.save()
    painter.translate(center)
    painter.rotate(angle)
    x, y = width / 6, height / 6
    painter.setPen(QPen(INK, width * 0.06, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.setBrush(QColor(EXIT_TYPES[kind][1]))
    painter.drawPolygon(QPolygonF([
        QPointF(-3*x, 3*y), QPointF(-3*x, y), QPointF(-x, y), QPointF(-x, -y),
        QPointF(x, -y), QPointF(x, -3*y), QPointF(3*x, -3*y), QPointF(3*x, 3*y),
    ]))
    painter.restore()


def exit_icon(kind):
    image = QPixmap(64, 64)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        if kind in STAIRS:
            _stairs(painter, kind, QPointF(32, 32), 56, 45)
        else:
            painter.setPen(QPen(INK, 5))
            painter.setBrush(QColor(EXIT_TYPES[kind][1]))
            painter.drawRoundedRect(QRectF(3, 20, 58, 24), 11, 11)
    return QIcon(image)


def nearest_side(bounds, point):
    distances = ((point.y() - bounds.top(), "top"), (bounds.right() - point.x(), "right"),
                 (bounds.bottom() - point.y(), "bottom"), (point.x() - bounds.left(), "left"))
    # Stable tie break on a diagonal. Both hover and click use this decision.
    return min(distances, key=lambda pair: pair[0])[1]


def segments(exits, grid, area):
    """Translate whole-PNG cell indices to the current playable rectangles."""
    area = QRectF(area)
    for (col, row, side), kind in exits.items():
        if col >= len(grid.columns) - 1 or row >= len(grid.rows) - 1:
            continue
        box = grid.cell_rect((col, row)).intersected(area)
        if not box.isEmpty():
            yield box, side, kind


def _fully_open(frame, box):
    # MapView.frame uses native ARGB32 premultiplied pixels. Read its alpha
    # bytes in place, without copying or changing any of the fog image.
    rect = box.toRect()
    stride = frame.bytesPerLine()
    data = frame.constBits()
    offset = 3 if sys.byteorder == "little" else 0
    first = rect.y() * stride + rect.x() * 4 + offset
    opaque = b"\xff" * rect.width()
    return all(data[start:start + 4 * rect.width():4] == opaque
               for start in range(first, first + rect.height() * stride, stride))


def visible_exits(frame, exits, grid, area):
    visible = []
    checked = {}
    for box, side, kind in segments(exits, grid, area):
        if kind not in ("public", "stairs_public"):
            continue
        key = box.topLeft().toTuple()
        if key not in checked:
            checked[key] = _fully_open(frame, box)
        if checked[key]:
            visible.append((box, side, kind))
    return tuple(visible)


def _segment(box, side, start, inset):
    # Keep the entire stroke inside its owner, even along a shared wall.
    if side in ("top", "bottom"):
        y = box.top() + inset if side == "top" else box.bottom() - inset
        return QLineF(box.left() + box.width() * start, y, box.right() - box.width() * start, y)
    x = box.left() + inset if side == "left" else box.right() - inset
    return QLineF(x, box.top() + box.height() * start, x, box.bottom() - box.height() * start)


def _stripe(painter, box, side, kind):
    size = min(box.width(), box.height())
    line = _segment(box, side, 0.25, size * 0.103)
    painter.setPen(QPen(INK, size * 0.165, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(line)
    painter.setPen(QPen(QColor(EXIT_TYPES[kind][1]), size * 0.105, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(line)


def paint_exits(painter, image_rect, image_width, entries):
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(image_rect.topLeft())
    scale = image_rect.width() / image_width
    painter.scale(scale, scale)
    for box, side, kind in entries:
        if kind in STAIRS:
            size = min(box.width(), box.height())
            center = _segment(box, side, 0, size * 0.12).center()
            angle = {"bottom": 0, "left": 90, "top": 180, "right": 270}[side]
            _stairs(painter, kind, center, size * 0.48, size * 0.18, angle)
        else:
            _stripe(painter, box, side, kind)
    painter.restore()


def paint_target(painter, box, side, viewport):
    """Indicate the actual side before clicking, without covering an existing exit."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor("#baffffff"), 1))
    painter.drawRect(box)
    line = _segment(box, side, 0.065, 0)
    painter.setPen(QPen(INK, 5, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(line)
    painter.setPen(QPen(Qt.white, 2.5, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(line)

    text = SIDES[side]
    metrics = painter.fontMetrics()
    caption = QRectF(0, 0, metrics.horizontalAdvance(text) + 18, metrics.height() + 9)
    caption.moveCenter(QPointF(box.center().x(), 0))
    caption.moveBottom(box.top() - 7)
    if caption.top() < viewport.top() + 2:
        caption.moveTop(box.bottom() + 7)
    caption.moveLeft(max(2, min(caption.left(), viewport.right() - caption.width() - 2)))
    caption.moveTop(min(caption.top(), viewport.bottom() - caption.height() - 2))
    painter.setPen(QPen(Qt.white, 1))
    painter.setBrush(INK)
    painter.drawRoundedRect(caption, 5, 5)
    painter.drawText(caption, Qt.AlignCenter, text)
    painter.restore()
