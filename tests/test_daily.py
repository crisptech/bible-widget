"""Text size and fonts, the well-known verses and the daily reminder."""
import datetime

from support import Results, app, isolate_widget

ac = isolate_widget()
qt = app()
import app_style
import bible_loader as bl
import settings
import versification
import well_known
from PySide6.QtGui import QFontDatabase

R = Results()
w = ac.AppController()
notified = []
w._notify = lambda message, action=None, **k: notified.append((message, action))
w.set_translation("en_kjv")
w.show(); qt.processEvents()

# ----- Text size and fonts -----
PASSAGE = ("John 3:16", bl.clean_text(bl._load_data("en_kjv")["John"][3]["16"], "en_kjv"), "en_kjv")
w._display(*PASSAGE); qt.processEvents()
widths = {}
for size in settings.CARD_SIZES:
    w.set_card(size=size); qt.processEvents()
    widths[size] = w.card.width()
R.check("four sizes of the widget, each larger", list(widths.values()) == sorted(set(widths.values())) and len(widths) == 4, widths)
R.check("the verse is still on it", w.current()[0] == "John 3:16")
w.set_card(size="normal"); qt.processEvents()
family = next((f for f in app_style.installed_fonts()), None)
if family is None:  # none of the listed fonts on this computer
    family = QFontDatabase.families()[0]
w.set_card(font=family)
R.check("the widget's font is kept", w.settings.card_font == family)
w.set_card(font="")
w.open_verses("read", ("Psalms 119:105", "", "en_kjv")); qt.processEvents()
reader = w._verses_window.reader
R.check("the usual size", w.settings.reading_size == settings.READING_SIZE == 13)
for _ in range(20):
    reader.larger.click()
qt.processEvents()
R.check("A+ stops at the largest", w.settings.reading_size == settings.READING_SIZES[-1] and not reader.larger.isEnabled())
top = reader.text.anchor()[1]
R.check("the chosen verse stays in view", reader.text._chosen == (105, 105) and 0 <= top <= reader.text.viewport().height(), top)
for _ in range(20):
    reader.zoom(-1)
R.check("A- at the smallest", w.settings.reading_size == settings.READING_SIZES[0] and not reader.smaller.isEnabled())
top = reader.text.anchor()[1]
R.check("still in view", 0 <= top <= reader.text.viewport().height(), top)
reader.zoom(0)
R.check("Ctrl+0: the usual size again", w.settings.reading_size == settings.READING_SIZE)
w._verses_window.close(); qt.processEvents()

R.check("the new settings are off or as before at first", (w.settings.verses, w.settings.reminder) == ("all", ""),
        (w.settings.verses, w.settings.reminder))

# ----- Well-known verses -----
places = well_known.passages()
R.check("several hundred passages", len(places) > 500, len(places))
R.check("in Bible order, none twice, none overlapping", all(a[:2] < b[:2] or (a[:2] == b[:2] and a[3] < b[2])
                                                         for a, b in zip(places, places[1:])))
missing = [(abbr, p) for abbr, _, _ in bl.get_available_translations() for p in places
           if not (well_known.passage(p, abbr) or ("", ""))[1].strip()]
R.check("every one has its words in every Bible", not missing, missing[:5])
print(f"{len(places)} passages, missing in some Bible: {len(missing)}")
R.check("Psalm 23 in the Vulgate", well_known.passage((19, 23, 1, 3), "la_vulgate")[0].endswith(" 22:1-3"),
        well_known.passage((19, 23, 1, 3), "la_vulgate"))
title = well_known.passage(next(p for p in places if p[:2] == (19, 51)), "de_luther")
R.check("a psalm's title of its own is left out", title[0].split(":")[1][0] not in "12" or title[0].split(":")[1][:2].isdecimal(), title)
known = {well_known.passage(p, "en_kjv")[0] for p in places}
w.set_verses("known")
seen = {w.current()[0]}
for _ in range(60):
    w.show_new_verse()
    seen.add(w.current()[0])
R.check("only well-known verses come up", seen <= known, seen - known)
R.check("60 more, and none came twice", len(seen) == 61, len(seen))
w.settings.mode = "daily"
w.show_new_verse(); first = w.current()[0]
w.show_new_verse()
R.check("one a day: the same all day", w.current()[0] == first and first in known, (first, w.current()[0]))
real = datetime.date
of_day = set()
for n in range(120):
    class Date(real):
        @classmethod
        def today(cls, n=n):
            return real(2027, 1, 1) + datetime.timedelta(days=n)
    well_known.datetime.date = Date
    of_day.add(next(well_known._of_today(places)))
datetime.date = real
R.check("another each day", len(of_day) == 120, len(of_day))
w.settings.mode = "60"
w.set_verses("all")

# ----- The reminder -----
real_datetime = datetime.datetime
clock = [real_datetime(2027, 3, 1, 7, 59)]


class Clock(real_datetime):
    @classmethod
    def now(cls, tz=None):
        return clock[0]


ac.datetime.datetime = Clock
notified.clear()
w._check_reminder()
R.check("off: nothing comes", not notified)
w.set_reminder("08:00")
w._check_reminder()
R.check("not before its time", not notified)
clock[0] = real_datetime(2027, 3, 1, 8, 0)
for _ in range(5):
    w._check_reminder()
R.check("at its time, once", len(notified) == 1, len(notified))
R.check("with the verse on the widget", notified[0][0].startswith(w.current()[0]), notified)
clock[0] = real_datetime(2027, 3, 2, 21, 30)  # the PC was asleep or off at 8
for _ in range(3):
    w._check_reminder()
R.check("late the next day: once, right away", len(notified) == 2, len(notified))
clock[0] = real_datetime(2027, 3, 3, 0, 5)
w._check_reminder()
R.check("not just after midnight", len(notified) == 2)
clock[0] = real_datetime(2027, 3, 3, 12, 0)
w.set_reminder("09:00")
w._check_reminder()
R.check("a time that has passed starts tomorrow", len(notified) == 2)
clock[0] = real_datetime(2027, 3, 4, 9, 0)
w._check_reminder()
R.check("and comes then", len(notified) == 3)
notified[-1][1](); qt.processEvents()
R.check("a click opens the verse", w._verses_window is not None and w._verses_window.TABS[w._verses_window.tabs.currentIndex()] == "read")
w.set_reminder("")
clock[0] = real_datetime(2027, 3, 5, 9, 0)
w._check_reminder()
R.check("off again", len(notified) == 3)
ac.datetime.datetime = real_datetime
R.finish()
