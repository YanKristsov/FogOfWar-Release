"""Session-level coverage for cell-side exits, independent of their rendering."""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from main import Host
from session import Session
from test_app import GridTestCase
from test_save_modes import IDLE_MS


class ExitStorageTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.file = self.path.with_name("Выходы.fow")
        self.view.adjust_grid(step=50)

    def choose(self, kind):
        button = self.host.exits_button
        self.assertTrue(button.isEnabled())
        button.menu().actions()[("public", "private").index(kind)].trigger()
        self.assertEqual(self.view.exit_kind, kind)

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
        self.assertTrue(self.host.blackout.isChecked())
        self.assertTrue(self.players.frame.isNull())
        self.assertIsNone(self.view.exit_kind)

    def test_manual_restart_keeps_saved_sides_and_ignores_later_edits(self):
        self.click(pos=QPoint(75, 75))
        self.host.mark_actions["trap"].trigger()
        self.click(pos=QPoint(75, 75))
        self.host.player_zoom.plus.click()
        self.save()
        before = Session.read(self.file)
        self.assertEqual(before.marks, {(1, 1): "trap"})

        self.choose("public")
        self.click(pos=QPoint(75, 52))
        self.click(pos=QPoint(97, 75))
        self.choose("private")
        self.click(pos=QPoint(75, 97))
        self.click(pos=QPoint(102, 75))  # Opposite side of the same boundary.
        saved = self.save()
        expected = {(1, 1, "top"): "public", (1, 1, "right"): "public",
                    (1, 1, "bottom"): "private", (2, 1, "left"): "private"}
        self.assertEqual(Session.read(self.file), replace(before, exits=expected))
        self.click(pos=QPoint(75, 52))
        self.click(Qt.RightButton, QPoint(102, 75))
        self.assertNotEqual(self.view.exits, expected)
        QTest.qWait(IDLE_MS)
        self.assertEqual(self.file.read_bytes(), saved)
        self.restart()
        self.assertEqual(self.file.read_bytes(), saved)
        self.reopen(self.file)
        self.assertFalse(self.players.isVisible())
        self.assertEqual(self.view.exits, expected)
        self.assertEqual(self.view.marks, before.marks)
        self.assertEqual(self.view.grid, before.grid)
        self.assertEqual(self.file.read_bytes(), saved)

    def test_auto_requires_save_then_writes_add_replace_and_last_removal(self):
        self.host.settings_button.click()
        combo = self.host.settings_dialog.save_combo
        combo.setCurrentIndex(combo.findData("auto"))
        self.host.settings_dialog.close()
        original = self.save()
        before = Session.read(self.file)
        self.reopen(self.file)
        self.choose("public")
        self.click(pos=QPoint(52, 75))
        QTest.qWait(IDLE_MS)
        self.assertEqual(self.file.read_bytes(), original)
        self.save()
        expected = {(1, 1, "left"): "public"}
        self.assertEqual(Session.read(self.file), replace(before, exits=expected))
        self.choose("private")
        self.assertFalse(self.host._autosave.isActive())
        self.click(pos=QPoint(52, 75))
        self.click(pos=QPoint(125, 52))
        QTest.qWait(IDLE_MS)
        expected = {(1, 1, "left"): "private", (2, 1, "top"): "private"}
        self.assertEqual(Session.read(self.file), replace(before, exits=expected))
        self.click(Qt.RightButton, QPoint(52, 75))
        self.restart()  # An immediate close must flush the pending change.
        self.reopen(self.file)
        self.assertEqual(self.view.exits, {(2, 1, "top"): "private"})
        self.assertEqual(Session.read(self.file), replace(before, exits=self.view.exits))

    def test_copy_is_independent_and_save_still_targets_original(self):
        self.choose("private")
        self.click(pos=QPoint(75, 97))
        original = self.save()
        self.choose("public")
        self.click(pos=QPoint(75, 97))
        self.click(pos=QPoint(152, 125))
        copy = self.path.with_name("Запасной выход.fow")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(copy), "")):
            self.host.save_copy_button.click()
        self.assertEqual(self.host.session_path, self.file)
        self.assertEqual(self.file.read_bytes(), original)
        snapshot = copy.read_bytes()
        self.click(Qt.RightButton, QPoint(75, 97))
        self.host.save_button.click()
        self.assertEqual(copy.read_bytes(), snapshot)
        self.reopen(copy)
        self.assertEqual(self.view.exits, {(1, 1, "bottom"): "public", (3, 2, "left"): "public"})
        self.reopen(self.file)
        self.assertEqual(self.view.exits, {(3, 2, "left"): "public"})

    def test_legacy_session_without_exits_clears_current_overlay(self):
        self.click(pos=QPoint(125, 75))
        original_frame = self.view.frame.copy()
        header, mask = self.save().split(b"\n", 1)
        metadata = json.loads(header)
        metadata.pop("exits", None)
        old = json.dumps(metadata).encode() + b"\n" + mask
        self.file.write_bytes(old)
        self.choose("public")
        self.click(pos=QPoint(125, 52))
        self.assertTrue(self.view.exits)
        self.reopen(self.file)
        self.assertEqual(Session.read(self.file).exits, {})
        self.assertEqual(self.view.exits, {})
        self.assertEqual(self.view.frame, original_frame)
        self.assertEqual(self.file.read_bytes(), old)


if __name__ == "__main__":
    unittest.main()
