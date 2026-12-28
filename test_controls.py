"""Brush precision, named frames and keyboard focus in the host window."""

from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialogButtonBox, QFileDialog, QInputDialog, QMessageBox

from prop_models import Asset
from session import Session, ViewState
from test_app import GridTestCase


class MapControlsTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=50)
        self.host.activateWindow()
        self.view.setFocus()
        self.app.processEvents()
        self.file = self.path.with_suffix(".fow")

    def test_all_integer_brush_sizes_share_one_setting_and_match_stamp(self):
        h = self.host
        h.brush_button.click()
        slider = h.slider
        self.assertEqual((slider.minimum(), slider.maximum(), slider.singleStep(),
                          slider.pageStep()), (1, 30, 1, 1))
        slider.setValue(1)
        for shape, sizes, button in [(0, range(1, 31), h.larger), (1, range(30, 0, -1), h.smaller)]:
            h.brush_shape.setCurrentIndex(shape)
            for size in sizes:
                self.assertEqual(slider.value(), size)
                self.assertEqual(self.view.diameter, 2 * size)  # 200 px short side
                self.assertEqual(h.percent.text(), f"{size} %")
                self.click(pos=QPoint(200, 100))
                for delta, expected in ((-size-1, 0), (-size, 255), (size-1, 255), (size, 0)):
                    self.assertEqual(self.view.frame.pixelColor(200 + delta, 100).alpha(), expected)
                self.view.undo()
                button.click()
        self.assertEqual(slider.value(), 1)

    def key(self, key, field=None):
        QTest.keyClick(field or self.view, key, Qt.ControlModifier)
        self.app.processEvents()

    def test_delete_on_selected_copy_or_effect_then_undo_keeps_stack_and_fog(self):
        v, h = self.view, self.host
        self.drag(QPoint(2, 2), QPoint(199, 198))
        fog = v.frame.copy()
        h.props_button.click()
        v.props.add_assets([Asset.from_path(self.path)])
        for x in (185, 190, 195):
            self.click(pos=QPoint(x, 90))
        v.props.select(1)
        v.props.edit(size=81, angle=37)
        props = v.props.state
        h.effects_button.click()
        v.effects.choose("fire")
        for _ in range(3):
            self.click(pos=QPoint(190, 90))
        v.effects.select(1)
        effects = v.effects.elements
        for panel, layer in ((h.effect_controls, v.effects), (h.prop_controls, v.props)):
            if layer is v.props:
                h.props_button.click()
            before = self.players.frame.copy()
            rows = panel.layers.objects
            panel.layers_button.click()
            self.app.processEvents()
            QTest.mouseClick(rows.viewport(), Qt.LeftButton,
                             pos=rows.visualItemRect(rows.item(1)).center())
            self.assertEqual(layer.index, 1)
            QTest.keyClick(v, Qt.Key_Delete)
            self.assertIsNone(layer.selected)
            QTest.keyClick(v, Qt.Key_Delete)
            if layer is v.effects:
                self.assertEqual(len(v.effects.elements), 2)
                self.assertIs(v.effects.elements[0], effects[0])
                self.assertIs(v.effects.elements[1], effects[2])
                self.assertIs(v.props.state, props)
            else:
                self.assertEqual(v.props.state.pieces, (props.pieces[0], props.pieces[2]))
                self.assertIs(v.effects.elements, effects)
            self.undo()
            self.assertIs(v.props.state, props)
            self.assertIs(v.effects.elements, effects)
            self.assertEqual(layer.index, 1)
            self.assertEqual(rows.currentRow(), 1)
            self.assertEqual(v.frame, fog)
            self.assertEqual(self.players.frame, before)
            self.assertEqual(h.preview.frame, before)

    def test_delete_does_not_target_inactive_tools_spells_or_text(self):
        v, h = self.view, self.host
        h.effects_button.click()
        v.effects.choose("fire")
        self.click(pos=QPoint(75, 75))
        effects = v.effects.elements
        h.props_button.click()
        v.props.add_assets([Asset.from_path(self.path)])
        self.click(pos=QPoint(75, 75))
        v.props.select(0)
        props = v.props.state
        field = h.prop_controls.size_box
        field.setFocus()
        field.lineEdit().setCursorPosition(0)
        original = field.text()
        QTest.keyClick(field, Qt.Key_Delete)
        self.assertEqual(field.text(), original[1:])
        self.assertIs(v.props.state, props)
        QTest.keyClick(field, Qt.Key_Return)
        self.assertEqual(len(v.props.state.pieces), 1)
        self.assertEqual(v.props.selected.size, 5)
        props = v.props.state
        h.spells_button.click()
        self.click(pos=QPoint(125, 75))
        spells = v.spells.items
        self.assertTrue(spells)
        QTest.keyClick(v, Qt.Key_Delete)
        self.assertIs(v.spells.items, spells)
        h.cells_button.click()
        QTest.keyClick(v, Qt.Key_Delete)
        h.comments_button.click()
        self.click(pos=QPoint(125, 75))
        editor = h.notes.editor
        editor.setFocus()
        QTest.keyClicks(editor, "abc")
        QTest.keyClick(editor, Qt.Key_Home)
        QTest.keyClick(editor, Qt.Key_Delete)
        self.assertEqual(editor.toPlainText(), "bc")
        self.assertIs(v.props.state, props)
        self.assertIs(v.effects.elements, effects)

    def test_delete_only_in_host_and_undo_restores_visible_effect(self):
        v, h = self.view, self.host
        self.click(pos=QPoint(175, 75))
        fog = v.frame.copy()
        h.effects_button.click()
        v.effects.choose("fire")
        self.click(pos=QPoint(190, 75))
        v.effects.toggle_visible()
        v.effects.select(0)
        public = self.players.frame.copy()
        self.assertNotEqual(public, fog)
        self.players.activateWindow()
        self.app.processEvents()
        QTest.keyClick(self.players, Qt.Key_Delete)
        self.assertEqual(self.players.frame, public)
        h.activateWindow()
        v.setFocus()
        self.app.processEvents()
        QTest.keyClick(v, Qt.Key_Delete)
        self.assertEqual(v.effects.elements, ())
        self.assertEqual(self.players.frame, fog)
        self.assertEqual(h.preview.frame, fog)
        self.undo()
        self.assertTrue(v.effects.selected.visible)
        self.assertEqual(self.players.frame, public)
        self.assertEqual(h.preview.frame, public)
        self.assertEqual(v.frame, fog)

    def test_shortcuts_change_only_requested_tool_or_player_framing(self):
        h = self.host
        point = QPoint(75, 75)
        self.click(pos=point)
        opened = self.view.frame.copy()
        self.key(Qt.Key_2)
        self.assertTrue(h.hide_tool.isChecked())
        self.click(pos=point)
        self.assertNotEqual(self.view.frame, opened)
        self.key(Qt.Key_Z)
        self.assertEqual(self.view.frame, opened)
        h.effects_button.click()
        self.key(Qt.Key_1)
        self.assertTrue(h.reveal.isChecked())
        self.assertFalse(self.view.effects.active)
        h.host_zoom.plus.click()
        h.player_zoom.plus.click()
        h.player_zoom.turn_left.click()
        host = ViewState.capture(self.view.camera)
        self.key(Qt.Key_0)
        self.assertEqual(ViewState.capture(h.preview.camera), ViewState(0, 200, 100, 270))
        self.assertEqual(host, ViewState.capture(self.view.camera))
        self.assertEqual(self.view.frame, opened)

    def test_typing_and_local_undo_do_not_trigger_map_actions(self):
        h = self.host
        self.click(pos=QPoint(75, 75))
        opened = self.view.frame.copy()
        h.player_zoom.plus.click()
        h.comments_button.click()
        self.click(pos=QPoint(175, 75))
        field = h.notes.editor
        field.setFocus()
        self.app.processEvents()
        QTest.keyClicks(field, "123")
        for key in (Qt.Key_2, Qt.Key_1, Qt.Key_0):
            self.key(key, field)
        self.assertEqual(field.toPlainText(), "123")
        self.assertTrue(h.comments_button.isChecked())
        self.assertFalse(h.hide_tool.isChecked())
        self.assertGreater(h.preview.camera.steps, 0)
        self.key(Qt.Key_Z, field)
        self.assertEqual(field.toPlainText(), "")
        self.assertEqual(self.view.frame, opened)

    def save_view(self, name, cancel=False):
        labels = []
        def finish():
            dialog = self.app.activeModalWidget()
            if not isinstance(dialog, QInputDialog):
                if dialog:
                    dialog.reject()
                return
            dialog.setTextValue(name)
            buttons = dialog.findChild(QDialogButtonBox)
            labels.append(buttons.button(QDialogButtonBox.Cancel).text())
            buttons.button(QDialogButtonBox.Cancel if cancel else QDialogButtonBox.Ok).click()
        QTimer.singleShot(0, finish)
        self.host.views_button.menu().actions()[0].trigger()
        self.assertEqual(labels, ["Отмена"])

    def test_cancel_view_in_russian_is_a_no_op(self):
        self.save_view("Тайник", cancel=True)
        self.assertFalse(self.host.preview.views)

    def test_two_named_views_restore_after_reopen_without_publishing_or_changing_fog(self):
        h = self.host
        self.click(pos=QPoint(175, 75))
        h.blackout.click()
        h.player_zoom.turn_right.click()
        for _ in range(6):
            h.player_zoom.plus.click()
        camera = h.preview.camera
        camera.pan(QPoint(20, 12), h.preview.viewport())
        tavern = ViewState.capture(camera)
        self.assertNotEqual((tavern.x, tavern.y), (200, 100))
        self.save_view("Таверна")
        h.player_zoom.turn_left.click()
        h.player_zoom.turn_left.click()
        h.player_zoom.fit.click()
        cellar = ViewState.capture(camera)
        self.save_view("Подвал")
        self.assertTrue(h.write_session(self.file))
        self.assertEqual(Session.read(self.file).views, {"Таверна": tavern, "Подвал": cellar})
        self.select(self.path)
        self.assertFalse(h.preview.views)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
            h.open_session_button.click()
        self.assertEqual(ViewState.capture(camera), cellar)
        h.host_zoom.plus.click()
        host = ViewState.capture(self.view.camera)
        original = self.view.frame.copy()
        menu = h.views_button.menu()
        for name, expected in [("Таверна", tavern), ("Подвал", cellar)]:
            next(a for a in menu.actions() if a.text() == name).trigger()
            self.assertEqual(ViewState.capture(self.players.camera), expected)
            self.assertEqual(ViewState.capture(self.view.camera), host)
            self.assertTrue(h.blackout.isChecked())
            self.check_black()
            self.assertEqual(self.view.frame, original)
        h.blackout.click()
        self.assertEqual(self.players.frame, original)

    def test_named_views_and_rotation_use_existing_auto_save_policy(self):
        h = self.host
        h.save_mode = "auto"
        self.save_view("Вход")
        self.assertFalse(h._autosave.isActive())
        self.assertTrue(h.write_session(self.file))
        h.player_zoom.turn_left.click()
        self.save_view("Балкон")
        self.assertTrue(h._autosave.isActive())
        h.flush_autosave()
        snapshot = Session.read(self.file)
        self.assertEqual(snapshot.views["Балкон"], snapshot.players)
        self.assertEqual(snapshot.players.rotation, 270)
        self.assertEqual(snapshot.views["Вход"].rotation, 0)

    def test_view_overwrite_delete_and_manual_save_are_independent(self):
        h = self.host
        self.save_view("A")
        original = dict(h.preview.views)
        self.assertTrue(h.write_session(self.file))
        h.player_zoom.plus.click()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            self.save_view("A")
        self.assertEqual(h.preview.views, original)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.save_view("A")
        self.assertNotEqual(h.preview.views, original)
        h.views_button.menu().actions()[-1].menu().actions()[0].trigger()
        self.assertFalse(h.preview.views)
        self.assertEqual(Session.read(self.file).views, original)
        h.save_button.click()
        self.assertFalse(Session.read(self.file).views)
