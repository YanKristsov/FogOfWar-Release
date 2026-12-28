"""Shared vector drawing primitives for the hand-painted effect collection."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen


# Items and areas use a 100 × 100 artboard. Strokes, gradients and shadows
# scale with the artwork, not with the desktop DPI or the cursor.
def _paint(p, path, fill, edge=None, width=1):
    p.setBrush(QColor(fill) if isinstance(fill, str) else fill or Qt.NoBrush)
    p.setPen(QPen(QColor(edge), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
             if edge else Qt.NoPen)
    p.drawPath(path)


def _shape(p, fill, *points, edge=None, width=1):
    """Each segment is a corner or two control points and a cubic endpoint."""
    path = QPainterPath(QPointF(*points[0]))
    for coords in points[1:]:
        if len(coords) == 2:
            path.lineTo(*coords)
        else:
            path.cubicTo(*coords)
    if fill:
        path.closeSubpath()
    _paint(p, path, fill, edge, width)


def _stroke(p, color, width, *points):
    _shape(p, None, *points, edge=color, width=width)


def _oval(p, fill, x, y, rx, ry, edge=None, width=1):
    path = QPainterPath()
    path.addEllipse(QPointF(x, y), rx, ry)
    _paint(p, path, fill, edge, width)


def _gradient(gradient, *colors):
    for i, color in enumerate(colors):
        gradient.setColorAt(i / (len(colors) - 1), QColor(color))
    return gradient
