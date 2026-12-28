"""Route only the prepared player frame to an explicitly chosen screen."""

import sys

from PySide6.QtCore import QObject, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication


MONITOR_LOST = "Монитор игроков отключён. Окно закрыто."


class PlayerDisplay(QObject):
    """Keep the intended screen separate from the OS window's current location."""

    disconnected = Signal(str)
    moved = Signal()

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.target = None
        self._switching = False
        self._normal_geometry = QRect()
        self._handle = None
        # A window-manager move can precede the removal notification. During
        # that interval the old screen still owns the output and it is black.
        self._move = QTimer(self)
        self._move.setSingleShot(True)
        self._move.setInterval(300)
        self._move.timeout.connect(self._finish_drag)
        QApplication.instance().screenRemoved.connect(self.screen_removed)
        window.closed.connect(self._closed)

    def publish(self, frame, exit_bars=(), spell_paths=()):
        if (self.target is not None and not self._switching and not self._move.isActive()
                and self.window.screen() is self.target and self.target in QApplication.screens()):
            self.window.set_frame(frame, exit_bars, spell_paths)
        else:
            self.window.set_frame(QImage())

    def _blank(self):
        self.window.set_frame(QImage())
        if self.window.isVisible():
            self.window.repaint()

    def _closed(self):
        self._move.stop()
        self.target = None
        self._blank()
        if self.window.isFullScreen():
            # Do not let Qt restore a full-screen window on the primary display
            # when it relocates the windows of a disconnected screen.
            self.window.setWindowState(Qt.WindowNoState)

    def _stop(self, reason):
        self.window.close()
        self.disconnected.emit(reason)

    def screen_removed(self, screen):
        if self.target is screen or (self.window.isVisible() and self.window.screen() is screen):
            self._stop(MONITOR_LOST)

    def _screens_present(self):
        screens = QApplication.screens()
        if self.target not in screens or self.window.screen() not in screens:
            return False
        # Windows can relocate a window before Qt has processed WM_DISPLAYCHANGE.
        if sys.platform == "win32":
            from ctypes import windll
            return windll.user32.GetSystemMetrics(80) >= len(screens)  # SM_CMONITORS
        return True

    def _screen_changed(self, screen):
        if self._switching or self.target is None or screen is self.target:
            return
        if not self._screens_present():
            self._stop(MONITOR_LOST)
            return
        if self.window.isFullScreen():
            self._stop("Монитор отключён или сменился. Окно закрыто.")
            return
        self._move.start()
        self._blank()

    def _finish_drag(self):
        if not self._screens_present():
            self._stop(MONITOR_LOST)
            return
        self.target = self.window.screen()
        self.moved.emit()

    def show_on(self, screen, fullscreen):
        window = self.window
        if screen is None or screen not in QApplication.screens():
            self._stop("Выбранный монитор недоступен. Показ остановлен.")
            return False

        self._move.stop()
        self._switching = True
        try:
            self._blank()
            if not window.isFullScreen():
                self._normal_geometry = window.normalGeometry() if window.isMaximized() else window.geometry()
            window.hide()
            self.target = screen
            window.setWindowState(Qt.WindowNoState)
            window.setScreen(screen)
            bounds = screen.availableGeometry()
            rect = QRect(self._normal_geometry)
            if rect.isEmpty():
                rect.setSize(window.size())
            if (not window.testAttribute(Qt.WA_Moved) or not bounds.contains(rect.center())
                    or rect.top() <= bounds.top()):
                rect.moveCenter(bounds.center())
            # Keep the restore size even when the first show is full screen.
            window.setGeometry(rect)
            # Select the destination while hidden. Never show a normal window
            # on the old monitor on the way to full screen.
            window.winId()
            handle = window.windowHandle()
            # With a hidden QWidget, Windows can still use the old native
            # coordinates to choose the monitor for showFullScreen().
            handle.setGeometry(rect)
            if self._handle is not handle:
                self._handle = handle
                handle.screenChanged.connect(self._screen_changed)
            if self.target is None:
                return False
            if fullscreen:
                window.showFullScreen()
            else:
                window.showNormal()
            if self.target is None:
                return False
            if window.screen() is not screen or screen not in QApplication.screens():
                self._stop("Не удалось открыть выбранный монитор. Показ остановлен.")
                return False
            if not window.testAttribute(Qt.WA_ShowWithoutActivating):
                window.raise_()
            return True
        finally:
            self._switching = False
