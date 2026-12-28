"""Grid reference cases from Player Core, Areas, and private template routing."""

import json
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from grid import Grid
from session import Session
from spell_areas import Spell, outline
from test_app import GridTestCase


def cells(spell):
    return {(r, c) if spell.transposed else (c, r)
            for r, left, right in spell.spans() for c in range(left, right + 1)}


class TemplateGeometryTests(unittest.TestCase):
    def test_bursts_on_intersections(self):
        self.assertEqual(cells(Spell("burst", 10, 4, 5)), {(9,3), (10,3), (9,4), (10,4)})
        for feet, count in [(10,12), (15,24), (20,44), (30,96)]:
            area = cells(Spell("burst", 12, 12, feet))
            self.assertEqual(len(area), count)
            self.assertEqual({(23-x, 23-y) for x, y in area}, area)

    def test_emanation_extends_from_whole_creature(self):
        for w, h in ((1,1), (2,2), (3,2), (4,4)):
            for feet in (5,10,15):
                spell = Spell("emanation", 5, 6, feet, width=w, height=h)
                expected = set()
                for x in range(16):
                    for y in range(16):
                        dx = max(0, 5-x, x-(5+w-1))
                        dy = max(0, 6-y, y-(6+h-1))
                        if 5 * (max(dx,dy) + min(dx,dy)//2) <= feet:
                            expected.add((x,y))
                self.assertEqual(cells(spell), expected)

    def test_cone_templates_and_rotation_about_caster(self):
        for feet, straight, diagonal in [
                (15, [1,3,3], [3,2,1]),
                (30, [2,4,6,8,6,2], [6,5,5,4,3,1]),
                (60, [2,4,6,8,10,12,14,16,14,10,6,2], [12,11,11,10,10,9,9,8,7,5,3,1])]:
            for angle in range(0, 360, 45):
                spell = Spell("cone", 0, 0, feet, angle)
                self.assertEqual([b-a+1 for _, a, b in spell.spans()],
                                 diagonal if angle % 90 else straight)
                self.assertNotIn((0,0), cells(spell))
                turned = Spell("cone", 0, 0, feet, (angle + 90) % 360)
                self.assertEqual({(-y, x) for x, y in cells(spell)}, cells(turned))

    def test_line_width_length_and_diagonal_cost(self):
        self.assertEqual(cells(Spell("line", 0, 0, 30)), {(i,0) for i in range(1,7)})
        self.assertEqual(cells(Spell("line", 0, 0, 30, 45)), {(i,i) for i in range(1,5)})
        self.assertEqual(cells(Spell("line", 0, 0, 60, 315)), {(i,-i) for i in range(1,9)})
        for angle in range(360):
            spell = Spell("line", 0, 0, 60, angle)
            result = cells(spell)
            self.assertEqual(len(result), len(list(spell.spans())))
            self.assertTrue(all(max(abs(x),abs(y))+min(abs(x),abs(y))//2 <= 12 for x,y in result))
            self.assertNotIn((0,0), result)
            self.assertEqual(cells(Spell("line", 0, 0, 60, (angle+180)%360)),
                             {(-x,-y) for x,y in result})

    def test_path_uses_actual_fractional_grid_edges_and_clips_at_play_area(self):
        grid = Grid(QRect(0,0,324,238), 19.5, 5, 2)
        play = QRect(15,9,253,218)
        for kind, angles in (("line", range(0,360,7)), ("cone", range(0,360,45)),
                             ("burst",[0]), ("emanation",[0])):
            for angle in angles:
                spell = Spell(kind, 6, 6, 30, angle)
                wanted = cells(spell)
                path = outline(spell, grid, play)
                self.assertTrue(QRectF(play).contains(path.boundingRect()))
                for x in range(len(grid.columns)-1):
                    for y in range(len(grid.rows)-1):
                        cropped = grid.cell_rect((x,y)).intersected(QRectF(play))
                        if not cropped.isEmpty():
                            self.assertEqual(path.contains(cropped.center()), (x,y) in wanted,
                                             (kind, angle, x, y))


class SpellTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=20)
        self.players.resize(400,200)
        self.app.processEvents()
        self.layer = self.view.spells
        self.controls = self.host.spell_controls
        self.file = self.path.with_suffix(".fow")

    def choose(self, kind, feet=15):
        if not self.layer.active:
            self.host.spells_button.click()
        c = self.controls
        self.assertTrue(c.isVisible())
        if self.layer.index >= 0:
            c.new.click()
        c.kind.actions_by_key[kind].trigger()
        c.feet.setValue(feet)
        self.assertTrue(c.visibility.actions_by_key["host"].isChecked())

    def visibility(self, mode):
        self.controls.visibility.actions_by_key[mode].trigger()

    def public(self):
        self.app.processEvents()
        return self.preview_screen(), self.screen()

    def reopen(self):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertTrue(self.host.blackout.isChecked())
        self.check_black()

    def test_scrolling_over_the_visibility_menu_cannot_publish_a_spell(self):
        self.choose("burst", 10)
        self.click(pos=QPoint(200, 100))
        menu_button = self.controls.visibility
        menu_button.setFocus()
        pos = menu_button.rect().center()
        for delta in (-120, -120, 120):
            event = QWheelEvent(QPointF(pos), QPointF(menu_button.mapToGlobal(pos)), QPoint(),
                                QPoint(0, delta), Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False)
            self.app.sendEvent(menu_button, event)
            self.assertEqual(self.layer.current.visibility, "host")
            self.assertFalse(self.host.preview.spell_paths)
            self.assertFalse(self.players.spell_paths)
        self.check_black()

    def test_feet_manual_entry_and_five_foot_buttons(self):
        self.choose("burst",20)
        c = self.controls
        self.assertEqual(c.feet.text(), "20 фт")
        self.assertEqual([c.minus.text(),c.plus.text()], ["−","+"])
        self.click(pos=QPoint(200,100))
        c.minus.click()
        self.assertEqual(self.layer.current.feet,15)
        c.plus.click()
        self.assertEqual(self.layer.current.feet,20)
        c.feet.setFocus()
        c.feet.selectAll()
        QTest.keyClicks(c.feet,"35")
        QTest.keyClick(c.feet, Qt.Key_Return)
        self.assertEqual(self.layer.current.feet,35)
        c.plus.click()
        self.assertEqual(self.layer.current.feet,40)
        c.feet.setValue(5)
        self.assertFalse(c.minus.isEnabled())
        c.plus.click()
        self.assertTrue(c.minus.isEnabled())
        self.assertEqual(self.layer.current.feet,10)

    def test_hidden_and_above_fog_are_safe_on_an_entirely_black_map(self):
        base = self.public()
        original = self.view.frame.copy()
        self.choose("burst", 10)
        self.click(pos=QPoint(198, 102))
        self.assertEqual(self.layer.items, (Spell("burst",10,5,10),))
        self.assertEqual(self.public(), base)
        self.assertFalse(self.players.spell_paths)
        self.visibility("open")
        self.assertEqual(self.public(), base)
        self.visibility("over")
        for previous, current in zip(base,self.public()):
            self.assertNotEqual(previous, current)
        self.assertEqual(self.players.frame, original)
        self.assertEqual(self.host.preview.frame, original)
        self.assertEqual(self.view.frame, original)
        self.assertEqual(self.color_at(200, 100), Qt.black)
        self.assertEqual(self.color_at(200, 60).name(), "#ffda78")
        self.assertFalse(self.host.undo_button.isEnabled())
        self.host.blackout.click()
        self.check_black()
        self.assertFalse(self.players.spell_paths)
        self.visibility("host")
        self.host.compare_button.click()
        self.assertEqual(self.host.compare_status.text(), "Нет изменений")
        self.host.blackout.click()
        self.assertEqual(self.public(), base)

    def test_open_only_mask_limits_all_shapes_in_both_player_views(self):
        self.drag(QPoint(2,2),QPoint(199,198))
        original = self.view.frame.copy()
        self.choose("burst")
        base = self.public()
        for kind in ("burst", "emanation", "line", "cone"):
            with self.subTest(kind=kind):
                self.choose(kind, 20)
                if kind in ("line", "cone"):
                    self.drag(QPoint(170,110),QPoint(290,110))
                else:
                    self.click(pos=QPoint(198,99))
                self.assertEqual(self.public(), base)
                host = self.view.grab().toImage()
                self.visibility("open")
                masked = self.public()
                self.assertEqual(self.view.grab().toImage(), host)
                self.visibility("over")
                complete = self.public()
                for before, partial, entire in zip(base, masked, complete):
                    left = QRect(0,0,before.width()//2-2,before.height())
                    right = left.translated(before.width()//2+2,0)
                    self.assertNotEqual(partial.copy(left), before.copy(left))
                    self.assertEqual(before.copy(right), partial.copy(right))
                    self.assertNotEqual(partial.copy(right), entire.copy(right))
                self.assertEqual(self.view.frame, original)
                self.controls.delete.click()
                self.assertEqual(self.public(), base)

    def test_brush_openings_remask_templates_without_touching_original_fog(self):
        self.host.brush_button.click()
        self.host.slider.setValue(20)
        self.click(pos=QPoint(200,60))
        opened = self.public()
        self.choose("burst", 10)
        self.click(pos=QPoint(200,100))
        self.visibility("open")
        seen = self.public()
        self.assertNotEqual(opened, seen)
        self.assertEqual(self.color_at(200, 60).name(), "#ffda78")
        self.assertEqual(self.color_at(200, 140), Qt.black)
        self.host.brush_button.click()
        self.click(Qt.RightButton,pos=QPoint(200,60))
        self.check_black()
        self.undo()
        self.assertEqual(self.public(), seen)

    def test_footprint_direction_independent_visibility_and_cancel(self):
        self.choose("emanation", 5)
        self.drag(QPoint(210,130), QPoint(150,110))
        self.assertEqual(self.layer.current, Spell("emanation",7,5,5,width=4,height=2))
        self.assertEqual(self.controls.columns.value(), 4)
        self.assertEqual(self.controls.rows.value(), 2)
        self.controls.columns.setValue(3)
        self.visibility("over")
        first = self.public()
        self.choose("cone",15)
        self.drag(QPoint(210,90), QPoint(155,35))
        self.assertEqual(self.layer.current.angle, 225)
        self.controls.bearing.actions_by_key[270].trigger()
        self.assertEqual(self.layer.current.angle, 270)
        self.assertEqual(self.public(), first)
        self.choose("line",30)
        self.drag(QPoint(170,90),QPoint(250,110))
        self.assertEqual(self.layer.current.angle, 14)
        self.assertEqual(self.public(), first)
        self.assertEqual(len(self.players.spell_paths), 1)
        self.controls.layers_button.click()
        self.app.processEvents()
        rows = self.controls.layers.objects
        QTest.mouseClick(rows.viewport(), Qt.LeftButton, pos=rows.visualItemRect(rows.item(2)).center())
        self.assertEqual(self.layer.current.width, 3)
        self.assertTrue(self.controls.visibility.actions_by_key["over"].isChecked())
        saved = self.layer.items
        QTest.mousePress(self.view,Qt.LeftButton,pos=QPoint(70,50))
        QTest.mouseMove(self.view,QPoint(130,90))
        self.assertEqual(self.public(), first)
        QTest.keyClick(self.view,Qt.Key_Escape)
        QTest.mouseRelease(self.view,Qt.LeftButton,pos=QPoint(130,90))
        self.assertFalse(self.layer.active)
        self.assertEqual(self.layer.items, saved)
        self.assertEqual(self.public(), first)

    def test_placement_after_rotation_pan_zoom_and_player_turn(self):
        h = self.host
        h.host_zoom.turn_right.click()
        for _ in range(6):
            h.host_zoom.plus.click()
        self.drag(QPoint(200, 90), QPoint(216,112), Qt.MiddleButton)
        self.choose("cone")
        camera = self.view.camera
        screen = self.view.viewport()
        rect = camera.image_rect(screen)
        def display(point):
            return camera.transform(screen).map(rect.topLeft()+point*(rect.width()/400)).toPoint()
        self.drag(display(QPointF(190,90)), display(QPointF(230,90)))
        self.assertEqual(self.layer.current, Spell("cone",9,4,15,0))
        self.assertTrue(self.controls.bearing.actions_by_key[90].isChecked())
        self.controls.bearing.actions_by_key[0].trigger()
        self.assertEqual(self.layer.current.angle, 270)
        self.visibility("over")
        shown = self.public()
        h.host_zoom.reset_turn.click()
        self.assertEqual(shown, self.public())
        h.player_zoom.turn_left.click()
        for before, after in zip(shown, self.public()):
            self.assertNotEqual(before, after)
        self.assertEqual(self.players.spell_paths, h.preview.spell_paths)
        self.assertEqual(self.layer.current.angle, 270)
        self.assertTrue(self.view.frame.pixelColor(190,90).alpha()==0)

    def test_manual_auto_copy_and_reopen_while_players_are_live(self):
        h = self.host
        self.drag(QPoint(1,1),QPoint(398,198))
        self.choose("burst",10)
        self.click(pos=QPoint(140,100))
        self.visibility("open")
        self.choose("emanation",10)
        self.drag(QPoint(240,110),QPoint(289,139))
        self.visibility("over")
        self.choose("line",30)
        self.drag(QPoint(210,90),QPoint(210,10))
        self.choose("cone")
        self.click(pos=QPoint(100,50))
        saved = self.layer.items
        public = self.public()
        self.assertTrue(h.write_session(self.file))
        snapshot = self.file.read_bytes()
        self.controls.delete.click()
        copy = self.file.with_name("copy.fow")
        self.assertTrue(h.write_session(copy,copy=True))
        self.assertEqual(Session.read(copy).spells, saved[:-1])
        self.assertEqual(snapshot,self.file.read_bytes())
        self.reopen()
        self.assertEqual(self.layer.items, saved)
        self.assertFalse(self.players.spell_paths)
        self.assertEqual(h.preview.grab().toImage().convertToFormat(QImage.Format_RGB32), public[0])
        h.blackout.click()
        self.assertEqual(self.public(),public)
        h.save_mode = "auto"
        h.write_session(self.file)
        h.spells_button.click()
        self.layer.select(0)
        self.visibility("host")
        self.assertTrue(h._autosave.isActive())
        h.flush_autosave()
        self.assertEqual(Session.read(self.file).spells,self.layer.items)
        self.select(self.path)
        self.assertFalse(self.layer.items)
        self.assertFalse(h.preview.spell_paths)

    def test_unrecognised_visibility_or_bad_geometry_is_not_published(self):
        self.choose("cone", 15)
        self.click(pos=QPoint(150,90))
        self.host.write_session(self.file)
        header, mask = self.file.read_bytes().split(b'\n',1)
        for index, value in ((0,"circle"),(1,-1),(3,13),(4,9),(5,0),(7,True),(7,"all")):
            data = json.loads(header)
            data["spells"][0][index] = value
            self.file.write_bytes(json.dumps(data).encode()+b'\n'+mask)
            with self.assertRaises(ValueError):
                Session.read(self.file)
