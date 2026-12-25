"""The Read tab: opening, moving, choosing, highlights and notes, related verses, other Bibles beside it."""
import json
import os
import time
from support import Results, TMP, app, isolate_widget

R = Results()
with open(os.path.join(TMP, "screens.json"), "w") as f:  # one ordinary screen; without this it is 800 x 800
    json.dump({"screens": [{"name": "SCREEN", "x": 0, "y": 0, "width": 1920, "height": 1080, "logicalDpi": 96,
                            "logicalBaseDpi": 96, "dpr": 1}]}, f)
os.chdir(TMP)  # the platform argument is split on ":", so the file is named without a drive
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=screens.json"
ac = isolate_widget()
qt = app()
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QGuiApplication, QMouseEvent
from PySide6.QtTest import QTest
import bible_loader as bl
import versification
from notes import verse_key
from study_panel import passage_text

w = ac.AppController(); w.set_translation("en_kjv"); w.show(); qt.processEvents()
w._notify = lambda *a: None


def key(book, chapter, verse, translation="en_kjv"):
    return verse_key(translation, book, chapter, verse)


def click(verse, modifiers=Qt.NoModifier):
    """Click a verse's text the way a mouse does."""
    start, end = next((s, e) for v, s, e in r.text._spans if v == verse)
    shape = r.text._shapes(start, end)[0]
    spot = QPoint(int(shape.center().x()), int(shape.center().y() - r.text.verticalScrollBar().value()))
    r.text.viewport()
    for kind, buttons in ((QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)):
        event = QMouseEvent(kind, QPointF(spot), r.text.viewport().mapToGlobal(QPointF(spot)), Qt.LeftButton, buttons, modifiers)
        (r.text.mousePressEvent if kind == QEvent.MouseButtonPress else r.text.mouseReleaseEvent)(event)


def here():
    return r.translation, r.book, r.chapter, r.chosen


# ----- Opening -----
w.open_verses("read", ("John 3:16", "For God", "en_kjv")); qt.processEvents()
vw = w._verses_window; r = vw.reader
R.check("opens at the verse asked for", here() == ("en_kjv", "John", 3, (16, 16)), here())
R.check("the whole chapter is there", len(r.text._spans) == 36, len(r.text._spans))
R.check("the verse is in view", 0 <= r.text._shapes(*r.text._spans[15][1:])[0].top() - r.text.verticalScrollBar().value()
        <= r.text.viewport().height())
R.check("the text of the chosen verse", r.passage()[0] == "John 3:16" and r.passage()[1].startswith("For God so loved"), r.passage()[:2])
for passage, place in ((("Žalmy 23:1", "", "cs_kralicka"), ("cs_kralicka", 23, 1)),
                       (("Psalms 22:1", "", "la_vulgate"), ("la_vulgate", 22, 1))):
    book = versification.book_name(passage[2], 19)
    w.open_verses("read", (f"{book} {place[1]}:1", "", passage[2]))
    R.check(f"opens in {passage[2]}", here() == (passage[2], book, place[1], (1, 1)), here())
every = [(abbr, len(bl.get_books(abbr))) for abbr, _, _ in bl.get_available_translations()]
broken = []
for abbr, _ in every:
    for number, chapter in ((1, 1), (19, 119), (66, 22)):
        name = versification.book_name(abbr, number)
        if not r.go(abbr, name, chapter) or len(r.text._spans) < 5:
            broken.append((abbr, name, chapter, len(r.text._spans)))
R.check(f"three chapters open in all {len(every)} Bibles", not broken, broken)
R.check("a chapter that is not there is refused", not r.go("en_kjv", "John", 99))

# ----- Moving -----
r.go("en_kjv", "Malachi", 4); r.step(1)
R.check("next after Malachi 4 is Matthew 1", (r.book, r.chapter) == ("Matthew", 1), here())
r.step(-1)
R.check("and back", (r.book, r.chapter) == ("Malachi", 4), here())
r.go("en_kjv", "Revelation", 22); r.step(1)
R.check("nothing after the last chapter", (r.book, r.chapter) == ("Revelation", 22))
r.go("en_kjv", "Psalms", 23, 1, 1); r.change_translation("ru_synodal")
R.check("another Bible stays at the same psalm", (r.translation, r.chapter, r.chosen) == ("ru_synodal", 22, (1, 1)), here())
r.change_translation("en_kjv")
R.check("and comes back to it", here() == ("en_kjv", "Psalms", 23, (1, 1)), here())
used = time.process_time()  # the app's own work, however busy the PC is
for _ in range(30):
    r.step(1); qt.processEvents()
used = (time.process_time() - used) / 30 * 1000
print(f"next chapter: {used:.1f} ms of work each")
R.check("a chapter turns in under 50 ms", used < 50, used)
r.go("en_kjv", "Psalms", 119)
R.check("a long psalm scrolls to its end and no further", abs(r.text.verticalScrollBar().maximum()
        - (r.text.document().size().height() - r.text.viewport().height())) <= 1, r.text.verticalScrollBar().maximum())

# ----- Choosing -----
r.go("en_kjv", "John", 3)
click(5)
R.check("a click chooses a verse", r.chosen == (5, 5), r.chosen)
click(8, Qt.ShiftModifier)
R.check("shift and a click choose up to there", r.chosen == (5, 8), r.chosen)
r._copy()
R.check("copied with its reference", "John 3:5-8" in QGuiApplication.clipboard().text(), QGuiApplication.clipboard().text()[-40:])

# ----- Highlights and notes -----
click(5); r._highlight("blue"); click(6); r._highlight("green")
R.check("a highlight is kept", w.notes.get(key("John", 3, 5)) == ("blue", "") and w.notes.get(key("John", 3, 6))[0] == "green")
R.check("and drawn", r.text._highlights == {5: "blue", 6: "green"}, r.text._highlights)
R.check("its colour is checked in the bar", [s.color for s in r.swatches if s.isChecked()] == ["green"])
r.change_translation("es_rvr")
R.check("the same highlight in Spanish", r.text._highlights == {5: "blue", 6: "green"}, r.text._highlights)
r.change_translation("en_kjv")
r.choose(6, 6); r._highlight("")
R.check("a highlight taken away", r.text._highlights == {5: "blue"}, r.text._highlights)
r.panel.show_tab("note"); click(7)
r.panel.note.setPlainText("Born again")
R.check("not saved at every key", w.notes.get(key("John", 3, 7)) == ("", ""))
QTest.qWait(900)
R.check("saved a moment later", w.notes.get(key("John", 3, 7)) == ("", "Born again"))
R.check("with a dot in the margin", r.text._noted == {7}, r.text._noted)
r.panel.note.setPlainText("Born again, 1 Peter 1:23"); click(8)
R.check("saved when another verse is chosen", w.notes.get(key("John", 3, 7))[1] == "Born again, 1 Peter 1:23")
R.check("which shows its own note", r.panel.note.toPlainText() == "", r.panel.note.toPlainText())
r.panel.note.setPlainText("on eight"); r.step(1)
R.check("saved when the chapter is left", w.notes.get(key("John", 3, 8))[1] == "on eight")
r.go("en_kjv", "John", 3, 9, 9)
r.panel.note.setPlainText("typed, then closed"); vw.close(); qt.processEvents()
R.check("saved when the window closes", w.notes.get(key("John", 3, 9))[1] == "typed, then closed")
w.open_verses("read", ("John 3:9", "", "en_kjv")); qt.processEvents()
vw = w._verses_window; r = vw.reader
r.panel.show_tab("note")
r.panel.note.setPlainText("typed, then the app quit"); w._finish_saves()
R.check("saved when the app quits", w.notes.get(key("John", 3, 9))[1] == "typed, then the app quit", w.notes.get(key("John", 3, 9)))

# ----- The Notes tab -----
vw.show_tab("notes"); qt.processEvents()
rows = [(vw.notes_tree.topLevelItem(i).text(0), vw.notes_tree.topLevelItem(i).text(1)) for i in range(vw.notes_tree.topLevelItemCount())]
R.check("lists them in Bible order", [x[0] for x in rows] == ["John 3:5", "John 3:7", "John 3:8", "John 3:9"], rows)
R.check("a note shows its words, a highlight the verse", rows[1][1].startswith("Born again") and rows[0][1].startswith("Jesus answered"), rows[:2])
asked = []
vw._confirm = lambda *a: asked.append(a) or False
vw._remove_note(vw.notes_tree.topLevelItem(1))
R.check("a note is asked about before it goes", len(asked) == 1 and w.notes.get(key("John", 3, 7))[1], asked)
vw._confirm = lambda *a: True
vw._remove_note(vw.notes_tree.topLevelItem(1))
R.check("and goes on a yes", w.notes.get(key("John", 3, 7)) == ("", "") and vw.notes_tree.topLevelItemCount() == 3)
asked.clear(); vw._confirm = lambda *a: asked.append(a) or False
vw._remove_note(vw.notes_tree.topLevelItem(0))
R.check("a highlight alone goes at once", not asked and vw.notes_tree.topLevelItemCount() == 2)
vw._read(vw.notes_tree.topLevelItem(0))
R.check("opens in the reader", here() == ("en_kjv", "John", 3, (8, 8)) and vw.tabs.currentIndex() == 0, here())

# ----- Related verses -----
r.panel.show_tab("related"); r.go("en_kjv", "John", 3, 16, 16)
R.check("related verses are listed", len(r.panel._links) >= 10 and ("Romans", 5, 8, 8) in r.panel._links, r.panel._links[:5])
R.check("with their text", "commendeth his love" in r.panel.related.toPlainText())
R.check("no way back yet", r.panel.back_button.isHidden())
r.panel._on_link(QUrl(str(r.panel._links.index(("Romans", 5, 8, 8)))))
R.check("a click goes there", here() == ("en_kjv", "Romans", 5, (8, 8)), here())
R.check("Back says where to", "John 3:16" in r.panel.back_button.text() and not r.panel.back_button.isHidden(), r.panel.back_button.text())
r.panel._on_link(QUrl("0")); r._go_back(); r._go_back()
R.check("back twice, to the start", here() == ("en_kjv", "John", 3, (16, 16)) and r.panel.back_button.isHidden(), here())
r.panel._on_link(QUrl("0")); r.step(1)
R.check("turning the page ends the way back", r.panel.back_button.isHidden())
r.go("en_kjv", "John", 3)
R.check("nothing chosen says so", "Choose a verse first." in r.panel.related.toPlainText(), r.panel.related.toPlainText())
R.check("long passages are cut at a word", passage_text("en_kjv", "Psalms", (119, 1), (119, 176)).endswith("\u2026"))
r.go("ru_synodal", versification.book_name("ru_synodal", 19), 22, 1, 1)
R.check("related verses in Russian, by its numbers", any(link[0] == versification.book_name("ru_synodal", 43) for link in r.panel._links),
        r.panel._links[:4])

# ----- Other Bibles -----
r.panel.show_tab("compare"); r.go("en_kjv", "Psalms", 51, 1, 1)
r.panel.pickers[0].setCurrentIndex(r.panel.pickers[0].findData("ru_synodal"))
r.panel.pickers[1].setCurrentIndex(r.panel.pickers[1].findData("la_vulgate"))
r.panel._bibles_changed()
R.check("the same verse in Russian", "50:3" in r.panel.texts[0].text() and "Помилуй" in r.panel.texts[0].text(), r.panel.texts[0].text())
R.check("and in Latin", "Miserere" in r.panel.texts[1].text())
R.check("the Bibles are remembered", w.settings.compare == ["ru_synodal", "la_vulgate"], w.settings.compare)
r.go("en_kjv", "Matthew", 17, 21, 21)
r.panel.pickers[0].setCurrentIndex(r.panel.pickers[0].findData("sw_ulb")); r.panel._bibles_changed()
R.check("a verse that Bible does not have", r.panel.texts[0].text() == "Not in this Bible.", r.panel.texts[0].text())
r.panel.pickers[0].setCurrentIndex(r.panel.pickers[0].findData("ru_synodal")); r.panel._bibles_changed()
r.go("en_kjv", "Psalms", 23, 2, 2); r.side_by_side.setChecked(True)
plain = r.text.toPlainText()
R.check("three Bibles side by side", r.text._columns == 3 and "Пастырь" in plain and "Dominus regit me" in plain)
R.check("the choice stays", r.chosen == (2, 2), r.chosen)
click(4)
R.check("a click still chooses", r.chosen == (4, 4), r.chosen)
R.check("each verse once in the first column", [v for v, _, _ in r.text._spans] == [1, 2, 3, 4, 5, 6])
short = []
for abbr, _ in every:
    if abbr == "en_kjv":
        continue
    w.settings.compare = [abbr]
    r.panel.pickers[0].setCurrentIndex(r.panel.pickers[0].findData(abbr)); r.panel.pickers[1].setCurrentIndex(0)
    r.go("en_kjv", "Psalms", 51)
    cells = [row for row in range(1, 20)]
    table = next(f for f in r.text.document().rootFrame().childFrames())
    empty = [row for row in cells if not table.cellAt(row, 1).firstCursorPosition().block().text()]
    if empty:
        short.append((abbr, empty))
R.check("Psalm 51 lines up in every Bible, no row empty", not short, short)
r.side_by_side.setChecked(False)
R.check("and back to one Bible", r.text._columns == 1)
r.study.setChecked(False)
R.check("the panel closes, and that is remembered", r.panel.isHidden() and w.settings.study_panel is False)
r.study.setChecked(True)

r.panel.pickers[0].setCurrentIndex(r.panel.pickers[0].findData("en_kjv")); r.panel.pickers[1].setCurrentIndex(0)
r.go("en_kjv", "John", 3); r.side_by_side.setChecked(True)
R.check("never the same Bible beside itself: choose another first", r.text._columns == 1 and not r.panel.isHidden()
        and r.panel.tabs.currentIndex() == 1, r.text._columns)
r.side_by_side.setChecked(False)

# ----- Light and dark, many highlights -----
import app_style
r.panel.show_tab("related"); r.choose(16, 16); real = app_style.is_dark
app_style.is_dark = lambda: True
QGuiApplication.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
ink = r.text.document().firstBlock().begin().fragment().charFormat().foreground().color().name()
R.check("an open chapter follows Windows to dark", ink == app_style.DARK["text"] and r.chosen == (16, 16), (ink, r.chosen))
R.check("and the related verses too", app_style.DARK["accent"] in r.panel.related.toHtml())
app_style.is_dark = real
QGuiApplication.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Light)
r.go("en_kjv", "Psalms", 119, 1, 176); r._highlight("blue"); r.choose(None, None)
bar, blue = r.text.verticalScrollBar(), app_style.LIGHT["blue"]
for place, where in ((0, "top"), (bar.maximum() // 2, "middle"), (bar.maximum(), "end")):
    bar.setValue(place); drawn = []
    real_shapes = r.text._shapes
    r.text._shapes = lambda *a: drawn.append(a) or real_shapes(*a)
    picture = r.text.viewport().grab().toImage()
    r.text._shapes = real_shapes
    colored = sum(picture.pixelColor(x, y).name() == blue for x in range(0, picture.width(), 9) for y in range(0, picture.height(), 5))
    R.check(f"highlights are drawn at the {where} of a long psalm, and only those on show",
            colored > 200 and 3 < len(drawn) < 30, (colored, len(drawn)))
r.panel.show_tab("note"); r.choose(3, 3); r.panel.note.setPlainText("soon gone"); r.panel.save_note()
w.set_note([key("Psalms", 119, 3)], note="", color="")
R.check("a note removed in the list leaves the panel too", r.panel.note.toPlainText() == "", r.panel.note.toPlainText())

# ----- Where the window was -----
vw.resize(980, 640); vw.move(60, 50); spot = (vw.x(), vw.y()); vw.close(); qt.processEvents()
R.check("a closed window's place is saved", w.settings.windows.get("bible", [])[2:] == [980, 640], w.settings.windows)
w.open_verses("find"); qt.processEvents()
R.check("and used again", (w._verses_window.x(), w._verses_window.y(), w._verses_window.width()) == (*spot, 980),
        (w._verses_window.geometry(), spot))
w._verses_window.close(); qt.processEvents()
w.settings.windows["bible"] = [90000, 90000, 980, 640]
w.open_verses("find"); qt.processEvents()
w.open_settings(); qt.processEvents(); w._settings_window.move(300, 200); w._settings_window.reject(); qt.processEvents()
R.check("a window closed with Esc is remembered too", w.settings.windows.get("settings", [0])[0] == 300, w.settings.windows)
R.check("not on a screen that is gone", w._verses_window.x() < 5000, w._verses_window.x())

# ----- The card's fade -----
w.card.show_passage("John 1:1", "In the beginning"); w.card.show_passage("John 1:2", "The same")
R.check("a new verse fades in", w.card.verse_label.graphicsEffect() is not None)
QTest.qWait(500)
R.check("and leaves nothing behind", w.card.verse_label.graphicsEffect() is None and w.card.ref_label.graphicsEffect() is None)
R.finish()
