"""Independent rotation of the host map and the shared player view."""

import unittest

from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QWheelEvent
from PySide6.QtTest import QTest

from exits import EXIT_TYPES
from test_app import GridTestCase


class RotationTests(GridTestCase):
    LEFT, RIGHT, RESET = range(3)

    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)
        self.players.resize(400, 200)
        self.app.processEvents()

    def turn(self, command, degrees):
        bar = self.host.host_zoom
        (bar.turn_left, bar.turn_right, bar.reset_turn)[command].click()
        self.app.processEvents()
        self.assertEqual(self.view.camera.rotation, degrees)

    def public(self):
        return self.preview_screen(), self.screen()

    def test_turns_and_reset_rotate_only_the_host_and_preserve_png_and_fog(self):
        for bar in (self.host.host_zoom, self.host.player_zoom):
            self.assertEqual(bar.turn_left.text(), "↶")
            self.assertEqual(bar.turn_right.text(), "↷")
            self.assertIn("Сбросить поворот", bar.reset_turn.toolTip())
        png, source = self.path.read_bytes(), self.view.source.copy()
        self.click(pos=QPoint(75, 25))
        self.host.cells_button.click()  # Remove the pointer overlay.
        self.host.player_zoom.plus.click()
        frame, public = self.view.frame.copy(), self.public()
        # At 90° the fitted 400×200 PNG occupies [150,250) × [0,200).
        for command, degrees, x, y in (
            (self.RIGHT, 90, 237, 37), (self.RIGHT, 180, 325, 175),
            (self.RIGHT, 270, 162, 162), (self.RESET, 0, 75, 25),
            (self.LEFT, 270, 162, 162), (self.RESET, 0, 75, 25),
        ):
            with self.subTest(rotation=degrees):
                self.turn(command, degrees)
                host = self.view.grab().toImage()
                dpr = host.devicePixelRatio()
                self.assertEqual(host.pixelColor(int(x * dpr), int(y * dpr)), QColor("cyan"))
                self.assertEqual(self.view.frame, frame)
                self.assertEqual(self.public(), public)
        self.assertEqual(self.view.source, source)
        self.assertEqual(self.path.read_bytes(), png)
        self.undo()
        self.check_black()

    def test_player_rotations_turn_only_the_prepared_view_and_its_public_exit(self):
        # A 400x200 player window displays a turned 200x400 map with scale 0.5.
        bar = self.host.player_zoom
        self.click(pos=QPoint(175, 75))
        self.host.exit_actions["public"].trigger()
        self.click(pos=QPoint(175, 51))
        self.host.exit_actions["private"].trigger()
        self.click(pos=QPoint(175, 99))
        self.host.cells_button.click()
        host_image = self.view.grab().toImage()
        original = self.public()
        bar.turn_right.click()
        self.assertEqual(self.players.camera.rotation, 90)
        self.assertEqual(self.color_at(212, 87), Qt.cyan)
        self.assertEqual(self.color_at(175, 75), Qt.black)
        self.assertEqual(self.color_at(222, 87).name(), EXIT_TYPES["public"][1])
        self.assertEqual(self.color_at(202, 87), Qt.cyan)
        self.assertEqual(self.view.grab().toImage(), host_image)
        self.assertNotEqual(self.preview_screen(), original[0])
        bar.turn_left.click()
        self.assertEqual(self.public(), original)
        bar.turn_left.click()
        self.assertEqual(self.color_at(187, 112), Qt.cyan)
        self.assertEqual(self.view.grab().toImage(), host_image)
        bar.reset_turn.click()
        self.assertEqual(self.public(), original)
        self.expect_rect(QRect(150, 50, 50, 50))

    def test_turn_zoom_pan_and_reset_during_blackout(self):
        preview, bar = self.host.preview, self.host.player_zoom
        self.players.resize(preview.size())
        self.click(pos=QPoint(175, 75))
        live = self.screen()
        self.host.blackout.click()
        bar.turn_left.click()
        turned = self.preview_screen()
        self.assertNotEqual(turned, live)
        self.check_black()
        for _ in range(6):
            bar.plus.click()
        zoomed = self.preview_screen()
        self.assertNotEqual(turned, zoomed)
        start = preview.rect().center()
        end = start + QPoint(12, -15)
        QTest.mousePress(preview, Qt.LeftButton, pos=start)
        QTest.mouseMove(preview, end)
        QTest.mouseRelease(preview, Qt.LeftButton, pos=end)
        prepared = self.preview_screen()
        self.assertNotEqual(zoomed, prepared)
        self.assertEqual(self.view.camera.rotation, 0)
        self.assertEqual(self.view.camera.steps, 0)
        self.check_black()
        self.host.blackout.click()
        self.assertEqual(self.screen(), prepared)
        self.turn(self.RIGHT, 90)
        self.assertEqual(self.public(), (prepared, prepared))
        bar.fit.click()
        self.assertEqual(self.public(), (turned, turned))
        bar.reset_turn.click()
        self.assertEqual(self.public(), (live, live))
        self.assertEqual(self.view.camera.rotation, 90)

    def test_matching_player_and_host_turns_reveal_the_same_cell(self):
        self.host.player_zoom.turn_right.click()
        self.turn(self.RIGHT, 90)
        self.click(pos=QPoint(237, 37))
        self.assertEqual(self.color_at(237, 37), Qt.cyan)
        self.assertEqual(self.color_at(75, 25), Qt.black)
        self.turn(self.LEFT, 0)
        self.click(Qt.RightButton, QPoint(75, 25))
        self.check_black()
        self.undo()
        self.assertEqual(self.color_at(237, 37), Qt.cyan)

    def test_rotated_click_and_rectangle_reveal_original_cells_to_players(self):
        # Right: (250-y/2, x/2). Left: (150+y/2, 200-x/2).
        for command, degrees, point, start, end in (
            (self.RIGHT, 90, (237, 37), (220, 30), (180, 90)),
            (self.LEFT, 270, (162, 162), (180, 170), (220, 110)),
        ):
            with self.subTest(rotation=degrees):
                self.turn(command, degrees)
                self.click(pos=QPoint(120, 70))  # The margin is not part of the map.
                self.expect_rect(QRect())
                self.click(pos=QPoint(*point))
                self.expect_rect(QRect(50, 0, 50, 50))
                self.assertEqual(self.color_at(75, 25), QColor("cyan"))
                self.assertEqual(self.color_at(*point), QColor("black"))
                self.undo()
                self.drag(QPoint(*start), QPoint(*end))
                self.expect_rect(QRect(50, 50, 150, 100))
                self.undo()
                self.turn(self.RESET, 0)

    def zoom_pan(self, command, degrees):
        self.view.adjust_grid(step=20)
        self.turn(command, degrees)
        for _ in range(9):
            self.host.host_zoom.plus.click()
        self.drag(QPoint(200, 100), QPoint(160, 140), Qt.MiddleButton)
        # 8× relative to a half-scale fit. PNG (200,100) now maps to (160,140).
        # Both rotated axes are larger than the viewport, so neither pan is clamped.

    def test_zoomed_panned_cells_and_reverse_drag_in_both_orientations(self):
        for command, degrees, x in ((self.RIGHT, 90, 180), (self.LEFT, 270, 200)):
            with self.subTest(rotation=degrees):
                self.zoom_pan(command, degrees)
                self.click(pos=QPoint(40, 100))
                self.expect_rect(QRect(x, 120 if degrees == 90 else 60, 20, 20))
                self.undo()
                self.drag(QPoint(280, 20), QPoint(40, 100))
                self.expect_rect(QRect(x - 20 if degrees == 90 else x, 60, 40, 80))
                self.undo()
                self.host.host_zoom.fit.click()
                self.turn(self.RESET, 0)

    def test_ruler_and_brush_hit_original_points_after_zoom_and_pan(self):
        self.zoom_pan(self.RIGHT, 90)
        self.host.ruler_button.click()
        self.click(pos=QPoint(40, 100))  # (190,130) in the PNG
        self.click(pos=QPoint(280, 20))  # (170,70) in the PNG
        ruler = self.view.ruler
        self.assertEqual((ruler.start, ruler.end, ruler.distance), ((9, 6), (8, 3), 3))
        self.assertEqual(ruler.label, "3 клетки · 15 футов · 4,57 м")
        self.check_black()
        self.host.brush_button.click()
        self.host.slider.setValue(5)
        self.click(pos=QPoint(40, 100))
        self.assertEqual(self.color_at(190, 130), QColor("cyan"))
        self.assertEqual(self.color_at(198, 130), QColor("black"))
        self.click(Qt.RightButton, QPoint(40, 100))
        self.check_black()

    def test_mixed_measurement_is_private_after_rotation_zoom_and_pan(self):
        for command, angle, start, end in (
            (self.RIGHT, 90, (10, 6), (8, 3)),
            (self.LEFT, 270, (9, 3), (11, 6)),
        ):
            with self.subTest(angle=angle):
                self.zoom_pan(command, angle)
                self.click(pos=QPoint(40, 180))
                public = self.public()
                self.host.ruler_button.click()
                self.click(pos=QPoint(40, 180))
                self.click(pos=QPoint(280, 20))
                ruler = self.view.ruler
                self.assertEqual((ruler.start, ruler.end), (start, end))
                self.assertEqual(ruler.label, "3 клетки · 20 футов · 6,10 м")
                self.assertEqual(self.public(), public)
                QTest.keyClick(self.view, Qt.Key_Escape)
                self.undo()
                self.host.host_zoom.fit.click()
                self.turn(self.RESET, 0)

    def test_wheel_preserves_cursor_anchor_on_rotated_map(self):
        self.zoom_pan(self.LEFT, 270)
        pos = QPoint(40, 100)  # (210,70) before and after wheel magnification
        wheel = QWheelEvent(QPointF(pos), QPointF(self.view.mapToGlobal(pos)),
                            QPoint(), QPoint(0, 360), Qt.NoButton, Qt.NoModifier,
                            Qt.ScrollUpdate, False)
        self.app.sendEvent(self.view, wheel)
        self.assertAlmostEqual(self.view.camera.zoom, 16)
        self.host.brush_button.click()
        self.host.slider.setValue(2)
        self.click(pos=pos)
        self.assertEqual(self.color_at(210, 70), QColor("cyan"))
        self.assertEqual(self.color_at(213, 70), QColor("black"))


if __name__ == "__main__":
    unittest.main()
