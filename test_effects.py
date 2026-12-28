"""The host's objects are editable independently of the player mask."""

import json
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from effects import EFFECT_MODES, EFFECT_NAMES, effect_bounds
from session import Session, ViewState
from test_app import GridTestCase


class EffectTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)
        self.players.resize(400, 200)
        self.app.processEvents()
        self.layer = self.view.effects
        self.controls = self.host.effect_controls
        self.file = self.path.with_suffix(".fow")

    def choose(self, kind):
        if not self.layer.active:
            self.host.effects_button.click()
        self.assertTrue(self.controls.isVisible())
        self.controls.tools[kind].click()
        if kind == "runes":
            self.controls.palette.schools["evocation"].click()
        self.assertEqual(self.layer.mode, kind)

    def wheel(self, delta):
        pos = QPointF(180, 80)
        event = QWheelEvent(pos, QPointF(self.view.mapToGlobal(pos.toPoint())), QPoint(),
                            QPoint(0, delta), Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False)
        self.app.sendEvent(self.view, event)

    def public(self):
        self.app.processEvents()
        return self.preview_screen(), self.screen()

    def reopen(self):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertTrue(self.host.blackout.isChecked())
        self.check_black()

    def test_every_illustration_is_private_until_published_and_masked_per_pixel(self):
        self.drag(QPoint(5, 5), QPoint(199, 199))
        base = self.view.frame.copy()
        hidden = self.public()
        self.assertEqual(len(EFFECT_NAMES), 28)
        self.choose('select')
        host_before = self.view.grab().toImage()
        for kind, mode in EFFECT_MODES.items():
            with self.subTest(kind=kind):
                self.choose(kind)
                if mode == "item":
                    self.click(pos=QPoint(199, 100))
                else:
                    self.drag(QPoint(280, 145), QPoint(120, 55))
                self.assertEqual(len(self.layer.elements), 1)
                self.assertFalse(self.layer.selected.visible)
                self.assertNotEqual(self.view.grab().toImage(), host_before)
                self.assertEqual(self.public(), hidden)
                self.controls.visibility.click()
                prepared = self.host.preview.frame
                self.assertNotEqual(prepared, base)
                self.assertEqual(prepared, self.players.frame)
                self.assertEqual(prepared.copy(200, 0, 200, 200), base.copy(200, 0, 200, 200))
                self.assertEqual(prepared.convertToFormat(QImage.Format_Alpha8),
                                 base.convertToFormat(QImage.Format_Alpha8))
                self.assertEqual(self.view.frame, base)
                self.controls.visibility.click()
                self.assertEqual(self.public(), hidden)
                self.controls.delete_button.click()
                self.assertFalse(self.layer.elements)

    def test_select_resize_and_delete_share_timeline_with_fog(self):
        self.click(pos=QPoint(125, 75))
        self.choose("fire")
        self.click(pos=QPoint(125, 75))
        before = self.layer.elements
        self.click(pos=QPoint(275, 125))
        self.choose("select")
        self.click(pos=QPoint(125, 75))
        self.assertEqual(self.layer.index, 0)
        self.choose("resize")
        camera = ViewState.capture(self.view.camera)
        self.wheel(120)
        self.assertEqual(camera, ViewState.capture(self.view.camera))
        self.assertGreater(effect_bounds(self.layer.selected).width(), effect_bounds(before[0]).width())
        self.assertEqual(effect_bounds(self.layer.selected).center(), QPointF(125, 75))
        enlarged = self.layer.elements
        self.controls.delete_button.click()
        self.assertEqual(self.layer.elements, enlarged[1:])
        self.wheel(120)
        self.assertEqual(camera, ViewState.capture(self.view.camera))
        self.undo()
        self.assertEqual(self.layer.elements, enlarged)
        self.undo()
        self.assertEqual(self.layer.elements[0], before[0])
        self.undo()
        self.assertEqual(self.layer.elements, before)
        self.undo()
        self.assertEqual(self.layer.elements, ())
        self.expect_rect(QRect(100, 50, 50, 50))
        self.undo()
        self.check_black()
        self.assertFalse(self.host.undo_button.isEnabled())
        self.choose('select')
        self.wheel(120)
        self.assertGreater(self.view.camera.steps, 0)

    def test_cancel_drag_and_place_on_rotated_zoomed_camera(self):
        self.choose("ice_wall")
        QTest.mousePress(self.view, Qt.LeftButton, pos=QPoint(30, 30))
        QTest.mouseMove(self.view, QPoint(120, 120))
        QTest.keyClick(self.view, Qt.Key_Escape)
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=QPoint(120, 120))
        self.assertFalse(self.layer.elements)
        self.assertFalse(self.layer.active)
        self.host.host_zoom.turn_right.click()
        for _ in range(9):
            self.host.host_zoom.plus.click()
        self.drag(QPoint(200,100), QPoint(160,140), Qt.MiddleButton)
        self.choose("body")
        self.click(pos=QPoint(40, 100))
        self.assertAlmostEqual(self.layer.selected.x, 190)
        self.assertAlmostEqual(self.layer.selected.y, 130)
        self.choose("crack")
        self.drag(QPoint(280,20),QPoint(40,100))
        self.assertAlmostEqual(self.layer.selected.x, 170)
        self.assertAlmostEqual(self.layer.selected.y2, 130)
        self.expect_rect(QRect())
        self.check_black()

    def test_bulk_commands_undo_fog_return_and_blackout(self):
        self.choose("rubble")
        self.click(pos=QPoint(125, 75))
        self.choose("ritual")
        self.drag(QPoint(213, 55), QPoint(334, 141))
        self.controls.show_all.click()
        self.assertTrue(all(e.visible for e in self.layer.elements))
        self.check_black()
        self.host.cells_button.click()
        self.drag(QPoint(20,20),QPoint(355,170))
        self.assertNotEqual(self.players.frame, self.view.frame)
        self.host.effects_button.click()
        self.controls.hide_all.click()
        self.assertTrue(all(not e.visible for e in self.layer.elements))
        self.assertEqual(self.players.frame, self.view.frame)
        self.undo()
        self.assertNotEqual(self.players.frame, self.view.frame)
        self.host.blackout.click()
        self.controls.hide_all.click()
        self.host.compare_button.click()
        self.assertEqual(self.host.compare_status.text(), "Нет изменений")
        self.check_black()
        self.controls.show_all.click()
        self.assertNotEqual(self.host.preview.frame, self.view.frame)
        self.check_black()
        self.host.blackout.click()
        self.assertEqual(self.host.preview.frame, self.players.frame)
        self.host.reset.click()
        self.check_black()
        self.assertTrue(all(e.visible for e in self.layer.elements))
        self.undo()
        self.assertNotEqual(self.players.frame, self.view.frame)

    def test_full_layer_round_trip_manual_auto_and_copy(self):
        self.drag(QPoint(1,1),QPoint(399,199))
        for i, (kind, mode) in enumerate(EFFECT_MODES.items()):
            self.choose(kind)
            if mode == "item":
                self.click(pos=QPoint(40 + i % 8 * 45, 95))
                self.choose("resize")
                self.wheel(240)
            else:
                self.drag(QPoint(349, 72), QPoint(216, 125))
            if i % 2:
                self.controls.visibility.click()
        saved = self.layer.elements
        self.assertEqual([e.kind for e in saved], list(EFFECT_MODES))
        frame = self.host.preview.frame.copy()
        self.assertTrue(self.host.write_session(self.file))
        data = self.file.read_bytes()
        self.controls.hide_all.click()
        copy = self.path.with_name("copy.fow")
        self.assertTrue(self.host.write_session(copy, copy=True))
        self.assertTrue(all(not e.visible for e in Session.read(copy).effects))
        self.assertEqual(self.file.read_bytes(), data)
        self.reopen()
        self.assertEqual(self.layer.elements, saved)
        self.assertEqual(self.host.preview.frame, frame)
        self.assertFalse(self.host.undo_button.isEnabled())
        self.host.save_mode = "auto"
        self.host.write_session(self.file)
        self.choose("select")
        self.controls.show_all.click()
        self.assertTrue(self.host._autosave.isActive())
        self.host.flush_autosave()
        self.assertEqual(Session.read(self.file).effects, self.layer.elements)
        self.reopen()
        self.assertTrue(all(e.visible for e in self.layer.elements))
        self.select(self.path)
        self.assertFalse(self.layer.elements)

    def test_maximum_item_size_at_fractional_position_survives_reload(self):
        self.choose("fire")
        # After zoom, a valid radius can round up when the origin is subtracted.
        self.layer.press(QPointF(56.1, 72.3))
        self.choose("resize")
        self.wheel(2880)
        self.assertEqual(self.layer.selected.x2, 56.1 + 200)
        self.assertTrue(self.host.write_session(self.file))
        self.assertEqual(Session.read(self.file).effects, self.layer.elements)

    def test_malformed_visibility_cannot_publish(self):
        self.choose("fire")
        self.click(pos=QPoint(80, 80))
        self.host.write_session(self.file)
        header, mask = self.file.read_bytes().split(b'\n', 1)
        meta = json.loads(header)
        meta["effects"][0][-1] = "false"
        self.file.write_bytes(json.dumps(meta).encode() + b'\n' + mask)
        with self.assertRaises(ValueError):
            Session.read(self.file)
