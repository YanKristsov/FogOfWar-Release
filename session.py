"""A .fow holds one JSON line, the compressed fog mask and optional image blobs."""

import json
import os
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QIODevice, QPointF, QRect, QSaveFile, QSize
from PySide6.QtGui import QImage

from effects import EFFECT_MODES, SCHOOLS, Effect
from exits import EXIT_TYPES, SIDES
from grid import Grid, Tool
from marks import MARKS
from navigation import Camera
from prop_models import (
    MAX_ASSETS, MAX_ASSET_BYTES, MAX_SIZE, MAX_TOTAL_BYTES, Asset, Piece, Props, check_budget,
)
from spell_areas import Spell


FILE_FILTER = "Сессия «Туман войны» (*.fow)"
HEADER_LIMIT = 1024 * 1024


def _number(value, low, high, *, integer=False):
    allowed = (int,) if integer else (int, float)
    if type(value) not in allowed or not low <= value <= high:
        raise ValueError("Invalid session value")
    return value


def _size(values):
    width, height = values
    return QSize(_number(width, 1, 2**31 - 1, integer=True),
                 _number(height, 1, 2**31 - 1, integer=True))


def _read_marks(entries, width, height):
    if not isinstance(entries, list):
        raise ValueError("Invalid marks")
    marks = {}
    for entry in entries:
        if not isinstance(entry, list) or len(entry) != 3:
            raise ValueError("Invalid mark")
        col, row, kind = entry
        # A cell can fall outside the current grid after recalibration, but
        # even a one-pixel grid never has more cells than the PNG has pixels.
        cell = (_number(col, 0, width - 1, integer=True),
                _number(row, 0, height - 1, integer=True))
        if cell in marks or not isinstance(kind, str) or kind not in MARKS:
            raise ValueError("Invalid mark")
        marks[cell] = kind
    return marks


def _read_exits(entries, width, height):
    if not isinstance(entries, list):
        raise ValueError("Invalid exits")
    exits = {}
    for entry in entries:
        if not isinstance(entry, list) or len(entry) != 4:
            raise ValueError("Invalid exit")
        col, row, side, kind = entry
        if (not isinstance(side, str) or side not in SIDES or
                not isinstance(kind, str) or kind not in EXIT_TYPES):
            raise ValueError("Invalid exit type or side")
        key = (_number(col, 0, width - 1, integer=True),
               _number(row, 0, height - 1, integer=True), side)
        if key in exits:
            raise ValueError("Duplicate exit")
        exits[key] = kind
    return exits


def _read_effects(entries, width, height):
    if not isinstance(entries, list):
        raise ValueError("Invalid effect layer")
    result = []
    for entry in entries:
        if not isinstance(entry, list) or len(entry) not in (6, 7):
            raise ValueError("Invalid effect")
        kind, x, y, x2, y2, visible = entry[:6]
        if not isinstance(kind, str) or kind not in EFFECT_MODES or type(visible) is not bool:
            raise ValueError("Invalid effect type or visibility")
        school = ""
        if kind == "runes":
            if len(entry) != 7 or not isinstance(entry[6], str) or entry[6] not in SCHOOLS:
                raise ValueError("Invalid rune school")
            school = entry[6]
        elif len(entry) != 6:
            raise ValueError("Unexpected effect variant")
        mode = EFFECT_MODES[kind]
        _number(x, 0, width)
        _number(y, 0, height)
        extra = min(width, height) if mode == "item" else 0
        _number(x2, 0, width + extra)
        _number(y2, 0, height + extra)
        if ((x, y) == (x2, y2) or (mode == "area" and (x == x2 or y == y2))
                or (mode == "item" and not (x < x2 <= x + extra and y < y2 <= y + extra))):
            raise ValueError("Invalid effect geometry")
        result.append(Effect(kind, x, y, x2, y2, visible, school))
    return tuple(result)


def _read_spells(entries, size):
    if not isinstance(entries, list):
        raise ValueError("Invalid spell list")
    return tuple(Spell.parse(entry, size) for entry in entries)


def _check_piece(piece, asset_count, size):
    _number(piece.asset, 0, asset_count - 1, integer=True)
    _number(piece.x, 0, size.width())
    _number(piece.y, 0, size.height())
    _number(piece.size, 1, MAX_SIZE)
    if _number(piece.angle, 0, 360) == 360:
        raise ValueError("Invalid item rotation")


def _read_payload(stream, data, size):
    remaining = os.fstat(stream.fileno()).st_size - stream.tell()
    pixels = size.width() * size.height()
    mask_limit = pixels + pixels // 100 + 128
    if data["version"] == 1:
        if remaining > mask_limit or "props" in data:
            raise ValueError("Invalid v1 payload")
        return stream.read(), Props()

    # Validate the entire directory before allocating any of the images.
    # No asset bytes are part of the JSON line or the compressed mask.
    props = data.get("props")
    if not isinstance(props, dict):
        raise ValueError("Invalid prop library")
    records, copies = props.get("assets"), props.get("pieces")
    if (not isinstance(records, list) or not 1 <= len(records) <= MAX_ASSETS
            or not isinstance(copies, list)):
        raise ValueError("Invalid prop library")
    mask_bytes = _number(props.get("mask_bytes"), 1, min(mask_limit, 512 * 1024**2), integer=True)
    total = 0
    for record in records:
        if not isinstance(record, list) or len(record) != 3:
            raise ValueError("Invalid prop image")
        total += _number(record[1], 1, MAX_ASSET_BYTES, integer=True)
        _number(record[2], 0, 0xffffffff, integer=True)
    if total > MAX_TOTAL_BYTES or mask_bytes + total != remaining:
        raise ValueError("Invalid payload length")
    pieces = []
    for values in copies:
        if not isinstance(values, list) or len(values) != 5:
            raise ValueError("Invalid prop placement")
        piece = Piece(*values)
        _check_piece(piece, len(records), size)
        pieces.append(piece)
    fog = stream.read(mask_bytes)
    assets = []
    for name, length, checksum in records:
        original = stream.read(length)
        if len(original) != length or zlib.crc32(original) != checksum:
            raise ValueError("Damaged prop image")
        assets.append(Asset.from_bytes(name, original))
        check_budget(assets)
    return fog, Props(tuple(assets), tuple(pieces))


@dataclass(frozen=True)
class ViewState:
    steps: float
    x: float
    y: float
    rotation: int = 0

    @classmethod
    def capture(cls, camera):
        return cls(camera.steps, camera.center.x(), camera.center.y(), camera.rotation)

    @classmethod
    def parse(cls, values, size, rotation=0):
        steps, x, y = values
        if type(rotation) is not int or rotation not in (0, 90, 180, 270):
            raise ValueError("Invalid view rotation")
        return cls(_number(steps, 0, Camera.MAX_STEPS), _number(x, 0, size.width()),
                   _number(y, 0, size.height()), rotation)

    def restore(self, camera):
        camera.steps = self.steps
        camera.center = QPointF(self.x, self.y)
        camera.rotation = self.rotation
        camera.changed.emit()


def _read_views(entries, size):
    if not isinstance(entries, dict):
        raise ValueError("Invalid player views")
    views = {}
    for name, state in entries.items():
        if (not name.strip() or not name.isprintable() or not isinstance(state, list)
                or len(state) != 4):
            raise ValueError("Invalid saved view")
        views[name] = ViewState.parse(state[:3], size, state[3])
    return views


def pack_mask(frame):
    # Store only alpha, omitting scanline padding and all original map colors.
    alpha = frame.convertToFormat(QImage.Format_Alpha8)
    if alpha.isNull():
        raise MemoryError
    data = alpha.constBits()
    stride = alpha.bytesPerLine()
    if stride != alpha.width():
        data = b"".join(data[i:i + alpha.width()] for i in range(0, len(data), stride))
    return zlib.compress(data, level=1)


@dataclass(frozen=True)
class Session:
    png: Path
    size: QSize
    grid: Grid
    host: ViewState
    players: ViewState
    screen: QSize
    cells: bool
    lines: bool
    fog: bytes
    marks: dict = field(default_factory=dict)
    exits: dict = field(default_factory=dict)
    effects: tuple = ()
    views: dict = field(default_factory=dict)
    spells: tuple = ()
    props: Props = Props()

    @classmethod
    def capture(cls, png, view, preview, fog):
        return cls(png, view.source.size(), view.grid, ViewState.capture(view.camera),
                   ViewState.capture(preview.camera), preview.screen_size,
                   view.tool != Tool.BRUSH, view.show_lines, fog, dict(view.marks), dict(view.exits),
                   view.effects.elements, dict(preview.views), view.spells.items, view.props.state)

    def save(self, path):
        try:
            relative = os.path.relpath(self.png, path.parent)
        except ValueError:  # Windows drive letters differ.
            relative = None
        metadata = {
            "format": "FogOfWar", "version": 1,
            "png": str(self.png), "relative_png": relative,
            "size": self.size.toTuple(),
            "grid": {"step": self.grid.step, "x": self.grid.x, "y": self.grid.y,
                     "area": self.grid.area.getRect(), "lines": self.lines},
            "cells": self.cells,
            "host": [self.host.steps, self.host.x, self.host.y],
            "players": [self.players.steps, self.players.x, self.players.y],
            "player_screen": self.screen.toTuple(),
        }
        if self.marks:
            metadata["marks"] = [[col, row, kind] for (col, row), kind in sorted(self.marks.items())]
        if self.exits:
            metadata["exits"] = [[col, row, side, kind]
                                 for (col, row, side), kind in sorted(self.exits.items())]
        if self.players.rotation:
            metadata["player_rotation"] = self.players.rotation
        if self.views:
            metadata["views"] = {name: [v.steps, v.x, v.y, v.rotation]
                                 for name, v in self.views.items()}
        if self.effects:
            # The array has always been in paint order (back to front).
            metadata["effects"] = [
                [e.kind, e.x, e.y, e.x2, e.y2, e.visible] + ([e.school] if e.kind == "runes" else [])
                for e in self.effects
            ]
        if self.spells:
            metadata["spells"] = [s.fields() for s in self.spells]
        assets = self.props.assets
        if assets or self.props.pieces:
            check_budget(assets)
            for piece in self.props.pieces:
                _check_piece(piece, len(assets), self.size)
            metadata["version"] = 2
            metadata["props"] = {
                "mask_bytes": len(self.fog),
                "assets": [[a.name, len(a.data), a.checksum] for a in assets],
                "pieces": [[p.asset, p.x, p.y, p.size, p.angle] for p in self.props.pieces],
            }
        header = (json.dumps(metadata, ensure_ascii=False, allow_nan=False) + "\n").encode()
        if len(header) > HEADER_LIMIT:
            raise ValueError("Слишком большой объём данных сессии")
        # A failed write must never truncate the last successful save.
        output = QSaveFile(str(path))
        if not output.open(QIODevice.WriteOnly):
            raise OSError(output.errorString())
        for data in (header, self.fog, *(a.data for a in assets)):
            if output.write(data) != len(data):
                output.cancelWriting()
                raise OSError(output.errorString())
        if not output.commit():
            raise OSError(output.errorString())

    @classmethod
    def read(cls, path):
        with path.open("rb") as stream:
            line = stream.readline(HEADER_LIMIT)
            if not line.endswith(b"\n"):
                raise ValueError("Invalid header")
            data = json.loads(line.decode())
            if (data["format"] != "FogOfWar" or type(data["version"]) is not int
                    or data["version"] not in (1, 2)):
                raise ValueError("Unknown format")
            size = _size(data["size"])
            width, height = size.toTuple()
            grid = data["grid"]
            x, y, w, h = grid["area"]
            area = QRect(_number(x, 0, width - 1, integer=True),
                         _number(y, 0, height - 1, integer=True),
                         _number(w, 1, width - x, integer=True),
                         _number(h, 1, height - y, integer=True))
            parsed_grid = Grid(area, _number(grid["step"], 1, max(width, height)),
                               _number(grid["x"], -width, width, integer=True),
                               _number(grid["y"], -height, height, integer=True))
            if type(data["cells"]) is not bool or type(grid["lines"]) is not bool:
                raise ValueError("Invalid grid flags")
            png = Path(data["png"])
            if data["relative_png"]:
                nearby = Path(os.path.abspath(path.parent / data["relative_png"]))
                if nearby.is_file():
                    png = nearby
            fog, props = _read_payload(stream, data, size)
            return cls(png, size, parsed_grid, ViewState.parse(data["host"], size),
                       ViewState.parse(data["players"], size, data.get("player_rotation", 0)),
                       _size(data["player_screen"]),
                       data["cells"], grid["lines"], fog,
                       _read_marks(data.get("marks", []), width, height),
                       _read_exits(data.get("exits", []), width, height),
                       _read_effects(data.get("effects", []), width, height),
                       _read_views(data.get("views", {}), size),
                       _read_spells(data.get("spells", []), size), props)

    def mask_for(self, image):
        # Check the real PNG before allocating memory based on the session file.
        if image.isNull() or image.size() != self.size:
            raise ValueError("Wrong map size")
        width, height = self.size.toTuple()
        decoder = zlib.decompressobj()
        try:
            raw = decoder.decompress(self.fog, width * height + 1)
        except zlib.error as exc:
            raise ValueError("Invalid mask") from exc
        if not decoder.eof or decoder.unused_data or len(raw) != width * height:
            raise ValueError("Incomplete mask")
        mask = QImage(raw, width, height, width, QImage.Format_Alpha8).copy()
        if mask.isNull():
            raise MemoryError
        return mask
