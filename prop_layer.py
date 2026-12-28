"""Independent, proportionally scaled pictures in the original map coordinates."""

from dataclasses import dataclass, replace
from itertools import chain
from math import atan2, degrees, hypot

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QTransform

from layer_order import painted_in, reordered
from prop_models import MAX_SIZE, Piece, Props, check_budget


@dataclass(frozen=True)
class PropUndo:
    state: Props
    index: int
    asset: int
    placing: bool


def local_rect(piece, image):
    ratio = piece.size / max(image.width(), image.height())
    w, h = image.width() * ratio, image.height() * ratio
    return QRectF(-w / 2, -h / 2, w, h)


def _local(piece, point):
    return QTransform().rotate(-piece.angle).map(point - QPointF(piece.x, piece.y))


def _handles(rect, scale):
    # Keep the handles apart even when zoomed out to a very small picture.
    w, h = max(rect.width(), 22 / scale), max(rect.height(), 22 / scale)
    box = QRectF(-w / 2, -h / 2, w, h)
    return box, QPointF(0, box.top() - 22 / scale), (
        box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft())


class PropLayer(QObject):
    changed = Signal()
    selection_changed = Signal()

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.state = Props()
        self.active = self.placing = False
        self.index = self.asset = -1
        self.cancel_drag()

    def load(self, state):
        self.state = state or Props()
        self.index = -1
        self.asset = 0 if self.state.assets else -1
        self.activate(False)
        self.selection_changed.emit()

    def activate(self, active):
        self.cancel_drag()
        self.active = active
        self.placing = active and self.asset >= 0 and not self.state.pieces
        if active:
            self.selection_changed.emit()

    def cancel_drag(self):
        self.anchor = self.gesture = self.draft = None

    @property
    def selected(self):
        return self.state.pieces[self.index] if 0 <= self.index < len(self.state.pieces) else None

    def _sync(self):
        self.selection_changed.emit()
        self.view.update()

    def _commit(self, state, index, asset, placing):
        # A reordered tuple may contain two distinct copies with identical transforms.
        # Edits and add_assets already keep the original pieces tuple for no-ops.
        changed = state.pieces is not self.state.pieces or state.assets != self.state.assets
        if changed:
            self.view.history.remember_props(PropUndo(self.state, self.index, self.asset, self.placing))
            self.view.can_undo.emit(True)
            self.state = state
        self.cancel_drag()
        self.index, self.asset, self.placing = index, asset, placing
        if changed:
            self.changed.emit()
        self._sync()

    def restore(self, snapshot):
        self.cancel_drag()
        self.state, self.index, self.asset = snapshot.state, snapshot.index, snapshot.asset
        self.placing = self.active and snapshot.placing
        self.changed.emit()
        self._sync()

    def add_assets(self, assets):
        # An import batch is atomic. Importing the same file again selects it.
        library = list(self.state.assets)
        known = {a.data: i for i, a in enumerate(library)}
        first = None
        for asset in assets:
            if asset.data not in known:
                known[asset.data] = len(library)
                library.append(asset)
                check_budget(library)
            if first is None:
                first = known[asset.data]
        if first is not None:
            self._commit(replace(self.state, assets=tuple(library)), -1, first, True)

    def choose(self, asset):
        if not 0 <= asset < len(self.state.assets):
            return
        self.cancel_drag()
        self.placing, self.asset, self.index = True, asset, -1
        self._sync()
        self.view.setFocus()

    def select(self, index):
        self.cancel_drag()
        self.placing = False
        self.index = index
        if self.selected:
            self.asset = self.selected.asset
        self._sync()
        self.view.setFocus()

    def delete(self):
        if self.selected:
            items = self.state.pieces
            state = replace(self.state, pieces=items[:self.index] + items[self.index+1:])
            self._commit(state, -1, self.asset, False)

    def reorder(self, source, target, indices=None):
        pieces = reordered(self.state.pieces, source, target, indices)
        if pieces is not self.state.pieces:
            self._commit(replace(self.state, pieces=pieces), target, pieces[target].asset, False)

    def covers(self, index, cell):
        piece = self.state.pieces[index]
        image = self.state.assets[piece.asset].image
        transform = QTransform().translate(piece.x, piece.y).rotate(piece.angle)
        bounds = transform.mapRect(local_rect(piece, image))
        return painted_in(cell, bounds, lambda p: self._draw_piece(p, piece, image))

    def edit(self, *, size=None, angle=None):
        piece = self.selected
        if piece is None:
            return
        if size is not None:
            piece = replace(piece, size=min(MAX_SIZE, max(1, size)))
        if angle is not None:
            piece = replace(piece, angle=angle % 360)
        self._replace(piece)

    def _replace(self, piece):
        if piece == self.selected:
            return
        i, pieces = self.index, self.state.pieces
        state = replace(self.state, pieces=pieces[:i] + (piece,) + pieces[i+1:])
        self._commit(state, i, piece.asset, False)

    def _pick(self, point, *, prefer_selected=False):
        # Transparent margins let the user pick the picture underneath.
        # A selected copy can also be dragged out from under an overlapping one.
        box_hit = -1
        indices = reversed(range(len(self.state.pieces)))
        if prefer_selected and self.selected:
            indices = chain((self.index,), indices)
        for index in indices:
            piece = self.state.pieces[index]
            image = self.state.assets[piece.asset].image
            rect = local_rect(piece, image)
            pos = _local(piece, point)
            if not rect.contains(pos):
                continue
            if box_hit < 0:
                box_hit = index
            x = min(image.width()-1, int((pos.x()-rect.left()) * image.width() / rect.width()))
            y = min(image.height()-1, int((pos.y()-rect.top()) * image.height() / rect.height()))
            if image.pixelColor(x, y).alpha():
                return index
        return box_hit

    def _target(self, point):
        if self.selected and not self.placing:
            piece = self.selected
            image = self.state.assets[piece.asset].image
            scale = self.view.camera.image_rect(self.view.viewport()).width() / self.view.source.width()
            _, knob, corners = _handles(local_rect(piece, image), scale)
            local = _local(piece, point)
            if hypot(*(local - knob).toTuple()) * scale <= 9:
                return "rotate", self.index
            if any(hypot(*(local - corner).toTuple()) * scale <= 8 for corner in corners):
                return "resize", self.index
        if not QRectF(self.view.source.rect()).contains(point):
            return None, -1
        if self.placing:
            return "place", -1
        index = self._pick(point, prefer_selected=True)
        return ("move" if index >= 0 else None), index

    def press(self, point):
        self.cancel_drag()
        action, index = self._target(point)
        if action == "place":
            size = min(MAX_SIZE, max(1, min(self.view.grid.step * 1.5,
                                           min(self.view.source.size().toTuple()) * .4)))
            piece = Piece(self.asset, point.x(), point.y(), size)
            state = replace(self.state, pieces=self.state.pieces + (piece,))
            self._commit(state, len(self.state.pieces), self.asset, True)
        elif action:
            if index != self.index:
                self.select(index)
            self.gesture, self.anchor = action, point
        elif not self.placing:
            self.view.set_layer_cell(point)
            self.select(-1)

    def move(self, point, *, finish=False):
        if self.anchor is None:
            if not finish:
                action, _ = self._target(point)
                self.view.setCursor({"rotate": Qt.CrossCursor, "resize": Qt.SizeFDiagCursor,
                                     "move": Qt.OpenHandCursor, "place": Qt.CrossCursor}.get(
                                         action, Qt.ArrowCursor))
            return
        piece = self.selected
        delta = point - self.anchor
        if delta.isNull():
            self.draft = piece
        elif self.gesture == "move":
            w, h = self.view.source.size().toTuple()
            self.draft = replace(piece, x=min(w, max(0, piece.x + delta.x())),
                                 y=min(h, max(0, piece.y + delta.y())))
        else:
            center = QPointF(piece.x, piece.y)
            a, b = self.anchor - center, point - center
            if self.gesture == "rotate":
                turn = degrees(atan2(b.y(), b.x()) - atan2(a.y(), a.x()))
                self.draft = replace(piece, angle=round(piece.angle + turn, 2) % 360)
            else:
                ratio = hypot(*b.toTuple()) / max(1e-9, hypot(*a.toTuple()))
                self.draft = replace(piece, size=min(MAX_SIZE, max(1, round(piece.size * ratio, 2))))
        if finish:
            draft, gesture = self.draft, self.gesture
            self.cancel_drag()
            if draft != piece:
                self._replace(draft)
            elif delta.isNull() and gesture == "move":
                self.view.set_layer_cell(point)
                self.select(self._pick(point))
        self.view.update()

    @staticmethod
    def _draw_piece(painter, piece, image):
        painter.save()
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.translate(piece.x, piece.y)
        painter.rotate(piece.angle)
        painter.drawImage(local_rect(piece, image), image)
        painter.restore()

    def _paint(self, painter, *, host):
        for i, piece in enumerate(self.state.pieces):
            if host and i == self.index and self.draft:
                piece = self.draft
            self._draw_piece(painter, piece, self.state.assets[piece.asset].image)

    def player_frame(self, frame):
        if frame.isNull() or not self.state.pieces:
            return frame
        result = frame.copy()
        if result.isNull():
            return frame
        with QPainter(result) as painter:
            # SourceAtop keeps the exact alpha of the fog, including brush edges.
            painter.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            self._paint(painter, host=False)
        return result

    def paint_host(self, painter, origin, scale):
        if not self.state.pieces:
            return
        painter.save()
        painter.translate(origin)
        painter.scale(scale, scale)
        painter.setClipRect(self.view.source.rect(), Qt.IntersectClip)
        self._paint(painter, host=True)
        painter.restore()

    def paint_handles(self, painter, origin, scale):
        if not self.active or self.placing or not self.selected:
            return
        piece = self.draft or self.selected
        rect = local_rect(piece, self.state.assets[piece.asset].image)
        box, knob, corners = _handles(rect, scale)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(origin)
        painter.scale(scale, scale)
        painter.translate(piece.x, piece.y)
        painter.rotate(piece.angle)
        painter.setBrush(Qt.NoBrush)
        for color, width in (("#112130", 3.5), ("#73efcd", 1.5)):
            painter.setPen(QPen(QColor(color), width / scale))
            painter.drawRect(box)
            painter.drawLine(QPointF(0, box.top()), knob)
        painter.setPen(QPen(QColor("#112130"), 1.5 / scale))
        painter.setBrush(QColor("#baffee"))
        for corner in corners:
            painter.drawRect(QRectF(corner.x()-4/scale, corner.y()-4/scale, 8/scale, 8/scale))
        painter.setBrush(QColor("#ffda78"))
        painter.drawEllipse(knob, 6/scale, 6/scale)
        painter.restore()
