import unittest

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest

from exits import EXIT_TYPES
from test_app import GridTestCase


class ExitTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)

    def mode(self, kind):
        self.host.exit_actions[kind].trigger()
        self.assertEqual(self.view.exit_kind, kind)

    def escape(self):
        QTest.keyClick(self.view, Qt.Key_Escape)
        self.assertIsNone(self.view.exit_kind)

    def views(self):
        return self.preview_screen(), self.screen()

    def test_only_owner_can_reveal_green_and_only_host_sees_orange(self):
        button = self.host.exits_button
        self.assertEqual(button.text(), "Выходы")
        self.assertEqual([a.text() for a in button.menu().actions()[:2]],
                         ["Видимый игрокам", "Только ведущему"])
        hidden = self.views()
        self.mode("public")
        self.click(pos=QPoint(98, 75))
        self.mode("private")
        self.click(pos=QPoint(102, 75))
        self.escape()
        self.assertEqual(hidden, self.views())
        self.expect_rect(QRect())
        self.assertFalse(self.host.undo_button.isEnabled())
        shown = self.view.grab().toImage()
        for x, kind in ((95, "public"), (105, "private")):
            self.assertEqual(shown.pixelColor(x, 75).name(), EXIT_TYPES[kind][1])
        self.click(pos=QPoint(125, 75))
        neighbour = self.views()
        self.assertFalse(self.host.preview.exit_bars)
        self.mode("private")
        self.click(Qt.RightButton, QPoint(102, 75))
        self.assertEqual(self.views(), neighbour)
        self.click(pos=QPoint(102, 75))
        self.escape()
        self.click(pos=QPoint(75, 75))
        public = self.views()
        self.assertEqual(len(self.host.preview.exit_bars), 1)
        self.mode("private")
        self.click(pos=QPoint(98, 75))
        private = self.views()
        for a, b in zip(public, private):
            self.assertNotEqual(a, b)
        self.click(Qt.RightButton, QPoint(98, 75))
        self.click(Qt.RightButton, QPoint(102, 75))
        self.assertEqual(private, self.views())
        self.mode("public")
        self.click(pos=QPoint(98, 75))
        self.escape()
        self.click(Qt.RightButton, QPoint(75, 75))
        self.assertEqual(self.views(), neighbour)
        self.undo()
        self.assertEqual(self.views(), public)
        self.host.reset.click()
        self.assertEqual(hidden, self.views())
        self.assertEqual(self.view.exits, {(1, 1, "right"): "public"})

    def test_blackout_and_reopen_show_only_clipped_segment_of_owner(self):
        self.host.blackout.click()
        self.mode("public")
        self.click(pos=QPoint(99, 75))
        self.escape()
        self.click(pos=QPoint(75, 75))
        self.check_black()
        self.expect_rect(QRect(50, 50, 50, 50))
        self.assertTrue(self.host.preview.exit_bars)
        self.assertFalse(self.players.exit_bars)
        self.host.blackout.click()
        scene = self.screen()
        self.assertEqual(self.players.exit_bars, self.host.preview.exit_bars)
        self.assertEqual(self.color_at(163, 160), Qt.black)
        self.players.close()
        self.host.show_players()
        self.assertEqual(scene, self.screen())
        self.host.brush_button.click()
        self.click(Qt.RightButton, QPoint(62, 62))
        self.assertFalse(self.players.exit_bars)
        self.undo()
        self.assertEqual(scene, self.screen())

    def test_corner_and_zoom_side_choices(self):
        self.mode("public")
        for point, side in [((1, 4), "left"), ((4, 1), "top"), ((49, 47), "right"), ((45, 49), "bottom")]:
            self.click(pos=QPoint(*point))
            self.assertEqual(self.view.exit_target(), (0, 0, side))
        self.assertEqual(len(self.view.exits), 4)
        for _ in range(3):
            self.host.host_zoom.plus.click()
        self.drag(QPoint(200, 100), QPoint(260, 120), Qt.MiddleButton)
        self.mode("private")
        self.click(pos=QPoint(259, 80))
        self.click(pos=QPoint(261, 80))
        self.escape()
        self.assertEqual(self.view.exits[3, 1, "right"], "private")
        self.assertEqual(self.view.exits[4, 1, "left"], "private")
        self.expect_rect(QRect())
        snap = self.view.grab().toImage()
        for x in (249, 270):
            self.assertEqual(snap.pixelColor(x, 70).name(), EXIT_TYPES["private"][1])

    def test_clipped_fractional_cell(self):
        self.view.adjust_grid(step=30.25, x=-5, y=10, area=QRect(80,45,97,96))
        self.mode("public")
        self.click(pos=QPoint(79,45))
        self.click(pos=QPoint(177,90))
        self.assertFalse(self.view.exits)
        self.click(pos=QPoint(176,80))
        self.escape()
        self.click(pos=QPoint(176,80))
        self.assertEqual(len(self.players.exit_bars), 1)
        self.assertEqual(self.players.exit_bars[0][0].right(), 177)
        self.view.adjust_grid(area=QRect(0,0,100,100))
        self.assertFalse(self.players.exit_bars)
