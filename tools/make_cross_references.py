"""Turn OpenBible.info's cross-references into study/cross_references.txt.

    python tools/make_cross_references.py cross-references.zip

The zip is from https://www.openbible.info/labs/cross-references/ (Creative Commons Attribution).
Each verse keeps its best-voted links, up to MOST; those voted down are left out. A line for each
verse: "43.3.16 45.5.8 1.22.12-14 ...", in KJV numbers, the best first."""

import io
import os
import sys
import zipfile
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bible_loader as bl  # noqa: E402

OUT = os.path.join(ROOT, "study", "cross_references.txt")
MOST = 20
CODES = ("Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job Ps Prov Eccl Song Isa Jer "
         "Lam Ezek Dan Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal Matt Mark Luke John Acts Rom 1Cor 2Cor Gal "
         "Eph Phil Col 1Thess 2Thess 1Tim 2Tim Titus Phlm Heb Jas 1Pet 2Pet 1John 2John 3John Jude Rev").split()


def main(path):
    kjv = list(bl._load_data("en_kjv").values())

    def place(text):
        book, chapter, verse = text.split(".")
        spot = CODES.index(book) + 1, int(chapter), int(verse)
        return spot if str(spot[2]) in kjv[spot[0] - 1].get(spot[1], {}) else None

    links, dropped = defaultdict(list), 0
    with zipfile.ZipFile(path) as z:
        for line in io.TextIOWrapper(z.open("cross_references.txt"), encoding="utf-8"):
            start, target, votes = line.split("\t")[:3]
            if start == "From Verse" or int(votes) <= 0:
                continue
            here = place(start)
            first, _, last = target.partition("-")
            first, last = place(first), place(last or first)
            if not here or not first or not last or first > last:
                dropped += 1  # a verse the KJV does not have
                continue
            links[here].append((-int(votes), first, last))
    with open(OUT, "w", encoding="ascii", newline="\n") as f:
        for here in sorted(links):
            words = []
            for _, first, last in sorted(links[here])[:MOST]:
                word = "{}.{}.{}".format(*first)
                if last != first:
                    # to a verse in the same chapter, or in a later one: "1.1.1-3", "1.1.1-2.3"
                    same = last[:2] == first[:2]
                    if last[0] != first[0]:
                        continue
                    word += f"-{last[2]}" if same else f"-{last[1]}.{last[2]}"
                words.append(word)
            f.write("{}.{}.{} {}\n".format(*here, " ".join(words)))
    print(len(links), "verses,", sum(min(MOST, len(x)) for x in links.values()), "links,", dropped, "dropped,", os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
