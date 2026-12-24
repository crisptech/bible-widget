"""The text of every Bible: nothing left over from the source files, no verse missing or under the
wrong number, and passages that load."""
import re
from support import Results

R = Results()
import bible_loader as bl

translations = bl.get_available_translations()


def slips_in(pattern, text):
    """Everything the pattern finds, with the words around it."""
    return [text[max(0, m.start() - 15):m.end() + 15] for m in re.finditer(pattern, text)]


# Leftovers from the source files that must never reach the screen: verse numbers or
# cross references in the text, footnote markers, editing marks, broken characters,
# HTML codes such as &lt; and invisible direction marks.
# (The Chinese Union Version's own notes, such as (歷代下九章14節作亞拉伯), are part of it.)
# Every one of them starts at a character that is not a letter: looking only there is twice as fast
LEFTOVER = re.compile(r"(?=[\W\d])(?:\d+:\s*\d+|\(H\d|\(\d+-\)|\[|\]|\{|\}|<|>|`|\+|\u200b|\ufffd|&[a-zA-Z]+;|&#\d+;"
                      r"|[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff\u00ad]|(?<=[^\W\d_\u4e00-\u9fff])\d"
                      r"|(?<=[\u4e00-\u9fff\u3041-\u30ff]) [\u4e00-\u9fff\u3041-\u30ff]|\(Zingatia"
                      r"|@|\*|\(\s*\)|,\s*[,;]|;\s*,|(?<![.])\.\.;"
                      r"|[×§´／｀−]|,\.|\.,(?!\d)|\d[^\W\d_]"  # stray signs, ",." and digits typed for letters
                      r"|(?<=[^\W\d_]{2})[.!?;][^\W\d_\s])")  # a missing space after a full stop: "sinulles.Niin"  # garbled letters, gap stars, typos
# Leftovers that only some Bibles can have
LEFTOVER_IN = {"en": re.compile(r"[a-z][A-Z]"             # a missing space: "YetGod"
                                r"|\bHeb\.|\bGr\.|\.\.\.;? or\b"),  # KJV margin notes
               "vi": re.compile(r"[\u00a0-\u00bf]"),        # half of a broken letter
               "eo": re.compile(r":(?=[^\W\d_])"),          # a missing space after a colon
               "fi": re.compile(r"\([a-z]\)"),               # footnote letters (in Czech "(o)" is a word)
               "sw": re.compile(r"\.{4}"),                  # long runs of dots (Darby's "...." is his own)
               "he": re.compile(r"[A-Za-z]"), "ar": re.compile(r"[A-Za-z]"),  # a Latin letter typed for a Hebrew one
               "fa": re.compile(r"[A-Za-z]")}
# Verses that are only punctuation ("..." in the Bible in Basic English, "׃" in the Hebrew New
# Testament, ":" in the Arabic 3 John 1:1) are never shown as a passage
leftovers, verses_checked, empty = [], 0, []
for abbr, _, _ in translations:
    for book, chapters in bl._load_data(abbr).items():
        for chapter, verses in chapters.items():
            for v, raw in verses.items():
                verses_checked += 1
                text = bl.clean_text(raw, abbr)
                m = LEFTOVER.search(text) or (LEFTOVER_IN[abbr[:2]].search(text) if abbr[:2] in LEFTOVER_IN else None)
                if m or (abbr.startswith("eo") and re.search("[cghjsuĉĝĥĵŝŭ]x", text)):
                    leftovers.append(f"{abbr} {book} {chapter}:{v} {text[max(0, m.start() - 15):m.end() + 15] if m else ''}")
                if not bl.has_words(text):
                    nums = sorted(int(n) for n in verses)
                    at = nums.index(int(v))
                    ref, shown = bl._passage_that_fits(book, chapter, verses, at, at, nums, abbr, None)
                    if not bl.has_words(shown):
                        empty.append(f"{abbr} {ref} {shown!r}")
R.check(f"no source leftovers in {verses_checked:,} verses", not leftovers, f"{len(leftovers)}: {leftovers[:4]}")
R.check("no passage is only punctuation", not empty, f"{len(empty)}: {empty[:4]}")

# Words the American Standard Version's source ran together (its italics were dropped with the spaces)
asv = " ".join(t for chapters in bl._load_data("en_asv").values() for verses in chapters.values() for t in verses.values())
joined = [w for w in ("Davidmade", "withhis", "keephis", "Godisfor", "whoisagainst", "Jehovahappeared", "isreadyfor",
                      "andsacrificesfor", "towersthereof", "Eventhe") if w in asv]
R.check("no words run together in the ASV", not joined, joined)
# Verses the repaired Bibles had merged into the verse before, lost, or left empty: each is there again
canonical = bl._get_book_names()["canonical"]
missing = []
for abbr, book, chapter, verse in (("en_geneva", "Job", 39, 38), ("en_geneva", "Daniel", 3, 33), ("en_geneva", "Romans", 1, 32),
                                   ("en_wycliffe", "Genesis", 3, 21), ("en_wycliffe", "Matthew", 10, 32),
                                   ("fi_finnish", "Ecclesiastes", 1, 18), ("fi_finnish", "Jeremiah", 15, 21),
                                   ("vi_vietnamese", "Genesis", 16, 16), ("vi_vietnamese", "Job", 34, 37),
                                   ("da_1871", "Leviticus", 5, 26), ("da_1871", "Job", 39, 38), ("da_1871", "John", 1, 52),
                                   ("hu_karoli", "John", 21, 1), ("hu_karoli", "Acts", 12, 6), ("hu_karoli", "Acts", 15, 18),
                                   ("pl_gdanska", "1 Chronicles", 7, 40), ("pl_gdanska", "Revelation", 12, 18),
                                   ("sv_1917", "Job", 39, 38), ("sv_1917", "Hosea", 2, 1), ("ar_svd", "3 John", 1, 1)):
    bible = bl._load_data(abbr)
    verses = list(bible.values())[canonical.index(book)].get(chapter, {})
    if not bl.has_words(bl.clean_text(verses.get(str(verse), ""), abbr)):
        missing.append(f"{abbr} {book} {chapter}:{verse}")
R.check("the 20 verses the repairs brought back are there", not missing, missing)
counts = {a: sum(len(v) for c in bl._load_data(a).values() for v in c.values()) for a in ("vi_vietnamese", "fi_finnish")}
R.check("the Vietnamese and Finnish Bibles have all 31,102 verses", set(counts.values()) == {31102}, counts)
# The Russian Synodal text before 2.2.0 lacked about 900 verses (so those after them had the wrong
# numbers) and had many words run together. Numbered as Russian Bibles are: Psalm 22 is the Shepherd psalm
ru = list(bl._load_data("ru_synodal").values())
R.check("the Russian Bible has all 31,169 verses, in 1,189 chapters",
        (sum(len(v) for c in ru for v in c.values()), sum(len(c) for c in ru)) == (31169, 1189),
        (sum(len(v) for c in ru for v in c.values()), sum(len(c) for c in ru)))
landmarks = {("Genesis", 1, 3): "И стал свет", ("Genesis", 18, 33): "Авраам", ("Psalms", 22, 1): "Господь – Пастырь мой",
             ("Psalms", 118, 176): "овца потерянная", ("Daniel", 12, 13): "жребия", ("Esther", 10, 3): "Мардохей",
             ("Obadiah", 1, 1): "Видение Авдия", ("Malachi", 4, 2): "Солнце правды", ("Matthew", 5, 48): "совершенны",
             ("John", 3, 16): "возлюбил Бог мир", ("Romans", 14, 26): "Христа", ("Revelation", 22, 21): "Аминь"}
wrong = [(ref, ru[canonical.index(ref[0])].get(ref[1], {}).get(str(ref[2]))) for ref, words in landmarks.items()
         if words not in bl.clean_text(ru[canonical.index(ref[0])].get(ref[1], {}).get(str(ref[2]), ""), "ru_synodal")]
R.check("...12 well-known verses are where they should be", not wrong, wrong)
text = "\n".join(t for c in ru for v in c.values() for t in v.values())
slips = slips_in(r"[A-Za-z]|[а-я][А-Я]|\s[,.;:!?]|[,;:!?][А-Яа-я]|[а-я]- ", text)
R.check("...no Latin letters, words run together, or gaps", not slips
        and all(list(v) == [str(n + 1) for n in range(len(v))] and all(v.values()) for c in ru for v in c.values()),
        slips[:4])
empty = sum(1 for c in bl._load_data("he_delitzsch").values() for v in c.values() for t in v.values()
            if not bl.has_words(bl.clean_text(t, "he_delitzsch")))
R.check("no verse of the Hebrew New Testament is only its end mark", empty == 0, empty)

R.check("the Bible in Basic English marks its gaps with an ellipsis",
        bl.clean_text(bl._load_data("en_bbe")["Judges"][5]["7"], "en_bbe").count("…") == 1)
R.check("the broken Vietnamese letters are repaired",
        "chàng ở tù" in bl.clean_text(bl._load_data("vi_vietnamese")[list(bl._load_data("vi_vietnamese"))[0]][39]["20"], "vi_vietnamese"))

# The Arabic source wraps two verse endings as "( [ (I Timothy 6:22) ) text ]": the text stays in
# its verse, with no stray parentheses and no made-up verse 6:22
ar = bl._load_data("ar_svd")
tim, john3 = ar[list(ar)[53]][6], ar[list(ar)[63]][1]
R.check("Arabic 1 Timothy 6 has 21 verses, the last ending with its greeting",
        len(tim) == 21 and tim["21"].endswith("الايمان. النعمة معك. آمين"), (len(tim), tim.get("21", "")[-40:]))
R.check("Arabic 3 John keeps its last verse's text without stray parentheses",
        "سلام لك" in john3["14"] and "(" not in john3["14"] and ")" not in john3["14"], john3.get("14", "")[-60:])

# The KJV has every verse, numbered as printed: its source left out 6 (Herod's verse, Matthew
# 2:16, among them) and split 4 in two, which moved every verse after them to the wrong number
kjv, webster = bl._load_data("en_kjv"), bl._load_data("en_webster")
R.check("the KJV has its 31,102 verses", sum(len(v) for c in kjv.values() for v in c.values()) == 31102,
        sum(len(v) for c in kjv.values() for v in c.values()))
off = [f"{b} {c}" for b in kjv for c in kjv[b] if len(kjv[b][c]) != len(webster[b][c])]
R.check("every KJV chapter has as many verses as Webster's revision of it", not off, off[:6])
for ref, start in (("Matthew 2:16", "Then Herod, when he saw"), ("Matthew 22:37", "Jesus said unto him, Thou shalt love"),
                   ("Mark 8:8", "So they did eat"), ("1 Kings 22:53", "For he served Baal"),
                   ("3 John 1:14", "But I trust I shall shortly see thee"), ("Revelation 13:1", "And I stood upon the sand")):
    book, cv = ref.rsplit(" ", 1)
    c, v = cv.split(":")
    got = bl.clean_text(kjv[book][int(c)].get(v, ""), "en_kjv")
    R.check(f"KJV {ref} is the right verse", got.startswith(start), got[:50])
R.check("KJV 3 John 1:14 is whole", bl.clean_text(kjv["3 John"][1]["14"], "en_kjv").endswith("Greet the friends by name."),
        kjv["3 John"][1]["14"][-60:])

# Two modern English Bibles, converted from their publishers' files. The verses they leave out are the
# ones most modern Bibles only mention in a footnote; the World English Bible has Romans 16:25-27 at 14:24-26
NOT_IN = {"en_bsb": "Matthew 17:21, Matthew 18:11, Matthew 23:14, Mark 7:16, Mark 9:44, Mark 9:46, Mark 11:26, Mark 15:28, "
                    "Luke 17:36, Luke 23:17, John 5:4, Acts 8:37, Acts 15:34, Acts 24:7, Acts 28:29, Romans 16:24",
          "en_web": "Luke 17:36, Acts 8:37, Acts 15:34, Acts 24:7, Romans 16:25, Romans 16:26, Romans 16:27"}
STARTS = {"en_bsb": {"Genesis 1:1": "In the beginning God created the heavens and the earth.", "Psalms 23:1": "A Psalm of David. The LORD is my shepherd",
                     "Psalms 119:1": "Blessed are those whose way is blameless", "John 3:16": "For God so loved the world that He gave",
                     "Judges 16:14": "So while he slept, Delilah took the seven braids", "Revelation 22:21": "The grace of the Lord Jesus be with all the saints"},
          "en_web": {"Genesis 1:1": "In the beginning, God created the heavens and the earth.", "Psalms 23:1": "A Psalm by David. The LORD is my shepherd",
                     "Psalms 42:1": "For the Chief Musician. A contemplation by the sons of Korah. As the deer pants",
                     "Psalms 119:1": "Blessed are those whose ways are blameless", "John 3:16": "For God so loved the world, that he gave",
                     "Romans 14:24": "Now to him who is able to establish you", "Revelation 22:21": "The grace of the Lord Jesus Christ be with all the saints"}}
for abbr, total in (("en_bsb", 31086), ("en_web", 31098)):
    bible = bl._load_data(abbr)
    have = {f"{b} {c}:{v}" for b in bible for c in bible[b] for v in bible[b][c]}
    gone = {f"{b} {c}:{v}" for b in kjv for c in kjv[b] for v in kjv[b][c]} - have
    R.check(f"{abbr} has its {total:,} verses, without only the ones its publisher leaves out",
            len(have) == total and gone == set(NOT_IN[abbr].split(", ")), (len(have), gone ^ set(NOT_IN[abbr].split(", "))))
    wrong = []
    for ref, start in STARTS[abbr].items():
        book, cv = ref.rsplit(" ", 1)
        c, v = cv.split(":")
        text = bl.clean_text(bible.get(book, {}).get(int(c), {}).get(v, ""), abbr)
        if not text.startswith(start):
            wrong.append((ref, text[:60]))
    R.check(f"...{len(STARTS[abbr])} well-known verses are where they should be", not wrong, wrong)
    text = "\n".join(t for b in bible.values() for c in b.values() for t in c.values())
    slips = slips_in(r"\\|\||[a-z] [,;:?!]|[a-z] \.(?! \.)|[a-z][.:][A-Z]|[a-z][A-Z]| {2}", text)
    R.check("...no markup, words run together or stray spaces", not slips, slips[:4])

bad = []
for abbr, _, _ in translations:
    for _ in range(100):
        ref, text = bl.get_random_passage(abbr)
        if not text or ref == "Error":
            bad.append(f"{abbr} {ref}")
    ref, text = bl.get_verse_of_the_day(abbr)
    R.check(f"verse of the day {abbr}", ref != "Error" and bool(text))
R.check(f"{100 * len(translations):,} random passages load", not bad, bad[:5])

R.finish()
