"""Editable spell templates, independent of the fog bitmap and its undo history."""

from dataclasses import dataclass, replace
from itertools import groupby
from math import atan2, degrees

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from layer_order import reordered
from spell_areas import Spell, outline


GOLD = QColor("#ffda78")
INK = QColor("#101c2a")


def _stroke(painter, path, width=2.5, *, draft=False):
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(Qt.NoBrush)
    for color, thickness in ((INK, width * 1.9), (GOLD, width)):
        pen = QPen(color, thickness, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        pen.setCosmetic(True)
        if draft and color == GOLD:
            pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        painter.drawPath(path)


def _paint_paths(painter, paths, rect, image_width):
    painter.save()
    painter.setClipRect(rect, Qt.IntersectClip)
    painter.translate(rect.topLeft())
    scale = rect.width() / image_width
    painter.scale(scale, scale)
    for path in paths:
        _stroke(painter, path)
    painter.restore()


def paint_player_map(painter, rect, frame, paths):
    """Keep contours readable even in the small preview. Clip in screen pixels
    with the exact alpha of the scaled, already fogged image. Never touch frame.
    """
    painter.drawImage(rect, frame)
    surface = None
    # Batch adjacent runs only. An "open" contour above an "over" contour
    # must still be clipped to the original fog, never to the earlier strokes.
    for mode, group in groupby(paths, key=lambda pair: pair[0]):
        run = (path for _, path in group)
        if mode == "over":
            _paint_paths(painter, run, rect, frame.width())
        elif mode == "open":
            if surface is None:
                bounds = rect.intersected(painter.clipBoundingRect()).toAlignedRect()
                ratio = painter.device().devicePixelRatioF()
                surface = QImage(bounds.size() * ratio, QImage.Format_ARGB32_Premultiplied)
                surface.setDevicePixelRatio(ratio)
            if surface.isNull():
                continue
            surface.fill(Qt.transparent)
            with QPainter(surface) as canvas:
                canvas.translate(-bounds.topLeft())
                _paint_paths(canvas, run, rect, frame.width())
                canvas.setRenderHint(QPainter.SmoothPixmapTransform)
                canvas.setCompositionMode(QPainter.CompositionMode_DestinationIn)
                canvas.drawImage(rect, frame)
            painter.drawImage(bounds.topLeft(), surface)


@dataclass(frozen=True)
class SpellOrder:
    keys: tuple
    selected: object


class SpellLayer(QObject):
    changed = Signal()
    selection_changed = Signal()

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.load(())

    def load(self, spells):
        self.active = False
        self.items = tuple(spells)
        self.index = -1
        self.selecting = bool(spells)
        self.template = Spell("burst", 0, 0, 20)
        self.cancel()
        self._paths = None

    def activate(self, active):
        self.cancel()
        self.active = active
        if active:
            self.selection_changed.emit()

    def cancel(self):
        self.anchor = self.draft = None

    @property
    def current(self):
        return self.template if self.index == -1 else self.items[self.index]

    def choose_cell(self):
        self.cancel()
        self.selecting = True
        self.selection_changed.emit()
        self.view.setFocus()
        self.view.update()

    def select(self, index):
        self.cancel()
        self.selecting = False
        if index == -1:
            self.template = replace(self.current, visibility="host")
        self.index = index
        self.selection_changed.emit()
        self.view.update()

    def start_shape(self, kind):
        # A shape choice starts a private template. It never mutates a placed area.
        self.cancel()
        self.template = Spell(kind, 0, 0, self.current.feet,
                              angle=round(self.current.angle / 45) * 45 % 360)
        self.index = -1
        self.selecting = False
        self.selection_changed.emit()
        self.view.setFocus()
        self.view.update()

    def covers(self, index, cell):
        clipped = cell.intersected(QRectF(self.view.grid.area))
        return not clipped.isEmpty() and self.paths()[index].contains(clipped.center())

    def reorder(self, source, target, indices=None):
        items = reordered(self.items, source, target, indices)
        if items is self.items:
            return
        self.view.history.remember_spell_order(
            SpellOrder(tuple(s.key for s in self.items), self.items[source].key))
        self.view.can_undo.emit(True)
        self.cancel()
        self.items, self.index, self.selecting = items, target, False
        self._updated()

    def restore_order(self, snapshot):
        # Spell edits, placements and deletions are not undo actions. Only
        # reorder surviving areas, preserving even subsequent visibility edits.
        by_key = {s.key: s for s in self.items}
        restored = [by_key.pop(k) for k in snapshot.keys if k in by_key]
        self.items = tuple(restored) + tuple(by_key.values())
        self.index = next((i for i, s in enumerate(self.items) if s.key is snapshot.selected), -1)
        if self.index < 0:
            self.selecting = True
        self._updated()

    def edit(self, **fields):
        spell = replace(self.current, **fields)
        if spell == self.current:
            return
        self.cancel()
        if self.index == -1:
            self.template = spell
            self.selection_changed.emit()
            self.view.update()
        else:
            self._commit(spell)

    def _commit(self, spell):
        i = self.index
        if i == -1:
            self.index = len(self.items)
            self.items += (replace(spell, key=object()),)
        elif self.items[i] != spell:
            self.items = self.items[:i] + (spell,) + self.items[i+1:]
        else:
            self.view.update()
            return
        self._updated()

    def delete(self):
        if self.index >= 0:
            i = self.index
            self.template = replace(self.current, visibility="host")
            self.index = -1
            self.items = self.items[:i] + self.items[i+1:]
            self.cancel()
            self._updated()

    def _updated(self):
        self._paths = None
        self.changed.emit()
        self.selection_changed.emit()
        self.view.update()

    def _cell(self, point):
        if point is not None and self.view.grid.contains(point):
            return self.view._mark_grid.cell_at(point)
        return None

    def _place(self, cell, point, end):
        grid = self.view._mark_grid
        x, y = cell
        s = self.current
        if s.kind == "burst":
            x, y = end
            center = grid.cell_rect(end).center()
            return replace(s, x=x + (point.x() >= center.x()), y=y + (point.y() >= center.y()))
        a, b = end
        if s.kind == "emanation":
            if end != cell:
                return replace(s, x=min(x, a), y=min(y, b), width=abs(a-x)+1, height=abs(b-y)+1)
            return replace(s, x=x, y=y)
        angle = s.angle
        if end != cell:
            bearing = degrees(atan2(b - y, a - x))
            step = 45 if s.kind == "cone" else 1
            angle = round(bearing / step) * step % 360
        return replace(s, x=x, y=y, angle=angle)

    def press(self, point):
        if self.selecting:
            self.view.set_layer_cell(point)
            cell = self.view.layer_cell_rect()
            if cell is not None:
                self.index = next((i for i in reversed(range(len(self.items)))
                                   if self.covers(i, cell)), -1)
                self.selection_changed.emit()
                self.view.update()
            return
        self.anchor = self._cell(point)
        self.move(point)

    def move(self, point, *, finish=False):
        if self.selecting:
            return
        if self.anchor is None and (self.index >= 0 or finish):
            return
        cell = self._cell(point)
        if cell is None and self.anchor is not None and point is not None:
            area = self.view.grid.area
            point = QPointF(max(area.left(), min(area.right(), point.x())),
                            max(area.top(), min(area.bottom(), point.y())))
            cell = self._cell(point)
        self.draft = self._place(self.anchor or cell, point, cell) if cell is not None else None
        if finish:
            draft = self.draft
            self.cancel()
            if draft is not None:
                self._commit(draft)
                return
        self.view.update()

    def paths(self):
        grid = self.view._mark_grid
        area = self.view.grid.area
        if (self._paths is None or self._grid is not grid or self._area != area):
            self._grid, self._area = grid, area
            self._paths = tuple(outline(s, grid, area) for s in self.items)
        return self._paths

    def public_paths(self):
        if not self.items:
            return ()
        return tuple((s.visibility, path) for s, path in zip(self.items, self.paths())
                     if s.visibility in ("over", "open") and not path.isEmpty())

    def paint_host(self, painter, origin, scale):
        if not self.items and self.draft is None:
            return
        painter.save()
        painter.translate(origin)
        painter.scale(scale, scale)
        area = QRectF(self.view.grid.area)
        painter.setClipRect(area, Qt.IntersectClip)
        for i, path in enumerate(self.paths()):
            if self.draft is None or i != self.index:
                _stroke(painter, path)
        grid = self.view._mark_grid
        if self.draft is not None:
            _stroke(painter, outline(self.draft, grid, area), draft=True)
        if self.active and (self.draft is not None or self.index >= 0):
            s = self.draft or self.current
            if s.x < len(grid.columns) and s.y < len(grid.rows):
                if s.kind == "burst":
                    painter.setBrush(GOLD)
                    painter.setPen(QPen(INK, 2 / scale))
                    painter.drawEllipse(QPointF(grid.columns[s.x], grid.rows[s.y]), 5 / scale, 5 / scale)
                elif s.x + 1 < len(grid.columns) and s.y + 1 < len(grid.rows):
                    box = grid.cell_rect((s.x, s.y))
                    if s.kind == "emanation":
                        last = (min(s.x + s.width - 1, len(grid.columns)-2),
                                min(s.y + s.height - 1, len(grid.rows)-2))
                        box = box.united(grid.cell_rect(last))
                    painter.setBrush(QColor(255, 218, 120, 45))
                    painter.setPen(QPen(GOLD, 1.6 / scale, Qt.DashLine))
                    painter.drawRect(box)
        painter.restore()
