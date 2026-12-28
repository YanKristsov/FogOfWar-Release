"""Generate the welcome PNG and the Windows ICO from one unmodified SVG."""

from pathlib import Path
from struct import pack

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage
from resvg_py import svg_to_bytes


ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def build_seal(folder):
    source = ROOT / "FogOfWar-seal.svg"
    # The waves extend beyond a circular clipPath. QtSvg ignores that clip.
    rendered = svg_to_bytes(svg_string=source.read_text(encoding="utf-8"),
                            width=512, height=512, skip_system_fonts=True)
    master = QImage.fromData(rendered, "PNG")
    if master.isNull() or master.width() != 512 or master.height() != 512:
        raise ValueError(f"Cannot render {source.name}")
    png = folder / source.with_suffix(".png").name
    ico = folder / source.with_suffix(".ico").name
    png.write_bytes(rendered)

    # Each ICO entry is an independent 32-bit PNG. Zero denotes 256 pixels.
    directory = bytearray(pack("<HHH", 0, 1, len(SIZES)))
    images = bytearray()
    start = 6 + 16 * len(SIZES)
    for size in SIZES:
        frame = master.scaledToWidth(size, Qt.SmoothTransformation)
        buf = QBuffer()
        if not buf.open(QIODevice.WriteOnly) or not frame.save(buf, "PNG"):
            raise OSError(f"Cannot encode icon at {size}px")
        payload = bytes(buf.data())
        side = 0 if size == 256 else size
        directory.extend(pack("<BBBBHHII", side, side, 0, 0, 1, 32,
                              len(payload), start + len(images)))
        images.extend(payload)
    ico.write_bytes(directory + images)
    return png, ico


if __name__ == "__main__":
    build_seal(ROOT)
