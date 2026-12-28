"""Layer order, public composition, rune selection and persistence."""

import json
from dataclasses import replace
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QFileDialog

from effects import EFFECT_MODES, SCHOOLS, Effect, effect_bounds, paint_effect
from grid import Tool
from session import Session
from test_app import GridTestCase


class LayerTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.file = self.path.with_suffix(".fow")
        self.layer = self.view.effects
        self.controls = self.host.effect_controls
        self.dialog = self.controls.layers
        self.rows = self.dialog.objects
        self.bottom = Effect("fire", 190, 100, 255, 165, True)
        self.hidden = Effect("mental", 190, 100, 250, 160)
        self.top = Effect("water", 120, 25, 260, 175, True)
        self.original = self.bottom, self.hidden, self.top
        self.drag(QPoint(2, 2), QPoint(199, 199))
        self.fog = self.view.frame.copy()
        self.view.set_map(self.view.source, mask=self.fog, tool=Tool.CELLS, effects=self.original)
        self.host.effects_button.click()
        self.app.processEvents()

    def show_list(self):
        self.controls.layers_button.click()
        self.app.processEvents()
        self.assertTrue(self.dialog.isVisible())

    def position(self, row):
        return self.rows.visualItemRect(self.rows.item(row)).center()

    def handle(self, row):
        return QPoint(self.rows.viewport().width() - 16, self.position(row).y())

    def move(self, source, target, *, cancel=False):
        before = self.layer.elements
        QTest.mousePress(self.rows.viewport(), Qt.LeftButton, pos=self.handle(source))
        QTest.mouseMove(self.rows.viewport(), self.position(target))
        self.assertEqual(self.layer.elements, before)
        if cancel:
            QTest.keyClick(self.rows, Qt.Key_Escape)
        QTest.mouseRelease(self.rows.viewport(), Qt.LeftButton, pos=self.position(target))
        self.app.processEvents()

    def public(self, *effects):
        frame = self.fog.copy()
        with QPainter(frame) as painter:
            painter.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            for item in effects:
                paint_effect(painter, item)
        self.assertEqual(self.host.preview.frame, frame)
        self.assertEqual(self.players.frame, frame)
        self.assertEqual(frame.copy(200, 0, 200, 200), self.fog.copy(200, 0, 200, 200))
        self.assertEqual(self.view.frame, self.fog)
        return frame

    def reopen(self):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertTrue(self.host.blackout.isChecked())
        self.check_black()

    def test_drag_up_down_changes_only_stacking_and_undo_is_one_step(self):
        self.show_list()
        self.assertIn("Вода", self.rows.item(0).text())
        self.assertIn("Огонь", self.rows.item(2).text())
        old = self.public(self.bottom, self.top)
        changes = QSignalSpy(self.layer.changed)
        self.move(2, 0)
        self.assertEqual(changes.count(), 1)
        self.assertEqual(self.layer.elements, (self.hidden, self.top, self.bottom))
        self.assertEqual(self.layer.selected, self.bottom)
        self.assertEqual(self.rows.currentRow(), 0)
        self.assertIn("Огонь", self.rows.item(0).text())
        self.assertNotEqual(self.public(self.top, self.bottom), old)
        self.assertEqual(self.layer._pick(QPointF(180, 90)), 2)
        self.undo(self.rows)
        self.assertEqual(self.layer.elements, self.original)
        self.assertEqual(self.layer.selected, self.bottom)
        self.assertEqual(self.rows.currentRow(), 2)
        self.assertFalse(self.host.undo_button.isEnabled())
        self.public(self.bottom, self.top)
        self.move(0, 2)
        self.assertEqual(self.layer.elements, (self.top, self.bottom, self.hidden))
        self.public(self.top, self.bottom)
        self.undo(self.rows)
        self.assertEqual(self.layer.elements, self.original)

    def test_cancel_drag_and_switch_tool_do_not_write_or_publish(self):
        self.show_list()
        events = QSignalSpy(self.layer.changed)
        self.move(0, 2, cancel=True)
        self.assertEqual(self.layer.elements, self.original)
        self.assertEqual(events.count(), 0)
        self.assertTrue(self.dialog.isVisible())
        self.host.cells_button.click()
        self.assertFalse(self.dialog.isVisible())
        self.assertFalse(self.host.undo_button.isEnabled())

    def test_selecting_the_highlighted_row_does_not_place_another_copy(self):
        self.controls.tools["fire"].click()
        self.click(pos=QPoint(60, 75))
        self.show_list()
        self.assertEqual(self.rows.currentRow(), 0)
        QTest.mouseClick(self.rows.viewport(), Qt.LeftButton, pos=self.position(0))
        self.dialog.close()
        self.app.processEvents()
        self.assertEqual(self.layer.mode, "select")
        self.drag(QPoint(60, 75), QPoint(80, 85))
        self.assertEqual(len(self.layer.elements), 4)
        self.assertEqual(self.layer.selected.x, 80)

    def test_drag_scrolls_to_an_offscreen_row_and_undo_follows_selection(self):
        stack = tuple(replace(self.bottom, visible=False, x=i+50, x2=i+115) for i in range(16))
        self.view.set_map(self.view.source, mask=self.fog, tool=Tool.CELLS, effects=stack)
        self.host.effects_button.click()
        self.layer.select(len(stack) - 1)
        self.show_list()
        viewport = self.rows.viewport()
        end = QPoint(85, viewport.height() - 4)
        self.assertFalse(viewport.rect().contains(self.position(15)))
        QTest.mousePress(viewport, Qt.LeftButton, pos=self.handle(0))
        QTest.mouseMove(viewport, end)
        self.assertTrue(self.rows.scroll_timer.isActive())
        for _ in stack:
            self.rows.scroll_timer.timeout.emit()
        self.assertEqual(self.layer.elements, stack)
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=end)
        self.app.processEvents()
        self.assertEqual(self.layer.elements, stack[-1:] + stack[:-1])
        self.assertTrue(viewport.rect().contains(self.position(15)))
        self.undo(self.rows)
        self.assertEqual(self.layer.elements, stack)
        self.assertTrue(viewport.rect().contains(self.position(0)))

    def test_legacy_order_manual_auto_and_blackout(self):
        self.assertTrue(self.host.write_session(self.file))
        legacy = self.file.read_bytes()
        records = json.loads(legacy.split(b'\n', 1)[0])['effects']
        self.assertEqual([r[0] for r in records], ["fire", "mental", "water"])
        self.assertTrue(all(len(r) == 6 for r in records))
        self.host.blackout.click()
        self.show_list()
        self.move(2, 0)
        self.check_black()
        self.assertEqual(self.file.read_bytes(), legacy)
        prepared = self.host.preview.frame.copy()
        expected = self.layer.elements
        self.assertTrue(self.host.write_session(self.file))
        self.reopen()
        self.assertEqual(self.layer.elements, expected)
        self.assertEqual(self.host.preview.frame, prepared)
        self.host.save_mode = "auto"
        self.host.write_session(self.file)
        self.host.effects_button.click()
        self.show_list()
        self.move(0, 2)
        self.assertTrue(self.host._autosave.isActive())
        self.host.flush_autosave()
        self.assertEqual(Session.read(self.file).effects, self.original)
        self.check_black()

    def test_all_schools_distinct_private_recoverable_and_independent(self):
        palette = self.controls.palette
        self.assertEqual(len(palette.schools), 8)
        self.assertEqual(set(palette.tools), set(EFFECT_MODES))
        before = self.players.frame.copy()
        symbols = []
        for i, school in enumerate(SCHOOLS):
            self.controls.palette_button.click()
            self.app.processEvents()
            self.assertTrue(palette.catalogue.isVisible())
            palette.tools["runes"].click()
            self.app.processEvents()
            self.assertTrue(palette.variants.isVisible())
            palette.schools[school].click()
            self.app.processEvents()
            self.assertFalse(palette.isVisible())
            a = QPoint(5 + (i % 4) * 90, 5 + (i // 4) * 95)
            self.drag(a, a + QPoint(85, 75))
            rune = self.layer.selected
            self.assertEqual(rune.school, school)
            self.assertFalse(rune.visible)
            self.assertEqual(self.players.frame, before)
            self.assertEqual(self.host.preview.frame, before)
            self.assertEqual(effect_bounds(rune).size().toTuple(), (75, 75))
            icon = palette.schools[school].icon().pixmap(48, 48).toImage()
            self.assertEqual(icon.pixelColor(0, 0).alpha(), 0)
            alpha = icon.convertToFormat(QImage.Format_Alpha8)
            self.assertNotIn(alpha, symbols)
            symbols.append(alpha)
        self.controls.show_all.click()
        self.assertNotEqual(self.public(self.bottom, self.hidden, self.top,
                                        *self.layer.elements[3:]), before)
        saved = self.layer.elements
        self.assertTrue(self.host.write_session(self.file))
        self.reopen()
        self.assertEqual(self.layer.elements, saved)
        self.assertEqual([e.school for e in saved[3:]], list(SCHOOLS))
        self.host.effects_button.click()
        self.show_list()
        for i, school in enumerate(reversed(SCHOOLS)):
            self.assertIn(SCHOOLS[school], self.rows.item(i).text())

    def test_session_rejects_bad_variants(self):
        self.host.write_session(self.file)
        header, mask = self.file.read_bytes().split(b'\n', 1)
        data = json.loads(header)
        for kind, variant in (("runes", []), ("runes", ["unknown"]), ("runes", [True]),
                              ("runes", [[]]), ("fire", ["necromancy"])):
            data["effects"] = [[kind, 5, 5, 65, 65, True] + variant]
            self.file.write_bytes(json.dumps(data).encode() + b'\n' + mask)
            with self.assertRaises(ValueError):
                Session.read(self.file)
