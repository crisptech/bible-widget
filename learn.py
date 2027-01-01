"""Verses to learn by heart: how far you are with each, when it comes back, and which words are blank.

A verse is practised in STEPS: read whole, then with a third of its words blank, two thirds, only the first
letters, and none at all. After that it comes back after longer and longer (DAYS). One that was not known
goes a step back. Nothing counts the days you missed: a verse that is due waits for you.
Kept like your favorites: in learn.json, with a second copy in another folder."""

import datetime
import html
import math
import re
import unicodedata
import zlib
from PySide6.QtCore import QTextBoundaryFinder
import paths
from verses import ProgressList, is_rtl

STEPS = 5  # 0 to 4: whole, a third blank, two thirds, first letters, all blank
DAYS = (1, 3, 7, 14, 30, 60)  # at step 5 it was learned and comes back after 1 day, at step 6 after 3...
LAST = STEPS + len(DAYS) - 1
FIRST_LETTERS = 3
_GOLDEN = (math.sqrt(5) - 1) / 2  # its multiples spread evenly, however many are taken
# Japanese has no spaces, and Qt gives each character for a word: a kanji goes with the kana after it instead
_KANA = re.compile("[\u3040-\u30ff]")
_JAPANESE = re.compile(r"[^\W\u3040-\u309f]+[\u3040-\u309f]*|[\u3040-\u309f]+")


def _finder_parts(kind, text):
    """[(start, end)] between the boundaries Qt finds. It counts in UTF-16, Python in characters."""
    finder = QTextBoundaryFinder(kind, text)
    bounds = [0]
    while finder.toNextBoundary() != -1:
        bounds.append(finder.position())
    if any(ord(c) > 0xffff for c in text):
        places, at = {}, 0
        for i, c in enumerate(text):
            places[at] = i
            at += 2 if ord(c) > 0xffff else 1
        places[at] = len(text)
        bounds = [places[b] for b in bounds if b in places]
    return list(zip(bounds, bounds[1:]))


def words(text):
    """[(start, end)] of each word, without the punctuation around it."""
    if _KANA.search(text):
        return [m.span() for m in _JAPANESE.finditer(text)]
    return [(a, b) for a, b in _finder_parts(QTextBoundaryFinder.Word, text) if any(c.isalnum() for c in text[a:b])]


def blanks(text, step, seed=""):
    """[(start, end)] of what is left out at this step. The same words each time for the same `seed` (the
    reference), spread over the verse, and those of one step are also left out in the next."""
    found = words(text)
    if step <= 0:
        return []
    if step == FIRST_LETTERS:
        firsts = [_finder_parts(QTextBoundaryFinder.Grapheme, text[a:b])[0][1] for a, b in found]
        return [(a + first, b) for (a, b), first in zip(found, firsts) if a + first < b]
    if step > FIRST_LETTERS:
        return found
    offset = zlib.crc32(seed.encode("utf-8")) / 2 ** 32
    order = sorted(range(len(found)), key=lambda i: (i * _GOLDEN + offset) % 1)
    return [found[i] for i in sorted(order[:math.ceil(len(found) * step / 3)])]


def blanked_html(text, step, seed=""):
    """The verse for the widget: a line in place of each blank, about as long as what belongs there."""
    out, last = [], 0
    for start, end in blanks(text, step, seed):
        out.append(html.escape(text[last:start]))
        width = sum(4 if unicodedata.east_asian_width(c) in "WF" else 2 for c in text[start:end]
                    if not unicodedata.combining(c))
        out.append("<u>" + "&nbsp;" * max(2, min(width, 24)) + "</u>")
        last = end
    out.append(html.escape(text[last:]))
    # A verse of nothing but blanks does not say by itself which way it runs
    return f'<span dir="{"rtl" if is_rtl(text) else "ltr"}">{"".join(out)}</span>'


def _is_day(value):
    try:
        return datetime.date.fromisoformat(value).isoformat() == value  # they are put in order as they are written
    except (TypeError, ValueError):
        return False


def _today():
    return datetime.date.today()


class Learning(ProgressList):
    """Each entry: {"ref", "text", "translation", "step": 0 to LAST, "due": the day it comes back, "shown":
    the day it was last on the widget or practised, or "", "at"}. Newest first."""
    WHAT = "learning"

    @staticmethod
    def _safe_dir():
        return paths.SAFE_LEARN_DIR

    @staticmethod
    def _makes_sense(entry):
        return (all(isinstance(entry.get(k), str) for k in ("ref", "text", "translation", "shown", "at"))
                and type(entry.get("step")) is int and 0 <= entry["step"] <= LAST and _is_day(entry.get("due")))

    @staticmethod
    def _same(a, b):
        return (a["ref"], a["translation"]) == (b["ref"], b["translation"])

    def entry(self, ref, translation):
        return next((e for e in self.entries if (e["ref"], e["translation"]) == (ref, translation)), None)

    def start(self, ref, text, translation):
        """Put a verse on the list, or leave it where it is if it is there. Returns its entry."""
        self._catch_up()
        entry = self.entry(ref, translation)
        if entry is None:
            today = _today().isoformat()
            entry = {"ref": ref, "text": text, "translation": translation, "step": 0, "due": today, "shown": today, "at": ""}
            self.entries.insert(0, entry)
            self._changed(entry)
            self._save()
        return entry

    def remove(self, ref, translation):
        self._catch_up()
        return super().remove(ref, translation)

    @staticmethod
    def is_due(entry):
        # A day further off than any can be was set while the PC's clock was wrong
        due = datetime.date.fromisoformat(entry["due"])
        return due <= _today() or due > _today() + datetime.timedelta(days=DAYS[-1])

    def due(self):
        """Those to practise today, the one that has waited longest first."""
        return sorted(filter(self.is_due, self.entries), key=lambda e: (e["due"], e["at"]))

    def for_widget(self):
        """The next one that is due and was not on the widget or practised today, or None."""
        today = _today().isoformat()
        return next((e for e in self.due() if e["shown"] != today), None)

    def was_shown(self, entry):
        entry["shown"] = _today().isoformat()
        self._changed(entry)
        return self._save()

    def answer(self, entry, knew):
        """Go a step on, or a step back. Practising before the day has come does not put it off further."""
        self._catch_up()
        before = entry["step"]
        if not knew:
            entry["step"] = max(0, before - 1)
            days = 0 if entry["step"] < STEPS else 1
        elif self.is_due(entry):
            entry["step"] = min(LAST, before + 1)
            days = 0 if entry["step"] < STEPS else DAYS[entry["step"] - STEPS]
        else:
            days = None
        if days is not None:
            entry["due"] = (_today() + datetime.timedelta(days=days)).isoformat()
        entry["shown"] = _today().isoformat()
        self._changed(entry)
        return self._save()
