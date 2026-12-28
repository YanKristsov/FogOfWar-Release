"""Hand-drawn elemental silhouettes on a transparent 100-unit square.

Line brushes follow the local X axis. All details are stable when panning,
zooming, or publishing an effect through the player's alpha mask.
"""

from contextlib import contextmanager
from random import Random

from PySide6.QtGui import QLinearGradient, QRadialGradient

from art_tools import _gradient, _oval, _shape, _stroke


def _glow(p, x, y, radius, hue):
    tint = _gradient(QRadialGradient(x, y, radius), "#ea" + hue, "#78" + hue, "#00" + hue)
    _oval(p, tint, x, y, radius, radius)


def _glint(p, x, y, r, color="#ffffff"):
    _shape(p, color, (x, y-r), (x+.18*r, y-.18*r), (x+.8*r, y),
           (x+.18*r, y+.18*r), (x, y+r), (x-.18*r, y+.18*r),
           (x-.8*r, y), (x-.18*r, y-.18*r))


def fire(p):
    # A spiral of torn tongues with a near-white heart and orbiting embers.
    _glow(p, 50, 50, 50, "ff5310")
    ember = _gradient(QLinearGradient(36, 90, 65, 8), "#bd2339", "#ff4814", "#ff9134")
    _shape(p, ember, (71, 5), (57, 14, 58, 28, 63, 31),
           (64, 24, 70, 21, 73, 21), (65, 32, 82, 41, 79, 52),
           (85, 49, 88, 42, 87, 36), (100, 54, 80, 68, 80, 76),
           (79, 74, 79, 72, 78, 71), (68, 93, 36, 96, 20, 84),
           (28, 86, 33, 85, 36, 83), (14, 77, 7, 61, 11, 42),
           (13, 54, 21, 54, 24, 59), (18, 46, 26, 29, 42, 20),
           (34, 29, 34, 34, 36, 37), (46, 12, 59, 9, 71, 5),
           edge="#b5952b22", width=1.5)
    _shape(p, "#ff8108", (65, 13), (47, 21, 67, 45, 68, 50),
           (71, 44, 71, 41, 70, 37), (79, 47, 72, 60, 68, 63),
           (79, 58, 83, 55, 86, 49), (83, 72, 59, 85, 44, 85),
           (52, 83, 53, 80, 53, 80), (26, 83, 18, 64, 19, 61),
           (22, 65, 27, 67, 32, 67), (21, 54, 28, 40, 31, 38),
           (29, 44, 33, 47, 36, 48), (35, 38, 48, 20, 65, 13))
    _shape(p, "#ffe133", (51, 24), (45, 40, 63, 44, 59, 59),
           (65, 56, 67, 49, 66, 45), (73, 53, 63, 65, 67, 65),
           (69, 65, 72, 64, 75, 62), (68, 73, 56, 79, 42, 77),
           (35, 76, 29, 72, 27, 68), (33, 72, 39, 70, 39, 70),
           (27, 63, 30, 50, 30, 50), (31, 56, 37, 58, 39, 58),
           (39, 49, 34, 43, 51, 24))
    _glow(p, 50, 60, 30, "fff75a")
    _shape(p, "#fffde6", (49, 42), (50, 49, 60, 57, 53, 66),
           (57, 65, 60, 63, 61, 60), (60, 79, 37, 74, 37, 61),
           (39, 64, 41, 65, 45, 65), (40, 55, 51, 50, 49, 42))
    _shape(p, "#ff6627", (7, 50), (6, 32, 17, 26, 24, 22), (14, 25, 2, 36, 7, 50))
    _shape(p, "#ffa322", (45, 95), (77, 97, 88, 79, 93, 63),
           (92, 82, 66, 95, 53, 94), (55, 93), (45, 95))
    for x, y, w in ((17, 42, 3.8), (31, 18, 3), (46, 12, 2), (78, 27, 3), (89, 72, 2),
                    (9, 74, 1.8), (69, 87, 1.8), (91, 29, 1.8), (27, 29, 1.6)):
        _glow(p, x, y, 2.3*w, "ff550f")
        _shape(p, "#ff6228", (x+w, y-2*w), (x+w, y+3*w, x-3*w, y+w, x+w, y-2*w))
        _oval(p, "#fff680", x-.25*w, y+.28*w, .49*w, .63*w)
    _glint(p, 56, 57, 5)
    _glint(p, 40, 34, 2.8, "#fffbb3")


def _drop(p, x, y, r):
    _oval(p, "#30cef9", x, y, r, 1.18*r, "#245a9c", .3*r)
    _oval(p, "#ecffff", x-.18*r, y-.37*r, .54*r, .48*r)


def water(p):
    # A broken double crest around a deep, translucent blue pool.
    pool = _gradient(QRadialGradient(50, 51, 46), "#bc084a95", "#dc099ada", "#ed5aeaff")
    _shape(p, pool, (11, 42), (6, 34, 24, 18, 36, 21),
           (44, 8, 77, 11, 79, 29), (85, 33, 95, 40, 91, 48),
           (83, 62, 96, 77, 72, 79), (66, 87, 45, 96, 37, 86),
           (20, 88, 14, 72, 15, 69), (3, 64, 5, 50, 11, 42),
           edge="#d610437a", width=2.4)
    _shape(p, "#9d00539e", (14, 64), (23, 82, 71, 75, 78, 48),
           (76, 65, 72, 65, 65, 71), (73, 70, 78, 65, 82, 59),
           (73, 82, 20, 94, 14, 64))
    _shape(p, "#18cef4", (6, 58), (19, 61, 18, 23, 49, 16),
           (41, 21, 38, 24, 38, 27), (42, 21, 61, 18, 74, 32),
           (67, 29, 63, 29, 58, 31), (74, 30, 79, 44, 70, 57),
           (73, 46, 66, 40, 59, 41), (71, 49, 59, 63, 46, 61),
           (65, 53, 46, 44, 33, 59), (19, 75, 9, 67, 6, 58))
    _shape(p, "#9ff9ff", (11, 54), (12, 34, 24, 28, 24, 12),
           (29, 19, 28, 26, 27, 31), (34, 13, 46, 13, 52, 6),
           (50, 15, 43, 23, 40, 27), (50, 19, 58, 32, 71, 24),
           (68, 30, 63, 31, 60, 32), (65, 33, 69, 37, 69, 42),
           (62, 30, 51, 45, 41, 42), (47, 39, 46, 35, 42, 35),
           (31, 34, 26, 56, 9, 64), (17, 55, 16, 51, 19, 47),
           (15, 47, 14, 52, 11, 54))
    _shape(p, "#ffffff", (21, 46), (26, 31, 19, 41, 21, 32),
           (21, 36, 25, 33, 26, 28), (27, 31), (33, 25, 36, 24, 40, 22),
           (38, 26, 35, 30, 36, 31), (46, 24, 47, 30, 54, 29),
           (40, 36, 36, 25, 21, 46))
    _shape(p, "#a2f9ff", (23, 78), (44, 84, 78, 59, 79, 43),
           (82, 49, 82, 54, 81, 56), (89, 49, 87, 40, 95, 33),
           (86, 51, 99, 66, 74, 70), (75, 68, 78, 65, 77, 64),
           (66, 70, 55, 90, 23, 78))
    _shape(p, "#ffffff", (50, 77), (61, 74, 62, 63, 71, 64),
           (71, 60, 77, 59, 78, 53), (77, 63, 70, 70, 50, 77))
    _stroke(p, "#e1ffff", 2, (62, 39), (81, 33, 72, 59, 59, 60))
    for x, y, r in [(11, 29, 2.8), (34, 11, 2.2), (81, 18, 3.3), (88, 23, 1.6),
                    (68, 88, 2.7), (92, 71, 2.6), (10, 73, 2), (50, 49, 2.5), (40, 59, 1.6)]:
        _drop(p, x, y, r)
    _glint(p, 45, 42, 5)
    _glint(p, 76, 71, 4)


def mist(p):
    # Banks of semi-transparent vapour interleaved with silver ribbons.
    for x, y, r in ((38, 40, 36), (62, 37, 35), (70, 59, 28), (37, 62, 33),
                    (24, 53, 23), (49, 51, 45)):
        haze = _gradient(QRadialGradient(x, y, r), "#b3daeaff", "#967f92ad", "#00697999")
        _oval(p, haze, x, y, r, r)
    _shape(p, "#bc687b98", (32, 37), (36, 5, 65, 11, 69, 26),
           (86, 20, 96, 37, 86, 52), (99, 63, 80, 84, 68, 80),
           (56, 93, 38, 87, 37, 80), (17, 87, 4, 71, 13, 59),
           (5, 45, 11, 27, 32, 37))
    _shape(p, _gradient(QLinearGradient(36, 17, 53, 56), "#f6ffff", "#cee4fa", "#7396b7cd"),
           (9, 50), (5, 42, 19, 27, 30, 34), (32, 17, 50, 11, 61, 18),
           (65, 19, 68, 23, 69, 29), (81, 22, 94, 35, 86, 46),
           (83, 52, 68, 53, 64, 44), (50, 58, 39, 49, 35, 48),
           (28, 59, 9, 61, 9, 50))
    _shape(p, "#85d1f4ff", (3, 64), (17, 52, 23, 64, 40, 53),
           (55, 42, 68, 62, 87, 48), (80, 60, 89, 65, 94, 64),
           (83, 71, 72, 62, 65, 70), (60, 77, 44, 81, 37, 71),
           (30, 79, 14, 71, 13, 65), (11, 62, 5, 63, 3, 64))
    for band in (
        ((5, 44), (16, 30, 26, 47, 40, 37), (63, 21, 68, 47, 52, 42),
         (64, 44, 58, 30, 46, 39), (23, 56, 23, 35, 5, 44)),
        ((3, 63), (24, 66, 32, 44, 56, 54), (66, 57, 75, 46, 69, 42),
         (87, 52, 63, 63, 55, 60), (32, 52, 27, 73, 3, 63)),
        ((25, 68), (42, 75, 50, 70, 66, 61), (84, 50, 92, 65, 98, 56),
         (95, 69, 83, 56, 70, 66), (56, 77, 41, 82, 25, 68)),
        ((17, 79), (35, 73, 39, 92, 62, 76), (78, 65, 91, 77, 92, 69),
         (90, 80, 76, 70, 66, 79), (42, 98, 37, 79, 17, 79)),
    ):
        _shape(p, "#dceefbff", *band)
    _stroke(p, "#ebfaff", 1.6, (37, 30), (41, 15, 63, 14, 65, 28))
    _stroke(p, "#dfebfcff", 1.4, (57, 33), (75, 41, 81, 18, 93, 28))


def storm(p):
    # A cyclonic eye framed by three curving thunderheads.
    cloud = _gradient(QRadialGradient(50, 50, 48), "#ed100d33", "#ef30245a", "#9d7c70d7")
    _glow(p, 50, 50, 50, "7d52ff")
    for angle in (0, 120, 240):
        p.save()
        p.translate(50, 50)
        p.rotate(angle)
        p.translate(-50, -50)
        _shape(p, cloud, (27, 56), (5, 43, 21, 15, 37, 19),
               (45, 3, 70, 11, 72, 23), (85, 22, 97, 45, 91, 54),
               (96, 37, 56, 11, 49, 33), (61, 30, 67, 39, 62, 46),
               (53, 38, 46, 42, 43, 53), (35, 49, 35, 64, 27, 56))
        _shape(p, "#9a96f6", (17, 40), (15, 33, 20, 17, 37, 19),
               (46, 3, 69, 11, 69, 22), (63, 12, 48, 16, 46, 24),
               (36, 22, 27, 30, 28, 38), (26, 36, 26, 33, 26, 32),
               (21, 32, 18, 37, 17, 40))
        _shape(p, "#605ba9", (34, 30), (44, 14, 72, 19, 81, 38),
               (72, 28, 53, 28, 45, 35), (64, 32, 71, 46, 61, 55),
               (63, 40, 43, 52, 42, 43), (46, 30, 63, 24, 34, 30))
        _shape(p, "#9d75ed", (25, 46), (28, 54, 32, 61, 43, 64),
               (34, 57, 33, 50, 38, 43), (36, 61, 51, 65, 62, 62),
               (46, 72, 25, 64, 25, 46))
        _stroke(p, "#e0e0ff", 1.4, (27, 19), (37, 17, 46, 4, 58, 10))
        p.restore()
    _oval(p, "#312051", 50, 50, 13, 13)
    _glow(p, 50, 50, 13, "79eeff")
    # The lightning bends back on itself, reaching outside the cloud.
    points = ((75, 5), (35, 46), (47, 46), (22, 72), (39, 68),
              (21, 96), (63, 57), (49, 58), (77, 34), (58, 36))
    for color, w in (("#54ff77ea", 7), ("#9fffac3a", 4), ("#ffe349", 2.1)):
        _shape(p, "#fffcc9", *points, edge=color, width=w)
    _glint(p, 60, 36, 8)
    _glint(p, 39, 67, 6)
    for x, y in ((18, 31), (37, 11), (82, 68), (52, 82)):
        _glint(p, x, y, 3, "#fbecff")


def _bubble(p, x, y, radius, shadow, bright):
    surface = _gradient(QRadialGradient(x-.26*radius, y-.3*radius, 1.4*radius),
                        bright, shadow, bright)
    _oval(p, surface, x, y, radius, radius, bright, .13*radius)
    _oval(p, "#fffff7", x-.3*radius, y-.41*radius, .29*radius, .23*radius)


def poison(p):
    _glow(p, 50, 50, 50, "aa197e")
    gas = _gradient(QLinearGradient(36, 90, 72, 10), "#561369", "#a41dc5", "#ff52bb")
    _shape(p, gas, (28, 12), (57, 15, 41, 31, 72, 5),
           (60, 19, 84, 19, 82, 43), (87, 41, 90, 34, 88, 31),
           (98, 39, 93, 53, 89, 56), (100, 79, 74, 86, 64, 82),
           (74, 83, 74, 94, 59, 96), (66, 87, 55, 83, 45, 86),
           (30, 93, 18, 83, 19, 76), (8, 77, 2, 63, 8, 50),
           (8, 56, 12, 57, 13, 57), (8, 31, 34, 32, 28, 12),
           edge="#92260e44", width=2)
    _shape(p, "#e650e1", (11, 57), (24, 72, 17, 26, 34, 29),
           (27, 16, 49, 16, 52, 23), (75, 12, 83, 39, 74, 44),
           (86, 40, 88, 54, 80, 56), (101, 57, 82, 80, 68, 78),
           (73, 78, 89, 65, 75, 65), (59, 82, 29, 86, 27, 66),
           (14, 78, 9, 69, 11, 57))
    # A phosphorescent mask emerges from the billowing vapour.
    _glow(p, 51, 47, 35, "9edb64")
    bone = _gradient(QLinearGradient(44, 27, 53, 65), "#fcffce", "#c5ff76", "#6deb8c")
    _shape(p, bone, (27, 45), (24, 13, 78, 12, 75, 45),
           (74, 50, 69, 51, 70, 57), (71, 61, 69, 64, 63, 63),
           (61, 73), (56, 73), (55, 65), (53, 74), (48, 74),
           (46, 65), (45, 73), (40, 73), (39, 63),
           (28, 67, 33, 54, 31, 53), (28, 51, 27, 49, 27, 45),
           edge="#612563", width=1.6)
    _shape(p, "#471248", (33, 41), (36, 42, 42, 47, 48, 47), (47, 59, 30, 58, 33, 41))
    _shape(p, "#471248", (69, 41), (66, 42, 60, 47, 54, 47), (55, 59, 72, 58, 69, 41))
    _shape(p, "#471248", (51, 53), (55, 61), (51, 60), (47, 61))
    _stroke(p, "#ffffff", 2, (33, 35), (35, 29, 42, 26, 47, 26))
    for x, y, r in ((25, 16, 6), (11, 36, 3), (83, 23, 3), (81, 80, 5), (21, 86, 3.5)):
        _bubble(p, x, y, r, "#8b1ab7", "#ff99fa")
    _glint(p, 69, 31, 5)
    _glint(p, 14, 62, 3, "#e3ff7e")


def acid(p):
    _glow(p, 50, 50, 50, "aaef00")
    slime = _gradient(QRadialGradient(49, 53, 43), "#719900", "#8fd700", "#dcff05")
    _shape(p, slime, (21, 41), (19, 28, 34, 21, 41, 26),
           (48, 32, 63, 8, 76, 26), (82, 34, 65, 39, 83, 43),
           (94, 47, 100, 58, 87, 61), (80, 64, 94, 70, 86, 75),
           (80, 82, 73, 70, 65, 79), (60, 83, 65, 88, 52, 90),
           (36, 94, 31, 77, 19, 82), (11, 86, 5, 76, 15, 70),
           (23, 67, 12, 65, 8, 60), (0, 49, 25, 49, 21, 41),
           edge="#52702a", width=2.8)
    _shape(p, "#53b332", (19, 52), (26, 51, 23, 33, 40, 32),
           (49, 33, 66, 18, 71, 33), (73, 37, 62, 43, 82, 49),
           (90, 54, 84, 59, 76, 58), (61, 60, 75, 78, 60, 73),
           (50, 70, 47, 86, 34, 75), (26, 69, 35, 67, 26, 64),
           (18, 61, 6, 55, 19, 52))
    _shape(p, "#f6ff6e", (8, 56), (10, 64, 30, 62, 20, 74),
           (38, 65, 42, 96, 59, 77), (53, 85, 47, 90, 38, 84),
           (21, 72, 18, 84, 12, 77), (9, 72, 29, 72, 15, 63),
           (11, 61, 9, 60, 8, 56))
    _shape(p, "#affbfca0", (24, 45), (33, 35, 14, 25, 26, 12),
           (22, 23, 43, 33, 24, 45))
    _shape(p, "#e5f7ffa0", (65, 52), (72, 43, 59, 37, 77, 30),
           (82, 27, 80, 19, 78, 16), (90, 34, 68, 39, 78, 43),
           (69, 43, 74, 50, 65, 52))
    _stroke(p, "#efff4b", 1.7, (29, 52), (28, 63, 58, 65, 59, 52))
    _stroke(p, "#deff0b", 1.4, (54, 65), (55, 71, 73, 69, 73, 62))
    for x, y, r in ((44, 43, 13), (63, 59, 7), (26, 57, 4), (60, 17, 6),
                    (31, 8, 3), (91, 40, 3), (83, 86, 3.5), (7, 41, 3),
                    (19, 88, 3), (57, 72, 2), (44, 67, 3)):
        _bubble(p, x, y, r, "#6aae04", "#f7ff44")
    _glint(p, 53, 34, 5)
    _glint(p, 79, 49, 4)


@contextmanager
def _line_frame(p, span, minimum):
    """Compress very short strokes without changing the map-space endpoints."""
    p.save()
    try:
        # Keep facets and sparks within a sensible aspect ratio for short marks.
        if span < minimum:
            ratio = span / minimum
            p.scale(ratio, ratio ** .5)
            span = minimum
        yield span
    finally:
        p.restore()


def lightning(p, span):
    with _line_frame(p, span, 3.6) as length:
        rng = Random(8391)
        n = min(96, round(length*1.14))
        step = length/n
        bolt = [(0.12, 0)]
        forks = []
        for i in range(1, n):
            x = (i+rng.uniform(-.24, .24))*step
            sign = 1 if i % 2 else -1
            peak = sign * rng.uniform(.12, .4)
            bolt.append((x, peak))
            if i % 4 != 0:
                bolt.append((x-rng.uniform(.09, .31)*step, rng.uniform(-.13, .13)))
            if i % 3 == 2 or i == 1:
                forks.append(((x, peak), (x+.28*step, sign*.45),
                              (x+.46*step, sign*.38), (x+.73*step, sign*.64)))
        bolt.append((length-.12, 0))
        for color, w in (("#67ff9b08", .24), ("#affeae08", .17),
                         ("#ffed46", .115), ("#fffde4", .065)):
            _stroke(p, color, w, *bolt)
            for fork in forks:
                _stroke(p, color, w*.34, *fork)
        for i in range(n):
            x = (i+.5)*step
            for sign in (-1, 1):
                _oval(p, "#fff588", x + rng.uniform(-.2, .2), sign*rng.uniform(.25, .55), .034, .024)
        for x, y in bolt[1:-1:5]:
            _glow(p, x, y, .32, "fff359")
            _glint(p, x, y, .18)
        _glint(p, .13, 0, .15)
        _glint(p, length-.13, 0, .15)


def wind(p, span):
    with _line_frame(p, span, 3.5) as length:
        n = min(45, max(1, round(length/4.5)))
        p.scale(length/n/4, 1)
        for i in range(n):
            p.save()
            if i % 2:
                p.scale(1, -.82)
            gust = _gradient(QLinearGradient(0, 0, 4, 0),
                             "#397fbcce", "#c428bcc0", "#aa3b9eb6", "#1a68bfe3")
            _shape(p, gust, (.01, .11), (.79, -.58, 1.14, -.39, 2.25, -.36),
                   (3.17, -.33, 3.46, -.58, 3.97, -.5),
                   (2.43, -.31, 2.89, -.01, 3.69, .04),
                   (3.1, .84, 1.66, .53, 1.11, .26), (.79, .1, .37, .1, .01, .11))
            _shape(p, "#98eeff", (.02, -.09), (.82, -.77, 1.19, -.19, 1.85, -.39),
                   (2.02, -.43, 2.04, -.59, 1.87, -.61),
                   (1.76, -.64, 1.71, -.47, 1.86, -.5),
                   (1.78, -.4, 1.55, -.61, 1.83, -.69),
                   (2.23, -.76, 2.33, -.38, 1.87, -.26),
                   (1.04, -.1, .94, -.61, .02, -.09))
            _shape(p, "#eefffb", (.04, .11), (1.16, -.56, 1.79, .47, 2.59, -.35),
                   (1.96, .65, .88, -.34, .04, .11))
            _shape(p, "#c5fffa", (.38, .36), (1.12, -.17, 1.67, .9, 2.7, .22),
                   (3.29, -.16, 3.03, -.39, 2.78, -.29),
                   (2.56, -.21, 2.65, -.04, 2.82, -.18),
                   (2.75, .02, 2.34, -.16, 2.71, -.41),
                   (3.25, -.67, 3.53, -.01, 2.78, .39),
                   (1.71, .96, 1.06, .02, .38, .36))
            _shape(p, "#4fc3d9", (2.52, .66), (3.22, .55, 3.27, -.26, 4, -.23),
                   (3.38, -.16, 3.45, .57, 2.52, .66))
            _stroke(p, "#f9ffff", .028, (.77, .42), (1.36, .41, 1.68, .74, 2.28, .6))
            for x, y, angle in ((.89, -.45, 154), (1.39, .24, 21), (3.3, .31, -51)):
                p.save()
                p.translate(x, y)
                p.rotate(angle)
                _shape(p, "#78b133", (-.19, .035), (-.03, -.13, .09, -.07, .19, -.04),
                       (.11, .07, -.02, .17, -.19, .035), edge="#357055", width=.022)
                _shape(p, "#d7f64a", (-.19, .035), (-.03, -.13, .09, -.07, .19, -.04))
                p.restore()
            p.restore()
            p.translate(4, 0)


def crack(p, span):
    with _line_frame(p, span, 9.0) as length:
        rng = Random(3048)
        n = min(130, round(length*.74))
        step = length/n
        left = [(.06, 0)]
        right = [(.06, 0)]
        branches = []
        for i in range(1, n):
            x = step * (i + rng.uniform(-.34, .34))
            sign = (1, -1)[i%2]
            y = sign*rng.uniform(-.16, .83)
            width = rng.uniform(.16, .5)
            left.append((x-.13, y-width))
            right.append((x+.10, y+width))
            if i == 1 or i%3 == 0:
                reach = rng.uniform(1.7, 2.65)
                dx = step if i < n-2 else -step
                bend = rng.uniform(.25, .98)
                branches.append(((x, y), (x+bend*dx, 1.23*sign), (x+.5*dx, 1.56*sign),
                                 (x+rng.uniform(.52, 1.49)*dx, reach*sign),
                                 (x+.2*dx, sign*1.58), (x+(bend-.34)*dx, sign*1.29),
                                 (x-.25*dx, y)))
                _shape(p, "#614139", (x+.8*dx, y+sign*.49), (x+dx, y+sign*.83),
                       (x+1.18*dx, y+sign*.47), edge="#c69a75", width=.07)
        left.append((length-.06, 0))
        for outline in [left + right[::-1], *branches]:
            _shape(p, "#36212b", *outline, edge="#deb78b", width=.115)
        _stroke(p, "#85513c", .14, *left[1:-1])
        for branch in branches:
            _shape(p, "#241621", *branch)
            _stroke(p, "#985f45", .085, *branch[1:3])
        _shape(p, "#100d19", *[(x, y+.17) for x, y in left[1:-1]],
               *[(x, y-.13) for x, y in right[:0:-1]])


def ice_wall(p, span):
    # Jagged glacial slabs and a second tier of smaller shards on the near side.
    with _line_frame(p, span, 2.3) as length:
        rng = Random(87)
        n = min(90, max(2, round(length*1.35)))
        p.scale(length/n, 1)
        frost = _gradient(QLinearGradient(0, -.55, .14, .5), "#caffff", "#4eeafe", "#2454ba")
        for i in range(n):
            x = rng.uniform(.26, .67)
            top = rng.uniform(-.68, -.46)
            bottom = rng.uniform(.33, .56)
            left = .032 if i == 0 else -.035
            right = .968 if i == n-1 else 1.035
            outer = [(left, -.19), (x, top), (.85, top+.12), (right, -.09),
                     (.96, .29), (.69, bottom), (.18, .44), (.05, .24)]
            _shape(p, frost, *outer, edge="#163583", width=.052)
            _shape(p, "#769ced", outer[0], outer[1], (.37, .11), outer[6], outer[7])
            _shape(p, "#3681d5", outer[0], (.23, -.03), (.37, .11), outer[6], outer[7])
            _shape(p, "#dcffff", outer[0], outer[1], outer[2], (.52, -.22))
            _shape(p, "#76def5", outer[2], outer[3], (.6, .38), (.52, -.22))
            _shape(p, "#4495ea", outer[3], outer[4], outer[5], (.6, .38))
            _shape(p, "#f7ffff", outer[1], (.52, -.22), (.45, .13))
            _stroke(p, "#ffffff", .028, outer[0], (.52, -.22), outer[2])
            _stroke(p, "#ffffff", .018, (.25, -.02), (.32, -.04), (.44, -.1))
            sx = rng.uniform(.42, .78)
            ty = rng.uniform(-.06, .22)
            _shape(p, "#268cca", (.1, .47), (sx, ty), (.68, .23), (.87, .51),
                   (.47, .64), (.17, .59), edge="#124c98", width=.04)
            _shape(p, "#5ee4ff", (sx, ty), (.1, .47), (.48, .41), (.47, .64))
            _shape(p, "#fffeff", (sx, ty), (.1, .47), (.36, .33))
            _shape(p, "#8deafc", (sx, ty), (.68, .23), (.87, .51), (.59, .46))
            if i % 2 == 0:
                _glow(p, .48, -.25, .36,"efffff")
                _glint(p, .48, -.25, .21)
            else:
                _glint(p, .4, .32, .11)
            p.translate(1, 0)


def _stone(p, rng, w, top, bottom):
    # Leave broken bevels along two edges and a warm bounce light in the shadow.
    tone = rng.choice(("#9f8d82", "#c5ad90", "#ad9987", "#b9a299", "#b59480"))
    x = rng.uniform(.29, .64)*w
    contour = ((.03, top+.09), (.13, top), (x, top+.035),
               (w-.14, top), (w-.035, top+.1), (w-.035, bottom-.13),
               (w-.12, bottom-.015), (x+.06, bottom), (.16, bottom-.025), (.03, bottom-.12))
    _shape(p, "#685055", *contour, edge="#342932", width=.048)
    _shape(p, "#deb890", *contour[:4], (.12, bottom-.17), contour[-1])
    _shape(p, tone, (.12, top+.09), (x, top+.067), (w-.16, top+.03),
           (w-.1, top+.11), (w-.14, bottom-.19), (x+.055, bottom-.14), (.12, bottom-.14))
    _shape(p, "#ffdcaa", contour[0], contour[1], contour[2], (.13, top+.086))
    _shape(p, "#7b6156", (w-.1, top+.11), contour[4], contour[5], (w-.14, bottom-.19))
    _shape(p, "#ac8068", contour[8], (x, bottom-.078), contour[6], contour[7])
    if rng.random() > .38:
        _shape(p, "#725a55", (x, top+.025), (x-.12, top+.16), (x+.08, top+.23),
               (x+.13, bottom-.12), (x+.01, top+.24), (x-.18, top+.17))
    if rng.random() > .42:
        _shape(p, "#586036", (.1, bottom-.11), (.24, bottom-.19), (.36, bottom-.14),
               (.46, bottom-.07), (.29, bottom-.07), (.13, bottom-.06))
        _shape(p, "#a9af53", (.11, bottom-.11), (.24, bottom-.19), (.36, bottom-.14))
    _oval(p, "#916c56", w-.24, top+.19, .045, .02)


def stone_wall(p, span):
    with _line_frame(p, span, 2.4) as length:
        rng = Random(17)
        n = min(70, round(length*.87))
        p.scale(length/n, 1)
        for row in range(2):
            p.save()
            # Offset the joints in the two courses so the wall bonds correctly.
            sizes = [1]*n if row == 0 else [.52]+[1]*(n-1)+[.48]
            for w in sizes:
                top = rng.uniform(-.64, -.51) if row == 0 else -.08
                bottom = .06 if row == 0 else rng.uniform(.5, .63)
                _stone(p, rng, w, top, bottom)
                p.translate(w, 0)
            p.restore()
