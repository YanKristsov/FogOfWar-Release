"""Integration tests for private per-session text, independent of the map save mode."""

import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from main import Host
from session import Session, ViewState
from test_app import GridTestCase
from test_save_modes import IDLE_MS


class CommentStorageTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)
        self.file = self.path.with_name("Партия.fow")

    def save(self):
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
        self.view.setFixedSize(400, 200)
        self.host.show()
        self.app.processEvents()

    def reopen(self, path):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertEqual(self.host.session_path, path)
        self.assertEqual(self.host.map_path, self.path)
        self.assertTrue(self.host.blackout.isChecked())
        self.assertTrue(self.players.frame.isNull())

    def edit(self, cell=(1, 1)):
        if not self.view.comment_mode:
            self.host.comments_button.click()
        self.assertTrue(self.view.comment_mode)
        self.app.processEvents()
        rect = self.view.camera.image_rect(self.view.viewport())
        center = self.view.grid.cell_rect(cell).center()
        pos = rect.topLeft() + center * (rect.width() / self.view.source.width())
        self.click(pos=pos.toPoint())
        editor = self.host.notes.editor
        self.assertTrue(editor.isEnabled())
        return editor

    def test_manual_restart_restores_only_comment_on_top_of_saved_map(self):
        self.assertEqual(self.host.save_mode, "manual")
        self.click(pos=QPoint(75, 75))
        self.host.mark_actions["trap"].trigger()
        self.click(pos=QPoint(175, 75))
        self.host.cells_button.click()
        before = self.save()
        saved = Session.read(self.file)
        frame = self.view.frame.copy()
        self.assertEqual(saved.marks, {(3, 1): "trap"})

        self.click(pos=QPoint(125, 75))
        self.host.mark_actions["item"].trigger()
        self.click(pos=QPoint(175, 75))
        self.view.adjust_grid(step=40)
        self.host.host_zoom.plus.click()
        self.host.player_zoom.plus.click()
        self.assertNotEqual(self.view.frame, frame)
        self.assertNotEqual(self.view.grid, saved.grid)
        self.assertNotEqual(self.view.marks, saved.marks)
        self.assertNotEqual(ViewState.capture(self.view.camera), saved.host)
        self.assertNotEqual(ViewState.capture(self.players.camera), saved.players)

        text = "Проверить дверь у лестницы"
        self.edit((3, 1)).setPlainText(text)
        QTest.qWait(IDLE_MS)
        self.assertEqual(self.file.read_bytes(), before)
        # Confirm that text is already on disk while the original editor is open.
        reader = Host(QSettings(self.preferences.fileName(), QSettings.IniFormat))
        try:
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
                reader.open_session_button.click()
            self.assertEqual(reader.view.comments, {(3, 1): text})
            self.assertEqual(reader.view.frame, frame)
        finally:
            reader.close()
        self.restart()
        self.assertEqual(self.file.read_bytes(), before)
        self.reopen(self.file)
        self.assertEqual(self.view.comments, {(3, 1): text})
        self.assertEqual(self.view.marks, saved.marks)
        self.assertEqual(self.view.grid, saved.grid)
        self.assertEqual(self.view.frame, frame)
        self.assertEqual(ViewState.capture(self.view.camera), saved.host)
        self.assertEqual(ViewState.capture(self.players.camera), saved.players)
        self.assertEqual(self.edit((3, 1)).toPlainText(), text)

    def test_identical_session_names_and_same_png_do_not_share_comments(self):
        original = self.save()
        other = self.file.parent / "Вторая группа" / self.file.name
        other.parent.mkdir()
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(other), "")):
            self.host.save_copy_button.click()
        snapshot = other.read_bytes()
        self.assertEqual(self.host.session_path, self.file)
        self.edit().setPlainText("Северная группа")
        self.reopen(other)  # Switch immediately, before any deferred save.
        self.assertEqual(self.view.comments, {})
        self.edit().setPlainText("Южная группа")
        self.reopen(self.file)
        self.assertEqual(self.view.comments, {(1, 1): "Северная группа"})
        self.restart()
        self.reopen(other)
        self.assertEqual(self.view.comments, {(1, 1): "Южная группа"})
        self.reopen(self.file)
        self.assertEqual(self.view.comments, {(1, 1): "Северная группа"})
        self.assertEqual(self.file.read_bytes(), original)
        self.assertEqual(other.read_bytes(), snapshot)

    def test_immediate_close_after_edit_and_delete_preserves_other_cells(self):
        original = self.save()
        self.edit().setPlainText("Старый текст")
        self.edit((2, 1)).setPlainText("Оставить")
        editor = self.edit()
        self.assertEqual(editor.toPlainText(), "Старый текст")
        editor.setPlainText("Шёпот\nЗа дверью «ключ»")
        self.restart()
        self.reopen(self.file)
        self.assertEqual(self.view.comments, {(1, 1): "Шёпот\nЗа дверью «ключ»", (2, 1): "Оставить"})
        self.edit()
        self.host.notes.delete_button.click()
        self.restart()
        self.reopen(self.file)
        self.assertEqual(self.view.comments, {(2, 1): "Оставить"})
        self.assertEqual(self.edit().toPlainText(), "")
        self.assertEqual(self.file.read_bytes(), original)

    def test_png_draft_survives_restart_and_first_explicit_session_save(self):
        text = "Secret draft / Черновик"
        self.edit().setPlainText(text)
        self.restart()
        self.assertFalse(list(self.path.parent.glob("*.fow")))
        self.select(self.path)
        self.assertEqual(self.view.comments, {(1, 1): text})
        original = self.save()
        self.assertNotIn(b"Secret draft", original)
        self.restart()
        self.reopen(self.file)
        self.assertEqual(self.view.comments, {(1, 1): text})
        self.assertEqual(self.file.read_bytes(), original)

    def test_text_alone_never_queues_session_write_even_in_auto_mode(self):
        self.host.settings_button.click()
        combo = self.host.settings_dialog.save_combo
        combo.setCurrentIndex(combo.findData("auto"))
        self.host.settings_dialog.close()
        original = self.save()
        self.assertEqual(self.host.save_mode, "auto")
        self.assertTrue(self.host._manually_saved)
        with patch.object(Session, "save") as write:
            self.edit().setPlainText("Врата")
            self.assertFalse(self.host._autosave.isActive())
            QTest.qWait(IDLE_MS)
            self.assertFalse(self.host._auto_pending)
            self.restart()
            write.assert_not_called()
        self.reopen(self.file)
        self.assertEqual(self.view.comments, {(1, 1): "Врата"})
        self.assertEqual(self.file.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
