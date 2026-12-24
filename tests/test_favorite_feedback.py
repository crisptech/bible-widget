"""Adding or removing a favorite says so in a pop-up, and the buttons and menus offer the opposite
for a verse that already is one."""
import os
from support import Results, TMP, app, isolate_widget

R = Results()
ac = isolate_widget()
qt = app()
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QPushButton
from PySide6.QtTest import QTest
import paths

ADD, REMOVE = "Add to Favorites", "Remove from Favorites"
w = ac.AppController(); w.set_translation("en_kjv"); w.show(); qt.processEvents()
w._notify = lambda message, on_click=None: toasts.append(message)
toasts = []


def popup():
    """The text of the pop-up on show, or None."""
    p = getattr(w, "_popup", None)
    return p.text() if p is not None and p.isVisible() else None


def button(tab):
    page = vw.tabs.widget(vw.TABS.index(tab))
    return next((b for b in page.findChildren(QPushButton) if b.text() in (ADD, REMOVE)), None)


def row_menu(tree, kind, row):
    vw._row_menu(tree, kind, tree.visualItemRect(tree.topLevelItem(row)).center()); qt.processEvents()
    labels = [a.text() for a in vw._menu.actions()]
    vw._menu.close(); qt.processEvents()
    return labels


def favorites():
    return [e["ref"] for e in w.favorites.entries]


# ----- From Find -----
w.open_verses("find"); qt.processEvents()
vw = w._verses_window
vw.query.setText("living water"); vw.search(); qt.processEvents()
tree = vw.find_tree
first, second = tree.topLevelItem(0).text(0), tree.topLevelItem(1).text(0)
tree.setCurrentItem(tree.topLevelItem(0))
width = button("find").width()
R.check("Find offers to add a verse that is not a favorite", button("find").text() == ADD)
QTest.mouseClick(button("find"), Qt.LeftButton); qt.processEvents()
R.check("one click adds it", favorites() == [first], favorites())
R.check("a pop-up says so, with the verse", popup() is not None and "Added to Favorites" in popup() and first in popup(), popup())
R.check("the button now offers to remove it", button("find").text() == REMOVE, button("find").text())
R.check("the button keeps its size", button("find").width() == width, (width, button("find").width()))
R.check("so does its right-click menu", REMOVE in row_menu(tree, "find", 0) and ADD not in row_menu(tree, "find", 0))
R.check("the selection stays", tree.currentItem().text(0) == first)
tree.setCurrentItem(tree.topLevelItem(1))
R.check("another verse can be added", button("find").text() == ADD)
R.check("also from its right-click menu", ADD in row_menu(tree, "find", 1))
vw.search(); qt.processEvents()
tree.setCurrentItem(tree.topLevelItem(0))
R.check("searching again still knows the favorite", button("find").text() == REMOVE)
QTest.mouseClick(button("find"), Qt.LeftButton); qt.processEvents()
R.check("clicking again removes it", favorites() == [], favorites())
R.check("and the pop-up says that", popup() is not None and "Removed from Favorites" in popup() and first in popup(), popup())
R.check("the button offers to add again", button("find").text() == ADD)

# The pop-up is in the way of nothing
p = getattr(w, "_popup", None)
R.check("the pop-up lies over the window", p is not None and vw.frameGeometry().contains(p.geometry().center()))
R.check("it takes no clicks and no focus", p is not None and p.testAttribute(Qt.WA_TransparentForMouseEvents)
        and p.testAttribute(Qt.WA_ShowWithoutActivating) and bool(p.windowFlags() & Qt.WindowDoesNotAcceptFocus))
QTest.qWait(3500)
R.check("and goes away by itself", popup() is None)

# ----- The other ways to add and remove -----
w.toggle_favorite(); qt.processEvents()
ref = w.current()[0]
R.check("from the widget: a pop-up", popup() is not None and ref in popup() and "Added" in popup(), popup())
p = getattr(w, "_popup", None)
R.check("over the widget", p is not None and w.card.geometry().contains(p.geometry().center()))
vw.show_tab("history"); qt.processEvents()
vw.history_tree.setCurrentItem(vw.history_tree.topLevelItem(0))
R.check("History offers to remove it too", button("history") is not None and button("history").text() == REMOVE)
w.toggle_favorite(); qt.processEvents()
R.check("removed on the widget: the open window follows", button("history") is not None and button("history").text() == ADD)
w.toggle_favorite(); vw.show_tab("favorites"); qt.processEvents()
vw.favorites_tree.setFocus()
QTest.keyClick(vw.favorites_tree, Qt.Key_Delete); qt.processEvents()
R.check("Delete in the Favorites tab: a pop-up", favorites() == [] and popup() is not None and "Removed" in popup(), popup())

# ----- Nothing selected, and a save that fails -----
vw.show_tab("find"); vw.query.setText("zzzzqq"); vw.search(); qt.processEvents()
if p is not None:
    w._popup.hide()
QTest.mouseClick(button("find"), Qt.LeftButton); qt.processEvents()
R.check("no verse selected: nothing happens", favorites() == [] and popup() is None and button("find").text() == ADD)
real_write, target = paths.write_text, os.path.join(TMP, "favorites.json")


def full_disk(path, *a, **k):
    if path == target:
        raise OSError(28, "No space left on device")
    return real_write(path, *a, **k)


paths.write_text = full_disk
w.toggle_favorite(); qt.processEvents()
paths.write_text = real_write
R.check("not saved: told so, and no pop-up claims it was", len(toasts) == 1 and popup() is None, (toasts, popup()))

# ----- Every menu language -----
bad = []
for lang in ac.get_available_languages():
    w.menu_lang = lang[0]
    w._say_favorite(True, "John 3:16", w.card) if hasattr(w, "_say_favorite") else None
    p = getattr(w, "_popup", None)
    if p is None or (lang[0] != "en" and "Added to Favorites" in p.text()) or p.width() > 420:
        bad.append(lang[0])
R.check("the pop-up is translated and fits in every language", bad == [], bad)

R.finish()
