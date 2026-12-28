"""Vector symbols shared by the host's mark menu and its map overlay."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


MARKS = {
    "trap": ("Ловушка", "#ff8e7c"),
    "action": ("Активное действие", "#ffda78"),
    "item": ("Предмет", "#73e9d2"),
}


def _polygon(*points):
    return QPolygonF([QPointF(x, y) for x, y in points])


def _symbol(painter, kind, center, size):
    ink = QColor("#101c2a")
    color = QColor(MARKS[kind][1])
    painter.save()
    painter.translate(center)
    painter.scale(size / 32, size / 32)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(ink)
    painter.setPen(QPen(ink, 3))
    painter.drawEllipse(QPointF(), 14.5, 14.5)
    painter.setPen(QPen(color, 1.6))
    painter.drawEllipse(QPointF(), 14, 14)
    painter.setBrush(color)
    painter.setPen(Qt.NoPen)
    if size < 10:
        painter.drawEllipse(QPointF(), 11, 11)
    elif kind == "trap":
        painter.drawPolygon(_polygon((0, -10), (10, 7.5), (-10, 7.5)))
        painter.setBrush(ink)
        painter.drawRoundedRect(QRectF(-1.25, -4.5, 2.5, 6.2), 1, 1)
        painter.drawEllipse(QPointF(0, 4.5), 1.4, 1.4)
    elif kind == "action":
        painter.drawPolygon(_polygon((0, -10), (7, -10), (2, -2), (8, -2),
                                     (-5, 11), (-2, 2), (-8, 2)))
    else:
        painter.drawPolygon(_polygon((0, -10), (9, -5), (9, 5), (0, 10), (-9, 5), (-9, -5)))
        painter.setPen(QPen(ink, 1.8))
        for x, y in ((-9, -5), (9, -5), (0, 10)):
            painter.drawLine(QPointF(), QPointF(x, y))
    painter.restore()


def mark_icon(kind):
    icon = QPixmap(64, 64)
    icon.fill(Qt.transparent)
    with QPainter(icon) as painter:
        _symbol(painter, kind, QPointF(32, 32), 64)
    return QIcon(icon)


def _bubble(painter, center, size):
    painter.save()
    painter.translate(center)
    painter.scale(size / 32, size / 32)
    painter.setRenderHint(QPainter.Antialiasing)
    ink = QColor("#18182f")
    outline = QPainterPath()
    outline.moveTo(-7, -12)
    outline.lineTo(7, -12)
    outline.quadTo(14.5, -12, 14.5, -5)
    outline.lineTo(14.5, 2)
    outline.quadTo(14.5, 9, 7, 9)
    outline.lineTo(0, 9)
    outline.lineTo(-8, 14.5)
    outline.lineTo(-8, 9)
    outline.quadTo(-14.5, 9, -14.5, 2)
    outline.lineTo(-14.5, -5)
    outline.quadTo(-14.5, -12, -7, -12)
    painter.setBrush(QColor("#d5bbff"))
    painter.setPen(QPen(ink, 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.drawPath(outline)
    if size >= 11:
        painter.setPen(Qt.NoPen)
        painter.setBrush(ink)
        for x in (-7, 0, 7):
            painter.drawEllipse(QPointF(x, -1.5), 1.8, 1.8)
    painter.restore()


def comment_icon():
    icon = QPixmap(64, 64)
    icon.fill(Qt.transparent)
    with QPainter(icon) as painter:
        _bubble(painter, QPointF(32, 32), 64)
    return QIcon(icon)


def comment_bounds(grid, key):
    """A key is a single PNG cell, optionally followed by the inclusive far corner."""
    x, y = key[:2]
    if x >= len(grid.columns) - 1 or y >= len(grid.rows) - 1:
        return QRectF()
    x2, y2 = key[-2:]
    last = min(x2, len(grid.columns) - 2), min(y2, len(grid.rows) - 2)
    return grid.cell_rect((x, y)).united(grid.cell_rect(last))


def _bubbles(keys, center, side, has_mark):
    # A single cell and several overlapping areas may have the same anchor.
    # Use the exact same layout when testing a click and painting the bubbles.
    if len(keys) == 1:
        if has_mark:
            yield keys[0], center + QPointF(0.23, -0.23) * side, side * 0.51
        else:
            yield keys[0], center, min(36, side * 0.78)
    else:
        step = side / len(keys)
        for i, key in enumerate(sorted(keys)):
            offset = QPointF(step * (i + 0.5) - side / 2, -side * 0.25 if has_mark else 0)
            yield key, center + offset, step * 0.95


def comment_at(point, cell, bounds, scale, comments, marks):
    keys = [key for key in comments if key[:2] == cell]
    if keys:
        side = min(64, min(bounds.width(), bounds.height()) * scale)
        offset = (point - bounds.center()) * scale
        for key, center, size in _bubbles(keys, QPointF(), side, cell in marks):
            if max(abs(offset.x() - center.x()), abs(offset.y() - center.y())) <= size / 2:
                return key
    return cell


def paint_marks(painter, marks, comments, grid, area, origin, scale, kind, hover, selected):
    """Use whole-PNG cell indices so cropping the play area never renumbers marks."""
    area = QRectF(area)
    painter.save()
    anchors = {}
    for key in comments:
        anchors.setdefault(key[:2], []).append(key)
        if len(key) == 4 and key != selected:
            rect = comment_bounds(grid, key).intersected(area)
            if not rect.isEmpty():
                box = QRectF(origin + rect.topLeft() * scale, rect.size() * scale)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor("#241836"), 4))
                painter.drawRect(box)
                painter.setPen(QPen(QColor("#c490ff"), 2))
                painter.drawRect(box)
    for index in (hover, selected):
        if index is None:
            continue
        cell = comment_bounds(grid, index).intersected(area)
        if cell.isEmpty():
            continue
        bounds = QRectF(origin + cell.topLeft() * scale, cell.size() * scale)
        tint = QColor(MARKS[kind][1] if kind else "#d5bbff")
        if index == selected:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#18182f"), 5))
            painter.drawRect(bounds)
        painter.setPen(QPen(tint, 2.5 if index == selected else 2))
        tint.setAlpha(68 if index == selected else 42)
        painter.setBrush(tint)
        painter.drawRect(bounds)
    inverse, _ = painter.worldTransform().inverted()
    visible = inverse.mapRect(painter.viewport()).adjusted(-32, -32, 32, 32)
    for col, row in marks.keys() | anchors.keys():
        # A coarser pitch can temporarily put a marked cell beyond the PNG.
        if col >= len(grid.columns) - 1 or row >= len(grid.rows) - 1:
            continue
        cell = grid.cell_rect((col, row)).intersected(area)
        if cell.isEmpty():
            continue
        center = origin + cell.center() * scale
        if not visible.contains(center.toPoint()):
            continue
        side = min(64, min(cell.width(), cell.height()) * scale)
        symbol = marks.get((col, row))
        keys = anchors.get((col, row))
        if keys:
            if symbol:
                offset = QPointF(-0.16, 0.16) if len(keys) == 1 else QPointF(0, 0.2)
                _symbol(painter, symbol, center + offset * side, side * 0.60)
            for _, at, size in _bubbles(keys, center, side, bool(symbol)):
                _bubble(painter, at, size)
        else:
            _symbol(painter, symbol, center, min(44, side * 0.88))
    painter.restore()
