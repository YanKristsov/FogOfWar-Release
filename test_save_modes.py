import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QSettings
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from main import Host
from session import Session
from test_app import GridTestCase


MANUAL, AUTOMATIC = range(2)
IDLE_MS = 950  # Allow the 700 ms single-shot timer to fire even on a busy runner.


class SaveModeTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.file = self.path.with_name("Сцена.fow")
        self.copy = self.path.with_name("Копия.fow")

    def open_settings(self):
        self.host.settings_button.click()
        self.app.processEvents()
        dialog = self.host.settings_dialog
        self.assertTrue(dialog.isVisible())
        self.assertFalse(dialog.isModal())
        return dialog.save_combo

    def enable_auto(self):
        self.open_settings().setCurrentIndex(AUTOMATIC)
        self.host.settings_dialog.close()

    def save(self):
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.file), "")):
            self.host.save_button.click()
        self.assertEqual(self.host.session_path, self.file)
        return self.file.read_bytes()

    def save_copy(self):
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.copy), "")):
            self.host.save_copy_button.click()
        self.assertEqual(self.host.session_path, self.file)
        return self.copy.read_bytes()

    def restart(self):
        self.assertTrue(self.host.close())
        self.preferences = QSettings(self.preferences.fileName(), QSettings.IniFormat)
        self.host = Host(self.preferences)
        self.addCleanup(self.host.close)
        self.players, self.view = self.host.players, self.host.view
        self.host.show()
        self.app.processEvents()

    def reopen(self, path):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertEqual(self.host.session_path, path)
        self.assertTrue(self.host.blackout.isChecked())
        self.assertTrue(self.players.frame.isNull())

    def check_saved_mask(self, frame):
        mask = Session.read(self.file).mask_for(self.view.source)
        self.assertEqual(mask, frame.convertToFormat(QImage.Format_Alpha8))

    def test_auto_does_not_choose_a_file_or_retry_cancelled_save(self):
        combo = self.open_settings()
        self.assertEqual(combo.currentIndex(), MANUAL)
        self.assertEqual([combo.itemText(i) for i in range(combo.count())],
                         ["Ручное", "Автоматическое"])
        with patch.object(QFileDialog, "getSaveFileName", return_value=("", "")) as dialog:
            combo.setCurrentIndex(AUTOMATIC)
            self.host.save_button.click()
            self.click()
            QTest.qWait(IDLE_MS)
            self.assertTrue(self.host.close())
            dialog.assert_called_once()
        self.assertIsNone(self.host.session_path)
        self.assertFalse(list(self.path.parent.glob("*.fow")))

    def test_auto_saves_fog_each_zoom_and_grid_independently(self):
        original = self.save()
        self.open_settings().setCurrentIndex(AUTOMATIC)
        self.click(pos=QPoint(75, 75))
        QTest.qWait(400)
        self.click(pos=QPoint(175, 75))
        QTest.qWait(400)
        self.assertEqual(self.file.read_bytes(), original)
        QTest.qWait(550)
        self.check_saved_mask(self.view.frame)
        self.assertNotEqual(self.file.read_bytes(), original)

        self.host.host_zoom.plus.click()
        QTest.qWait(IDLE_MS)
        self.assertEqual(Session.read(self.file).host.steps, 1)
        self.host.player_zoom.plus.click()
        QTest.qWait(IDLE_MS)
        self.assertEqual(Session.read(self.file).players.steps, 1)
        self.host.grid_controls.step.setValue(33.75)
        QTest.qWait(IDLE_MS)
        self.assertEqual(Session.read(self.file).grid.step, 33.75)

    def test_restart_remembers_auto_but_open_and_copy_do_not_activate_it(self):
        self.enable_auto()
        original = self.save()
        self.restart()
        self.assertEqual(self.open_settings().currentIndex(), AUTOMATIC)
        self.host.settings_dialog.close()
        self.reopen(self.file)
        self.assertFalse(self.players.isVisible())
        self.host.host_zoom.plus.click()
        QTest.qWait(IDLE_MS)
        self.assertEqual(self.file.read_bytes(), original)
        self.save_copy()
        self.assertEqual(Session.read(self.copy).host.steps, 1)
        self.host.player_zoom.plus.click()
        QTest.qWait(IDLE_MS)
        self.assertEqual(self.file.read_bytes(), original)

        self.host.save_button.click()
        self.assertEqual(Session.read(self.file).players.steps, 1)
        self.host.host_zoom.plus.click()
        QTest.qWait(IDLE_MS)
        self.assertEqual(Session.read(self.file).host.steps, 2)
        self.assertFalse(self.players.isVisible())

    def test_failed_first_manual_save_does_not_activate_auto(self):
        self.enable_auto()
        original = self.save()
        self.reopen(self.file)
        self.click()
        with patch.object(Session, "save", side_effect=OSError("Нет места")) as write:
            self.host.save_button.click()
            write.assert_called_once_with(self.file)
        self.host.host_zoom.plus.click()
        QTest.qWait(IDLE_MS)
        self.assertTrue(self.host.close())
        self.assertEqual(self.file.read_bytes(), original)

    def test_failed_autosave_keeps_edits_until_close_can_retry(self):
        self.enable_auto()
        original = self.save()
        self.click()
        edited = self.view.frame.copy()
        with patch.object(Session, "save", side_effect=OSError("Нет места")) as write:
            QTest.qWait(IDLE_MS)
            write.assert_called_once_with(self.file)
            self.assertIn("Не удалось", self.host.session_status.text())
            self.assertFalse(self.host.close())
            self.assertTrue(self.host.isVisible())
            self.assertEqual(self.view.frame, edited)
            self.assertEqual(self.file.read_bytes(), original)
        self.assertTrue(self.host.close())
        self.check_saved_mask(edited)

    def test_manual_cancels_pending_write_and_stays_manual_after_restart(self):
        self.enable_auto()
        original = self.save()
        self.click()
        self.open_settings().setCurrentIndex(MANUAL)
        QTest.qWait(IDLE_MS)
        self.assertEqual(self.file.read_bytes(), original)
        self.host.host_zoom.plus.click()
        self.restart()
        self.assertEqual(self.file.read_bytes(), original)
        self.assertEqual(self.open_settings().currentIndex(), MANUAL)

    def test_copy_keeps_original_as_auto_target_on_quick_exit(self):
        self.enable_auto()
        original = self.save()
        self.click()
        snapshot = self.save_copy()
        self.assertNotEqual(snapshot, original)
        self.assertEqual(self.file.read_bytes(), original)
        QTest.qWait(IDLE_MS)
        self.assertEqual(Session.read(self.file).fog, Session.read(self.copy).fog)
        self.host.player_zoom.plus.click()
        self.assertTrue(self.host.close())
        saved = Session.read(self.file)
        self.assertEqual(saved.fog, Session.read(self.copy).fog)
        self.assertEqual(saved.players.steps, 1)
        self.assertEqual(self.copy.read_bytes(), snapshot)

    def test_switch_flushes_previous_session_without_activating_next_one(self):
        self.enable_auto()
        self.save()
        snapshot = self.save_copy()
        self.host.host_zoom.plus.click()
        self.reopen(self.copy)
        self.assertEqual(Session.read(self.file).host.steps, 1)
        self.assertEqual(self.view.camera.steps, 0)
        self.host.player_zoom.plus.click()
        QTest.qWait(IDLE_MS)
        self.assertTrue(self.host.close())
        self.assertEqual(self.copy.read_bytes(), snapshot)
        self.assertEqual(Session.read(self.file).players.steps, 0)

    def test_reopening_same_file_reads_pending_edits_before_resetting_auto(self):
        self.enable_auto()
        self.save()
        self.click()
        edited = self.view.frame.copy()
        self.reopen(self.file)
        self.assertEqual(self.view.frame, edited)
        self.check_saved_mask(edited)
        self.host.host_zoom.plus.click()
        self.assertTrue(self.host.close())
        self.assertEqual(Session.read(self.file).host.steps, 0)

    def test_switch_to_new_png_flushes_and_detaches_old_session(self):
        self.enable_auto()
        self.save()
        self.host.host_zoom.plus.click()
        self.path = self.path.with_name("Другая карта.png")
        self.load("green")
        self.assertIsNone(self.host.session_path)
        self.click()
        self.assertTrue(self.host.close())
        self.assertEqual(Session.read(self.file).host.steps, 1)
        self.assertFalse(self.path.with_suffix(".fow").exists())


if __name__ == "__main__":
    unittest.main()
