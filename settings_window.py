"""The Settings window: General, Appearance, Text, Updates and About. Every change applies at once."""

from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton, QCheckBox,
    QListWidget, QListWidgetItem, QStackedWidget, QApplication, QColorDialog
)
from PySide6.QtGui import QFont, QDesktopServices, QIcon, QPixmap
from PySide6.QtCore import Qt, QLocale, QSize, QTime, QUrl
import paths
import recordings
import startup
import themes
from app_style import Combo, installed_fonts
from settings import DEFAULT_READER, READERS, READING_SIZES, RECORDED, WINDOWS_VOICE
from version import VERSION, REPO
from colors import get_colors, set_color, reset_colors, rgba
from bible_loader import get_available_translations, get_translation_name
from menu_strings import get_available_languages, get_translated_language_name

FEEDBACK_URL = f"https://github.com/{REPO}/discussions"
# Where a reader can suggest a better wording for a machine-translated menu
TRANSLATION_ISSUE_URL = f"https://github.com/{REPO}/issues/new?title=Menu%20translation%20({{lang}})"
PAGES = (("general", "General"), ("appearance", "Appearance"), ("text", "Text"), ("updates", "Updates"), ("about", "About"))
MODES = (("hourly", "Every hour"), ("random", "Every 15 minutes"), ("daily", "Every day"))
SPEEDS = (("slow", "Slow"), ("normal", "Normal"), ("fast", "Fast"), ("faster", "Very Fast"))
CARD_SIZES = (("small", "Small"), ("normal", "Normal"), ("large", "Large"), ("extra", "Extra Large"))
VERSES = (("all", "The whole Bible"), ("known", "Well-known passages"))
COLORS = (("text", "Verse Text"), ("backdrop", "Background"), ("separator", "Separator Line"))


THUMBNAIL = QSize(112, 96)  # a theme in the gallery, shaped like the card


def _label(text):
    """A label on the side the window starts from: Qt puts English text on the left even in a
    right-to-left window, away from the rest of its row."""
    label = QLabel(text)
    if QApplication.layoutDirection() == Qt.RightToLeft:
        label.setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
    return label


def _heading(text, size=13):
    label = _label(text)
    font = QFont("Segoe UI", size)
    font.setWeight(QFont.DemiBold)
    label.setFont(font)
    return label


class SettingsWindow(QDialog):
    def __init__(self, controller):
        super().__init__()
        self._controller = controller
        self._tr = tr = controller.tr
        self.setWindowTitle(f"Bible Widget - {tr('Settings')}")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setFont(QFont("Segoe UI", 10))

        self.nav = QListWidget()
        self.nav.setSpacing(2)
        self.pages = QStackedWidget()
        for name, label in PAGES:
            self.nav.addItem(tr(label))
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(8, 0, 0, 0)
            layout.setSpacing(10)
            layout.addWidget(_heading(tr(label)))
            getattr(self, f"_build_{name}")(layout)
            layout.addStretch(1)
            self.pages.addWidget(page)
        self.nav.setFixedWidth(max(130, self.nav.sizeHintForColumn(0) + 24))
        self.nav.currentRowChanged.connect(self._on_page)

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self.nav)
        body.addWidget(self.pages, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self._button(tr("Close"), self.close))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(12)
        layout.addLayout(body, 1)
        layout.addLayout(buttons)
        self.resize(self.sizeHint().expandedTo(self.minimumSizeHint()).width(),
                    max(420, self.sizeHint().height()))

    def _button(self, label, slot):
        button = QPushButton(label)
        button.setAutoDefault(False)  # Enter in a list never presses a button
        button.clicked.connect(lambda: slot())
        return button

    def show_page(self, name):
        self.nav.setCurrentRow([n for n, _ in PAGES].index(name))

    def page(self):
        return PAGES[max(0, self.pages.currentIndex())][0]

    def _on_page(self, row):
        self.pages.setCurrentIndex(row)
        if PAGES[row][0] == "appearance":
            self._show_themes()
        if PAGES[row][0] == "text":
            self._show_recordings()
        if PAGES[row][0] == "about":
            self.stats.setText(self._controller.stats_text())

    # ----- General -----

    @staticmethod
    def _combo(items, current, slot):
        """A list to choose from: [(value, label)]. slot(value) runs only when the user picks one."""
        combo = Combo()
        for value, label in items:
            combo.addItem(label, value)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.setMaxVisibleItems(20)
        combo.setSizeAdjustPolicy(Combo.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(30)
        combo.activated.connect(lambda i: slot(combo.itemData(i)))
        return combo

    def _build_general(self, layout):
        c, tr = self._controller, self._tr
        form = QFormLayout()
        form.setVerticalSpacing(10)
        bibles = [("", tr("All (Random)"))] + [
            (abbr, f"{name} ({get_translated_language_name(lang, c.menu_lang)})")
            for abbr, name, lang in get_available_translations()]
        self.translation = self._combo(bibles, c.translation or "", lambda abbr: c.set_translation(abbr or None))
        form.addRow(tr("Translation"), self.translation)
        self.mode = self._combo([(m, tr(label)) for m, label in MODES], c.settings.mode, c.set_mode)
        form.addRow(tr("New verse"), self.mode)
        self.verses = self._combo([(v, tr(label)) for v, label in VERSES], c.settings.verses, c.set_verses)
        form.addRow(tr("Verses from"), self.verses)
        times = [f"{hour:02}:{minute:02}" for hour in range(24) for minute in (0, 30)]
        if c.settings.reminder and c.settings.reminder not in times:  # one written into the file by hand
            times = sorted(times + [c.settings.reminder])
        clock = QLocale.system()
        self.reminder = self._combo([("", tr("Off"))] + [
            (at, clock.toString(QTime.fromString(at, "HH:mm"), QLocale.ShortFormat)) for at in times],
            c.settings.reminder, c.set_reminder)
        form.addRow(tr("Daily reminder"), self.reminder)
        languages = [(code, f"{name} ({code})") for code, name in get_available_languages()]
        self.language = self._combo(languages, c.menu_lang, c.set_language)
        form.addRow(tr("Menu Language"), self.language)
        self.fix_wording = None
        if c.menu_lang != "en":
            # Menus other than English are machine translations (apart from the parts taken from
            # human sources): say so, in English, with a way to suggest a better wording
            url = TRANSLATION_ISSUE_URL.format(lang=c.menu_lang)
            self.fix_wording = _label(f'<a href="{url}">Machine-translated menu: suggest a fix...</a>')
            self.fix_wording.setOpenExternalLinks(True)
            form.addRow("", self.fix_wording)
        if paths.FROZEN:
            self.startup = QCheckBox(tr("Run on Startup"))
            self.startup.toggled.connect(lambda on: self._set_startup("silent" if on else None))
            form.addRow("", self.startup)
        else:
            modes = (("", "Off"), ("silent", "Silent (no terminal)"), ("console", "With console"))
            self.startup = self._combo([(m, tr(label)) for m, label in modes], "",
                                       lambda mode: self._set_startup(mode or None))
            form.addRow(tr("Run on Startup"), self.startup)
        self._show_startup()
        self.snap = QCheckBox(tr("Snap to Corners"))
        self.snap.setChecked(c.settings.snap)
        self.snap.toggled.connect(c.card.set_snap)
        form.addRow("", self.snap)
        layout.addLayout(form)

    def _set_startup(self, mode):
        startup.set_mode(mode)
        self._show_startup()  # what it is now, also if the launcher could not be written

    def _show_startup(self):
        mode = startup.current_mode()
        self.startup.blockSignals(True)
        if isinstance(self.startup, QCheckBox):
            self.startup.setChecked(mode is not None)
        else:
            self.startup.setCurrentIndex(self.startup.findData(mode or ""))
        self.startup.blockSignals(False)

    # ----- Appearance -----

    def _build_appearance(self, layout):
        c, tr = self._controller, self._tr
        self.themes = QListWidget()
        self.themes.setAccessibleName(tr("Theme"))
        self.themes.setViewMode(QListWidget.IconMode)
        self.themes.setMovement(QListWidget.Static)
        self.themes.setWordWrap(True)
        self.themes.setSpacing(4)
        self.themes.setIconSize(THUMBNAIL)
        metrics = self.themes.fontMetrics()
        longest = max(metrics.horizontalAdvance(tr(label)) for _, label in themes.THEMES)
        lines = 1 if longest <= THUMBNAIL.width() else 2
        cell = THUMBNAIL + QSize(12, lines * metrics.height() + 14)
        for name, label in themes.THEMES:
            item = QListWidgetItem(tr(label))
            item.setData(Qt.UserRole, name)
            item.setSizeHint(cell)
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            self.themes.addItem(item)
            if name == c.settings.theme:
                self.themes.setCurrentItem(item)
        # Four in a row, two rows, nothing to scroll
        self.themes.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.themes.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.themes.setFixedSize(4 * (cell.width() + 8) + 12, 2 * (cell.height() + 8) + 8)
        self.themes.currentItemChanged.connect(lambda item, _: item and self._pick_theme(item.data(Qt.UserRole)))
        layout.addWidget(self.themes)

        # Below the gallery: the picture's options on a painted theme, your own colours on Plain
        self.picture_options = QWidget()
        form = QFormLayout(self.picture_options)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(10)
        self.theme_changes = self._combo([(v, tr(label)) for v, label in themes.CHANGES],
                                         c.settings.theme_changes, self._set_theme_changes)
        form.addRow(tr("New picture"), self.theme_changes)
        row = QHBoxLayout()
        row.addWidget(self._button(tr("Change Picture"), self._change_picture))
        row.addStretch(1)
        form.addRow("", row)
        layout.addWidget(self.picture_options)
        self.color_options = QWidget()
        layout.addWidget(self.color_options)
        self._build_colors(self.color_options)
        self._show_theme_options()

    # ----- Text -----

    def _build_text(self, layout):
        c, tr = self._controller, self._tr
        # How large the text is, and its font: on the widget (and the prayers), and in the Bible window
        fonts = [("", tr("Usual font"))] + [(name, name) for name in installed_fonts()]
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.card_size = self._combo([(v, tr(label)) for v, label in CARD_SIZES], c.settings.card_size,
                                     lambda size: c.set_card(size=size))
        form.addRow(tr("Widget size"), self.card_size)
        self.card_font = self._combo(fonts, c.settings.card_font, lambda font: c.set_card(font=font))
        form.addRow(tr("Widget font"), self.card_font)
        self.reading_size = self._combo([(n, f"{n} pt") for n in READING_SIZES], c.settings.reading_size,
                                        lambda size: c.set_reading(size=size))
        form.addRow(tr("Bible text size"), self.reading_size)
        self.reading_font = self._combo(fonts, c.settings.reading_font, lambda font: c.set_reading(font=font))
        form.addRow(tr("Bible font"), self.reading_font)
        self.listen_speed = self._combo([(v, tr(label)) for v, label in SPEEDS], c.settings.listen_speed, c.set_listen_speed)
        form.addRow(tr("Listening speed"), self.listen_speed)
        self.listen_reader = self._combo([*READERS.items(), (WINDOWS_VOICE, tr("Windows' voice"))],
                                         c.settings.listen_reader or DEFAULT_READER, c.set_listen_reader)
        form.addRow(tr("Read aloud by"), self.listen_reader)
        others = [f"{get_translation_name(bible)}{' (Genesis - Malachi)' if bible == 'en_bbe' else ''}: {', '.join(who.values())}"
                  for bible, who in RECORDED.items()]
        note = _label("\n".join(others) + "\n\n" + tr(
            "Each chapter is downloaded from openbible.com or archive.org when you first listen to it, and kept on this PC. "
            "Windows' voice reads the other Bibles."))
        note.setWordWrap(True)
        form.addRow("", note)
        self.recordings_size = QLabel()
        self.delete_recordings = self._button(tr("Delete Recordings"), self._delete_recordings)
        row = QHBoxLayout()
        row.addWidget(self.delete_recordings)
        row.addWidget(self.recordings_size)
        row.addStretch(1)
        form.addRow("", row)
        for combo in (self.card_font, self.reading_font):
            for i in range(1, combo.count()):
                combo.setItemData(i, QFont(combo.itemData(i), 10), Qt.FontRole)
        layout.addLayout(form)

    def reader_changed(self):
        """Who reads aloud was chosen in the Bible window."""
        self.listen_reader.setCurrentIndex(self.listen_reader.findData(self._controller.settings.listen_reader))

    def _show_recordings(self):
        size = recordings.size_kept()
        self.recordings_size.setText(self.locale().formattedDataSize(size, 0, QLocale.DataSizeTraditionalFormat) if size else "")
        self.delete_recordings.setEnabled(size > 0)

    def _delete_recordings(self):
        self._controller.delete_recordings()
        self._show_recordings()

    def reading_changed(self):
        """The text size was changed in the Bible window."""
        self.reading_size.setCurrentIndex(self.reading_size.findData(self._controller.settings.reading_size))

    def _pick_theme(self, name):
        self._controller.settings.theme = name
        self._theme_changed()
        self._show_theme_options()

    def _set_theme_changes(self, value):
        self._controller.settings.theme_changes = value
        self._theme_changed()
        self._show_themes()

    def _change_picture(self):
        self._controller.settings.theme_picture = (self._controller.settings.theme_picture + 1) % 10 ** 9
        self._theme_changed()
        self._show_themes()

    def _theme_changed(self):
        self._controller.settings.save()
        self._controller.apply_colors()

    def _show_theme_options(self):
        painted = themes.is_painted(self._controller.settings)
        self.picture_options.setVisible(painted)
        self.color_options.setVisible(not painted)

    def verse_changed(self):
        """The gallery shows this verse's pictures, when each verse has its own."""
        if self.isVisible() and self.page() == "appearance":
            self._show_themes()

    def _show_themes(self):
        """Every theme as it would look on the card now: the same picture, only smaller."""
        c = self._controller
        for i in range(self.themes.count()):
            item = self.themes.item(i)
            image = themes.thumbnail(item.data(Qt.UserRole), c.settings, c.current()[0], THUMBNAIL,
                                     self.devicePixelRatioF())
            icon = QIcon()
            for mode in (QIcon.Normal, QIcon.Selected):  # not tinted when selected
                icon.addPixmap(QPixmap.fromImage(image), mode)
            item.setIcon(icon)

    def _build_colors(self, widget):
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.swatches = {}
        for key, label in COLORS:
            swatch = QPushButton()
            swatch.setAutoDefault(False)
            swatch.setFixedSize(56, 26)
            swatch.setCursor(Qt.PointingHandCursor)
            swatch.setAccessibleName(self._tr(label))
            swatch.clicked.connect(lambda _, k=key, n=label: self._pick_color(k, self._tr(n)))
            self.swatches[key] = swatch
            form.addRow(self._tr(label), swatch)
        layout.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(self._button(self._tr("Reset to Defaults"), self._reset_colors))
        row.addStretch(1)
        layout.addLayout(row)
        self._show_colors()

    def _show_colors(self):
        colors = get_colors()
        for key, swatch in self.swatches.items():
            swatch.setStyleSheet(f"background-color: {rgba(colors[key])}; border: 1px solid #888; border-radius: 3px;")
            swatch.setToolTip(f"{colors[key].name()}  ({round(colors[key].alphaF() * 100)}%)")

    def _pick_color(self, key, label):
        chosen = QColorDialog.getColor(get_colors()[key], self, label, QColorDialog.ShowAlphaChannel)
        if chosen.isValid():
            set_color(key, chosen)
            self._colors_changed()

    def _reset_colors(self):
        reset_colors([key for key, _ in COLORS])
        self._colors_changed()

    def _colors_changed(self):
        self._show_colors()
        self._show_themes()  # Plain shows your colours
        self._controller.apply_colors()

    # ----- Updates -----

    def _build_updates(self, layout):
        c, tr = self._controller, self._tr
        layout.addWidget(QLabel(tr("You have version {version}.").format(version=VERSION)))
        self.auto_update = QCheckBox(tr("Check for updates automatically"))
        self.auto_update.setChecked(c.settings.auto_update)
        self.auto_update.toggled.connect(c.set_auto_update)
        layout.addWidget(self.auto_update)
        row = QHBoxLayout()
        row.addWidget(self._button(tr("Check for Updates"), lambda: c.check_for_updates(manual=True)))
        row.addStretch(1)
        layout.addLayout(row)
        self.update_status = QLabel()
        self.update_status.setWordWrap(True)
        layout.addWidget(self.update_status)

    def set_update_status(self, text):
        self.update_status.setText(text)

    # ----- About -----

    def _build_about(self, layout):
        tr = self._tr
        top = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(QApplication.windowIcon().pixmap(48, 48))
        top.addWidget(icon)
        title = QVBoxLayout()
        title.addWidget(_heading("Bible Widget", 15))
        title.addWidget(QLabel(tr("Version {version}").format(version=VERSION)))
        top.addLayout(title, 1)
        layout.addLayout(top)
        link = _label(f'<a href="https://github.com/{REPO}">github.com/{REPO}</a> &nbsp;·&nbsp; Crisp Tech')
        link.setOpenExternalLinks(True)
        layout.addWidget(link)
        credit = _label(f'{tr("Related")}: <a href="https://www.openbible.info/labs/cross-references/">'
                        'OpenBible.info</a> (CC BY)')
        credit.setOpenExternalLinks(True)
        layout.addWidget(credit)
        row = QHBoxLayout()
        row.addWidget(self._button(tr("Send Feedback"), lambda: QDesktopServices.openUrl(QUrl(FEEDBACK_URL))))
        row.addWidget(self._button(tr("Open Settings Folder"),
                                   lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(paths.DATA_DIR))))
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(QLabel(tr("Stats")))
        self.stats = QLabel()
        self.stats.setFont(QFont("Consolas", 9))
        self.stats.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.stats)
