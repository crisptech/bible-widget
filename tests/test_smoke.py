"""Smoke test: the widget starts and shows a verse, Settings and prayers open,
every verse of every translation is free of source-file leftovers, and random passages from
each translation come out clean."""
import re
from support import Results, app, isolate_widget

R = Results()
ww = isolate_widget()
qt = app()
import bible_loader as bl
from prayer_window import PrayerWindow

w = ww.AppController(); w.show(); qt.processEvents()
R.check("widget shows a reference", bool(w.card.ref_label.text()))
R.check("widget shows verse text", bool(w.card._verse_text))

w.open_settings("appearance"); qt.processEvents()
R.check("Settings opens", w._settings_window is not None and w._settings_window.isVisible())
w._settings_window.showMinimized(); qt.processEvents()
w.open_settings(); qt.processEvents()
R.check("Settings restores from minimized", not w._settings_window.isMinimized() and w._settings_window.isVisible())
w._settings_window.close(); qt.processEvents()

for abbr in ("en_kjv", "fi_finnish", "en_wycliffe", "eo_esperanto", "ar_svd", "ja_bungo", "he_delitzsch",
             "hi_irv", "la_vulgate", "sw_ulb"):
    for pid in ("lords-prayer", "jobs-prayer", "acts-prayer"):
        p = PrayerWindow(abbr, pid, "en")
        R.check(f"prayer {pid} {abbr} has a title", bool(p.title_label.text()))
        R.check(f"prayer {pid} {abbr} has text", bool(p.text_label.text()))

# The arrow keys move the way the buttons point: in right-to-left menus the buttons swap sides
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
ids = [pr["id"] for pr in PrayerWindow("en_kjv", "lords-prayer", "en")._prayers_list]
after = {}
for direction in (Qt.LeftToRight, Qt.RightToLeft):
    p = PrayerWindow("en_kjv", ids[1], "en")
    p.setLayoutDirection(direction)
    p.show(); qt.processEvents()
    QTest.keyClick(p, Qt.Key_Left); qt.processEvents()
    left_on_screen = p.prev_button.x() < p.next_button.x()
    after[direction] = (p._prayer_id, left_on_screen)
    p.close()
R.check("Left goes back in a left-to-right window", after[Qt.LeftToRight] == (ids[0], True), after[Qt.LeftToRight])
R.check("Left goes forward in a right-to-left window, where Next is on the left",
        after[Qt.RightToLeft] == (ids[2], False), after[Qt.RightToLeft])

widths = set()
for _ in range(6):
    w.card._fit_text_size(); qt.processEvents(); widths.add(w.card.width())
R.check("width stays the same", len(widths) == 1, widths)
R.check("stats text builds", "Translation:" in w.stats_text())

translations = bl.get_available_translations()
R.check("36 translations in 27 languages", (len(translations), len({lang for _, _, lang in translations})) == (36, 27),
        (len(translations), len({lang for _, _, lang in translations})))

# Every Bible shipped is free to share, with its license recorded (build.py refuses otherwise)
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(bl.__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(bl.__file__)))
import build
problems = build.check_bible_licenses()
R.check("every Bible has an allowed license, a year and a source, and is in LICENSE", not problems, problems[:3])
# A year that LICENSE does not give (another edition) is caught
import shutil, tempfile
fake_root = tempfile.mkdtemp(prefix="bw-license-")
os.makedirs(os.path.join(fake_root, "bibles"))
shutil.copy(os.path.join(build.ROOT, "bibles", "index.json"), os.path.join(fake_root, "bibles"))
with open(os.path.join(fake_root, "bibles", "vi_vietnamese.json"), "w", encoding="utf-8") as f:
    f.write("{}")
with open(os.path.join(build.ROOT, "LICENSE"), encoding="utf-8") as f:
    license_text = f.read()
with open(os.path.join(fake_root, "LICENSE"), "w", encoding="utf-8") as f:
    f.write(license_text.replace("New Testament 1923, Old Testament 1925", "1934"))
real_root, build.ROOT = build.ROOT, fake_root
try:
    wrong_year = build.check_bible_licenses()
finally:
    build.ROOT = real_root
    shutil.rmtree(fake_root, ignore_errors=True)
R.check("a year in index.json that LICENSE does not give is refused",
        "vi_vietnamese: index.json says 1923, LICENSE does not" in wrong_year, wrong_year[:2])
# A Bible listed under the other license in LICENSE is caught (public domain in index.json, but
# listed under CC BY-SA, or the other way round)
import json
fake_root = tempfile.mkdtemp(prefix="bw-license-")
os.makedirs(os.path.join(fake_root, "bibles"))
with open(os.path.join(build.ROOT, "bibles", "index.json"), encoding="utf-8-sig") as f:
    index = json.load(f)
for group in index:
    for version in group["versions"]:
        if version["abbreviation"] == "hi_irv":
            version["license"] = "Public Domain"
with open(os.path.join(fake_root, "bibles", "index.json"), "w", encoding="utf-8") as f:
    json.dump(index, f, ensure_ascii=False)
for abbr in ("hi_irv", "en_kjv"):
    with open(os.path.join(fake_root, "bibles", f"{abbr}.json"), "w", encoding="utf-8") as f:
        f.write("{}")
with open(os.path.join(fake_root, "LICENSE"), "w", encoding="utf-8") as f:
    f.write(license_text)
real_root, build.ROOT = build.ROOT, fake_root
try:
    wrong_section = build.check_bible_licenses()
finally:
    build.ROOT = real_root
    shutil.rmtree(fake_root, ignore_errors=True)
wrong_section = [p for p in wrong_section if "lists it as" in p]
R.check("a Bible listed under the other license in LICENSE is refused (and only that one)",
        wrong_section == ["hi_irv: index.json says Public Domain, LICENSE lists it as CC BY-SA 4.0"], wrong_section)
# LICENSE names the Python and PySide6 the download is built with; build.py refuses another (here
# any Python 3.9 to 3.14 can run the tests, so this checks the refusal is right either way)
import PySide6
built_with = f"Python {sys.version_info.major}.{sys.version_info.minor}," in license_text \
    and f"PySide6 and Shiboken6 {PySide6.__version__})" in license_text
version_problems = build.check_software_versions()
R.check("build.py builds only with the Python and PySide6 LICENSE names",
        version_problems == [] if built_with else len(version_problems) >= 1, version_problems)
# A Bible named in capitals (XX.JSON) is neither loaded by the app nor checked: the build refuses it
fake_root = tempfile.mkdtemp(prefix="bw-license-")
os.makedirs(os.path.join(fake_root, "bibles"))
shutil.copy(os.path.join(build.ROOT, "bibles", "index.json"), os.path.join(fake_root, "bibles"))
shutil.copy(os.path.join(build.ROOT, "LICENSE"), fake_root)
open(os.path.join(fake_root, "bibles", "zz_unlicensed.JSON"), "w").close()
real_root, build.ROOT = build.ROOT, fake_root
try:
    caps = [p for p in build.check_bible_licenses() if "zz_unlicensed" in p]
    for folder in set(build.SHIPPED_DATA) - {"bibles"}:
        os.makedirs(os.path.join(fake_root, folder))
    caps_shipped = [n for _, n in build.data_files() if "zz_" in n]
finally:
    build.ROOT = real_root
    shutil.rmtree(fake_root, ignore_errors=True)
R.check("a Bible file named in capitals is refused, and never shipped", len(caps) == 1 and not caps_shipped, (caps, caps_shipped))
# --self-test writes its report to the file named after it, also after --network
import selftest
R.check("the self-test report goes to the named file",
        [selftest.report_path(a) for a in (["x", "--self-test", "r.json"], ["x", "--self-test", "--network", "r.json"],
                                           ["x", "--self-test"], ["x", "--self-test", "--network"])]
        == ["r.json", "r.json", None, None])
# Only the data files themselves are shipped: not junk Windows makes, notes, or kept-aside copies
fake_root = tempfile.mkdtemp(prefix="bw-data-")
for folder in build.SHIPPED_DATA:
    shutil.copytree(os.path.join(build.ROOT, folder), os.path.join(fake_root, folder))
for junk in ("Thumbs.db", "Desktop.ini", "notes.txt", "en_kjv.json.edited-20261110-1200"):
    open(os.path.join(fake_root, "bibles", junk), "w").close()
os.makedirs(os.path.join(fake_root, "bibles", "old"))
real_root, build.ROOT = build.ROOT, fake_root
try:
    shipped = [f"{folder}/{name}" for folder, name in build.data_files()]
finally:
    build.ROOT = real_root
    shutil.rmtree(fake_root, ignore_errors=True)
R.check("the download ships no junk from the data folders", not any(
    j in s for s in shipped for j in ("Thumbs", "Desktop", "notes.txt", "edited", "/old")), [s for s in shipped if not s.endswith((".json", ".png"))])
R.check("...but every Bible, the study files, the prayers and the README's screenshots",
        sum(s.startswith("bibles/") for s in shipped) == 38 and "prayers/prayers.json" in shipped
        and {"study/verse_map.json", "study/cross_references.txt", "study/well_known.txt", "study/topics.txt",
             "study/chapter_lengths.txt"} <= set(shipped)
        and sum(s.startswith("screenshots/") for s in shipped) == 14 and "fonts/OpenDyslexic-Regular.otf" in shipped, len(shipped))
R.check("no translation that was taken out is shipped",
        not {"pt_nvi", "pt_acf", "pt_aa", "zh_ncv", "fi_pr", "fr_apee", "de_schlachter", "ko_ko",
             "zh_cuv", "ro_cornilescu"} & {a for a, _, _ in translations})

# Hand-edited index.json and book_names.json: saved in ANSI, with a byte order mark or in the
# wrong shape, they are read or skipped, and the app still starts
import paths
edit_dir = tempfile.mkdtemp(prefix="bw-index-")
def index_from(raw):
    with open(os.path.join(edit_dir, "index.json"), "wb") as f:
        f.write(raw)
    saved = bl._BIBLES_DIR, bl._INDEX
    bl._BIBLES_DIR, bl._INDEX = edit_dir, None
    try:
        return bl._get_index()
    finally:
        bl._BIBLES_DIR, bl._INDEX = saved
ansi = '[{"language": "Português", "versions": [{"name": "Almeida", "abbreviation": "pt_x"}]}]'
R.check("an index.json saved in ANSI keeps its accented names",
        index_from(ansi.encode("cp1252"))[0]["language"] == "Português")
R.check("an index.json with a byte order mark is read",
        index_from(b"\xef\xbb\xbf" + ansi.encode("utf-8"))[0]["versions"][0]["abbreviation"] == "pt_x")
R.check("an index.json that is not a list is ignored", index_from(b'{"a": 1}') == [])
R.check("entries of the wrong shape in index.json are skipped",
        index_from(b'[5, {"versions": [7]}, {"language": "X", "versions": [{"abbreviation": "x_y"}]}]')
        == [{"versions": []}, {"language": "X", "versions": [{"abbreviation": "x_y"}]}])
with open(os.path.join(edit_dir, "book_names.json"), "wb") as f:
    f.write(b'\xef\xbb\xbf{"names": {"x": ["A"]}}')
saved = bl._BIBLES_DIR, bl._BOOK_NAMES
bl._BIBLES_DIR, bl._BOOK_NAMES = edit_dir, None
try:
    R.check("a book_names.json with a byte order mark is read", bl._get_book_names() == {"names": {"x": ["A"]}})
finally:
    bl._BIBLES_DIR, bl._BOOK_NAMES = saved
shutil.rmtree(edit_dir, ignore_errors=True)

# Settings are replaced in one step: a write that fails midway leaves the old file whole
save_dir = tempfile.mkdtemp(prefix="bw-save-")
setting = os.path.join(save_dir, "mode.txt")
paths.write_text(setting, "daily")
try:
    paths.write_text(setting, "random" + "\udc80")  # can't be encoded: fails partway through writing
except UnicodeEncodeError:
    pass
with open(setting, encoding="utf-8") as f:
    R.check("a failed save keeps the old setting", f.read() == "daily")
R.check("a failed save leaves no temporary file", os.listdir(save_dir) == ["mode.txt"], os.listdir(save_dir))
# Another program has the file open (a backup tool, a viewer): the save still happens
import threading
holder = open(setting, "r")
threading.Timer(0.3, holder.close).start()
paths.write_text(setting, "hourly")  # let go after 0.3 s: replaced in one step once it is free
with open(setting, encoding="utf-8") as f:
    R.check("a file held open for a moment is still saved", f.read() == "hourly")
holder = open(setting, "r")
paths.write_text(setting, "random")  # held throughout: written in place rather than lost
holder.close()
with open(setting, encoding="utf-8") as f:
    R.check("a file held open throughout is written in place", f.read() == "random")
R.check("...leaving no temporary file", os.listdir(save_dir) == ["mode.txt"], os.listdir(save_dir))
shutil.rmtree(save_dir, ignore_errors=True)

# A verse that is only markup (another numbering's verse number, as in one Finnish file) never
# shows as an empty passage, and adds nothing inside one
chapter = {"4": "Who hath wrought", "5": "(H40:19)", "6": " (H40:20) ", "7": "So the carpenter"}
nums = [4, 5, 6, 7]
R.check("a passage never starts on a verse that is only markup",
        bl._passage_that_fits("Isaiah", 41, chapter, 1, 1, nums, "fi_x", None) == ("Isaiah 41:7", "So the carpenter"),
        bl._passage_that_fits("Isaiah", 41, chapter, 1, 1, nums, "fi_x", None))
R.check("verses that are only markup add nothing to a passage",
        bl._passage_that_fits("Isaiah", 41, chapter, 0, 2, nums, "fi_x", None) == ("Isaiah 41:4-6", "Who hath wrought"),
        bl._passage_that_fits("Isaiah", 41, chapter, 0, 2, nums, "fi_x", None))

# Favorites saved in ANSI by an editor are read, not set aside as damaged
import verses as vs
fav_dir = tempfile.mkdtemp(prefix="bw-fav-")
fav_path = os.path.join(fav_dir, "favorites.json")
with open(fav_path, "wb") as f:
    f.write('[{"ref": "João 3:16", "text": "Porque Deus amou", "translation": "pt_almeida", "at": ""}]'.encode("cp1252"))
fav = vs.VerseList(fav_path)
R.check("favorites saved in ANSI are read", [e["ref"] for e in fav.entries] == ["João 3:16"]
        and os.listdir(fav_dir) == ["favorites.json"], (fav.entries, os.listdir(fav_dir)))
shutil.rmtree(fav_dir, ignore_errors=True)

R.finish()
