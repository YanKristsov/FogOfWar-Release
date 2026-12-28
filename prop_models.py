"""An image is kept once per library. Each placed copy only stores its transform."""

import zlib
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage, QImageReader


MAX_SIZE = 100_000  # Long side of a placed copy, in map coordinates.
MAX_ASSET_BYTES = 32 * 1024**2
MAX_ASSET_PIXELS = 4096**2
MAX_ASSETS = 512
MAX_TOTAL_BYTES = 128 * 1024**2
MAX_TOTAL_PIXELS = 8192**2


@dataclass(frozen=True)
class Asset:
    name: str
    data: bytes = field(repr=False)
    image: QImage = field(compare=False, repr=False)

    @cached_property
    def checksum(self):
        # Reuse when autosaving after a move. This covers the entire original
        # file, including WebP and PNG metadata outside the pixel stream.
        return zlib.crc32(self.data)

    @classmethod
    def from_path(cls, path: Path):
        path = Path(path)
        if not path.is_file():
            raise ValueError("Файл предмета недоступен.")
        with path.open("rb") as stream:
            data = stream.read(MAX_ASSET_BYTES + 1)
        return cls.from_bytes(path.name, data)

    @classmethod
    def from_bytes(cls, name, data):
        # An embedded name is only a label. Never resolve it as a local path.
        if (not isinstance(name, str) or not name.isprintable() or not name
                or any(c in name for c in "/\\:")):
            raise ValueError("Некорректное имя предмета.")
        if len(data) > MAX_ASSET_BYTES:
            raise ValueError("Файл предмета превышает 32 МБ.")
        extension = Path(name).suffix.lower()
        if extension == ".png":
            complete = data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(
                b"\0\0\0\0IEND\xaeB\x60\x82")
        elif extension == ".webp":
            complete = (data.startswith(b"RIFF") and data[8:12] == b"WEBP"
                        and int.from_bytes(data[4:8], "little") + 8 == len(data))
        else:
            raise ValueError("Выберите изображение PNG или WebP.")
        if not complete:
            raise ValueError("Изображение повреждено или не соответствует расширению.")

        buffer = QBuffer()
        # Qt's WebP reader peeks 40 bytes even for a complete 38-byte file
        # (e.g. a small solid colour). Never append padding to the saved bytes.
        buffer.setData(data.ljust(40, b"\0"))
        buffer.open(QIODevice.ReadOnly)
        reader = QImageReader(buffer, extension[1:].encode("ascii"))
        reader.setAutoDetectImageFormat(False)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isEmpty():
            raise ValueError("Не удалось прочитать изображение предмета.")
        if size.width() * size.height() > MAX_ASSET_PIXELS:
            raise ValueError("Слишком много пикселей. Уменьшите изображение до 16 мегапикселей.")
        image = reader.read().convertToFormat(QImage.Format_ARGB32)
        if image.isNull() or image.width() * image.height() != size.width() * size.height():
            raise ValueError("Не удалось прочитать изображение предмета.")
        return cls(name, data, image)


def check_budget(assets):
    """Limit both compressed bytes and decoded memory, even for very sparse PNGs."""
    if len(assets) > MAX_ASSETS:
        raise ValueError("В одной сессии можно загрузить до 512 разных картинок предметов.")
    if sum(len(asset.data) for asset in assets) > MAX_TOTAL_BYTES:
        raise ValueError("Общий размер файлов предметов превышает 128 МБ.")
    if sum(asset.image.width() * asset.image.height() for asset in assets) > MAX_TOTAL_PIXELS:
        raise ValueError("Изображения предметов занимают слишком много памяти. Уменьшите их разрешение.")


@dataclass(frozen=True)
class Piece:
    asset: int
    x: float
    y: float
    size: float
    angle: float = 0.0


@dataclass(frozen=True)
class Props:
    assets: tuple = ()
    pieces: tuple = ()
