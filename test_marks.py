import json
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QFileDialog

from main import Host
from session import Session
from test_app import GridTestCase
from test_save_modes import IDLE_MS


class MarkTestCase(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)

    def choose(self, kind):
        button = self.host.marks_button
        self.assertTrue(button.isEnabled())
        button.menu().actions()[("trap", "action", "item").index(kind)].trigger()
        self.assertEqual(self.view.mark_kind, kind)

    def escape(self):
        QTest.keyClick(self.view, Qt.Key_Escape)
        self.assertIsNone(self.view.mark_kind)


class MarkTests(MarkTestCase):
    def test_from_brush_repeated_clicks_and_switching_to_ruler_do_not_change_fog(self):
        self.host.brush_button.click()
        edits = QSignalSpy(self.view.marks_changed)
        self.choose("action")
        self.assertTrue(self.host.marks_button.isChecked())
        self.assertFalse(self.host.reveal.isEnabled())
        self.click(pos=QPoint(75, 75))
        self.click(pos=QPoint(75, 75))
        self.click(Qt.RightButton, QPoint(25, 25))
        self.assertEqual(edits.count(), 1)
        self.host.ruler_button.click()
        self.assertIsNone(self.view.mark_kind)
        self.click(pos=QPoint(125, 75))
        self.choose("item")
        self.assertIsNone(self.view.ruler)
        self.escape()
        self.assertTrue(self.host.brush_button.isChecked())
        self.assertTrue(self.host.reveal.isEnabled())
        self.assertEqual(self.view.marks, {(1, 1): "action"})
        self.expect_rect(QRect())

    def test_menu_replaces_one_mark_per_cell_and_right_click_removes_only_that_cell(self):
        button = self.host.marks_button
        self.assertEqual(button.text(), "Пометки")
        self.assertEqual([action.text() for action in button.menu().actions()],
                         ["Ловушка", "Активное действие", "Предмет"])
        fog_changes = QSignalSpy(self.view.changed)
        self.choose("trap")
        self.click(pos=QPoint(51, 51))
        self.click(pos=QPoint(100, 51))
        self.assertEqual(self.view.marks, {(1, 1): "trap", (2, 1): "trap"})
        self.choose("action")
        self.click(pos=QPoint(99, 99))
        self.assertEqual(self.view.marks, {(1, 1): "action", (2, 1): "trap"})
        self.choose("item")
        self.click(pos=QPoint(149, 99))
        self.assertEqual(self.view.marks, {(1, 1): "action", (2, 1): "item"})
        self.click(Qt.RightButton, QPoint(75, 75))
        self.click(Qt.RightButton, QPoint(75, 75))
        self.assertEqual(self.view.marks, {(2, 1): "item"})
        self.escape()
        self.assertEqual(self.view.marks, {(2, 1): "item"})
        self.assertEqual(fog_changes.count(), 0)
        self.assertFalse(self.host.undo_button.isEnabled())
        self.expect_rect(QRect())
        self.load("green")
        self.assertEqual(self.view.marks, {})

    def test_only_host_paints_marks_before_and_after_revealing_the_cell(self):
        source, png = self.view.source.copy(), self.path.read_bytes()
        point, inside = QPoint(75, 75), QRect(53, 53, 44, 44)
        hidden = self.screen(), self.preview_screen()
        hidden_cell = self.view.grab(inside).toImage()
        self.click(pos=point)
        self.host.cells_button.click()  # Clear the hover highlight for comparison.
        revealed = self.screen(), self.preview_screen()
        revealed_cell = self.view.grab(inside).toImage()
        self.assertNotEqual(hidden[0], revealed[0])
        self.assertNotEqual(hidden[1], revealed[1])
        self.undo()

        self.choose("trap")
        self.click(pos=point)
        self.escape()
        self.assertNotEqual(self.view.grab(inside).toImage(), hidden_cell)
        self.assertEqual((self.screen(), self.preview_screen()), hidden)
        self.expect_rect(QRect())
        self.click(pos=point)
        self.host.cells_button.click()
        trap = self.view.grab(inside).toImage()
        self.assertNotEqual(trap, revealed_cell)
        self.assertEqual((self.screen(), self.preview_screen()), revealed)
        self.assertEqual(self.view.marks, {(1, 1): "trap"})

        self.choose("action")
        self.click(pos=point)
        self.escape()
        action = self.view.grab(inside).toImage()
        self.assertNotEqual(action, trap)
        self.assertNotEqual(action, revealed_cell)
        self.assertEqual((self.screen(), self.preview_screen()), revealed)
        self.expect_rect(QRect(50, 50, 50, 50))
        self.undo()
        self.assertEqual(self.view.marks, {(1, 1): "action"})
        self.assertEqual((self.screen(), self.preview_screen()), hidden)
        self.assertEqual(self.view.source, source)
        self.assertEqual(self.path.read_bytes(), png)

    def test_partial_cells_keep_full_map_indices_with_cropped_fractional_grid(self):
        self.view.adjust_grid(step=30.25, x=-5, y=10, area=QRect(80, 45, 97, 96))
        self.choose("trap")
        for pos in (QPoint(79, 45), QPoint(80, 44), QPoint(177, 80), QPoint(100, 141)):
            self.click(pos=pos)
        self.assertEqual(self.view.marks, {})
        self.click(pos=QPoint(80, 45))
        self.click(pos=QPoint(175, 139))
        self.assertEqual(self.view.marks, {(2, 2): "trap", (5, 5): "trap"})
        self.escape()
        self.settings.full_area.click()
        self.choose("item")
        self.click(Qt.RightButton, QPoint(65, 42))
        self.assertEqual(self.view.marks, {(5, 5): "trap"})

    def test_zoom_and_pan_transform_both_icons_and_clicks(self):
        self.choose("item")
        self.click(pos=QPoint(225, 75))
        for _ in range(3):
            self.host.host_zoom.plus.click()
        self.drag(QPoint(200, 100), QPoint(260, 120), Qt.MiddleButton)
        self.escape()
        # 2x, origin (-140, -80). The edge between columns 3 and 4 is at x=260.
        left, right = QRect(164, 24, 92, 92), QRect(264, 24, 92, 92)
        blank = self.view.grab(left).toImage()
        self.assertNotEqual(self.view.grab(right).toImage(), blank)
        self.assertEqual(self.view.marks, {(4, 1): "item"})
        self.choose("trap")
        self.click(pos=QPoint(259, 119))
        self.click(Qt.RightButton, QPoint(260, 119))
        self.escape()
        self.assertEqual(self.view.marks, {(3, 1): "trap"})
        self.assertEqual(self.view.grab(right).toImage(), blank)
        self.assertNotEqual(self.view.grab(left).toImage(), blank)
        self.expect_rect(QRect())
        self.check_black()


class MarkSessionTests(MarkTestCase):
    def save(self):
        self.file = self.path.with_suffix(".fow")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.file), "")):
            self.host.save_button.click()
        self.assertEqual(self.host.session_path, self.file)
        return self.file.read_bytes()

    def restart(self):
        self.assertTrue(self.host.close())
        self.preferences = QSettings(self.preferences.fileName(), QSettings.IniFormat)
        self.host = Host(self.preferences)
        self.addCleanup(self.host.close)
        self.view, self.players = self.host.view, self.host.players
        self.host.show()
        self.app.processEvents()

    def reopen(self, path):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertEqual(self.host.session_path, path)
        self.assertTrue(self.host.blackout.isChecked())
        self.assertTrue(self.players.frame.isNull())

    def test_legacy_session_without_marks_and_invalid_entries(self):
        data = self.save()
        line, mask = data.split(b"\n", 1)
        header = json.loads(line)
        self.assertNotIn("marks", header)
        self.choose("trap")
        self.click(pos=QPoint(25, 25))
        self.reopen(self.file)
        self.assertEqual(self.view.marks, {})
        self.assertEqual(self.file.read_bytes(), data)
        for entries in (None, {}, [[0, 0]], [[0, 0, "unknown"]], [[0, 0, []]],
                        [[True, 1, "trap"]], [[400, 0, "item"]], [[1, -1, "action"]],
                        [[1, 1, "trap"], [1, 1, "item"]]):
            with self.subTest(entries=entries):
                header["marks"] = entries
                self.file.write_bytes(json.dumps(header).encode() + b"\n" + mask)
                with self.assertRaises(ValueError):
                    Session.read(self.file)

    def test_manual_restart_restores_saved_marks_and_fog_only(self):
        self.click(pos=QPoint(75, 75))
        frame, preview = self.view.frame.copy(), self.preview_screen()
        self.choose("item")
        self.click(pos=QPoint(75, 75))
        self.choose("trap")
        self.click(pos=QPoint(125, 75))
        saved = self.save()
        status = self.host.session_status.text()
        self.click(Qt.RightButton, QPoint(125, 75))
        self.assertNotEqual(self.host.session_status.text(), status)
        self.choose("action")
        self.click(pos=QPoint(75, 75))
        QTest.qWait(IDLE_MS)
        self.assertEqual(self.file.read_bytes(), saved)
        self.restart()
        self.reopen(self.file)
        self.assertEqual(self.view.marks, {(1, 1): "item", (2, 1): "trap"})
        self.assertIsNone(self.view.mark_kind)
        self.assertEqual(self.view.frame, frame)
        self.assertEqual(self.preview_screen(), preview)
        self.host.blackout.click()
        self.assertEqual(self.players.frame, frame)

    def test_autosave_requires_save_then_records_edits_but_not_tool_selection(self):
        self.host.settings_button.click()
        combo = self.host.settings_dialog.save_combo
        combo.setCurrentIndex(combo.findData("auto"))
        self.host.settings_dialog.close()
        saved = self.save()
        self.reopen(self.file)
        self.choose("trap")
        self.click(pos=QPoint(75, 75))
        QTest.qWait(IDLE_MS)
        self.assertEqual(self.file.read_bytes(), saved)
        self.host.save_button.click()
        saved = self.file.read_bytes()
        self.choose("action")
        self.assertFalse(self.host._autosave.isActive())
        self.click(pos=QPoint(75, 75))
        self.assertTrue(self.host._autosave.isActive())
        QTest.qWait(IDLE_MS)
        self.assertNotEqual(self.file.read_bytes(), saved)
        self.click(pos=QPoint(125, 75))
        self.assertTrue(self.host._autosave.isActive())
        QTest.qWait(IDLE_MS)
        self.click(Qt.RightButton, QPoint(75, 75))
        self.assertTrue(self.host._autosave.isActive())
        self.restart()  # Closing immediately must flush the pending removal.
        self.reopen(self.file)
        self.assertEqual(self.view.marks, {(2, 1): "action"})
        self.expect_rect(QRect())

    def test_copy_keeps_its_own_marks_and_does_not_redirect_save(self):
        self.choose("trap")
        self.click(pos=QPoint(75, 75))
        original = self.save()
        self.choose("item")
        self.click(pos=QPoint(75, 75))
        self.click(pos=QPoint(125, 75))
        copy = self.path.with_name("Снимок.fow")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(copy), "")):
            self.host.save_copy_button.click()
        self.assertEqual(self.host.session_path, self.file)
        self.assertEqual(self.file.read_bytes(), original)
        self.click(Qt.RightButton, QPoint(75, 75))
        self.host.save_button.click()
        self.reopen(copy)
        self.assertEqual(self.view.marks, {(1, 1): "item", (2, 1): "item"})
        self.reopen(self.file)
        self.assertEqual(self.view.marks, {(2, 1): "item"})


if __name__ == "__main__":
    unittest.main()
