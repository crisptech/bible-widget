"""Searching the Bible for words: every verse that has them, from the box beside the tabs too."""
import time
from support import Results, app, isolate_widget

R = Results()
ac = isolate_widget()
qt = app()
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import verses

w = ac.AppController(); w.set_translation("en_bbe"); w.show(); qt.processEvents()
w.open_verses("read"); qt.processEvents()
vw = w._verses_window


def tab():
    return vw.TABS[vw.tabs.currentIndex()]


def quick(text):
    vw.show_tab("read")
    vw.quick.setText(text); QTest.keyClick(vw.quick, Qt.Key_Return); qt.processEvents()
    return [vw.find_tree.topLevelItem(i).text(0) for i in range(vw.find_tree.topLevelItemCount())]


R.check("the box is there while reading", vw.quick.isVisible())
left = vw.quick.mapTo(vw.tabs, vw.quick.rect().topLeft()).x()
R.check("and none of it is cut off", vw.tabs.tabBar().geometry().right() < left and left + vw.quick.width() <= vw.tabs.width() and
        vw.quick.parent().width() >= vw.quick.width(), (left, vw.quick.width(), vw.tabs.width()))
vw.reader.go("en_bbe", "John", 1); qt.processEvents()
on_widget = w.card.ref_label.text()
found = quick("love")
R.check("words typed in it are searched for in Find", tab() == "find" and vw.query.text() == "love")
R.check("in the Bible being read", vw.translation.currentData() == "en_bbe", vw.translation.currentData())
by_hand = sum(any(word.lower().startswith("love") for word in verses.re.findall(r"\w+", text))
              for book, chapters in verses.bl._load_data("en_bbe").items() for chapter in chapters.values() for text in chapter.values())
R.check("every verse with the word is listed", len(found) == by_hand > 500, (len(found), by_hand))
R.check("the New Testament too", "John 3:16" in found and found[-1].startswith("Revelation"), found[-1])
R.check("the count is right", vw.find_status.text() == f"{len(found)} verses found", vw.find_status.text())
R.check("the box makes way for the one in Find", not vw.quick.isVisible())
R.check("the searched word is marked", vw.find_tree.marker.query == "love")
R.check("a search leaves the widget's verse alone", w.card.ref_label.text() == on_widget)

vw.reader.go("en_kjv", "Genesis", 1); quick("begotten")
R.check("it follows the Bible in the Read tab", vw.translation.currentData() == "en_kjv")
quick("Romans 8:28")
R.check("a reference opens in the Read tab", tab() == "read" and (vw.reader.book, vw.reader.chapter, vw.reader.chosen) ==
        ("Romans", 8, (28, 28)), (tab(), vw.reader.book, vw.reader.chapter, vw.reader.chosen))
R.check("and leaves the widget's verse alone", w.card.ref_label.text() == on_widget)
R.check("the box is empty again", vw.quick.text() == "" and vw.quick.isVisible())
quick("   ")
R.check("nothing typed, nothing done", tab() == "read")
R.check("no such word", quick("zzzzqq") == [] and vw.find_status.text() == "No verses found")

vw.query.setText("the")
start = time.process_time(); vw.search(); qt.processEvents(); vw.grab()
took = time.process_time() - start
R.check("the commonest word lists all its verses within 2 seconds", vw.find_tree.topLevelItemCount() > 25000 and took < 2,
        (vw.find_tree.topLevelItemCount(), round(took, 2)))
print(f"the: {vw.find_tree.topLevelItemCount()} verses in {took:.2f} s")
vw.query.setText("John 3:16"); vw.search(); qt.processEvents()
R.check("a reference in Find marks no words", vw.find_tree.marker.query is None)
w.exit_app()
R.finish()
