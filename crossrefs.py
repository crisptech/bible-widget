"""Verses that belong together, from OpenBible.info's cross-references (Creative Commons Attribution),
in study/cross_references.txt. Verses are (book, chapter, verse) in KJV numbers; see versification.py."""

import logging
from paths import app_path

_lines = None  # {"43.3.16": "45.5.8 1.22.12-14 ..."}, read when first asked for


def _load():
    global _lines
    if _lines is None:
        _lines = {}
        try:
            with open(app_path("study", "cross_references.txt"), encoding="ascii") as f:
                for line in f:
                    verse, _, links = line.rstrip("\n").partition(" ")
                    _lines[verse] = links
        except (OSError, ValueError) as e:
            logging.getLogger("bible_widget").warning("Could not read study/cross_references.txt: %s", e)
    return _lines


def related(book, chapter, verse):
    """[(book, chapter, first verse, last chapter, last verse)], the closest first."""
    found = []
    for link in _load().get(f"{book}.{chapter}.{verse}", "").split():
        start, _, end = link.partition("-")
        b, c, v = map(int, start.split("."))
        end = [int(n) for n in end.split(".")] if end else [v]
        found.append((b, c, v, end[0] if len(end) == 2 else c, end[-1]))
    return found
