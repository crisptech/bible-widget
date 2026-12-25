"""Reading plans: which chapters belong to which day, and how far you are.

The days are worked out from the length of each chapter in words (study/chapter_lengths.txt, from the
KJV), so that each takes about as long as the next. Chapters are (book 1 to 66, chapter) in KJV numbers;
where one is in another Bible is asked of versification.

Days are counted by what you read, not by the calendar: a day you miss is waiting for you the next.
Progress is kept like your favorites: in plan.json, with a second copy in another folder."""

import datetime
import logging
import paths
import versification
from verses import SafeList

WORDS_A_MINUTE = 200
TITLE_VERSES = 3  # a chapter that starts within these of a Bible's own chapter is that chapter
OLD, NEW = range(1, 40), range(40, 67)
# (id, name, days, the parts read side by side)
PLANS = (("year", "The Bible in a Year", 365, (range(1, 67),)),
         ("both", "Old and New Testament Together", 365, (OLD, NEW)),
         ("new", "The New Testament in 90 Days", 90, (NEW,)),
         ("gospels", "The Four Gospels in 30 Days", 30, (range(40, 44),)),
         ("wisdom", "Psalms and Proverbs in a Month", 31, ((19,), (20,))))
NAMES = {plan: name for plan, name, _, _ in PLANS}

_lengths = None  # one list for each book: (words, verses) of each of its chapters
_days = {}


def _chapter_lengths():
    global _lengths
    if _lengths is None:
        try:
            with open(paths.app_path("study", "chapter_lengths.txt"), encoding="ascii") as f:
                _lengths = [[tuple(map(int, c.split("/"))) for c in line.split()] for line in f if line.strip()]
        except (OSError, ValueError) as e:
            logging.getLogger("bible_widget").warning("Could not read study/chapter_lengths.txt: %s", e)
            _lengths = []
    return _lengths


def days(plan):
    """[[(book, chapter)]]: what to read on each day of a plan."""
    if plan not in _days:
        _, _, count, parts = next(p for p in PLANS if p[0] == plan)
        _days[plan] = _divide(count, parts) if _chapter_lengths() else []
    return _days[plan]


def _divide(count, parts):
    chapters = []  # (how far into its part, part, book, chapter, words)
    for number, books in enumerate(parts):
        inside = [(book, chapter, words) for book in books
                  for chapter, (words, _) in enumerate(_chapter_lengths()[book - 1], start=1)]
        total, before = sum(words for _, _, words in inside), 0
        for book, chapter, words in inside:
            chapters.append(((before + words / 2) / total, number, book, chapter, words))
            before += words
    chapters.sort()  # the parts run side by side, each at its own pace, and end together
    total = sum(c[-1] for c in chapters)
    result, start, read = [], 0, 0
    for day in range(1, count + 1):
        end = start + 1  # never a day without a chapter
        read += chapters[start][-1]
        # One more chapter if that ends the day closer to where it should end, and leaves enough for the rest
        while end < len(chapters) - (count - day) and (
                day == count or abs(read + chapters[end][-1] - total * day / count) <= abs(read - total * day / count)):
            read += chapters[end][-1]
            end += 1
        result.append([(book, chapter) for _, _, book, chapter, _ in sorted(chapters[start:end], key=lambda c: c[1:4])])
        start = end
    return result


def minutes(plan):
    """About how long a day of the plan takes to read."""
    chapters = [c for day in days(plan) for c in day]
    words = sum(_chapter_lengths()[book - 1][chapter - 1][0] for book, chapter in chapters)
    return max(1, round(words / max(1, len(days(plan))) / WORDS_A_MINUTE))


def place(chapter, translation):
    """Where a chapter starts in a Bible: (book name, chapter, verse), or None if it lacks it. Where it is
    spread over two chapters, the one with most of it: Revelation 13 is not at 12:18, its first verse."""
    book, number = chapter
    found = [versification.from_standard(translation, book, number, verse)
             for verse in range(1, _chapter_lengths()[book - 1][number - 1][1] + 1)]
    chapters = [place[0] for place in found if place]
    if not chapters:
        return None
    most = max(chapters, key=chapters.count)
    return versification.book_name(translation, book), most, min(p[1] for p in found if p and p[0] == most)


def label(chapter, translation):
    """"Genesis 1"; or "Maleachi 3:19" where a chapter begins in the middle of one in this Bible."""
    found = place(chapter, translation) or place(chapter, versification.STANDARD)
    name, number, verse = found
    return f"{name} {number}" if verse <= TITLE_VERSES else f"{name} {number}:{verse}"


def _key(chapter):
    return "{}.{}".format(*chapter)


class Progress(SafeList):
    """Each entry: {"plan", "read": ["1.1", ...], "active", "finished": the last day on which a day of the
    plan was finished, as 2027-01-31, "at"}. One plan is active at a time; the others keep their place."""
    WHAT = "plans"

    @staticmethod
    def _safe_dir():
        return paths.SAFE_PLANS_DIR

    @staticmethod
    def _makes_sense(entry):
        return (isinstance(entry.get("plan"), str) and isinstance(entry.get("read"), list)
                and all(isinstance(c, str) for c in entry["read"])
                and isinstance(entry.get("active"), bool) and isinstance(entry.get("finished"), str)
                and isinstance(entry.get("at"), str))

    @staticmethod
    def _same(a, b):
        return a["plan"] == b["plan"]

    def _put_back(self, saved):
        for e in saved:  # the file could not be written the last time: the second copy knows more
            own = self._entry(e["plan"])
            if own and e["at"] > own["at"]:
                own.update(e)
        super()._put_back(saved)

    def _changed(self, entry):
        entry["at"] = datetime.datetime.now().isoformat(timespec="microseconds")

    def _entry(self, plan):
        return next((e for e in self.entries if e["plan"] == plan), None)

    def active(self):
        """The id of the plan being followed, or None."""
        followed = [e for e in self.entries if e["active"] and e["plan"] in NAMES]
        return max(followed, key=lambda e: e["at"])["plan"] if followed else None

    def follow(self, plan):
        """Start a plan, or go on where it was left; None: follow none."""
        self._catch_up()
        if plan is not None and self._entry(plan) is None:
            self.entries.insert(0, {"plan": plan, "read": [], "active": True, "finished": "", "at": ""})
        for entry in self.entries:
            if entry["active"] or entry["plan"] == plan:
                entry["active"] = entry["plan"] == plan
                self._changed(entry)
        return self._save()

    def start_over(self, plan):
        self._catch_up()
        entry = self._entry(plan)
        entry["read"], entry["finished"] = [], ""
        self._changed(entry)
        return self._save()

    def started(self, plan):
        entry = self._entry(plan)
        return entry is not None and bool(entry["read"])

    def is_read(self, plan, chapter):
        entry = self._entry(plan)
        return entry is not None and _key(chapter) in entry["read"]

    def mark(self, plan, chapters, read=True):
        """Tick chapters off, or take the tick away."""
        self._catch_up()
        entry = self._entry(plan)
        before = self.reached(plan)
        for key in map(_key, chapters):
            if read and key not in entry["read"]:
                entry["read"].append(key)
            elif not read and key in entry["read"]:
                entry["read"].remove(key)
        if self.reached(plan) > before:
            entry["finished"] = datetime.date.today().isoformat()
        elif self.reached(plan) < before:
            entry["finished"] = ""
        self._changed(entry)
        return self._save()

    def reached(self, plan):
        """How many days, from the first, are read to the end."""
        entry = self._entry(plan)
        read = set(entry["read"]) if entry else ()
        return next((n for n, day in enumerate(days(plan)) if any(_key(c) not in read for c in day)), len(days(plan)))

    def today(self, plan):
        """(which day of the plan is today's, from 0; whether it is done)."""
        reached, entry = self.reached(plan), self._entry(plan)
        done = reached > 0 and (reached == len(days(plan))
                                or entry["finished"] == datetime.date.today().isoformat())
        return (reached - 1, True) if done else (reached, False)

    def reading(self, plan):
        """The days to read from now: today's, and when that is done also the one after it."""
        today, done = self.today(plan)
        return [n for n in (today, today + 1)[:2 if done else 1] if n < len(days(plan))]
