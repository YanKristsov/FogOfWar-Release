"""Cross-tool layer selection, per-category ordering and player privacy."""

from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from grid import Tool
from prop_models import Asset
from session import Session
from spell_areas import Spell
from test_app import GridTestCase


class CellLayersTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=40)
        self.file = self.path.with_suffix(".fow")
        self.focus = QPoint(180, 100)

    def popup(self, panel):
        panel.layers_button.click()
        self.app.processEvents()
        picker = panel.layers
        self.assertTrue(picker.isVisible())
        self.assertEqual(picker.windowType(), Qt.Popup)
        self.assertEqual(picker.width(), panel.layers_button.width())
        self.assertEqual(picker.x(), panel.layers_button.mapToGlobal(QPoint()).x())
        for i in range(picker.objects.count()):
            self.assertFalse(picker.objects.item(i).icon().isNull())
        return picker.objects

    def row(self, rows, index):
        return rows.visualItemRect(rows.item(index)).center()

    def move(self, rows, source, target, *, handle=True):
        start = self.row(rows, source)
        if handle:
            start.setX(rows.viewport().width() - 15)
        end = self.row(rows, target)
        QTest.mousePress(rows.viewport(), Qt.LeftButton, pos=start)
        QTest.mouseMove(rows.viewport(), end)
        QTest.mouseRelease(rows.viewport(), Qt.LeftButton, pos=end)
        self.app.processEvents()

    def at_cell(self, panel, names):
        self.click(Qt.RightButton, self.focus)
        self.assertEqual(self.view.layer_cell, (4, 2))
        rows = self.popup(panel)
        self.assertEqual(rows.count(), len(names))
        for i, name in enumerate(names):
            self.assertIn(name, rows.item(i).text())
        return rows

    def test_one_cell_three_panels_undo_save_reopen_and_privacy(self):
        h, v = self.host, self.view
        self.drag(QPoint(1,1), QPoint(199,199))
        fog = v.frame.copy()
        h.props_button.click()
        v.props.add_assets([Asset.from_path(Path(__file__).parent / "Таверна" / "Стол.png")])
        self.click(pos=QPoint(176,100))
        self.click(pos=QPoint(326,100))  # This row is outside the chosen cell.
        self.click(pos=QPoint(187,103))
        v.props.edit(size=70, angle=54)
        p = v.props.state.pieces
        h.effects_button.click()
        v.effects.choose("fire")
        self.click(pos=self.focus)
        v.effects.toggle_visible()
        v.effects.choose("mental")
        self.click(pos=self.focus)
        e = v.effects.elements
        self.assertEqual([x.visible for x in e], [True, False])
        h.spells_button.click()
        c = h.spell_controls
        c.kind.actions_by_key["line"].trigger()
        self.drag(QPoint(100, 100), QPoint(260, 100))
        c.visibility.actions_by_key["open"].trigger()
        public = self.screen()
        c.kind.actions_by_key["cone"].trigger()
        self.assertEqual(len(v.spells.items), 1)
        self.assertEqual(v.spells.current.visibility, "host")
        self.drag(QPoint(100, 100), QPoint(260, 100))
        spells = v.spells.items
        self.assertEqual([s.kind for s in spells], ["line", "cone"])
        self.assertEqual(self.screen(), public)
        self.assertEqual(len(self.players.spell_paths), 1)
        self.assertEqual(self.players.spell_paths,h.preview.spell_paths)
        self.assertTrue(h.write_session(self.file))
        saved = self.file.read_bytes()
        for button, panel, names, state, old, new in (
                (h.spells_button, c, ["Конус","Линия"], lambda: v.spells.items,
                 spells, spells[::-1]),
                (h.effects_button,h.effect_controls,["Ментальный эффект","Огонь"],
                 lambda: v.effects.elements, e, e[::-1]),
                (h.props_button,h.prop_controls,["Стол","Стол"],
                 lambda: v.props.state.pieces, p, (p[2],p[1],p[0]))):
            if not panel.layer.active:
                button.click()
                self.assertEqual(v.layer_cell, (4, 2))
            rows = self.at_cell(panel, names)
            self.move(rows, 1, 0, handle=False)
            self.assertEqual(state(), old)
            self.move(rows, 1, 0)
            self.assertEqual(state(), new)
            self.assertEqual(rows.currentRow(), 0)
            self.undo(rows)
            self.assertEqual(state(), old)
            self.move(rows, 1, 0)
            self.assertEqual(state(), new)
            QTest.mouseClick(rows.viewport(),Qt.LeftButton,pos=self.row(rows,1))
            self.assertEqual(panel.layer.index, 0)
            self.assertFalse(panel.layers.isVisible())
            self.assertEqual(v.frame, fog)
            self.assertEqual(self.file.read_bytes(), saved)
        self.assertEqual(v.props.state.pieces, (p[2],p[1],p[0]))
        self.assertEqual(v.effects.elements, e[::-1])
        self.assertEqual(v.spells.items, spells[::-1])
        # Reference players see one effect and one masked spell, under the same fog.
        public = self.screen()
        preview = self.preview_screen()
        self.assertEqual(self.players.frame, h.preview.frame)
        self.assertEqual(self.players.frame.convertToFormat(QImage.Format_Alpha8),
                         fog.convertToFormat(QImage.Format_Alpha8))
        self.assertTrue(h.write_session(self.file))
        with patch.object(QFileDialog,"getOpenFileName",return_value=(str(self.file),"")):
            h.open_session_button.click()
        self.app.processEvents()
        self.assertIsNone(v.layer_cell)
        self.assertEqual(v.props.state.pieces, (p[2],p[1],p[0]))
        self.assertEqual(v.effects.elements, e[::-1])
        self.assertEqual(v.spells.items, spells[::-1])
        self.assertEqual(v.frame, fog)
        self.assertTrue(h.blackout.isChecked())
        self.check_black()
        self.assertEqual(self.preview_screen(), preview)
        h.blackout.click()
        self.assertEqual(self.screen(), public)
        self.assertEqual(len(self.players.spell_paths), 1)
        self.assertEqual(self.players.spell_paths,h.preview.spell_paths)
        self.assertEqual(self.players.spell_paths[0],("open",v.spells.paths()[1]))
        h.spells_button.click()
        self.at_cell(c, ["Линия","Конус"])
        c.layers.hide()
        h.effects_button.click()
        self.at_cell(h.effect_controls,["Огонь","Ментальный эффект"])
        h.effect_controls.layers.hide()
        h.props_button.click()
        self.at_cell(h.prop_controls,["Стол","Стол"])
        h.prop_controls.layers.hide()
        # Remove private elements and compare the actual player images.
        v.effects.select(0)
        v.effects.delete()
        v.spells.select(0)
        v.spells.delete()
        self.assertEqual(self.screen(), public)
        self.assertEqual(self.preview_screen(), preview)

    def test_cell_intersection_uses_artwork_not_just_cursor_or_bounding_box(self):
        image = QImage(120, 40, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        for x in range(84, 119):
            for y in range(1, 38):
                image.setPixelColor(x, y, QColor(Qt.magenta))
        file = self.path.with_name("Сцена.png")
        self.assertTrue(image.save(str(file)))
        self.host.props_button.click()
        layer = self.view.props
        layer.add_assets([Asset.from_path(file)])
        self.click(pos=QPoint(180,60))
        layer.edit(size=120,angle=90)
        panel = self.host.prop_controls
        panel.select.click()
        self.click(pos=QPoint(161,81))
        rows = self.popup(panel)
        self.assertEqual(rows.count(), 1)
        panel.layers.hide()
        self.click(Qt.RightButton, QPoint(180, 60))
        self.assertEqual(self.popup(panel).count(), 0)
        panel.layers.all_button.click()
        self.assertIsNone(self.view.layer_cell)
        self.assertEqual(rows.count(), 1)
        panel.layers.hide()
        self.host.effects_button.click()
        self.view.effects.choose("ice_wall")
        self.drag(QPoint(10,10), QPoint(310,180))
        self.click(Qt.RightButton, QPoint(40,160))
        self.assertEqual(self.popup(self.host.effect_controls).count(), 0)
        self.host.effect_controls.layers.hide()
        self.assertEqual(self.at_cell(self.host.effect_controls, ["Ледяная стена"]).count(), 1)

    def test_mixed_contour_visibility_follows_order_in_both_player_views(self):
        v, h = self.view, self.host
        self.players.resize(400, 200)
        self.drag(QPoint(1, 1), QPoint(199, 199))
        fog = v.frame.copy()
        a = Spell("line", 1, 2, 35, visibility="over")
        b = Spell("line", 4, 0, 20, angle=90, visibility="open")
        hidden = Spell("cone", 1, 2, 25, visibility="host")
        v.set_map(v.source, tool=Tool.CELLS, grid=v.grid, mask=fog, spells=(a, hidden, b))
        h.spells_button.click()
        self.app.processEvents()
        before = self.screen(), self.preview_screen()
        self.assertEqual([m for m, _ in h.preview.spell_paths], ["over", "open"])
        rows = self.at_cell(h.spell_controls, ["Линия", "Конус", "Линия"])
        self.move(rows, 0, 2)
        self.assertEqual(v.spells.items, (b, a, hidden))
        self.assertEqual([m for m, _ in self.players.spell_paths], ["open", "over"])
        self.assertEqual(h.preview.spell_paths, self.players.spell_paths)
        after = self.screen(), self.preview_screen()
        for earlier, later in zip(before, after):
            self.assertNotEqual(earlier, later)
            # Only the open part changes. An over-fog line must not grant
            # another spell permission to draw outside the alpha mask.
            x = earlier.width() // 2 + 3
            self.assertEqual(earlier.copy(x, 0, earlier.width()-x, earlier.height()),
                             later.copy(x, 0, later.width()-x, later.height()))
        self.undo(rows)
        self.assertEqual(v.spells.items, (a, hidden, b))
        self.assertEqual((self.screen(), self.preview_screen()), before)
        self.assertEqual(v.frame, fog)

    def test_cell_filter_tracks_rotated_zoomed_map_and_clears_on_grid_change(self):
        v, h = self.view, self.host
        h.effects_button.click()
        v.effects.choose("fire")
        self.click(pos=self.focus)
        v.effects.choose("mental")
        self.click(pos=QPoint(320, 100))
        v.effects.choose("select")
        h.host_zoom.turn_left.click()
        for _ in range(5):
            h.host_zoom.plus.click()
        self.drag(QPoint(201, 99), QPoint(220, 91), Qt.MiddleButton)
        screen = v.viewport()
        rect = v.camera.image_rect(screen)
        pos = v.camera.transform(screen).map(
            rect.topLeft() + QPointF(self.focus) * (rect.width() / v.source.width()))
        self.click(pos=pos.toPoint())
        self.assertEqual(v.layer_cell, (4, 2))
        rows = self.popup(h.effect_controls)
        self.assertEqual(rows.count(), 1)
        self.assertIn("Огонь", rows.item(0).text())
        h.effect_controls.layers.hide()
        v.adjust_grid(step=50)
        self.assertIsNone(v.layer_cell)
        h.effects_button.click()
        self.assertEqual(self.popup(h.effect_controls).count(), 2)

    def test_undo_spell_order_does_not_restore_visibility_or_deleted_spells(self):
        v, h = self.view, self.host
        spells = (Spell("line",2,2,20,visibility="over"), Spell("cone",2,2,20),
                  Spell("burst",5,2,10))
        v.set_map(v.source, tool=Tool.CELLS, grid=v.grid, spells=spells)
        h.spells_button.click()
        self.assertTrue(h.write_session(self.file))
        h.save_mode = "auto"
        h.write_session(self.file)
        c = h.spell_controls
        c.select.click()
        self.click(pos=self.focus)
        self.assertEqual(v.spells.items, spells)
        rows = self.popup(c)
        self.assertEqual(rows.count(), 3)
        self.move(rows, 2, 0)
        c.layers.hide()
        self.assertTrue(h._autosave.isActive())
        h.flush_autosave()
        self.assertEqual(Session.read(self.file).spells, spells[1:] + spells[:1])
        v.spells.edit(visibility="host", feet=30)
        v.spells.select(1)
        v.spells.delete()
        self.undo()
        self.assertEqual(v.spells.items, (Spell("line",2,2,30),spells[1]))
        self.assertFalse(h.preview.spell_paths)
        self.check_black()
