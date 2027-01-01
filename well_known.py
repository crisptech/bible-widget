"""The verses the widget can keep to, instead of any verse of the whole Bible: well-known passages, those
about a topic, or your favorites. The first two are in study/well_known.txt and study/topics.txt, a
reference in KJV numbers on each line, chosen by hand so that each one makes sense on its own."""

import datetime
import logging
import random
import verses
import versification
from paths import app_path

TRIES = 5  # passages tried for one that fits the card at its normal size

KNOWN = "known"  # the well-known passages; the other lists are named after their topic

_passages = {}  # {file: {list: [(book 1 to 66, chapter, first verse, last verse)]}}
_left = {}  # {list: those still to come before any of it is shown again}
_last = {}  # {list: the one shown last}
_known = {}  # {list: all of it, the last time}


def passages(which=KNOWN):
    name = "well_known.txt" if which == KNOWN else "topics.txt"
    if name not in _passages:
        lists = _passages[name] = {}
        current = KNOWN
        try:
            with open(app_path("study", name), encoding="ascii") as f:
                for line in f.read().split("\n"):
                    if line.startswith("["):  # a topic, and its passages after it
                        current = line.strip("[]")
                    elif line:
                        lists.setdefault(current, []).append(_place(line))
        except (OSError, ValueError) as e:
            logging.getLogger("bible_widget").warning("Could not read study/%s: %s", name, e)
    return _passages[name].get(which, [])


def _place(line):
    name, _, place = line.rpartition(" ")
    chapter, _, span = place.partition(":")
    first, _, last = span.partition("-")
    return versification.book_number(versification.STANDARD, name), int(chapter), int(first), int(last or first)


def passage(place, translation):
    """(reference, text) of a passage in a Bible, which may count its verses differently; None if the
    Bible does not have all of it in one chapter."""
    book, chapter, first, last = place
    found = [v for verse in range(first, last + 1)
             for v in versification.all_from_standard(translation, book, chapter, verse) or [None]]
    if None in found or len({c for c, _ in found}) != 1:
        return None
    if book == versification.PSALMS and first == 1:  # from its first line, without a title that is a verse of its own
        found = found[found.index(versification.from_standard(translation, book, chapter, 1)):]
    numbers = [v for _, v in found]
    return verses.get_passage(translation, versification.book_name(translation, book), found[0][0],
                              min(numbers), max(numbers))


def pick(translation, fits=None, daily=False, which=KNOWN):
    """(reference, text) of one of a list, or None if there are none. `daily`: the same all day, and in
    every Bible."""
    places = passages(which)
    first = None
    for place in _of_today(places) if daily else _next(places, which):
        found = passage(place, translation)
        if found is None:
            continue
        if fits is None or fits(*found):
            return found
        first = first or found
    return first


def pick_favorite(entries, daily=False):
    """(reference, text, translation) of one of your favorites, or None if you have none. Long ones too: you
    chose them. `daily`: the same all day, also when you save another one meanwhile."""
    if daily:
        today = datetime.date.today().isoformat()
        entries = [e for e in entries if str(e.get("at", ""))[:10] < today] or entries
    places = [(e["ref"], e["text"], e["translation"]) for e in entries]
    return next(_of_today(places) if daily else _next(places, "favorites"), None)


def _next(places, which):
    """The next few in an order of chance: all of them come by before one comes again."""
    left = _left.setdefault(which, [])
    there = set(places)
    left[:] = [place for place in left if place in there]  # a favorite may be gone
    for place in there - _known.get(which, there):  # or new: it need not wait for the next round
        left.insert(random.randint(0, len(left)), place)
    _known[which] = there
    for _ in range(TRIES if places else 0):
        if not left:
            left.extend(random.sample(places, len(places)))
            if left[-1] == _last.get(which):  # not the same one twice in a row
                left.insert(0, left.pop())
        _last[which] = left.pop()
        yield _last[which]


def _of_today(places):
    if places:
        day = datetime.date.today().toordinal()
        order = list(places)
        random.Random(day // len(places)).shuffle(order)
        for step in range(TRIES):  # one that does not fit gives way to one from far along
            yield order[(day + step * (len(places) // TRIES)) % len(places)]
