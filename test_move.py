"""Drag existing effects in PNG space without exposing unfinished gestures."""

from dataclasses import replace
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QFileDialog

from effects import EFFECT_MODES, Effect
from session import Session
from test_app import GridTestCase


class MoveTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.layer = self.view.effects
        self.controls = self.host.effect_controls
        self.file = self.path.with_suffix(".fow")

    def start(self, *effects):
        self.view.set_map(self.view.source, effects=effects)
        self.host.effects_button.click()
        self.assertEqual(self.layer.mode, "select")
        self.assertTrue(self.layer.active)

    def test_move_each_kind_from_off_center_and_undo_once(self):
        other = Effect("body", 360, 40, 380, 60)
        for i, (kind, mode) in enumerate(EFFECT_MODES.items()):
            with self.subTest(kind=kind):
                points = (140, 90, 170, 120) if mode == "item" else (220, 130, 60, 50)
                item = Effect(kind, *points, visible=bool(i % 2))
                self.start(item, other)
                changes = QSignalSpy(self.layer.changed)
                self.drag(QPoint(120, 80), QPoint(190, 120))
                moved = replace(item, x=item.x+70, y=item.y+40, x2=item.x2+70, y2=item.y2+40)
                self.assertEqual(self.layer.elements, (moved, other))
                self.assertEqual(self.controls.layers.objects.currentRow(), 1)
                self.assertEqual(changes.count(), 1)
                self.undo()
                self.assertEqual(self.layer.elements, (item, other))
                self.assertFalse(self.host.undo_button.isEnabled())

    def test_drag_preview_is_host_only_until_release_and_fog_still_applies(self):
        self.view.adjust_grid(step=50)
        self.drag(QPoint(1, 1), QPoint(199, 199))
        fog = self.view.frame.copy()
        self.host.effects_button.click()
        self.controls.tools["fire"].click()
        self.click(pos=QPoint(80, 80))
        self.controls.visibility.click()
        self.controls.tools["select"].click()
        original = self.layer.elements
        public = self.players.frame.copy()
        self.assertNotEqual(public, fog)
        before = self.view.grab().toImage()
        QTest.mousePress(self.view, Qt.LeftButton, pos=QPoint(80, 80))
        for x in (100, 150, 200, 300):
            QTest.mouseMove(self.view, QPoint(x, 100))
        preview = self.view.grab().toImage()
        self.assertNotEqual(preview, before)
        self.assertEqual(self.layer.elements, original)
        self.assertEqual(self.host.preview.frame, public)
        self.assertEqual(self.players.frame, public)
        self.assertTrue(self.host.write_session(self.file, copy=True))
        self.assertEqual(Session.read(self.file).effects, original)
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=QPoint(300, 100))
        self.assertEqual(self.view.grab().toImage(), preview)
        self.assertEqual(self.view.frame, fog)
        self.assertEqual(self.players.frame, fog)
        self.assertTrue(self.layer.selected.visible)
        self.undo()
        self.assertEqual(self.layer.elements, original)
        self.assertEqual(self.players.frame, public)

    def test_drag_an_overlapped_object_from_the_list_and_click_the_top_object(self):
        bottom = Effect("fire", 80, 80, 100, 100)
        top = Effect("mist", 40, 40, 120, 120, True)
        self.start(bottom, top)
        self.controls.layers_button.click()
        objects = self.controls.layers.objects
        self.app.processEvents()
        QTest.mouseClick(objects.viewport(), Qt.LeftButton, pos=objects.visualItemRect(objects.item(1)).center())
        self.controls.layers.close()
        self.app.processEvents()
        self.assertEqual(self.app.activeWindow(), self.host)
        self.drag(QPoint(80, 80), QPoint(220, 100))
        self.assertEqual(self.layer.elements, (Effect("fire", 220, 100, 240, 120), top))
        self.undo()
        self.assertEqual(self.layer.selected, bottom)
        self.click(pos=QPoint(80, 80))
        self.assertEqual(self.layer.selected, top)
        self.assertFalse(self.host.undo_button.isEnabled())

    def test_click_empty_drag_resize_and_escape_create_no_move(self):
        item = Effect("fire", 80, 80, 100, 100, True)
        self.start(item)
        start, end = QPoint(80, 80), QPoint(220, 100)
        self.click(pos=start)
        self.assertEqual(self.layer.selected, item)
        self.drag(end, start)
        self.assertIsNone(self.layer.selected)
        self.controls.tools["resize"].click()
        self.drag(start, end)
        self.controls.tools["select"].click()
        QTest.mousePress(self.view, Qt.LeftButton, pos=start)
        QTest.mouseMove(self.view, end)
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=start)
        QTest.mousePress(self.view, Qt.LeftButton, pos=start)
        QTest.mouseMove(self.view, end)
        QTest.keyClick(self.view, Qt.Key_Escape)
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=end)
        self.assertFalse(self.layer.active)
        self.assertIsNone(self.layer.draft)
        self.assertEqual(self.layer.elements, (item,))
        self.assertFalse(self.host.undo_button.isEnabled())

    def test_reversed_endpoints_stop_together_at_each_png_edge(self):
        for kind in ("crack", "mist", "ritual"):
            with self.subTest(kind=kind):
                self.start(Effect(kind, 230, 120, 70, 40))
                self.drag(QPoint(150, 80), QPoint(-20, 230))
                self.assertEqual(self.layer.selected, Effect(kind, 160, 200, 0, 120))
                self.drag(QPoint(80, 160), QPoint(500, -30))
                self.assertEqual(self.layer.selected, Effect(kind, 400, 80, 240, 0))
                self.assertTrue(self.host.write_session(self.file))
                self.assertEqual(Session.read(self.file).effects, self.layer.elements)

    def test_maximum_radius_at_fractional_center_still_loads_after_translation(self):
        self.start(Effect("body", 56.1, 72.3, 256.1, 272.3))
        self.layer.press(QPointF(56.1, 72.3))
        self.layer.drag(QPointF(10, 12.5), finish=True)
        self.assertTrue(self.host.write_session(self.file))
        self.assertEqual(Session.read(self.file).effects, (Effect("body", 10, 12.5, 210, 212.5),))
        self.drag(QPoint(30, 30), QPoint(-20, -40))
        self.assertEqual(self.layer.selected, Effect("body", 0, 0, 200, 200))

    def test_rotated_zoomed_and_panned_drag_uses_original_coordinates(self):
        self.start(Effect("rubble", 200, 125, 225, 150))
        self.host.host_zoom.turn_right.click()
        for _ in range(9):
            self.host.host_zoom.plus.click()
        self.drag(QPoint(200, 100), QPoint(160, 140), Qt.MiddleButton)
        self.drag(QPoint(40, 100), QPoint(280, 20))
        e = self.layer.selected
        for actual, expected in zip((e.x, e.y, e.x2, e.y2), (180, 65, 205, 90)):
            self.assertAlmostEqual(actual, expected)

    def test_manual_save_reopen_and_automatic_save_only_on_release(self):
        original = Effect("ice_wall", 40, 50, 180, 50, True)
        self.start(original)
        self.assertTrue(self.host.write_session(self.file))
        self.drag(QPoint(100, 50), QPoint(200, 100))
        moved = Effect("ice_wall", 140, 100, 280, 100, True)
        self.assertFalse(self.host._autosave.isActive())
        self.assertEqual(Session.read(self.file).effects, (original,))
        self.host.save_button.click()
        self.host.save_mode = "auto"
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
            self.host.open_session_button.click()
        self.assertEqual(self.layer.elements, (moved,))
        self.host.effects_button.click()
        self.drag(QPoint(200, 100), QPoint(100, 50))
        self.assertFalse(self.host._autosave.isActive())  # Reopened, not yet manually saved.
        self.host.save_button.click()
        QTest.mousePress(self.view, Qt.LeftButton, pos=QPoint(100, 50))
        QTest.mouseMove(self.view, QPoint(160, 60))
        self.assertFalse(self.host._autosave.isActive())
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=QPoint(200, 100))
        self.assertTrue(self.host._autosave.isActive())
        self.assertTrue(self.host.flush_autosave())
        self.assertEqual(Session.read(self.file).effects, (moved,))
        self.undo()
        self.assertTrue(self.host.flush_autosave())
        self.assertEqual(Session.read(self.file).effects, (original,))
