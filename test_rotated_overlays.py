"""Regression checks for private symbols and visibility after a view-only turn."""

import unittest

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest

from exits import EXIT_TYPES
from marks import MARKS
from test_app import GridTestCase


class RotatedOverlayTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)

    def colors(self, box):
        image = self.view.grab(box).toImage()
        return {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}

    def public(self):
        self.app.processEvents()
        return self.screen(), self.preview_screen()

    def test_turned_left_and_right_edges_are_half_open(self):
        self.host.turn_host(90)
        self.click(pos=QPoint(250, 70))
        self.expect_rect(QRect())
        self.click(pos=QPoint(150, 70))
        self.expect_rect(QRect(100, 150, 50, 50))
        self.undo()
        self.click(pos=QPoint(200, 70))
        self.expect_rect(QRect(100, 50, 50, 50))
        self.undo()
        self.host.turn_host(-180)
        self.click(pos=QPoint(210, 0))
        self.expect_rect(QRect(350, 100, 50, 50))

    def test_original_top_edge_is_right_after_turn_and_overlay_data_survives_reset(self):
        v,h=self.view,self.host
        p = QPoint(175, 75)
        self.click(pos=p)
        h.mark_actions["item"].trigger()
        self.click(pos=p)
        h.comments_button.click()
        self.click(pos=p)
        h.notes.editor.setPlainText("Потайная дверь")
        h.exit_actions["public"].trigger()
        self.click(pos=QPoint(175, 51))
        h.cells_button.click()
        frame = v.frame.copy()
        screens = self.public()
        self.assertEqual(v.exits, {(3,1,"top"): "public"})
        h.turn_host(90)
        for _ in range(3):
            h.host_zoom.plus.click()
        # The turned cell now fills x=200..249, y=50..99, at unit scale.
        self.assertIn(EXIT_TYPES["public"][1], self.colors(QRect(242, 65, 7, 20)))
        self.assertIn(MARKS["item"][1], self.colors(QRect(202, 51, 23, 24)))
        self.assertIn("#d5bbff", self.colors(QRect(225, 75, 24, 24)))
        self.assertEqual(screens, self.public())
        h.comments_button.click()
        self.click(pos=QPoint(225,75))
        self.assertEqual(h.notes.editor.toPlainText(), "Потайная дверь")
        h.exit_actions["private"].trigger()
        self.click(pos=QPoint(248, 75))
        self.assertEqual(v.exits, {(3,1,"top"): "private"})
        self.assertFalse(self.players.exit_bars)
        h.exit_actions["public"].trigger()
        self.click(pos=QPoint(248,75))
        h.turn_host(0)
        self.assertEqual(screens, self.public())
        self.assertEqual(v.marks, {(3,1): "item"})
        self.assertEqual(v.comments, {(3,1): "Потайная дверь"})
        self.assertEqual(v.frame, frame)
        self.assertEqual(v.exits, {(3,1,"top"): "public"})

    def test_compare_does_not_follow_black_or_rotation(self):
        self.click(pos=QPoint(75,25))
        self.app.processEvents()
        self.host.blackout.click()
        self.host.turn_host(90)
        self.host.compare_button.click()
        self.assertEqual(self.host.compare_status.text(), "Нет изменений")
        self.click(Qt.RightButton, QPoint(237,37))
        self.click(pos=QPoint(185,112))
        self.assertNotEqual(self.view.fog_diff.pixelColor(75,25).alpha(),0)
        self.assertNotEqual(self.view.fog_diff.pixelColor(225,125).alpha(),0)
        self.host.turn_host(0)
        self.check_black()
        self.host.blackout.click()
        self.assertTrue(self.view.fog_diff.isNull())
        self.expect_rect(QRect(200,100,50,50))
        self.assertEqual(self.players.frame, self.view.frame)

    def test_close_during_blackout_and_switch_to_new_map(self):
        self.click(pos=QPoint(175,75))
        self.host.blackout.click()
        self.players.close()
        self.host.show_players()
        self.host.compare_button.click()
        self.assertEqual(self.host.compare_status.text(), "Нет изменений")
        self.click(pos=QPoint(75,75))
        self.assertFalse(self.view.fog_diff.isNull())
        self.host.turn_host(90)
        self.load("red")
        self.assertFalse(self.host.compare_button.isEnabled())
        self.assertTrue(self.view.fog_diff.isNull())
        self.assertEqual(self.view.camera.rotation,0)
        self.check_black()
