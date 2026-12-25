"""The well-known passages the widget can keep to, instead of any verse of the whole Bible. They are in
study/well_known.txt, a reference in KJV numbers on each line, chosen by hand so that each one makes
sense on its own."""

import datetime
import logging
import random
import verses
import versification
from paths import app_path

TRIES = 5  # passages tried for one that fits the card at its normal size

_passages = None  # [(book 1 to 66, chapter, first verse, last verse)]
_left = []  # those still to come before any is shown again


def passages():
    global _passages
    if _passages is None:
        _passages = []
        try:
            with open(app_path("study", "well_known.txt"), encoding="ascii") as f:
                for line in f.read().split("\n"):
                    if line:
                        name, _, place = line.rpartition(" ")
                        chapter, _, span = place.partition(":")
                        first, _, last = span.partition("-")
                        _passages.append((versification.book_number(versification.STANDARD, name), int(chapter),
                                          int(first), int(last or first)))
        except (OSError, ValueError) as e:
            logging.getLogger("bible_widget").warning("Could not read study/well_known.txt: %s", e)
    return _passages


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


def pick(translation, fits=None, daily=False):
    """(reference, text) of one of them, or None if there are none. `daily`: the same all day, and in
    every Bible."""
    places = passages()
    first = None
    for place in _of_today(places) if daily else _next(places):
        found = passage(place, translation)
        if found is None:
            continue
        if fits is None or fits(*found):
            return found
        first = first or found
    return first


def _next(places):
    """The next few in an order of chance: all of them come by before one comes again."""
    for _ in range(TRIES if places else 0):
        if not _left:
            _left.extend(random.sample(places, len(places)))
        yield _left.pop()


def _of_today(places):
    if places:
        day = datetime.date.today().toordinal()
        order = list(places)
        random.Random(day // len(places)).shuffle(order)
        for step in range(TRIES):  # one that does not fit gives way to one from far along
            yield order[(day + step * (len(places) // TRIES)) % len(places)]
