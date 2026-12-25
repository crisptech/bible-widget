"""Notes and highlights: kept per verse, shown in every Bible, and erased only by the user."""
import json
import os
import shutil
import tempfile

from support import Results, TMP, isolate_widget

isolate_widget()
import paths
import notes
from notes import Notes, find_verse, verse_key

R = Results()
SAFE = os.path.join(TMP, "notes-safe")
paths.SAFE_NOTES_DIR = SAFE


def fresh(name):
    paths.DATA_DIR = tempfile.mkdtemp(dir=TMP, prefix=name)
    return paths.DATA_DIR


def opened(folder, **more):
    paths.DATA_DIR = folder
    return Notes(os.path.join(folder, "notes.json"), **more)


# ----- One verse, every Bible -----
john = verse_key("en_kjv", "John", 3, 16)
R.check("a verse's key", john == "43.3.16", john)
R.check("the same verse in Spanish", verse_key("es_rvr", "Juan", 3, 16) == john)
psalm = verse_key("en_kjv", "Psalms", 23, 1)
vulgate = find_verse(psalm, "la_vulgate")
R.check("Psalm 23 is found as 22 in the Vulgate", vulgate[0] == "la_vulgate" and vulgate[2:] == (22, 1), vulgate)
R.check("and leads back to the same note", verse_key("la_vulgate", *vulgate[1:]) == psalm)
R.check("a verse this Bible lacks opens in the KJV", find_verse("40.17.21", "en_asv") == ("en_kjv", "Matthew", 17, 21),
        find_verse("40.17.21", "en_asv"))
esther = verse_key("la_vulgate", vulgate and notes.versification.book_name("la_vulgate", 17), 13, 2)
R.check("a verse the KJV lacks stays with its Bible", esther == "la_vulgate:17.13.2", esther)
R.check("and is found there from any Bible", find_verse(esther, "en_kjv")[0] == "la_vulgate" and find_verse(esther, "en_kjv")[2:] == (13, 2))
R.check("a key from a Bible that is gone", find_verse("xx_gone:My Book.1.2", "en_kjv") is None)

# ----- Changing them -----
d = fresh("a")
n = opened(d)
R.check("nothing at first", n.entries == [] and n.get(john) == ("", ""))
R.check("no file until something is written", not os.path.exists(os.path.join(d, "notes.json")))
R.check("a highlight is saved", n.set([psalm, john], color="blue") is True)
n.set([john], note="  For God so loved  ")
R.check("a note keeps the highlight", n.get(john) == ("blue", "For God so loved"), n.get(john))
R.check("in Bible order", [e["verse"] for e in n.entries] == [psalm, john])
R.check("read back the same", opened(d).entries == n.entries)
n.set([psalm], color="")
R.check("without colour or note it is off the list", [e["verse"] for e in n.entries] == [john])
R.check("and stays off after a restart", [e["verse"] for e in opened(d).entries] == [john])
before = open(os.path.join(d, "notes.json"), encoding="utf-8").read()
n.set([john], color="blue")
R.check("the same colour again changes nothing", open(os.path.join(d, "notes.json"), encoding="utf-8").read() == before)
n.set(["1.1.1", "la_vulgate:17.13.2", "en_mine:My Book.1.1"], color="green")
R.check("verses of other Bibles sort too", [e["verse"] for e in n.entries] ==
        ["1.1.1", "la_vulgate:17.13.2", john, "en_mine:My Book.1.1"], [e["verse"] for e in n.entries])
n.set(["la_vulgate:17.13.2", "en_mine:My Book.1.1"], color="")

# ----- Only you erase them -----
kept = [e["verse"] for e in n.entries]
os.remove(os.path.join(d, "notes.json"))
R.check("a deleted file is put back", [e["verse"] for e in opened(d).entries] == kept)
with open(os.path.join(d, "notes.json"), "w", encoding="utf-8") as f:
    f.write("{broken")
R.check("a damaged file is put back", [e["verse"] for e in opened(d).entries] == kept)
R.check("and the damaged one is kept", any(x.startswith("notes.json.damaged-") for x in os.listdir(d)))
with open(os.path.join(d, "notes.json"), "w", encoding="utf-8") as f:
    json.dump([{"verse": "1.1", "color": "blue", "note": ""}, {"verse": 5}, "x", {"verse": ".1.1", "color": "", "note": "a"}], f)
R.check("entries that make no sense are left out", [e["verse"] for e in opened(d).entries] == kept)
shutil.rmtree(d)
os.makedirs(d)
R.check("a deleted folder gets them back", [e["verse"] for e in opened(d).entries] == kept)
new = opened(fresh("b"))
R.check("a new version in another folder starts with them", [e["verse"] for e in new.entries] == kept)
new.set([john], color="", note="")
R.check("erasing in the app does erase", [e["verse"] for e in opened(new.path and os.path.dirname(new.path)).entries] == ["1.1.1"])

# ----- Favorites and notes do not get in each other's way -----
from verses import Favorites
paths.SAFE_DIR = os.path.join(TMP, "favorites-safe")
folder = fresh("c")
f = Favorites(os.path.join(folder, "favorites.json"))
f.add("John 3:16", "For God", "en_kjv")
m = opened(folder)
m.set([john], note="x")
R.check("nothing set aside as damaged", not [x for d in (paths.SAFE_DIR, folder) for x in os.listdir(d) if "damaged" in x],
        os.listdir(folder))

# ----- A disk that is full -----
failed = []
q = opened(fresh("e"), on_failed=lambda: failed.append(1))
real = paths.write_text


def full(*a, **k):
    raise OSError(28, "No space left on device")


paths.write_text = full
R.check("a note that can't be saved says so", q.set([john], note="y") is False and failed == [1], failed)
paths.write_text = real
R.finish()
