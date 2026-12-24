"""settings.json: bringing in the text files of 2.1.0 and older (which are only read), values that
make no sense, damaged and locked files, and where an installed copy keeps your files."""
import os
import sys
import json
import hashlib
import itertools
import tempfile
import subprocess
from support import Results, TMP, ROOT, app, isolate_widget

R = Results()
ac = isolate_widget()
app()
import paths
import settings
import colors
import verses
from settings import Settings
from PySide6.QtGui import QColor

OLD = {"translation.txt": ("de_luther", {"translation": "de_luther"}),
       "language.txt": ("de", {"language": "de"}),
       "mode.txt": ("daily", {"mode": "daily"}),
       "corner.txt": ("bl\nMSI@0,0\noff\n-120,340", {"corner": "bl", "screen": "MSI@0,0", "snap": False,
                                                    "free_position": [-120, 340]}),
       "colors.txt": ("# my colours\ntext=#ff112233\nbackdrop=#cc000000\n",
                      {"colors": {"text": "#ff112233", "backdrop": "#cc000000"}}),
       "updates.txt": ("auto=off\nskip=v9.9.9\n", {"auto_update": False, "skip_version": "v9.9.9"})}


def folder():
    return tempfile.mkdtemp(dir=TMP)


def values(s):
    return {name: getattr(s, name) for name in settings.FIELDS}


def write(d, name, content):
    with open(os.path.join(d, name), "wb") as f:
        f.write(content if isinstance(content, bytes) else content.encode("utf-8"))


def state(d, names):
    return {n: (hashlib.sha256(open(os.path.join(d, n), "rb").read()).hexdigest(), os.path.getmtime(os.path.join(d, n)))
            for n in names}


def load(d):
    return Settings(os.path.join(d, "settings.json"))


defaults = values(load(folder()))
R.check("a first start has the defaults, and writes no file", defaults["translation"] == "random"
        and defaults["mode"] == "hourly" and defaults["snap"] is True, defaults)

# ----- Every combination of the old files -----
wrong, touched, again = [], [], []
combinations = [c for n in range(1, 7) for c in itertools.combinations(OLD, n)]
for names in combinations:
    d = folder()
    want = dict(defaults)
    for name in names:
        write(d, name, OLD[name][0])
        want.update(OLD[name][1])
    before = state(d, names)
    if values(load(d)) != want:
        wrong.append(names)
    if state(d, names) != before:
        touched.append(names)
    if not os.path.exists(os.path.join(d, "settings.json")) or values(load(d)) != want:
        again.append(names)
R.check("all 63 combinations of old settings files are brought in", len(combinations) == 63 and not wrong, wrong[:3])
R.check("...leaving every old file as it was", not touched, touched[:3])
R.check("...and settings.json gives the same settings at the next start", not again, again[:3])
d = folder()
write(d, "mode.txt", "daily")
s = load(d); s.mode = "random"; s.save()
R.check("once there is a settings.json, the old files are not read again", load(d).mode == "random")

# As people may have saved them: a byte order mark, spaces, capitals, ANSI
d = folder()
for name, content in (("language.txt", b"\xef\xbb\xbfde"), ("mode.txt", b"\xef\xbb\xbfdaily\r\n"),
                      ("translation.txt", b"\xef\xbb\xbfde_luther"), ("corner.txt", b"\xef\xbb\xbfbl\r\n\r\non"),
                      ("updates.txt", b"\xef\xbb\xbfauto = Off\n"),
                      ("colors.txt", "# Farbe für den Text\ntext = #ff445566\n".encode("cp1252"))):
    write(d, name, content)
s = load(d)
R.check("old files with a byte order mark, spaces, capitals or ANSI text are read",
        (s.language, s.mode, s.translation, s.corner, s.auto_update, s.colors)
        == ("de", "daily", "de_luther", "bl", False, {"text": "#ff445566"}), values(s))
real_ansi, paths._ANSI = paths._ANSI, "cp932"  # what "mbcs" is on Japanese Windows
try:
    d = folder()
    write(d, "colors.txt", b"# note \x81\ntext=#ff445566\n")
    write(d, "updates.txt", b"# \x81\nauto=off\n")
    s = load(d)
    R.check("...also with a byte Japanese Windows can't read", (s.colors, s.auto_update) == ({"text": "#ff445566"}, False),
            values(s))
finally:
    paths._ANSI = real_ansi
d = folder()
write(d, "corner.txt", "tl\n\noff\n99999999999,5")
write(d, "mode.txt", "sometimes")
s = load(d)
R.check("an impossible position or mode is left out, the rest is brought in",
        (s.corner, s.snap, s.free_position, s.mode) == ("tl", False, None, "hourly"), values(s))

# ----- A settings.json edited by hand -----
d = folder()
write(d, "settings.json", json.dumps({"translation": 5, "language": "de", "mode": ["x"], "corner": "middle", "snap": "yes",
                                      "free_position": [1, 2, 3], "colors": {"text": "#ff112233"}, "from_the_future": [1]}))
s = load(d)
R.check("values that make no sense become the default, each on its own",
        values(s) == {**defaults, "language": "de", "colors": {"text": "#ff112233"}}, values(s))
s.save()
R.check("a setting this version doesn't know is kept", json.load(open(os.path.join(d, "settings.json"), encoding="utf-8"))
        ["from_the_future"] == [1])
for name, content in (("cut off", '{"language": "de", "mo'), ("a list", "[1, 2]"), ("empty", "")):
    d = folder()
    write(d, "settings.json", content)
    write(d, "mode.txt", "daily")
    s = load(d); s.language = "fr"; s.save()
    kept = [n for n in os.listdir(d) if n.startswith("settings.json.damaged-")]
    R.check(f"a damaged settings.json ({name}) is kept aside, and the app starts", len(kept) == 1
            and open(os.path.join(d, kept[0]), encoding="utf-8").read() == content
            and (load(d).language, load(d).mode) == ("fr", "daily"), os.listdir(d))

# ----- A file another program holds open when the app starts is never replaced by an empty one -----
if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    saved = json.dumps([{"ref": "John 3:16", "text": "For God", "translation": "en_kjv", "at": ""}])
    d = folder()
    path = os.path.join(d, "favorites.json")
    write(d, "favorites.json", saved)
    write(d, "settings.json", '{"language": "de"}')
    handles = [k32.CreateFileW(os.path.join(d, n), 0x80000000, 0, None, 3, 0x80, None)  # shared with nobody
               for n in ("favorites.json", "settings.json")]
    favorites, s = verses.VerseList(path), load(d)
    favorites.add("Psalm 23:1", "The LORD is my shepherd", "en_kjv")
    s.save()
    for h in handles:
        k32.CloseHandle(h)
    R.check("favorites and settings held open at the start are not overwritten", open(path, encoding="utf-8").read() == saved
            and open(os.path.join(d, "settings.json"), encoding="utf-8").read() == '{"language": "de"}', os.listdir(d))
    favorites.add("Psalm 23:2", "He maketh me", "en_kjv")
    kept = [n for n in os.listdir(d) if n.startswith("favorites.json.damaged-")]
    R.check("...and once let go, they are kept aside before the new ones are saved", len(kept) == 1
            and open(os.path.join(d, kept[0]), encoding="utf-8").read() == saved
            and len(json.load(open(path, encoding="utf-8"))) == 2, os.listdir(d))

# ----- Colours -----
colors.set_color("text", QColor("#80112233"))
R.check("a colour is saved with its transparency", Settings().colors == {"text": "#80112233"}, Settings().colors)
R.check("...and read back", colors.get_colors()["text"] == QColor("#80112233")
        and colors.get_colors()["shadow"] == colors.DEFAULT_COLORS["shadow"])
colors.reset_colors(["text"])
R.check("a reset colour is the default again", colors.get_colors()["text"] == colors.DEFAULT_COLORS["text"]
        and Settings().colors == {})

# ----- Translations taken out in 2.1.0 -----
usable = ac.AppController._usable_translation
got = {old: usable(old) for old in ("pt_nvi", "fi_pr", "ko_ko", "zh_cuv", "ro_cornilescu", "en_kjv", "random", "no_such")}
R.check("a saved translation taken out in 2.1.0 becomes its replacement", got == {
    "pt_nvi": "pt_almeida", "fi_pr": "fi_finnish", "en_kjv": "en_kjv", "random": None, "no_such": None,
    "ko_ko": None, "zh_cuv": None, "ro_cornilescu": None}, got)  # no free Bible in that language: any Bible

# ----- An installed copy keeps your files, and Bibles you add, apart from the program -----
program, local = folder(), folder()
for name in os.listdir(ROOT):
    if name.endswith(".py"):
        write(program, name, open(os.path.join(ROOT, name), "rb").read())
write(program, "installed.txt", "")
os.makedirs(os.path.join(program, "bibles"))
write(program, "bibles/index.json", '[{"language": "English", "versions": [{"name": "Shipped", "abbreviation": "en_kjv"}]}]')
write(program, "bibles/en_kjv.json", '{"Genesis": {"1": {"1": "In the beginning"}}}')
yours = os.path.join(local, "Bible Widget", "bibles")
os.makedirs(yours)
write(yours, "index.json", '[{"language": "Test", "versions": [{"name": "My Bible", "abbreviation": "my_bible"}]}]')
write(yours, "my_bible.json", '{"Genesis": {"1": {"1": "Mine"}}}')
code = ("import paths, bible_loader as bl, json; print(json.dumps([paths.DATA_DIR, paths.data_path('settings.json'), "
        "[t[1] for t in bl.get_available_translations()], bl.get_random_passage('my_bible')[1]]))")
out = subprocess.run([sys.executable, "-B", "-c", code], cwd=program, env=dict(os.environ, LOCALAPPDATA=local),
                     capture_output=True, text=True)
data = os.path.join(local, "Bible Widget")
R.check("an installed copy keeps your files in the local app data folder, and finds a Bible you add there",
        out.returncode == 0 and json.loads(out.stdout) == [data, os.path.join(data, "settings.json"),
                                                           ["Shipped", "My Bible"], "Mine"], out.stdout + out.stderr[-600:])
R.check("...while from source or the zip they stay next to the app", paths._data_dir(ROOT) == ROOT)
R.finish()
