"""Work out how each Bible numbers its verses compared with the KJV, and write study/verse_map.json.

    python tools/make_verse_map.py              all Bibles
    python tools/make_verse_map.py la_vulgate   only these (the others keep what they have)

Bibles split chapters and verses differently: Psalm 23 is Psalm 22 in the Vulgate, and many count a
psalm's title as its first verse. No published table fits our files exactly, so this compares the
texts. Words that keep turning up in the same verses of both Bibles are taken as translations of each
other, and every book is then lined up verse by verse to match as many of them as possible.
Run it again after adding a Bible or changing the verses of one."""

import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import bible_loader as bl  # noqa: E402
from verses import _fold  # noqa: E402

STANDARD = "en_kjv"
OUT = os.path.join(ROOT, "study", "verse_map.json")
_WORD = re.compile(r"[^\W\d_]+")
_NO_SPACES = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
OTHER_STEP = 1.2  # what joining, splitting or skipping a verse costs, in matched words
SAME_NUMBER = 0.6  # what an unchanged number is worth: keeps a verse in place when the words can't tell


def load(abbr):
    """[[(chapter, verse, words)]] for the 66 books, in order."""
    books = []
    for chapters in bl._load_data(abbr).values():
        rows = []
        for chapter in sorted(chapters):
            for verse in sorted(map(int, chapters[chapter])):
                text = _fold(bl._clean_text(chapters[chapter][str(verse)], abbr))
                if _NO_SPACES.search(text):
                    text = "".join(_WORD.findall(text))
                    words = {text[i:i + 2] for i in range(len(text) - 1)}
                else:
                    words = set(_WORD.findall(text))
                rows.append((chapter, verse, words))
        books.append(rows)
    return books


def keep_telling_words(books):
    """Drop words that are in very many verses ("and") or in only one; (books, {word: weight})."""
    seen = Counter(w for rows in books for _, _, words in rows for w in words)
    total = sum(map(len, books))
    weight = {w: math.log(total / n) / math.log(total) for w, n in seen.items() if 2 <= n <= total * 0.04}
    return [[(c, v, frozenset(w for w in words if w in weight)) for c, v, words in rows] for rows in books], weight


def learn(standard, other):
    """{(word, word): how strongly they go together} from the chapters that are equally long."""
    pairs, left, right = Counter(), Counter(), Counter()
    for a, b in zip(standard, other):
        length_a, length_b = Counter(r[0] for r in a), Counter(r[0] for r in b)
        numbered = {(c, v): words for c, v, words in b}
        for c, v, words in a:
            match = numbered.get((c, v))
            if match is None or length_a[c] != length_b[c]:
                continue
            left.update(words)
            right.update(match)
            pairs.update((x, y) for x in words for y in match)
    table = defaultdict(dict)
    for (x, y), n in pairs.items():
        strength = 2 * n / (left[x] + right[y])
        if n >= 2 and strength >= 0.08:
            table[x][y] = strength
    return table


def line_up(a, b, table, weight_a, weight_b, psalms=False):
    """The steps ([standard rows], [other rows]) that match the most words, in order."""
    # For each verse, the words of the other Bible that its own words stand for: {word: value}
    back = defaultdict(dict)
    for x, row in table.items():
        for y, s in row.items():
            back[y][x] = s

    def meant(words, meanings, weight):
        out = {}
        for x in words:
            for y, s in meanings.get(x, {}).items():
                value = s * weight[y]
                if value > out.get(y, 0.0):
                    out[y] = value
        return out
    from_a = [meant(r[2], table, weight_b) for r in a]
    from_b = [meant(r[2], back, weight_a) for r in b]

    def half(sides, verses):  # words of these verses that the other side (one or two verses) stands for
        words = verses[0][2] if len(verses) == 1 else verses[0][2] | verses[1][2]
        if len(sides) == 1:
            side = sides[0]
            return sum([side[w] for w in side.keys() & words])
        one, two = sides
        return sum([max(one.get(w, 0.0), two.get(w, 0.0)) for w in (one.keys() | two.keys()) & words])

    def matched(i, di, j, dj):
        return half(from_a[i - di:i], b[j - dj:j]) + half(from_b[j - dj:j], a[i - di:i])

    extra = len(b) - len(a)
    same_shape = Counter(r[0] for r in a) == Counter(r[0] for r in b)
    margin = 5 if same_shape else 14  # how far from its own place a verse is looked for
    low, high = min(0, extra) - margin, max(0, extra) + margin
    score, came = {(0, 0): 0.0}, {}
    for i in range(len(a) + 1):
        for j in range(max(0, i + low), min(len(b), i + high) + 1):
            best, step = (0.0, None) if i == j == 0 else (-1e9, None)
            for di, dj in ((1, 1), (1, 0), (0, 1), (2, 1), (1, 2)):
                before = score.get((i - di, j - dj))
                if before is None:
                    continue
                if (di, dj) == (1, 1):
                    gain = matched(i, 1, j, 1)
                    if a[i - 1][:2] == b[j - 1][:2] and not psalms:
                        gain += SAME_NUMBER
                elif 0 in (di, dj):
                    gain = 0 if psalms and dj and b[j - 1][1] <= 2 else -OTHER_STEP / 2  # a psalm's title
                else:
                    title = psalms and dj == 2 and a[i - 1][1] == 1 and b[j - 2][1] <= 2
                    gain = matched(i, di, j, dj) - (0 if title else OTHER_STEP)
                if before + gain > best:
                    best, step = before + gain, (di, dj)
            if step or i == j == 0:
                score[i, j], came[i, j] = best, step
    steps, i, j = [], len(a), len(b)
    while i or j:
        di, dj = came[i, j]
        steps.append((a[i - di:i], b[j - dj:j]))
        i, j = i - di, j - dj
    return steps[::-1]


def compare(abbr):
    """(abbr, links, joined). links: (book, chapter, verse, standard chapter, standard verse) for every
    verse, with 0, 0 for one the KJV does not have. joined: (book, standard chapter, standard verse,
    chapter, verse) for a KJV verse that is the end of another verse here."""
    standard, weight_a = keep_telling_words(load(STANDARD))
    other, weight_b = keep_telling_words(load(abbr))
    table = learn(standard, other)
    links, joined = [], []
    for book, (a, b) in enumerate(zip(standard, other), start=1):
        steps = line_up(a, b, table, weight_a, weight_b, book == PSALMS)
        for n, (left, right) in enumerate(steps):
            if left:
                links += [(book, *r[:2], *left[0][:2]) for r in right]
                if right:
                    joined += [(book, *r[:2], *right[0][:2]) for r in left[1:]]
                    continue
                # Nothing here for this KJV verse. A gap in the numbers means it was left out; if they
                # run on, its words are at the end of the verse before.
                before = next((s[1][-1] for s in reversed(steps[:n]) if s[1]), None)
                after = next((s[1][0] for s in steps[n + 1:] if s[1]), None)
                if before and not (after and after[0] == before[0] and after[1] > before[1] + 1):
                    joined += [(book, *r[:2], *before[:2]) for r in left]
                continue
            to = (0, 0)
            if book == PSALMS and right[0][1] <= 2:  # a psalm's title, part of its first verse in the KJV
                to = next((s[0][0][:2] for s in steps[n + 1:] if s[0] and s[1]), to)
                to = to if to[1] == 1 else (0, 0)
            links += [(book, *r[:2], *to) for r in right]
    links = with_neighbours(links)
    links, joined = keep_equal_chapters(links, joined, standard, other)
    # Some Bibles end Romans 14 with what the KJV has as Romans 16:25-27
    if max(r[1] for r in other[ROMANS - 1] if r[0] == 14) == 26:
        links = [x if x[:2] != (ROMANS, 14) or x[2] < 24 else (*x[:3], 16, x[2] + 1) for x in links]
    return abbr, links, joined


PSALMS, ROMANS = 19, 45


def with_neighbours(links):
    """One verse on its own that matched nothing was split from the verse before it (3 John 1:15 from 14).
    Several in a row are really not in the KJV, like the additions to Esther and Daniel."""
    out = list(links)
    for i, (book, c, v, sc, _) in enumerate(links):
        before = out[i - 1] if i and out[i - 1][:2] == (book, c) else None
        after = links[i + 1] if i + 1 < len(links) and links[i + 1][:2] == (book, c) else None
        if sc or (before and not links[i - 1][3]) or (after and not after[3]):
            continue
        near = before or after
        if near:
            out[i] = (book, c, v, *near[3:])
    return out


def keep_equal_chapters(links, joined, standard, other):
    """Where a chapter has the same verses as in the KJV, a sentence or two on the other side of a verse
    number does not make it count differently: that takes four verses or more, or all of them (Psalm 133
    has three, and is 134 in the KJV in some Bibles)."""
    numbers = [[defaultdict(list) for _ in standard] for _ in range(2)]
    for side, books in zip(numbers, (standard, other)):
        for chapters, rows in zip(side, books):
            for c, v, _ in rows:
                chapters[c].append(v)
    moved = Counter((book, c) for book, c, v, sc, sv in links if (sc, sv) != (c, v))
    same = {(book, c) for book, c in moved
            if moved[book, c] < min(4, len(numbers[1][book - 1][c])) and numbers[0][book - 1][c] == numbers[1][book - 1][c]}
    links = [(book, c, v, c, v) if (book, c) in same else (book, c, v, sc, sv) for book, c, v, sc, sv in links]
    return links, [j for j in joined if (j[0], j[3]) not in same]


def runs(links):
    """[book, chapter, first, last, standard chapter, standard verse] for verses numbered differently:
    verse and standard verse count up together. Standard chapter 0: not in the KJV."""
    out = []
    for book, c, v, sc, sv in links:
        if (c, v) == (sc, sv):
            continue
        last = out[-1] if out else None
        if (last and last[:2] == [book, c] and last[3] == v - 1 and last[4] == sc
                and (sc == 0 or last[5] + v - last[2] == sv)):
            last[3] = v
        else:
            out.append([book, c, v, v, sc, sv])
    return out


def sections():
    """{book: {chapter: [verses]}} where the Berean Bible has a heading (it is numbered like the KJV):
    the reader starts a new paragraph there in every Bible, as most have no paragraphs of their own."""
    bible = bl._load_data("en_bsb")
    return {number: {chapter: sorted(verses) for chapter, verses in bl._HEADINGS["en_bsb"].get(book, {}).items()}
            for number, book in enumerate(bible, start=1)}


def main(names):
    every = [a for a, _, _ in bl.get_available_translations() if a != STANDARD]
    try:
        with open(OUT, encoding="utf-8") as f:
            result = json.load(f)["bibles"]
    except FileNotFoundError:
        result = {}
    started = time.monotonic()
    with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 2) // 2))) as pool:
        for abbr, links, joined in pool.map(compare, names or every):
            result[abbr] = {"runs": runs(links), "joined": joined}
            print(f"{abbr:15} {len(result[abbr]['runs']):4} runs, {sum(r[3] - r[2] + 1 for r in result[abbr]['runs']):5} verses numbered differently,"
                  f" {len(joined):3} joined"
                  f"  {time.monotonic() - started:5.0f} s", flush=True)
    result = {k: result[k] for k in sorted(result) if result[k]["runs"] or result[k]["joined"]}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"bibles": result, "sections": sections()}, f, separators=(",", ":"))
    print(os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main(sys.argv[1:])
