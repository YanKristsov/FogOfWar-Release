"""The host's notes panel and its independent autosave timer."""

import sqlite3

from PySide6.QtCore import QEvent, QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
    QPushButton, QSizePolicy, QStackedWidget, QStyle, QStyledItemDelegate,
    QStyleOptionViewItem, QVBoxLayout, QWidget,
)

from comments import CommentStore
from marks import comment_icon


class CommentDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        # Leave the right edge for the independent delete button.
        text = QStyleOptionViewItem(option)
        text.rect = text.rect.adjusted(0, 0, -36, 0)
        super().paint(painter, text, index)


class NotesPanel(QWidget):
    count_changed = Signal(int)
    jump = Signal(object)
    storage_error = Signal(str)

    def __init__(self, view, preferences):
        super().__init__()
        self.setObjectName("notes")
        self.view = view
        self.store = CommentStore(preferences)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.flush)
        self.icon = comment_icon()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        header = QHBoxLayout()
        title = QLabel("Заметки ведущего")
        title.setProperty("heading", True)
        header.addWidget(title, 1)
        close = QPushButton("×")
        close.setObjectName("closeNotes")
        close.setAccessibleName("Закрыть комментарии")
        close.setToolTip("Закрыть комментарии (Esc)")
        close.clicked.connect(view.cancel_selection)
        header.addWidget(close)
        layout.addLayout(header)
        self.pages = QStackedWidget()
        self.pages.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        layout.addWidget(self.pages, 1)

        self.list_page = QWidget()
        listing = QVBoxLayout(self.list_page)
        listing.setContentsMargins(0, 0, 0, 0)
        listing.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по тексту")
        self.search.setAccessibleName("Поиск по комментариям")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_list)
        self.search.returnPressed.connect(self.first_result)
        listing.addWidget(self.search)
        self.results = QListWidget()
        self.results.setItemDelegate(CommentDelegate(self.results))
        self.results.setAccessibleName("Комментарии к клеткам и областям")
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setTextElideMode(Qt.ElideRight)
        self.results.itemClicked.connect(self.pick_result)
        self.results.itemActivated.connect(self.pick_result)
        listing.addWidget(self.results, 1)
        self.empty = QLabel()
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setObjectName("hint")
        listing.addWidget(self.empty, 1)
        self.pages.addWidget(self.list_page)

        self.edit_page = QWidget()
        edit = QVBoxLayout(self.edit_page)
        edit.setContentsMargins(0, 0, 0, 0)
        edit.setSpacing(6)
        self.location = QLabel()
        self.location.setObjectName("hint")
        self.location.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        edit.addWidget(self.location)
        self.editor = QPlainTextEdit()
        self.editor.setAccessibleName("Комментарий к клетке или области")
        self.editor.setPlaceholderText("Введите комментарий…")
        self.editor.setTabChangesFocus(True)
        self.editor.textChanged.connect(self.changed)
        edit.addWidget(self.editor, 1)
        actions = QHBoxLayout()
        back = QPushButton("К списку")
        back.clicked.connect(self.show_list)
        actions.addWidget(back)
        self.delete_button = QPushButton("Удалить")
        self.delete_button.setObjectName("deleteNote")
        self.delete_button.setAccessibleName("Удалить комментарий")
        self.delete_button.clicked.connect(self.editor.clear)
        actions.addWidget(self.delete_button)
        edit.addLayout(actions)
        self.pages.addWidget(self.edit_page)
        self.status = QLabel()
        self.status.setObjectName("hint")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(self.status)
        for field in (self.search, self.editor):
            field.installEventFilter(self)
        view.comment_selected.connect(self.edit_cell)

    def eventFilter(self, obj, event):
        # Keep Ctrl+Z inside the text field even when its undo stack is empty.
        if event.type() == QEvent.ShortcutOverride and event.matches(QKeySequence.Undo):
            event.accept()
            return True
        return super().eventFilter(obj, event)

    def load(self, path):
        with QSignalBlocker(self.editor), QSignalBlocker(self.search):
            self.editor.clear()
            self.search.setText("")
        self.results.clear()
        try:
            self.view.comments = self.store.load(path)
        except (OSError, sqlite3.Error) as error:
            self.view.comments = {}
            self._error("Не удалось прочитать комментарии", error)
        else:
            self.status.setText("Автосохранение отдельно от .fow")
            self.status.setToolTip(str(self.store.path))
        self.count_changed.emit(len(self.view.comments))
        self.view.update()

    def first_save(self, path):
        self.store.first_save(path)
        if self.flush():
            # The user may have overwritten a session that already has notes.
            self.load(path)
            if self.view.comment_cell is not None:
                self.edit_cell(self.view.comment_cell)
            elif self.view.comment_mode:
                self.show_list()

    def show_list(self):
        self.view.comment_cell = None
        self.view.update()
        self.pages.setCurrentWidget(self.list_page)
        with QSignalBlocker(self.search):
            self.search.clear()
        self.filter_list()
        self.search.setFocus()

    def filter_list(self):
        query = self.search.text().strip().casefold()
        self.results.clear()
        for cell, text in sorted(self.view.comments.items(), key=lambda pair: (pair[0][1], pair[0])):
            if query not in text.casefold():
                continue
            excerpt = " ".join(text.split())
            location = self.view.cell_label(cell)
            item = QListWidgetItem(self.icon, f"{excerpt}\n{location}")
            item.setToolTip(location)
            item.setData(Qt.UserRole, cell)
            # Keep the delete button inside the viewport even for long text.
            item.setSizeHint(QSize(1, self.results.fontMetrics().height() * 2 + 12))
            self.results.addItem(item)
            row = QWidget()
            row.setObjectName("commentActions")
            actions = QHBoxLayout(row)
            actions.setContentsMargins(0, 0, 4, 0)
            actions.addStretch()
            remove = QPushButton()
            remove.setObjectName("removeComment")
            remove.setAccessibleName(f"Удалить комментарий. {location}")
            remove.setToolTip("Удалить комментарий")
            remove.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
            remove.setFixedSize(28, 28)
            remove.clicked.connect(lambda checked=False, target=item: self.remove_result(target))
            actions.addWidget(remove)
            self.results.setItemWidget(item, row)
        self.update_empty()

    def update_empty(self):
        found = self.results.count() > 0
        self.results.setVisible(found)
        self.empty.setVisible(not found)
        self.empty.setText("Ничего не найдено" if self.search.text().strip() else
                           "Щёлкните по клетке или\nвыделите область на карте.")

    def remove_result(self, item):
        # Do not activate the item, move either camera or clear the query.
        self.set_comment(item.data(Qt.UserRole), "")
        self.results.takeItem(self.results.row(item))
        self.update_empty()

    def first_result(self):
        if self.results.count():
            self.pick_result(self.results.item(0))

    def pick_result(self, item):
        if self.pages.currentWidget() == self.list_page:
            self.jump.emit(item.data(Qt.UserRole))

    def edit_cell(self, cell):
        self.view.comment_cell = cell
        self.view.update()
        self.pages.setCurrentWidget(self.edit_page)
        self.location.setText(self.view.cell_label(cell))
        self.location.setToolTip(self.location.text())
        body = self.view.comments.get(cell, "")
        with QSignalBlocker(self.editor):
            self.editor.setPlainText(body)
            self.editor.moveCursor(QTextCursor.End)
        self.delete_button.setEnabled(bool(body))
        self.editor.setFocus()

    def changed(self):
        cell = self.view.comment_cell
        if cell is None:
            return
        text = self.editor.toPlainText()
        if not text.strip():
            text = ""
        self.delete_button.setEnabled(bool(text))
        self.set_comment(cell, text)

    def set_comment(self, cell, text):
        if self.view.comments.get(cell, "") == text:
            return
        if text:
            self.view.comments[cell] = text
        else:
            self.view.comments.pop(cell, None)
        self.count_changed.emit(len(self.view.comments))
        self.view.update()
        self.store.pending[cell] = text
        self.status.setText("Сохраняю…")
        self.timer.start()

    def _error(self, message, error):
        self.status.setText(message)
        self.status.setToolTip(str(error))
        self.storage_error.emit(message)

    def flush(self):
        self.timer.stop()
        if not self.store.pending and not self.store.draft:
            return True
        try:
            self.store.flush()
        except (OSError, sqlite3.Error) as error:
            self._error("Не удалось записать комментарии", error)
            return False
        self.status.setText("Сохранено отдельно от .fow")
        self.status.setToolTip(str(self.store.path))
        return True
