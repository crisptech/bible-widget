"""Reading plans: every chapter once, days of about the same length, and progress only the user clears."""
import datetime
import json
import os
import subprocess
import sys
import tempfile

from support import ROOT, Results, TMP, app, isolate_widget

ac = isolate_widget()
qt = app()
import bible_loader as bl
import paths
import plans
import versification
from plans import Progress

R = Results()

# ----- The days -----
KJV = [(book, chapter) for book, chapters in enumerate(bl._load_data("en_kjv").values(), start=1) for chapter in chapters]
BOOKS = {"year": range(1, 67), "both": range(1, 67), "new": range(40, 67), "gospels": range(40, 44), "wisdom": (19, 20)}
R.check("the plans", [p[0] for p in plans.PLANS] == list(BOOKS), [p[0] for p in plans.PLANS])
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_chapter_lengths
with open(make_chapter_lengths.OUT, encoding="ascii") as f:
    R.check("chapter_lengths.txt fits the KJV that is here", f.read().split("\n")[:-1] == list(make_chapter_lengths.lines()))
for plan, _, count, _ in plans.PLANS:
    days = plans.days(plan)
    read = [c for day in days for c in day]
    R.check(f"{plan}: every chapter exactly once", sorted(read) == [c for c in KJV if c[0] in BOOKS[plan]], len(read))
    R.check(f"{plan}: {count} days, none empty", len(days) == count and all(days), len(days))
    words = [sum(plans._chapter_lengths()[b - 1][c - 1][0] for b, c in day) for day in days]
    average = sum(words) / count
    R.check(f"{plan}: no day is much longer or shorter than the others", max(words) < 2 * average and min(words) > average / 3,
            (min(words), average, max(words)))
    print(f"{plan}: {len(read)} chapters, {min(words)} to {max(words)} words a day, about {plans.minutes(plan)} minutes")
    side_by_side = {"both": (plans.OLD, plans.NEW), "wisdom": ((19,), (20,))}.get(plan, (BOOKS[plan],))
    in_part = [[c for c in read if c[0] in part] for part in side_by_side]
    R.check(f"{plan}: in Bible order", in_part == [sorted(own) for own in in_part])
R.check("Old and New Testament every day, but for a few", sum(len({b > 39 for b, _ in day}) == 2 for day in plans.days("both")) > 200,
        sum(len({b > 39 for b, _ in day}) == 2 for day in plans.days("both")))

# ----- In every Bible -----
BIBLES = [abbr for abbr, _, _ in bl.get_available_translations()]
nowhere, unreal, odd = [], [], {}
for abbr in BIBLES:
    data = bl._load_data(abbr)
    for chapter in KJV:
        found = plans.place(chapter, abbr)
        if found is None:
            nowhere.append((abbr, chapter))
        elif str(found[2]) not in data[found[0]].get(found[1], {}):
            unreal.append((abbr, chapter, found))
        elif found[2] > plans.TITLE_VERSES:
            odd.setdefault(abbr, []).append(plans.label(chapter, abbr))
R.check(f"every chapter opens in all {len(BIBLES)} Bibles", not nowhere and not unreal, (nowhere[:5], unreal[:5]))
print(f"{len(BIBLES) * len(KJV)} chapters looked up; {sum(map(len, odd.values()))} start inside another chapter")
R.check("a psalm by its own number", plans.label((19, 23), "la_vulgate").endswith(" 22"), plans.label((19, 23), "la_vulgate"))
R.check("a chapter that starts in the middle of one", plans.label((29, 3), "da_1871") == "Joel 3:6", plans.label((29, 3), "da_1871"))
R.check("but not for its first verse alone", plans.label((66, 13), "en_geneva") == "Revelation 13", plans.label((66, 13), "en_geneva"))

# ----- Progress -----
today = datetime.date(2027, 3, 1)


class Date(datetime.date):
    @classmethod
    def today(cls):
        return today


plans.datetime.date = Date  # a set clock
paths.SAFE_PLANS_DIR = os.path.join(TMP, "plans-safe")


def opened(folder):
    paths.DATA_DIR = folder
    return Progress(os.path.join(folder, "plan.json"))


folder = tempfile.mkdtemp(dir=TMP)
file = os.path.join(folder, "plan.json")
p = opened(folder)
R.check("no plan at first, and no file", p.active() is None and not os.path.exists(file))
p.follow("gospels")
days = plans.days("gospels")
R.check("the first day waits", p.today("gospels") == (0, False) and p.reading("gospels") == [0])
p.mark("gospels", days[0][:1])
R.check("one chapter is not a day", p.today("gospels") == (0, False) and p.started("gospels"))
p.mark("gospels", days[0])
R.check("the day is done, and stays today's", p.today("gospels") == (0, True), p.today("gospels"))
R.check("the next can be read already", p.reading("gospels") == [0, 1])
today += datetime.timedelta(days=9)
R.check("nine days later the second day waits, not the tenth", p.today("gospels") == (1, False), p.today("gospels"))
p.mark("gospels", days[2])
R.check("a day read ahead does not skip one", p.today("gospels") == (1, False))
p.mark("gospels", days[1])
R.check("then both count", p.reached("gospels") == 3 and p.today("gospels") == (2, True), p.today("gospels"))
p.mark("gospels", days[1][:1], read=False)
R.check("taking a tick away brings the day back", p.today("gospels") == (1, False), p.today("gospels"))
p.mark("gospels", days[1])
kept = json.loads(json.dumps(p.entries))
R.check("read back the same", opened(folder).entries == kept)
p.follow("new")
R.check("another plan keeps the place in the first", p.active() == "new" and p.reached("gospels") == 3)
R.check("one plan at a time", sum(e["active"] for e in p.entries) == 1)
p.follow("gospels")
R.check("and it goes on there", p.active() == "gospels" and p.reached("gospels") == 3)
for day in days:
    p.mark("gospels", day)
R.check("the end of the plan", p.today("gospels") == (29, True) and p.reading("gospels") == [29], p.today("gospels"))
today += datetime.timedelta(days=5)
R.check("a finished plan stays finished", p.today("gospels") == (29, True))
p.start_over("gospels")
R.check("only Start Over clears it", p.reached("gospels") == 0 and not opened(folder).started("gospels"))
p.mark("gospels", days[0])

# ----- Kept safe -----
kept = p.reached("gospels")
os.remove(file)
R.check("a deleted file is put back", opened(folder).reached("gospels") == kept == 1)
with open(file, "w", encoding="utf-8") as f:
    f.write("{broken")
R.check("a damaged file is put back", opened(folder).reached("gospels") == kept)
R.check("and the damaged one is kept", any(x.startswith("plan.json.damaged-") for x in os.listdir(folder)))
old = open(file, encoding="utf-8").read()
p = opened(folder)
p.mark("gospels", days[1])
with open(file, "w", encoding="utf-8") as f:
    f.write(old)  # as if this last change had not reached the file
R.check("the newer of the two copies counts", opened(folder).reached("gospels") == 2, opened(folder).reached("gospels"))
other = tempfile.mkdtemp(dir=TMP)
R.check("a new copy of the app goes on from there", opened(other).reached("gospels") == 2 and opened(other).active() == "gospels")
with open(file, encoding="utf-8") as f:
    entries = json.load(f)
entries.append({"plan": "from-a-later-version", "read": ["1.1"], "active": True, "finished": "", "at": "2099-01-01T00:00:00"})
with open(file, "w", encoding="utf-8") as f:
    json.dump(entries, f)
p = opened(folder)
R.check("a plan this version does not know is left alone", p.active() == "gospels" and len(p.entries) == len(entries))

# ----- In the window -----
paths.DATA_DIR = TMP
paths.SAFE_PLANS_DIR = os.path.join(TMP, "plans-window")
w = ac.AppController()
notified, said = [], []
w._notify = lambda message, action=None, **k: notified.append((message, action))
w.say = lambda message, over: said.append(message)
w.set_translation("en_kjv")
w.show()
w.open_verses("plan")
vw, view = w._verses_window, w._verses_window.plan
qt.processEvents()
R.check("no plan yet: the choice of plans", view.pages.currentIndex() == 0 and view.rows["year"][1].text() == "Start")
R.check("no strip in the Read tab without a plan", vw.reader.plan_bar.isHidden())
view.rows["gospels"][1].click(); qt.processEvents()
R.check("Start shows the first day", view.pages.currentIndex() == 1 and view.day_label.text() == "Day 1 of 30"
        and [b.text() for _, b in view.boxes] == [f"Matthew {n}" for n in range(1, 6)], [b.text() for _, b in view.boxes])
view.open.click(); qt.processEvents()
R.check("Read opens the first chapter", vw.TABS[vw.tabs.currentIndex()] == "read" and (vw.reader.book, vw.reader.chapter) == ("Matthew", 1))
R.check("with the strip under it", not vw.reader.plan_bar.isHidden() and vw.reader.plan_button.text() == "Mark as Read")
vw.reader.plan_button.click(); qt.processEvents()
R.check("marked, it offers the next", w.plans.is_read("gospels", (40, 1)) and vw.reader.plan_button.text() == "Next: Matthew 2",
        vw.reader.plan_button.text())
vw.reader.plan_button.click(); qt.processEvents()
R.check("and goes there", (vw.reader.book, vw.reader.chapter) == ("Matthew", 2))
vw.reader.go("en_kjv", "Genesis", 1); qt.processEvents()
R.check("no strip under a chapter of another day", vw.reader.plan_bar.isHidden())
vw.show_tab("plan"); qt.processEvents()
R.check("the tick is on the Plan tab too", [b.isChecked() for _, b in view.boxes] == [True] + [False] * 4)
w.settings.reminder = "00:00"; w._check_reminder()
R.check("the reminder names today's chapters", notified and notified[-1][0].startswith("Today's reading\nMatthew 1, Matthew 2"), notified)
for _, box in list(view.boxes)[1:]:
    box.click()
qt.processEvents()
R.check("the last tick finishes the day, and says so", said == ["Today's reading is done."] and view.status.text() == "Today's reading is done.", said)
R.check("the finished day stays on show", view.day_label.text() == "Day 1 of 30" and view.open.isHidden())
w.settings.reminded = ""; w._check_reminder()
R.check("read already: the reminder brings the verse", len(notified) == 2 and "Today's reading" not in notified[-1][0], notified)
view.forward.click()
R.check("the next day", view.day_label.text() == "Day 2 of 30" and not view.today.isHidden())
view.today.click()
R.check("back to today", view.day_label.text() == "Day 1 of 30" and view.today.isHidden())
asked = []
vw.confirm = lambda *a: asked.append(a) or False
view.start_over.click()
R.check("Start Over asks, and Cancel keeps everything", len(asked) == 1 and w.plans.reached("gospels") == 1)
vw.confirm = lambda *a: True
view.start_over.click(); qt.processEvents()
R.check("yes clears it", not w.plans.started("gospels") and not any(b.isChecked() for _, b in view.boxes))
vw.reader.change_translation("da_1871")
vw.read_chapter((29, 3)); qt.processEvents()
R.check("Joel 3 opens at 3:6 in the Danish Bible", (vw.reader.translation, vw.reader.chapter) == ("da_1871", 3) and vw.reader.text._chosen == (6, 6),
        (vw.reader.chapter, vw.reader.text._chosen))
w.set_translation(None)
R.check("a different Bible with every verse: the plan stays in the one chosen in the Read tab", w.reading_translation() == "da_1871")
w.settings.reading_bible = ""
R.check("none chosen: one in the language of the menus", w.reading_translation() == "en_kjv")
w.menu_lang = "fi"
R.check("...in Finnish too", w.reading_translation() == "fi_finnish", w.reading_translation())
w.menu_lang = "ro"
R.check("...or the King James Version", w.reading_translation() == "en_kjv", w.reading_translation())
w.menu_lang = "en"
vw.close(); qt.processEvents()
plans._lengths, plans._days = [], {}
w.open_verses("plan"); qt.processEvents()
R.check("without its file the tab still opens", w._verses_window.plan.pages.currentIndex() == 0)
R.finish()
