"""Named player framing. Bookmarks never contain map pixels or change the blackout."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QInputDialog, QMenu, QMessageBox, QPushButton

from session import ViewState


class ViewsButton(QPushButton):
    changed = Signal()

    def __init__(self, preview):
        super().__init__("Виды игроков")
        self.setObjectName("views")
        self.setToolTip("Сохранить или выбрать положение, масштаб и поворот вида игроков")
        self.preview = preview
        menu = QMenu(self)
        menu.setObjectName("marksMenu")
        self.setMenu(menu)
        self.setEnabled(False)
        self.rebuild()

    def rebuild(self):
        menu = self.menu()
        menu.clear()
        menu.addAction("Сохранить вид…", self.save_current)
        if not self.preview.views:
            return
        menu.addSeparator()
        for name, view in self.preview.views.items():
            action = menu.addAction(name.replace("&", "&&"))
            action.triggered.connect(lambda checked=False, v=view: v.restore(self.preview.camera))
        menu.addSeparator()
        remove = menu.addMenu("Удалить вид")
        remove.setObjectName("marksMenu")
        for name in self.preview.views:
            action = remove.addAction(name.replace("&", "&&"))
            action.triggered.connect(lambda checked=False, n=name: self.remove(n))

    def load(self, views):
        self.preview.views = dict(views)
        self.setEnabled(True)
        self.rebuild()

    def save_current(self):
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Сохранить вид игроков")
        dialog.setLabelText("Название вида")
        dialog.setCancelButtonText("Отмена")
        accepted = dialog.exec()
        name = dialog.textValue().strip()
        dialog.deleteLater()
        if not accepted or not name:
            return
        if not name.isprintable() or len(name) > 80:
            QMessageBox.warning(self, "Название вида", "Введите до 80 печатных символов.")
            return
        if name in self.preview.views:
            replace = QMessageBox.question(self, "Сохранить вид", f"Заменить вид «{name}»?",
                                           QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if replace != QMessageBox.Yes:
                return
        self.preview.views[name] = ViewState.capture(self.preview.camera)
        self.rebuild()
        self.changed.emit()

    def remove(self, name):
        self.preview.views.pop(name)
        self.rebuild()
        self.changed.emit()
