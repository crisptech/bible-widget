"""The app behind the card: the tray icon and its menu, when verses change, favorites and history,
updates, and every window. The card itself is verse_card."""

import sys
import time
import threading
import datetime
import logging
from PySide6.QtWidgets import QApplication, QSystemTrayIcon
from PySide6.QtGui import QAction, QGuiApplication, QDesktopServices
from PySide6.QtCore import Qt, QEvent, QLocale, QObject, QPoint, QRect, QSize, QTime, QTimer, Signal, QUrl
import app_style
import own_picture
import paths
import settings
import startup
import themes
import crash_log
import updater
import well_known
from paths import data_path, folder_writable
from settings import PICTURE, TOPIC
from version import VERSION
from notes import Notes
from learn import Learning, blanked_html
from plans import Progress, days, label
from verses import Favorites, VerseList
from verse_card import VerseCard
from popup import Popup
from tray_icon import make_tray_icon, taskbar_is_light
from bible_loader import (
    any_translation, get_random_passage, get_verse_of_the_day, get_available_translations,
    get_translation_info, get_short_name, get_translation_name, REPLACED
)
from prayer_window import PrayerWindow
from menu_strings import get_string, get_available_languages, install_qt_translator

MODE_INTERVALS = {"hourly": 3600000, "random": 900000}  # daily is scheduled for midnight
TITLE_BAR = 40  # at most, in Qt's units: a window's own size is without it
HISTORY_SIZE = 100
REMINDER_LENGTH = 180  # characters of the verse in a reminder: Windows cuts off much more
RTL_MENU_LANGUAGES = ("ar", "fa", "he")  # menus and windows read from right to left
PRAYERS = (("lords-prayer", "The Lord's Prayer"), ("jonahs-prayer", "Jonah's Prayer"),
           ("magnificat", "Mary's Magnificat"), ("jobs-prayer", "Job's Prayer"),
           ("acts-prayer", "Acts 4:24-26"), ("solomons-prayer", "Solomon's Prayer"))
READ_ONLY_CHECK_DELAY_MS = 5000  # after the tray icon is up, before the first update check

log = logging.getLogger("bible_widget")


class AppController(QObject):
    _image_saved = Signal(object, bool)  # (saved path or None, image is on the clipboard)

    def __init__(self):
        super().__init__()
        self._image_saved.connect(self._on_image_saved)
        self._save_threads = []
        # Quitting (Exit, an update, Windows shutting down) first lets image files finish
        QApplication.instance().aboutToQuit.connect(self._finish_saves)
        self._verbose = "--verbose" in sys.argv
        self._start_time = datetime.datetime.now()
        self._quote_count = 0
        self.settings = settings.current()
        self.translation = self._usable_translation(self.settings.translation)  # None: a different one each time
        self.menu_lang = self.settings.language if self.settings.language in dict(get_available_languages()) else "en"
        self.shown_translation = ""
        self._error_shown = False  # the "No verses found" card is showing
        self._toast_action = None  # what clicking the current tray notification does
        self.favorites = Favorites(data_path("favorites.json"), on_failed=self._favorites_not_saved)
        self.notes = Notes(data_path("notes.json"), on_failed=self._favorites_not_saved)
        self.plans = Progress(data_path("plan.json"), on_failed=self._favorites_not_saved)
        self.learning = Learning(data_path("learn.json"), on_failed=self._favorites_not_saved)
        self._learning_shown = None  # the entry of the verse on the widget, if it is there to be learned
        self.history = VerseList(data_path("history.json"), cap=HISTORY_SIZE)
        self._history_pos = 0  # 0 = the newest history entry; Back steps to older ones
        self._prayer_windows = []
        self._verses_window = None
        self._settings_window = None
        self._update_window = None
        self._context_menu = None
        self._popup = None
        self.available_update = None
        self._manual_check = False

        self.card = VerseCard(self.settings)
        self.card.menu_requested.connect(self._open_context_menu)
        self.card.double_clicked.connect(self._on_double_click)
        self.card.screens_changed.connect(self._refit_prayers)
        self.card.system_changed.connect(self._refresh_tray_icon)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timer)
        # The timer may not count time the PC spends asleep, so also compare the clock:
        # after waking past midnight (Daily) or the hour, the new verse comes straight away
        self._due = None
        self._wake_check = QTimer(self)
        self._wake_check.timeout.connect(self._check_overdue)
        self._wake_check.start(30000)

        self._setup_tray()
        startup.repair()
        QTimer.singleShot(READ_ONLY_CHECK_DELAY_MS, self._warn_if_read_only)

        try:
            self._show_next()
        except Exception:
            # Never fail to start over one bad verse; the refresh timer tries again
            log.exception("Could not show the first verse")
            self.card.show_passage("", self.tr("No verses found"))
        self.card.place()  # the first verse may have made the card taller or wider
        self._schedule_next()

        self.updater = updater.UpdateChecker(self.settings, self)
        self.updater.found.connect(self._on_update_found)
        self.updater.up_to_date.connect(lambda: self._on_update_result(True))
        self.updater.failed.connect(lambda _: self._on_update_result(False))
        self._update_timer = QTimer(self)
        self._update_timer.timeout.connect(self.check_for_updates)
        self._update_timer.start(updater.CHECK_INTERVAL_MS)
        QTimer.singleShot(updater.FIRST_CHECK_DELAY_MS, self.check_for_updates)

    def show(self):
        self.card.show()

    def tr(self, key):
        return get_string(key, self.menu_lang)

    # ----- The tray icon and the menus -----

    def _menu_text(self, key):
        return self.tr(key).replace("&", "&&")  # "&" would become a shortcut marker

    def _build_menu(self):
        # Arabic, Persian and Hebrew menus and windows run right to left (checkmarks and submenu
        # arrows on the other side), like Windows itself in those languages
        QApplication.setLayoutDirection(Qt.RightToLeft if self.menu_lang in RTL_MENU_LANGUAGES
                                        else Qt.LeftToRight)
        install_qt_translator(self.menu_lang)  # Qt's own (human-made) translations of OK, Cancel...
        menu = app_style.Menu()

        def add(label, slot):
            action = QAction(label, menu)
            action.triggered.connect(lambda: slot())  # without Qt's "checked" flag
            menu.addAction(action)

        s = self._menu_text
        if self.available_update is not None:
            add(s("Update to {version}...").format(version=self.available_update["version"]), self.open_update_window)
            menu.addSeparator()
        add(s("Next Verse"), lambda: self.show_new_verse(manual=True))
        add(s("Copy Verse"), self.copy_verse)
        add(s("Bible") + "...", lambda: self.open_verses("read"))
        add(s("Reading Plan") + "...", lambda: self.open_verses("plan"))
        add(s("Learn by Heart") + "...", lambda: self.open_verses("learn"))
        prayers_menu = menu.addMenu(s("Prayers"))
        for prayer_id, name in PRAYERS:
            action = QAction(s(name), prayers_menu)
            action.triggered.connect(lambda _, p=prayer_id: self.open_prayer(p))
            prayers_menu.addAction(action)
        menu.addSeparator()
        add(s("Show Widget"), self.card.bring_back)
        add(s("Settings") + "...", self.open_settings)
        add(s("Check for Updates"), lambda: self.check_for_updates(manual=True))
        menu.addSeparator()
        add(s("Exit"), self.exit_app)
        return menu

    def _setup_tray(self):
        self._tray_icon = QSystemTrayIcon(self)
        self._tray_light = taskbar_is_light()
        self._tray_icon.setIcon(make_tray_icon(self._tray_light))
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _: self._refresh_tray_icon())
        self._tray_icon.setToolTip(f"Bible Widget {VERSION}")
        self._tray_icon.activated.connect(self._on_tray_activated)
        self._tray_icon.messageClicked.connect(self._on_toast_clicked)
        self._menu = self._build_menu()
        self._tray_icon.setContextMenu(self._menu)
        self._tray_icon.show()

    def _refresh_tray_icon(self):
        """Redraw the tray icon if the taskbar turned light or dark. Windows can switch the taskbar
        alone (Personalization, Colors, Custom), which Qt's colour scheme does not follow."""
        light = taskbar_is_light()
        if light != self._tray_light:
            self._tray_light = light
            self._tray_icon.setIcon(make_tray_icon(light))

    def _rebuild_menu(self):
        if self._menu is not None and self._menu.isVisible():
            # Not under the user's pointer: rebuild once the open menu closes
            if not self._menu.property("rebuild_pending"):
                self._menu.setProperty("rebuild_pending", True)
                self._menu.aboutToHide.connect(lambda: QTimer.singleShot(0, self._rebuild_menu))
            return
        old = self._menu
        self._menu = self._build_menu()
        self._tray_icon.setContextMenu(self._menu)
        if old is not None:
            old.deleteLater()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.card.bring_back()

    def _open_context_menu(self, pos):
        """Right-click on the card: quick actions for the verse it shows."""
        s = self._menu_text
        menu = app_style.Menu(self.card)
        back = menu.addAction(s("Back"))
        back.setEnabled(self._can_go_back())
        back.triggered.connect(lambda: self._go_back())
        menu.addAction(s("Next Verse")).triggered.connect(lambda: self.show_new_verse(manual=True))
        menu.addSeparator()
        current = self.current()
        favorite = self.favorite_label(current)
        verse_actions = [
            menu.addAction(s(favorite)),
            menu.addAction(s("Learn This Verse")),
            menu.addAction(s("Copy Verse")),
            menu.addAction(s("Save as Image")),
        ]
        # They all act on the verse the menu was opened on, even if the verse changes meanwhile
        verse_actions[0].triggered.connect(lambda: self.toggle_favorite(current))
        verse_actions[1].triggered.connect(lambda: self.learn(current))
        verse_actions[2].triggered.connect(lambda: self.copy_verse(current))
        verse_actions[3].triggered.connect(lambda: self.save_image(*current))
        for action in verse_actions:
            action.setEnabled(self.has_passage())  # nothing to keep while an error is showing
        menu.addSeparator()
        read = menu.addAction(s("Read Chapter"))
        read.setEnabled(self.has_passage())
        read.triggered.connect(lambda: self.open_verses("read", current))
        listen = menu.addAction(s("Listen"))
        listen.setEnabled(self.has_passage())
        listen.triggered.connect(lambda: self.listen(current))
        menu.addAction(s("Find a Verse...")).triggered.connect(lambda: self.open_verses("find"))
        menu.addAction(s("Favorites & History...")).triggered.connect(lambda: self.open_verses("favorites"))
        menu.addSeparator()
        menu.addAction(s("Settings") + "...").triggered.connect(lambda: self.open_settings())
        if self._context_menu is not None:
            self._context_menu.deleteLater()
        self._context_menu = menu
        menu.popup(pos)

    # ----- Settings -----

    @staticmethod
    def _usable_translation(saved):
        """The Bible to use for a saved choice: one taken out in 2.1.0 becomes its replacement."""
        available = {a for a, _, _ in get_available_translations()}
        if saved not in available:
            saved = REPLACED.get(saved, saved)
        return saved if saved in available else None

    def set_translation(self, abbr):
        self.translation = abbr
        self.settings.translation = abbr or settings.RANDOM
        self.settings.save()
        self.show_new_verse()

    def set_mode(self, mode):
        self.settings.mode = mode
        self.settings.save()
        self.show_new_verse()
        self._schedule_next()

    def set_verses(self, which):
        self.settings.verses = which
        self.settings.save()
        self.show_new_verse()

    def set_show_learning(self, enabled):
        self.settings.show_learning = bool(enabled)
        self.settings.save()
        if not enabled and self._learning_shown is not None:
            self.show_new_verse()

    def set_reminder(self, at):
        """`at`: "08:30", or "" for none. It starts tomorrow if that time has passed today."""
        now = datetime.datetime.now()
        self.settings.reminder = at
        self.settings.reminded = now.date().isoformat() if at and now.strftime("%H:%M") >= at else ""
        self.settings.save()

    def set_auto_update(self, enabled):
        self.settings.auto_update = bool(enabled)
        self.settings.save()

    def apply_colors(self):
        self.card.apply_colors()
        for window in self._prayer_windows:
            window._apply_colors()

    def set_look(self, **values):
        """Settings for how the widget, the menus or the windows look, shown at once."""
        for name, value in values.items():
            setattr(self.settings, name, value)
        self.settings.save()
        if "window_look" in values:
            app_style.apply(QApplication.instance())
            if self._verses_window is not None:
                self._verses_window._recolor()
        if any(name.startswith(("window", "menu")) for name in values):
            self._rebuild_menu()
        else:
            self.apply_colors()

    def show_menu(self, pos):
        """The tray menu, to see how it looks."""
        self._menu.popup(pos)

    def set_card(self, size=None, font=None):
        """The size of the widget with its text, and its font; the prayers follow."""
        if size is not None:
            self.settings.card_size = size
        if font is not None:
            self.settings.card_font = font
        self.settings.save()
        self.card.apply_size_and_font()
        for window in self._prayer_windows:
            window.apply_size_and_font()

    def set_reading(self, size=None, font=None):
        """The text in the Bible window."""
        if size is not None:
            self.settings.reading_size = size
        if font is not None:
            self.settings.reading_font = font
        self.settings.save()
        if self._verses_window is not None:
            self._verses_window.reader.restyle()
            self._verses_window.learn.restyle()
        if self._settings_window is not None:
            self._settings_window.reading_changed()

    def set_listen_speed(self, speed):
        self.settings.listen_speed = speed
        self.settings.save()
        if self._verses_window is not None:
            self._verses_window.reader.set_listen_speed(speed)

    def set_listen_reader(self, reader):
        """Who reads aloud: one of READERS, or WINDOWS_VOICE. From the next time on."""
        self.settings.listen_reader = reader
        self.settings.save()
        if self._settings_window is not None:
            self._settings_window.reader_changed()

    def delete_recordings(self):
        """The downloaded chapters, also the one that is being read."""
        import recordings
        if self._verses_window is not None:
            self._verses_window.reader.stop_listening()
        recordings.delete_kept()

    def listen(self, passage):
        """Read aloud from this verse on, in the Bible window."""
        self.open_verses("read", passage)
        self._verses_window.reader.start_listening()

    def set_language(self, code):
        """Change the language of the menus and of every open window."""
        self.menu_lang = self.settings.language = code
        self.settings.save()
        self._rebuild_menu()
        if self._error_shown:  # the "No verses found" card, in the new language
            self.card.show_passage("", self.tr("No verses found"))
        if QApplication.activeModalWidget() is not None:
            return  # a message box or colour picker is open: leave the windows as they are
        if self._verses_window is not None:
            self._verses_window.close()
        old = self._settings_window
        if old is not None and old.isVisible():
            pos, page = old.pos(), old.page()
            old.close()
            self._settings_window = None
            self.open_settings(page)
            self._settings_window.move(pos)
        update = self._update_window
        if update is not None and update.isVisible() and not (update._downloading or update._installing):
            pos = update.pos()
            update.close()
            self._update_window = None
            self.open_update_window()
            if self._update_window is not None:
                self._update_window.move(pos)
        for window in list(self._prayer_windows):
            if window.isVisible():
                pos, prayer_id, abbr = window.pos(), window._prayer_id, window._translation_abbr
                window.close()
                self._forget_prayer(window)
                self.open_prayer(prayer_id, abbr, reuse=False).move(pos)

    # ----- Windows -----

    @staticmethod
    def _bring_to_front(window):
        """Show a window the user asked for, restoring it if it was minimized (Win+D
        minimizes open dialogs, and raise_() alone leaves a minimized window hidden)."""
        window.setWindowState(window.windowState() & ~Qt.WindowMinimized)
        window.show()
        window.raise_()
        window.activateWindow()

    def _forget(self, attr, window):
        """A window has gone: forget it, unless it was already replaced by a new one."""
        if getattr(self, attr, None) is window:
            setattr(self, attr, None)

    def _place(self, window, name, size=None):
        """Open a window where it was last closed, or on the screen the card is on; `size`: its first
        size, for one whose size is remembered too."""
        if size:
            window.resize(*size)
        x, y, width, height = self.settings.windows.get(name, (0, 0, 0, 0))
        if size and width and height:
            window.resize(width, height)
        spot = QRect(x, y, window.width(), window.height())
        screen = QGuiApplication.screenAt(spot.center()) if width else None
        room = (screen or self.card.home_screen()).availableGeometry()
        if size:
            window.resize(min(window.width(), room.width() - 2), min(window.height(), room.height() - TITLE_BAR))
        if screen is None:  # never moved, or its screen is gone
            x, y = (room.center() - window.rect().center()).toTuple()
        window.move(max(room.left(), min(x, room.right() + 1 - window.width())),
                    max(room.top(), min(y, room.bottom() + 1 - window.height() - TITLE_BAR)))
        window.installEventFilter(self)
        window.setProperty("place", name)

    def eventFilter(self, window, event):
        """Remember where a window is when it goes (by Esc too, which sends no Close); not when it is
        minimized, which is not the app's doing."""
        if event.type() == QEvent.Hide and not event.spontaneous() and window.property("place"):
            area = window.normalGeometry() if window.isMaximized() or window.isMinimized() else window.geometry()
            place = [window.x(), window.y(), area.width(), area.height()]
            if window.isMaximized() or window.isMinimized():
                place[:2] = [area.x(), area.y()]
            if self.settings.windows.get(window.property("place")) != place:
                self.settings.windows[window.property("place")] = place
                self.settings.save()
        return False

    def open_settings(self, page="general"):
        if self._settings_window is None:
            from settings_window import SettingsWindow
            window = SettingsWindow(self)
            window.setAttribute(Qt.WA_DeleteOnClose)
            window.destroyed.connect(lambda _=None, w=window: self._forget("_settings_window", w))
            self._place(window, "settings")
            self._settings_window = window
        self._settings_window.show_page(page)
        self._bring_to_front(self._settings_window)

    def open_verses(self, tab="find", passage=None):
        if self._verses_window is None:
            from verses_window import VersesWindow
            window = VersesWindow(self)
            window.setAttribute(Qt.WA_DeleteOnClose)
            window.destroyed.connect(lambda _=None, w=window: self._forget("_verses_window", w))
            self._place(window, "bible", (1060, 720))
            self._verses_window = window
        else:
            self._verses_window.refresh()
        self._bring_to_front(self._verses_window)
        self._verses_window.show_tab(tab, passage)

    def _refresh_verses_window(self):
        if self._verses_window is not None and self._verses_window.isVisible():
            self._verses_window.refresh()

    def open_prayer(self, prayer_id="lords-prayer", abbr=None, reuse=True):
        """Open a prayer window using the current (or last shown) translation. A prayer already
        open in that translation is brought to the front instead of opened twice."""
        abbr = abbr or self.translation or self.shown_translation or "en_kjv"
        for window in self._prayer_windows if reuse else ():
            if (window._prayer_id, window._translation_abbr, window._lang) == (prayer_id, abbr, self.menu_lang):
                self._bring_to_front(window)
                return window
        x, y, width, height = self.settings.windows.get("prayer", (0, 0, 0, 0))
        home = self.card.home_screen()
        # Where one was last closed, if that is on the screen the widget is on now
        at = QPoint(x, y) if width and home and home.geometry().contains(QRect(x, y, width, height).center()) else None
        window = PrayerWindow(abbr, prayer_id, self.menu_lang, screen=home, at=at)
        window.installEventFilter(self)
        window.setProperty("place", "prayer")
        window.setAttribute(Qt.WA_DeleteOnClose)
        self._prayer_windows.append(window)
        window.destroyed.connect(lambda _=None, w=window: self._forget_prayer(w))
        window.show()
        return window

    def _forget_prayer(self, window):
        if window in self._prayer_windows:
            self._prayer_windows.remove(window)

    def _refit_prayers(self):
        for window in self._prayer_windows:
            window.refit()

    def exit_app(self, reason="Exit was chosen"):
        window = self._update_window
        if window is not None and window._installing:
            # The update is being unpacked: quit once it is clear whether the installer took over
            window.quit_when_done = True
            return
        crash_log.end_run(reason, paths.DATA_DIR)  # also removes widget.pid
        self._tray_icon.hide()
        QApplication.quit()

    # ----- When verses change -----

    def _schedule_next(self):
        if self.settings.mode == "daily":
            now = datetime.datetime.now()
            midnight = datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time())
            ms = int((midnight - now).total_seconds() * 1000) + 1000
        else:
            ms = MODE_INTERVALS.get(self.settings.mode, MODE_INTERVALS["hourly"])
        self._timer.start(ms)
        self._due = time.time() + ms / 1000

    def _check_overdue(self):
        if self._due is not None and self._timer.isActive() and time.time() > self._due + 5:
            self._timer.stop()
            self._on_timer()
        self._check_reminder()

    def _check_reminder(self):
        """Once a day, at the time chosen or as soon after it as the PC is on."""
        now = datetime.datetime.now()
        if not self.settings.reminder or now.strftime("%H:%M") < self.settings.reminder \
                or self.settings.reminded == now.date().isoformat():
            return
        self.settings.reminded = now.date().isoformat()
        self.settings.save()
        self._remind()

    def _remind(self):
        """Today's chapters of the reading plan, or else the verse on the widget."""
        plan = self.plans.active()
        day, done = self.plans.today(plan) if plan else (0, True)
        if not done:
            names = ", ".join(label(chapter, self.reading_translation()) for chapter in days(plan)[day])
            self._notify(self.tr("Today's reading") + "\n" + names, lambda: self.open_verses("plan"))
        elif self.has_passage():
            current = self.current()
            text = current[1] if len(current[1]) <= REMINDER_LENGTH else current[1][:REMINDER_LENGTH].rsplit(" ", 1)[0] + "..."
            self._notify(f"{current[0]}\n{text}", lambda: self.open_verses("read", current))

    def _on_double_click(self):
        if self._learning_shown is not None:
            self.open_verses("learn", self.current())
        elif self.has_passage():
            self.open_verses("read", self.current())

    def _on_timer(self):
        try:
            self._show_next()
        finally:
            self._schedule_next()

    # ----- The verse on the card -----

    def _show_next(self):
        """When its time has come: a verse you are learning if one is due, or else a new verse. Never two of
        them in a row, so that with many the widget still has others, unless there is one verse a day."""
        entry = None
        if self.settings.show_learning and (self._learning_shown is None or self.settings.mode == "daily"):
            entry = self.learning.for_widget()
        if entry is None:
            return self.show_new_verse()
        self.learning.was_shown(entry)
        self._display(entry["ref"], entry["text"], entry["translation"], learning=entry)

    def show_new_verse(self, manual=False):
        # After a verse to learn, Next Verse gives the verse of the day, which has not been shown yet
        daily = self.settings.mode == "daily" and (not manual or self._learning_shown is not None)
        try:
            chosen = self._chosen_verse(daily)
            if chosen:
                ref, text, abbr = chosen
            elif daily:
                ref, text, abbr = get_verse_of_the_day(self.translation, with_translation=True, fits=self.card.fits)
            else:
                ref, text, abbr = get_random_passage(self.translation, with_translation=True, fits=self.card.fits)
        except Exception:
            self.card.redisplay()  # measuring left trial text on the labels
            raise
        self._display(ref, text, abbr)

    def _chosen_verse(self, daily):
        """One of the verses the widget is set to keep to; None: any verse, then."""
        which = self.settings.verses
        if which == "all":
            return None
        if which == "favorites":
            return well_known.pick_favorite(self.favorites.entries, daily)
        abbr = self.translation or any_translation(daily)
        topic = which[len(TOPIC):] if which.startswith(TOPIC) else which
        found = well_known.pick(abbr, self.card.fits, daily, topic) if abbr else None
        return (*found, abbr) if found else None

    def _display(self, ref, text, abbr, record=True, learning=None):
        """Show a passage. New passages go into history; Back replays history without recording.
        `learning`: its entry, if it is shown to be learned, with the blanks of its step."""
        self._learning_shown = learning
        self._error_shown = not abbr and ref == "Error"
        if self._error_shown:  # no Bible could be loaded: say so in the menu language
            log.warning("Nothing to show: %s", text)
            ref, text = "", self.tr("No verses found")
        self.shown_translation = abbr
        self.card.show_passage(ref, text, blanked_html(text, learning["step"], ref) if learning and learning["step"] else None)
        if self._settings_window is not None and self.settings.theme_changes == "verse":
            self._settings_window.verse_changed()
        self._quote_count += 1
        if record and abbr:
            self.history.add(ref, text, abbr, unique=False)
            self._history_pos = 0
            self._refresh_verses_window()
        if self._verbose:
            self._print_stats()

    def show_passage(self, ref, text, abbr):
        """Pin a passage picked in the Verses window. It stays until the next refresh."""
        self._display(ref, text, abbr)
        self.card.bring_back()

    def _can_go_back(self):
        return self._history_pos + 1 < len(self.history.entries)

    def _go_back(self):
        if not self._can_go_back():
            return
        self._history_pos += 1
        entry = self.history.entries[self._history_pos]
        self._display(entry["ref"], entry["text"], entry["translation"], record=False)

    def current(self):
        """(reference, text, translation) of the verse on show."""
        return (*(self.card.passage or ("", "")), self.shown_translation)

    def has_passage(self):
        """False while an error message is showing instead of a verse."""
        return bool(self.shown_translation and self.current()[1])

    def favorite_label(self, passage):
        """What toggle_favorite would do with this (reference, text, translation); None: no verse."""
        there = passage is not None and self.favorites.contains(passage[0], passage[2])
        return "Remove from Favorites" if there else "Add to Favorites"

    def toggle_favorite(self, passage=None, over=None):
        """Add a passage (the one on the widget by default), or remove it if it is there already, and
        say so in a pop-up over the window it was asked in."""
        ref, text, abbr = passage or self.current()
        if not abbr:
            return
        added = not self.favorites.contains(ref, abbr)
        saved = self.favorites.add(ref, text, abbr) if added else self.favorites.remove(ref, abbr)
        self._refresh_verses_window()
        if self._settings_window is not None:
            self._settings_window.favorites_changed()
        if saved:  # otherwise a notification has said that it could not be
            self._say_favorite(added, ref, over or self.card)

    def set_note(self, keys, color=None, note=None):
        """Give verses (as notes.verse_key names them) a highlight or a note; "" takes it away."""
        saved = self.notes.set(keys, color, note)
        self._refresh_verses_window()
        return saved

    def _say_favorite(self, added, ref, over):
        done = self.tr("Added to Favorites") if added else self.tr("Removed from Favorites")
        self.say(f"{done}\n{ref}", over)

    def say(self, message, over):
        if self._popup is None:
            self._popup = Popup()
        self._popup.say(message, over)

    # ----- Learning by heart -----

    def learn(self, passage):
        """Put a (reference, text, translation) on the list of verses to learn, and practise it."""
        if passage[2]:
            self.learning.start(*passage)
            self.open_verses("learn", passage)

    def answer_learning(self, entry, knew):
        shown = self._learning_shown
        self.learning.answer(entry, knew)
        self._refresh_verses_window()
        if shown is not None and self.learning.entry(shown["ref"], shown["translation"]) is entry:
            self.show_new_verse()  # it has had its turn on the widget

    def stop_learning(self, passage):
        self.learning.remove(passage[0], passage[2])
        shown = self._learning_shown
        if shown is not None and self.learning.entry(shown["ref"], shown["translation"]) is None:
            self._learning_shown = None
            self.card.show_passage(*self.card.passage)  # without its blanks
        self._refresh_verses_window()

    # ----- The reading plan -----

    def reading_translation(self):
        """The Bible for the reading plan: the one last chosen in the Read tab, or else the widget's. If
        that has another with every verse, one in the language of the menus."""
        own = (abbr for abbr, _, _ in get_available_translations() if abbr.startswith(self.menu_lang + "_"))
        for abbr in (self.settings.reading_bible, self.translation, "en_kjv" if self.menu_lang == "en" else next(own, None)):
            found = abbr and self._usable_translation(abbr)
            if found:
                return found
        return "en_kjv"

    def set_reading_bible(self, abbr):
        self.settings.reading_bible = abbr
        self.settings.save()

    def mark_read(self, chapters, read=True, over=None):
        """Tick chapters of the reading plan off, or take the tick away."""
        plan = self.plans.active()
        before = self.plans.reached(plan)
        self.plans.mark(plan, chapters, read)
        self.plan_changed()
        if self.plans.reached(plan) > before:
            self.say(self.tr("Today's reading is done."), over or self._verses_window or self.card)

    def plan_changed(self):
        self._refresh_verses_window()

    def clear_history(self):
        self.history.clear()
        self._history_pos = 0
        self._refresh_verses_window()

    def copy_verse(self, passage=None):
        """Copy a passage (the one on the widget by default) as its text, then the reference
        with the translation, e.g. "John 11:35 (KJV)"."""
        if passage is None:
            if not self.has_passage():
                return
            passage = self.current()
        ref, text, abbr = passage
        short = get_short_name(abbr)
        QApplication.clipboard().setText(f"{text}\n{ref} ({short})" if short else f"{text}\n{ref}")
        self._notify(self.tr("Verse copied"))

    def save_image(self, ref=None, text=None, abbr=None):
        """Save the passage as a card image in Pictures\\Bible Widget and copy it to the clipboard."""
        if ref is None:
            if not self.has_passage():
                return None
            ref, text, abbr = self.current()
        QApplication.setOverrideCursor(Qt.WaitCursor)  # making and writing the image takes a moment
        try:
            return self._draw_and_save(ref, text, abbr)
        finally:
            QApplication.restoreOverrideCursor()

    def _draw_and_save(self, ref, text, abbr):
        """Draw the card and copy it to the clipboard here; the PNG file is written on a worker
        thread (the slow part), so the widget never freezes. Returns the thread."""
        from share_image import render_card, copy_to_clipboard, WIDTH, HEIGHT, PIXEL_RATIO
        try:
            # On a painted theme, a picture of that theme, though not the same one: each image is new. Or your own
            style = self.settings.theme if themes.is_painted(self.settings) else None
            picture = None
            if style == PICTURE:
                style, picture = None, own_picture.cover(QSize(WIDTH, HEIGHT) * PIXEL_RATIO)
            image = render_card(ref, text, get_translation_name(abbr), themes.card_colors(self.settings), style=style,
                                picture=picture)
        except Exception:
            log.exception("Could not make the verse image")
            self._notify(self.tr("Could not save the image"))
            return None
        copied = True
        try:
            copy_to_clipboard(image)  # first, so a folder problem still leaves the image to paste
        except Exception:
            log.exception("Could not copy the verse image")
            copied = False
        # Not a daemon thread: quitting waits for the file to be finished
        thread = threading.Thread(target=self._write_image, args=(image, ref, copied), name="save-image")
        self._save_threads = [t for t in self._save_threads if t.is_alive()] + [thread]
        thread.start()
        return thread

    def _finish_saves(self, timeout=15):
        """On quit: save a note that was just typed, and wait for image files still being written, while
        the widget still exists; otherwise the app could be torn down under a worker that is about to
        report back."""
        if self._verses_window is not None:
            self._verses_window.reader.panel.save_note()
        deadline = time.monotonic() + timeout
        for thread in self._save_threads:
            thread.join(max(0.0, deadline - time.monotonic()))
        self._save_threads = [t for t in self._save_threads if t.is_alive()]

    def _write_image(self, image, ref, copied):
        """Runs on the worker thread; the result goes back to the UI thread as a queued signal."""
        from share_image import save_card
        try:
            path = save_card(image, ref)
            log.info("Saved verse image to %s", path)
        except Exception:
            log.exception("Could not save the verse image")
            path = None
        try:
            self._image_saved.emit(path, copied)
        except RuntimeError:
            pass  # the widget was closed while the file was being written

    def _on_image_saved(self, path, copied):
        if path is None:
            self._notify(self.tr("The image is on the clipboard, but it could not be saved") if copied
                         else self.tr("Could not save the image"))
        else:
            self._notify(self.tr("Saved image to {path}").format(path=path),
                         lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(path)))

    # ----- Notifications -----

    def _notify(self, message, on_click=None):
        """A tray notification. Clicking it runs `on_click` (if any), never another toast's action."""
        self._toast_action = on_click
        if self._tray_icon is not None and QSystemTrayIcon.supportsMessages():
            self._tray_icon.showMessage("Bible Widget", message, self._tray_icon.icon(), 6000)

    def _warn_if_read_only(self):
        """Settings, favorites and history are kept next to the app. If that folder can't be
        written (for example under Program Files), say so instead of losing changes silently.
        Clicking the notification opens the folder."""
        if folder_writable(paths.DATA_DIR):
            return False
        log.warning("Cannot write to %s: settings, favorites and history will not be saved", paths.DATA_DIR)
        self._tell_not_saved()
        return True

    def _favorites_not_saved(self):
        """A favorite or a note was changed, but its file could not be written."""
        log.warning("A change to your favorites or notes could not be saved in %s", paths.DATA_DIR)
        self._tell_not_saved()

    def _tell_not_saved(self):
        self._notify(self.tr("Settings can't be saved in the Bible Widget folder. "
                             "Move it somewhere you can write to, such as Documents."),
                     lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(paths.DATA_DIR)))

    def _on_toast_clicked(self):
        action, self._toast_action = self._toast_action, None
        if action is not None:
            action()

    # ----- Updates -----

    def _set_update_status(self, text):
        """Shown in Settings, Updates if it is open. Returns whether it is."""
        window = self._settings_window
        if window is None or not window.isVisible():
            return False
        window.set_update_status(text)
        return True

    def check_for_updates(self, manual=False):
        if not manual and not self.settings.auto_update:
            return
        if not manual and self.updater.checking():
            return  # one is already on its way (Check for Updates, say): its answer will do
        self._manual_check = manual
        if manual:
            self._set_update_status(self.tr("Checking for updates..."))
        self.updater.check(manual=manual)

    def _on_update_found(self, release):
        self.available_update = release
        self._rebuild_menu()
        message = self.tr("Bible Widget {version} is available").format(version=release["version"])
        self._set_update_status(message)
        if self._manual_check:
            self.open_update_window()
        else:
            self._notify(message, self.open_update_window)

    def _on_update_result(self, up_to_date):
        window = self._update_window
        busy = window is not None and (window._downloading or window._installing)
        if up_to_date and self.available_update is not None and not busy:
            self.clear_update()  # the release on offer was withdrawn, or skipped
        if not self._manual_check:
            return
        text = self.tr("You're up to date") if up_to_date else self.tr("Couldn't check for updates")
        if not self._set_update_status(text):
            self._notify(text)

    def clear_update(self):
        self.available_update = None
        self._rebuild_menu()

    def open_update_window(self):
        if self.available_update is None:
            return
        old = self._update_window
        if old is not None and old._release.get("tag") != self.available_update.get("tag") \
                and not (old._downloading or old._installing):
            old.close()  # it offers an older release than the one now available
            self._update_window = None
        if self._update_window is None:
            from update_window import UpdateWindow
            window = UpdateWindow(self, self.available_update)
            window.setAttribute(Qt.WA_DeleteOnClose)
            window.destroyed.connect(lambda _=None, w=window: self._forget("_update_window", w))
            self._place(window, "update", (520, 420))
            self._update_window = window
        self._bring_to_front(self._update_window)

    # ----- Stats -----

    def stats(self):
        """(label, value) of what Settings tells about the widget."""
        books, verses = get_translation_info(self.shown_translation) if self.shown_translation else (0, 0)
        place = QLocale(self.menu_lang)
        clock = lambda time: QLocale.system().toString(QTime(time.hour, time.minute), QLocale.ShortFormat)
        due = datetime.datetime.now() + datetime.timedelta(milliseconds=max(0, self._timer.remainingTime()))
        return [("Verse", self.current()[0]),
                ("Translation", get_translation_name(self.shown_translation)),
                ("Books", place.toString(books)),
                ("Verses", place.toString(verses)),
                ("Next Verse", clock(due)),
                ("Verses shown", place.toString(self._quote_count)),
                ("Running since", clock(self._start_time))]

    def stats_text(self):
        """The same with what only matters for finding a problem, in English."""
        lines = [(label, value) for label, value in self.stats()]
        lines += [("Random", self.translation is None), ("Mode", self.settings.mode), ("Version", VERSION),
                  ("Widget size", f"{self.card.width()} x {self.card.height()}"), ("Menu language", self.menu_lang)]
        return "\n".join(f"{label + ':':<16}{value}" for label, value in lines)

    def _print_stats(self):
        print("--- Bible Widget ---")
        print(self.stats_text())
        print("---------------------------------------", flush=True)

