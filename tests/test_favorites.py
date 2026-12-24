"""Favorites are only ever erased by you: they come back after their file or the whole folder is
deleted, damaged or locked, after the app is unzipped somewhere new, and after a rebuild."""
import os
import json
import shutil
import tempfile
from support import Results, TMP, ROOT, app, isolate_widget

R = Results()
ac = isolate_widget()
qt = app()
import paths
import verses as vs

LIST = getattr(vs, "Favorites", vs.VerseList)  # VerseList up to 2.3.0
SAFE = os.path.join(TMP, "safe")
REFS = ["Psalms 23:1", "John 3:16", "Romans 8:28"]


def fresh():
    """No saved copies from an earlier check, and a new folder for the app."""
    shutil.rmtree(SAFE, ignore_errors=True)
    paths.SAFE_DIR = SAFE
    return new_folder()


def new_folder():
    return tempfile.mkdtemp(prefix="app-", dir=TMP)


def start(folder, **more):
    """What the app's favorites are when it starts from `folder`."""
    paths.DATA_DIR = folder
    return LIST(os.path.join(folder, "favorites.json"), **more)


def lose(folder):
    """Something other than the app deletes the file."""
    if os.path.exists(os.path.join(folder, "favorites.json")):
        os.remove(os.path.join(folder, "favorites.json"))


def refs(favorites):
    return [e["ref"] for e in favorites.entries]


def filled(folder):
    favorites = start(folder)
    for ref in reversed(REFS):
        favorites.add(ref, "text of " + ref, "en_kjv")
    return favorites


def on_disk(folder):
    with open(os.path.join(folder, "favorites.json"), encoding="utf-8") as f:
        return [e["ref"] for e in json.load(f)]


# ----- Lost without your doing: they come back -----
d = fresh(); filled(d)
R.check("saved and read back", refs(start(d)) == REFS)
lose(d)
R.check("file deleted: favorites come back", refs(start(d)) == REFS, refs(start(d)))
R.check("and their file is there again", os.path.exists(os.path.join(d, "favorites.json")) and on_disk(d) == REFS)

d = fresh(); filled(d); shutil.rmtree(d); os.mkdir(d)
R.check("folder deleted and made again: favorites come back", refs(start(d)) == REFS)

d = fresh(); filled(d); shutil.rmtree(d); d = new_folder()
R.check("a new version in another folder has them", refs(start(d)) == REFS)

for name, content in (("empty", ""), ("cut off", '[{"ref": "John 3:16", "te'), ("not a list", '{"a": 1}'), ("zeros", "\0" * 200)):
    d = fresh(); filled(d)
    with open(os.path.join(d, "favorites.json"), "w", encoding="utf-8") as f:
        f.write(content)
    favorites = start(d)
    R.check(f"{name} file: favorites come back", refs(favorites) == REFS, refs(favorites))
    R.check(f"{name} file: the damaged one is kept", any(".damaged-" in n for n in os.listdir(d)))
    favorites.add("Genesis 1:1", "new", "en_kjv")
    R.check(f"{name} file: adding one keeps the rest", refs(start(d)) == ["Genesis 1:1"] + REFS)

d = fresh(); filled(d)
with open(os.path.join(d, "favorites.json"), "w", encoding="utf-8") as f:
    f.write("[]")
R.check("emptied by another program: favorites come back", refs(start(d)) == REFS)

d = fresh(); filled(d)
path = os.path.join(d, "favorites.json")
with open(path, encoding="utf-8") as f:
    data = json.load(f)
data[1]["ref"] = None
with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f)
R.check("one damaged entry: it comes back, in its place", refs(start(d)) == REFS, refs(start(d)))
R.check("one damaged entry: the file as it was is kept", any(".damaged-" in n for n in os.listdir(d)))

# ----- Erased by you: they stay erased -----
d = fresh(); filled(d).remove("John 3:16", "en_kjv")
left = ["Psalms 23:1", "Romans 8:28"]
R.check("a removed favorite stays removed", refs(start(d)) == left)
lose(d)
R.check("also after the file is lost", refs(start(d)) == left)
favorites = start(d)
for ref in left:
    favorites.remove(ref, "en_kjv")
R.check("all removed: none come back", refs(start(d)) == [])
lose(d)
R.check("all removed, then the file is lost: none come back", refs(start(d)) == [])
R.check("all removed: a new folder starts empty", refs(start(new_folder())) == [])

# ----- Two copies of the app keep their own lists -----
a = fresh(); filled(a); b = new_folder(); start(b).add("Genesis 1:1", "x", "en_kjv")
start(b).remove("John 3:16", "en_kjv")
R.check("the other copy's list is untouched", refs(start(a)) == REFS, refs(start(a)))
lose(a); lose(b)
R.check("each gets its own list back", refs(start(a)) == REFS and refs(start(b)) == ["Genesis 1:1", "Psalms 23:1", "Romans 8:28"],
        (refs(start(a)), refs(start(b))))

a = fresh(); filled(a); b = new_folder(); start(b)  # b starts with a's, and changes nothing
start(a).add("Genesis 1:1", "x", "en_kjv"); lose(b)
R.check("a list taken over is protected from the start", refs(start(b)) == REFS, refs(start(b)))

# ----- Favorites from before this protection -----
d = fresh()
with open(os.path.join(d, "favorites.json"), "w", encoding="utf-8") as f:
    json.dump([{"ref": r, "text": "t", "translation": "en_kjv", "at": "2026-11-20T10:00:00"} for r in REFS], f)
start(d); lose(d)
R.check("older favorites are protected from the first start", refs(start(d)) == REFS)
d = fresh(); start(d)
R.check("no favorites yet: no files made", os.listdir(d) == [] and not os.path.exists(SAFE))

# ----- The second copy can't be read or written -----
d = fresh(); filled(d)
for n in os.listdir(SAFE) if os.path.isdir(SAFE) else ():
    with open(os.path.join(SAFE, n), "w") as f:
        f.write("broken")
R.check("second copy damaged: favorites stay", refs(start(d)) == REFS)
lose(d)
R.check("and it was made again", refs(start(d)) == REFS)
d = fresh()
with open(SAFE, "w") as f:  # a file where the folder should be
    f.write("")
filled(d)
R.check("no second copy possible: favorites still save", refs(start(d)) == REFS)
os.remove(SAFE)

# ----- A save that fails is not kept quiet -----
d = fresh(); told = []
try:
    favorites = start(d, on_failed=lambda: told.append(1))
except TypeError:
    favorites = start(d)
favorites.add("John 3:16", "x", "en_kjv")
R.check("a save that works says nothing", told == [])
real_write, target = paths.write_text, os.path.join(d, "favorites.json")


def full_disk(path, *a, **k):
    if path == target:
        raise OSError(28, "No space left on device")
    return real_write(path, *a, **k)


paths.write_text = full_disk
favorites.add("Psalms 23:1", "x", "en_kjv")
paths.write_text = real_write
R.check("a failed save is reported", told == [1], told)
R.check("and the favorite is not lost", refs(start(d)) == ["Psalms 23:1", "John 3:16"], refs(start(d)))

# ----- In the app itself -----
d = fresh(); paths.DATA_DIR = d
w = ac.AppController(); qt.processEvents()
ref, text, abbr = w.current()
w.toggle_favorite()
lose(d)
w2 = ac.AppController(); qt.processEvents()
R.check("app: a favorite survives its file being deleted", w2.favorites.contains(ref, abbr))
toasts = []; w2._notify = lambda message, on_click=None: toasts.append(message)
target = os.path.join(d, "favorites.json"); paths.write_text = full_disk
w2.toggle_favorite(("John 3:16", "x", "en_kjv"))
paths.write_text = real_write
R.check("app: a failed save shows a notification", len(toasts) == 1, toasts)

# ----- Locked by another program while the app starts -----
for protected in (True, False):  # with a second copy, and at the first start of this version
    d = fresh(); filled(d)
    if not protected:
        shutil.rmtree(SAFE)
    real_read, target = paths.read_json, os.path.join(d, "favorites.json")

    def locked(path):
        if path == target:
            raise PermissionError(13, "in use")
        return real_read(path)

    paths.read_json = locked
    favorites = start(d)
    R.check(f"locked file, second copy {protected}: shown", refs(favorites) == (REFS if protected else []), refs(favorites))
    R.check("and the file is left alone", on_disk(d) == REFS)
    paths.read_json = real_read
    favorites.add("Genesis 1:1", "x", "en_kjv")
    R.check(f"locked file, second copy {protected}: adding one keeps the rest", on_disk(d) == ["Genesis 1:1"] + REFS, on_disk(d))
    favorites.remove("John 3:16", "en_kjv")
    R.check("and removing still works", refs(start(d)) == ["Genesis 1:1", "Psalms 23:1", "Romans 8:28"], refs(start(d)))

# ----- Building the app again -----
import build
dist = tempfile.mkdtemp(prefix="dist-", dir=TMP)
built = os.path.join(dist, "BibleWidget")


def put(rel, text):
    os.makedirs(os.path.dirname(os.path.join(built, rel)), exist_ok=True)
    with open(os.path.join(built, rel), "w") as f:
        f.write(text)


def rebuild():
    """Clear the last build as build.py does; returns the files that are left."""
    if hasattr(build, "clear_build"):
        build.clear_build(built)
    else:
        shutil.rmtree(built, ignore_errors=True)  # up to 2.3.0
    return sorted(os.path.relpath(os.path.join(p, f), dist).replace(os.sep, "/").split("/", 1)[1]
                  for p, _, files in os.walk(dist) for f in files)


for name in ("BibleWidget.exe", "bibles/en_kjv.json", "_internal/a.dll"):
    put(name, name)
build.write_manifest(built)
R.check("a rebuild with nothing of yours leaves nothing", rebuild() == [] and os.listdir(dist) == [])
for name in ("BibleWidget.exe", "bibles/en_kjv.json", "_internal/a.dll"):
    put(name, name)
build.write_manifest(built)
put("favorites.json", "[1]"); put("bibles/mine.json", "{}"); put("bibles/en_kjv.json", "edited")
kept = rebuild()
R.check("a rebuild keeps files that are yours", kept == ["bibles/en_kjv.json", "bibles/mine.json", "favorites.json"], kept)
R.check("and clears the old build", not os.path.exists(built))
put("BibleWidget.exe", "x"); put("_internal/a.dll", "x"); put("favorites.json", "[2]")  # a build that was cut short
R.check("also after an unfinished build", rebuild().count("favorites.json") == 2 and not os.path.exists(built))

R.finish()
