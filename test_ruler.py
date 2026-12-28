import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QFileDialog

from grid import Tool
from ruler import Ruler
from session import Session
from test_app import AppTestCase, GridTestCase


class RulerLabelTests(unittest.TestCase):
    def test_straight_diagonal_and_mixed_measurements_in_both_directions(self):
        for end, expected in (
            ((5, 0), "5 клеток · 25 футов · 7,62 м"),
            ((0, 11), "11 клеток · 55 футов · 16,76 м"),
            ((2, 2), "2 клетки · 15 футов · 4,57 м"),
            ((4, 4), "4 клетки · 30 футов · 9,14 м"),
            ((3, 2), "3 клетки · 20 футов · 6,10 м"),
            ((1, 3), "3 клетки · 15 футов · 4,57 м"),
            ((2, 6), "6 клеток · 35 футов · 10,67 м"),
        ):
            for start, finish in (((0, 0), end), (end, (0, 0))):
                with self.subTest(start=start, finish=finish):
                    ruler = Ruler()
                    ruler.click(start)
                    ruler.click(finish)
                    self.assertEqual(ruler.label, expected)

    def test_hover_recalculates_and_new_measurement_restarts_diagonals(self):
        ruler = Ruler()
        self.assertEqual(ruler.label, "")
        ruler.click((4, 1))
        ruler.hover((2, 3))
        self.assertEqual(ruler.label, "2 клетки · 15 футов · 4,57 м")
        ruler.hover((3, 2))
        self.assertEqual(ruler.label, "1 клетка · 5 футов · 1,52 м")
        ruler.click((1, 4))
        ruler.hover((4, 1))
        self.assertEqual(ruler.label, "3 клетки · 20 футов · 6,10 м")
        ruler.click((1, 4))
        self.assertEqual(ruler.label, "0 клеток · 0 футов · 0,00 м")
        ruler.click((2, 3))
        self.assertEqual(ruler.label, "1 клетка · 5 футов · 1,52 м")


class RulerAvailabilityTests(AppTestCase):
    def test_requires_explicit_grid_setup_for_each_png(self):
        button = self.host.ruler_button
        self.assertEqual(button.text(), "Линейка")
        self.assertTrue(button.isCheckable())
        self.assertFalse(button.isEnabled())
        self.load()
        self.assertFalse(button.isEnabled())
        self.host.cells_button.click()
        self.assertFalse(button.isEnabled())
        self.assertEqual(button.toolTip(), "Сначала настройте сетку")
        button.click()
        self.assertIsNone(self.view.ruler)

        self.host.grid_controls.step.setValue(32.5)
        self.assertTrue(button.isEnabled())
        button.click()
        self.click()
        self.assertIsNotNone(self.view.ruler.start)
        self.load("green")
        self.assertFalse(button.isEnabled())
        self.assertFalse(button.isChecked())
        self.assertIsNone(self.view.ruler)


class RulerTests(GridTestCase):
    def enable_ruler(self):
        button = self.host.ruler_button
        self.assertTrue(button.isEnabled())
        button.click()
        self.assertTrue(button.isChecked())
        self.assertIsNone(self.view.ruler.start)
        self.assertIsNone(self.view.ruler.distance)

    def hover(self, pos):
        # Target the host window so an overlapping player window cannot
        # intercept a simulated cursor move on a small virtual screen.
        QTest.mouseMove(self.host.windowHandle(), self.view.mapTo(self.host, pos))
        self.app.processEvents()

    def check_measurement(self, start, end, distance, *, fixed):
        ruler = self.view.ruler
        self.assertEqual(ruler.start, start)
        self.assertEqual(ruler.end, end)
        self.assertEqual(ruler.distance, distance)
        self.assertEqual(ruler.fixed, fixed)

    def test_completed_calibration_enables_ruler_even_at_default_pitch(self):
        self.settings.tools[Tool.MEASURE].click()
        self.click(pos=QPoint(15, 20))
        self.assertFalse(self.host.ruler_button.isEnabled())
        self.click(pos=QPoint(65, 20))
        self.assertEqual(self.view.grid.step, 50)
        self.enable_ruler()
        self.host.ruler_button.click()
        self.assertIsNone(self.view.ruler)

    def test_enter_accepts_default_grid_and_adjustment_clears_the_measurement(self):
        self.settings.step.setFocus()
        QTest.keyClick(self.settings.step, Qt.Key_Return)
        self.assertEqual(self.view.grid.step, 50)
        self.enable_ruler()
        self.click(pos=QPoint(55, 55))
        self.click(pos=QPoint(94, 98))
        self.check_measurement((1, 1), (1, 1), 0, fixed=True)
        self.assertEqual(self.view.ruler.label, "0 клеток · 0 футов · 0,00 м")
        self.settings.offset_y.setValue(8)
        self.assertIsNone(self.view.ruler)
        self.assertFalse(self.host.ruler_button.isChecked())
        self.check_black()

    def test_after_zoom_and_pan_both_clicks_snap_to_the_transformed_cells(self):
        self.view.adjust_grid(step=50)
        for _ in range(3):
            self.host.host_zoom.plus.click()
        self.drag(QPoint(200, 100), QPoint(240, 120), Qt.MiddleButton)
        self.enable_ruler()
        self.click(pos=QPoint(43, 24))
        self.click(pos=QPoint(339, 119))
        self.check_measurement((2, 1), (4, 1), 2, fixed=True)
        self.assertEqual(self.view.ruler.label, "2 клетки · 10 футов · 3,05 м")
        self.click(pos=QPoint(43, 24))
        self.click(pos=QPoint(144, 121))
        self.check_measurement((2, 1), (3, 2), 1, fixed=True)
        self.assertEqual(self.view.ruler.label, "1 клетка · 5 футов · 1,52 м")
        self.check_black()

    def test_live_distances_freeze_and_replace(self):
        self.view.adjust_grid(step=50)
        self.enable_ruler()
        self.click(pos=QPoint(75, 175))
        self.assertEqual(self.view.ruler.start, (1, 3))
        for pos, cell, distance in (
            (QPoint(99, 150), (1, 3), 0),
            (QPoint(125, 175), (2, 3), 1),
            (QPoint(25, 125), (0, 2), 1),
            (QPoint(75, 25), (1, 0), 3),
            (QPoint(225, 25), (4, 0), 3),
            (QPoint(125, 25), (2, 0), 3),
            (QPoint(325, 75), (6, 1), 5),
        ):
            with self.subTest(cell=cell):
                self.hover(pos)
                self.check_measurement((1, 3), cell, distance, fixed=False)

        self.click(pos=QPoint(375, 175))
        self.hover(QPoint(25, 25))
        self.check_measurement((1, 3), (7, 3), 6, fixed=True)
        self.click(pos=QPoint(375, 25))
        self.hover(QPoint(175, 125))
        self.check_measurement((7, 0), (3, 2), 4, fixed=False)
        self.assertFalse(self.host.undo_button.isEnabled())
        self.check_black()

    def test_partial_cells_and_exclusive_bounds_on_offset_fractional_grid(self):
        self.view.adjust_grid(step=30.25, x=-5, y=10, area=QRect(20, 15, 167, 90))
        self.enable_ruler()
        for outside in (QPoint(19, 20), QPoint(20, 14), QPoint(187, 30), QPoint(60, 105)):
            self.click(pos=outside)
            self.assertIsNone(self.view.ruler.start)
        self.click(pos=QPoint(20, 15))
        self.hover(QPoint(25, 40))
        self.check_measurement((0, 0), (1, 1), 1, fixed=False)
        self.click(pos=QPoint(187, 104))
        self.assertFalse(self.view.ruler.fixed)
        self.click(pos=QPoint(186, 104))
        self.check_measurement((0, 0), (6, 3), 6, fixed=True)

    def test_zoom_and_pan_between_clicks_keep_map_coordinates(self):
        self.view.adjust_grid(step=50)
        self.enable_ruler()
        self.click(pos=QPoint(125, 75))
        for _ in range(3):
            self.host.host_zoom.plus.click()
        self.drag(QPoint(200, 100), QPoint(240, 120), Qt.MiddleButton)
        # At 2x and an origin of (-160, -80), the PNG edge x=250 lies at x=340.
        self.hover(QPoint(339, 170))
        self.check_measurement((2, 1), (4, 2), 2, fixed=False)
        self.click(pos=QPoint(340, 170))
        self.host.host_zoom.fit.click()
        self.check_measurement((2, 1), (5, 2), 3, fixed=True)
        self.check_black()

    def test_only_host_paints_the_ruler_and_undo_keeps_fog_history(self):
        self.view.adjust_grid(step=50)
        self.drag(QPoint(25, 25), QPoint(125, 175))
        frame, live, preview = self.view.frame.copy(), self.screen(), self.preview_screen()
        changes = QSignalSpy(self.view.changed)
        self.enable_ruler()
        # Click low in each cell. The line should still cross the row of
        # centers at y=75, well away from both the cursor and the endpoints.
        strip = QRect(160, 70, 30, 10)
        before = self.view.grab(strip).toImage()
        end = QPoint(348, 95)
        self.click(pos=QPoint(52, 95))
        self.hover(end)
        for fixed in (False, True):
            if fixed:
                self.click(pos=end)
            self.check_measurement((1, 1), (6, 1), 5, fixed=fixed)
            self.assertNotEqual(self.view.grab(strip).toImage(), before)
            self.assertEqual(self.screen(), live)
            self.assertEqual(self.preview_screen(), preview)
            self.assertEqual(self.view.frame, frame)
        self.click(Qt.RightButton, QPoint(75, 75))
        self.assertEqual(changes.count(), 0)
        self.assertEqual(self.view.frame, frame)
        QTest.keyClick(self.view, Qt.Key_Escape)
        self.assertIsNone(self.view.ruler)
        self.assertEqual(self.view.grab(strip).toImage(), before)
        self.undo()
        self.check_black()
        self.assertFalse(self.host.undo_button.isEnabled())

    def test_escape_clears_live_and_fixed_measurements_and_restores_brush(self):
        self.view.adjust_grid(step=50)
        self.host.brush_button.click()
        self.click(pos=QPoint(75, 75))
        frame = self.view.frame.copy()
        self.host.hide_tool.click()
        for fixed in (False, True):
            with self.subTest(fixed=fixed):
                self.enable_ruler()
                self.click(pos=QPoint(75, 75))
                self.hover(QPoint(225, 125))
                if fixed:
                    self.click(pos=QPoint(225, 125))
                self.check_measurement((1, 1), (4, 2), 3, fixed=fixed)
                QTest.keyClick(self.view, Qt.Key_Escape)
                self.assertIsNone(self.view.ruler)
                self.assertFalse(self.host.ruler_button.isChecked())
                self.assertEqual(self.view.tool, Tool.BRUSH)
                self.assertEqual(self.view.frame, frame)
        self.click(pos=QPoint(75, 75))
        self.check_black()

    def test_session_keeps_original_tool_grid_and_fog_without_ruler(self):
        self.view.adjust_grid(step=50)
        self.settings.lines.setChecked(False)
        self.click(pos=QPoint(75, 75))
        frame = self.view.frame.copy()
        for tool, button in ((Tool.BRUSH, self.host.brush_button),
                             (Tool.CELLS, self.host.cells_button)):
            with self.subTest(tool=tool):
                button.click()
                original = self.path.with_name(f"{tool.name}.fow")
                copy = self.path.with_name(f"{tool.name}-copy.fow")
                self.assertTrue(self.host.write_session(original))
                saved = original.read_bytes()
                self.enable_ruler()
                self.click(pos=QPoint(75, 75))
                self.click(pos=QPoint(225, 125))
                self.assertTrue(self.view.ruler.fixed)
                with patch.object(QFileDialog, "getSaveFileName", return_value=(str(copy), "")):
                    self.host.save_copy_button.click()
                self.assertEqual(copy.read_bytes(), saved)
                self.host.save_button.click()
                self.assertEqual(original.read_bytes(), saved)
                self.assertEqual(Session.read(copy).cells, tool == Tool.CELLS)
                self.select(self.path)
                self.assertFalse(self.host.ruler_button.isEnabled())
                with patch.object(QFileDialog, "getOpenFileName", return_value=(str(copy), "")):
                    self.host.open_session_button.click()
                self.assertEqual(self.host.session_path, copy)
                self.assertTrue(self.host.ruler_button.isEnabled())
                self.assertFalse(self.host.ruler_button.isChecked())
                self.assertIsNone(self.view.ruler)
                self.assertEqual(self.view.tool, tool)
                self.assertEqual(self.view.frame, frame)

    def test_measuring_does_not_schedule_autosave(self):
        self.view.adjust_grid(step=50)
        self.host.settings_button.click()
        combo = self.host.settings_dialog.save_combo
        combo.setCurrentIndex(combo.findData("auto"))
        self.host.settings_dialog.close()
        self.host.activateWindow()
        self.app.processEvents()
        self.assertTrue(self.host.write_session(self.path.with_suffix(".fow")))
        saved = self.host.session_status.text()
        self.enable_ruler()
        self.click(pos=QPoint(75, 75))
        self.hover(QPoint(250, 125))
        self.assertFalse(self.host._autosave.isActive())
        self.click(pos=QPoint(250, 125))
        self.assertFalse(self.host._autosave.isActive())
        QTest.keyClick(self.view, Qt.Key_Escape)
        self.assertIsNone(self.view.ruler)
        self.assertFalse(self.host._autosave.isActive())
        self.assertEqual(self.host.session_status.text(), saved)
        self.click(pos=QPoint(75, 75))
        self.assertTrue(self.host._autosave.isActive())


if __name__ == "__main__":
    unittest.main()
