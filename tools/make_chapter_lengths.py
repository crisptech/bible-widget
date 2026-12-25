"""Count the words and verses of every chapter for the reading plans, into study/chapter_lengths.txt.

    python tools/make_chapter_lengths.py

A line for each book, Genesis to Revelation, with words/verses for each of its chapters in the KJV."""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bible_loader as bl  # noqa: E402

OUT = os.path.join(ROOT, "study", "chapter_lengths.txt")


def lines():
    for chapters in bl._load_data("en_kjv").values():
        yield " ".join(f"{sum(len(bl.clean_text(text, 'en_kjv').split()) for text in verses.values())}/{len(verses)}"
                       for verses in chapters.values())


if __name__ == "__main__":
    with open(OUT, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines()) + "\n")
    print(os.path.getsize(OUT), "bytes")
