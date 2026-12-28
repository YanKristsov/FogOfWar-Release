"""Imported pictures must not become fog pixels or share a transform."""

import shutil
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox, QPushButton

from prop_layer import local_rect
from prop_models import Props
from session import Session, ViewState
from test_app import GridTestCase


class PropTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)
        self.host.activateWindow()
        self.view.setFocus()
        self.app.processEvents()
        self.layer = self.view.props
        self.panel = self.host.prop_controls
        self.file = self.path.with_suffix(".fow")
        self.png = self.path.with_name("Вывеска.png")
        self.webp = self.path.with_name("Кресло.webp")
        image = QImage(80, 40, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.fillRect(QRect(5, 5, 70, 30), Qt.red)
            painter.fillRect(QRect(10, 5, 10, 12), Qt.yellow)
        self.assertTrue(image.save(str(self.png)))
        image.setPixelColor(40, 20, QColor("#8857ca"))
        self.assertTrue(image.save(str(self.webp), "webp", 100))

    def enable(self):
        if not self.layer.active:
            self.host.props_button.click()
        self.assertTrue(self.panel.isVisible())

    def load_props(self, *paths):
        self.enable()
        with patch.object(QFileDialog, "getOpenFileNames",
                          return_value=([str(p) for p in paths], "")):
            self.panel.load_button.click()
        self.app.processEvents()

    def load_samples(self):
        samples = Path(__file__).with_name("Таверна")
        self.load_props(*sorted(p for p in samples.iterdir() if p.suffix in (".png", ".webp")))

    def pick(self, name):
        dialog = self.panel.library
        if not dialog.isVisible():
            self.panel.catalogue.click()
        self.app.processEvents()
        self.assertTrue(dialog.isVisible())
        lst = dialog.list
        i = next(i for i, asset in enumerate(self.layer.state.assets) if asset.name == name)
        item = lst.item(i)
        self.assertFalse(item.icon().isNull())
        QTest.mouseClick(lst.viewport(), Qt.LeftButton, pos=lst.visualItemRect(item).center())
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        self.assertEqual(self.layer.asset, i)
        self.assertTrue(self.layer.placing)

    def reopen(self, path):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertTrue(self.host.blackout.isChecked())
        if self.players.isVisible():
            self.check_black()

    def show_layers(self):
        self.panel.layers_button.click()
        self.app.processEvents()
        self.assertTrue(self.panel.layers.isVisible())
        return self.panel.layers.objects

    def move_row(self, rows, source, target, *, cancel=False):
        original = self.layer.state
        start = rows.visualItemRect(rows.item(source)).center()
        start.setX(rows.viewport().width() - 16)
        end = rows.visualItemRect(rows.item(target)).center()
        QTest.mousePress(rows.viewport(), Qt.LeftButton, pos=start)
        QTest.mouseMove(rows.viewport(), end)
        self.assertIs(self.layer.state, original)
        if cancel:
            QTest.keyClick(rows, Qt.Key_Escape)
        QTest.mouseRelease(rows.viewport(), Qt.LeftButton, pos=end)
        self.app.processEvents()

    def test_tool_order_and_switching(self):
        host = self.host
        buttons = (host.comment_count, host.effects_button, host.spells_button,
                   host.props_button, host.settings_button, host.help_button)
        for left, right in zip(buttons, buttons[1:]):
            self.assertLess(left.geometry().right(), right.geometry().left())
        for i, button in enumerate(buttons[1:4]):
            button.click()
            self.app.processEvents()
            self.assertTrue(button.isChecked())
            layers = self.view.effects, self.view.spells, self.layer
            self.assertEqual([layer.active for layer in layers], [n == i for n in range(3)])

    def test_reorder_updates_both_frames_without_touching_fog_and_undo_is_atomic(self):
        self.drag(QPoint(1, 1), QPoint(199, 199))
        fog = self.view.frame.copy()
        blue = QImage(80, 40, QImage.Format_ARGB32)
        blue.fill(Qt.blue)
        self.assertTrue(blue.save(str(self.webp), "webp", 100))
        self.load_props(self.png, self.webp)
        self.pick(self.png.name)
        self.click(pos=QPoint(190, 90))
        self.click(pos=QPoint(70, 90))
        self.pick(self.webp.name)
        self.click(pos=QPoint(190, 90))
        original = self.layer.state
        bottom, other, top = original.pieces
        rows = self.show_layers()
        self.assertEqual(rows.count(), 3)
        self.assertIn(self.webp.stem, rows.item(0).text())
        self.assertIn(self.png.stem, rows.item(1).text())
        self.assertIn(self.png.stem, rows.item(2).text())
        self.assertNotEqual(rows.item(1).text(), rows.item(2).text())

        def verify(color):
            image = self.view.grab().toImage()
            scale = image.devicePixelRatio()
            self.assertEqual(image.pixelColor(round(185*scale), round(89*scale)), QColor(color))
            self.assertEqual(self.host.preview.frame, self.players.frame)
            self.assertEqual(self.players.frame.pixelColor(185, 89), QColor(color))
            self.assertEqual(self.players.frame.copy(200, 0, 200, 200), fog.copy(200, 0, 200, 200))
            self.assertEqual(self.view.frame, fog)

        verify(Qt.blue)
        changes = QSignalSpy(self.layer.changed)
        self.move_row(rows, 2, 0, cancel=True)
        self.assertEqual(changes.count(), 0)
        self.move_row(rows, 2, 0)
        self.assertEqual(changes.count(), 1)
        self.assertEqual(self.layer.state.pieces, (other, top, bottom))
        self.assertIs(self.layer.selected, bottom)
        self.assertEqual(rows.currentRow(), 0)
        verify(Qt.red)
        self.undo(rows)
        self.assertIs(self.layer.state, original)
        self.assertEqual(rows.currentRow(), 2)
        verify(Qt.blue)
        self.move_row(rows, 0, 2)
        self.assertEqual(self.layer.state.pieces, (top, bottom, other))
        verify(Qt.red)
        self.undo(rows)
        verify(Qt.blue)
        self.host.cells_button.click()
        self.assertFalse(self.panel.layers.isVisible())

    def test_distinct_identical_copies_can_swap_and_be_undone(self):
        self.load_props(self.png)
        self.assertFalse(self.panel.layers_button.isEnabled())
        for _ in range(2):
            self.click(pos=QPoint(100, 100))
        first, second = self.layer.state.pieces
        self.assertEqual(first, second)
        rows = self.show_layers()
        self.assertEqual(rows.count(), 2)
        self.move_row(rows, 0, 1)
        self.assertIs(self.layer.state.pieces[0], second)
        self.assertEqual(rows.currentRow(), 1)
        self.undo(rows)
        self.assertIs(self.layer.state.pieces[0], first)
        self.assertEqual(rows.currentRow(), 0)
        self.assertEqual(rows.count(), 2)

    def test_layer_order_persists_in_both_save_modes_while_blacked_out(self):
        self.drag(QPoint(1, 1), QPoint(399, 199))
        self.enable()
        self.load_samples()
        self.pick("Стол.png")
        self.click(pos=QPoint(180, 90))
        self.layer.edit(size=132, angle=27)
        self.pick("Бочка.webp")
        self.click(pos=QPoint(190, 90))
        original = self.layer.state
        self.assertTrue(self.host.write_session(self.file))
        self.host.blackout.click()
        self.move_row(self.show_layers(), 0, 1)
        moved = self.layer.state
        self.assertEqual(moved.pieces, original.pieces[::-1])
        self.assertEqual(Session.read(self.file).props, original)
        self.check_black()
        prepared = self.host.preview.frame.copy()
        self.host.save_button.click()
        self.reopen(self.file)
        self.assertEqual(self.layer.state, moved)
        self.assertEqual(self.host.preview.frame, prepared)
        self.enable()
        rows = self.show_layers()
        self.assertIn("Стол", rows.item(0).text())
        self.host.save_mode = "auto"
        self.host.save_button.click()
        self.move_row(rows, 1, 0)
        self.assertTrue(self.host._autosave.isActive())
        self.host.flush_autosave()
        self.assertEqual(Session.read(self.file).props, original)
        self.check_black()

    def test_import_choose_reuse_delete_and_undo_to_empty(self):
        self.load_props(self.png, self.webp)
        self.assertEqual(self.panel.library.list.count(), 2)
        self.pick(self.webp.name)
        self.click(pos=QPoint(80, 90))
        self.click(pos=QPoint(250, 90))
        first, second = self.layer.state.pieces
        self.assertEqual(first.asset, second.asset)
        self.assertEqual(replace(first, x=250), second)
        self.pick(self.png.name)
        self.click(pos=QPoint(170, 40))
        three = self.layer.state
        self.assertEqual([p.asset for p in three.pieces], [1, 1, 0])
        rows = self.show_layers()
        QTest.mouseClick(rows.viewport(), Qt.LeftButton, pos=rows.visualItemRect(rows.item(1)).center())
        self.panel.delete.click()
        self.assertEqual(self.layer.state.pieces, (first, three.pieces[2]))
        self.undo()
        self.assertEqual(self.layer.state, three)
        self.assertEqual(self.layer.selected, second)
        for count in (2, 1, 0):
            self.undo()
            self.assertEqual(len(self.layer.state.pieces), count)
        self.undo()
        self.assertEqual(self.layer.state, Props())
        self.assertFalse(self.host.undo_button.isEnabled())
        self.assertFalse(self.panel.catalogue.isEnabled())

    def test_tavern_both_formats_and_duplicates_do_not_duplicate_assets(self):
        self.enable()
        buttons = [button.text() for button in self.panel.findChildren(QPushButton)]
        self.assertNotIn("Таверна", buttons)
        self.assertIn("Загрузить…", buttons)
        self.assertIn("Удалить", buttons)
        self.load_samples()
        self.pick("Стул.webp")
        self.assertEqual(len(self.layer.state.assets), 8)
        self.assertEqual({Path(a.name).suffix for a in self.layer.state.assets}, {".webp", ".png"})
        self.click(pos=QPoint(100, 100))
        self.load_samples()
        self.pick("Стол.png")
        self.click(pos=QPoint(200, 100))
        self.assertEqual(len(self.layer.state.assets), 8)
        self.assertTrue(all(a.image.pixelColor(0, 0).alpha() == 0 for a in self.layer.state.assets))
        self.undo()
        self.undo()
        self.assertFalse(self.layer.state.pieces)

    def test_cancel_or_invalid_import_is_atomic(self):
        self.load_props()
        self.assertEqual(self.layer.state, Props())
        bad = self.path.with_name("Повреждён.png")
        bad.write_bytes(b"broken")
        with patch.object(QMessageBox, "warning") as warning:
            self.load_props(self.png, bad)
        warning.assert_called_once()
        self.assertEqual(self.layer.state, Props())
        self.assertFalse(self.host.undo_button.isEnabled())

    def test_drag_scale_and_rotate_around_center_are_independent_single_gestures(self):
        self.load_props(self.png)
        self.click(pos=QPoint(80, 90))
        self.click(pos=QPoint(320, 120))
        self.panel.select.click()
        original = self.layer.state
        def cameras():
            return ViewState.capture(self.view.camera), ViewState.capture(self.players.camera)
        before = cameras()
        changes = QSignalSpy(self.layer.changed)
        self.drag(QPoint(76, 83), QPoint(96, 93))
        self.assertEqual(self.layer.selected, replace(original.pieces[0], x=100, y=100))
        self.assertEqual(changes.count(), 1)
        self.panel.size_box.setValue(80)
        self.assertEqual(changes.count(), 2)
        self.drag(QPoint(140, 120), QPoint(160, 130))
        self.assertEqual(changes.count(), 3)
        self.assertEqual(self.layer.selected.size, 120)
        self.assertEqual(local_rect(self.layer.selected, self.layer.state.assets[0].image),
                         QRectF(-60, -30, 120, 60))
        self.drag(QPoint(100, 48), QPoint(145, 55))
        self.assertEqual(changes.count(), 4)
        self.assertEqual(self.layer.selected, replace(original.pieces[0], x=100, y=100, size=120, angle=45))
        self.assertEqual(self.layer.state.pieces[1], original.pieces[1])
        self.assertEqual(cameras(), before)
        self.undo()
        self.assertEqual((self.layer.selected.angle, self.layer.selected.size), (0, 120))
        self.undo()
        self.assertEqual(self.layer.selected.size, 80)
        self.undo()
        self.undo()
        self.assertEqual(self.layer.state, original)

    def test_numeric_entry_fractional_angle_and_size_then_keyboard_undo(self):
        self.load_props(self.png)
        self.click(pos=QPoint(110, 110))
        start = self.layer.selected
        for field, number in ((self.panel.size_box, 114.5), (self.panel.angle_box, 32.75)):
            field.setFocus()
            field.selectAll()
            QTest.keyClicks(field, field.locale().toString(number, "f", 2))
            QTest.keyClick(field, Qt.Key_Return)
            self.app.processEvents()
        self.assertEqual(self.layer.selected, replace(start, size=114.5, angle=32.75))
        self.undo()
        self.assertEqual(self.layer.selected, replace(start, size=114.5))
        self.undo()
        self.assertEqual(self.layer.selected, start)

    def test_partial_fog_rehide_and_no_handles_in_either_player_view(self):
        self.drag(QPoint(2, 2), QPoint(199, 199))
        fog = self.view.frame.copy()
        self.load_props(self.png)
        empty = self.view.grab().toImage()
        self.click(pos=QPoint(200, 100))
        self.panel.size_box.setValue(80)
        self.assertNotEqual(self.view.grab().toImage(), empty)
        public = self.host.preview.frame.copy()
        self.assertEqual(self.players.frame, public)
        self.assertEqual(public.pixelColor(190, 100), QColor(Qt.red))
        self.assertEqual(public.pixelColor(161, 100), QColor(Qt.cyan))
        self.assertEqual(public.copy(200, 0, 200, 200), fog.copy(200, 0, 200, 200))
        self.assertEqual(self.view.frame, fog)
        screens = self.screen(), self.preview_screen()
        self.click(pos=QPoint(40, 40))
        self.assertEqual(screens, (self.screen(), self.preview_screen()))
        self.click(pos=QPoint(190, 100))
        self.assertEqual(screens, (self.screen(), self.preview_screen()))
        self.host.cells_button.click()
        self.drag(QPoint(1, 1), QPoint(399, 199), Qt.RightButton)
        self.check_black()
        self.assertEqual(self.host.preview.frame, self.view.frame)
        self.assertTrue(self.layer.state.pieces)
        self.undo()
        self.assertEqual(self.players.frame, public)
        self.undo()
        self.undo()
        self.assertEqual(self.players.frame, fog)

    def test_unfinished_move_not_published_or_saved_and_esc_cancels(self):
        self.drag(QPoint(1, 1), QPoint(399, 199))
        self.load_props(self.webp)
        self.click(pos=QPoint(90, 80))
        self.panel.select.click()
        original = self.layer.state
        public = self.players.frame.copy()
        host = self.view.grab().toImage()
        QTest.mousePress(self.view, Qt.LeftButton, pos=QPoint(90, 80))
        QTest.mouseMove(self.view, QPoint(270, 120))
        self.assertNotEqual(self.view.grab().toImage(), host)
        self.assertEqual(self.players.frame, public)
        self.assertEqual(self.host.preview.frame, public)
        self.assertTrue(self.host.write_session(self.file, copy=True))
        self.assertEqual(Session.read(self.file).props, original)
        QTest.keyClick(self.view, Qt.Key_Escape)
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=QPoint(270, 120))
        self.assertFalse(self.layer.active)
        self.assertEqual(self.layer.state, original)
        self.assertEqual(self.players.frame, public)

    def test_alpha_during_rotation_and_existing_effects_stay_above_props(self):
        self.drag(QPoint(1, 1), QPoint(199, 199))
        image = QImage(90, 70, QImage.Format_ARGB32)
        image.fill(QColor(255, 0, 0, 128))
        self.assertTrue(image.save(str(self.png)))
        self.load_props(self.png)
        self.click(pos=QPoint(190, 100))
        self.layer.edit(angle=41)
        public = self.host.preview.frame
        self.assertEqual(public.pixelColor(190, 100), QColor(128, 127, 127))
        self.assertEqual(public.pixelColor(205, 100).alpha(), 0)
        mask = self.view.frame.convertToFormat(QImage.Format_Alpha8)
        self.assertEqual(public.convertToFormat(QImage.Format_Alpha8), mask)
        self.host.effects_button.click()
        self.host.effect_controls.tools["fire"].click()
        self.click(pos=QPoint(190, 100))
        self.assertEqual(public, self.players.frame)
        self.host.effect_controls.visibility.click()
        self.assertNotEqual(self.players.frame, public)
        self.assertEqual(self.players.frame.convertToFormat(QImage.Format_Alpha8), mask)
        self.assertEqual(self.players.frame, self.host.preview.frame)
        self.assertEqual(self.players.frame, self.view.effects.player_frame(public))

    def test_clear_map_discards_library_and_handles_cannot_reveal_fog(self):
        self.load_props(self.webp)
        self.click(pos=QPoint(80, 80))
        self.panel.select.click()
        self.drag(QPoint(80, 39), QPoint(125, 80))
        self.assertEqual(self.layer.selected.angle, 90)
        self.check_black()
        self.assertEqual(self.host.preview.frame, self.view.frame)
        self.panel.catalogue.click()
        self.select(self.path)
        self.assertEqual(self.layer.state, Props())
        self.assertEqual(self.panel.library.list.count(), 0)
        self.assertFalse(self.panel.library.isVisible())
        self.assertFalse(self.host.undo_button.isEnabled())

    def test_rotated_zoomed_and_shifted_map_uses_original_coordinates(self):
        self.drag(QPoint(1, 1), QPoint(399, 199))
        self.load_props(self.png)
        self.click(pos=QPoint(200, 100))
        self.layer.edit(size=44, angle=90)
        self.host.turn_host(90)
        camera = self.view.camera
        screen = self.view.viewport()
        camera.zoom_by(6, screen)
        camera.pan(QPointF(10, 12), screen)
        before = ViewState.capture(camera), ViewState.capture(self.players.camera)
        def at(x, y):
            rect = camera.image_rect(screen)
            return camera.transform(screen).map(rect.topLeft()+QPointF(x, y)*rect.width()/400).toPoint()
        self.drag(at(200, 117), at(212, 104))
        self.assertEqual(self.layer.selected.x, 212)
        self.assertEqual(self.layer.selected.y, 87)
        self.assertEqual(self.players.frame.pixelColor(212, 104), QColor(Qt.red))
        self.assertEqual(self.players.frame.pixelColor(200, 117), QColor(Qt.cyan))
        self.drag(at(234, 87), at(234, 65))
        self.assertEqual(self.layer.selected.angle, 45)
        self.assertEqual((ViewState.capture(camera), ViewState.capture(self.players.camera)), before)
        self.assertEqual(self.host.preview.frame, self.players.frame)

    def test_overlap_select_lower_copy_and_shared_undo_with_effects_and_fog(self):
        self.click(pos=QPoint(75, 75))
        fog = self.view.frame.copy()
        self.host.effects_button.click()
        self.host.effect_controls.tools["fire"].click()
        self.click(pos=QPoint(75, 75))
        self.load_props(self.png)
        self.click(pos=QPoint(75, 75))
        self.click(pos=QPoint(75, 75))
        rows = self.show_layers()
        QTest.mouseClick(rows.viewport(), Qt.LeftButton, pos=rows.visualItemRect(rows.item(1)).center())
        self.drag(QPoint(75, 75), QPoint(225, 75))
        self.assertEqual([p.x for p in self.layer.state.pieces], [225, 75])
        self.undo()
        self.assertEqual([p.x for p in self.layer.state.pieces], [75, 75])
        self.undo()
        self.undo()
        self.undo()
        self.assertEqual(self.layer.state, Props())
        self.assertTrue(self.view.effects.elements)
        self.undo()
        self.assertFalse(self.view.effects.elements)
        self.assertEqual(self.view.frame, fog)
        self.undo()
        self.expect_rect(QRect())

    def test_relocate_fow_and_map_only_then_open_again_black_and_disconnected(self):
        self.drag(QPoint(1, 1), QPoint(399, 199))
        self.load_props(self.png, self.webp)
        self.pick(self.png.name)
        self.click(pos=QPoint(80, 110))
        self.click(pos=QPoint(220, 110))
        self.layer.edit(angle=37.15, size=96.25)
        self.pick(self.webp.name)
        self.click(pos=QPoint(300, 80))
        saved = self.layer.state
        public = self.players.frame.copy()
        self.assertTrue(self.host.write_session(self.file))
        self.layer.edit(angle=182)
        self.panel.delete.click()
        self.assertEqual(Session.read(self.file).props, saved)
        portable = self.file.parent / "Новая папка"
        portable.mkdir()
        for file in (self.path, self.file):
            shutil.move(file, portable / file.name)
        self.png.unlink()
        self.webp.unlink()
        self.reopen(portable/self.file.name)
        self.assertEqual(self.layer.state, saved)
        self.assertEqual(self.host.preview.frame, public)
        self.assertFalse(self.host.undo_button.isEnabled())
        self.host.blackout.click()
        self.assertEqual(self.players.frame, public)
        self.players.close()
        self.reopen(portable/self.file.name)
        self.assertFalse(self.players.isVisible())
        self.enable()
        self.pick(self.webp.name)
        self.click(pos=QPoint(80, 35))
        self.assertEqual(len(self.layer.state.pieces), 4)

    def test_blackout_manual_auto_and_snapshot(self):
        self.host.save_mode = "auto"
        self.host.blackout.click()
        self.drag(QPoint(1, 1), QPoint(399, 199))
        self.load_props(self.png)
        self.click(pos=QPoint(100, 100))
        self.assertFalse(self.host._autosave.isActive())
        self.assertTrue(self.host.write_session(self.file))
        self.layer.edit(angle=342, size=90)
        self.assertTrue(self.host._autosave.isActive())
        self.host.flush_autosave()
        saved = self.layer.state
        self.assertEqual(Session.read(self.file).props, saved)
        self.host.save_mode = "manual"
        self.drag(QPoint(100, 100), QPoint(260, 70))
        self.assertFalse(self.host._autosave.isActive())
        copy = self.path.with_name("Копия.fow")
        self.assertTrue(self.host.write_session(copy, copy=True))
        self.assertNotEqual(saved, self.layer.state)
        self.assertEqual(Session.read(copy).props, self.layer.state)
        self.assertEqual(Session.read(self.file).props, saved)
        self.check_black()
        self.host.blackout.click()
        self.assertEqual(self.players.frame, self.host.preview.frame)
        self.assertNotEqual(self.players.frame, self.view.frame)
