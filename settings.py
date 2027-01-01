"""Your settings, in one file: settings.json in the data folder.

Versions before 2.2.0 kept them in six text files. The first start of a newer version reads those
once and leaves them where they are. A value that makes no sense falls back to its default without
touching the others, and settings a newer version added are kept as they are."""

import os
import re
import logging
import paths
from paths import SavedFile, data_path, read_text

log = logging.getLogger("bible_widget")

FILE = "settings.json"
RANDOM = "random"  # translation: a different Bible each time
MODES = ("hourly", "daily", "random")
TOPICS = ("comfort", "hope", "strength", "peace", "faith", "love", "thanks", "joy", "forgiveness", "guidance", "wisdom", "praise")
TOPIC = "topic:"  # before the name of one, in "verses"
# Any verse of the whole Bible, only the well-known passages, only your favorites, or only those about a topic
VERSES = ("all", "known", "favorites", *(TOPIC + name for name in TOPICS))
CORNERS = ("tl", "tr", "bl", "br")
PLAIN = "plain"  # theme: the see-through card in your own colours
PICTURE = "picture"  # theme: a picture of your own
THEMES = (PLAIN, PICTURE, "starry_night", "aurora", "sunrise", "ocean", "heavenly_light", "nebula", "bokeh")
CARD_SIZES = {"small": 0.8, "normal": 1.0, "large": 1.25, "extra": 1.5}  # the widget, and the text in it
CARD_CORNERS = {"square": 0, "slight": 8, "round": 16, "very": 30}  # how round the widget's corners are, in pixels
TEXT_ALIGN = ("left", "center", "right")
WINDOW_LOOKS = ("", "light", "dark", "sepia", "rose", "midnight", "forest", "plum")  # "": light or dark as Windows is set
MENU_LOOKS = ("", "app", "own")  # the right-click menus: as Windows is set, like the app's windows, in your own colours
MENU_SIZES = (0, 8, 9, 10, 11, 12, 14, 16, 18, 20)  # points; 0 is the usual size
READING_SIZES = (9, 10, 11, 13, 15, 18, 21, 25, 30)  # points, in the Bible window
LISTEN_SPEEDS = {"slow": 0.8, "normal": 1.0, "fast": 1.25, "faster": 1.5}  # how fast it is read aloud
READERS = {"hays": "Barry Hays", "souer": "Bob Souer", "gilbert": "Jordan Scott Gilbert"}  # recorded, a person each
DEFAULT_READER = "hays"
WINDOWS_VOICE = "windows"
# The Bibles people read to you, and who: those of the first are to choose from
RECORDED = {"en_bsb": READERS, "en_kjv": {"armenta": "Michael Armenta"}, "en_web": {"altman": "Ron Altman"},
            "en_bbe": {"khand": "KHand, Mark Penfold"}}
READING_SIZE = 13
THEME_CHANGES = ("daily", "verse", "same")  # when a painted theme gets a new picture


def _is_time(value):
    return isinstance(value, str) and (value == "" or re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value) is not None)


def _is_position(value):
    return value is None or (isinstance(value, (list, tuple)) and len(value) == 2
                             # a real screen position, not a typing error that Qt can't hold
                             and all(type(n) is int and abs(n) < 10 ** 6 for n in value))


def _is_places(value):
    return isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, list) and len(v) == 4 and all(type(n) is int and abs(n) < 10 ** 6 for n in v)
        for k, v in value.items())


def _is_names(value):
    return isinstance(value, list) and len(value) <= 3 and all(isinstance(v, str) for v in value)


def is_font(value):
    return isinstance(value, str) and re.fullmatch(r"[^'\"\\;{}]{0,100}", value) is not None  # one that is not installed is passed over


def _is_colors(value):
    return isinstance(value, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in value.items())


# name: (default, whether a value read from the file can be used)
FIELDS = {
    "translation": (RANDOM, lambda v: isinstance(v, str) and bool(v)),
    "language": ("en", lambda v: isinstance(v, str) and bool(v)),
    "mode": ("hourly", lambda v: v in MODES),
    "verses": ("all", lambda v: v in VERSES),
    "show_learning": (True, lambda v: isinstance(v, bool)),  # a verse you are learning, on the widget the day it is due
    "reminder": ("", _is_time),  # "08:30": a notification at that time of day; "" is none
    "reminded": ("", lambda v: isinstance(v, str)),  # the day of the last one, as 2027-01-31
    "corner": ("tr", lambda v: v in CORNERS),
    "screen": ("", lambda v: isinstance(v, str)),
    "snap": (True, lambda v: isinstance(v, bool)),
    "on_top": (False, lambda v: isinstance(v, bool)),  # above other windows, instead of behind them
    "free_position": (None, _is_position),
    "colors": ({}, _is_colors),
    "theme": (PLAIN, lambda v: v in THEMES),
    "theme_changes": ("daily", lambda v: v in THEME_CHANGES),
    "theme_picture": (0, lambda v: type(v) is int and 0 <= v < 10 ** 9),  # which of its pictures, counted
    "card_size": ("normal", lambda v: v in CARD_SIZES),
    "card_font": ("", is_font),  # "": the app's own choice
    "card_corners": ("round", lambda v: v in CARD_CORNERS),
    "card_shadow": (True, lambda v: isinstance(v, bool)),
    "text_align": ("center", lambda v: v in TEXT_ALIGN),
    "text_shadow": (False, lambda v: isinstance(v, bool)),  # behind the words on the widget
    "window_look": ("", lambda v: v in WINDOW_LOOKS),
    "menu_look": ("", lambda v: v in MENU_LOOKS),
    "menu_colors": ({}, _is_colors),
    "menu_font": ("", is_font),
    "menu_size": (0, lambda v: type(v) is int and v in MENU_SIZES),
    "reading_bible": ("", lambda v: isinstance(v, str)),  # the one last chosen in the Read tab, for the plans
    "reading_font": ("", is_font),
    "reading_size": (READING_SIZE, lambda v: type(v) is int and v in READING_SIZES),
    "listen_speed": ("normal", lambda v: v in LISTEN_SPEEDS),
    "listen_reader": ("", lambda v: v in ("", WINDOWS_VOICE, *READERS)),  # "": not chosen yet, so Listen asks
    "study_panel": (True, lambda v: isinstance(v, bool)),  # shown beside the text in the Read tab
    "compare": (["en_bsb", "en_kjv"], _is_names),  # the Bibles to compare with
    "windows": ({}, _is_places),  # where each window was closed: {window: [x, y, width, height]}
    "auto_update": (True, lambda v: isinstance(v, bool)),
    "skip_version": ("", lambda v: isinstance(v, str)),
}


class Settings:
    def __init__(self, path=None):
        path = path or data_path(FILE)
        self._file = SavedFile(path)
        self._other = {}  # what is in the file that this version does not know
        for name, (default, _) in FIELDS.items():
            setattr(self, name, default.copy() if isinstance(default, (dict, list)) else default)
        data = self._file.load(lambda d: isinstance(d, dict))
        if data is not None:
            self._take(data)
            self._other = {k: v for k, v in data.items() if k not in FIELDS}
            return
        imported = read_old_files(os.path.dirname(path))
        if imported:
            self._take(imported)
            log.info("Settings from an earlier version brought into %s: %s", FILE, ", ".join(sorted(imported)))
            if not self._file.blocked:  # settings.json is there but can't be opened: leave it alone for now
                self.save()

    def _take(self, data):
        for name, (_, valid) in FIELDS.items():
            if name not in data:
                continue
            try:
                ok = valid(data[name])
            except TypeError:  # a list where a word belongs
                ok = False
            if ok:
                setattr(self, name, data[name])
            else:
                log.warning("%s: %s can't be %r; using the default", FILE, name, data[name])

    def save(self):
        values = {name: getattr(self, name) for name in FIELDS}
        return self._file.save({**values, **self._other})


def read_old_files(folder):
    """The settings of 2.1.0 and older, from the text files in `folder`, which are only read."""
    def lines(name):
        try:
            return [line.strip() for line in read_text(os.path.join(folder, name)).splitlines()]
        except OSError:
            return []

    def pairs(name):
        return [(k.strip(), v.strip()) for k, sep, v in (line.partition("=") for line in lines(name))
                if sep and not k.startswith("#")]
    found = {}
    for name in ("translation", "language", "mode"):
        value = "\n".join(lines(name + ".txt")).strip()
        if value and (name != "mode" or value in MODES):
            found[name] = value
    corner = lines("corner.txt")  # corner, screen, on or off, x,y
    if corner and corner[0] in CORNERS:
        found["corner"] = corner[0]
    if len(corner) >= 2:
        found["screen"] = corner[1]
    if len(corner) >= 3:
        found["snap"] = corner[2] != "off"
    if len(corner) >= 4:
        try:
            position = [int(n) for n in corner[3].split(",")]
        except ValueError:
            position = None
        if position is not None and _is_position(position):
            found["free_position"] = position
    colors = dict(pairs("colors.txt"))
    if colors:
        found["colors"] = colors
    for key, value in pairs("updates.txt"):
        if key.lower() == "auto":
            found["auto_update"] = value.lower() != "off"
        elif key.lower() == "skip" and value:
            found["skip_version"] = value
    return found


# What the app leaves behind once it has run; also what 2.1.0 and older kept
_TRACES = (FILE, "favorites.json", "history.json", "notes.json", "plan.json", "learn.json", "widget.log", "widget.pid",
           "crash.log", "update.log", "translation.txt", "language.txt", "mode.txt", "corner.txt", "colors.txt", "updates.txt")


def is_first_start():
    """Whether the app has never run for you. To be asked before it writes its log."""
    if any(map(os.path.exists, (paths.SAFE_DIR, paths.SAFE_NOTES_DIR, paths.SAFE_PLANS_DIR, paths.SAFE_LEARN_DIR))):
        return False  # your favorites and notes, also those of a copy in another folder
    try:
        return not any(name.startswith(_TRACES) for name in os.listdir(data_path()))
    except FileNotFoundError:
        return True
    except OSError:
        return False


def start_new(language, bible, backdrop):
    """What someone who has just installed the app begins with. Whoever already uses it keeps the
    defaults above, which an unchanged setting stands for."""
    s = current()
    s.language, s.translation, s.verses = language, bible, "known"
    s.colors = {"backdrop": backdrop}
    s.save()
    log.info("First start: menus in %s, verses from %s", language, bible)


_current = None


def current():
    """The app's settings, read on first use."""
    global _current
    if _current is None:
        _current = Settings()
    return _current


def forget():
    """Read the file again on next use (tests and the self-test, which change the data folder)."""
    global _current
    _current = None
