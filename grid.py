"""Square cells anchored to the PNG, independent of the window geometry."""

from bisect import bisect_right
from dataclasses import dataclass, replace
from enum import Enum, auto
from functools import cached_property
from math import floor

from PySide6.QtCore import QLineF, QRect, QRectF
from PySide6.QtGui import QColor, QPen


class Tool(Enum):
    BRUSH = auto()
    CELLS = auto()
    MEASURE = auto()
    ORIGIN = auto()
    AREA = auto()


def _edges(start, length, offset, step):
    # Round each absolute boundary once. Adjacent cells share this edge, even
    # when resizing the source PNG has given it a non-integral grid pitch.
    end = start + length
    yield start
    index = floor((start - offset) / step) + 1
    while True:
        edge = round(offset + index * step)
        if edge >= end:
            break
        if edge > start:
            yield edge
        index += 1
    yield end


def _index(edges, value):
    return min(len(edges) - 2, max(0, bisect_right(edges, value) - 1))


@dataclass(frozen=True)
class Grid:
    area: QRect
    step: float
    x: int = 0
    y: int = 0

    def __post_init__(self):
        if self.step < 1 or self.area.isEmpty():
            raise ValueError("A grid needs at least one pixel.")

    @cached_property
    def columns(self):
        return tuple(_edges(self.area.x(), self.area.width(), self.x, self.step))

    @cached_property
    def rows(self):
        return tuple(_edges(self.area.y(), self.area.height(), self.y, self.step))

    def measure(self, first, second):
        # A small drift parallel to the lines should not enlarge the cells.
        dx = abs(second.x() - first.x())
        dy = abs(second.y() - first.y())
        if dx == dy == 0:
            return self
        if dx >= dy:
            return replace(self, step=dx, x=first.x())
        return replace(self, step=dy, y=first.y())

    def contains(self, point):
        return (self.area.x() <= point.x() < self.area.x() + self.area.width()
                and self.area.y() <= point.y() < self.area.y() + self.area.height())

    def cell_at(self, point):
        if point is None or not self.contains(point):
            return None
        return _index(self.columns, point.x()), _index(self.rows, point.y())

    def cell_rect(self, cell):
        # Use the actual rounded edges, including any partial boundary cells.
        col, row = cell
        left, top = self.columns[col], self.rows[row]
        return QRectF(left, top, self.columns[col + 1] - left, self.rows[row + 1] - top)

    def selection(self, start, end):
        """A drag must start inside the area. Clip only its far end."""
        if not self.contains(start):
            return QRect()
        x1, x2 = sorted((_index(self.columns, start.x()), _index(self.columns, end.x())))
        y1, y2 = sorted((_index(self.rows, start.y()), _index(self.rows, end.y())))
        left, top = self.columns[x1], self.rows[y1]
        return QRect(left, top, self.columns[x2 + 1] - left, self.rows[y2 + 1] - top)


def _pen(color, width=1):
    pen = QPen(QColor(color), width)
    pen.setCosmetic(True)
    return pen


def draw_overlay(painter, grid, tool, scale, show_lines, anchor, cursor, hiding):
    """Draw in PNG coordinates on the host widget only."""
    area = QRectF(grid.area)
    if tool in (Tool.MEASURE, Tool.ORIGIN):
        # Hide the overlay so the original lines are easy to pick.
        for point, color in ((anchor, "#ffcb75"), (cursor, "#88ffea")):
            if point is None:
                continue
            bounds = painter.clipBoundingRect()
            painter.setPen(_pen(color, 1.5))
            painter.drawLine(QLineF(point.x(), bounds.top(), point.x(), bounds.bottom()))
            painter.drawLine(QLineF(bounds.left(), point.y(), bounds.right(), point.y()))
        return

    if show_lines and grid.step * scale >= 3:
        painter.setPen(_pen("#9874e0ff"))
        lines = [QLineF(x, area.top(), x, area.bottom()) for x in grid.columns[1:-1]]
        lines.extend(QLineF(area.left(), y, area.right(), y) for y in grid.rows[1:-1])
        if lines:
            painter.drawLines(lines)

    if show_lines or tool == Tool.AREA or area != painter.clipBoundingRect():
        painter.setPen(_pen("#ffca7d", 2))
        painter.drawRect(area)

    if cursor is None:
        return
    if tool == Tool.AREA:
        if anchor is None:
            return
        selection = QRectF(anchor, cursor).normalized()
        color = QColor("#ffca7d")
    else:
        selection = QRectF(grid.selection(anchor if anchor is not None else cursor, cursor))
        color = QColor("#ff9770" if hiding else "#73ffce")
    if not selection.isEmpty():
        painter.setPen(_pen(color, 2))
        color.setAlpha(72)
        painter.setBrush(color)
        painter.drawRect(selection)
