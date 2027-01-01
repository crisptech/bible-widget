"""Learning by heart: which words are blank, when a verse comes back, and a list only the user takes from."""
import datetime
import html
import json
import os
import re

from support import Results, TMP, app, isolate_widget

ac = isolate_widget()
qt = app()
from PySide6.QtCore import QUrl
import bible_loader as bl
import learn
import paths
import verses
import well_known
from learn import DAYS, LAST, STEPS, Learning

R = Results()

# ----- The words, in every Bible -----
BIBLES = [abbr for abbr, _, _ in bl.get_available_translations()]
SAMPLE = [(43, 3, 16, 16), (43, 11, 35, 35), (19, 23, 1, 3), (45, 8, 38, 39), (50, 4, 6, 7), (1, 1, 1, 1)]
bad = []
count = 0
for abbr in BIBLES:
    for place in SAMPLE:
        ref, text = well_known.passage(place, abbr)
        text = " ".join(text.split())
        words = learn.words(text)
        steps = [learn.blanks(text, n, ref) for n in range(STEPS)]
        count += len(words)
        outside = "".join(text[a:b] for a, b in zip([0] + [e for _, e in words], [s for s, _ in words] + [len(text)]))
        checks = {
            "every letter is in a word": not any(c.isalnum() for c in outside),
            "no space in a word": not any(" " in text[a:b] for a, b in words),
            "no blank in the first step": steps[0] == [],
            "a third": len(steps[1]) == -(-len(words) // 3),
            "two thirds, with the same ones": len(steps[2]) == -(-2 * len(words) // 3) and set(steps[1]) <= set(steps[2]),
            "a letter of each": all(any(a < s and e == b for a, b in words) for s, e in steps[3]),
            "all": steps[4] == words == learn.blanks(text, LAST, ref),
            "the same every time": steps[2] == learn.blanks(text, 2, ref),
            "in order, none overlapping": all(b <= c for (_, b), (c, _) in zip(words, words[1:])),
        }
        bad += [(abbr, ref, name) for name, ok in checks.items() if not ok]
        shown = html.unescape(re.sub("<[^>]*>", "", learn.blanked_html(text, 4, ref)))
        if any(c.isalnum() for c in shown):
            bad.append((abbr, ref, "a word shows on the widget", shown))
R.check(f"blanks in all {len(BIBLES)} Bibles", not bad, bad[:6])
print(f"{count} words in {len(BIBLES) * len(SAMPLE)} passages")
KJV = "For God so loved the world."
R.check("the blanks are spread over a verse", max(b - a for a, b in zip(*(lambda i: (i, i[1:]))(
    [learn.words("a " * 60).index(s) for s in learn.blanks("a " * 60, 1, "x")]))) <= 5)
R.check("first letters", "".join(c for i, c in enumerate(KJV) if not any(a <= i < b for a, b in learn.blanks(KJV, 3))) == "F G s l t w.",
        learn.blanks(KJV, 3))
R.check("Hindi: the first letter with its vowel sign", (lambda t: t[:learn.blanks(t, 3)[0][0]])("परमेश्वर") == "प"
        and (lambda t: t[:learn.blanks(t, 3)[0][0]])("दिया") == "दि")
R.check("Japanese: a kanji with its kana, not each character", [("神は世を愛し給へり")[a:b] for a, b in learn.words("神は世を愛し給へり")]
        == ["神は", "世を", "愛し", "給へり"], learn.words("神は世を愛し給へり"))
rare = "\U00020000 word next"  # two places in Qt's count, one in Python's
R.check("characters beyond the usual ones", [rare[a:b] for a, b in learn.words(rare)][-2:] == ["word", "next"], learn.words(rare))
R.check("HTML in a verse is only text", "<b>" not in learn.blanked_html("<b>bold</b> & more", 1, "x"))
R.check("a verse of blanks still runs right to left", 'dir="rtl"' in learn.blanked_html("בראשית ברא", 4))
R.check("no words, no blanks", learn.blanks("...", 1) == [] and learn.blanks("", 4) == [])

# ----- The days -----
real = datetime.date
day = [real(2027, 1, 1)]


class Date(real):
    @classmethod
    def today(cls):
        return day[0]


learn.datetime.date = Date
JOHN = ("John 3:16", "For God so loved the world, that he gave his only begotten Son.", "en_kjv")
path = os.path.join(TMP, "list.json")
mine = Learning(path)
e = mine.start(*JOHN)
R.check("a new verse is due today, read whole", (e["step"], mine.is_due(e), mine.due()) == (0, True, [e]))
R.check("but is not put on the widget the same day", mine.for_widget() is None)
R.check("started twice: left as it is", mine.start(*JOHN) is e and len(mine.entries) == 1)
for _ in range(STEPS - 1):
    mine.answer(e, True)
    R.check("the steps follow each other the same day", mine.is_due(e), e)
gaps = []
for _ in range(8):
    mine.answer(e, True)
    due = real.fromisoformat(e["due"])
    gaps.append((due - day[0]).days)
    R.check("not due before its day", not mine.is_due(e) and mine.for_widget() is None)
    step = e["step"]
    mine.answer(e, True)
    R.check("practised early: put off no further", (e["step"], e["due"]) == (step, due.isoformat()), e)
    day[0] = due
    R.check("due on its day, and on the widget", mine.is_due(e) and mine.for_widget() is e)
R.check("it comes back after 1, 3, 7, 14, 30 and 60 days, then every 60", gaps == [*DAYS, 60, 60], gaps)
mine.answer(e, False)
R.check("not known: a step back, and again tomorrow", (e["step"], (real.fromisoformat(e["due"]) - day[0]).days) == (LAST - 1, 1), e)
day[0] += datetime.timedelta(days=200)
R.check("days missed do not count: it waits", mine.is_due(e) and e["step"] == LAST - 1)
e["step"] = STEPS
mine.answer(e, False)
R.check("from the first return back to the last step, today", (e["step"], mine.is_due(e)) == (STEPS - 1, True), e)
for _ in range(9):
    mine.answer(e, False)
R.check("never below the first step", e["step"] == 0 and mine.is_due(e))
day[0] += datetime.timedelta(days=1)
mine.was_shown(e)
R.check("on the widget once a day", mine.for_widget() is None and mine.is_due(e))
e["due"] = "2099-01-01"
R.check("a day set while the clock was wrong does not hide it for good", mine.is_due(e))
mine.answer(e, True)

# ----- Kept -----
second = Learning(path)
R.check("there after a restart", second.entries == mine.entries, second.entries)
os.remove(path)
R.check("the file is gone: put back from the second copy", Learning(path).entries == mine.entries)
with open(path, "w") as f:
    f.write('[{"ref": "John')
R.check("the file is damaged: put back", Learning(path).entries == mine.entries)
R.check("and the damaged one is kept", any(n.startswith("list.json.") for n in os.listdir(TMP)), os.listdir(TMP))
odd = [{"ref": "A 1:1", "text": "x", "translation": "en_kjv", "step": 99, "due": "2027-01-01", "shown": "", "at": ""},
       {"ref": "A 1:2", "text": "x", "translation": "en_kjv", "step": True, "due": "2027-01-01", "shown": "", "at": ""},
       {"ref": "A 1:3", "text": "x", "translation": "en_kjv", "step": 1, "due": "soon", "shown": "", "at": ""},
       {"ref": "A 1:4", "text": "x", "translation": "en_kjv", "step": 1, "due": "20270101", "shown": "", "at": ""}, 7]
R.check("entries that make no sense are passed over", Learning._usable(odd) == [])
stale = json.load(open(path, encoding="utf-8"))
mine = Learning(path)
mine.answer(mine.entries[0], True)
with open(path, "w", encoding="utf-8") as f:  # as if the last change could not be written to it
    json.dump(stale, f)
R.check("an older file takes the newer step from the second copy", Learning(path).entries[0]["step"] == mine.entries[0]["step"])
mine.remove(JOHN[0], JOHN[2])
R.check("taken off by the user: gone from both", Learning(path).entries == [])
R.check("the second copy has its own folder", os.path.basename(paths.SAFE_LEARN_DIR) == "safe-learn" and os.listdir(paths.SAFE_LEARN_DIR))

# ----- In the app -----
w = ac.AppController()
w.show()
w.set_translation("en_kjv")
R.check("on at first", w.settings.show_learning)
w.learn(JOHN)
view = w._verses_window.learn
qt.processEvents()
R.check("Learn This Verse opens it in the Learn tab", w._verses_window.TABS[w._verses_window.tabs.currentIndex()] == "learn"
        and view.pages.currentIndex() == 1 and view.name.text() == JOHN[0])
R.check("first the whole verse, with one way on", view.text.hidden() == 0 and not view.go_on.isHidden() and view.not_yet.isHidden()
        and view.show_all.isHidden())
view.go_on.click()
entry = w.learning.entries[0]
hidden = view.text.hidden()
R.check("then a third blank", (entry["step"], hidden) == (1, 5), (entry, hidden))
view.text.anchorClicked.emit(QUrl("#0"))
R.check("a click shows one word", view.text.hidden() == hidden - 1)
view.show_all.click()
R.check("Show All shows the rest", view.text.hidden() == 0 and not view.show_all.isEnabled())
view.not_yet.click()
R.check("Not Yet: back to the whole verse", entry["step"] == 0 and not view.go_on.isHidden())
for button in (view.go_on, view.knew, view.knew, view.knew, view.knew):
    button.click()
R.check("learned: it says when it comes back", entry["step"] == STEPS and view._done and entry["due"][:4] in view.step_label.text(), view.step_label.text())
R.check("nothing else to practise: no Next Verse", view.next.isHidden() and view.knew.isHidden())

entry.update(step=1, due=day[0].isoformat(), shown="")
before = len(w.history.entries)
w._on_timer()
R.check("a verse that is due comes on the widget", w.current() == JOHN and w._learning_shown is entry, w.current())
R.check("with its blanks", w.card.verse_label.text().count("<u>") == 5, w.card.verse_label.text())
R.check("the history has it whole", w.history.entries[0]["text"] == JOHN[1] and len(w.history.entries) == before + 1)
w.copy_verse()
R.check("Copy takes the whole verse", JOHN[1] in qt.clipboard().text(), qt.clipboard().text())
w.card.fits("X", "Something else")
w.card.redisplay()
R.check("measuring others leaves its blanks", w.card.verse_label.text().count("<u>") == 5)
w.card.apply_size_and_font()
R.check("another size leaves its blanks", w.card.verse_label.text().count("<u>") == 5)
view.show_list()
w.card.double_clicked.emit()
R.check("double-click opens it in the Learn tab", view.pages.currentIndex() == 1 and view.name.text() == JOHN[0])
view.knew.click()
R.check("answered: the widget goes on to another verse", w._learning_shown is None and w.current()[0] != JOHN[0]
        and "<u>" not in w.card.verse_label.text())
w._on_timer()
R.check("once a day only", w._learning_shown is None)

for n in range(4):
    w.learning.start(f"Test 1:{n}", "One two three.", "en_kjv")["shown"] = ""
kinds = []
for _ in range(8):
    w._on_timer()
    kinds.append(w._learning_shown is not None)
R.check("with several due, every other verse is one of them", kinds == [True, False] * 4, kinds)
for e in w.learning.entries:
    e["shown"] = ""
w.settings.mode = "daily"
w.show_new_verse()
of_day = w.current()
w._on_timer()
R.check("one verse a day: the one that is due", w._learning_shown is not None)
w.show_new_verse(manual=True)
R.check("and Next Verse then gives the verse of the day", w.current() == of_day, (w.current(), of_day))
w.settings.mode = "60"
w.show_new_verse(manual=True)
w._on_timer()
R.check("another is due", w._learning_shown is not None)
w.set_show_learning(False)
R.check("turned off: it goes at once", w._learning_shown is None)
w._on_timer(); w._on_timer()
R.check("and none comes", w._learning_shown is None)
w.set_show_learning(True)
w.settings.save()

window = w._verses_window
view.show_list()
window.refresh()
R.check("the list has them all, those for today first", view.tree.topLevelItemCount() == 5
        and view.tree.topLevelItem(0).text(2) == "Today", [view.tree.topLevelItem(i).text(2) for i in range(view.tree.topLevelItemCount())])
asked = []
window.confirm = lambda question, button: asked.append(question) or False
view.tree.setCurrentItem(view.tree.topLevelItem(0))
gone = view.tree.currentItem().text(0)
window._stop_learning(view.tree.currentItem())
R.check("Remove asks, and Cancel leaves it", len(asked) == 1 and len(w.learning.entries) == 5)
window.confirm = lambda question, button: True
for e in w.learning.entries:
    e["shown"] = "" if e["ref"] == gone else day[0].isoformat()
    e["step"] = 2
w.show_new_verse(manual=True)
w._on_timer()
R.check("it is on the widget", w.current()[0] == gone and "<u>" in w.card.verse_label.text())
window._stop_learning(view.tree.currentItem())
R.check("removed: the widget shows it whole", len(w.learning.entries) == 4 and "<u>" not in w.card.verse_label.text() and w.current()[0] == gone)
w.card.double_clicked.emit()
R.check("and double-click reads it again", window.TABS[window.tabs.currentIndex()] == "read")
view.practise("Test 1:0" if gone != "Test 1:0" else "Test 1:1", "en_kjv")
w.set_reading(size=25)
R.check("the text size of the Bible is used here too", view.text.document().firstBlock().begin().fragment().charFormat().fontPointSize() == 31)
long = ("Long 1:1", "word " * 1500, "en_kjv")
w.learn(long)
view.go_on.click()
qt.processEvents()
R.check("a very long passage scrolls, the buttons stay", view.text.verticalScrollBar().maximum() > 0 and view.knew.isVisible()
        and view.knew.mapTo(window, view.knew.rect().bottomLeft()).y() < window.height())
R.finish()
