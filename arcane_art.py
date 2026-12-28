"""Overhead spell art, drawn on transparent 100 × 100 tiles without fonts."""

from functools import lru_cache
from math import cos, radians, sin

from PySide6.QtCore import QPointF
from PySide6.QtGui import QLinearGradient, QPainterPath, QRadialGradient, QTransform

from art_tools import _gradient, _oval, _paint, _shape, _stroke


# Each palette pairs a saturated edge with a luminous core. The first colour
# also defines the dark keyline that keeps the mark legible on a light map.
_COLORS = {
    "evocation":     ("#042724", "#00ab69", "#22ff94", "#d9ffdc"),
    "enchantment":   ("#480f40", "#ed208c", "#ff68ca", "#ffe4fa"),
    "transmutation": ("#213808", "#73c414", "#bdff2b", "#f7ffc5"),
    "conjuration":   ("#250c58", "#8528f6", "#c476ff", "#f1dfff"),
    "divination":    ("#4e240e", "#eb8c15", "#ffc637", "#fff4b1"),
    "illusion":      ("#091752", "#135aff", "#44adff", "#dcf9ff"),
    "necromancy":    ("#420f21", "#df2310", "#ff5226", "#ffdc8a"),
    "abjuration":    ("#042d46", "#00bfc6", "#29ffea", "#dffff3"),
}

# Each character is a set of pen strokes through a three-by-three lattice:
# 123 across the top, 456 in the middle, 789 across the baseline. A space
# lifts the pen. The alphabets repeat in sectors separated by bright studs.
_SCRIPTS = {
    "evocation":     ("314658", "2538 15", "347596", "31579", "1548 269"),
    "enchantment":   ("42564 58", "15789 35", "245632", "14563 58", "4862 15"),
    "transmutation": ("1971 25", "42684", "47269 58", "1364 28", "24792"),
    "conjuration":   ("31796 45", "31469", "71935", "13479 56", "7856314"),
    "divination":    ("48624 58", "153 28 79", "42684 28", "2853 46", "1397 25"),
    "illusion":      ("3248 56", "745639", "145698", "21486", "312596"),
    "necromancy":    ("4286 15", "178 356", "158 359", "2486 59", "147 2538"),
    "abjuration":    ("14269 58", "1368471", "74269", "14863 46", "24862 79"),
}


def _alpha(color, value):
    return f"#{value:02x}" + color[1:]


def _glow(p, x, y, radius, color, strength=195):
    _oval(p, _gradient(QRadialGradient(x, y, radius), _alpha(color, strength),
                       _alpha(color, strength // 2), _alpha(color, 0)),
          x, y, radius, radius)


def _spark(p, x, y, r, color, stretch=1.4):
    h = r * stretch
    _shape(p, color, (x, y-h), (x+.23*r, y-.21*h), (x+r, y),
           (x+.23*r, y+.21*h), (x, y+h), (x-.23*r, y+.21*h),
           (x-r, y), (x-.23*r, y-.21*h))


def _polygon(n, radius, start=-90):
    return tuple((radius*cos(radians(start + i*360/n)), radius*sin(radians(start + i*360/n)))
                 for i in range(n))


def _circuit(p, points, edge, core, width=1.6):
    _stroke(p, edge, width + 1.7, *points, points[0])
    _stroke(p, core, width, *points, points[0])


def _jewel(p, x, y, r, fill, shine, edge):
    _shape(p, fill, (x-r, y), (x, y-1.42*r), (x+r, y), (x, y+1.42*r),
           edge=edge, width=r*.17)
    _shape(p, shine, (x-r*.82, y), (x, y-1.2*r), (x+.23*r, y+.28*r))


@lru_cache(maxsize=8)
def _inscription(school):
    """Batch all glyphs into one reusable path, independent of the zoom."""
    writing = QPainterPath()
    alphabet = _SCRIPTS[school]
    for index in range(24):
        if index % 6 == 0:
            continue
        glyph = alphabet[index % 6 - 1]
        pen = QTransform().rotate(index * 15).translate(0, -38.8)
        for stroke in glyph.split():
            for i, point in enumerate(stroke):
                row, col = divmod(int(point) - 1, 3)
                xy = pen.map(QPointF(2.35*(col-1), 2.85*(row-1)))
                if i:
                    writing.lineTo(xy)
                else:
                    writing.moveTo(xy)
    return writing


def _evocation(p, ink, flame, rim, shine):
    # Six branching jets behind a forked lightning bolt.
    for _ in range(6):
        _shape(p, flame, (0, -32), (6, -17), (11, -16), (1, -8), (-7, -21), (-3, -20))
        _shape(p, rim, (0, -31), (2, -17), (-3, -21))
        p.rotate(60)
    _shape(p, rim, (-2, -23), (17, -23), (5, -5), (17, -5), (-10, 28),
           (-5, 6), (-18, 6), edge=ink, width=3)
    _shape(p, shine, (0, -21), (11, -21), (-1, -2), (10, -2), (-6, 18),
           (0, 3), (-13, 3))


def _enchantment(p, ink, flame, rim, shine):
    # A rose window surrounding a heart.
    for _ in range(8):
        _shape(p, _alpha(flame, 150), (0, -32), (-9, -24, -10, -17, 0, -10),
               (10, -17, 9, -24, 0, -32), edge=rim, width=1.35)
        p.rotate(45)
    _shape(p, _gradient(QLinearGradient(0, -17, 0, 20), rim, flame, ink),
           (0, 21), (-5, 13, -23, 5, -20, -9), (-18, -20, -5, -20, 0, -11),
           (6, -21, 19, -19, 20, -9), (23, 5, 6, 13, 0, 21), edge=ink, width=5.5)
    _stroke(p, shine, 2.6, (0, 21), (-5, 13, -23, 5, -20, -9),
            (-18, -20, -5, -20, 0, -11), (6, -21, 19, -19, 20, -9), (23, 5, 6, 13, 0, 21))
    _stroke(p, "#fffafa", 3, (-15, -6), (-15, -10, -12, -13, -9, -12))
    _spark(p, 7, 0, 4, shine)


def _transmutation(p, ink, flame, rim, shine):
    # Three broad arrows exchanging places around a changing crystal.
    _circuit(p, _polygon(3, 32), ink, rim)
    for _ in range(3):
        _shape(p, rim, (-24, -4), (-25, -19, -10, -30, 3, -26), (3, -31),
               (16, -21), (2, -14), (3, -19), (-9, -21, -19, -15, -24, -4),
               edge=ink, width=1.8)
        _stroke(p, shine, 1.6, (-18, -16), (-14, -23, -5, -26, 4, -24))
        p.rotate(120)
    _jewel(p, 0, 0, 11, flame, shine, ink)
    _shape(p, rim, (0, 3), (9, .5), (0, 13))


def _conjuration(p, ink, flame, rim, shine):
    # Offset portal frames folding into a luminous aperture.
    for radius, angle in ((32, 0), (26, 45), (20, 90)):
        _circuit(p, _polygon(4, radius, angle), ink, rim, 2)
    _oval(p, ink, 0, 0, 14, 14, flame, 3)
    for _ in range(3):
        _shape(p, rim, (-14, -16), (-2, -20, 15, -13, 10, 0),
               (8, -9, 0, -13, -14, -16))
        p.rotate(120)
    _glow(p, 0, 0, 13, flame, 240)
    _spark(p, 0, 0, 10, shine, 1.3)


def _divination(p, ink, flame, rim, shine):
    for _ in range(12):
        _shape(p, rim, (0, -32), (3, -20), (-3, -20))
        p.rotate(30)
    _shape(p, ink, (-30, 0), (-11, -24, 11, -24, 30, 0),
           (11, 24, -11, 24, -30, 0), edge=rim, width=1.8)
    _shape(p, shine, (-25, 0), (-9, -18, 11, -18, 25, 0), (9, 17, -9, 17, -25, 0))
    _oval(p, flame, 0, 0, 11, 11, ink, 1.5)
    _oval(p, ink, 0, 0, 6, 9)
    _spark(p, 5, -5, 4, "#ffffff")


def _illusion(p, ink, flame, rim, shine):
    # Mirrored crescents at different depths.
    _oval(p, None, 0, 0, 29, 22, flame, 2)
    _shape(p, flame, (-3, -29), (29, -23, 35, 18, 0, 25),
           (17, 14, 20, -13, -3, -29), edge=rim, width=1.7)
    _shape(p, rim, (-1, -24), (-35, -20, -38, 21, 4, 29),
           (-15, 17, -20, -10, -1, -24), edge=ink, width=2)
    _stroke(p, shine, 2, (-4, -23), (-27, -17, -33, 14, -2, 26))
    _spark(p, -1, 3, 11, shine, 1.35)
    _spark(p, 7, -12, 4.5, rim)


def _necromancy(p, ink, flame, rim, shine):
    # Crossed blades, upward licks of fire and a stylised death mask.
    for x in (-1, 1):
        p.save()
        p.scale(x, 1)
        _shape(p, flame, (-16, 11), (19, -24), (25, -25), (23, -18),
               (-14, 16), (-22, 23), edge=rim, width=1)
        _shape(p, rim, (0, -12), (16, -22), (11, -28), (24, -21, 24, 0, 14, 7))
        p.restore()
    _shape(p, _gradient(QLinearGradient(0, -21, 0, 22), shine, rim, flame),
           (-10, 20), (-11, 12), (-17, 10), (-18, -4),
           (-19, -25, 19, -25, 18, -4), (17, 10), (11, 12), (10, 20),
           edge=ink, width=2.8)
    for s in (-1, 1):
        _shape(p, ink, (s*14, -5), (s*1.6, 0), (s*4, 11, s*15, 9, s*14, -5))
        _stroke(p, ink, 2, (s*3, 14), (s*3, 20))
    _shape(p, ink, (0, 5), (3, 11), (-3, 11))


def _abjuration(p, ink, flame, rim, shine):
    _circuit(p, _polygon(6, 31), ink, rim, 2)
    for _ in range(6):
        _shape(p, rim, (-7, -21), (0, -28), (7, -21), (0, -24))
        p.rotate(60)
    _shape(p, _gradient(QLinearGradient(0, -19, 0, 25), ink, flame, ink),
           (-19, -12), (0, -20), (19, -12), (19, 7, 13, 16, 0, 24),
           (-13, 16, -19, 7, -19, -12), edge=shine, width=2.6)
    _shape(p, rim, (0, -15), (0, 18), (-10, 11, -15, 4, -15, -9))
    _shape(p, ink, (0, -11), (8, 0), (0, 11), (-8, 0))
    _spark(p, 0, 0, 5.5, shine)


_SEALS = {
    "evocation": _evocation, "enchantment": _enchantment,
    "transmutation": _transmutation, "conjuration": _conjuration,
    "divination": _divination, "illusion": _illusion,
    "necromancy": _necromancy, "abjuration": _abjuration,
}


def runes(p, school):
    ink, flame, rim, shine = _COLORS[school]
    p.save()
    p.translate(50, 50)
    _oval(p, _gradient(QRadialGradient(0, 0, 50), _alpha(ink, 216), _alpha(ink, 150),
                       _alpha(ink, 196), _alpha(flame, 0)), 0, 0, 50, 50)
    _oval(p, None, 0, 0, 44, 44, _alpha(flame, 90), 10)
    _oval(p, None, 0, 0, 38.8, 38.8, _alpha(ink, 222), 12)
    for r in (33, 44):
        _oval(p, None, 0, 0, r, r, flame, 3.6)
        _oval(p, None, 0, 0, r, r, rim, 2.2)
        _oval(p, None, 0, 0, r+.4, r+.4, shine, .7)
    writing = _inscription(school)
    _paint(p, writing, None, flame, 2.4)
    _paint(p, writing, None, shine, 1.25)
    for _ in range(4):
        _glow(p, 0, -40, 10, rim)
        _jewel(p, 0, -40, 5.8, flame, shine, ink)
        _spark(p, 0, -40, 2.6, "#ffffff")
        _spark(p, 32.5, -32.5, 2.5, shine)
        _oval(p, rim, 26, -39, 1.2, 1.2)
        p.rotate(90)
    _glow(p, 0, 0, 32, flame, 158)
    _SEALS[school](p, ink, flame, rim, shine)
    p.restore()


def ritual(p):
    """Blood-gold pentacle with five inset firestones."""
    p.save()
    p.translate(50, 50)
    _oval(p, _gradient(QRadialGradient(0, 0, 50), "#d64b0e47", "#a84d072e", "#b1710722",
                       "#00ff440c"), 0, 0, 50, 50)
    for r, width in ((42, 2.1), (35, 1.3), (16, 1)):
        _oval(p, None, 0, 0, r, r, "#d0b31337", width+4)
        _oval(p, None, 0, 0, r, r, "#ff9f3f", width)
    vertices = _polygon(5, 40)
    _circuit(p, [vertices[i] for i in (0, 2, 4, 1, 3)], "#bc123a", "#ffe69d", 2)
    for _ in range(5):
        _glow(p, 0, -39, 11, "#ff4e19")
        _jewel(p, 0, -39, 6.7, "#b81b46", "#ffed9c", "#ff9238")
        p.rotate(36)
        _shape(p, "#ff593a", (-9, -37), (0, -47), (9, -37), (0, -41))
        _spark(p, 0, -31, 3.5, "#ffeba8")
        p.rotate(36)
    _glow(p, 0, 0, 23, "#ff3b18")
    _jewel(p, 0, 0, 9, "#ec145e", "#fffac1", "#79143d")
    _spark(p, 2, -3, 4, "#ffffff")
    p.restore()


def mental(p):
    """A psychic eye cast out of curling magenta fire."""
    p.save()
    p.translate(50, 50)
    _glow(p, 0, 0, 50, "#cb27ff", 240)
    _shape(p, _gradient(QLinearGradient(0, -40, 0, 36), "#9329de", "#4b0d98", "#391345"),
           (-25, 30), (-40, 20, -44, -2, -26, -25), (-29, -17, -26, -12, -23, -11),
           (-17, -31, -1, -24, 4, -47), (15, -31, 5, -24, 18, -15),
           (23, -25, 18, -31, 18, -31), (39, -18, 27, -6, 40, 2), (36, 1),
           (42, 18, 30, 34, 18, 36), (22, 30), (17, 43, -13, 44, -25, 30))
    _shape(p, "#ef40fc", (-34, -9), (-33, 5, -22, -9, -15, -16),
           (-9, -21, 2, -28, 4, -36), (6, -25, -9, -20, -3, -17),
           (4, -14, 6, -23, 8, -24), (10, -11, 23, -5, 25, -17),
           (26, -12, 31, -4, 29, 1), (-33, 10))
    _shape(p, "#ff6ccf", (-31, 11), (-20, 33, -10, 25, -7, 36),
           (-1, 21, 9, 23, 10, 33), (17, 24), (13, 32, 22, 31, 31, 12))
    _shape(p, "#3b1059", (-37, 3), (-15, -21, 12, -27, 38, 0),
           (24, 24, -13, 34, -37, 3))
    _shape(p, "#ffeaff", (-32, 3), (-8, -20, 11, -18, 33, 0), (12, 19, -10, 26, -32, 3))
    _oval(p, _gradient(QLinearGradient(0, -12, 0, 17), "#6712ca", "#e441ff", "#ff8fc2"),
          0, 2, 15, 15, "#3d135c", 2)
    _oval(p, "#31103c", 0, 2, 6, 13)
    _spark(p, 6, -4, 5.2, "#ffffff")
    _shape(p, "#ed67ff", (-38, 3), (-52, 1, -43, -11, -26, -28),
           (-47, -14, -51, 0, -43, 6))
    _shape(p, "#cf26ff", (32, 4), (50, -3, 43, -14, 32, -25),
           (50, -12, 55, 1, 28, 12))
    _stroke(p, "#ffefff", 1.8, (-38, 5), (-46, 11, -15, 26, 19, 16))
    _spark(p, -26, -28, 5, "#ffb8ec")
    _spark(p, 32, 26, 4, "#ffc5ff")
    _oval(p, "#ff7bef", 16, -36, 2, 3)
    _oval(p, "#ea40ff", -36, 26, 2.4, 2)
    p.restore()


def healing(p):
    """A warm white cross carried by two verdant streams of magic."""
    p.save()
    p.translate(50, 50)
    _glow(p, 0, 0, 50, "#14ffa0", 243)
    for _ in range(2):
        _shape(p, _gradient(QLinearGradient(-42, 0, 39, 3), "#148c86", "#00e497", "#ccff60"),
               (-39, 10), (-45, -12, -26, -42, 0, -37),
               (-8, -34), (11, -35, 23, -28, 33, -15),
               (11, -28, -8, -22, -10, -24), (-14, -21),
               (-22, -21, -32, -8, -39, 10), edge="#116060", width=1.1)
        _shape(p, "#9dff64", (-35, 9), (-41, -11, -27, -28, -9, -31),
               (-24, -22, -28, -20, -25, -17), (-24, -14, -34, -4, -35, 9))
        _shape(p, "#12bd80", (-12, 21), (-32, 23, -39, 13, -45, 5),
               (-34, 8, -22, 1, -12, 21), edge="#22634a", width=1.5)
        _shape(p, "#d4ff79", (-13, 21), (-31, 14), (-26, 19, -19, 21, -13, 21))
        _stroke(p, "#e5ffbd", 1.5, (-18, -30), (-5, -34, 8, -32, 14, -29))
        p.rotate(180)
    _glow(p, 0, 0, 30, "#edff7a", 220)
    cross = ((-7, -24), (7, -24), (7, -7), (24, -7), (24, 7), (7, 7),
             (7, 24), (-7, 24), (-7, 7), (-24, 7), (-24, -7), (-7, -7))
    _shape(p, "#ffffff", *cross, edge="#057657", width=6)
    _shape(p, "#fffff2", *cross, edge="#9aff71", width=2.8)
    _spark(p, -26, -25, 6, "#ffffcf")
    _spark(p, 27, 24, 7, "#ecff96")
    _spark(p, 38, 12, 3.5, "#fffad8")
    _spark(p, -6, 43, 4.5, "#25e593")
    _oval(p, "#89ff80", 10, -41, 2, 2)
    _oval(p, "#fffbd7", -41, -13, 2, 2)
    p.restore()


def darkness(p):
    """A cold black vortex. The broad blade silhouettes read on a dark floor."""
    p.save()
    p.translate(50, 50)
    _glow(p, 0, 0, 50, "#7d43ef")
    _oval(p, "#ea0c071f", 0, 0, 35, 35)
    for _ in range(5):
        _shape(p, "#160e33", (-35, 11), (-43, -17, -16, -28, -17, -44),
               (-9, -37, -20, -30, -5, -32), (14, -34, 21, -18, 27, -11),
               (-4, -24, -9, -12, -35, 11), edge="#392561", width=1)
        _shape(p, "#4f2992", (-37, 3), (-35, -16, -20, -26, -19, -32),
               (-24, -18, -6, -32, 1, -14), (-21, -21, -28, -11, -37, 3))
        _shape(p, "#9672ff", (-37, -4), (-24, -20, -18, -22, -5, -19),
               (-26, -28, -36, -10, -37, -4))
        _shape(p, "#160b39", (-25, -40), (-29, -32, -34, -25, -40, -23),
               (-36, -30, -30, -33, -25, -40))
        _spark(p, 0, -42, 2.5, "#be94ff")
        p.rotate(72)
    _oval(p, _gradient(QRadialGradient(0, 0, 28), "#030111", "#050314", "#14092d", "#321057"),
          0, 0, 27, 27)
    for _ in range(3):
        _shape(p, "#8168ff", (-26, 5), (-30, -9, -15, -22, 0, -22),
               (-13, -20, -18, -13, -26, 5))
        _stroke(p, "#b2cbff", 1.1, (-22, -9), (-19, -16, -8, -20, -4, -20))
        p.rotate(120)
    _oval(p, "#040112", 0, 0, 16, 16)
    _spark(p, -13, 8, 2.6, "#b49aff")
    _oval(p, "#9265fe", 8, -10, 1.3, 1.3)
    p.restore()


def light(p):
    """An incandescent sunburst with two long, asymmetrical sweeps."""
    p.save()
    p.translate(50, 50)
    _glow(p, 0, 0, 50, "#ff951c", 248)
    p.rotate(9)
    for _ in range(8):
        _shape(p, "#f47919", (0, -44), (-8, -12), (-3, -15), (9, -14),
               (3, -22), edge="#cb531b", width=1.2)
        _shape(p, "#ffca22", (0, -41), (-5, -13), (6, -14))
        _shape(p, "#fff974", (0, -38), (-1, -11), (4, -13))
        p.rotate(45)
    _oval(p, _gradient(QRadialGradient(0, 0, 24), "#ffffff", "#fffbab", "#ffce1f", "#ff8821"),
          0, 0, 24, 24, "#fff38a", 1.8)
    _glow(p, 0, 0, 37, "#fff762", 253)
    for _ in range(2):
        _shape(p, "#ffed56", (-43, -7), (-39, 10, -24, 27, 3, 21),
               (-3, 25), (14, 25, 21, 17, 28, 10), (28, 20, 13, 30, 2, 32),
               (-27, 37, -40, 19, -43, -7), edge="#ff9726", width=1.2)
        _stroke(p, "#fffcc5", 1.9, (-39, 9), (-32, 26, -10, 35, 8, 28))
        _spark(p, -40, 22, 3.6, "#ffe454")
        _oval(p, "#ffd220", 17, 39, 2, 2.5)
        p.rotate(180)
    p.rotate(-9)
    _spark(p, 0, 0, 31, "#ffffff", 1.27)
    _oval(p, "#fffef8", 0, 0, 11, 11)
    _spark(p, 28, -28, 5, "#fffce6")
    p.restore()
