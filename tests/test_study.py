"""Verse numbers across Bibles, and the verses listed as belonging together: every link has to lead to a
real verse in every Bible."""
from support import Results, isolate_widget

isolate_widget()
import bible_loader as bl
import crossrefs
import versification as V

R = Results()
BIBLES = [abbr for abbr, _, _ in bl.get_available_translations()]

# ----- Well-known verses open at the right words in every Bible -----
KNOWN = {  # what each says, in each language: Psalm 23:1, Psalm 51:1, Joel 2:28, Malachi 4:2, John 3:16, Psalm 119:105
    "ar": ("راعي", "ارحمني", "روحي", "شمس", "احب", "سراج"),
    "cs": ("pastýř", "Smiluj", "Ducha", "slunce", "miloval", "Svíce"),
    "da": ("Hyrde", "naadig", "Aand", "Sol", "elskede", "Lygte"),
    "de": ("Hirte", "gnädig", "Geist", "Sonne", "geliebt", "Leuchte"),
    "el": ("ποιμην", "Ελεησον", "πνευμα", "ηλιος", "ηγαπησεν", "Λυχνος"),
    "en": (("shep", "sheep", "gouerneth"), "merc", ("spirit", "Spirit"), "sun", "lou|lov", ("lamp", "light", "lant")),
    "eo": ("paŝtisto", "Korfavoru", "spiriton", "suno", "amis", "lumilo"),
    "es": ("pastor", "piedad", "Espíritu", "Sol", "amó", "Lámpara"),
    "fa": ("شبان", "رحم", "روح", "آفتاب", "محبت", "چراغ"),
    "fi": ("paimeneni", "armollinen", "Henkeni", "aurinko", "rakastanut", "kynttilä"),
    "fr": ("berger", "pitié", "esprit", "soleil", "aimé", "lampe"),
    "he": ("רעי", "חנני", "רוחי", "שמש", "אהב", "נר"),
    "hi": ("चरवाहा", "अनुग्रह", "आत्मा", "सूर्य", "प्रेम", "दीपक"),
    "hu": ("pásztorom", "Könyörülj", "lelkemet", "napja", "szerette", "szövétneke"),
    "it": ("pastore", "pietà", "spirito", "sole", "amato", "lampada"),
    "ja": ("牧者", "あはれみ", "靈", "日", "愛", "燈火"),
    "la": ("Dominus regit me", "Miserere", "spiritum", "sol ", "dilexit", "Lucerna"),
    "nl": ("Herder", "genadig", "Geest", "Zon", "lief", "lamp"),
    "pl": ("pasterzem", "Zmiłuj", "Ducha", "słońce", "umiłował", "pochodnią"),
    "pt": ("pastor", "misericordia", "Espirito", "sol", "amou", "lampada"),
    "ru": ("Пастырь", "Помилуй", "Духа", "Солнце", "возлюбил", "светильник"),
    "sv": ("herde", "nådig", "Ande", "sol", "älskade", "lykta"),
    "sw": ("mchungaji", "Unirehemu", "Roho", "jua", "aliupenda", "taa"),
    "ta": ("மேய்ப்ப", "இரங்கும்", "ஆவியை", "சூரியன்", "அன்பு", "தீப"),
    "tl": ("pastor", "Maawa", "Espiritu", "araw", "pagsinta", "ilawan"),
    "uk": ("пастирь", "Помилуй", "духа", "сонце", "полюбив", "сьвітильник"),
    "vi": ("chăn", "thương xót", "Thần", "mặt trời", "yêu thương", "ngọn đèn"),
    "zh": ("牧", "憐|怜", "靈|灵", "日", "愛|爱", "燈|灯"),
}
PLACES = ((19, 23, 1), (19, 51, 1), (29, 2, 28), (39, 4, 2), (43, 3, 16), (19, 119, 105))


def said(abbr, place):
    """The verse of a Bible that stands for a KJV verse, from the function the app uses to go there."""
    own = V.from_standard(abbr, *place)
    return own and bl.clean_text(bl._load_data(abbr)[V.book_name(abbr, place[0])][own[0]][str(own[1])], abbr)


def has(text, wanted):
    options = [w for one in ([wanted] if isinstance(wanted, str) else wanted) for w in one.split("|")]
    return text is not None and any(w.lower() in text.lower() for w in options)


wrong = [(abbr, place, said(abbr, place)) for abbr in BIBLES
         for place, wanted in zip(PLACES, KNOWN[abbr[:2]]) if not has(said(abbr, place), wanted)]
R.check(f"{len(PLACES)} known verses open at the right words in all {len(BIBLES)} Bibles", not wrong,
        [(a, p, t and t[:90]) for a, p, t in wrong])
same_number = [(abbr, place) for abbr in BIBLES for place, wanted in zip(PLACES, KNOWN[abbr[:2]])
               if not has(bl._load_data(abbr)[V.book_name(abbr, place[0])].get(place[1], {}).get(str(place[2])), wanted)]
R.check("which their own numbers do not", len(same_number) >= 10, len(same_number))
print(f"known verses: {len(BIBLES) * len(PLACES) - len(same_number)} of {len(BIBLES) * len(PLACES)} by number alone,"
      f" {len(BIBLES) * len(PLACES) - len(wrong)} with the verse map")

R.check("Psalm 22 in the Vulgate is Psalm 23", V.to_standard("la_vulgate", 19, 22, 1) == (23, 1))
R.check("Psalm 133 is not mixed up with 134 in the Vulgate", V.all_from_standard("la_vulgate", 19, 133, 1) == [(132, 1)]
        and V.to_standard("la_vulgate", 19, 133, 1) == (134, 1), V.all_from_standard("la_vulgate", 19, 133, 1))
R.check("a verse the KJV lacks", V.to_standard("la_vulgate", 17, 13, 2) is None)
R.check("from one Bible to another", V.same_verse("ru_synodal", V.book_name("ru_synodal", 19), 22, 1, "en_kjv") ==
        ("Psalms", 23, 1))
R.check("a Bible of your own counts like the KJV", V.to_standard("xx_mine", 19, 22, 1) == (22, 1))
R.check("a title and its psalm are both beside the KJV's first verse",
        len(V.matching("en_kjv", "Psalms", 51, 1, "ru_synodal")) >= 2, V.matching("en_kjv", "Psalms", 51, 1, "ru_synodal"))
R.check("sections of John 3", 16 in V.starts_section(43, 3) or 22 in V.starts_section(43, 3), V.starts_section(43, 3))

# ----- Every verse of every Bible leads somewhere real, and back -----
kjv = bl._load_data("en_kjv")
kjv_books = list(kjv)
astray, unreal, lacking = [], [], {}
for abbr in BIBLES:
    data = bl._load_data(abbr)
    for number in range(1, 67):
        name = V.book_name(abbr, number)
        for chapter, verses in data.get(name, {}).items():
            for verse in map(int, verses):
                if (number, chapter, verse) in V._table(abbr)[0]:  # any other keeps its number
                    there = V.to_standard(abbr, number, chapter, verse)
                    if there and (chapter, verse) not in V.all_from_standard(abbr, number, *there):
                        astray.append((abbr, name, chapter, verse, there))
        for chapter, verses in kjv[kjv_books[number - 1]].items():
            for verse in map(int, verses):
                own = V.from_standard(abbr, number, chapter, verse)
                if own is None:
                    lacking.setdefault(abbr, set()).add((number, chapter, verse))
                elif str(own[1]) not in data[name].get(own[0], {}):
                    unreal.append((abbr, number, chapter, verse, own))
R.check("every verse is found again from its KJV number", not astray, astray[:5])
R.check("no KJV verse leads to one that is not there", not unreal, (len(unreal), unreal[:5]))

# ----- Related verses -----
crossrefs.related(1, 1, 1)
links = {tuple(map(int, key.split("."))): crossrefs.related(*map(int, key.split("."))) for key in crossrefs._lines}
count = sum(map(len, links.values()))
R.check("cross-references are there", len(links) > 29000 and count > 300000, (len(links), count))
R.check("at most 20 for a verse", max(map(len, links.values())) <= 20)
places = {p for found in links.values() for b, c1, v1, c2, v2 in found for p in ((b, c1, v1), (b, c2, v2))} | set(links)
missing = [p for p in places if str(p[2]) not in kjv[kjv_books[p[0] - 1]].get(p[1], {})]
R.check(f"all {count} links lead to a real KJV verse", not missing, missing[:5])
R.check("none runs backwards", not [f for found in links.values() for f in found if (f[1], f[2]) > (f[3], f[4])])
R.check("none points at itself", not [k for k, found in links.items() if any(f == (*k, *k[1:]) for f in found)])
# With each link on a real KJV verse, and each KJV verse on a real one of every Bible (above), all of them
# lead to a real verse. What is left are verses a Bible does not have, which are not listed there.
lost = {abbr: len(places & verses) for abbr, verses in lacking.items()}
R.check("hardly any has to be left out in any Bible", max(lost.values()) <= 60, lost)
print("related verses a Bible does not have:", lost, "of", len(places))
R.check("John 3:16 and Romans 5:8 belong together", any(f[:3] == (45, 5, 8) for f in crossrefs.related(43, 3, 16)))
R.check("a verse with none", crossrefs.related(1, 99, 1) == [])
R.finish()
