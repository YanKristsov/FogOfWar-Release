"""Editable effects in original PNG coordinates, independent of the fog image."""

from dataclasses import replace
from math import hypot

from PySide6.QtCore import QObject, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen

from effects import DEFAULT_SCHOOL, EFFECT_MODES, Effect, effect_bounds, hit_effect, paint_effect
from layer_order import painted_in, reordered


class EffectLayer(QObject):
    changed = Signal()
    selection_changed = Signal()

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.elements = ()
        self.active = False
        self.mode = "select"
        self.school = DEFAULT_SCHOOL
        self.index = -1
        self.anchor = None
        self.draft = None

    def load(self, elements):
        self.elements = tuple(elements)
        self.activate(False)
        self.index = -1
        self.selection_changed.emit()

    def activate(self, active):
        self.active = active
        self.cancel_drag()
        self.mode = "select"
        if active:
            self.selection_changed.emit()

    def cancel_drag(self):
        self.anchor = self.draft = None

    @property
    def placing(self):
        return self.mode in EFFECT_MODES

    @property
    def selected(self):
        if 0 <= self.index < len(self.elements):
            return self.elements[self.index]
        return None

    def choose(self, mode, school=None):
        self.cancel_drag()
        self.mode = mode
        if school is not None:
            self.school = school
        self.selection_changed.emit()
        self.view.setFocus()
        self.view.update()

    def select(self, index):
        self.index = index
        self.choose("resize" if self.mode == "resize" else "select")

    def _commit(self, elements, index, *, reordering=False):
        if not reordering and elements == self.elements:
            return
        self.view.history.remember_effects(self.elements)
        self.view.can_undo.emit(True)
        self._restore(elements, index)

    def _restore(self, elements, index):
        self.cancel_drag()
        self.elements = elements
        self.index = index
        self.changed.emit()
        self.selection_changed.emit()
        self.view.update()

    def restore(self, elements):
        if len(elements) == len(self.elements) + 1:
            # Deletion keeps the surviving objects. Identity distinguishes
            # copies of the same effect placed at exactly the same coordinates.
            index = next((i for i, current in enumerate(self.elements)
                          if current is not elements[i]), len(self.elements))
            self._restore(elements, index)
            return
        # A reorder retains the original objects, even for overlapping copies.
        if len(elements) == len(self.elements) and self.selected:
            for i, element in enumerate(elements):
                if element is self.selected and i != self.index:
                    self._restore(elements, i)
                    return
        # Reselect a restored object, but never accidentally pick its neighbour.
        index = next((i for i, e in enumerate(elements)
                      if i >= len(self.elements) or e != self.elements[i]), -1)
        self._restore(elements, index)

    def _replace_selected(self, element):
        i = self.index
        self._commit(self.elements[:i] + (element,) + self.elements[i+1:], i)

    def toggle_visible(self):
        if self.selected:
            self._replace_selected(replace(self.selected, visible=not self.selected.visible))

    def reorder(self, source, target, indices=None):
        items = reordered(self.elements, source, target, indices)
        if items is not self.elements:
            self.mode = "select"
            self._commit(items, target, reordering=True)

    def covers(self, index, cell):
        effect = self.elements[index]
        return painted_in(cell, effect_bounds(effect), lambda p: paint_effect(p, effect))

    def show_all(self, visible):
        self._commit(tuple(replace(e, visible=visible) for e in self.elements), self.index)

    def delete(self):
        if self.selected:
            self._commit(self.elements[:self.index] + self.elements[self.index+1:], -1)

    def _pick(self, point, *, prefer_selected=False):
        rect = self.view.camera.image_rect(self.view.viewport())
        tolerance = 4 * self.view.source.width() / rect.width()
        if prefer_selected and self.selected and hit_effect(self.selected, point, tolerance):
            return self.index
        return next((i for i in reversed(range(len(self.elements)))
                     if hit_effect(self.elements[i], point, tolerance)), -1)

    def press(self, point):
        self.cancel_drag()
        if point is None:
            return
        if self.mode in ("select", "resize"):
            # A shape selected in the list can be dragged from under another.
            index = self._pick(point, prefer_selected=self.mode == "select")
            if index != self.index:
                self.select(index)
            if index < 0 or self.mode == "resize":
                self.view.set_layer_cell(point)
            if self.mode == "select" and self.selected:
                self.anchor = point
        elif EFFECT_MODES[self.mode] == "item":
            short = min(self.view.source.width(), self.view.source.height())
            radius = min(max(4, self.view.grid.step * .65), short * .15)
            x, y = point.toTuple()
            item = Effect(self.mode, x, y, x + radius, y + radius)
            self._commit(self.elements + (item,), len(self.elements))
        else:
            self.anchor = point

    def _moved(self, dx, dy):
        # Always translate the original geometry from the point grabbed. Only
        # the centre of an item must stay on the PNG, just as on placement.
        e = self.selected
        width, height = self.view.source.size().toTuple()
        if EFFECT_MODES[e.kind] == "item":
            x = max(0, min(width, e.x + dx))
            y = max(0, min(height, e.y + dy))
            # Subtracting fractional coordinates can round a maximum radius up.
            max_radius = min(width, height)
            return replace(e, x=x, y=y, x2=x + min(max_radius, e.x2 - e.x),
                           y2=y + min(max_radius, e.y2 - e.y))
        # Clamp a single translation for both endpoints, including reversed
        # lines and areas. Clamping endpoints separately would change the size.
        dx = max(-min(e.x, e.x2), min(dx, width - max(e.x, e.x2)))
        dy = max(-min(e.y, e.y2), min(dy, height - max(e.y, e.y2)))
        return replace(e, x=e.x + dx, y=e.y + dy, x2=e.x2 + dx, y2=e.y2 + dy)

    def drag(self, point, *, finish=False):
        if self.anchor is None:
            return
        self.draft = None
        if point is not None:
            dx, dy = (point - self.anchor).toTuple()
            if self.mode == "select":
                if dx or dy:
                    self.draft = self._moved(dx, dy)
            else:
                span = min(abs(dx), abs(dy)) if EFFECT_MODES[self.mode] == "area" else hypot(dx, dy)
                if span >= 1:
                    school = self.school if self.mode == "runes" else ""
                    self.draft = Effect(self.mode, *self.anchor.toTuple(), *point.toTuple(),
                                        school=school)
        if finish:
            item = self.draft
            self.cancel_drag()
            if self.mode == "select":
                if item is not None:
                    self._replace_selected(item)
                elif point is not None:
                    # A click without a drag still selects the topmost object.
                    self.view.set_layer_cell(point)
                    self.select(self._pick(point))
            elif item is not None:
                self._commit(self.elements + (item,), len(self.elements))
        self.view.update()

    def resize(self, steps):
        if not self.active or self.mode != "resize":
            return False
        e = self.selected
        if e is None or not steps:
            return True  # Never zoom the map while resizing.
        factor = 1.12 ** max(-24, min(24, steps))
        width, height = self.view.source.size().toTuple()
        if EFFECT_MODES[e.kind] == "item":
            radius = max(1, min(min(width, height), (e.x2 - e.x) * factor))
            resized = replace(e, x2=e.x + radius, y2=e.y + radius)
        else:
            a, b = QPointF(e.x, e.y), QPointF(e.x2, e.y2)
            center, half = (a + b) / 2, (b - a) / 2
            for c, delta, maximum in ((center.x(), half.x(), width), (center.y(), half.y(), height)):
                if delta:
                    factor = min(factor, min(c, maximum - c) / abs(delta))
            if max(abs(half.x()), abs(half.y())) * factor < .5:
                return True
            a, b = center - half * factor, center + half * factor
            resized = replace(e, x=max(0, min(width, a.x())), y=max(0, min(height, a.y())),
                              x2=max(0, min(width, b.x())), y2=max(0, min(height, b.y())))
        self._replace_selected(resized)
        return True

    def player_frame(self, frame):
        if frame.isNull() or not any(e.visible for e in self.elements):
            return frame
        # Draw only into already revealed pixels, preserving the fog's exact
        # alpha. Neither the original PNG nor private geometry leaves the host.
        output = frame.copy()
        if output.isNull():
            return frame
        with QPainter(output) as painter:
            painter.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            for e in self.elements:
                if e.visible:
                    paint_effect(painter, e)
        return output

    def paint_host(self, painter, origin, scale):
        if not self.elements and self.draft is None:
            return
        painter.save()
        painter.translate(origin)
        painter.scale(scale, scale)
        painter.setClipRect(self.view.source.rect(), Qt.IntersectClip)
        # Only the host sees the move until release. Preserve the stacking order.
        moving = self.mode == "select" and self.draft is not None
        selected = self.draft if moving else self.selected
        for i, e in enumerate(self.elements):
            paint_effect(painter, selected if moving and i == self.index else e)
        if self.draft and not moving:
            painter.setOpacity(.8)
            paint_effect(painter, self.draft)
        elif self.active and selected:
            margin = 3 / scale
            box = effect_bounds(selected).adjusted(-margin, -margin, margin, margin)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#162131"), 3 / scale))
            painter.drawRect(box)
            color = "#57f1be" if selected.visible else "#ffe7a3"
            painter.setPen(QPen(QColor(color), 1.5 / scale, Qt.DashLine))
            painter.drawRect(box)
        painter.restore()
