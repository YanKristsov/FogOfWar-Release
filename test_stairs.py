"""Stairs use the exit tool, including its per-side ownership and visibility."""

import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from exits import EXIT_TYPES
from session import Session
from test_app import GridTestCase


class StairTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)

    def edit(self, kind, x, y, button=Qt.LeftButton):
        self.host.exit_actions[kind].trigger()
        self.assertEqual(self.view.exit_kind, kind)
        self.click(button, QPoint(x, y))
        QTest.keyClick(self.view, Qt.Key_Escape)
        self.assertIsNone(self.view.exit_kind)

    def views(self):
        return self.preview_screen(), self.screen()

    def test_menu_and_four_sides_preserve_the_mark_and_fog(self):
        actions = self.host.exits_button.menu().actions()
        for kind, color in (("stairs_public", "#b579ff"), ("stairs_private", "#ffe34d")):
            action = self.host.exit_actions[kind]
            self.assertIn(action, actions)
            self.assertIn("Лестница", action.text())
            icon = action.icon().pixmap(64, 64).toImage()
            self.assertEqual(icon.pixelColor(32, 32).name(), color)
            self.assertEqual(icon.pixelColor(12, 32).alpha(), 0)

        self.host.mark_actions["item"].trigger()
        self.click(pos=QPoint(75, 75))
        self.host.cells_button.click()
        center = QRect(62, 62, 26, 26)
        mark = self.view.grab(center).toImage()
        hidden = self.views()
        edges = [(75, 55, "top", "stairs_public"), (95, 75, "right", "stairs_private"),
                 (75, 95, "bottom", "stairs_public"), (55, 75, "left", "stairs_private")]
        for x, y, side, kind in edges:
            self.edit(kind, x, y)
            self.assertEqual(self.view.exits[1, 1, side], kind)
        host = self.view.grab().toImage()
        for x, y, side, kind in edges:
            self.assertEqual(host.pixelColor(x, y).name(), EXIT_TYPES[kind][1])
        self.assertEqual(self.view.grab(center).toImage(), mark)
        self.expect_rect(QRect())
        self.assertEqual(self.views(), hidden)

    def test_shared_edge_blackout_partial_fog_and_hidden_replacement(self):
        self.click(pos=QPoint(125, 75))
        neighbour = self.views()
        self.edit("stairs_public", 98, 75)
        self.edit("stairs_private", 102, 75)
        self.assertEqual(self.views(), neighbour)
        self.host.blackout.click()
        self.click(pos=QPoint(75, 75))
        visible = ((QRectF(50, 50, 50, 50), "right", "stairs_public"),)
        self.assertEqual(self.host.preview.exit_bars, visible)
        self.assertFalse(self.players.exit_bars)
        self.check_black()
        self.host.blackout.click()
        self.assertEqual(self.players.exit_bars, visible)
        revealed = self.views()
        self.edit("stairs_private", 102, 75, Qt.RightButton)
        self.assertEqual(self.views(), revealed)
        self.host.brush_button.click()
        self.click(Qt.RightButton, QPoint(62, 62))
        self.assertFalse(self.host.preview.exit_bars)
        self.assertFalse(self.players.exit_bars)
        self.undo()
        self.assertEqual(self.host.preview.exit_bars, visible)
        self.assertEqual(self.players.exit_bars, visible)
        # Brush controls can make the preview a few pixels shorter on Windows.
        # Compare actual pixels in the same layout as the original capture.
        self.host.cells_button.click()
        self.app.processEvents()
        self.assertEqual(self.views(), revealed)
        self.edit("stairs_private", 98, 75)
        hidden = self.views()
        for before, after in zip(revealed, hidden):
            self.assertNotEqual(before, after)
        self.edit("stairs_private", 98, 75, Qt.RightButton)
        self.assertEqual(self.views(), hidden)
        self.assertFalse(self.view.exits)

    def test_rotated_host_deletes_only_the_targeted_stair(self):
        self.players.resize(400, 200)
        self.click(pos=QPoint(175, 75))
        self.edit("stairs_public", 175, 51)
        self.edit("stairs_private", 175, 99)
        self.host.player_zoom.turn_right.click()
        self.assertEqual(self.color_at(222, 87).name(), EXIT_TYPES["stairs_public"][1])
        self.assertEqual(self.color_at(202, 87), Qt.cyan)
        turned = self.views()
        self.host.turn_host(90)
        for _ in range(3):
            self.host.host_zoom.plus.click()
        self.assertEqual(self.views(), turned)
        self.edit("stairs_public", 248, 75, Qt.RightButton)
        self.assertEqual(self.view.exits, {(3, 1, "bottom"): "stairs_private"})
        self.assertEqual(self.color_at(222, 87), Qt.cyan)
        self.assertFalse(self.host.preview.exit_bars)

    def test_session_keeps_both_kinds_of_stairs_alongside_existing_exits(self):
        self.click(pos=QPoint(75, 75))
        self.edit("stairs_public", 75, 52)
        self.edit("stairs_private", 75, 98)
        self.edit("public", 98, 75)
        self.edit("private", 52, 75)
        preview = self.preview_screen()
        expected = self.view.exits.copy()
        path = self.path.with_name("Лестницы.fow")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            self.host.save_button.click()
        self.assertEqual(Session.read(path).exits, expected)
        self.edit("private", 75, 52)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertEqual(self.view.exits, expected)
        self.check_black()
        self.assertEqual(self.preview_screen(), preview)
        self.host.blackout.click()
        self.assertEqual(self.players.exit_bars, self.host.preview.exit_bars)
        self.assertCountEqual([(side, kind) for _, side, kind in self.players.exit_bars],
                              [("top", "stairs_public"), ("right", "public")])


if __name__ == "__main__":
    unittest.main()
