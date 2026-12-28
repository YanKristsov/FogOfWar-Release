"""Interactions between private comments, the map and the two public views."""

import sqlite3
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QSignalSpy, QTest

from session import ViewState
from test_app import GridTestCase


class CommentTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.notes = self.host.notes
        self.counter = self.host.comment_count
        self.view.adjust_grid(step=50)

    def add(self, pos, text):
        if not self.view.comment_mode:
            self.host.comments_button.click()
        self.click(pos=pos)
        self.assertTrue(self.notes.editor.isVisible())
        self.notes.editor.setPlainText(text)
        self.app.processEvents()

    def escape(self):
        QTest.keyClick(self.notes.editor, Qt.Key_Escape)
        self.app.processEvents()
        self.assertFalse(self.view.comment_mode)
        self.assertTrue(self.host.controls.isVisible())

    def public_views(self):
        self.app.processEvents()
        return self.preview_screen(), self.screen(), ViewState.capture(self.players.camera)

    def test_comment_and_mark_share_cell_but_not_fog_or_public_pixels(self):
        pos, inside = QPoint(175, 75), QRect(151, 51, 48, 48)
        self.host.mark_actions["trap"].trigger()
        self.click(pos=pos)
        self.host.cells_button.click()
        self.host.player_zoom.plus.click()
        hidden = self.public_views()
        trap_only = self.view.grab(inside).toImage()
        self.click(pos=pos)
        exposed = self.public_views()
        self.assertNotEqual(hidden[0], exposed[0])
        self.assertNotEqual(hidden[1], exposed[1])
        self.undo()
        self.assertEqual(hidden, self.public_views())

        changes = QSignalSpy(self.view.changed)
        self.add(pos, "Ключ от ловушки")
        self.assertEqual(self.counter.text(), "1")
        self.assertFalse(self.counter.icon().isNull())
        self.assertEqual(hidden, self.public_views())
        self.escape()
        self.assertNotEqual(trap_only, self.view.grab(inside).toImage())
        self.assertEqual(changes.count(), 0)
        self.expect_rect(QRect())
        self.assertEqual(self.view.marks, {(3, 1): "trap"})
        self.click(pos=pos)
        self.assertEqual(exposed, self.public_views())
        self.add(pos, "Секретный проход")
        self.assertEqual(exposed, self.public_views())
        self.counter.click()
        self.assertEqual(exposed, self.public_views())
        self.notes.search.setText("пРОход")
        self.assertEqual(exposed, self.public_views())
        self.assertEqual(self.notes.results.count(), 1)
        self.notes.search.setText("Нет совпадений")
        self.assertTrue(self.notes.empty.isVisible())
        self.assertEqual(exposed, self.public_views())
        self.host.mark_actions["item"].trigger()
        self.click(pos=pos)
        self.assertEqual(self.view.comments, {(3, 1): "Секретный проход"})
        self.assertEqual(self.view.marks, {(3, 1): "item"})
        self.click(Qt.RightButton, pos)
        self.assertFalse(self.view.marks)
        self.assertEqual(self.view.comments, {(3, 1): "Секретный проход"})
        self.assertEqual(exposed, self.public_views())
        self.assertEqual(changes.count(), 1)

    def test_filtered_click_and_enter_focus_only_host_and_keep_text(self):
        self.click(pos=QPoint(175, 75))
        self.add(QPoint(25, 25), "Сундук с монетами")
        self.add(QPoint(325, 125), "Карта\nУ восточной стены")
        self.escape()
        self.assertEqual(self.counter.text(), "2")
        self.host.host_zoom.plus.click()
        self.host.player_zoom.plus.click()
        state = ViewState.capture(self.view.camera)
        public = self.public_views()
        frame = self.view.frame.copy()
        self.host.session_path = self.path.with_suffix(".fow")
        self.host.save_mode = "auto"
        self.host._manually_saved = True
        self.counter.click()
        self.app.processEvents()
        self.assertTrue(self.view.comment_mode)
        self.assertTrue(self.notes.search.hasFocus())
        self.notes.search.setText("ВОСТОЧНой")
        items = self.notes.results
        self.assertEqual(items.count(), 1)
        self.assertEqual(state, ViewState.capture(self.view.camera))
        rect = items.visualItemRect(items.item(0))
        QTest.mouseClick(items.viewport(), Qt.LeftButton, pos=rect.center())
        self.assertEqual(self.view.comment_cell, (6, 2))
        self.assertEqual(self.notes.editor.toPlainText(), "Карта\nУ восточной стены")
        self.assertNotEqual(state, ViewState.capture(self.view.camera))
        self.assertGreater(self.view.camera.center.x(), 200)
        self.assertTrue(self.view.viewport().contains(self.position((6, 2))))
        self.assertEqual(public, self.public_views())
        self.assertFalse(self.host._auto_pending)
        self.counter.click()
        self.notes.search.setText("сундук")
        QTest.keyClick(self.notes.search, Qt.Key_Return)
        self.assertEqual(self.view.comment_cell, (0, 0))
        self.assertTrue(self.view.viewport().contains(self.position((0, 0))))
        self.assertEqual(self.view.frame, frame)
        self.assertFalse(self.host._autosave.isActive())
        self.assertEqual(public, self.public_views())

    def position(self, cell):
        image = self.view.camera.image_rect(self.view.viewport())
        center = self.view.grid.cell_rect(cell).center()
        return image.topLeft() + center * (image.width() / self.view.source.width())

    def test_text_undo_and_deleting_do_not_undo_fog_or_remove_mark(self):
        pos = QPoint(175, 75)
        self.click(pos=pos)
        frame = self.view.frame.copy()
        self.host.mark_actions["trap"].trigger()
        self.click(pos=pos)
        self.add(pos, "")
        self.assertTrue(self.notes.editor.hasFocus())
        self.undo(self.notes.editor)
        self.assertEqual(self.view.frame, frame)
        QTest.keyClicks(self.notes.editor, "key")
        self.assertEqual(self.view.comments, {(3, 1): "key"})
        self.undo(self.notes.editor)
        self.assertEqual(self.view.comments, {})
        self.assertEqual(self.view.frame, frame)
        self.notes.editor.setPlainText("Ворота")
        self.notes.delete_button.click()
        self.assertEqual(self.counter.text(), "0")
        self.assertEqual(self.view.marks, {(3, 1): "trap"})
        self.assertEqual(self.view.frame, frame)
        self.counter.click()
        self.undo(self.notes.search)
        self.assertEqual(self.view.frame, frame)
        self.assertTrue(self.host.undo_button.isEnabled())

    def test_cropped_grid_zoom_pan_and_brush_use_the_same_cell(self):
        self.view.adjust_grid(step=40, x=10, y=5, area=QRect(50, 45, 260, 150))
        self.host.comments_button.click()
        self.click(pos=QPoint(49, 45))
        self.assertIsNone(self.view.comment_cell)
        self.add(QPoint(50, 45), "Вход")
        self.assertEqual(self.notes.location.text(), "Столбец 1  ·  Строка 1")
        self.assertEqual(self.view.comments, {(2, 2): "Вход"})
        self.escape()
        self.host.brush_button.click()
        self.counter.click()
        self.notes.search.setText("Вход")
        QTest.keyClick(self.notes.search, Qt.Key_Return)
        self.drag(QPoint(165, 100), QPoint(135, 90), Qt.MiddleButton)
        point = self.position((0, 0)).toPoint()
        self.click(pos=point)
        self.assertEqual(self.notes.editor.toPlainText(), "Вход")
        self.notes.editor.setPlainText("Вход со двора")
        self.assertEqual(self.view.comments, {(2, 2): "Вход со двора"})
        self.host.comments_button.click()
        self.assertTrue(self.host.brush_button.isChecked())
        self.expect_rect(QRect())

    def test_storage_failure_does_not_write_fow_or_mix_two_books(self):
        self.add(QPoint(75, 75), "Не потерять")
        other = self.path.with_name("другая.png")
        self.assertTrue(self.view.source.save(str(other)))
        with patch.object(self.notes.store, "_connect", side_effect=sqlite3.OperationalError("busy")):
            self.select(other)
            self.assertEqual(self.host.map_path, self.path)
            self.assertEqual(self.view.comments, {(1, 1): "Не потерять"})
            self.assertIn("Не удалось", self.notes.status.text())
        self.select(other)
        self.assertEqual(self.view.comments, {})
        self.select(self.path)
        self.assertEqual(self.view.comments, {(1, 1): "Не потерять"})
        self.assertFalse(list(self.path.parent.glob("*.fow")))


if __name__ == "__main__":
    unittest.main()
