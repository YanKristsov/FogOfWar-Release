"""Map-space brush and a separate, initially transparent player image."""

from dataclasses import replace
from math import nextafter

from PySide6.QtCore import QLineF, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

from effect_layer import EffectLayer
from exits import EXIT_TYPES, SIDES, nearest_side, paint_exits, paint_target, segments, visible_exits
from grid import Grid, Tool, draw_overlay
from history import FogHistory
from marks import MARKS, comment_at, comment_bounds, paint_marks
from navigation import Camera, Navigation, fitted_rect
from prop_layer import PropLayer, PropUndo
from ruler import Ruler
from spell_layer import SpellLayer, SpellOrder, paint_player_map


OPENED = "#32dfed"
CONCEALED = "#ff5797"


def compare_masks(previous, frame):
    """Exclusive-or of the two visibility masks in original PNG coordinates."""
    if previous.isNull() or frame.size() != previous.size():
        return QImage()
    current = frame.convertToFormat(QImage.Format_Alpha8)
    if current == previous or current.isNull():
        return QImage()
    # Use the alpha bytes as palette indices. Every revealed pixel is opaque
    # for the XOR, even on a black map. The two masks never contain overlays.
    diff = QImage(frame.size(), QImage.Format_ARGB32_Premultiplied)
    diff.fill(Qt.transparent)
    with QPainter(diff) as painter:
        painter.setCompositionMode(QPainter.CompositionMode_Xor)
        for mask, color in ((QImage(previous), CONCEALED), (current, OPENED)):
            mask.reinterpretAsFormat(QImage.Format_Indexed8)
            mask.setColorTable([0] + [QColor(color).rgba()] * 255)
            painter.drawImage(0, 0, mask)
    return diff


class FrameView(QWidget):
    """Render a prepared image over black. Never receives the original map."""

    def __init__(self, camera):
        super().__init__()
        self.camera = camera
        self.camera.changed.connect(self.update)
        self.frame = QImage()
        self.exit_bars = ()
        self.spell_paths = ()

    def set_frame(self, frame, exit_bars=(), spell_paths=()):
        self.frame = frame
        self.exit_bars = () if frame.isNull() else exit_bars
        self.spell_paths = () if frame.isNull() else spell_paths
        self.update()

    def viewport(self):
        return QRectF(self.rect())

    def paintEvent(self, event):
        with QPainter(self) as painter:
            screen = self.viewport()
            # A zoomed preview must never spill into the margins around the screen.
            painter.setClipRect(screen)
            painter.fillRect(screen, Qt.black)
            if not self.frame.isNull():
                painter.setRenderHint(QPainter.SmoothPixmapTransform)
                rect = self.camera.image_rect(screen)
                painter.setWorldTransform(self.camera.transform(screen), True)
                paint_player_map(painter, rect, self.frame, self.spell_paths)
                if self.exit_bars:
                    paint_exits(painter, rect, self.frame.width(), self.exit_bars)


class PlayerView(FrameView):
    resized = Signal(QSize)
    visibility_changed = Signal()
    closed = Signal()
    exit_fullscreen = Signal()

    def __init__(self):
        super().__init__(Camera())
        self.last_mask = QImage()
        self.setWindowTitle("Туман войны — Игроки")
        self.setStyleSheet("background-color: black;")
        self.resize(640, 400)

    def set_frame(self, frame, exit_bars=(), spell_paths=()):
        if frame.isNull() and not self.frame.isNull() and not self.isMinimized():
            # Snapshot once on detach. Subsequent black frames cannot replace it.
            self.last_mask = self.frame.convertToFormat(QImage.Format_Alpha8)
        super().set_frame(frame, exit_bars, spell_paths)

    def resizeEvent(self, event):
        self.resized.emit(event.size())

    def showEvent(self, event):
        self.visibility_changed.emit()

    def hideEvent(self, event):
        if self.isMinimized() and not self.frame.isNull():
            self.last_mask = self.frame.convertToFormat(QImage.Format_Alpha8)
        self.visibility_changed.emit()

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if self.isFullScreen() and event.key() == Qt.Key_Escape:
            self.exit_fullscreen.emit()
            return
        super().keyPressEvent(event)


class PlayerPreview(FrameView):
    """Scale the entire player viewport, including its black margins."""

    screen_changed = Signal()

    def __init__(self, players):
        super().__init__(players.camera)
        self.views = {}
        self.navigation = Navigation(self, preview=True)
        self.setToolTip("Колесо мыши — масштаб. Перетащите левой кнопкой мыши, чтобы сдвинуть кадр игроков.")
        self.setStyleSheet("background-color: #303e50;")
        self.setAttribute(Qt.WA_StyledBackground)
        self.screen_size = players.size()
        players.resized.connect(self.set_screen_size)

    def set_screen_size(self, size):
        if not size.isEmpty() and size != self.screen_size:
            self.screen_size = size
            self.update()
            self.screen_changed.emit()

    def viewport(self):
        return fitted_rect(self.screen_size, QRectF(self.rect()))


class MapView(QWidget):
    changed = Signal()
    map_loaded = Signal(QSize)
    grid_changed = Signal()
    tool_changed = Signal()
    overlay_changed = Signal()
    layer_cell_changed = Signal()
    marks_changed = Signal()
    exits_changed = Signal()
    comment_selected = Signal(object)
    can_undo = Signal(bool)

    def __init__(self):
        super().__init__()
        self.source = QImage()
        self.frame = QImage()
        self.fog_diff = QImage()
        self.camera = Camera()
        self.camera.changed.connect(self.update)
        self.navigation = Navigation(self)
        self.props = PropLayer(self)
        self.effects = EffectLayer(self)
        self.spells = SpellLayer(self)
        self.navigation.pointer.connect(self._hover_after_navigation)
        self.brush_percent = 10
        self.brush_shape = "round"
        self.hide_mode = False
        self.tool = Tool.BRUSH
        self.grid = None
        self.grid_configured = False
        self.ruler = None
        self.mark_kind = None
        self.marks = {}
        self.exit_kind = None
        self.exits = {}
        self.comment_mode = False
        self.comment_cell = None
        self.comments = {}
        self._mark_grid = None
        self.layer_cell = None
        self.show_lines = True
        self.history = FogHistory()
        self._cursor = None
        self._anchor = None
        self._last = None
        self._button = None
        self._measure_press = None
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(240, 160)

    def set_map(self, image, *, mask=None, grid=None, tool=Tool.BRUSH, marks=None, exits=None,
                effects=(), spells=(), props=None):
        # Flatten transparent PNGs against the same black background as the players.
        source = QImage(image.size(), QImage.Format_RGB32)
        frame = QImage(image.size(), QImage.Format_ARGB32_Premultiplied)
        if source.isNull() or frame.isNull():
            return False
        source.fill(Qt.black)
        with QPainter(source) as painter:
            painter.drawImage(source.rect(), image)
        frame.fill(Qt.transparent)
        if mask is not None:
            # Start transparent. Only source pixels inside the saved alpha mask
            # can become part of the preview, even when the PNG was relocated.
            with QPainter(frame) as painter:
                painter.drawImage(0, 0, mask)
                painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
                painter.drawImage(0, 0, source)
        self.source = source
        self.frame = frame
        self.fog_diff = QImage()
        self.history = FogHistory()
        self.camera.load(source.size())
        self.map_loaded.emit(source.size())
        self.can_undo.emit(False)
        self.grid_configured = grid is not None
        self._set_grid(grid or Grid(source.rect(), min(50, source.width(), source.height())))
        self.marks = dict(marks or {})
        self.exits = dict(exits or {})
        self.props.load(props)
        self.effects.load(effects)
        self.spells.load(spells)
        self.comments = {}
        self._button = None
        self.set_tool(tool)
        self.grid_changed.emit()
        self.changed.emit()
        return True

    def set_tool(self, tool):
        self._finish_gesture()
        self.set_layer_cell(None)
        self.props.activate(False)
        self.effects.activate(False)
        self.spells.activate(False)
        self.ruler = None
        self.mark_kind = None
        self.exit_kind = None
        self.comment_mode = False
        self.comment_cell = None
        self._anchor = self._cursor = None
        self.tool = tool
        self.setCursor(Qt.ArrowCursor if tool == Tool.BRUSH else Qt.CrossCursor)
        self.tool_changed.emit()
        self.update()

    def resize_effect(self, steps):
        return self.effects.resize(steps)

    def set_effects(self, enabled):
        if self.grid is not None and self.tool in (Tool.BRUSH, Tool.CELLS):
            self._set_overlay(effects=enabled)

    def set_props(self, enabled):
        if self.grid is not None and self.tool in (Tool.BRUSH, Tool.CELLS):
            self._set_overlay(props=enabled)

    def set_spells(self, enabled):
        if self.grid is not None and self.tool in (Tool.BRUSH, Tool.CELLS):
            self._set_overlay(spells=enabled)

    def set_layer_cell(self, point):
        # Share the filter across all three panels. It is local to the host,
        # independent of the fog selection and never part of a session.
        cell = self._mark_grid.cell_at(point) if point is not None else None
        if self.layer_cell != cell:
            self.layer_cell = cell
            self.layer_cell_changed.emit()
            self.update()

    def layer_cell_rect(self):
        if self.layer_cell is not None:
            return self._mark_grid.cell_rect(self.layer_cell)
        return None

    def set_ruler(self, enabled):
        # Keep the saved brush/cells choice and its signals separate from the
        # temporary overlay. Measuring must never queue a session write.
        if enabled and (not self.grid_configured or self.tool not in (Tool.BRUSH, Tool.CELLS)):
            return
        self._set_overlay(ruler=Ruler() if enabled else None)

    def set_mark_kind(self, kind):
        if self.grid is None or self.tool not in (Tool.BRUSH, Tool.CELLS) or kind not in MARKS:
            return
        self._set_overlay(kind=kind)

    def set_comments(self, enabled):
        if self.grid is not None and self.tool in (Tool.BRUSH, Tool.CELLS):
            self._set_overlay(comments=enabled)

    def set_exit_kind(self, kind):
        if self.grid is not None and self.tool in (Tool.BRUSH, Tool.CELLS) and kind in EXIT_TYPES:
            self._set_overlay(exit_kind=kind)

    def player_exits(self):
        if not self.exits:
            return ()
        return visible_exits(self.frame, self.exits, self._mark_grid, self.grid.area)

    def cell_label(self, cell):
        # Display positions relative to the play area. Keep the stored address
        # relative to the PNG so that cropping never reassigns a note.
        first = self._mark_grid.cell_at(QPointF(self.grid.area.topLeft()))
        col, row = cell[0] - first[0], cell[1] - first[1]
        if not (0 <= col < len(self.grid.columns) - 1 and 0 <= row < len(self.grid.rows) - 1):
            return "За границами игровой области"
        if len(cell) == 4:
            last_col, last_row = cell[2] - first[0], cell[3] - first[1]
            columns = f"Столбцы {col + 1}–{last_col + 1}" if col != last_col else f"Столбец {col + 1}"
            rows = f"Строки {row + 1}–{last_row + 1}" if row != last_row else f"Строка {row + 1}"
            return f"{columns}  ·  {rows}"
        return f"Столбец {col + 1}  ·  Строка {row + 1}"

    def focus_comment(self, cell):
        grid = self._mark_grid
        # Older notes remain editable even if recalibration removed their cell.
        bounds = comment_bounds(grid, cell)
        if not bounds.isEmpty():
            cropped = bounds.intersected(QRectF(self.grid.area))
            focus = self.camera.focus_area if len(cell) == 4 else self.camera.focus_cell
            focus(bounds if cropped.isEmpty() else cropped, self.viewport())
        self.comment_selected.emit(cell)

    def _comment_selection(self):
        if self._anchor is None or self._cursor is None:
            return None
        rect = self.grid.selection(self._anchor, self._cursor)
        if rect.isEmpty():
            return None
        first = self._mark_grid.cell_at(rect.topLeft())
        last = self._mark_grid.cell_at(rect.bottomRight())
        if first != last:
            return first + last
        bounds = self._mark_grid.cell_rect(first).intersected(QRectF(self.grid.area))
        scale = self.camera.image_rect(self.viewport()).width() / self.source.width()
        return comment_at(self._anchor, first, bounds, scale, self.comments, self.marks)

    @property
    def overlay_active(self):
        return (self.ruler is not None or self.mark_kind is not None
                or self.exit_kind is not None or self.comment_mode or self.effects.active
                or self.spells.active or self.props.active)

    def _set_overlay(self, *, ruler=None, kind=None, exit_kind=None, comments=False, effects=False,
                     spells=False, props=False):
        self._finish_gesture()
        if not (effects or spells or props):
            self.set_layer_cell(None)
        self._anchor = self._cursor = None
        self.ruler, self.mark_kind = ruler, kind
        self.exit_kind = exit_kind
        self.comment_mode, self.comment_cell = comments, None
        self.effects.activate(effects)
        self.props.activate(props)
        self.spells.activate(spells)
        self.setCursor(Qt.CrossCursor if self.overlay_active or self.tool != Tool.BRUSH else Qt.ArrowCursor)
        self.overlay_changed.emit()
        self.update()

    def cancel_selection(self):
        if self.overlay_active:
            self._set_overlay()
            return
        configuring = self.tool in (Tool.MEASURE, Tool.ORIGIN, Tool.AREA)
        if configuring or (self.tool == Tool.CELLS and self._anchor is not None):
            # Clearing the pressed button also disarms the pending mouse release.
            self.set_tool(Tool.CELLS)

    def adjust_grid(self, **changes):
        self._apply_grid(replace(self.grid, **changes))

    def _set_grid(self, grid):
        self.set_layer_cell(None)
        self.grid = grid
        # A cropped playing area must not renumber the cells of existing marks.
        full = self.source.rect()
        self._mark_grid = grid if grid.area == full else replace(grid, area=full)

    def _apply_grid(self, grid):
        self._set_grid(grid)
        self.grid_configured = True
        self.set_tool(Tool.CELLS)
        self.grid_changed.emit()

    @property
    def diameter(self):
        short_side = min(self.source.width(), self.source.height())
        return max(1, round(short_side * self.brush_percent / 100))

    @property
    def hiding(self):
        return self.hide_mode or self._button == Qt.RightButton

    @property
    def measuring_second(self):
        return self.tool == Tool.MEASURE and self._anchor is not None

    def _commit(self):
        self.history.commit(self.frame)
        self.can_undo.emit(bool(self.history))

    def _finish_gesture(self):
        self.props.cancel_drag()
        self.effects.cancel_drag()
        self.spells.cancel()
        if self._button is not None and self.tool == Tool.BRUSH:
            self._commit()
        self._button = self._last = self._measure_press = None

    def hide_all(self):
        if self.frame.isNull():
            return
        self.set_tool(Tool.BRUSH if self.tool == Tool.BRUSH else Tool.CELLS)
        self.history.capture(self.frame, self.frame.rect())
        self.frame.fill(Qt.transparent)
        self._commit()
        self.changed.emit()
        self.update()

    def undo(self):
        self._finish_gesture()
        self._anchor = None
        if not self.history:
            self.update()
            return
        elements = self.history.undo(self.frame)
        self.can_undo.emit(bool(self.history))
        if isinstance(elements, PropUndo):
            self.props.restore(elements)
            return
        if isinstance(elements, SpellOrder):
            self.spells.restore_order(elements)
            return
        if elements is not None:
            self.effects.restore(elements)
            return
        self.changed.emit()
        self.tool_changed.emit()
        self.update()

    def viewport(self):
        return QRectF(self.rect())

    def _hover_after_navigation(self, pos):
        self._cursor = self._map_point(pos) if pos is not None else None
        if self.spells.active:
            self.spells.move(self._cursor)
        if self.ruler is not None:
            self.ruler.hover(self.grid.cell_at(self._cursor))
        self.update()

    def rotate(self, degrees):
        self._finish_gesture()
        self._cursor = self._anchor = None
        self.camera.rotation = (self.camera.rotation + degrees) % 360 if degrees else 0
        self.update()

    def _map_point(self, pos, clamp=False, *, unbounded=False):
        # Use the same target rectangle as paintEvent, including zoom and pan.
        screen = self.viewport()
        image_rect = self.camera.image_rect(screen)
        if self.camera.rotation:
            turn = self.camera.transform(screen)
            # Hit-test in display coordinates: a reversed axis exchanges
            # the inclusive and exclusive PNG edges.
            visible = turn.mapRect(image_rect).intersected(screen)
            if not clamp and not unbounded and not (visible.left() <= pos.x() < visible.right()
                                  and visible.top() <= pos.y() < visible.bottom()):
                return None
            inverse, _ = turn.inverted()
            pos = inverse.map(pos)
            screen = inverse.mapRect(screen)
            clamp = True
        # A picture's rotation handle can lie in the margin outside the PNG.
        if unbounded:
            return (pos - image_rect.topLeft()) * (self.source.width() / image_rect.width())
        rect = image_rect.intersected(screen)
        if rect.isEmpty():
            return None
        if clamp:
            pos = QPointF(max(rect.left(), min(pos.x(), rect.right())),
                          max(rect.top(), min(pos.y(), rect.bottom())))
        elif not (rect.left() <= pos.x() < rect.right() and rect.top() <= pos.y() < rect.bottom()):
            return None
        point = (pos - image_rect.topLeft()) * (self.source.width() / image_rect.width())
        if self.tool == Tool.CELLS or self.overlay_active:
            # Remove floating point drift on grid lines. The right and bottom
            # viewport edges are exclusive, even if a drag ends outside.
            x, y = round(point.x(), 9), round(point.y(), 9)
            if pos.x() == rect.right() or (self.camera.rotation in (180, 270) and pos.x() > rect.left()):
                x = nextafter(x, 0)
            if pos.y() == rect.bottom() or (self.camera.rotation in (90, 180) and pos.y() > rect.top()):
                y = nextafter(y, 0)
            return QPointF(x, y)
        if self.tool in (Tool.ORIGIN, Tool.AREA, Tool.MEASURE):
            return QPointF(point.toPoint())
        return point

    def _stroke(self, point):
        start = self._last if self._last is not None else point
        pad = self.diameter / 2 + 2
        bounds = QRectF(start, point).normalized().adjusted(-pad, -pad, pad, pad)
        self.history.capture(self.frame, bounds.toAlignedRect())
        # Only the pixels under the textured pen reach the shared image.
        with QPainter(self.frame) as painter:
            if self.hiding:
                painter.setCompositionMode(QPainter.CompositionMode_Clear)
                brush = QBrush(Qt.black)
            else:
                brush = QBrush(self.source)
            if self.brush_shape == "square":
                # Sweep an axis-aligned square along the complete movement.
                # Diagonal strokes keep square corners even on fast drags.
                r = self.diameter / 2
                dx = r if point.x() >= start.x() else -r
                dy = r if point.y() >= start.y() else -r
                painter.setPen(Qt.NoPen)
                painter.setBrush(brush)
                painter.drawConvexPolygon(QPolygonF([
                    start + QPointF(-dx, -dy), start + QPointF(dx, -dy),
                    point + QPointF(dx, -dy), point + QPointF(dx, dy),
                    point + QPointF(-dx, dy), start + QPointF(-dx, dy),
                ]))
            else:
                painter.setPen(QPen(brush, self.diameter, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                if start == point:
                    painter.drawPoint(point)
                else:
                    painter.drawLine(QLineF(start, point))
        self._last = point
        self.changed.emit()
        self.update()

    def _apply_cells(self, rect):
        if rect.isEmpty():
            return
        self.history.capture(self.frame, rect)
        with QPainter(self.frame) as painter:
            painter.setCompositionMode(QPainter.CompositionMode_Source)
            if self.hiding:
                painter.fillRect(rect, Qt.transparent)
            else:
                painter.drawImage(rect, self.source, rect)
        self._commit()
        self.changed.emit()

    def _mark_cell(self):
        if self._cursor is not None and self.grid.contains(self._cursor):
            return self._mark_grid.cell_at(self._cursor)
        return None

    def exit_target(self):
        cell = self._mark_cell()
        if cell is None:
            return None
        box = self._mark_grid.cell_rect(cell).intersected(QRectF(self.grid.area))
        return (*cell, nearest_side(box, self._cursor))

    def _edit_mark(self, button):
        if self.exit_kind:
            key, kind = self.exit_target(), self.exit_kind
            entries, changed = self.exits, self.exits_changed
        else:
            key, kind = self._mark_cell(), self.mark_kind
            entries, changed = self.marks, self.marks_changed
        if key is None:
            return
        if button == Qt.LeftButton and entries.get(key) != kind:
            entries[key] = kind
        elif button == Qt.RightButton and key in entries:
            del entries[key]
        else:
            return
        changed.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton and (
                self.props.active or self.effects.active or self.spells.active):
            self.set_layer_cell(self._map_point(event.position()))
            return
        if self.props.active:
            if event.button() == Qt.LeftButton:
                self.props.press(self._map_point(event.position(), unbounded=True))
            return
        if self.spells.active:
            if event.button() == Qt.LeftButton:
                self.spells.press(self._map_point(event.position()))
            return
        if self.effects.active:
            if event.button() == Qt.LeftButton:
                self.effects.press(self._map_point(event.position()))
            return
        if self.comment_mode:
            self._cursor = self._map_point(event.position())
            if event.button() == Qt.LeftButton and self._mark_cell() is not None:
                self._anchor = self._cursor
            self.update()
            return
        if self.mark_kind is not None or self.exit_kind is not None:
            self._cursor = self._map_point(event.position())
            self._edit_mark(event.button())
            self.update()
            return
        if self.ruler is not None:
            if event.button() == Qt.LeftButton:
                self._cursor = self._map_point(event.position())
                self.ruler.click(self.grid.cell_at(self._cursor))
                self.update()
            return
        if self._button is not None or event.button() not in (Qt.LeftButton, Qt.RightButton):
            return
        if self.tool not in (Tool.BRUSH, Tool.CELLS) and event.button() == Qt.RightButton:
            self.set_tool(Tool.CELLS)
            return
        point = self._map_point(event.position())
        if point is None or (self.tool == Tool.CELLS and not self.grid.contains(point)):
            return
        self._button = event.button()
        self._cursor = point
        if self.tool == Tool.BRUSH:
            self._stroke(point)
        elif self._anchor is None:
            self._anchor = point
            if self.tool == Tool.MEASURE:
                self._measure_press = event.position()
                self.tool_changed.emit()
        self.update()

    def mouseMoveEvent(self, event):
        if self.props.active:
            if self.props.anchor is not None and not event.buttons() & Qt.LeftButton:
                self.props.cancel_drag()
                self.update()
            self.props.move(self._map_point(event.position(), unbounded=True))
            return
        if self.spells.active:
            if self.spells.anchor is not None and not event.buttons() & Qt.LeftButton:
                self.spells.cancel()
            self.spells.move(self._map_point(event.position(), clamp=self.spells.anchor is not None))
            return
        if self.effects.active:
            if self.effects.anchor is not None:
                if event.buttons() & Qt.LeftButton:
                    self.effects.drag(self._map_point(event.position(), clamp=True))
                else:
                    self.effects.cancel_drag()
                    self.update()
            return
        if self.comment_mode and self._anchor is not None:
            if not event.buttons() & Qt.LeftButton:
                self._anchor = None
            self._cursor = self._map_point(event.position(), clamp=True)
            self.update()
            return
        if self.overlay_active:
            self._hover_after_navigation(event.position())
            return
        if self._button is not None and not event.buttons() & self._button:
            self._finish_gesture()
            self._anchor = None
        dragging = self._button is not None
        self._cursor = self._map_point(event.position(), clamp=dragging and self.tool != Tool.BRUSH)
        if self._cursor is None:
            self._last = None
        elif dragging and self.tool == Tool.BRUSH:
            self._stroke(self._cursor)
        self.update()

    def mouseReleaseEvent(self, event):
        if self.props.active:
            if event.button() == Qt.LeftButton:
                self.props.move(self._map_point(event.position(), unbounded=True), finish=True)
            return
        if self.spells.active:
            if event.button() == Qt.LeftButton:
                self.spells.move(self._map_point(event.position(), clamp=True), finish=True)
            return
        if self.effects.active:
            if event.button() == Qt.LeftButton:
                self.effects.drag(self._map_point(event.position(), clamp=True), finish=True)
            return
        if self.comment_mode:
            if event.button() == Qt.LeftButton and self._anchor is not None:
                self._cursor = self._map_point(event.position(), clamp=True)
                key = self._comment_selection()
                self._anchor = None
                if key is not None:
                    self.comment_selected.emit(key)
                self.update()
            return
        if event.button() != self._button:
            return
        point = self._map_point(event.position(), clamp=self.tool != Tool.BRUSH)
        self._cursor = point
        if self.tool == Tool.BRUSH:
            if point is not None and self._last is not None and point != self._last:
                self._stroke(point)
        elif self.tool == Tool.CELLS:
            # Drag feedback stays on the host until the final rectangle is known.
            self._apply_cells(self.grid.selection(self._anchor, point))
            self._anchor = None
        elif self.tool == Tool.MEASURE:
            # A shaky first click should not create a tiny grid and let the
            # second calibration click reveal a cell to the players.
            deliberate = (self._measure_press is None or
                          (event.position() - self._measure_press).manhattanLength()
                          >= QApplication.startDragDistance())
            if deliberate and point != self._anchor:
                self._apply_grid(self.grid.measure(self._anchor.toPoint(), point.toPoint()))
        elif self.tool == Tool.ORIGIN:
            self.adjust_grid(x=round(point.x()), y=round(point.y()))
        elif self.tool == Tool.AREA:
            rect = QRectF(self._anchor, point).normalized().toRect().intersected(self.source.rect())
            self._anchor = None
            if not rect.isEmpty():
                self.adjust_grid(area=rect)
        self._finish_gesture()
        self.update()

    def leaveEvent(self, event):
        self._cursor = self._last = None
        if self.spells.active and self.spells.anchor is None:
            self.spells.cancel()
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor("#0c121b"))
            if self.source.isNull():
                painter.setPen(QColor("#b7c4d5"))
                painter.drawText(self.rect(), Qt.AlignCenter, "Откройте карту в формате PNG")
                return
            rect = self.camera.image_rect(self.viewport())
            scale = rect.width() / self.source.width()
            turn = self.camera.transform(self.viewport())
            painter.save()
            painter.setWorldTransform(turn, True)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            if self.tool not in (Tool.ORIGIN, Tool.MEASURE):
                painter.setOpacity(0.48)
            painter.drawImage(rect, self.source)
            painter.setOpacity(1)
            painter.drawImage(rect, self.frame)
            self.props.paint_host(painter, rect.topLeft(), scale)
            self.effects.paint_host(painter, rect.topLeft(), scale)
            if not self.fog_diff.isNull():
                painter.setOpacity(0.72)
                painter.drawImage(rect, self.fog_diff)
                painter.setOpacity(1)
            if self.tool != Tool.BRUSH or self.overlay_active:
                painter.save()
                painter.translate(rect.topLeft())
                painter.scale(scale, scale)
                painter.setClipRect(self.source.rect())
                draw_overlay(painter, self.grid, self.tool, scale, self.show_lines,
                             self._anchor, None if self.overlay_active else self._cursor, self.hiding)
                painter.restore()
            self.spells.paint_host(painter, rect.topLeft(), scale)
            if self.marks or self.comments or self.mark_kind or self.comment_mode:
                dragging = self.comment_mode and self._anchor is not None
                hover = self._mark_cell() if self.mark_kind or (self.comment_mode and not dragging) else None
                selected = self._comment_selection() if dragging else self.comment_cell
                paint_marks(painter, self.marks, self.comments, self._mark_grid, self.grid.area,
                            rect.topLeft(), scale, self.mark_kind, hover, selected)
            if self.exits:
                paint_exits(painter, rect, self.source.width(),
                            segments(self.exits, self._mark_grid, self.grid.area))
            self.props.paint_handles(painter, rect.topLeft(), scale)
            if self.layer_cell is not None:
                cell = self.layer_cell_rect()
                box = QRectF(rect.topLeft() + cell.topLeft() * scale, cell.size() * scale)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor("#162131"), 3))
                painter.drawRect(box)
                painter.setPen(QPen(QColor("#87e4cc"), 1.5, Qt.DashLine))
                painter.drawRect(box)
            painter.restore()
            if self.exit_kind:
                target = self.exit_target()
                if target is not None:
                    col, row, side = target
                    cell = self._mark_grid.cell_rect((col, row)).intersected(QRectF(self.grid.area))
                    box = QRectF(rect.topLeft() + cell.topLeft() * scale, cell.size() * scale)
                    sides = tuple(SIDES)
                    side = sides[(sides.index(side) + self.camera.rotation // 90) % 4]
                    paint_target(painter, turn.mapRect(box), side, self.viewport())
            if self.ruler is not None:
                self.ruler.paint(painter, self.grid, rect.topLeft(), scale, self.viewport(), self._cursor, turn)
            elif self.tool == Tool.BRUSH and not self.overlay_active and self._cursor is not None:
                center = turn.map(rect.topLeft() + self._cursor * scale)
                radius = self.diameter * scale / 2
                painter.setRenderHint(QPainter.Antialiasing)
                tint = "#ffac89" if self.hiding else "#83ffdf"
                for color, width in (("#151c23", 3), (tint, 1.5)):
                    painter.setPen(QPen(QColor(color), width))
                    if self.brush_shape == "square":
                        painter.drawRect(QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius))
                    else:
                        painter.drawEllipse(center, radius, radius)
