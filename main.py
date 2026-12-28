import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QSettings, QSignalBlocker, QSize, QTimer, Qt
from PySide6.QtGui import (
    QColor, QIcon, QImage, QImageReader, QKeySequence, QPainter, QPainterPath, QPen,
    QPixmap, QShortcut,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
    QAbstractSpinBox, QLineEdit, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSizePolicy,
    QSlider, QStackedWidget, QTextBrowser, QTextEdit, QVBoxLayout, QWidget,
)

from effect_controls import EffectControls
from exits import EXIT_TYPES, exit_icon
from fog import CONCEALED, OPENED, MapView, PlayerPreview, PlayerView, compare_masks
from grid import Tool
from grid_controls import GridControls
from marks import MARKS, mark_icon
from monitors import PlayerDisplay
from navigation import ZoomBar
from notes import NotesPanel
from prop_controls import PropControls
from session import FILE_FILTER, Session, pack_mask
from spell_controls import SpellControls
from views import ViewsButton
from settings import (
    SAVE_MODE_KEY, SAVE_MODES, STYLE, THEME_KEY, THEMES, SettingsDialog, preference, ui_colors,
)


# Earlier releases shared help/skipOnStartup. Leave that preference to them.
APP_VERSION = Path(__file__).with_name("VERSION").read_text(encoding="ascii").strip()
SKIP_STARTUP_HELP = f"welcome/{APP_VERSION}/skipOnStartup"


class WelcomeDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Добро пожаловать — Туман войны")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(22)
        intro = QHBoxLayout()
        intro.setSpacing(18)
        self.emblem = QLabel()
        self.emblem.setObjectName("welcomeEmblem")
        self.emblem.setFixedSize(80, 80)
        self.emblem.setAlignment(Qt.AlignCenter)
        self.emblem.setStyleSheet("background: transparent;")
        seal = QIcon(str(Path(__file__).with_name("FogOfWar-seal.png")))
        self.emblem.setPixmap(seal.pixmap(72, 72))
        intro.addWidget(self.emblem)
        body = QVBoxLayout()
        body.setSpacing(7)
        title = QLabel("Добро пожаловать!")
        title.setObjectName("welcomeTitle")
        body.addWidget(title)
        description = QLabel("«Туман войны» помогает ведущему показывать игрокам "
                             "только открытые участки карты.")
        description.setWordWrap(True)
        description.setMinimumWidth(290)
        body.addWidget(description)
        intro.addLayout(body, 1)
        layout.addLayout(intro)
        footer = QHBoxLayout()
        self.skip_startup = QCheckBox("Больше не показывать при запуске")
        self.skip_startup.setObjectName("startup")
        footer.addWidget(self.skip_startup)
        footer.addStretch()
        start = QPushButton("Начать")
        start.setObjectName("open")
        start.setDefault(True)
        start.setMinimumWidth(96)
        start.clicked.connect(self.accept)
        footer.addWidget(start)
        layout.addLayout(footer)
        self.setFixedWidth(max(504, self.minimumSizeHint().width()))
        self.adjustSize()

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and event.matches(QKeySequence.Undo):
            event.accept()
            return True
        return super().event(event)


class HelpDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Справка — Туман войны")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(12)
        text = QTextBrowser()
        text.setAccessibleName("Памятка ведущего")
        text.setFrameShape(QTextBrowser.NoFrame)
        self.browser = text
        self._help_html = """
            <style>
                h2 { color: %(accent)s; font-size: 17px; margin: 14px 0 6px; }
                p { margin: 5px 0; }
                b { color: %(text)s; }
            </style>
            <h2 style="margin-top: 0">Сетка</h2>
            <p>Откройте PNG и выберите <b>«Клетки»</b>. Сетку приложения видите только вы.</p>
            <p><b>«По двум линиям»</b> — щёлкните по соседним линиям сетки, чтобы задать размер клетки.</p>
            <p><b>«Начало сетки»</b> — укажите пересечение. Уточните сдвиги X и Y кнопками + и −.</p>
            <p><b>«Игровая область»</b> — обведите поле. Клетки за рамкой не выбираются.</p>
            <p><b>Esc</b> — выйти из настройки сетки или отменить незавершённое выделение.</p>

            <h2>Туман</h2>
            <p><b>«Кисть»</b> — ведите по карте с зажатой кнопкой мыши.</p>
            <p><b>«Клетки»</b> — щёлкните по клетке или выделите прямоугольник.</p>
            <p><b>Ctrl+1 · «Открыть»</b> — левая кнопка мыши открывает участки, правая кнопка мыши скрывает.</p>
            <p><b>Ctrl+2 · «Скрыть»</b> — обе кнопки скрывают участки. <b>«Скрыть всё»</b> вернёт туман на всю карту.</p>
            <p><b>Ctrl+Z</b> отменяет последний мазок, выделение тумана или изменение предметов и эффектов.
            <b>Esc</b> возвращает к работе с туманом.</p>

            <h2>Как собрать и загрузить пак предметов</h2>
            <p><b>1. Подготовьте пак.</b> Для каждого предмета сохраните отдельный <b>PNG или WebP</b>
            с прозрачным фоном. Для карты лучше подходит вид сверху. Дайте файлам понятные имена
            и соберите их в одной папке. Для передачи удобно упаковать её в ZIP. Перед импортом распакуйте архив.</p>
            <p style="margin-top: 10px"><b>2. Расставьте стол и бочку.</b> Откройте карту кнопкой <b>«Открыть PNG…»</b>.<br>
            Нажмите <b>«Предметы» → «Загрузить…»</b>. В папке <b>«Таверна»</b> рядом с приложением
            выберите <b>Стол.png</b> и <b>Бочка.webp</b>, удерживая <b>Ctrl</b>.</p>
            <p>В каталоге щёлкните по миниатюре стола, затем по карте. Снова откройте <b>«Каталог»</b>,
            выберите бочку и щёлкните рядом со столом. Каждый щелчок по карте ставит новую копию.</p>
            <p>Нажмите <b>«Выбрать»</b> и щёлкните по предмету. Перетащите его в нужное место.
            Для поворота тяните за жёлтый кружок, для изменения размера — за угол рамки.</p>
            <p style="margin-top: 10px"><b>3. Сохраните сессию.</b> Нажмите <b>«Сохранить»</b> и укажите имя файла, например
            <b>Таверна.fow</b>. Изображения предметов и их расположение хранятся в сессии.
            Исходный <b>PNG карты</b> сохраните отдельно и переносите вместе с файлом <b>.fow</b>.</p>

            <h2>Слои карты</h2>
            <p><b>«Эффекты»</b> — выберите рисунок в палитре. Щёлкните для предмета или протяните линию либо область.
            В режиме <b>«Выбрать»</b> перетащите объект левой кнопкой мыши.
            В режиме <b>«Размер»</b> крутите колесо над картой. Новые элементы видны только ведущему,
            пока вы не разрешите их показ. Туман продолжает скрывать закрытые участки.</p>
            <p>В панелях <b>«Предметы»</b>, <b>«Эффекты»</b> и <b>«Заклинания»</b> нажмите
            <b>«Выбрать»</b> и щёлкните по клетке. Можно сразу нажать на неё правой кнопкой мыши.
            Раскройте список слева от <b>«Удалить»</b> и щёлкните по строке для выбора.
            Кнопка <b>«Все слои»</b> вернёт полный список этой категории.</p>
            <p>Потяните за точки справа. Верхняя строка рисуется поверх остальных.
            <b>Ctrl+Z</b> отменит перестановку. Порядок сохранится вместе с сессией.</p>
            <p><b>Delete</b> удаляет выбранный предмет или эффект с карты.
            <b>Ctrl+Z</b> возвращает его на прежнее место и слой.</p>
            <p><b>«Выходы»</b> — выберите лестницу и щёлкните у края клетки. Фиолетовую игроки увидят
            после полного раскрытия клетки, жёлтую видите только вы. Правая кнопка мыши удаляет отметку.</p>
            <p><b>«Заклинания»</b> — задайте размер в футах. Для взрыва укажите угол клетки, для эманации
            обведите клетки существа. Конус или линию протяните от заклинателя. Чтобы добавить
            ещё одну область, выберите форму или нажмите <b>«+ Новая»</b>. Выберите режим показа
            для каждой области. Поверх тумана появится только контур.</p>
            <p><b>«Комментарии»</b> — щёлкните по клетке, обведите область или выберите облачко.
            Кнопка со счётчиком открывает список с поиском и удалением.</p>

            <h2>Вид игроков</h2>
            <p><b>«Затемнить экран игроков»</b> временно скрывает кадр и сохраняет туман.</p>
            <p>Нажмите <b>«Открыть окно игроков»</b> и перенесите окно на второй монитор.</p>
            <p>Колесо меняет масштаб под указателем. Свою карту двигайте зажатым колесом
            или левой кнопкой мыши с <b>Shift</b>. Кадр игроков останется на месте.</p>
            <p>В <b>превью</b> двигайте кадр игроков левой кнопкой мыши.</p>
            <p><b>Ctrl+0 · «Показать всю карту»</b> вернёт игрокам общий план без изменения тумана.
            Кнопки со стрелками поворачивают выбранный вид. <b>0°</b> сбрасывает его поворот.</p>
            <p><b>«Виды игроков»</b> — сохраните кадр под именем и выберите его из списка.
            Виды хранятся в сессии. Затемнение и туман остаются прежними.</p>
            <p>Когда кадр готов, нажмите <b>«Показать игрокам»</b>.</p>
        """
        self.apply_theme(parent.colors)
        layout.addWidget(text)
        footer = QHBoxLayout()
        footer.addStretch()
        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.close)
        footer.addWidget(close_button)
        layout.addLayout(footer)
        # Measure independently of the browser's initial viewport and scrollbar.
        self.ensurePolished()
        document = text.document().clone()
        document.setTextWidth(675)
        size = document.size().toSize().grownBy(layout.contentsMargins())
        size += QSize(0, footer.sizeHint().height() + layout.spacing() + 8)
        self.resize(size.boundedTo(parent.screen().availableSize() - QSize(40, 64)))

    def apply_theme(self, colors):
        scroll = self.browser.verticalScrollBar()
        position = scroll.value()
        self.browser.setHtml(self._help_html % colors)
        scroll.setValue(position)

    def event(self, event):
        # The application's global undo must not edit fog while reading help.
        if event.type() == QEvent.ShortcutOverride and event.matches(QKeySequence.Undo):
            event.accept()
            return True
        return super().event(event)


def help_icon(color):
    # Draw at 3× so the small icon stays sharp at different display scales.
    icon = QPixmap(48, 48)
    icon.fill(Qt.transparent)
    with QPainter(icon) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(color), 4, Qt.SolidLine, Qt.RoundCap))
        painter.drawEllipse(3, 3, 42, 42)
        mark = QPainterPath(QPointF(18, 18))
        mark.cubicTo(19, 11, 30, 11, 30, 18)
        mark.cubicTo(30, 23, 24, 23, 24, 27)
        painter.drawPath(mark)
        painter.drawPoint(24, 34)
    return QIcon(icon)


class Host(QWidget):
    def __init__(self, preferences=None):
        super().__init__()
        self.preferences = preferences if preferences is not None else QSettings("FogOfWar", "Desktop")
        self._first_show = True
        self.setWindowTitle("Туман войны — Ведущий")
        self.resize(1180, 720)
        self.theme = preference(self.preferences, THEME_KEY, THEMES)
        self.save_mode = preference(self.preferences, SAVE_MODE_KEY, SAVE_MODES)
        self.settings_dialog = None
        self.colors = ui_colors(self.theme, QApplication.styleHints().colorScheme())
        self.setStyleSheet(STYLE.substitute(self.colors))
        self.players = PlayerView()
        self.display = PlayerDisplay(self.players)
        self._display_notice = ""
        self._monitor_chosen = False
        self.view = MapView()
        self.preview = PlayerPreview(self.players)
        self.view.map_loaded.connect(self.players.camera.load)
        self.map_path = self.session_path = None
        self._packed_mask = None
        self._loading = False
        self._following_comment = False
        self._save_notice = None
        self._manually_saved = False
        self._auto_pending = False
        self._autosave = QTimer(self)
        self._autosave.setSingleShot(True)
        self._autosave.setInterval(700)
        self._autosave.timeout.connect(self.flush_autosave)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(12)
        header = QVBoxLayout()
        header.setSpacing(6)
        layout.addLayout(header)
        toolbar = QWidget()
        toolbar.setObjectName("toolbar")
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)
        header.addWidget(toolbar)
        choose = QPushButton("Открыть PNG…")
        choose.setObjectName("open")
        choose.clicked.connect(self.choose_map)
        bar.addWidget(choose)
        self.open_session_button = QPushButton("Открыть сессию")
        self.open_session_button.clicked.connect(self.open_session)
        self.save_button = QPushButton("Сохранить")
        self.save_button.setEnabled(False)
        self.update_save_tooltip()
        self.save_button.clicked.connect(self.save_session)
        self.save_copy_button = QPushButton("Сохранить копию")
        self.save_copy_button.setEnabled(False)
        self.save_copy_button.setToolTip("Сохранить текущее состояние в отдельный файл, не меняя исходный.")
        self.save_copy_button.clicked.connect(self.save_copy)
        for button in (self.open_session_button, self.save_button, self.save_copy_button):
            bar.addWidget(button)
        bar.addStretch()
        self.marks_button, self.mark_actions = self.tool_menu("Пометки", MARKS, mark_icon, self.choose_mark)
        self.marks_button.setToolTip("Выбрать пометку для клетки. Пометки видит только ведущий.")
        bar.addWidget(self.marks_button)
        self.exits_button, self.exit_actions = self.tool_menu("Выходы", EXIT_TYPES, exit_icon, self.choose_exit)
        self.exits_button.menu().insertSeparator(self.exit_actions["stairs_public"])
        self.exits_button.setToolTip(
            "Выберите сторону клетки. Зелёный выход и фиолетовая лестница видны игрокам "
            "после полного раскрытия клетки. Оранжевый выход и жёлтую лестницу видит только ведущий.")
        bar.addWidget(self.exits_button)
        self.ruler_button = QPushButton("Линейка")
        self.ruler_button.setCheckable(True)
        self.ruler_button.clicked.connect(self.toggle_ruler)
        bar.addWidget(self.ruler_button)
        self.undo_button = QPushButton("Отменить")
        self.undo_button.setEnabled(False)
        self.undo_button.setToolTip("Отменить изменение тумана, предметов, эффектов или порядка слоёв (Ctrl+Z)")
        self.undo_button.clicked.connect(self.view.undo)
        self.view.can_undo.connect(self.undo_button.setEnabled)
        self.undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.undo_shortcut.setContext(Qt.ApplicationShortcut)
        self.undo_shortcut.activated.connect(self.view.undo)
        self.escape_shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self.escape_shortcut.activated.connect(self.view.cancel_selection)
        bar.addWidget(self.undo_button)
        self.open_players = QPushButton("Открыть окно игроков")
        self.open_players.clicked.connect(self.show_players)
        bar.addWidget(self.open_players)
        self.close_players_button = QPushButton("Закрыть окно игроков")
        self.close_players_button.clicked.connect(self.players.close)
        bar.addWidget(self.close_players_button)
        info = QHBoxLayout()
        header.addLayout(info)
        self.views_button = ViewsButton(self.preview)
        self.views_button.changed.connect(self.session_changed)
        self.status = QLabel("Карта не выбрана")
        self.session_status = QLabel()
        self.session_status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for label in (self.status, self.session_status):
            label.setObjectName("hint")
            label.setTextFormat(Qt.PlainText)
            label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            info.addWidget(label, 1)
        self.compare_button = QPushButton("Что изменится при показе")
        self.compare_button.setObjectName("compare")
        self.compare_button.setCheckable(True)
        self.compare_button.setEnabled(False)
        self.compare_button.setToolTip("Затемните экран игроков, чтобы сравнить туман с последним показом.")
        self.compare_button.toggled.connect(self.update_comparison)
        info.insertWidget(1, self.compare_button)
        self.compare_status = QLabel()
        self.compare_status.setObjectName("comparison")
        self.compare_status.hide()
        info.insertWidget(2, self.compare_status)
        info.addWidget(self.views_button)

        body = QHBoxLayout()
        body.setSpacing(18)
        layout.addLayout(body, 1)
        editor = QVBoxLayout()
        editor.setSpacing(10)
        body.addLayout(editor, 1)
        self.grid_controls = GridControls(self.view)
        editor.addWidget(self.grid_controls)
        editor.addWidget(self.view, 1)
        self.hint = QLabel()
        self.hint.setObjectName("instruction")
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(36)
        footer = QHBoxLayout()
        footer.addWidget(self.hint, 1)
        self.host_zoom = ZoomBar(self.view, "Вся карта ведущего", "ведущего")
        self.host_zoom.turn_requested.connect(self.turn_host)
        footer.addWidget(self.host_zoom)
        editor.addLayout(footer)
        navigation = QHBoxLayout()
        self.notes = NotesPanel(self.view, self.preferences)
        self.comments_button = QPushButton("Комментарии")
        self.comments_button.setObjectName("comments")
        self.comments_button.setCheckable(True)
        self.comments_button.setToolTip(
            "Щёлкните по клетке или выделите область. Нажмите на облачко, чтобы открыть комментарий."
        )
        self.comments_button.clicked.connect(self.toggle_comments)
        navigation.addWidget(self.comments_button)
        self.comment_count = QPushButton(self.notes.icon, "0")
        self.comment_count.setObjectName("commentCount")
        self.comment_count.setIconSize(QSize(21, 21))
        self.comment_count.setAccessibleName("Список комментариев")
        self.comment_count.setToolTip("Все комментарии и поиск по тексту")
        self.comment_count.clicked.connect(self.show_comment_list)
        self.notes.count_changed.connect(lambda count: self.comment_count.setText(str(count)))
        self.notes.jump.connect(self.follow_comment)
        self.notes.storage_error.connect(self.status.setText)
        navigation.addWidget(self.comment_count)
        self.effects_button = QPushButton("Эффекты")
        self.effects_button.setObjectName("effectsButton")
        self.effects_button.setCheckable(True)
        self.effects_button.setToolTip("Добавить, переместить или изменить объекты и эффекты")
        self.effects_button.clicked.connect(self.toggle_effects)
        navigation.addWidget(self.effects_button)
        self.spells_button = QPushButton("Заклинания")
        self.spells_button.setObjectName("spellsButton")
        self.spells_button.setCheckable(True)
        self.spells_button.setToolTip("Взрыв, эманация, конус или линия по текущей сетке")
        self.spells_button.clicked.connect(self.toggle_spells)
        navigation.addWidget(self.spells_button)
        self.props_button = QPushButton("Предметы")
        self.props_button.setObjectName("propsButton")
        self.props_button.setCheckable(True)
        self.props_button.setToolTip("Загрузить PNG или WebP и расставить предметы на карте")
        self.props_button.clicked.connect(self.toggle_props)
        navigation.addWidget(self.props_button)
        nav_hint = QLabel("Масштаб — колесо.\nСдвиг — зажатое колесо.")
        nav_hint.setToolTip("Для сдвига карты зажмите колесо или Shift и левую кнопку мыши.")
        nav_hint.setObjectName("hint")
        nav_hint.setWordWrap(True)
        navigation.addWidget(nav_hint, 1)
        self.settings_button = QPushButton("Настройки")
        self.settings_button.setObjectName("settings")
        self.settings_button.clicked.connect(self.show_settings)
        navigation.addWidget(self.settings_button)
        self.welcome_dialog = None
        self.help_dialog = None
        self.help_button = QPushButton(help_icon(self.colors["icon"]), "Справка")
        self.help_button.setObjectName("help")
        self.help_button.setIconSize(QSize(16, 16))
        self.help_button.clicked.connect(self.show_help)
        navigation.addWidget(self.help_button)
        editor.addLayout(navigation)
        panel = QWidget()
        panel.setFixedWidth(272)
        body.addWidget(panel)
        sidebar = QVBoxLayout(panel)
        sidebar.setContentsMargins(0, 0, 0, 0)
        sidebar.setSpacing(6)
        self.add_screen_controls(sidebar)
        sidebar.addSpacing(6)
        self.panels = QStackedWidget()
        self.controls = QWidget()
        self.controls.setObjectName("fogControls")
        self.panels.addWidget(self.controls)
        self.notes.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.panels.addWidget(self.notes)
        self.prop_controls = PropControls(self.view, self.hint)
        self.prop_controls.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.panels.addWidget(self.prop_controls)
        self.effect_controls = EffectControls(self.view, self.hint)
        self.effect_controls.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.panels.addWidget(self.effect_controls)
        self.spell_controls = SpellControls(self.view, self.hint)
        self.spell_controls.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.panels.addWidget(self.spell_controls)
        sidebar.addWidget(self.panels)
        sidebar.addStretch()
        self.setup_tools()
        self.setup_shortcuts()
        self.view.tool_changed.connect(self.sync_tools)
        self.view.grid_changed.connect(self.sync_tools)
        self.view.overlay_changed.connect(self.sync_tools)
        self.sync_tools()
        for signal in (self.view.changed, self.view.grid_changed, self.view.tool_changed,
                       self.view.marks_changed, self.view.exits_changed, self.view.effects.changed,
                       self.view.spells.changed, self.view.props.changed,
                       self.view.camera.changed, self.players.camera.changed,
                       self.preview.screen_changed, self.grid_controls.lines.toggled):
            signal.connect(self.session_changed)
        QApplication.styleHints().colorSchemeChanged.connect(self.system_theme_changed)

    def show_settings(self):
        if self.settings_dialog is None:
            self.settings_dialog = SettingsDialog(self)
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def change_theme(self):
        self.theme = self.settings_dialog.theme_combo.currentData()
        self.preferences.setValue(THEME_KEY, self.theme)
        self.preferences.sync()
        self.apply_theme(QApplication.styleHints().colorScheme())

    def system_theme_changed(self, scheme):
        if self.theme == "system":
            self.apply_theme(scheme)

    def apply_theme(self, scheme):
        colors = ui_colors(self.theme, scheme)
        if self.colors == colors:
            return
        self.colors = colors
        self.setStyleSheet(STYLE.substitute(colors))
        self.help_button.setIcon(help_icon(colors["icon"]))
        if self.help_dialog is not None:
            self.help_dialog.apply_theme(colors)
        if self._save_notice and self._save_notice[2]:
            self.session_status.setStyleSheet(f"color: {colors['danger']}")
        self.update_screen_status()

    def change_save_mode(self):
        self.save_mode = self.settings_dialog.save_combo.currentData()
        if self.save_mode == "manual":
            self.cancel_autosave()
        self.preferences.setValue(SAVE_MODE_KEY, self.save_mode)
        self.preferences.sync()
        self.update_save_tooltip()
        if self._save_notice and self._save_notice[1] is None:
            self.show_save_status()

    def update_save_tooltip(self):
        if self.save_mode == "manual":
            self.save_button.setToolTip("Сохранить сессию. При закрытии изменения не записываются.")
        elif self._manually_saved:
            self.save_button.setToolTip("Сохранить сейчас. Автоматическое сохранение включено.")
        else:
            self.save_button.setToolTip("Сохранить сессию и включить автосохранение для этого файла.")

    def add_screen_controls(self, sidebar):
        header = QHBoxLayout()
        heading = QLabel("Превью игроков")
        heading.setProperty("heading", True)
        header.addWidget(heading)
        header.addStretch()
        self.window_state = QLabel()
        self.window_state.setObjectName("hint")
        header.addWidget(self.window_state)
        sidebar.addLayout(header)
        monitors = QHBoxLayout()
        monitors.setSpacing(6)
        self.monitor_combo = QComboBox()
        self.monitor_combo.setAccessibleName("Монитор игроков")
        self.monitor_combo.setPlaceholderText("Выбор экрана")
        self.monitor_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        monitors.addWidget(self.monitor_combo, 1)
        self.fullscreen_button = QPushButton("На весь экран")
        self.fullscreen_button.setObjectName("fullscreen")
        self.fullscreen_button.clicked.connect(self.toggle_fullscreen)
        monitors.addWidget(self.fullscreen_button)
        sidebar.addLayout(monitors)
        self.fullscreen_button.setMinimumWidth(self.fullscreen_button.sizeHint().width())
        self.preview.setMinimumHeight(72)
        self.preview.setMaximumHeight(170)
        sidebar.addWidget(self.preview, 1)
        self.player_zoom = ZoomBar(self.preview, "Показать всю карту", "игроков", compact=True)
        self.player_zoom.turn_requested.connect(self.preview.camera.rotate)
        self.player_zoom.fit.setToolTip("Вернёт общий план у игроков, не открывая скрытые участки")
        sidebar.addWidget(self.player_zoom)
        self.screen_status = QLabel()
        self.screen_status.setAlignment(Qt.AlignCenter)
        self.screen_status.setWordWrap(True)
        self.screen_status.setFixedHeight(48)
        sidebar.addWidget(self.screen_status)
        self.blackout = QPushButton()
        self.blackout.setObjectName("blackout")
        self.blackout.setCheckable(True)
        self.blackout.toggled.connect(self.toggle_blackout)
        sidebar.addWidget(self.blackout)
        self.players.visibility_changed.connect(self.update_screen_status)
        self.players.exit_fullscreen.connect(self.show_players)
        self.display.disconnected.connect(self.display_lost)
        self.display.moved.connect(self.player_moved)
        self.monitor_combo.currentIndexChanged.connect(self.monitor_selected)
        app = QApplication.instance()
        app.screenAdded.connect(self.refresh_monitors)
        app.screenRemoved.connect(self.monitor_removed)
        self.view.changed.connect(self.refresh_players)
        self.view.exits_changed.connect(self.refresh_exits)
        self.view.effects.changed.connect(self.refresh_exits)
        self.view.props.changed.connect(self.refresh_exits)
        self.view.spells.changed.connect(self.refresh_exits)
        self.view.grid_changed.connect(self.refresh_exits)
        self.refresh_monitors()

    @staticmethod
    def tool_menu(title, choices, icon, select):
        button = QPushButton(title)
        button.setObjectName("marks")
        button.setCheckable(True)
        menu = QMenu(button)
        menu.setObjectName("marksMenu")
        actions = {}
        for kind, (label, _) in choices.items():
            action = menu.addAction(icon(kind), label)
            action.triggered.connect(lambda checked=False, k=kind: select(k))
            actions[kind] = action
        button.setMenu(menu)
        return button, actions

    def setup_tools(self):
        brush = QVBoxLayout(self.controls)
        brush.setContentsMargins(0, 0, 0, 0)
        brush.setSpacing(6)
        heading = QLabel("Туман войны")
        heading.setProperty("heading", True)
        brush.addWidget(heading)
        self.brush_button = QPushButton("Кисть")
        self.cells_button = QPushButton("Клетки")
        tool_group = QButtonGroup(self)
        tool_group.addButton(self.ruler_button)
        tool_group.addButton(self.marks_button)
        tool_group.addButton(self.exits_button)
        tool_group.addButton(self.comments_button)
        tool_group.addButton(self.effects_button)
        tool_group.addButton(self.props_button)
        tool_group.addButton(self.spells_button)
        tool_row = QHBoxLayout()
        for button, tool in ((self.brush_button, Tool.BRUSH), (self.cells_button, Tool.CELLS)):
            button.setCheckable(True)
            tool_group.addButton(button)
            button.clicked.connect(lambda _, t=tool: self.view.set_tool(t))
            tool_row.addWidget(button)
        brush.addLayout(tool_row)
        tools = QHBoxLayout()
        brush.addLayout(tools)
        self.reveal = QPushButton("Открыть")
        self.hide_tool = QPushButton("Скрыть")
        self.reveal.setToolTip("Открывать участки карты (Ctrl+1)")
        self.hide_tool.setToolTip("Скрывать участки карты (Ctrl+2)")
        self.hide_tool.setObjectName("hide")
        modes = QButtonGroup(self)
        for button in (self.reveal, self.hide_tool):
            button.setCheckable(True)
            modes.addButton(button)
            tools.addWidget(button)
        self.reveal.setChecked(True)
        self.hide_tool.toggled.connect(self.set_mode)
        self.brush_size = QWidget()
        brush_options = QVBoxLayout(self.brush_size)
        brush_options.setContentsMargins(0, 0, 0, 0)
        brush_options.setSpacing(4)
        shape_row = QHBoxLayout()
        shape_row.addWidget(QLabel("Форма кисти"))
        self.brush_shape = QComboBox()
        self.brush_shape.setAccessibleName("Форма кисти")
        self.brush_shape.addItem("Круглая", "round")
        self.brush_shape.addItem("Квадратная", "square")
        self.brush_shape.currentIndexChanged.connect(self.change_brush_shape)
        shape_row.addWidget(self.brush_shape, 1)
        brush_options.addLayout(shape_row)
        size_row = QHBoxLayout()
        brush_options.addLayout(size_row)
        brush.addWidget(self.brush_size)
        size_row.addWidget(QLabel("Размер"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setToolTip("Диаметр круга или сторона квадрата в процентах от короткой стороны карты")
        self.slider.setRange(1, 30)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(1)
        self.slider.setAccessibleName("Размер кисти в процентах")
        self.smaller = GridControls.step_button("−", lambda: self.slider.setValue(self.slider.value() - 1))
        self.larger = GridControls.step_button("+", lambda: self.slider.setValue(self.slider.value() + 1))
        self.smaller.setToolTip("Уменьшить кисть на 1 %")
        self.larger.setToolTip("Увеличить кисть на 1 %")
        size_row.setSpacing(4)
        self.slider.setValue(self.view.brush_percent)
        self.slider.valueChanged.connect(self.set_size)
        size_row.addWidget(self.smaller)
        size_row.addWidget(self.slider, 1)
        size_row.addWidget(self.larger)
        self.percent = QLabel(f"{self.slider.value()} %")
        self.percent.setMinimumWidth(44)
        self.percent.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        size_row.addWidget(self.percent)
        brush.addWidget(self.grid_controls.lines)
        self.area_status = QLabel()
        self.area_status.setObjectName("hint")
        self.area_status.setWordWrap(True)
        brush.addWidget(self.area_status)
        self.reset = QPushButton("Скрыть всё")
        self.reset.setObjectName("reset")
        self.reset.setToolTip(
            "Закроет все открытые участки карты. Если нужно только временно убрать картинку "
            "у игроков, нажмите “Затемнить экран игроков”"
        )
        self.reset.clicked.connect(self.view.hide_all)
        brush.addWidget(self.reset)
        self.controls.setEnabled(False)

    def setup_shortcuts(self):
        self.map_shortcuts = []
        for key, action in (("Ctrl+1", lambda: self.select_fog_mode(False)),
                            ("Ctrl+2", lambda: self.select_fog_mode(True)),
                            ("Ctrl+0", self.player_zoom.fit.click),
                            (Qt.Key_Delete, self.delete_selected)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(action)
            self.map_shortcuts.append(shortcut)
        for field in self.findChildren(QWidget):
            if isinstance(field, (QAbstractSpinBox, QLineEdit, QTextEdit, QPlainTextEdit)):
                field.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.ShortcutOverride and (
                event.key() == Qt.Key_Delete or
                (event.modifiers() == Qt.ControlModifier
                 and event.key() in (Qt.Key_1, Qt.Key_2, Qt.Key_0))):
            event.accept()
            return True
        return super().eventFilter(obj, event)

    def delete_selected(self):
        # Inactive tools retain their selection when the host switches panels.
        if QApplication.activePopupWidget() is not None:
            return
        if self.view.props.active:
            self.view.props.delete()
        elif self.view.effects.active:
            self.view.effects.delete()

    def select_fog_mode(self, hide):
        if self.view.grid is None:
            return
        self.view.cancel_selection()
        (self.hide_tool if hide else self.reveal).setChecked(True)
        self.view.setFocus()

    def toggle_effects(self):
        self.view.set_effects(not self.view.effects.active)
        self.view.setFocus()

    def toggle_props(self):
        self.view.set_props(not self.view.props.active)
        self.view.setFocus()

    def toggle_spells(self):
        self.view.set_spells(not self.view.spells.active)
        self.view.setFocus()

    def toggle_ruler(self):
        self.view.set_ruler(self.view.ruler is None)
        self.view.setFocus()

    def choose_mark(self, kind):
        self.view.set_mark_kind(kind)
        self.view.setFocus()

    def choose_exit(self, kind):
        self.view.set_exit_kind(kind)
        self.view.setFocus()

    def turn_host(self, angle):
        self.view.rotate(angle)
        self.host_zoom.refresh()
        self.view.setFocus()
        self.sync_tools()

    def toggle_comments(self):
        self.view.set_comments(not self.view.comment_mode)
        self.view.setFocus()

    def show_comment_list(self):
        if not self.view.comment_mode:
            self.view.set_comments(True)
        else:
            self.notes.show_list()

    def follow_comment(self, cell):
        # A lookup redraws the host camera but never starts a .fow write.
        self._following_comment = True
        try:
            self.view.focus_comment(cell)
        finally:
            self._following_comment = False

    def sync_tools(self):
        tool = self.view.tool
        brush = tool == Tool.BRUSH
        measuring = self.view.ruler is not None
        kind = self.view.mark_kind
        exit_kind = self.view.exit_kind
        configuring = tool not in (Tool.BRUSH, Tool.CELLS)
        for button in (self.marks_button, self.exits_button, self.comments_button, self.comment_count,
                       self.effects_button, self.spells_button, self.props_button):
            button.setEnabled(self.view.grid is not None and not configuring)
        panel = (self.notes if self.view.comment_mode else self.prop_controls
                 if self.view.props.active else self.effect_controls
                 if self.view.effects.active else self.spell_controls
                 if self.view.spells.active else self.controls)
        if self.panels.currentWidget() != panel:
            if self.panels.currentWidget() == self.notes:
                self.notes.flush()
            self.panels.setCurrentWidget(panel)
            if panel == self.notes:
                self.notes.show_list()
        self.marks_button.setIcon(self.mark_actions[kind].icon() if kind else QIcon())
        self.exits_button.setIcon(self.exit_actions[exit_kind].icon() if exit_kind else QIcon())
        self.ruler_button.setEnabled(self.view.grid_configured and not configuring)
        if not self.view.grid_configured:
            self.ruler_button.setToolTip("Сначала настройте сетку")
        elif configuring:
            self.ruler_button.setToolTip("Завершите настройку сетки или нажмите Esc")
        else:
            self.ruler_button.setToolTip(
                "Расстояние в клетках, футах и метрах. Каждый шаг считается за одну клетку.\n"
                "Прямой шаг стоит 5 футов. Диагональные шаги чередуются по 5 и 10 футов."
            )
        if self.view.props.active:
            current = self.props_button
        elif self.view.effects.active:
            current = self.effects_button
        elif self.view.spells.active:
            current = self.spells_button
        elif self.view.comment_mode:
            current = self.comments_button
        elif exit_kind:
            current = self.exits_button
        elif kind:
            current = self.marks_button
        elif measuring:
            current = self.ruler_button
        else:
            current = self.brush_button if brush else self.cells_button
        current.setChecked(True)
        self.reveal.setEnabled(not self.view.overlay_active)
        self.hide_tool.setEnabled(not self.view.overlay_active)
        self.brush_size.setEnabled(not self.view.overlay_active)
        self.brush_size.setVisible(brush)
        if self.view.grid is not None:
            area = self.view.grid.area
            self.area_status.setText(
                f"Игровая область   {area.width()} × {area.height()} пикс.\n"
                f"Левый верхний угол   X {area.x()}   Y {area.y()}"
            )
        self.area_status.setVisible(not brush)
        if self.view.props.active:
            self.prop_controls.sync()
            return
        if self.view.effects.active:
            self.effect_controls.sync()
            return
        if self.view.spells.active:
            self.spell_controls.sync()
            return
        if exit_kind:
            self.hint.setText(f"{EXIT_TYPES[exit_kind][0]} · Нажмите у нужной стороны клетки.\n"
                              "Левая кнопка мыши — поставить или заменить, правая — удалить. Esc — выйти.")
            return
        if self.view.comment_mode:
            self.hint.setText("Щёлкните по клетке или протяните рамку.\n"
                              "Облачко открывает заметку. Esc — выйти.")
            return
        if kind:
            self.hint.setText(f"{MARKS[kind][0]} · Левая кнопка мыши — поставить или заменить.\n"
                              "Правая кнопка мыши — удалить. Esc — выйти.")
            return
        if measuring:
            self.hint.setText("Щёлкните по начальной и конечной клеткам.\n"
                              "Следующий щелчок начнёт новый замер. Esc — выйти.")
            return
        if tool == Tool.MEASURE:
            if self.view.measuring_second:
                text = "Теперь укажите соседнюю параллельную линию на PNG."
            else:
                text = "Щёлкните по первой линии PNG, затем по соседней. Двигайтесь поперёк линий."
        elif tool == Tool.ORIGIN:
            text = "Щёлкните в точке пересечения двух линий PNG, чтобы совместить сетку."
        elif tool == Tool.AREA:
            text = "Зажмите левую кнопку мыши и обведите игровую область от угла до угла."
        else:
            text = ("Ведите кисть по карте." if brush else
                    "Щёлкните по клетке или протяните прямоугольник.")
            buttons = ("Левая кнопка мыши и правая кнопка мыши скрывают участок."
                       if self.view.hide_mode else
                       "Открыть — левая кнопка мыши. Скрыть — правая кнопка мыши.")
            self.hint.setText(f"{text}\n{buttons}")
            return
        self.hint.setText(f"{text}\nДля отмены настройки нажмите Esc или правую кнопку мыши.")

    def set_mode(self, hiding):
        self.view.hide_mode = hiding
        self.sync_tools()
        self.view.update()

    def set_size(self, value):
        self.view.brush_percent = value
        self.smaller.setEnabled(value > self.slider.minimum())
        self.larger.setEnabled(value < self.slider.maximum())
        self.percent.setText(f"{value} %")
        self.view.update()

    def change_brush_shape(self):
        self.view.brush_shape = self.brush_shape.currentData()
        self.view.update()

    def refresh_players(self):
        self._packed_mask = None
        self.refresh_exits()
        if self.compare_button.isChecked():
            self.update_comparison()

    def refresh_exits(self):
        frame = self.view.props.player_frame(self.view.frame)
        frame = self.view.effects.player_frame(frame)
        self.preview.set_frame(frame, self.view.player_exits(), self.view.spells.public_paths())
        if not self.blackout.isChecked():
            self.publish_preview()

    def publish_preview(self):
        self.display.publish(self.preview.frame, self.preview.exit_bars, self.preview.spell_paths)

    def update_comparison(self):
        active = self.blackout.isChecked() and self.compare_button.isChecked()
        self.view.fog_diff = compare_masks(self.players.last_mask, self.view.frame) if active else QImage()
        self.compare_status.setVisible(active)
        if active:
            if self.view.fog_diff.isNull():
                self.compare_status.setText("Нет изменений")
            else:
                self.compare_status.setText(
                    f'<span style="color:{OPENED}">■</span> Откроется &nbsp; '
                    f'<span style="color:{CONCEALED}">■</span> Скроется')
        self.view.update()

    def toggle_blackout(self, dark):
        # Disconnect the live frame while preparing edits, even across a reopen.
        self.compare_button.setChecked(False)
        if not dark and not self.players.isVisible():
            self.show_players()
        elif not dark and self.players.isMinimized():
            self.open_display(self.players.isFullScreen())
        elif dark:
            self.display.publish(QImage())
        else:
            self.publish_preview()
        self.compare_button.setEnabled(dark and not self.players.last_mask.isNull())
        self.compare_button.setToolTip(
            "Показать изменения тумана только на карте ведущего." if self.compare_button.isEnabled()
            else "Сначала покажите карту игрокам и затемните их экран.")
        self.players.repaint()
        self.update_screen_status()

    def update_screen_status(self):
        screen = self.monitor_combo.currentData()
        visible = self.players.isVisible()
        self.open_players.setVisible(not visible)
        self.close_players_button.setVisible(visible)
        self.open_players.setEnabled(screen is not None)
        self.fullscreen_button.setEnabled(screen is not None)
        self.blackout.setEnabled(visible or screen is not None)
        if visible and self.players.isFullScreen() and self.display.target is screen:
            self.fullscreen_button.setText("В окно")
            self.fullscreen_button.setToolTip("Вернуть окно игроков в оконный режим")
        else:
            self.fullscreen_button.setText("На весь экран")
            self.fullscreen_button.setToolTip("Открыть окно игроков на выбранном мониторе. Выйти можно клавишей Esc в окне игроков.")
        window_state = ""
        if not visible:
            window_state = "Окно закрыто"
        elif self.players.isMinimized():
            window_state = "Окно свёрнуто"
        output = self.display.target
        self.window_state.setText(window_state or self.monitor_name(output))
        if self.blackout.isChecked():
            self.blackout.setText("Показать игрокам")
            message = "У игроков сейчас чёрный экран"
            state = "darkened"
        else:
            self.blackout.setText("Затемнить экран игроков")
            if window_state:
                message = "При открытии окна игроки увидят этот кадр"
                state = "closed"
            else:
                message = "Идёт показ игрокам"
                state = "live"
        if self._display_notice:
            message = self._display_notice
            state = "lost"
        background, color = self.colors[state + "_bg"], self.colors[state + "_text"]
        self.screen_status.setText(message)
        self.screen_status.setStyleSheet(
            f"background: {background}; color: {color}; font-weight: bold; "
            "border-radius: 6px; padding: 0 10px;"
        )

    def showEvent(self, event):
        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            self.windowHandle().screenChanged.connect(self.refresh_monitors)
            self.refresh_monitors()
            # Let the host reach its screen before positioning the modeless dialog.
            QTimer.singleShot(0, self, self._show_welcome)

    def _show_welcome(self):
        if (self.isVisible() and self.welcome_dialog is None
                and not self.preferences.value(SKIP_STARTUP_HELP, False, type=bool)):
            self.welcome_dialog = WelcomeDialog(self)
            self.welcome_dialog.skip_startup.toggled.connect(self._save_welcome_preference)
            self.welcome_dialog.show()

    def _save_welcome_preference(self, skip):
        self.preferences.setValue(SKIP_STARTUP_HELP, skip)
        self.preferences.sync()

    def show_help(self):
        if self.welcome_dialog is not None:
            self.welcome_dialog.close()
        if self.help_dialog is None:
            self.help_dialog = HelpDialog(self)
        self.help_dialog.show()
        self.help_dialog.raise_()
        self.help_dialog.activateWindow()

    def monitor_name(self, screen):
        if screen not in self._screens:
            return ""
        name = screen.name().upper()
        suffix = name.partition("DISPLAY")[2]
        number = suffix if suffix.isdecimal() else self._screens.index(screen) + 1
        return f"Монитор {number}"

    def monitor_removed(self, screen):
        self.refresh_monitors(removed=screen)

    def refresh_monitors(self, *_args, removed=None):
        previous = self.monitor_combo.currentData()
        self._screens = [s for s in QApplication.screens() if s is not removed]
        own = self.screen()
        target = self.display.target
        if self._monitor_chosen and previous in self._screens:
            target = previous
        if target not in self._screens:
            self._monitor_chosen = False
            target = None if self._display_notice else next(
                (s for s in self._screens if s is not own), own)
        with QSignalBlocker(self.monitor_combo):
            self.monitor_combo.clear()
            for i, screen in enumerate(self._screens):
                name = self.monitor_name(screen)
                self.monitor_combo.addItem(name + (" · мой" if screen is own else ""), screen)
                size = screen.size() * screen.devicePixelRatio()
                detail = f"{name} · {size.width()} × {size.height()}"
                if screen is own:
                    detail += " · экран ведущего"
                self.monitor_combo.setItemData(i, detail, Qt.ToolTipRole)
            self.monitor_combo.setCurrentIndex(self._screens.index(target) if target in self._screens else -1)
        self.update_monitor_controls()

    def monitor_selected(self):
        self._monitor_chosen = True
        self.update_monitor_controls()

    def update_monitor_controls(self):
        detail = self.monitor_combo.currentData(Qt.ToolTipRole)
        self.monitor_combo.setToolTip(detail or "Выберите монитор для окна игроков")
        self.update_screen_status()

    def display_lost(self, message):
        self._display_notice = message
        self._monitor_chosen = False
        self.blackout.setChecked(True)
        self.refresh_monitors()

    def player_moved(self):
        self._monitor_chosen = False
        self.refresh_monitors()
        if not self.blackout.isChecked():
            self.publish_preview()

    def open_display(self, fullscreen):
        screen = self.monitor_combo.currentData()
        self.players.setAttribute(Qt.WA_ShowWithoutActivating, screen is not self.screen())
        if self.display.show_on(screen, fullscreen):
            self._display_notice = ""
            if not self.blackout.isChecked():
                self.publish_preview()
            self.players.repaint()
            self.update_screen_status()

    def toggle_fullscreen(self):
        same = self.display.target is self.monitor_combo.currentData()
        self.open_display(not (same and self.players.isFullScreen() and self.players.isVisible()))

    def show_players(self):
        self.open_display(False)

    def choose_map(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите карту", "", "PNG (*.png *.PNG)")
        if not path:
            return
        path = Path(path).absolute()
        image = self.read_png(path)
        if image.isNull():
            self.status.setText("Не удалось открыть карту. Проверьте PNG и доступ к файлу.")
            return
        self.install_map(path, image)

    @staticmethod
    def read_png(path):
        if not path.is_file():
            return QImage()
        reader = QImageReader(str(path), b"png")
        reader.setAutoDetectImageFormat(False)
        return reader.read()

    def install_map(self, png, image, path=None, session=None):
        # Restoring the saved controls and cameras is not a user edit.
        mask = session.mask_for(image) if session else None
        if not self.notes.flush() or not self.flush_autosave():
            return
        self._loading = True
        try:
            if not self.view.set_map(image, mask=mask, grid=session.grid if session else None,
                                     marks=session.marks if session else None,
                                     exits=session.exits if session else None,
                                     props=session.props if session else None,
                                     effects=session.effects if session else (),
                                     spells=session.spells if session else (),
                                     tool=Tool.CELLS if session and session.cells else Tool.BRUSH):
                self.status.setText("Не удалось открыть карту. Недостаточно памяти.")
                return
            self.players.last_mask = QImage()
            self.views_button.load(session.views if session else {})
            self.compare_button.setChecked(False)
            self.compare_button.setEnabled(False)
            if session:
                session.host.restore(self.view.camera)
                session.players.restore(self.players.camera)
                self.grid_controls.lines.setChecked(session.lines)
                if not self.players.isVisible():
                    # Preserve the prepared framing at first show without moving the
                    # window, selecting a monitor or enlarging it beyond its bounds.
                    size = session.screen
                    if size.width() > self.players.width() or size.height() > self.players.height():
                        size = size.scaled(self.players.size(), Qt.KeepAspectRatio)
                    self.players.resize(size)
                    self.preview.set_screen_size(self.players.size())
            self.map_path, self.session_path = png, path
            # Opening an existing file does not enable automatic writes.
            self._manually_saved = False
            self.update_save_tooltip()
            self._packed_mask = session.fog if session else None
            self.controls.setEnabled(True)
            self.reveal.setChecked(True)
            self.save_button.setEnabled(True)
            self.save_copy_button.setEnabled(path is not None)
            self.status.setText(f"{png.name}  ·  {image.width()} × {image.height()}")
            self.status.setToolTip(str(png))
            self.notes.load(path or png)
            self.show_save_status()
        finally:
            self._loading = False
        if session and png != session.png:
            self.session_changed()  # The new PNG path stays in memory until Save.

    def open_session(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Открыть сессию", "", FILE_FILTER)
        if not filename:
            return
        # Detach the player image before loading anything, including during
        # a missing-map dialog. Only the explicit show button can reconnect it.
        self.blackout.setChecked(True)
        path = Path(filename).absolute()
        # The user may be reopening the same file before the save timer fires.
        if not self.flush_autosave():
            return
        try:
            session = Session.read(path)
            png = session.png
            image = self.read_png(png)
            while image.isNull() or image.size() != session.size:
                reason = "Карта недоступна" if image.isNull() else "Размер не совпадает"
                w, h = session.size.toTuple()
                prompt = f"{reason}. Выберите PNG {w} × {h} для {session.png.name}"
                other, _ = QFileDialog.getOpenFileName(
                    self, prompt, str(path.parent), "PNG (*.png *.PNG)")
                if not other:
                    return
                png = Path(other).absolute()
                image = self.read_png(png)
            self.install_map(png, image, path, session)
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, MemoryError):
            self.status.setText("Не удалось открыть сессию. Проверьте файл и доступ к нему.")

    def show_save_status(self, message=None, *, error=False):
        # A brush stroke or pan can emit many changes with the same status.
        notice = (self.session_path, message, error)
        if message is not None and self._save_notice == notice:
            return
        self._save_notice = notice
        if message is None:
            if self.save_mode == "auto":
                message = "Для автосохранения нажмите «Сохранить»"
            else:
                message = "Сессия открыта" if self.session_path else "Сессия ещё не сохранена"
        name = self.session_path.name if self.session_path else ""
        short = self.session_status.fontMetrics().elidedText(name, Qt.ElideMiddle, 170)
        self.session_status.setText(f"{message}  ·  {short}" if name else message)
        self.session_status.setToolTip(str(self.session_path) if name else message)
        self.session_status.setStyleSheet(f"color: {self.colors['danger']}" if error else "")

    def session_changed(self):
        if self._loading or self._following_comment or not self.session_path:
            return
        self.show_save_status("Есть несохранённые изменения")
        if self.save_mode == "auto" and self._manually_saved:
            self._auto_pending = True
            self._autosave.start()

    def cancel_autosave(self):
        self._autosave.stop()
        self._auto_pending = False

    def flush_autosave(self):
        if not self._auto_pending:
            return True
        self._autosave.stop()
        # A failed write stays pending for the next edit, manual save or close.
        return self.write_session(self.session_path, automatic=True)

    def write_session(self, path, *, copy=False, automatic=False):
        try:
            if self._packed_mask is None:
                self._packed_mask = pack_mask(self.view.frame)
            Session.capture(self.map_path, self.view, self.preview, self._packed_mask).save(path)
        except (OSError, ValueError, MemoryError) as exc:
            if automatic:
                message = "Не удалось сохранить автоматически. Проверьте доступ к файлу."
            else:
                message = "Не удалось сохранить копию" if copy else "Не удалось сохранить сессию"
            self.show_save_status(message, error=True)
            self.session_status.setToolTip(f"{path}\n{exc}")
            return False
        if copy:
            self.show_save_status("Копия сохранена отдельно")
            self.session_status.setToolTip(str(path))
        else:
            if self.session_path is None:
                self.notes.first_save(path)
            self.session_path = path
            self.cancel_autosave()
            if not automatic:
                self._manually_saved = True
                self.update_save_tooltip()
            self.save_copy_button.setEnabled(True)
            self.show_save_status("Сохранено автоматически" if automatic else "Сохранено")
        return True

    def save_path(self, title, suggested, *, original=None):
        name, _ = QFileDialog.getSaveFileName(self, title, str(suggested), FILE_FILTER)
        if not name:
            return None
        path = Path(name).absolute()
        add_suffix = path.suffix.lower() != ".fow"
        if add_suffix:
            path = Path(str(path) + ".fow")
        if original is not None:
            try:
                same = path.resolve() == original.resolve() or (
                    path.exists() and original.exists() and path.samefile(original))
            except (OSError, RuntimeError):
                self.show_save_status("Не удалось проверить путь копии", error=True)
                return None
            if same:
                self.show_save_status("Выберите другое имя для копии", error=True)
                return None
        if add_suffix and path.exists() and QMessageBox.question(
                self, title, f"Заменить файл «{path.name}»?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return None
        return path

    def save_session(self):
        if not self.map_path:
            return
        path = self.session_path or self.save_path("Сохранить сессию", self.map_path.with_suffix(".fow"))
        if path:
            self.write_session(path)

    def save_copy(self):
        if not self.session_path:
            return
        source = self.session_path
        path = self.save_path("Сохранить копию", source.with_name(source.stem + " — копия.fow"),
                              original=source)
        if path:
            self.write_session(path, copy=True)

    def closeEvent(self, event):
        if not self.notes.flush() and QMessageBox.question(
                self, "Комментарии не сохранены", "Не удалось записать комментарии. "
                "Закрыть программу без последних правок текста?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            event.ignore()
            return
        if not self.flush_autosave():
            self.show_save_status("Не удалось сохранить. Для выхода без записи выберите ручной режим.", error=True)
            event.ignore()
            return
        # Leaving full screen while closing can produce a final resize.
        self._manually_saved = False
        if self.settings_dialog is not None:
            self.settings_dialog.close()
        if self.welcome_dialog is not None:
            self.welcome_dialog.close()
        if self.help_dialog is not None:
            self.help_dialog.close()
        self.players.close()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("FogOfWar-seal.ico"))))
    host = Host()
    host.show()
    sys.exit(app.exec())
