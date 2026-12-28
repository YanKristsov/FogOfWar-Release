import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QRect, QSettings, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog, QLabel, QMessageBox, QPushButton, QTextBrowser

from grid import Tool
from main import APP_VERSION, Host, SKIP_STARTUP_HELP
from session import Session, ViewState


class AppTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "Карта.png"
        self.preferences = QSettings(str(self.path.with_name("test.ini")), QSettings.IniFormat)
        self.preferences.setValue(SKIP_STARTUP_HELP, True)
        self.host = Host(self.preferences)
        self.addCleanup(self.host.close)
        self.view = self.host.view
        self.players = self.host.players
        self.host.show_players()
        self.host.show()
        self.app.processEvents()

    def select(self, path):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            self.host.choose_map()
        self.app.processEvents()

    def load(self, color="red", width=400, height=200):
        image = QImage(width, height, QImage.Format_ARGB32)
        image.fill(QColor(color))
        self.assertTrue(image.save(str(self.path)))
        self.select(self.path)
        self.assertTrue(self.host.controls.isEnabled())
        self.check_black()

    def screen(self):
        self.app.processEvents()
        return self.players.grab().toImage()

    def preview_screen(self):
        return self.host.preview.grab().toImage().convertToFormat(QImage.Format_RGB32)

    def color_at(self, x, y):
        # QWidget positions are logical, captured screen pixels are physical.
        frame = self.screen()
        scale = frame.devicePixelRatio()
        return frame.pixelColor(int(x * scale), int(y * scale))

    def check_black(self):
        self.assertTrue(self.players.isWindow() and self.players.isVisible())
        # RGB32 uses four bytes per pixel, even for odd-width windows.
        frame = self.screen().convertToFormat(QImage.Format_RGB32)
        blank = QImage(frame.size(), frame.format())
        blank.setDevicePixelRatio(frame.devicePixelRatio())
        blank.fill(Qt.black)
        self.assertFalse(frame.isNull())
        self.assertEqual(frame, blank)

    def click(self, button=Qt.LeftButton, pos=None):
        QTest.mouseClick(self.view, button, pos=pos or self.view.rect().center())


class WelcomeTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "preferences.ini"

    def launch(self):
        host = Host(QSettings(str(self.path), QSettings.IniFormat))
        self.addCleanup(host.close)
        host.show()
        self.app.processEvents()
        self.assertFalse(host.players.isVisible())
        return host

    def test_upgrade_ignores_old_opt_out_and_keeps_settings_and_manual_help(self):
        prefs = QSettings(str(self.path), QSettings.IniFormat)
        old = {"help/skipOnStartup": True, "welcome/38.0/skipOnStartup": True,
               "ui/theme": "dark", "sessions/saveMode": "auto"}
        for key, value in old.items():
            prefs.setValue(key, value)
        prefs.sync()
        self.assertIn(f"/{APP_VERSION}/", SKIP_STARTUP_HELP)
        first = self.launch()
        self.assertTrue(first.welcome_dialog.isVisible())
        self.assertFalse(first.welcome_dialog.skip_startup.isChecked())
        self.assertEqual((first.theme, first.save_mode), ("dark", "auto"))
        first.welcome_dialog.skip_startup.click()
        first.close()
        again = self.launch()
        self.assertIsNone(again.welcome_dialog)
        self.assertIsNone(again.help_dialog)
        self.assertEqual((again.theme, again.save_mode), ("dark", "auto"))
        for key, value in old.items():
            self.assertEqual(again.preferences.value(key, type=type(value)), value)
        again.help_button.click()
        self.assertTrue(again.help_dialog.isVisible())
        self.assertFalse(again.help_dialog.findChildren(QCheckBox))

    def test_blue_seal_stays_in_color_without_a_backplate_in_both_themes(self):
        host = self.launch()
        emblem = host.welcome_dialog.findChild(QLabel, "welcomeEmblem")

        def image_for(scheme):
            host.system_theme_changed(scheme)
            self.app.processEvents()
            image = emblem.pixmap().toImage()
            self.assertFalse(image.isNull())
            label = emblem.grab().toImage()
            self.assertEqual(label.pixelColor(2, label.height() // 2).alpha(), 0)
            return image

        light = image_for(Qt.ColorScheme.Light)
        dark = image_for(Qt.ColorScheme.Dark)
        self.assertEqual(light, dark)
        # A renderer that ignores the SVG clipPath paints waves in these corners.
        for x in (0.10, 0.90):
            self.assertEqual(light.pixelColor(int(light.width() * x),
                                              int(light.height() * 0.89)).alpha(), 0)
        colors = {light.pixelColor(x, y).name() for x in range(light.width())
                  for y in range(light.height())}
        self.assertIn("#91ceef", colors)  # Castle
        self.assertIn("#142d52", colors)  # Sky
        self.assertEqual(image_for(Qt.ColorScheme.Light), light)

    def test_welcome_repeats_until_disabled_and_help_has_no_checkbox(self):
        host = self.launch()
        self.assertIsNone(host.help_dialog)
        dialog = host.welcome_dialog
        self.assertTrue(dialog.isVisible())
        self.assertFalse(dialog.isModal())
        self.assertIn("показывать игрокам только открытые участки карты",
                      " ".join(label.text() for label in dialog.findChildren(QLabel)))
        self.assertEqual(dialog.skip_startup.text(), "Больше не показывать при запуске")
        self.assertFalse(dialog.skip_startup.isChecked())
        QTest.keyClick(dialog, Qt.Key_Escape)
        host.hide()
        host.show()
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        host.close()

        host = self.launch()
        self.assertTrue(host.welcome_dialog.isVisible())
        QTest.mouseClick(host.welcome_dialog.skip_startup, Qt.LeftButton)
        host.welcome_dialog.findChild(QPushButton).click()
        self.assertFalse(host.welcome_dialog.isVisible())
        host.close()
        self.assertTrue(self.path.is_file())

        host = self.launch()
        self.assertIsNone(host.welcome_dialog)
        self.assertIsNone(host.help_dialog)
        QTest.mouseClick(host.help_button, Qt.LeftButton)
        self.app.processEvents()
        self.assertTrue(host.help_dialog.isVisible())
        self.assertFalse(host.help_dialog.findChildren(QCheckBox))
        host.help_dialog.close()
        host.close()

        host = self.launch()
        self.assertIsNone(host.help_dialog)
        self.assertIsNone(host.welcome_dialog)

    def test_footer_help_does_not_block_map(self):
        host = self.launch()
        self.assertTrue(host.welcome_dialog.isVisible())
        host.help_button.click()
        self.app.processEvents()
        self.assertFalse(host.welcome_dialog.isVisible())
        self.assertTrue(host.help_dialog.isVisible())
        self.assertIsNone(self.app.activeModalWidget())
        hint = next(label for label in host.findChildren(QLabel)
                    if label.text().startswith("Масштаб —"))
        self.assertFalse(host.help_button.icon().isNull())
        self.assertGreater(host.help_button.x(), hint.geometry().right())
        self.assertTrue(hint.geometry().top() <= host.help_button.geometry().center().y()
                        <= hint.geometry().bottom())
        self.assertGreater(host.help_button.y(), host.view.geometry().bottom())
        image = QImage(400, 200, QImage.Format_RGB32)
        image.fill(Qt.red)
        host.install_map(self.path.with_suffix(".png"), image)
        host.cells_button.click()
        self.app.processEvents()
        before = host.view.frame.copy()
        QTest.mouseClick(host.view, Qt.LeftButton, pos=host.view.rect().center())
        self.assertNotEqual(host.view.frame, before)
        self.assertTrue(host.help_dialog.isVisible())
        self.assertFalse(host.players.isVisible())


class HelpTests(AppTestCase):
    def open_help(self):
        QTest.mouseClick(self.host.help_button, Qt.LeftButton)
        self.app.processEvents()
        dialog = self.host.help_dialog
        self.assertTrue(dialog.isVisible())
        self.assertFalse(dialog.isModal())
        return dialog

    def test_help_before_map_reopens_without_showing_players(self):
        self.players.close()
        dialog = self.open_help()
        text = dialog.findChild(QTextBrowser).toPlainText()
        for label in ("Сетка", "Туман", "Вид игроков", "Esc", "Ctrl+Z", "Shift", "Delete",
                      "Затемнить экран игроков", "Скрыть всё", "Показать игрокам"):
            self.assertIn(label, text)
        self.assertIs(self.open_help(), dialog)
        dialog.findChild(QPushButton).click()
        self.assertFalse(dialog.isVisible())
        self.open_help()
        self.assertFalse(self.players.isVisible())
        self.host.close()
        self.assertFalse(dialog.isVisible())

    def test_help_keeps_grid_measurement_fog_and_player_view(self):
        self.load()
        self.host.cells_button.click()
        self.host.player_zoom.plus.click()
        self.click()
        frame, live = self.view.frame.copy(), self.screen()
        self.host.grid_controls.tools[Tool.MEASURE].click()
        self.click()
        self.assertTrue(self.view.measuring_second)
        dialog = self.open_help()
        QTest.keyClick(dialog.findChild(QTextBrowser), Qt.Key_Z, Qt.ControlModifier)
        QTest.keyClick(dialog, Qt.Key_Escape)
        self.assertFalse(dialog.isVisible())
        self.assertTrue(self.view.measuring_second)
        self.assertEqual(self.view.frame, frame)
        self.assertEqual(self.screen(), live)
        self.host.blackout.click()
        preview = self.preview_screen()
        self.open_help()
        self.check_black()
        self.assertEqual(self.preview_screen(), preview)


class FogTests(AppTestCase):
    def test_load_and_replace(self):
        self.check_black()
        self.assertFalse(self.host.controls.isEnabled())
        self.load()
        self.click()
        self.assertEqual(self.color_at(320, 200), QColor("red"))
        self.load("green")
        self.assertEqual(self.view.source.pixelColor(10, 10), QColor("green"))
        self.assertNotIn(self.path.name, self.players.windowTitle())
        self.load("blue", 100, 300)

    def test_cancel_and_corrupt_file_preserve_view(self):
        self.load()
        self.click()
        before = self.screen()
        self.select("")
        self.assertEqual(self.screen(), before)
        self.path.write_bytes(b"bad")
        self.select(self.path)
        self.assertIn("Не удалось", self.host.status.text())
        self.assertEqual(self.screen(), before)
        self.assertEqual(self.view.source.pixelColor(20, 20), QColor("red"))

    def test_hide_modes_and_reset(self):
        self.load()
        self.click()
        self.click(Qt.RightButton)
        self.check_black()
        self.click()
        self.host.hide_tool.click()
        self.click()
        self.check_black()
        self.host.reveal.click()
        self.click()
        self.assertEqual(self.color_at(320, 200), QColor("red"))
        self.host.reset.click()
        self.check_black()

    def test_letterboxing_resize_and_reopen(self):
        self.load("cyan", 200, 400)
        self.view.setFixedSize(600, 400)
        self.players.resize(400, 400)
        self.app.processEvents()
        self.click(pos=QPoint(50, 20))
        self.check_black()
        self.click(pos=QPoint(250, 100))
        self.assertEqual(self.color_at(150, 100), QColor("cyan"))
        self.assertEqual(self.color_at(170, 100), QColor("black"))
        self.view.setFixedSize(400, 600)
        self.players.resize(300, 800)
        self.assertEqual(self.color_at(75, 250), QColor("cyan"))
        self.players.close()
        self.host.show_players()
        self.assertEqual(self.color_at(75, 250), QColor("cyan"))
        self.click(Qt.RightButton, QPoint(125, 150))
        self.check_black()
        self.host.close()
        self.assertFalse(self.players.isVisible())

    def test_drag_across_border_does_not_connect_strokes(self):
        self.load()
        self.view.setFixedSize(400, 400)
        self.app.processEvents()
        QTest.mousePress(self.view, Qt.LeftButton, pos=QPoint(50, 200))
        QTest.mouseMove(self.view, QPoint(50, 50))
        QTest.mouseMove(self.view, QPoint(350, 200))
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=QPoint(350, 200))
        self.assertEqual(self.color_at(80, 200), QColor("red"))
        self.assertEqual(self.color_at(560, 200), QColor("red"))
        self.assertEqual(self.color_at(320, 200), QColor("black"))

    def test_host_preview_and_hidden_player_window(self):
        self.path = self.path.with_name("Сцена@2x.png")
        self.load("white")
        self.view.setFixedSize(400, 200)
        self.app.processEvents()
        self.players.close()
        self.click(pos=QPoint(350, 140))
        self.host.show_players()
        self.assertEqual(self.color_at(560, 264), QColor("white"))
        self.assertEqual(self.color_at(40, 100), QColor("black"))
        preview = self.view.grab().toImage()
        scale = preview.devicePixelRatio()
        hidden = preview.pixelColor(int(25 * scale), int(25 * scale))
        self.assertTrue(0 < hidden.red() < 255)
        self.assertEqual(preview.pixelColor(int(350 * scale), int(140 * scale)), QColor("white"))

    def test_drag_copies_only_original_pixels(self):
        image = QImage(400, 200, QImage.Format_RGB32)
        for x in range(400):
            for y in range(200):
                image.setPixelColor(x, y, QColor(x % 256, y, 170))
        self.assertTrue(image.save(str(self.path)))
        self.select(self.path)
        self.view.setFixedSize(400, 200)
        self.players.resize(400, 200)
        self.app.processEvents()
        QTest.mouseMove(self.view, QPoint(150, 100))
        self.check_black()
        QTest.mousePress(self.view, Qt.LeftButton, pos=QPoint(50, 100))
        QTest.mouseMove(self.view, QPoint(350, 100))
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=QPoint(350, 100))
        # Compare the native pixels before the screen scales and filters them.
        frame = self.players.frame
        for x in range(50, 351):
            self.assertEqual(frame.pixel(x, 100), image.pixel(x, 100))
        for y in (0, 89, 111, 199):
            self.assertTrue(all(frame.pixel(x, y) == 0 for x in range(400)))
        self.host.slider.setValue(30)
        self.click(Qt.RightButton, QPoint(200, 100))
        self.assertEqual(self.color_at(220, 100), QColor("black"))
        self.assertEqual(self.players.frame.pixel(240, 100), image.pixel(240, 100))
        self.assertGreater(self.color_at(240, 100).blue(), 165)

    def test_blackout_prepares_only_the_preview(self):
        self.load("cyan")
        self.view.setFixedSize(400, 200)
        self.players.resize(self.host.preview.size())
        self.app.processEvents()
        self.click(pos=QPoint(100, 100))
        original = self.screen()
        self.assertEqual(self.preview_screen(), original)
        switch = self.host.blackout
        self.assertEqual(switch.text(), "Затемнить экран игроков")
        switch.click()
        self.check_black()
        self.assertEqual(switch.text(), "Показать игрокам")
        self.assertEqual(self.host.screen_status.text(), "У игроков сейчас чёрный экран")
        self.assertTrue(self.host.screen_status.isVisible())
        self.assertEqual(self.preview_screen(), original)

        self.click(Qt.RightButton, QPoint(100, 100))
        self.click(pos=QPoint(300, 100))
        self.check_black()
        self.assertTrue(self.players.frame.isNull())
        prepared = self.preview_screen()
        self.assertNotEqual(prepared, original)

        # Record the input to every player paint, including the first after unblanking.
        rendered = []
        paint = self.players.paintEvent

        def record(event):
            rendered.append(self.players.frame.copy())
            paint(event)

        with patch.object(self.players, "paintEvent", record):
            switch.click()
            self.app.processEvents()
        self.assertTrue(rendered)
        for frame in rendered:
            self.assertEqual(frame, self.view.frame)
        self.assertEqual(self.screen(), prepared)
        self.assertEqual(self.color_at(68, 85), QColor("black"))
        self.assertEqual(self.color_at(204, 85), QColor("cyan"))
        self.assertEqual(self.color_at(136, 85), QColor("black"))
        self.assertEqual(switch.text(), "Затемнить экран игроков")

    def test_blackout_survives_reload_resize_and_reopen(self):
        self.load()
        self.click()
        self.host.blackout.click()
        self.players.close()
        image = QImage(400, 200, QImage.Format_RGB32)
        image.fill(Qt.yellow)
        self.assertTrue(image.save(str(self.path)))
        self.select(self.path)
        self.click()
        self.assertTrue(self.host.blackout.isChecked())
        self.assertFalse(self.players.isVisible())
        self.assertTrue(self.players.frame.isNull())
        self.assertEqual(self.host.preview.frame.pixelColor(200, 100), QColor("yellow"))
        self.host.open_players.click()
        self.check_black()
        self.players.resize(415, 730)
        self.check_black()
        self.players.close()
        self.host.blackout.click()
        self.assertTrue(self.players.isVisible())
        self.assertEqual(self.color_at(207, 365), QColor("yellow"))
        self.assertEqual(self.color_at(20, 365), QColor("black"))

    def test_reset_is_independent_of_blackout(self):
        self.load()
        self.click()
        self.host.blackout.click()
        self.host.reset.click()
        self.assertTrue(self.host.blackout.isChecked())
        self.assertEqual(self.host.preview.frame.pixel(200, 100), 0)
        self.check_black()
        self.host.blackout.click()
        self.check_black()
        self.click()
        self.assertEqual(self.color_at(320, 200), QColor("red"))
        self.host.reset.click()
        self.assertFalse(self.host.blackout.isChecked())
        self.check_black()

    def test_preview_follows_player_aspect_ratio(self):
        self.load("cyan", 400, 200)
        self.view.setFixedSize(400, 200)
        self.host.slider.setValue(20)
        self.app.processEvents()
        self.click(pos=QPoint(100, 50))
        for width, height in [(400, 800), (800, 200), (640, 400)]:
            with self.subTest(width=width, height=height):
                self.players.resize(width, height)
                self.app.processEvents()
                preview = self.host.preview
                rect = preview.viewport()
                self.assertAlmostEqual(rect.width() / rect.height(), width / height)
                self.assertAlmostEqual(rect.center().x(), preview.width() / 2)
                self.assertAlmostEqual(rect.center().y(), preview.height() / 2)
                # The mark is at one quarter of each map axis, inside the bars.
                scale = min(width / 400, height / 200)
                x, y = width / 2 - 100 * scale, height / 2 - 50 * scale
                self.assertEqual(self.color_at(x, y), QColor("cyan"))
                snapshot = preview.grab().toImage()
                ratio = snapshot.devicePixelRatio()
                px = int((rect.left() + x * rect.width() / width) * ratio)
                py = int((rect.top() + y * rect.height() / height) * ratio)
                self.assertEqual(snapshot.pixelColor(px, py), QColor("cyan"))
                self.assertEqual(snapshot.pixelColor(snapshot.rect().center()), QColor("black"))

    def test_smallest_brush_and_transparency(self):
        self.load("yellow", 50, 50)
        self.view.setFixedSize(500, 500)
        self.host.slider.setValue(1)
        self.click(pos=QPoint(205, 205))
        self.assertEqual(self.players.frame.pixelColor(20, 20), QColor("yellow"))
        self.assertEqual(self.players.frame.pixelColor(21, 20).alpha(), 0)
        self.load(QColor(255, 0, 0, 0))
        self.click()
        self.check_black()


class GridTestCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.load("cyan")
        self.settings = self.host.grid_controls
        self.host.cells_button.click()
        self.view.setFixedSize(400, 200)
        self.app.processEvents()

    def drag(self, start, end, button=Qt.LeftButton):
        QTest.mousePress(self.view, button, pos=start)
        QTest.mouseMove(self.view, end)
        QTest.mouseRelease(self.view, button, pos=end)

    def undo(self, target=None):
        QTest.keyClick(target or self.view, Qt.Key_Z, Qt.ControlModifier)
        self.app.processEvents()

    def expect_rect(self, rect):
        expected = QImage(self.view.frame.size(), QImage.Format_ARGB32_Premultiplied)
        expected.fill(Qt.transparent)
        if not rect.isEmpty():
            with QPainter(expected) as painter:
                painter.fillRect(rect, QColor("cyan"))
        self.assertEqual(self.view.frame, expected)


class EscapeTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.view.adjust_grid(step=35, x=12, y=8, area=QRect(20, 15, 320, 160))
        self.click(pos=QPoint(65, 60))
        self.grid = self.view.grid
        self.frame = self.view.frame.copy()

    def check_cancelled(self):
        self.assertEqual(self.view.tool, Tool.CELLS)
        self.assertFalse(any(button.isChecked() for button in self.settings.tools.values()))
        self.assertIsNone(self.view._anchor)
        self.assertIsNone(self.view._button)
        self.assertEqual(self.view.grid, self.grid)
        self.assertEqual(self.view.frame, self.frame)
        self.assertTrue(self.host.undo_button.isEnabled())

    def test_escape_exits_each_grid_mode(self):
        for tool, button in self.settings.tools.items():
            with self.subTest(tool=tool):
                button.click()
                self.assertEqual(self.view.tool, tool)
                QTest.keyClick(self.view, Qt.Key_Escape)
                self.check_cancelled()

    def test_escape_between_measurement_clicks(self):
        self.settings.tools[Tool.MEASURE].click()
        self.click(pos=QPoint(125, 70))
        self.assertTrue(self.view.measuring_second)
        QTest.keyClick(self.view, Qt.Key_Escape)
        self.check_cancelled()

    def test_escape_discards_drag_even_after_mouse_release(self):
        for tool, button in ((Tool.MEASURE, Qt.LeftButton), (Tool.ORIGIN, Qt.LeftButton),
                             (Tool.AREA, Qt.LeftButton), (Tool.CELLS, Qt.LeftButton),
                             (Tool.CELLS, Qt.RightButton)):
            with self.subTest(tool=tool, button=button):
                if tool != Tool.CELLS:
                    self.settings.tools[tool].click()
                end = QPoint(250, 140)
                QTest.mousePress(self.view, button, pos=QPoint(65, 60))
                try:
                    QTest.mouseMove(self.view, end)
                    self.assertIsNotNone(self.view._anchor)
                    QTest.keyClick(self.view, Qt.Key_Escape)
                    self.check_cancelled()
                finally:
                    QTest.mouseRelease(self.view, button, pos=end)
                self.check_cancelled()


class GridTests(GridTestCase):
    def test_packaged_grid_and_original_pixel_colors(self):
        fixture = Path(__file__).with_name("Grid-test.png")
        if not fixture.exists():
            fixture = fixture.parent.parent / "Grid-test.png"
        self.select(fixture)
        self.view.setFixedSize(860, 520)
        self.host.cells_button.click()
        self.app.processEvents()
        self.settings.tools[Tool.MEASURE].click()
        self.click(pos=QPoint(150, 100))
        self.click(pos=QPoint(190, 101))
        self.settings.tools[Tool.ORIGIN].click()
        self.click(pos=QPoint(30, 20))
        self.settings.tools[Tool.AREA].click()
        self.drag(QPoint(30, 20), QPoint(830, 500))
        self.assertEqual(self.view.grid.columns, tuple(range(30, 831, 40)))
        self.assertEqual(self.view.grid.rows, tuple(range(20, 501, 40)))
        self.check_black()
        self.drag(QPoint(40, 35), QPoint(855, 510))
        expected = QImage(860, 520, QImage.Format_ARGB32_Premultiplied)
        expected.fill(Qt.transparent)
        area = QRect(30, 20, 800, 480)
        with QPainter(expected) as painter:
            painter.drawImage(area, QImage(str(fixture)), area)
        self.assertEqual(self.players.frame, expected)
        self.assertEqual(self.host.preview.frame, expected)
        self.undo()
        self.check_black()

    def test_measure_and_align_both_axes(self):
        self.settings.tools[Tool.MEASURE].click()
        self.click(pos=QPoint(63, 45))
        self.assertTrue(self.view.measuring_second)
        self.click(pos=QPoint(23, 48))
        self.assertEqual(self.settings.step.value(), 40)
        self.assertEqual(self.settings.offset_x.value(), 63)
        self.assertEqual(self.view.tool, Tool.CELLS)
        self.settings.tools[Tool.MEASURE].click()
        self.click(pos=QPoint(101, 19))
        self.click(pos=QPoint(105, 61))
        self.assertEqual(self.view.grid.step, 42)
        self.assertEqual(self.settings.offset_y.value(), 19)
        self.settings.tools[Tool.ORIGIN].click()
        self.click(pos=QPoint(15, 11))
        self.assertEqual(self.settings.offset_x.value(), 15)
        self.assertEqual(self.settings.offset_y.value(), 11)
        self.assertFalse(self.host.undo_button.isEnabled())
        self.check_black()
        self.click(pos=QPoint(65, 85))
        self.expect_rect(QRect(57, 53, 42, 42))

    def test_shaky_measurement_click_and_cancel(self):
        self.settings.tools[Tool.MEASURE].click()
        self.drag(QPoint(15, 20), QPoint(16, 21))
        self.assertTrue(self.view.measuring_second)
        self.click(pos=QPoint(65, 20))
        self.assertEqual(self.view.grid.step, 50)
        self.check_black()
        self.settings.tools[Tool.AREA].click()
        self.click(Qt.RightButton, QPoint(145, 66))
        self.assertEqual(self.view.tool, Tool.CELLS)
        self.assertEqual(self.view.grid.area, self.view.source.rect())
        self.check_black()

    def test_keyboard_entry_applies_before_click(self):
        box = self.settings.offset_x
        box.setFocus()
        box.selectAll()
        QTest.keyClicks(box, "17")
        self.click(pos=QPoint(40, 10))
        self.assertEqual(self.view.grid.x, 17)
        self.expect_rect(QRect(17, 0, 50, 50))
        self.undo()
        self.check_black()

    def test_manual_pitch_negative_offset_and_fractional_boundaries(self):
        self.settings.step.setValue(30.25)
        self.settings.offset_x.setValue(-5)
        self.settings.offset_y.setValue(10)
        self.click(pos=QPoint(26, 15))
        self.expect_rect(QRect(25, 10, 31, 30))
        self.click(pos=QPoint(56, 20))
        self.expect_rect(QRect(25, 10, 61, 30))
        self.undo()
        self.expect_rect(QRect(25, 10, 31, 30))
        self.settings.offset_y.setFocus()
        self.settings.offset_y.setValue(11)
        self.undo(self.settings.offset_y)
        self.check_black()
        self.assertEqual(self.view.grid.y, 11)

    def test_clipped_area_and_outside_start(self):
        self.settings.tools[Tool.AREA].click()
        self.drag(QPoint(327, 169), QPoint(30, 20))
        self.assertEqual(self.view.grid.area, QRect(30, 20, 297, 149))
        self.click(pos=QPoint(29, 21))
        self.click(pos=QPoint(327, 168))
        self.drag(QPoint(60, 169), QPoint(120, 45))
        self.check_black()
        self.assertFalse(self.host.undo_button.isEnabled())
        self.click(pos=QPoint(30, 20))
        self.expect_rect(QRect(30, 20, 20, 30))
        self.undo()
        self.drag(QPoint(326, 168), QPoint(2, 1))
        self.expect_rect(self.view.grid.area)
        self.drag(QPoint(55, 55), QPoint(395, 180), Qt.RightButton)
        self.assertEqual(self.view.frame.pixel(326, 168), 0)
        self.assertEqual(self.view.frame.pixelColor(49, 49), QColor("cyan"))
        self.undo()
        self.expect_rect(self.view.grid.area)
        self.settings.full_area.click()
        self.assertEqual(self.view.grid.area, self.view.source.rect())
        self.expect_rect(QRect(30, 20, 297, 149))
        self.undo()
        self.check_black()

    def test_no_grid_or_selection_in_player_image(self):
        self.players.resize(self.host.preview.size())
        self.drag(QPoint(15, 12), QPoint(235, 113))
        self.expect_rect(QRect(0, 0, 250, 150))
        original = self.screen()
        self.assertEqual(original, self.preview_screen())
        for x in range(10, 155):
            self.assertEqual(self.color_at(x, 51), QColor("cyan"))
        host_with_grid = self.view.grab().toImage()
        self.settings.lines.click()
        self.assertNotEqual(self.view.grab().toImage(), host_with_grid)
        self.assertEqual(self.screen(), original)
        self.settings.lines.click()
        QTest.mousePress(self.view, Qt.LeftButton, pos=QPoint(30, 25))
        QTest.mouseMove(self.view, QPoint(366, 175))
        self.assertEqual(self.screen(), original)
        self.assertEqual(self.preview_screen(), original)
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=QPoint(260, 20))
        self.assertNotEqual(self.screen(), original)
        self.undo()
        self.assertEqual(self.screen(), original)

    def test_hide_rectangle_reveals_no_more_than_before_on_undo(self):
        self.drag(QPoint(43, 42), QPoint(380, 165))
        self.expect_rect(QRect(0, 0, 400, 200))
        self.host.hide_tool.click()
        self.drag(QPoint(343, 186), QPoint(81, 52))
        self.assertEqual(self.view.frame.pixel(340, 199), 0)
        self.assertEqual(self.view.frame.pixel(51, 52), 0)
        self.assertNotEqual(self.view.frame.pixel(351, 52), 0)
        self.undo()
        self.expect_rect(QRect(0, 0, 400, 200))
        self.click(Qt.RightButton, QPoint(280, 75))
        self.assertEqual(self.view.frame.pixel(275, 60), 0)
        self.undo()
        self.expect_rect(QRect(0, 0, 400, 200))
        self.undo()
        self.check_black()
        self.assertFalse(self.host.undo_button.isEnabled())

    def test_mixed_history_brush_rectangle_reset_and_blackout(self):
        self.host.blackout.click()
        self.click(pos=QPoint(123, 123))
        self.host.brush_button.click()
        before_stroke = self.view.frame.copy()
        QTest.mousePress(self.view, Qt.LeftButton, pos=QPoint(50, 20))
        for pos in [QPoint(150, 100), QPoint(351, 86), QPoint(320, 175), QPoint(62, 160)]:
            QTest.mouseMove(self.view, pos)
        QTest.mouseRelease(self.view, Qt.LeftButton, pos=QPoint(50, 20))
        after_stroke = self.view.frame.copy()
        self.assertNotEqual(after_stroke, before_stroke)
        self.host.cells_button.click()
        self.drag(QPoint(55, 20), QPoint(360, 185), Qt.RightButton)
        partial = self.view.frame.copy()
        self.assertNotEqual(partial, after_stroke)
        self.host.reset.click()
        self.expect_rect(QRect())
        self.undo()
        self.assertEqual(self.view.frame, partial)
        self.undo()
        self.assertEqual(self.view.frame, after_stroke)
        self.host.undo_button.click()
        self.assertEqual(self.view.frame, before_stroke)
        self.assertEqual(self.host.preview.frame, before_stroke)
        self.check_black()
        self.assertTrue(self.players.frame.isNull())
        self.host.blackout.click()
        self.assertEqual(self.color_at(200, 240), QColor("cyan"))
        self.undo()
        self.check_black()

    def test_history_noop_bad_png_and_replacement(self):
        self.click(pos=QPoint(20, 20))
        self.click(pos=QPoint(20, 20))
        self.click(Qt.RightButton, QPoint(90, 90))
        self.select("")
        self.path.write_bytes(b"bad")
        self.select(self.path)
        self.undo()
        self.check_black()
        self.assertFalse(self.host.undo_button.isEnabled())
        self.click(pos=QPoint(150, 25))
        self.assertTrue(self.host.undo_button.isEnabled())
        self.load("red")
        self.undo()
        self.check_black()
        self.assertFalse(self.host.undo_button.isEnabled())
        self.assertTrue(self.host.brush_button.isChecked())
        self.assertFalse(self.settings.isVisible())

    def test_grid_in_map_coordinates_after_resize(self):
        self.view.setFixedSize(800, 600)
        self.app.processEvents()
        self.settings.tools[Tool.MEASURE].click()
        self.drag(QPoint(120, 160), QPoint(120, 240))
        self.assertEqual(self.view.grid.step, 40)
        self.assertEqual(self.view.grid.y, 30)
        self.click(pos=QPoint(100, 50))
        self.check_black()
        self.click(pos=QPoint(142, 189))
        self.expect_rect(QRect(40, 30, 40, 40))
        self.view.setFixedSize(300, 150)
        self.app.processEvents()
        self.click(Qt.RightButton, QPoint(43, 30))
        self.check_black()
        self.undo()
        self.expect_rect(QRect(40, 30, 40, 40))


class NavigationTests(GridTestCase):
    def wheel(self, widget, x, y, steps):
        pos = QPoint(x, y)
        event = QWheelEvent(QPointF(pos), QPointF(widget.mapToGlobal(pos)),
                            QPoint(), QPoint(0, steps * 120), Qt.NoButton,
                            Qt.NoModifier, Qt.ScrollUpdate, False)
        self.app.sendEvent(widget, event)

    def pan(self, widget, dx, dy, button=Qt.MiddleButton, modifier=Qt.NoModifier):
        start = widget.rect().center()
        end = start + QPoint(dx, dy)
        QTest.mousePress(widget, button, modifier, pos=start)
        QTest.mouseMove(widget, end)
        QTest.mouseRelease(widget, button, modifier, pos=end)

    def test_click_and_reverse_rectangle_after_zoom_and_pan(self):
        self.wheel(self.view, 200, 100, 3)
        self.pan(self.view, 40, 20)
        # 2x, top left corner at (-160, -80). Check both sides of x=150.
        self.click(pos=QPoint(139, 70))
        self.expect_rect(QRect(100, 50, 50, 50))
        self.click(pos=QPoint(140, 70))
        self.expect_rect(QRect(100, 50, 100, 50))
        self.drag(QPoint(370, 170), QPoint(80, 40))
        self.expect_rect(QRect(100, 50, 200, 100))
        self.drag(QPoint(140, 70), QPoint(370, 170), Qt.RightButton)
        self.expect_rect(QRect(100, 50, 50, 100))
        self.undo()
        self.expect_rect(QRect(100, 50, 200, 100))
        self.host.host_zoom.fit.click()
        self.undo()
        self.expect_rect(QRect(100, 50, 100, 50))

    def test_drag_past_viewport_does_not_involve_offscreen_cells(self):
        self.wheel(self.view, 200, 100, 3)
        self.drag(QPoint(70, 70), QPoint(410, 210))
        # Only [100,300) x [50,150) in the PNG is visible at this scale.
        self.expect_rect(QRect(100, 50, 200, 100))

    def test_grid_alignment_while_navigating(self):
        self.settings.tools[Tool.MEASURE].click()
        self.click(pos=QPoint(110, 60))
        self.wheel(self.view, 200, 100, 3)
        self.pan(self.view, 40, 20)
        self.assertTrue(self.view.measuring_second)
        self.click(pos=QPoint(140, 42))
        self.assertEqual(self.view.grid.step, 40)
        self.assertEqual(self.view.grid.x, 110)
        self.settings.tools[Tool.ORIGIN].click()
        self.pan(self.view, 20, -20, Qt.LeftButton, Qt.ShiftModifier)
        self.click(pos=QPoint(60, 40))
        self.assertEqual((self.view.grid.x, self.view.grid.y), (100, 70))
        self.settings.tools[Tool.AREA].click()
        self.drag(QPoint(40, 20), QPoint(340, 180))
        self.assertEqual(self.view.grid.area, QRect(90, 60, 150, 80))
        self.click(pos=QPoint(39, 30))
        self.assertFalse(self.host.undo_button.isEnabled())
        self.check_black()
        self.drag(QPoint(320, 160), QPoint(80, 60))
        self.expect_rect(QRect(100, 70, 140, 70))

    def test_fractional_scale_offset_grid_and_resize(self):
        self.view.setFixedSize(600, 400)
        self.view.adjust_grid(step=37.5, x=13, y=7)
        self.app.processEvents()
        # 1.5x fitted scale, 50px top margin. Keep PNG (100,80) under the wheel.
        self.wheel(self.view, 150, 170, 2)
        point = self.view._map_point(QPointF(150, 170))
        self.assertAlmostEqual(point.x(), 100)
        self.assertAlmostEqual(point.y(), 80)
        self.pan(self.view, -25, -15)
        self.click(pos=QPoint(125, 155))
        self.expect_rect(QRect(88, 44, 38, 38))
        self.drag(QPoint(125, 155), QPoint(450, 300))
        self.expect_rect(QRect(88, 44, 150, 113))
        self.view.setFixedSize(300, 200)
        self.app.processEvents()
        self.drag(QPoint(225, 150), QPoint(63, 78), Qt.RightButton)
        self.check_black()

    def test_brush_and_shift_pan_at_maximum_zoom(self):
        self.host.brush_button.click()
        self.wheel(self.view, 200, 100, 30)
        self.assertEqual(self.view.camera.zoom, 32)
        self.assertFalse(self.host.host_zoom.plus.isEnabled())
        self.pan(self.view, 64, 32, Qt.LeftButton, Qt.ShiftModifier)
        self.assertFalse(self.host.undo_button.isEnabled())
        self.host.slider.setValue(1)
        self.click(pos=QPoint(264, 132))
        self.assertEqual(self.view.frame.pixelColor(200, 100), QColor("cyan"))
        self.assertEqual(self.view.frame.pixelColor(198, 99).alpha(), 0)
        self.click(Qt.RightButton, QPoint(264, 132))
        self.check_black()
        self.wheel(self.view, 264, 132, -30)
        self.assertEqual(self.view.camera.zoom, 1)
        self.assertFalse(self.host.host_zoom.minus.isEnabled())

    def test_independent_cameras_shared_preview_and_fit(self):
        preview = self.host.preview
        self.players.resize(preview.size())
        self.drag(QPoint(120, 60), QPoint(210, 115))
        original = self.screen()
        self.assertEqual(original, self.preview_screen())
        self.wheel(self.view, 200, 100, 3)
        self.pan(self.view, 20, 10)
        self.assertEqual(self.screen(), original)
        host_rect = self.view.camera.image_rect(self.view.viewport())
        self.wheel(preview, preview.width() // 2, preview.height() // 2, 3)
        zoomed = self.screen()
        self.assertNotEqual(zoomed, original)
        self.assertEqual(zoomed, self.preview_screen())
        self.pan(preview, 32, 12, Qt.LeftButton)
        panned = self.screen()
        self.assertNotEqual(panned, zoomed)
        self.assertEqual(panned, self.preview_screen())
        self.host.player_zoom.fit.click()
        self.assertEqual(self.screen(), original)
        self.assertEqual(self.preview_screen(), original)
        self.assertEqual(self.view.camera.image_rect(self.view.viewport()), host_rect)
        self.expect_rect(QRect(100, 50, 150, 100))
        self.undo()
        self.check_black()

    def test_reframe_in_blackout_and_reopen(self):
        preview = self.host.preview
        self.players.resize(preview.size())
        self.click(pos=QPoint(175, 75))
        original = self.screen()
        self.host.blackout.click()
        self.host.player_zoom.plus.click()
        self.pan(preview, 22, 5, Qt.LeftButton)
        self.check_black()
        self.assertNotEqual(self.preview_screen(), original)
        self.host.player_zoom.fit.click()
        self.assertEqual(self.preview_screen(), original)
        self.check_black()
        self.players.close()
        self.wheel(preview, 110, 70, 4)
        self.pan(preview, -15, 5, Qt.LeftButton)
        self.click(pos=QPoint(225, 125))
        prepared = self.preview_screen()
        self.host.open_players.click()
        self.check_black()
        self.assertTrue(self.players.frame.isNull())
        self.host.blackout.click()
        self.assertEqual(self.screen(), prepared)

    def test_resized_preview_margins_and_passive_player_window(self):
        self.drag(QPoint(1, 1), QPoint(399, 199))
        self.players.resize(400, 800)
        self.app.processEvents()
        preview = self.host.preview
        self.wheel(preview, 136, 85, 9)
        self.assertEqual(self.players.camera.zoom, 8)
        snapshot = self.preview_screen()
        self.assertEqual(snapshot.pixelColor(10, 10), QColor("#303e50"))
        self.assertEqual(snapshot.pixelColor(snapshot.rect().center()), QColor("cyan"))
        self.assertEqual(self.color_at(200, 400), QColor("cyan"))
        self.wheel(preview, 10, 10, -3)
        self.wheel(self.players, 200, 400, -3)
        self.assertEqual(self.players.camera.zoom, 8)

    def test_zoom_controls_and_map_replacement(self):
        self.host.host_zoom.plus.click()
        self.host.player_zoom.plus.click()
        self.host.player_zoom.plus.click()
        self.host.host_zoom.minus.click()
        self.assertEqual(self.view.camera.zoom, 1)
        self.assertEqual(self.players.camera.steps, 2)
        self.host.host_zoom.plus.click()
        self.select("")
        self.path.write_bytes(b"bad")
        self.select(self.path)
        self.assertEqual(self.view.camera.steps, 1)
        self.assertEqual(self.players.camera.steps, 2)
        self.load("green")
        self.assertEqual(self.view.camera.zoom, 1)
        self.assertEqual(self.players.camera.zoom, 1)


class MonitorTests(AppTestCase):
    """Run with QT_QPA_PLATFORM=offscreen:configfile=tests/monitors.json for two screens."""

    def setUp(self):
        super().setUp()
        self.load("cyan")
        self.click()
        self.host.player_zoom.plus.click()
        self.app.processEvents()

    def toggle(self):
        self.host.fullscreen_button.click()
        self.app.processEvents()

    def check_fullscreen(self, target):
        self.assertTrue(self.players.isVisible() and self.players.isFullScreen())
        self.assertIs(self.players.screen(), target)
        self.assertEqual(self.players.geometry(), target.geometry())
        self.assertEqual(self.host.preview.screen_size, self.players.size())
        self.assertEqual(self.host.fullscreen_button.text(), "В окно")
        self.assertTrue(self.host.close_players_button.isVisible())

    def test_host_can_open_fullscreen_directly_restore_and_close(self):
        h = self.host
        size = self.players.size()
        h.close_players_button.click()
        self.assertFalse(self.players.isVisible())
        self.assertTrue(h.open_players.isVisible())
        seen = []
        self.players.visibility_changed.connect(
            lambda: seen.append((self.players.isVisible(), self.players.isFullScreen())))
        self.toggle()
        self.assertEqual(seen, [(True, True)])
        self.check_fullscreen(h.monitor_combo.currentData())
        self.assertEqual(self.color_at(self.players.width() // 2, self.players.height() // 2),
                         QColor("cyan"))
        self.assertEqual(self.color_at(1, 1), QColor("black"))
        self.toggle()
        self.assertFalse(self.players.isFullScreen())
        self.assertEqual(self.players.size(), size)
        self.toggle()
        h.close_players_button.click()
        self.app.processEvents()
        self.assertFalse(self.players.isVisible())
        self.assertTrue(self.players.frame.isNull())
        self.assertEqual(h.preview.frame, self.view.frame)
        h.open_players.click()
        self.app.processEvents()
        self.assertTrue(self.players.isVisible())
        self.assertFalse(self.players.isFullScreen())
        self.assertEqual(self.players.size(), size)

    def test_blackout_survives_fullscreen_and_escape(self):
        h = self.host
        h.blackout.click()
        self.toggle()
        self.check_black()
        h.player_zoom.plus.click()
        self.click(pos=self.view.rect().center() + QPoint(40, 0))
        prepared = h.preview.frame.copy()
        camera = ViewState.capture(h.preview.camera)
        self.check_black()
        QTest.keyClick(self.players, Qt.Key_Escape)
        self.assertFalse(self.players.isFullScreen())
        self.check_black()
        self.toggle()
        self.check_black()
        h.blackout.click()
        self.assertEqual(self.players.frame, prepared)
        self.assertEqual(ViewState.capture(self.players.camera), camera)

    def test_unplug_disables_output_and_reconnect_does_not_resume(self):
        h = self.host
        self.toggle()
        old = self.players.screen()
        masked = h.preview.frame.copy()
        other = [s for s in self.app.screens() if s is not old]
        with patch.object(QApplication, "screens", return_value=other):
            self.app.screenRemoved.emit(old)
            self.app.processEvents()
            self.assertFalse(self.players.isVisible())
            self.assertTrue(self.players.frame.isNull())
            self.assertIn("отключён", h.screen_status.text())
            self.assertEqual(h.monitor_combo.currentIndex(), -1)
            self.assertFalse(h.fullscreen_button.isEnabled())
            self.assertTrue(h.blackout.isChecked())
            self.assertIsNone(h.display.target)
        self.app.screenAdded.emit(old)
        self.app.processEvents()
        self.assertFalse(self.players.isVisible())
        self.assertEqual(h.preview.frame, masked)
        self.assertEqual(h.monitor_combo.currentIndex(), -1)
        h.monitor_combo.setCurrentIndex(self.app.screens().index(old))
        self.toggle()
        self.check_black()
        h.blackout.click()
        self.assertEqual(self.players.frame, masked)

    def require_two(self):
        if len(self.app.screens()) < 2:
            self.skipTest("Requires two screens")
        self.assertIsNot(self.host.screen(), self.players.screen())

    def test_switch_never_paints_an_unmasked_frame(self):
        self.require_two()
        h = self.host
        initial = self.players.screen()
        masked = h.preview.frame.copy()
        camera = ViewState.capture(h.preview.camera)
        paint = self.players.paintEvent
        frames = []

        def watch(event):
            frames.append(self.players.frame.copy())
            paint(event)

        with patch.object(self.players, "paintEvent", watch):
            self.toggle()
            self.check_fullscreen(initial)
            for dest in (h.screen(), initial):
                old = self.players.screen()
                h.monitor_combo.setCurrentIndex(self.app.screens().index(dest))
                self.assertIs(self.players.screen(), old)
                self.toggle()
                self.check_fullscreen(dest)
                self.assertEqual(self.players.frame, masked)
                self.assertEqual(ViewState.capture(self.players.camera), camera)
                self.assertEqual(self.color_at(1, 1), QColor("black"))
        self.assertTrue(any(f.isNull() for f in frames))
        self.assertTrue(any(f == masked for f in frames))
        self.assertTrue(all(f.isNull() or f == masked for f in frames))
        h.blackout.click()
        h.monitor_combo.setCurrentIndex(self.app.screens().index(h.screen()))
        self.toggle()
        self.check_fullscreen(h.screen())
        self.check_black()

    def test_window_relocated_before_removal_notification(self):
        self.require_two()
        old = self.players.screen()
        self.players.setGeometry(self.host.screen().availableGeometry().adjusted(80, 80, -80, -80))
        self.app.processEvents()
        self.assertIs(self.players.screen(), self.host.screen())
        self.assertTrue(self.players.frame.isNull())
        self.assertIs(self.host.display.target, old)
        self.app.screenRemoved.emit(old)
        QTest.qWait(350)
        self.assertFalse(self.players.isVisible())
        self.assertTrue(self.players.frame.isNull())
        self.assertTrue(self.host.blackout.isChecked())
        self.assertIn("отключён", self.host.screen_status.text())

    def test_unexpected_fullscreen_move_stops_output_immediately(self):
        self.require_two()
        self.toggle()
        old = self.players.screen()
        self.players.windowHandle().screenChanged.emit(self.host.screen())
        self.assertFalse(self.players.isVisible())
        self.assertTrue(self.players.frame.isNull())
        self.assertTrue(self.host.blackout.isChecked())
        self.app.screenRemoved.emit(old)
        self.app.processEvents()
        self.assertIsNone(self.host.display.target)
        self.assertFalse(self.players.isVisible())
        self.assertIn("отключён", self.host.screen_status.text())

    def test_manual_window_move_updates_target_and_ignores_unused_monitor_removal(self):
        self.require_two()
        old = self.players.screen()
        dest = self.host.screen()
        self.players.setGeometry(dest.availableGeometry().adjusted(80, 80, -80, -80))
        QTest.qWait(400)
        self.assertIs(self.host.display.target, dest)
        self.assertIs(self.host.monitor_combo.currentData(), dest)
        self.app.screenRemoved.emit(old)
        self.assertTrue(self.players.isVisible())
        self.assertFalse(self.host.blackout.isChecked())
        self.assertEqual(self.players.frame, self.view.frame)


class SessionTests(GridTestCase):
    def setUp(self):
        super().setUp()
        self.file = self.path.with_name("Первая сцена.fow")
        self.copy = self.path.with_name("Копия сцены.fow")

    def save(self):
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.file), "")):
            self.host.save_button.click()
        self.assertEqual(self.host.session_path, self.file)
        self.assertTrue(self.file.is_file())

    def reopen(self, *answers):
        paths = [(str(p), "") for p in (answers or (self.file,))]
        with patch.object(QFileDialog, "getOpenFileName", side_effect=paths) as dialog:
            self.host.open_session_button.click()
        self.app.processEvents()
        self.assertEqual(dialog.call_count, len(paths))

    def restart(self):
        self.assertTrue(self.host.close())
        self.host = Host(self.preferences)
        self.addCleanup(self.host.close)
        self.view, self.players = self.host.view, self.host.players
        self.settings = self.host.grid_controls
        self.host.show()
        self.app.processEvents()

    def prepare_scene(self):
        self.view.adjust_grid(step=33.75, x=-12, y=8, area=QRect(11, 13, 371, 171))
        self.settings.lines.setChecked(False)
        self.drag(QPoint(104, 55), QPoint(282, 151))
        self.host.brush_button.click()
        self.drag(QPoint(115, 59), QPoint(165, 104), Qt.RightButton)
        self.host.cells_button.click()
        self.view.camera.zoom_by(4, self.view.viewport(), QPointF(130, 70))
        self.view.camera.pan(QPointF(26, -8), self.view.viewport())
        screen = self.host.preview.viewport()
        self.players.camera.zoom_by(3, screen)
        self.players.camera.pan(QPointF(-35, 10), screen)
        self.app.processEvents()

    def test_restart_preview_first_two_views_and_fog(self):
        self.players.resize(640, 360)
        self.app.processEvents()
        self.prepare_scene()
        frame, grid = self.view.frame.copy(), self.view.grid
        host_view = ViewState.capture(self.view.camera)
        audience = ViewState.capture(self.players.camera)
        preview = self.preview_screen()
        self.save()
        self.restart()
        with patch.object(self.players, "show", wraps=self.players.show) as show:
            self.reopen()
            show.assert_not_called()
        self.assertFalse(self.players.isVisible())
        self.assertTrue(self.host.blackout.isChecked() and self.players.frame.isNull())
        self.assertEqual(self.host.blackout.text(), "Показать игрокам")
        self.assertFalse(self.host.undo_button.isEnabled())
        self.assertEqual(self.view.grid, grid)
        self.assertFalse(self.settings.lines.isChecked())
        self.assertEqual(self.settings.step.value(), 33.75)
        self.assertEqual(self.view.frame, frame)
        self.assertEqual(self.preview_screen(), preview)
        self.assertEqual(ViewState.capture(self.view.camera), host_view)
        self.assertEqual(ViewState.capture(self.players.camera), audience)
        self.host.blackout.click()
        self.assertTrue(self.players.isVisible())
        self.assertEqual(self.players.frame, frame)
        self.assertEqual(self.preview_screen(), preview)

    def test_already_visible_player_never_receives_unmasked_or_intermediate_frame(self):
        self.prepare_scene()
        self.save()
        original = self.view.frame.copy()
        self.path = self.path.with_name("Другая сцена.png")
        self.load("red")
        self.click()
        frames = []
        paint = self.players.paintEvent

        def watch(event):
            frames.append(self.players.frame.copy())
            paint(event)

        with patch.object(self.players, "paintEvent", watch):
            self.reopen()
            self.assertEqual(self.host.preview.frame, original)
            self.check_black()
            self.host.player_zoom.plus.click()
            self.click(pos=QPoint(65, 60))
            self.players.close()
            self.host.show_players()
            self.check_black()
            self.assertTrue(frames and all(frame.isNull() for frame in frames))
            frames.clear()
            self.host.blackout.click()
            self.app.processEvents()
            self.assertTrue(frames and all(frame == self.view.frame for frame in frames))

    def test_manual_save_cancel_extension_and_repeated_updates(self):
        self.click(pos=QPoint(70, 60))
        with patch.object(QFileDialog, "getSaveFileName", return_value=("", "")):
            self.host.save_button.click()
        self.assertIsNone(self.host.session_path)
        self.assertFalse(self.file.exists())
        self.assertFalse(self.host.save_copy_button.isEnabled())
        with patch.object(QFileDialog, "getSaveFileName",
                          return_value=(str(self.file.with_suffix("")), "")):
            self.host.save_button.click()
        self.assertEqual(self.host.session_path, self.file)
        first = self.file.read_bytes()
        self.prepare_scene()
        self.assertEqual(first, self.file.read_bytes())
        with patch.object(QFileDialog, "getSaveFileName", return_value=("", "")) as dialog:
            self.host.save_button.click()
            dialog.assert_not_called()
        self.assertNotEqual(first, self.file.read_bytes())
        saved = Session.read(self.file)
        self.assertEqual(saved.grid, self.view.grid)
        self.assertEqual(saved.host, ViewState.capture(self.view.camera))
        self.assertEqual(saved.players, ViewState.capture(self.players.camera))
        self.host.reset.click()
        self.host.host_zoom.plus.click()
        self.host.player_zoom.fit.click()
        self.host.save_button.click()
        self.restart()
        self.reopen()
        self.expect_rect(QRect())
        self.assertEqual(self.view.camera.steps, 5)
        self.assertEqual(self.players.camera.steps, 0)

    def test_unsaved_cell_and_zoom_changes_are_discarded_after_idle_and_close(self):
        self.click(pos=QPoint(175, 75))
        self.expect_rect(QRect(150, 50, 50, 50))
        self.host.host_zoom.plus.click()
        self.host.player_zoom.plus.click()
        self.host.player_zoom.plus.click()
        self.save()
        saved = self.file.read_bytes()

        self.click(pos=QPoint(230, 75))
        self.expect_rect(QRect(150, 50, 100, 50))
        self.host.host_zoom.plus.click()
        self.host.player_zoom.minus.click()
        self.assertEqual((self.view.camera.steps, self.players.camera.steps), (2, 1))
        QTest.qWait(1500)  # Longer than the former 1200 ms save timer.
        self.assertEqual(self.file.read_bytes(), saved)
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.Discard) as warning, \
                patch.object(QMessageBox, "question", return_value=QMessageBox.Discard) as question:
            self.restart()
            warning.assert_not_called()
            question.assert_not_called()
        self.assertEqual(self.file.read_bytes(), saved)
        self.reopen()
        self.expect_rect(QRect(150, 50, 50, 50))
        self.assertEqual((self.view.camera.steps, self.players.camera.steps), (1, 2))
        self.assertEqual(self.host.preview.frame, self.view.frame)
        self.assertFalse(self.players.isVisible())
        self.assertTrue(self.host.blackout.isChecked() and self.players.frame.isNull())
        self.assertEqual(self.file.read_bytes(), saved)

    def test_copy_rejects_source_path_with_or_without_extension(self):
        self.save()
        source = self.file.read_bytes()
        self.click()
        for path in (self.file, self.file.with_suffix("")):
            with self.subTest(path=path), \
                    patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")), \
                    patch.object(QMessageBox, "question", return_value=QMessageBox.Yes) as overwrite:
                self.host.save_copy_button.click()
                overwrite.assert_not_called()
                self.assertEqual(self.host.session_path, self.file)
                self.assertEqual(self.file.read_bytes(), source)

    def test_copy_saves_current_snapshot_without_switching_or_overwriting_source(self):
        self.save()
        source = self.file.read_bytes()
        self.click(pos=QPoint(55, 55))
        self.host.host_zoom.plus.click()
        self.host.player_zoom.plus.click()
        snapshot = self.view.frame.copy()
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.copy), "")):
            self.host.save_copy_button.click()
        self.assertEqual(self.host.session_path, self.file)
        self.assertEqual(self.file.read_bytes(), source)
        copy_bytes = self.copy.read_bytes()
        self.click(pos=QPoint(175, 70))
        final = self.view.frame.copy()
        self.assertNotEqual(snapshot, final)
        self.host.save_button.click()
        self.assertNotEqual(self.file.read_bytes(), source)
        self.assertEqual(self.copy.read_bytes(), copy_bytes)
        self.reopen(self.copy)
        self.assertEqual(self.host.session_path, self.copy)
        self.assertEqual(self.view.frame, snapshot)
        self.assertEqual((self.view.camera.steps, self.players.camera.steps), (1, 1))
        self.host.reset.click()
        self.reopen()
        self.assertEqual(self.view.frame, final)
        self.assertEqual(self.copy.read_bytes(), copy_bytes)

    def test_switching_png_detaches_session_without_writing_changes(self):
        self.click(pos=QPoint(55, 55))
        self.save()
        saved = self.file.read_bytes()
        self.click(pos=QPoint(175, 70))
        self.path = self.path.with_name("Другая сцена.png")
        self.load("red")
        self.assertIsNone(self.host.session_path)
        self.assertFalse(self.host.save_copy_button.isEnabled())
        self.assertEqual(self.file.read_bytes(), saved)
        self.click()
        self.reopen()
        self.expect_rect(QRect(50, 50, 50, 50))
        self.assertEqual(self.file.read_bytes(), saved)

    def test_relink_missing_png_reject_wrong_size_and_remember_path_only_on_save(self):
        self.prepare_scene()
        original, grid = self.view.frame.copy(), self.view.grid
        self.save()
        saved = self.file.read_bytes()
        moved = self.path.parent / "Новая папка" / "Другой путь.png"
        moved.parent.mkdir()
        self.path.rename(moved)
        wrong = self.path.with_name("Неверный размер.png")
        other = QImage(123, 123, QImage.Format_RGB32)
        other.fill(Qt.green)
        self.assertTrue(other.save(str(wrong)))
        self.restart()
        self.reopen(self.file, wrong, moved)
        self.assertEqual(self.view.frame, original)
        self.assertEqual(self.view.grid, grid)
        self.assertEqual(self.host.map_path, moved)
        self.assertTrue(self.host.blackout.isChecked())
        self.assertEqual(self.file.read_bytes(), saved)
        self.restart()
        self.assertEqual(self.file.read_bytes(), saved)
        self.reopen(self.file, moved)
        self.host.save_button.click()
        self.assertEqual(Session.read(self.file).png, moved)
        self.restart()
        self.reopen()
        self.assertEqual(self.host.map_path, moved)
        self.assertEqual(self.view.frame, original)

    def test_missing_map_cancel_and_broken_session_preserve_current_document(self):
        self.prepare_scene()
        self.save()
        data = self.file.read_bytes()
        self.path.rename(self.path.with_name("Новая карта.png"))
        self.path = self.path.with_name("Другая.png")
        self.load("green")
        self.click()
        before = self.view.frame.copy()
        self.reopen(self.file, "")
        self.assertEqual(self.view.frame, before)
        self.assertEqual(self.file.read_bytes(), data)
        self.assertIsNone(self.host.session_path)
        self.check_black()
        self.path.rename(self.path.with_name("Карта.png"))
        for bad in (b"not a session", data[:-4], data + b"bad", data.replace(b"33.75", b"-33.75")):
            self.copy.write_bytes(bad)
            self.reopen(self.copy)
            self.assertEqual(self.view.frame, before)
            self.assertIn("Не удалось", self.host.status.text())
            self.check_black()

    def test_moving_folder_and_replacing_png_restores_alpha_only(self):
        self.path = self.path.with_name("Поле.png")
        self.load("red", 401, 201)
        self.click(pos=QPoint(200, 100))
        self.save()
        self.restart()
        other = self.file.parent / "Новая папка"
        other.mkdir()
        new_png = self.path.rename(other / self.path.name)
        new_session = self.file.rename(other / self.file.name)
        replacement = QImage(401, 201, QImage.Format_RGB32)
        replacement.fill(Qt.blue)
        self.assertTrue(replacement.save(str(new_png)))
        self.reopen(new_session)
        self.assertEqual(self.host.map_path, new_png)
        self.assertEqual(self.view.frame.pixelColor(200, 100), QColor("blue"))
        self.assertEqual(self.view.frame.pixel(25, 45), 0)

    def test_failed_manual_save_can_be_retried_without_losing_changes(self):
        self.save()
        before = self.file.read_bytes()
        self.click()
        edited = self.view.frame.copy()
        with patch.object(Session, "save", side_effect=OSError("Нет места")) as write:
            self.host.save_button.click()
            write.assert_called_once_with(self.file)
        self.assertIn("Не удалось", self.host.session_status.text())
        self.assertEqual(self.host.session_path, self.file)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(self.view.frame, edited)
        self.host.save_button.click()
        self.assertNotEqual(self.file.read_bytes(), before)
        self.reopen()
        self.assertEqual(self.view.frame, edited)

    def test_failed_copy_keeps_source_and_unsaved_edits(self):
        self.save()
        source = self.file.read_bytes()
        self.click()
        edited = self.view.frame.copy()
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.copy), "")), \
                patch.object(Session, "save", side_effect=OSError("Нет места")) as write:
            self.host.save_copy_button.click()
            write.assert_called_once_with(self.copy)
        self.assertIn("Не удалось", self.host.session_status.text())
        self.assertFalse(self.copy.exists())
        self.assertEqual(self.host.session_path, self.file)
        self.assertEqual(self.file.read_bytes(), source)
        self.assertEqual(self.view.frame, edited)
        self.restart()
        self.assertEqual(self.file.read_bytes(), source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
