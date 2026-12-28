"""Both brush shapes share the size, mask and stroke undo."""

import unittest

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest

from test_app import GridTestCase


class BrushShapeTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.host.brush_button.click()
        self.host.slider.setValue(10)

    def test_shared_size_and_square_stamp(self):
        self.assertEqual(self.host.brush_shape.currentText(), "Круглая")
        self.assertEqual(self.view.diameter, 20)
        self.click(pos=QPoint(80, 80))
        self.assertEqual(self.view.frame.pixelColor(71, 71).alpha(), 0)
        self.assertEqual(self.view.frame.pixelColor(80, 80).alpha(), 255)
        self.undo()
        self.host.brush_shape.setCurrentIndex(1)
        self.assertEqual(self.host.brush_shape.currentText(), "Квадратная")
        self.assertEqual(self.view.diameter, 20)
        self.click(pos=QPoint(80, 80))
        self.expect_rect(QRect(70, 70, 20, 20))
        self.click(Qt.RightButton, QPoint(80, 80))
        self.expect_rect(QRect())
        self.undo()
        self.expect_rect(QRect(70, 70, 20, 20))
        self.host.slider.setValue(16)
        self.host.brush_shape.setCurrentIndex(0)
        self.assertEqual(self.view.diameter, 32)

    def test_square_fast_diagonal_is_continuous_and_undo_is_one_action(self):
        self.host.brush_shape.setCurrentIndex(1)
        for start, end in ((QPoint(30, 30), QPoint(170, 170)),
                           (QPoint(170, 30), QPoint(30, 170))):
            self.drag(start, end)
            for t in range(141):
                x, y = start.x() + (1 if end.x() > start.x() else -1) * t, start.y()+t
                for dx in (-9, 9):
                    for dy in (-9, 9):
                        self.assertEqual(self.view.frame.pixelColor(x+dx, y+dy).alpha(), 255)
            before = self.view.frame.copy()
            self.drag(end, start, Qt.RightButton)
            self.expect_rect(QRect())
            self.undo()
            self.assertEqual(self.view.frame, before)
            self.undo()
            self.expect_rect(QRect())
            self.assertFalse(self.host.undo_button.isEnabled())

    def test_rotated_zoomed_square_is_centered_and_clipped_to_png(self):
        self.host.brush_shape.setCurrentIndex(1)
        self.click(pos=QPoint(2,3))
        self.expect_rect(QRect(0,0,12,13))
        self.undo()
        self.host.turn_host(90)
        for _ in range(9):
            self.host.host_zoom.plus.click()
        self.drag(QPoint(200, 100), QPoint(160, 140), Qt.MiddleButton)
        QTest.mouseClick(self.view, Qt.LeftButton, pos=QPoint(40, 100))
        self.expect_rect(QRect(180,120,20,20))
        self.check_square_on_players()

    def check_square_on_players(self):
        self.players.resize(400, 200)
        self.app.processEvents()
        self.assertEqual(self.color_at(181,121), Qt.cyan)
        self.assertEqual(self.color_at(179,119), Qt.black)
