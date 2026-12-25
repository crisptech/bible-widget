"""Your notes and highlights, in notes.json. They belong to a verse, not to a Bible: each is kept
under the number the verse has in the KJV, so it shows in every Bible, also in one that counts
differently. A verse the KJV does not have is kept under its own Bible."""

import datetime
import paths
import versification
from verses import SafeList

COLORS = ("yellow", "green", "blue", "pink", "purple")


def verse_key(translation, book, chapter, verse):
    """What a verse of a Bible is kept under: "43.3.16" for John 3:16."""
    number = versification.book_number(translation, book)
    standard = versification.to_standard(translation, number, chapter, verse) if number else None
    if standard is None:
        return f"{translation}:{number or book}.{chapter}.{verse}"
    return "{}.{}.{}".format(number, *standard)


def find_verse(key, translation):
    """The (Bible, book name, chapter, verse) of a key: in this Bible if it has the verse, else in
    the KJV or the Bible it belongs to. None if that Bible is gone."""
    own, _, place = key.rpartition(":")
    book, chapter, verse = place.rsplit(".", 2)
    chapter, verse = int(chapter), int(verse)
    if own:
        name = versification.book_name(own, int(book)) if book.isdecimal() else book
        return (own, name, chapter, verse) if name in versification.bl.get_books(own) else None
    for abbr in (translation, versification.STANDARD):
        found = versification.from_standard(abbr, int(book), chapter, verse)
        if found:
            return (abbr, versification.book_name(abbr, int(book)), *found)
    return None


def _sort_key(entry):
    own, _, place = entry["verse"].rpartition(":")
    book, chapter, verse = place.rsplit(".", 2)
    return (0, int(book), "", int(chapter), int(verse), own) if book.isdecimal() else (1, 0, book, int(chapter), int(verse), own)


class Notes(SafeList):
    """Each entry: {"verse", "color", "note", "at"}; color "" is none, and so is note ""."""
    WHAT = "notes"

    @staticmethod
    def _safe_dir():
        return paths.SAFE_NOTES_DIR

    @staticmethod
    def _makes_sense(entry):
        if not all(isinstance(entry.get(k), str) for k in ("verse", "color", "note")):
            return False
        parts = entry["verse"].rpartition(":")[2].rsplit(".", 2)
        return len(parts) == 3 and parts[1].isdecimal() and parts[2].isdecimal() and bool(parts[0])

    @staticmethod
    def _same(a, b):
        return a["verse"] == b["verse"]

    def get(self, key):
        """(color, note) of a verse; ("", "") if it has neither."""
        entry = next((e for e in self.entries if e["verse"] == key), None)
        return (entry["color"], entry["note"]) if entry else ("", "")

    def set(self, keys, color=None, note=None):
        """Give these verses a colour or a note, or both; None leaves that one as it is. A verse left
        with neither is taken off the list. Returns whether it could be saved."""
        self._catch_up()
        for key in keys:
            old_color, old_note = self.get(key)
            entry = {"verse": key, "color": old_color if color is None else color,
                     "note": old_note if note is None else note.strip(),
                     "at": datetime.datetime.now().isoformat(timespec="seconds")}
            if (entry["color"], entry["note"]) == (old_color, old_note):
                continue
            self.entries = [e for e in self.entries if e["verse"] != key]
            if entry["color"] or entry["note"]:
                self.entries.append(entry)
        self.entries.sort(key=_sort_key)  # in Bible order
        return self._save()
