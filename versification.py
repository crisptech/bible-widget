"""The same verse in Bibles that count differently.

Bibles do not all number their verses alike: Psalm 23 is Psalm 22 in the Vulgate, and many count a
psalm's title as its first verse. study/verse_map.json says how each one that ships differs from the
KJV, whose numbers are the standard here (tools/make_verse_map.py works it out from the texts). A
Bible it does not list, such as one of your own, is taken to count like the KJV.

Verses are (book, chapter, verse), the book being its place in the usual order: 1 Genesis, 66 Revelation."""

import logging
import bible_loader as bl
from paths import app_path, read_json
from verses import _book_index, _translation_book

STANDARD = "en_kjv"
PSALMS = 19

_data = None
_tables = {}  # {translation: ({verse: standard}, {standard: [verses]}, {standard: the verse it is part of})}


def _load():
    global _data
    if _data is None:
        try:
            _data = read_json(app_path("study", "verse_map.json"))
        except (OSError, ValueError) as e:
            logging.getLogger("bible_widget").warning("Could not read study/verse_map.json: %s", e)
            _data = {}
    return _data


def _table(translation):
    if translation in _tables:
        return _tables[translation]
    entry = _load().get("bibles", {}).get(translation, {})
    to, back = {}, {}
    for book, chapter, first, last, sc, sv in entry.get("runs", ()):
        for verse in range(first, last + 1):
            standard = (sc, sv + verse - first) if sc else None
            to[book, chapter, verse] = standard
            if standard is None:
                continue
            back.setdefault((book, *standard), []).append((chapter, verse))
    joined = {(book, sc, sv): (chapter, verse) for book, sc, sv, chapter, verse in entry.get("joined", ())}
    _tables[translation] = to, back, joined
    return _tables[translation]


def to_standard(translation, book, chapter, verse):
    """(chapter, verse) in the KJV, or None for a verse the KJV does not have."""
    return _table(translation)[0].get((book, chapter, verse), (chapter, verse))


def all_from_standard(translation, book, chapter, verse):
    """[(chapter, verse)] in this Bible for a KJV verse: several where it is split or has a title
    before it, none if this Bible does not have it."""
    to, back, joined = _table(translation)
    name = book_name(translation, book)
    if name is None:
        return []
    key = (book, chapter, verse)
    found = list(back.get(key, ()))
    if key not in to and str(verse) in bl._load_data(translation)[name].get(chapter, {}):
        found.append((chapter, verse))
    return sorted(found) or ([joined[key]] if key in joined else [])


def from_standard(translation, book, chapter, verse):
    """The one (chapter, verse) in this Bible to go to for a KJV verse, or None."""
    found = all_from_standard(translation, book, chapter, verse)
    if not found:
        return None
    # A psalm's first verse comes after its title. Anywhere else a verse was split: its beginning.
    return found[-1] if book == PSALMS and verse == 1 else found[0]


def book_name(translation, book):
    """What a translation calls the book in this place (1 to 66), or None if it lacks it."""
    canonical = _book_index()[0]
    if not 1 <= book <= len(canonical):
        return None
    return _translation_book(bl._load_data(translation), translation, book - 1, canonical)


def book_number(translation, name):
    """The place (1 to 66) of a translation's book, or None if it is not one of the usual books."""
    books = bl.get_books(translation)
    canonical = _book_index()[0]
    if name in canonical:
        return canonical.index(name) + 1
    if len(books) == len(canonical) and name in books:
        return books.index(name) + 1
    return next((n for n in range(1, len(canonical) + 1) if book_name(translation, n) == name), None)


def same_verse(translation, book, chapter, verse, other):
    """The verse of one Bible in another: (book name, chapter, verse), or None."""
    number = book_number(translation, book)
    standard = to_standard(translation, number, chapter, verse) if number else None
    place = from_standard(other, number, *standard) if standard else None
    return (book_name(other, number), *place) if place else None


def matching(translation, book, chapter, verse, other):
    """Every verse of another Bible that is this one or part of it: [(book name, chapter, verse)]."""
    number = book_number(translation, book)
    standard = to_standard(translation, number, chapter, verse) if number else None
    if standard is None:
        return []
    name = book_name(other, number)
    return [(name, *place) for place in all_from_standard(other, number, *standard)]


def starts_section(book, chapter):
    """The KJV verses of a chapter that start a new section, for paragraphs."""
    return _load().get("sections", {}).get(str(book), {}).get(str(chapter), ())
