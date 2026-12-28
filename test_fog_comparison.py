"""A private comparison is relative to the last show, never to the blank screen."""

import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QSignalSpy, QTest

from session import ViewState
from test_app import GridTestCase


class FogComparisonTests(GridTestCase):
    old = QPoint(75, 75)
    new = QPoint(275, 125)
    kept = QPoint(175, 75)
    untouched = QPoint(325, 25)

    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)
        self.compare = self.host.compare_button
        self.switch = self.host.blackout

    def blackout(self):
        # The live frame must have reached the player window before blanking.
        self.screen()
        self.switch.click()
        self.check_black()
        self.assertTrue(self.compare.isEnabled())

    def compare_now(self):
        self.compare.click()
        self.app.processEvents()
        self.assertTrue(self.compare.isChecked())
        self.assertTrue(self.host.compare_status.isVisible())
        self.assertTrue(self.switch.isChecked())
        self.assertTrue(self.players.frame.isNull())
        self.check_black()

    def no_changes(self):
        self.app.processEvents()
        self.assertEqual(self.host.compare_status.text(), "Нет изменений")
        diff = self.view.fog_diff
        if not diff.isNull():
            for point in (self.old, self.new, self.kept, self.untouched):
                self.assertEqual(diff.pixelColor(point).alpha(), 0)

    def highlighted(self, opened, hidden):
        legend = self.host.compare_status.text()
        self.assertIn("Откроется", legend)
        self.assertIn("Скроется", legend)
        diff = self.view.fog_diff
        self.assertFalse(diff.isNull())
        self.assertEqual(diff.size(), self.view.frame.size())
        reveal, conceal = diff.pixelColor(opened), diff.pixelColor(hidden)
        self.assertGreater(reveal.alpha(), 0)
        self.assertGreater(conceal.alpha(), 0)
        self.assertNotEqual(reveal.name(), conceal.name())
        self.assertEqual(diff.pixelColor(self.kept).alpha(), 0)
        self.assertEqual(diff.pixelColor(self.untouched).alpha(), 0)
        return reveal.name(), conceal.name()

    def test_compare_both_directions_privately_then_publish_only_prepared_pixels(self):
        self.assertEqual(self.compare.text(), "Что изменится при показе")
        self.assertTrue(self.compare.isCheckable())
        self.assertFalse(self.compare.isEnabled() and self.compare.isVisible())
        self.players.resize(self.host.preview.size())
        self.app.processEvents()
        self.click(pos=self.kept)
        self.click(pos=self.old)
        self.blackout()
        self.click(Qt.RightButton, self.old)
        self.click(pos=self.new)
        self.host.cells_button.click()  # Remove the ordinary hover overlay.
        self.check_black()
        frame = self.view.frame.copy()
        preview = self.preview_screen()
        before = [self.view.grab(QRect(p.x() - 5, p.y() - 5, 10, 10)).toImage()
                  for p in (self.old, self.new, self.kept)]
        fog_changes = QSignalSpy(self.view.changed)
        toggles = QSignalSpy(self.switch.toggled)
        self.compare_now()
        self.highlighted(self.new, self.old)
        after = [self.view.grab(QRect(p.x() - 5, p.y() - 5, 10, 10)).toImage()
                 for p in (self.old, self.new, self.kept)]
        self.assertNotEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])
        self.assertEqual(before[2], after[2])
        self.assertEqual(self.view.frame, frame)
        self.assertEqual(self.host.preview.frame, frame)
        self.assertEqual(self.preview_screen(), preview)
        self.assertEqual(toggles.count(), 0)
        self.assertEqual(fog_changes.count(), 0)

        rendered = []
        paint = self.players.paintEvent

        def watch(event):
            rendered.append(self.players.frame.copy())
            paint(event)

        with patch.object(self.players, "paintEvent", watch):
            self.switch.click()
            self.app.processEvents()
        self.assertTrue(rendered)
        self.assertTrue(all(image == frame for image in rendered))
        self.assertEqual(self.screen(), preview)
        self.assertFalse(self.compare.isChecked())
        self.assertEqual(fog_changes.count(), 0)

    def test_show_then_blackout_takes_a_new_baseline_not_the_previous_one(self):
        self.click(pos=self.old)
        self.blackout()
        self.click(Qt.RightButton, self.old)
        self.click(pos=self.new)
        self.compare_now()
        colors = self.highlighted(self.new, self.old)
        self.switch.click()
        self.blackout()
        self.compare_now()
        self.no_changes()
        self.click(pos=self.old)
        self.click(Qt.RightButton, self.new)
        self.app.processEvents()
        self.assertEqual(self.highlighted(self.old, self.new), colors)
        self.check_black()

    def test_navigation_and_private_marks_do_not_count_as_fog_changes(self):
        self.click(pos=self.kept)
        self.blackout()
        frame = self.view.frame.copy()
        self.host.mark_actions["trap"].trigger()
        self.click(pos=self.old)
        QTest.keyClick(self.view, Qt.Key_Escape)
        self.host.host_zoom.plus.click()
        self.host.player_zoom.plus.click()
        for widget, button in ((self.view, Qt.MiddleButton), (self.host.preview, Qt.LeftButton)):
            start = widget.rect().center()
            end = start + QPoint(19, 8)
            center = widget.camera.center
            QTest.mousePress(widget, button, pos=start)
            QTest.mouseMove(widget, end)
            QTest.mouseRelease(widget, button, pos=end)
            self.assertNotEqual(widget.camera.center, center)
        host_view = ViewState.capture(self.view.camera)
        public_view = ViewState.capture(self.players.camera)
        self.compare_now()
        self.no_changes()
        self.assertEqual(self.view.frame, frame)
        self.assertEqual(ViewState.capture(self.view.camera), host_view)
        self.assertEqual(ViewState.capture(self.players.camera), public_view)

    def test_undo_updates_comparison_without_creating_an_undo_entry(self):
        self.click(pos=self.old)
        self.blackout()
        self.click(Qt.RightButton, self.old)
        self.click(pos=self.new)
        self.compare_now()
        self.highlighted(self.new, self.old)
        self.undo()
        diff = self.view.fog_diff
        self.assertFalse(diff.isNull())
        self.assertGreater(diff.pixelColor(self.old).alpha(), 0)
        self.assertEqual(diff.pixelColor(self.new).alpha(), 0)
        self.undo()
        self.no_changes()
        self.expect_rect(QRect(50, 50, 50, 50))
        self.check_black()

    def test_black_map_still_compares_alpha_even_when_rgb_is_identical(self):
        self.load("black")
        self.view.adjust_grid(step=50)
        self.click(pos=self.old)
        self.blackout()
        self.click(Qt.RightButton, self.old)
        self.click(pos=self.new)
        self.compare_now()
        self.highlighted(self.new, self.old)


if __name__ == "__main__":
    unittest.main()
