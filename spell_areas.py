"""Pathfinder 2e grid templates. All addresses use the unrotated PNG grid."""

from dataclasses import dataclass, field
from math import cos, floor, radians, sin

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainterPath


NAMES = {"burst": "Взрыв", "emanation": "Эманация", "cone": "Конус", "line": "Линия"}
VISIBILITY = {"host": "Только ведущему", "open": "На открытых участках", "over": "Поверх тумана"}
MAX_FEET = 9995


@dataclass(frozen=True)
class Spell:
    kind: str
    x: int
    y: int
    feet: int
    angle: int = 0  # clockwise in map coordinates, 0 points right
    width: int = 1
    height: int = 1
    visibility: str = "host"
    # Stable across edits via replace(). Only used by the local undo timeline.
    key: object = field(default_factory=object, repr=False, compare=False)

    def fields(self):
        return [self.kind, self.x, self.y, self.feet, self.angle,
                self.width, self.height, self.visibility]

    @classmethod
    def parse(cls, values, size):
        if not isinstance(values, list) or len(values) != 8:
            raise ValueError("Invalid area")
        kind, x, y, feet, angle, width, height, visibility = values
        if (not isinstance(kind, str) or kind not in NAMES or
                not isinstance(visibility, str) or visibility not in VISIBILITY or
                any(type(n) is not int for n in (x, y, feet, angle, width, height)) or
                not 5 <= feet <= MAX_FEET or feet % 5 or not 0 <= angle < 360 or
                (kind == "cone" and angle % 45) or not 1 <= width <= size.width() or
                not 1 <= height <= size.height() or
                not 0 <= x < size.width() + (kind == "burst") or
                not 0 <= y < size.height() + (kind == "burst")):
            raise ValueError("Invalid area parameters")
        return cls(*values)

    @property
    def transposed(self):
        if self.kind == "cone":
            return self.angle in (0, 180)
        if self.kind == "line":
            return (self.angle + 45) % 180 < 90
        return False

    def spans(self):
        """Yield (row, first, last), inclusive. Steep edges use transposed axes.

        For a displacement (a, b) the cost in 5-foot units is
        max(a,b) + min(a,b)//2. Inverting it avoids scanning the whole grid.
        See Player Core, Areas (2e.aonprd.com/Rules.aspx?ID=2384).
        """
        n = self.feet // 5

        def reach(distance):
            return min(n - distance // 2, 2 * (n - distance) + 1)

        x, y = self.x, self.y
        if self.kind in ("burst", "emanation"):
            # A burst occupies a vertex (zero footprint). An emanation extends
            # from every edge of the creature's entire occupied rectangle.
            w, h = (0, 0) if self.kind == "burst" else (self.width, self.height)
            for row in range(y - n, y + h + n):
                r = reach(max(0, y - row, row - (y + h - 1)))
                yield row, x - r, x + w - 1 + r
            return

        dx, dy = cos(radians(self.angle)), sin(radians(self.angle))
        if self.transposed:
            x, y, dx, dy = y, x, dy, dx
        sx, sy = (1 if dx >= 0 else -1), (1 if dy >= 0 else -1)
        for i in range(1, n + 1):
            row = y + i * sy
            if self.kind == "line":
                # One cell per step along the dominant axis. Count actual
                # diagonals, not the Euclidean length or the number of cells.
                minor = floor(i * abs(dx / dy) + .5)
                if i + minor // 2 > n:
                    break
                col = x + minor * sx
                yield row, col, col
            elif self.angle % 90:
                # A diagonal cone is one quadrant of a burst at the corner
                # touching the caster, starting in the diagonal neighbour.
                a, b = x + sx, x + sx * reach(i)
                yield row, min(a, b), max(a, b)
            else:
                # Odd lengths start one square wide, even lengths straddle a
                # vertex. Clip the expanding 90-degree wedge by the radius.
                if n % 2:
                    r = min(i - 1, reach(i))
                    yield row, x - r, x + r
                else:
                    r = min(i, reach(i))
                    offset = sy if self.transposed else -sy
                    yield row, x - r + (offset < 0), x + r - (offset > 0)


def outline(spell, grid, area):
    """Trace only the outer edges of the affected cells, including partial ones."""
    transposed = spell.transposed
    cols, rows = (grid.rows, grid.columns) if transposed else (grid.columns, grid.rows)
    if spell.x >= len(grid.columns) - (spell.kind != "burst") or (
            spell.y >= len(grid.rows) - (spell.kind != "burst")):
        return QPainterPath()
    bounds = QRectF(area)
    if transposed:
        bounds = QRectF(bounds.y(), bounds.x(), bounds.height(), bounds.width())
    strips = []
    for row, left, right in spell.spans():
        if row < 0 or row + 1 >= len(rows) or left >= len(cols) - 1 or right < 0:
            continue
        a = max(bounds.left(), cols[max(0, left)])
        b = min(bounds.right(), cols[min(right + 1, len(cols) - 1)])
        top, bottom = max(rows[row], bounds.top()), min(rows[row + 1], bounds.bottom())
        if a < b and top < bottom:
            strips.append((top, bottom, a, b))
    path = QPainterPath()
    if not strips:
        return path
    if strips[0][0] > strips[-1][0]:
        strips.reverse()

    def xy(x, y):
        return (y, x) if transposed else (x, y)

    path.moveTo(*xy(strips[0][2], strips[0][0]))
    for top, bottom, left, right in strips:
        path.lineTo(*xy(left, top))
        path.lineTo(*xy(left, bottom))
    for top, bottom, left, right in reversed(strips):
        path.lineTo(*xy(right, bottom))
        path.lineTo(*xy(right, top))
    path.closeSubpath()
    return path
