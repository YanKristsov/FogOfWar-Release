import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QFileDialog, QTextBrowser

from main import Host
from session import Session
from settings import SAVE_MODE_KEY, THEME_KEY
from test_app import AppTestCase


class ThemeTests(AppTestCase):
    def settings(self):
        self.host.settings_button.click()
        self.app.processEvents()
        self.assertTrue(self.host.settings_dialog.isVisible())
        return self.host.settings_dialog

    def restart(self):
        self.host.close()
        self.host = Host(QSettings(self.preferences.fileName(), QSettings.IniFormat))
        self.addCleanup(self.host.close)
        self.host.show()
        self.app.processEvents()

    def background(self):
        self.app.processEvents()
        return self.host.grab().toImage().pixelColor(4, 4)

    def test_two_choices_persist_and_startup_does_not_open_players(self):
        dialog = self.settings()
        self.assertEqual(len(dialog.findChildren(QComboBox)), 2)
        combo = dialog.theme_combo
        self.assertEqual([combo.itemText(i) for i in range(combo.count())],
                         ["Системная", "Светлая", "Тёмная"])
        self.assertEqual((combo.currentIndex(), dialog.save_combo.currentIndex()), (0, 0))
        for index in (1, 2, 0):
            dialog.theme_combo.setCurrentIndex(index)
            dialog.save_combo.setCurrentIndex(1)
            background = self.background()
            self.restart()
            self.assertFalse(self.host.players.isVisible())
            self.assertEqual(self.background(), background)
            dialog = self.settings()
            self.assertEqual((dialog.theme_combo.currentIndex(), dialog.save_combo.currentIndex()),
                             (index, 1))

    def test_unknown_preferences_default_to_system_and_manual(self):
        self.preferences.setValue(THEME_KEY, "obsolete")
        self.preferences.setValue(SAVE_MODE_KEY, "obsolete")
        self.preferences.sync()
        self.restart()
        dialog = self.settings()
        self.assertEqual(dialog.theme_combo.currentIndex(), 0)
        self.assertEqual(dialog.save_combo.currentIndex(), 0)

    def test_only_system_theme_follows_os_changes(self):
        dialog = self.settings()
        hints = self.app.styleHints()
        original = hints.colorScheme()
        self.addCleanup(hints.colorSchemeChanged.emit, original)
        hints.colorSchemeChanged.emit(Qt.ColorScheme.Dark)
        dark = self.background()
        hints.colorSchemeChanged.emit(Qt.ColorScheme.Light)
        light = self.background()
        self.assertGreater(light.lightness(), dark.lightness())
        for choice, system, expected in ((1, Qt.ColorScheme.Dark, light),
                                         (2, Qt.ColorScheme.Light, dark)):
            dialog.theme_combo.setCurrentIndex(choice)
            hints.colorSchemeChanged.emit(system)
            self.assertEqual(self.background(), expected)

    def test_theme_preserves_map_fog_zoom_preview_and_live_pixels(self):
        self.load("cyan")
        self.host.cells_button.click()
        self.click()
        self.host.player_zoom.plus.click()
        self.host.host_zoom.plus.click()
        self.host.show_help()
        self.app.processEvents()
        help_text = self.host.help_dialog.findChild(QTextBrowser)
        content = help_text.toPlainText()
        dialog = self.settings()
        dialog.save_combo.setCurrentIndex(1)
        path = self.path.with_suffix(".fow")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            self.host.save_button.click()
        self.app.processEvents()
        frame = self.view.frame.copy()
        source = self.view.source.copy()
        host_map = self.view.grab().toImage()
        preview, live = self.preview_screen(), self.screen()
        with patch.object(Session, "save") as write:
            for index in (1, 2, 0):
                dialog.theme_combo.setCurrentIndex(index)
                self.app.processEvents()
                self.assertEqual(self.view.grab().toImage(), host_map)
                self.assertEqual(self.preview_screen(), preview)
                self.assertEqual(self.screen(), live)
                self.assertEqual(self.view.source, source)
                self.assertEqual(self.view.frame, frame)
                self.assertEqual(help_text.toPlainText(), content)
            QTest.qWait(900)
            write.assert_not_called()
        self.host.blackout.click()
        dialog.theme_combo.setCurrentIndex(1)
        self.check_black()
        self.assertEqual(self.preview_screen(), preview)
        QTest.keyClick(dialog, Qt.Key_Z, Qt.ControlModifier)
        QTest.keyClick(dialog, Qt.Key_Escape)
        self.assertFalse(dialog.isVisible())
        self.assertEqual(self.view.frame, frame)
        self.assertTrue(self.host.blackout.isChecked())

    def test_save_prompt_tracks_mode_without_enabling_writes(self):
        self.load()
        dialog = self.settings()
        dialog.save_combo.setCurrentIndex(1)
        self.assertIn("автосохранения", self.host.session_status.text())
        dialog.save_combo.setCurrentIndex(0)
        self.assertNotIn("автосохранения", self.host.session_status.text())
        self.assertFalse(list(self.path.parent.glob("*.fow")))


if __name__ == "__main__":
    unittest.main()
