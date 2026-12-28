"""One undo timeline for fog tiles, effects, imported objects and spell order."""

from collections import deque

from PySide6.QtCore import QRect
from PySide6.QtGui import QPainter


class FogHistory:
    TILE = 128
    MAX_BYTES = 96 * 1024 * 1024
    MAX_ACTIONS = 100

    def __init__(self):
        self._actions = deque()
        self._bytes = 0
        self._pending = {}

    def __bool__(self):
        return bool(self._actions)

    def capture(self, frame, bounds):
        """Keep the original pixels once per tile for the entire gesture."""
        bounds = bounds.intersected(frame.rect())
        if bounds.isEmpty():
            return
        side = self.TILE
        for y in range(bounds.top() // side * side, bounds.bottom() + 1, side):
            for x in range(bounds.left() // side * side, bounds.right() + 1, side):
                if (x, y) not in self._pending:
                    tile = QRect(x, y, side, side).intersected(frame.rect())
                    self._pending[x, y] = frame.copy(tile)

    def commit(self, frame):
        changed = {}
        for (x, y), before in self._pending.items():
            if before != frame.copy(x, y, before.width(), before.height()):
                changed[x, y] = before
        self._pending.clear()
        if not changed:
            return
        size = sum(tile.sizeInBytes() for tile in changed.values())
        self._push(size, changed)

    def remember_effects(self, elements):
        # Only the tuple of references is copied. Existing objects are immutable.
        self._push(elements.__sizeof__(), elements)

    def remember_props(self, snapshot):
        # Pictures are shared, never copied when a piece moves or turns.
        self._push(snapshot.state.pieces.__sizeof__() + snapshot.state.assets.__sizeof__(),
                   snapshot)

    def remember_spell_order(self, snapshot):
        self._push(snapshot.keys.__sizeof__(), snapshot)

    def _push(self, size, action):
        self._actions.append((size, action))
        self._bytes += size
        # Always keep the latest complete gesture, even on a very large map.
        while len(self._actions) > 1 and (
            self._bytes > self.MAX_BYTES or len(self._actions) > self.MAX_ACTIONS
        ):
            self._bytes -= self._actions.popleft()[0]

    def undo(self, frame):
        if not self._actions:
            return
        size, tiles = self._actions.pop()
        self._bytes -= size
        if not isinstance(tiles, dict):
            return tiles
        with QPainter(frame) as painter:
            painter.setCompositionMode(QPainter.CompositionMode_Source)
            for (x, y), image in tiles.items():
                painter.drawImage(x, y, image)
