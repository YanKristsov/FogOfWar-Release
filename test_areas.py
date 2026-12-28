"""Rectangle notes are private local data, including after a session restart."""

import sqlite3
from contextlib import closing
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt, QSettings
from PySide6.QtTest import QTest, QSignalSpy
from PySide6.QtWidgets import QPushButton, QFileDialog

from main import Host
from session import ViewState
from test_app import GridTestCase


class AreaTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)
        self.panel = self.host.notes
        self.file = self.path.with_suffix(".fow")
        self.key = (1, 1, 4, 2)

    def add(self):
        if not self.view.comment_mode:
            self.host.comments_button.click()
        self.drag(QPoint(225,125),QPoint(75,75))
        self.assertEqual(self.view.comment_cell, self.key)
        self.panel.editor.setPlainText("Прямоугольная комната")
        self.app.processEvents()

    def public(self):
        return self.screen(), self.preview_screen(), ViewState.capture(self.players.camera)

    def test_rectangle_single_anchor_and_bubble_go_to_correct_note(self):
        self.drag(QPoint(5,5),QPoint(395,195))
        before = self.public()
        self.add()
        self.assertEqual(len(self.view.comments), 1)
        self.assertEqual(self.host.comment_count.text(), "1")
        self.host.comment_count.click()
        self.assertEqual(self.panel.results.count(), 1)
        self.click(pos=QPoint(75,75))
        self.assertEqual(self.view.comment_cell, self.key)
        self.assertEqual(self.panel.editor.toPlainText(), "Прямоугольная комната")
        self.click(pos=QPoint(225,125))
        self.assertEqual(self.view.comment_cell, (4,2))
        self.panel.editor.setPlainText("Сундук")
        self.assertEqual(self.host.comment_count.text(), "2")
        self.host.comment_count.click()
        self.panel.search.setText("кОмнАТА")
        self.assertEqual(self.panel.results.count(), 1)
        QTest.keyClick(self.panel.search, Qt.Key_Return)
        self.assertEqual(self.view.comment_cell, self.key)
        self.assertEqual(self.public(), before)

    def test_remove_from_filtered_list_without_jump_and_preserve_cell(self):
        self.click(pos=QPoint(75,75))
        self.host.comments_button.click()
        self.click(pos=QPoint(75,75))
        self.panel.editor.setPlainText("Старый текст")
        self.add()
        self.assertEqual(self.host.comment_count.text(), "2")
        self.host.comment_count.click()
        self.panel.search.setText("прям")
        self.app.processEvents()
        items = self.panel.results
        item = items.item(0)
        self.assertEqual(item.data(Qt.UserRole), self.key)
        remove = items.itemWidget(item).findChild(QPushButton, "removeComment")
        self.assertTrue(remove.isVisible())
        spy = QSignalSpy(self.panel.jump)
        state, public = ViewState.capture(self.view.camera), self.public()
        QTest.mouseClick(remove, Qt.LeftButton)
        self.app.processEvents()
        self.assertEqual(spy.count(), 0)
        self.assertEqual(self.panel.search.text(), "прям")
        self.assertEqual(items.count(), 0)
        self.assertEqual(self.host.comment_count.text(), "1")
        self.assertEqual(self.view.comments, {(1,1): "Старый текст"})
        self.assertEqual(state, ViewState.capture(self.view.camera))
        self.assertEqual(public, self.public())
        self.assertTrue(self.panel.flush())
        self.assertEqual(self.panel.store.load(self.path), self.view.comments)

    def test_restart_keeps_area_without_saving_other_changes(self):
        self.host.write_session(self.file)
        original = self.file.read_bytes()
        self.host.host_zoom.plus.click()
        self.host.host_zoom.fit.click()
        self.click(pos=QPoint(75,75))
        self.host.effects_button.click()
        self.host.effect_controls.tools['fire'].click()
        self.click(pos=QPoint(100,120))
        self.add()
        self.host.close()
        self.assertEqual(original, self.file.read_bytes())
        preferences = QSettings(self.preferences.fileName(), QSettings.IniFormat)
        host = Host(preferences)
        self.addCleanup(host.close)
        host.show()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
            host.open_session_button.click()
        self.assertEqual(host.view.comments, {self.key: "Прямоугольная комната"})
        self.assertFalse(host.view.effects.elements)
        self.assertEqual(host.comment_count.text(), "1")
        self.assertEqual(host.view.frame.pixel(75,75), 0)
        self.assertFalse(host.players.isVisible())
        self.assertEqual(original, self.file.read_bytes())

    def test_area_follows_turn_and_search_after_wheel_zoom(self):
        self.host.host_zoom.turn_right.click()
        self.host.comments_button.click()
        self.drag(QPoint(212,37),QPoint(187,112))
        self.assertEqual(self.view.comment_cell, self.key)
        self.panel.editor.setPlainText("Проверка поворота")
        self.host.comment_count.click()
        self.click(pos=QPoint(212,37))
        self.assertEqual(self.panel.editor.toPlainText(), "Проверка поворота")
        for _ in range(8):
            self.host.host_zoom.plus.click()
        self.host.comment_count.click()
        self.panel.first_result()
        self.assertEqual(self.view.comment_cell, self.key)
        v = self.view
        rect = v.camera.image_rect(v.viewport())
        for pt in (QPoint(50,50), QPoint(250,150)):
            point = rect.topLeft() + pt * (rect.width()/400)
            self.assertTrue(v.viewport().contains(v.camera.transform(v.viewport()).map(point)))
        self.check_black()

    def test_load_old_sqlite_table_then_migrate_both_notes_to_first_save(self):
        with closing(sqlite3.connect(self.panel.store.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS comments (owner TEXT, col INTEGER, row INTEGER, "
                       "body TEXT, PRIMARY KEY (owner, col, row))")
            db.execute("INSERT INTO comments VALUES (?,?,?,?)",
                       (self.panel.store.owner, 7, 1, "Было до обновления"))
        self.panel.load(self.path)
        self.assertEqual(self.view.comments[(7,1)],"Было до обновления")
        self.add()
        self.host.write_session(self.file)
        self.assertTrue(self.panel.flush())
        self.assertEqual(self.panel.store.load(self.file), self.view.comments)
        self.assertEqual(self.panel.store.load(self.path), {})
