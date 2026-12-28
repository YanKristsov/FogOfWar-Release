"""Shared effect catalogue and rendering in unrotated PNG coordinates."""

from dataclasses import dataclass
from functools import lru_cache
from math import atan2, degrees, hypot

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

import arcane_art
import element_art
import nature_art


# Keep the original seven IDs and placement modes for saved maps.
_CATALOGUE = {
    "fire": ("Огонь", "item", element_art.fire),
    "body": ("Тело", "item", nature_art.body),
    "rubble": ("Завал", "item", nature_art.rubble),
    "crack": ("Трещина", "line", element_art.crack),
    "ice_wall": ("Ледяная стена", "line", element_art.ice_wall),
    "mist": ("Облако тумана", "area", element_art.mist),
    "ritual": ("Ритуальный круг", "area", arcane_art.ritual),
    "vines": ("Лианы", "area", nature_art.vines),
    "water": ("Вода", "area", element_art.water),
    "lightning": ("Молния", "line", element_art.lightning),
    "mental": ("Ментальный эффект", "item", arcane_art.mental),
    "stones": ("Камни", "item", nature_art.stones),
    "storm": ("Шторм", "area", element_art.storm),
    "wind": ("Поток ветра", "line", element_art.wind),
    "crystals": ("Кристаллы", "item", nature_art.crystals),
    "stone_wall": ("Каменная стена", "line", element_art.stone_wall),
    "pit": ("Яма", "area", nature_art.pit),
    "poison": ("Яд", "area", element_art.poison),
    "acid": ("Кислота", "area", element_art.acid),
    "darkness": ("Тьма", "area", arcane_art.darkness),
    "light": ("Свет", "area", arcane_art.light),
    "blood": ("Кровь", "area", nature_art.blood),
    "healing": ("Исцеление", "item", arcane_art.healing),
    "metal": ("Металл", "item", nature_art.metal),
    "sand": ("Песок", "area", nature_art.sand),
    "web": ("Паутина", "area", nature_art.web),
    "tentacles": ("Щупальца", "area", nature_art.tentacles),
    "runes": ("Круг светящихся рун", "area", arcane_art.runes),
}
EFFECT_NAMES = {key: data[0] for key, data in _CATALOGUE.items()}
EFFECT_MODES = {key: data[1] for key, data in _CATALOGUE.items()}
SCHOOLS = {
    "evocation": "Эвокация", "enchantment": "Очарование",
    "transmutation": "Трансмутация", "conjuration": "Вызов",
    "divination": "Прорицание", "illusion": "Иллюзия",
    "necromancy": "Некромантия", "abjuration": "Ограждение",
}
DEFAULT_SCHOOL = "evocation"


@dataclass(frozen=True)
class Effect:
    kind: str
    x: float
    y: float
    x2: float
    y2: float
    visible: bool = False
    school: str = ""

    def __post_init__(self):
        if self.kind == "runes" and not self.school:
            object.__setattr__(self, "school", DEFAULT_SCHOOL)

    @property
    def title(self):
        return f"Руны · {SCHOOLS[self.school]}" if self.kind == "runes" else EFFECT_NAMES[self.kind]


def _line_unit(kind, length):
    if kind == "crack":
        return min(17, max(3, length * .062))
    return min(45, max(7, length * .21))


def effect_bounds(effect):
    mode = EFFECT_MODES[effect.kind]
    dx, dy = effect.x2 - effect.x, effect.y2 - effect.y
    if mode == "item":
        return QRectF(effect.x-dx, effect.y-dy, 2*dx, 2*dy).normalized()
    rect = QRectF(effect.x, effect.y, dx, dy).normalized()
    if effect.kind in ("ritual", "runes"):
        side = min(rect.width(), rect.height())
        center = rect.center()
        rect.setWidth(side)
        rect.setHeight(side)
        rect.moveCenter(center)
    if mode == "line":
        pad = _line_unit(effect.kind, hypot(dx, dy)) * (3 if effect.kind == "crack" else .8)
        return rect.adjusted(-pad, -pad, pad, pad)
    return rect


def hit_effect(effect, point, tolerance):
    box = effect_bounds(effect).adjusted(-tolerance, -tolerance, tolerance, tolerance)
    if not box.contains(point):
        return False
    if EFFECT_MODES[effect.kind] != "line":
        return True
    dx, dy = effect.x2 - effect.x, effect.y2 - effect.y
    length = hypot(dx, dy)
    if not length:
        return False
    x, y = point.x() - effect.x, point.y() - effect.y
    t = max(0, min(1, (dx*x + dy*y) / (length*length)))
    return hypot(x - t*dx, y - t*dy) <= tolerance + _line_unit(effect.kind, length) * .75


def paint_effect(painter, effect):
    painter.save()
    try:
        painter.setRenderHint(QPainter.Antialiasing)
        draw = _CATALOGUE[effect.kind][2]
        if EFFECT_MODES[effect.kind] == "line":
            dx, dy = effect.x2 - effect.x, effect.y2 - effect.y
            length = hypot(dx, dy)
            if not length:
                return
            unit = _line_unit(effect.kind, length)
            painter.translate(effect.x, effect.y)
            painter.rotate(degrees(atan2(dy, dx)))
            painter.scale(unit, unit)
            draw(painter, length / unit)
        else:
            rect = effect_bounds(effect)
            if rect.isEmpty():
                return
            painter.translate(rect.topLeft())
            painter.scale(rect.width() / 100, rect.height() / 100)
            if effect.kind == "runes":
                draw(painter, effect.school)
            else:
                draw(painter)
    finally:
        painter.restore()


@lru_cache(maxsize=48)
def effect_icon(kind, school=""):
    image = QPixmap(120, 120)
    image.fill(Qt.transparent)
    mode = EFFECT_MODES[kind]
    if mode == "line":
        sample = Effect(kind, 7, 67, 73, 13)
    elif mode == "item":
        sample = Effect(kind, 40, 40, 79, 79)
    else:
        sample = Effect(kind, 1, 1, 79, 79, school=school)
    with QPainter(image) as painter:
        painter.scale(1.5, 1.5)
        paint_effect(painter, sample)
    return QIcon(image)
