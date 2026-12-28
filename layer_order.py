"""Map-space coverage and ordering shared by the three host layer pickers."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter


def reordered(elements, source, target, indices=None):
    """Only permute the slots listed in the picker. Other cells keep their slots."""
    slots = range(len(elements)) if indices is None else indices
    if source == target or source not in slots or target not in slots:
        return elements
    subset = [elements[i] for i in slots]
    subset.insert(slots.index(target), subset.pop(slots.index(source)))
    result = list(elements)
    for i, element in zip(slots, subset):
        result[i] = element
    return tuple(result)


def painted_in(cell, bounds, draw):
    """Check artwork, including transparent edges, in the original PNG pixels.

    Only rasterize the intersection. Bound the scratch image even if a single
    grid cell fills the whole map. This mask is independent of the fog bitmap.
    """
    rect = cell.intersected(bounds).toAlignedRect()
    tile = 512
    for y in range(rect.top(), rect.bottom() + 1, tile):
        for x in range(rect.left(), rect.right() + 1, tile):
            image = QImage(min(tile, rect.right() - x + 1), min(tile, rect.bottom() - y + 1),
                           QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            with QPainter(image) as painter:
                painter.translate(-x, -y)
                draw(painter)
            if any(image.constBits().cast("I")):
                return True
    return False
