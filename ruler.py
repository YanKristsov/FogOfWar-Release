"""Transient cell measurements drawn exclusively on the host's map widget."""

from dataclasses import dataclass
from math import hypot

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen


Cell = tuple[int, int]


def _visible_midpoint(a, b, bounds):
    """Clip the segment to the viewport so the label follows the visible part."""
    delta = b - a
    low, high = 0.0, 1.0
    for start, step, left, right in (
        (a.x(), delta.x(), bounds.left(), bounds.right()),
        (a.y(), delta.y(), bounds.top(), bounds.bottom()),
    ):
        if step == 0:
            if not left <= start <= right:
                return None
            continue
        enter, leave = sorted(((left - start) / step, (right - start) / step))
        low, high = max(low, enter), min(high, leave)
        if low > high:
            return None
    return a + delta * ((low + high) / 2)


def _label_rect(mid, delta, width, height, bounds):
    # Offset perpendicular to the line by the projected half-size of the
    # label plus clearance for the endpoint markers, even on a short diagonal.
    length = hypot(delta.x(), delta.y())
    normal = QPointF(delta.y(), -delta.x()) / length if length else QPointF(0, -1)
    offset = 10 + (abs(normal.x()) * width + abs(normal.y()) * height) / 2
    margin = bounds.adjusted(4, 4, -4, -4)
    candidates = []
    for sign in (1, -1):
        box = QRectF(0, 0, width, height)
        box.moveCenter(mid + normal * (sign * offset))
        if margin.contains(box):
            return box
        box.moveLeft(max(margin.left(), min(box.left(), margin.right() - width)))
        box.moveTop(max(margin.top(), min(box.top(), margin.bottom() - height)))
        candidates.append(box)
    return max(candidates, key=lambda rect: abs(QPointF.dotProduct(rect.center() - mid, normal)))


@dataclass
class Ruler:
    start: Cell | None = None
    end: Cell | None = None
    fixed: bool = False

    def click(self, cell):
        if cell is None:
            return
        if self.start is None or self.fixed:
            self.start = cell
            self.fixed = False
        else:
            self.fixed = True
        self.end = cell

    def hover(self, cell):
        if self.start is not None and not self.fixed and cell is not None:
            self.end = cell

    def _steps(self):
        """Total steps and the diagonals among them, from this pair of cells only."""
        dx = abs(self.end[0] - self.start[0])
        dy = abs(self.end[1] - self.start[1])
        return max(dx, dy), min(dx, dy)

    @property
    def distance(self):
        return self._steps()[0] if self.start is not None else None

    @property
    def label(self):
        if self.start is None:
            return ""
        n, diagonals = self._steps()
        # PF2e: every step costs 5 feet, plus 5 more for every second diagonal.
        feet = 5 * (n + diagonals // 2)
        metres = f"{feet * 0.3048:.2f}".replace(".", ",")
        if n % 10 == 1 and n % 100 != 11:
            unit = "клетка"
        elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            unit = "клетки"
        else:
            unit = "клеток"
        return f"{n} {unit} · {feet} футов · {metres} м"

    def paint(self, painter, grid, origin, scale, viewport, cursor, turn):
        # Map only the two centers into view coordinates. Stroke widths and
        # the text size stay readable at every camera zoom.
        gold = QColor("#ffda78")
        ink = QColor("#101c2a")
        painter.setRenderHint(QPainter.Antialiasing)
        if self.start is None:
            cell = grid.cell_at(cursor)
            if cell is not None:
                rect = grid.cell_rect(cell)
                painter.setPen(QPen(gold, 2))
                painter.setBrush(QColor(255, 218, 120, 45))
                painter.drawRect(turn.mapRect(QRectF(origin + rect.topLeft() * scale, rect.size() * scale)))
            return

        a = turn.map(origin + grid.cell_rect(self.start).center() * scale)
        b = turn.map(origin + grid.cell_rect(self.end).center() * scale)
        mid = _visible_midpoint(a, b, viewport)
        if mid is None:
            return
        for color, width in ((ink, 5), (gold, 2.5)):
            painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(a, b)
        painter.setPen(QPen(ink, 2))
        painter.setBrush(gold)
        painter.drawEllipse(a, 5, 5)
        if self.start != self.end:
            painter.drawEllipse(b, 5, 5)

        font = painter.font()
        font.setPixelSize(14)
        font.setBold(True)
        painter.setFont(font)
        label = self.label
        metrics = painter.fontMetrics()
        width, height = metrics.horizontalAdvance(label) + 20, metrics.height() + 10
        badge = _label_rect(mid, b - a, width, height, viewport)
        painter.setPen(QPen(gold, 1.5))
        painter.setBrush(ink)
        painter.drawRoundedRect(badge, 6, 6)
        painter.drawText(badge, Qt.AlignCenter, label)
