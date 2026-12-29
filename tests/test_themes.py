"""Themes: every picture leaves white text readable, the card paints one only when something
changed, and the gallery in Settings chooses, previews and saves them."""
import datetime
import json
import os
from support import Results, TMP, app, isolate_widget

R = Results()
ac = isolate_widget()
qt = app()
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QFileDialog, QPushButton
import backgrounds
import settings
import settings_window
import themes
from colors import DEFAULT_COLORS, MIN_CONTRAST, REF_CONTRAST, contrast_ratio, luminance, muted_color, over

PAINTED = [name for name, _ in themes.THEMES if name not in (themes.PLAIN, themes.PICTURE)]
R.check("the gallery, the settings and the painter know the same themes",
        tuple(n for n, _ in themes.THEMES) == settings.THEMES and set(PAINTED) == set(backgrounds.STYLES)
        and tuple(v for v, _ in themes.CHANGES) != () and {v for v, _ in themes.CHANGES} == set(settings.THEME_CHANGES))


# ----- Readable everywhere -----
def lightest(card, inset=8):
    """The lightest single pixel inside the rounded corners."""
    flat = card.copy(inset, inset, card.width() - 2 * inset, card.height() - 2 * inset)
    seen = {flat.pixel(x, y) for y in range(flat.height()) for x in range(flat.width())}
    return max((QColor(rgb) for rgb in seen), key=luminance)


white = DEFAULT_COLORS["text"]
worst = {}
for theme in PAINTED:
    for seed in range(4):
        behind = lightest(themes.paint_picture(theme, seed, QSize(290, 248)))
        found = (contrast_ratio(white, behind), contrast_ratio(over(muted_color(white), behind), behind))
        worst[theme] = tuple(map(min, found, worst.get(theme, found)))
R.check("the verse stands out on every pixel of every picture", all(v >= MIN_CONTRAST for v, _ in worst.values()), worst)
R.check("...and so does its reference", all(r >= REF_CONTRAST for _, r in worst.values()), worst)

# A picture as bright as can be, and shapes a tiny or an odd card can have
real_paint = backgrounds.paint_background
backgrounds.paint_background = lambda p, w, h, seed=None, style=None: p.fillRect(0, 0, int(w) + 1, int(h) + 1, Qt.white)
try:
    behind = lightest(themes.paint_picture("ocean", 1, QSize(290, 248)))
finally:
    backgrounds.paint_background = real_paint
R.check("even an all-white picture ends up dark enough", contrast_ratio(white, behind) >= MIN_CONTRAST
        and contrast_ratio(over(muted_color(white), behind), behind) >= REF_CONTRAST, behind.name())
R.check("a tiny, a tall and a wide card can be painted", all(
    themes.paint_picture(t, 1, QSize(*size)).size() == QSize(*size)
    for t in PAINTED for size in ((3, 3), (60, 700), (900, 40))))
hidpi = themes.paint_picture("aurora", 5, QSize(290, 248), 2.0)
R.check("at 200% scaling the picture has four times the pixels", hidpi.size() == QSize(580, 496)
        and hidpi.devicePixelRatio() == 2.0, hidpi.size())
R.check("the corners are round and the middle is solid", QColor.fromRgba(hidpi.pixel(0, 0)).alpha() == 0
        and QColor.fromRgba(hidpi.pixel(290, 248)).alpha() == 255)

# ----- Which picture -----
s = settings.Settings()
R.check("a new or updated widget keeps the plain card", s.theme == themes.PLAIN and s.theme_changes == "daily")
s.theme = "ocean"
day, next_day = datetime.date(2026, 12, 24), datetime.date(2026, 12, 25)
seed = lambda ref="John 3:16", today=day: themes.picture_seed(s, ref, today)
R.check("every day: the same all day, another tomorrow", seed() == seed("Mark 1:1") != seed(today=next_day))
s.theme_changes = "verse"
R.check("with every verse: the verse decides, so Back shows the same picture", seed() == seed(today=next_day)
        and seed() != seed("Mark 1:1"))
s.theme_changes = "same"
fixed = seed()
R.check("never: always the same", fixed == seed("Mark 1:1", next_day))
s.theme_picture += 1
R.check("...until Change Picture", seed() != fixed)
path = os.path.join(TMP, "bad-theme.json")
with open(path, "w", encoding="utf-8") as f:
    json.dump({"theme": "disco", "theme_changes": 7, "theme_picture": -3, "corner": "tl"}, f)
R.check("nonsense in the settings file falls back to the plain card", all(
    not settings.FIELDS[k][1](v) for k, v in (("theme", "disco"), ("theme", None), ("theme_changes", 7),
                                             ("theme_picture", -3), ("theme_picture", True), ("theme_picture", "1"))))

# ----- On the card -----
w = ac.AppController(); w.show(); qt.processEvents()
painted = []
real_picture = themes.paint_picture
themes.paint_picture = lambda *a, **k: (painted.append(a[0]), real_picture(*a, **k))[1]


def draw():
    image = QImage(w.card.size(), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    w.card.render(image)
    return image


w.show_passage("John 11:35", "Jesus wept.", "en_kjv"); draw()
R.check("Plain paints no picture", not painted and w.card._picture is None)
w.settings.colors = {"text": "#ff202020"}
w.settings.theme, w.settings.theme_changes = "aurora", "verse"
w.apply_colors(); painted.clear(); draw()
first = w.card._picture
draw(); draw()
R.check("a picture is painted once, then kept", w.card._picture is first and len(painted) <= 1, painted)
R.check("a painted theme has white text, whatever your own colours are",
        "rgba(255, 255, 255, 255)" in w.card.verse_label.styleSheet(), w.card.verse_label.styleSheet())
centre = QColor.fromRgba(draw().pixel(w.card.width() // 2, 30))
R.check("the desktop does not show through a painted card", centre.alpha() == 255, centre.alpha())
w.show_passage("Mark 1:1", "The beginning of the gospel.", "en_kjv"); draw()
R.check("another verse, another picture", w.card._picture is not first and w.card._picture != first)
w.show_passage("John 11:35", "Jesus wept.", "en_kjv"); draw()
R.check("the same verse again, the same picture again", w.card._picture == first)
w.settings.theme_changes = "daily"; draw(); today = w.card._picture
real_date = themes.datetime
themes.datetime = type("T", (), {"date": type("D", (), {"today": staticmethod(lambda: datetime.date(2031, 1, 1))})})
try:
    draw()
    R.check("a new day, a new picture, without a restart", w.card._picture != today)
finally:
    themes.datetime = real_date
height = w.card.height()
w.show_passage("Esther 8:9", "Then were the king's scribes called at that time. " * 12, "en_kjv"); draw()
R.check("a card grown for a long verse gets a picture of its size", w.card.height() > height
        and w.card._picture.size() == w.card.size() - QSize(30, 20), (w.card._picture.size(), w.card.size(), height))
w.settings.theme = themes.PLAIN; w.apply_colors(); draw()
R.check("Plain again: your own colours are back and the picture is let go",
        "rgba(32, 32, 32, 255)" in w.card.verse_label.styleSheet() and w.card._picture is None)
w.settings.colors = {}; w.apply_colors()

# ----- The gallery -----
w.open_settings("appearance"); qt.processEvents()
sw = w._settings_window
R.check("the gallery shows every theme with a picture and a name", sw.themes.count() == len(themes.THEMES)
        and all(sw.themes.item(i).text() and not sw.themes.item(i).icon().isNull() for i in range(sw.themes.count())))
boxes = [sw.themes.visualItemRect(sw.themes.item(i)) for i in range(sw.themes.count())]
R.check("nothing in it is cut off", all(sw.themes.viewport().rect().contains(b) for b in boxes),
        (sw.themes.viewport().rect(), boxes[-1]))
R.check("Plain is chosen, with your colours below", sw.themes.currentItem().data(Qt.UserRole) == themes.PLAIN
        and sw.color_options.isVisible() and not sw.picture_options.isVisible())
sw.themes.setCurrentRow([n for n, _ in themes.THEMES].index("nebula")); qt.processEvents(); draw()
R.check("a theme picked is on the card and saved at once", painted[-1] == "nebula" and w.card._picture_key[0] == "nebula"
        and settings.Settings().theme == "nebula", (painted[-1], settings.Settings().theme))
R.check("...with the picture's options below", sw.picture_options.isVisible() and not sw.color_options.isVisible())
before = w.card._picture
next(b for b in sw.findChildren(QPushButton) if b.text() == "Change Picture").click(); draw()
R.check("Change Picture shows another one, also after a restart", w.card._picture != before
        and settings.Settings().theme_picture == 1, settings.Settings().theme_picture)
sw.theme_changes.setCurrentIndex(sw.theme_changes.findData("same"))
sw.theme_changes.activated.emit(sw.theme_changes.currentIndex())
R.check("how often it changes is saved", settings.Settings().theme_changes == "same")
w.settings.theme_changes = "verse"; w.apply_colors()
ocean = sw.themes.item(settings.THEMES.index("ocean"))
w.show_passage("John 11:35", "Jesus wept.", "en_kjv")
before = ocean.icon().pixmap(settings_window.THUMBNAIL).toImage()
w.show_passage("Mark 1:1", "The beginning of the gospel.", "en_kjv")
R.check("an open gallery follows the verse", ocean.icon().pixmap(settings_window.THUMBNAIL).toImage() != before)
sw.close(); qt.processEvents()
w.open_settings("appearance"); qt.processEvents()
R.check("Settings opens again on the chosen theme", w._settings_window.themes.currentItem().data(Qt.UserRole) == "nebula")
for code in ("de", "ta", "ar", "fi"):
    w.set_language(code); qt.processEvents()
    sw = w._settings_window
    boxes = [sw.themes.visualItemRect(sw.themes.item(i)) for i in range(sw.themes.count())]
    R.check(f"the gallery fits in {code}", all(sw.themes.viewport().rect().contains(b) for b in boxes), boxes)
w.set_language("en"); qt.processEvents()
w._settings_window.close()

# ----- Save as Image and the prayers follow -----
import share_image
used = {}
real_render = share_image.render_card
share_image.render_card = lambda *a, **k: (used.update(k, colors=a[3]), real_render(*a, **k))[1]
try:
    thread = w.save_image("John 11:35", "Jesus wept.", "en_kjv")
    thread.join(30)
finally:
    share_image.render_card = real_render
R.check("Save as Image uses the theme", used.get("style") == "nebula" and used["colors"]["text"] == white, used.get("style"))
w.settings.colors = {"text": "#ff202020"}
prayer = w.open_prayer("lords-prayer"); qt.processEvents()
R.check("prayers are white on dark with a painted theme", "rgba(255, 255, 255, 255)" in prayer.text_label.styleSheet())
w.settings.theme = themes.PLAIN; w.apply_colors()
R.check("...and in your own colours on Plain", "rgba(32, 32, 32, 255)" in prayer.text_label.styleSheet())
themes.paint_picture = real_picture

R.finish()
