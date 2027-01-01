"""The first start: Windows' language, a Bible in it, well-known verses and a readable card, for someone
new only. And what the windows say when there is nothing in them yet, or to someone who can't see them."""
import os
import shutil
import tempfile
from support import Results, TMP, app, isolate_widget

R = Results()
ac = isolate_widget()
q = app()
import app_style
import bible_loader as bl
import colors
import paths
import settings
from menu_strings import LANGUAGES, first_language, get_string
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible, QColor, QFontDatabase
from PySide6.QtWidgets import QPushButton, QWidget

# ----- Which language, and which Bible -----
for wanted, want in ((["en-US"], "en"), (["de-AT", "en-US"], "de"), (["pt-BR"], "pt"), (["zh-Hant-TW"], "zh"), (["ko-KR", "en-US"], "ko"),
                     (["fil-PH"], "tl"), (["iw-IL"], "he"), (["nb-NO", "sv-SE"], "sv"), (["nb-NO"], "en"), (["C"], "en"), ([], "en")):
    R.check(f"Windows in {wanted}: menus in {want}", first_language(wanted) == want, first_language(wanted))
bibles = {abbr: language for abbr, _, language in bl.get_available_translations()}
usual = {code: bl.usual_translation(code) for code in LANGUAGES}
R.check("every menu language begins with a Bible there is", all(abbr in bibles for abbr in usual.values()), usual)
R.check("...in that language, or in English where there is none", all(
    abbr[:2] == code or (abbr == "en_bsb" and not any(b.startswith(code + "_") for b in bibles)) for code, abbr in usual.items()), usual)
R.check("...so only three languages get an English one", sorted(c for c, a in usual.items() if c != "en" and a == "en_bsb") == ["ko", "ro", "zh"], usual)

# ----- Who is new -----
real = {name: getattr(paths, name) for name in ("DATA_DIR", "SAFE_DIR", "SAFE_NOTES_DIR", "SAFE_PLANS_DIR", "SAFE_LEARN_DIR")}


def somewhere():
    base = tempfile.mkdtemp(dir=TMP)
    paths.DATA_DIR = os.path.join(base, "data")
    os.mkdir(paths.DATA_DIR)
    for name in list(real)[1:]:
        setattr(paths, name, os.path.join(base, name))
    settings.forget()
    return base


somewhere()
R.check("an empty folder: new", settings.is_first_start())
open(os.path.join(paths.DATA_DIR, "BibleWidget.exe"), "w").close()
os.mkdir(os.path.join(paths.DATA_DIR, "bibles"))
R.check("only the program itself, as unpacked from the zip: new", settings.is_first_start())
shutil.rmtree(paths.DATA_DIR)
R.check("no folder yet, as after the installer: new", settings.is_first_start())
wrong = []
for trace in ("settings.json", "settings.json.bak", "history.json", "favorites.json", "notes.json", "plan.json", "learn.json", "widget.log",
              "widget.log.1", "widget.pid", "crash.log", "update.log", "translation.txt", "language.txt", "mode.txt", "corner.txt", "colors.txt", "updates.txt"):
    somewhere()
    open(os.path.join(paths.DATA_DIR, trace), "w").close()
    if settings.is_first_start():
        wrong.append(trace)
for name in list(real)[1:]:
    somewhere()
    os.mkdir(getattr(paths, name))
    if settings.is_first_start():
        wrong.append(name)
R.check("any one file of an earlier version, or favorites or notes kept elsewhere: not new", not wrong, wrong)
somewhere()
s = settings.current()
R.check("someone who never changed a setting keeps what they had", (s.translation, s.language, s.verses, s.colors) == ("random", "en", "all", {})
        and colors.get_colors()["backdrop"].alpha() == 130)

# ----- What they begin with -----
somewhere()
settings.start_new("de", bl.usual_translation("de"), colors.NEW_BACKDROP.name(QColor.NameFormat.HexArgb))
settings.forget()
s = settings.current()
R.check("kept for the next start", (s.translation, s.language, s.verses) == ("de_luther", "de", "known"), vars(s))
R.check("...which is not a first one", not settings.is_first_start())
white = QColor("white")


def on_white():
    c = colors.get_colors()
    card = colors.over(c["backdrop"], white)
    return [colors.contrast_ratio(colors.over(t, card), card) for t in (c["text"], colors.muted_color(c["text"]))]


verse, reference = on_white()
R.check("the card can be read on a white wallpaper", verse >= colors.MIN_CONTRAST and reference >= colors.REF_CONTRAST, (verse, reference))
colors.set_color("backdrop", QColor(255, 0, 0, 20))
colors.reset_colors(["backdrop", "text"])
R.check("...also after Reset to Defaults", on_white() == [verse, reference], on_white())
settings.start_new("en", "en_bsb", colors.NEW_BACKDROP.name(QColor.NameFormat.HexArgb))
w = ac.AppController()
seen = []
for _ in range(200):
    w.show_new_verse()
    seen.append((w.current()[2], w.current()[1].rstrip(" \u201d\u2019\"')")[-1:]))
R.check("200 verses in a row, all from the Berean Standard Bible", {abbr for abbr, _ in seen} == {"en_bsb"}, {abbr for abbr, _ in seen})

# ----- Nothing in the lists yet -----
w.open_verses("find")
v = w._verses_window
page = lambda tab: v.learn.pages.widget(0) if tab == "learn" else v.tabs.widget(v.TABS.index(tab))
on = lambda tab: [b.text() for b in page(tab).findChildren(QPushButton) if b.isEnabled()]
for tab in ("favorites", "notes", "learn"):
    R.check(f"{tab}: no button can be pressed while the list is empty", on(tab) == [], on(tab))
R.check("find: only Search", on("find") == ["Search"], on("find"))
R.check("history has verses, and its buttons work", len(on("history")) == 7, on("history"))
R.check("the Learn and Favorites tabs say where the verses are",
        all("in the Read tab" in t.empty_text for t in (v.learn.tree, v.favorites_tree)))
R.check("the Find tab says what to type", "John 3:16" in v.find_tree.empty_text)
v.query.setText("asdfgh")
v.search()
R.check("nothing found: what to try, and still no buttons", v.find_tree.empty_text == "Try other words, or another Bible."
        and v.find_status.text() == "No verses found" and on("find") == ["Search"], (v.find_tree.empty_text, on("find")))
v.query.setText("John 3:16")
v.search()
R.check("found: the buttons work", len(on("find")) == 7, on("find"))
v.query.setText("asdfgh")
v.search()
R.check("...and not after a search that finds nothing", on("find") == ["Search"], on("find"))
w.toggle_favorite(("John 3:16", "For God so loved the world", "en_bsb"))
q.processEvents()
R.check("a favorite is there: its buttons work", len(on("favorites")) == 6, on("favorites"))
w.toggle_favorite(("John 3:16", "For God so loved the world", "en_bsb"))
q.processEvents()
R.check("...and the last one is gone: they don't", on("favorites") == [], on("favorites"))

# ----- Said aloud by a screen reader, and reached with the keyboard -----
w.open_settings("general")
window = w._settings_window


def in_hidden_bar(x):
    while x is not None and not isinstance(x, app_style.Bar):
        x = x.parent()
    return x is not None and x.isHidden()


def nameless(top):
    out = []
    for x in top.findChildren(QWidget):
        if x.focusPolicy() & Qt.TabFocus and not x.isHidden() and x.focusProxy() is None and x.window() is top and not in_hidden_bar(x):
            name = QAccessible.queryAccessibleInterface(x).text(QAccessible.Text.Name)
            buddy = window.pages.isAncestorOf(x) and isinstance(x, app_style.Combo)  # named by the label of its row
            if not name and not buddy:
                out.append((type(x).__name__, type(x.parent()).__name__))
    return out


for top in (window, v):
    R.check(f"{type(top).__name__}: everything Tab reaches has a name", not nameless(top), nameless(top))

# ----- Checkboxes -----
dim = []
for look in app_style.LOOKS:
    w.set_look(window_look=look)
    q.processEvents()
    for on_now in (False, True):
        box = window.on_top
        box.blockSignals(True)
        box.setChecked(on_now)
        box.blockSignals(False)
        picture = box.grab().toImage()
        c = app_style.colors()
        best = max((QColor(picture.pixel(x, y)) for x in range(18) for y in range(picture.height())),
                   key=lambda p: colors.contrast_ratio(p, QColor(c["window"])))
        ratio = colors.contrast_ratio(best, QColor(c["window"]))
        if ratio < 3:
            dim.append((look, on_now, round(ratio, 2)))
R.check("a checkbox stands out, ticked or not, in every window colour", not dim, dim)
box = window.on_top
picture = box.grab().toImage()
k, middle = picture.devicePixelRatio(), picture.height() // 2
sides = [colors.contrast_ratio(QColor(picture.pixel(int(x * k), middle)), QColor(app_style.colors()["window"])) for x in (0, app_style.CheckBox.BOX - 1)]
R.check("...all the way round", min(sides) >= 2.5, sides)
R.check("...and is easy to hit", window.on_top.height() >= 24, window.on_top.height())

# ----- Fonts -----
fonts = app_style.reading_fonts
R.check("only fonts this PC has are asked for", all(QFontDatabase.hasFamily(f) for f in fonts("", "\u4e00")) and
        "No Such Font" not in fonts("No Such Font", "a") + app_style.card_font("No Such Font", 12).families())
R.check("one font for a text it has every letter of: a list of them makes Qt look through all fonts",
        len(fonts("", "In the beginning\u2026 \u201cLight\u201d\n")) == 1, fonts("", "In the beginning"))
R.check("...and those that stand in for it when a letter is missing", len(fonts("", "In \u4e00")) > 1, fonts("", "In \u4e00"))
w.open_verses("read", ("John 3:16", "", "en_bsb"))
q.processEvents()
R.check("...so the English chapter and what is beside it ask for one", all(len(x) == 1 for x in (
    v.reader.text.document().begin().next().begin().fragment().charFormat().fontFamilies(), *(t.font().families() for t in v.reader.panel.texts))),
    [t.font().families() for t in v.reader.panel.texts])

# ----- About -----
window.show_page("about")
R.check("About counts verses, not quotes", "uote" not in w.stats_text() and window.stats[0].text() == w.current()[0], w.stats_text())
missing = [(code, label) for code in LANGUAGES if code != "en" for label, _ in w.stats() if label not in LANGUAGES[code]["strings"]]
R.check("...in every menu language", not missing, missing)
R.finish()
