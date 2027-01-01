"""How the widget, the menus and the windows can look: your own picture, corners, shadows, where the words
stand, any font, and the colours of the windows. Everything readable, saved, and gone again on request."""
import os
from support import Results, TMP, app, isolate_widget

R = Results()
ac = isolate_widget()
qt = app()
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontInfo, QImage, QPainter, QRawFont
from PySide6.QtWidgets import QFileDialog, QPushButton
import app_style
import own_picture
import settings
import share_image
import themes
from colors import NEW_BACKDROP, get_colors, DEFAULT_COLORS, MIN_CONTRAST, REF_CONTRAST, contrast_ratio, luminance, muted_color, over, readable_on
from settings import Settings

w = ac.AppController(); w.show(); qt.processEvents()
w.show_passage("John 11:35", "Jesus wept.", "en_kjv")
white = DEFAULT_COLORS["text"]


def pick(combo, value):
    combo.setCurrentIndex(combo.findData(value))
    combo.activated.emit(combo.currentIndex())
    qt.processEvents()


def show(ref, text, bible="en_kjv"):
    """A verse, all the way up."""
    w.show_passage(ref, text, bible)
    if w.card._fade is not None:
        w.card._fade.stop()
    w.card._set_text_opacity(1.0)


def draw():
    image = QImage(w.card.size(), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    w.card.render(image)
    return image


def lightest(card, inset=10):
    flat = card.copy(inset, inset, card.width() - 2 * inset, card.height() - 2 * inset)
    seen = {flat.pixel(x, y) for y in range(flat.height()) for x in range(flat.width())}
    return max((QColor(rgb) for rgb in seen), key=luminance)


def picture(name, size=(400, 300), colors=("#ff0000", "#0000ff"), kind=None):
    """Two colours, the first in the left half."""
    image = QImage(*size, QImage.Format_ARGB32)
    image.fill(QColor(colors[1]))
    p = QPainter(image)
    p.setCompositionMode(QPainter.CompositionMode_Source)
    p.fillRect(0, 0, size[0] // 2, size[1], QColor(colors[0]))
    p.end()
    path = os.path.join(TMP, name)
    assert image.save(path, kind, 95)
    return path


near = lambda a, b, by=12: all(abs(x - y) <= by for x, y in zip(QColor(a).getRgb(), QColor(b).getRgb()))

# ----- A picture of your own -----
w.settings.theme = themes.PICTURE
R.check("none chosen yet: the plain card, in your own colours", not themes.is_painted(w.settings) and own_picture.stamp() is None)
w.apply_colors(); draw()
R.check("...and it still draws", w.card._picture is None)
R.check("JPEG, PNG, WebP and BMP can be chosen", own_picture.file_types().split() == ["*.jpg", "*.jpeg", "*.jfif", "*.png", "*.webp", "*.bmp"],
        own_picture.file_types())
for name in ("a.jpg", "b.png", "c.webp", "d.bmp"):
    file = picture(name)
    before = open(file, "rb").read()
    taken = own_picture.take(file)
    shown = own_picture.cover(QSize(100, 100))
    R.check(f"{name} is copied as it is", taken and near(shown.pixelColor(20, 50), "#ff0000") and near(shown.pixelColor(80, 50), "#0000ff"),
            (taken, shown.pixelColor(20, 50).name(), shown.pixelColor(80, 50).name()))
    R.check(f"...and {name} itself is not changed", open(file, "rb").read() == before)
R.check("nothing else is left in the folder", [n for n in os.listdir(TMP) if "my_picture" in n] == [own_picture.FILE])
kept = open(os.path.join(TMP, own_picture.FILE), "rb").read()
for name, data in (("not a picture.jpg", b"hello"), ("empty.png", b""), ("cut off.png", open(picture("whole.png"), "rb").read()[:60])):
    path = os.path.join(TMP, name)
    open(path, "wb").write(data)
    R.check(f"{name} is refused, and the picture there was stays", not own_picture.take(path)
            and open(os.path.join(TMP, own_picture.FILE), "rb").read() == kept)
R.check("one that is not there is refused", not own_picture.take(os.path.join(TMP, "gone.jpg")))
R.check("a PNG called .jpg opens all the same", own_picture.take(picture("really a png.jpg", kind="PNG")))
own_picture.take(picture("see-through.png", colors=("#00ffffff", "#ff00ff00")))
R.check("what is see-through in it becomes black", near(own_picture.cover(QSize(100, 100)).pixelColor(20, 50), "#000000"))
own_picture.take(picture("large.jpg", (6000, 1000)))
R.check("a large one is kept smaller, in the same shape", QImage(os.path.join(TMP, own_picture.FILE)).size() == QSize(3200, 533),
        QImage(os.path.join(TMP, own_picture.FILE)).size())
own_picture.take(picture("line.png", (5000, 1)))
R.check("even a line of pixels can be used", own_picture.cover(QSize(290, 248)).size() == QSize(290, 248))
sizes = [(290, 248), (60, 700), (900, 40), (1, 1)]
R.check("it fills a card of any shape", all(own_picture.cover(QSize(*s)).size() == QSize(*s) for s in sizes))

# Readable on every pixel, also on white and on a photo with a bright sky
for name, colors in (("white", ("#ffffff", "#ffffff")), ("sky", ("#bfe3ff", "#203010")), ("yellow", ("#ffff00", "#00ffff"))):
    own_picture.take(picture(f"{name}.png", colors=colors))
    behind = lightest(themes.paint_picture(themes.PICTURE, 0, QSize(290, 248)))
    found = contrast_ratio(white, behind), contrast_ratio(over(muted_color(white), behind), behind)
    R.check(f"the verse can be read on {name}", found[0] >= MIN_CONTRAST and found[1] >= REF_CONTRAST, found)
    share = share_image.render_card("John 11:35", "Jesus wept.", "King James Version", themes.card_colors(w.settings),
                                    picture=own_picture.cover(QSize(3200, 1800)))
    R.check(f"...and on a saved image of it", float(share.text("Contrast")) >= MIN_CONTRAST and share.text("Background").startswith("picture")
            and near(share.pixelColor(20, 20), colors[0]), (share.text("Contrast"), share.pixelColor(20, 20).name()))

w.apply_colors(); draw(); first = w.card._picture
draw()
R.check("it is painted once, then kept", first is not None and w.card._picture is first)
w.show_passage("Mark 1:1", "The beginning of the gospel.", "en_kjv"); draw()
R.check("another verse leaves it as it is", w.card._picture is first)
own_picture.take(picture("other.png", colors=("#336699", "#336699"))); draw()
R.check("another picture is shown without a restart", w.card._picture is not first)
used = {}
real_render = share_image.render_card
share_image.render_card = lambda *a, **k: (used.update(k), real_render(*a, **k))[1]
w.save_image("John 11:35", "Jesus wept.", "en_kjv").join(30)
share_image.render_card = real_render
R.check("Save as Image has it as the background", used["style"] is None and near(used["picture"].pixelColor(5, 5), "#336699"))
open(os.path.join(TMP, own_picture.FILE), "wb").write(b"damaged"); draw()
R.check("a damaged one: a black card with the verse, no error", QColor.fromRgba(draw().pixel(w.card.width() // 2, 25)).lightness() < 40)
os.remove(os.path.join(TMP, own_picture.FILE)); draw(); w.apply_colors(); draw()
R.check("a deleted one: the plain card", w.card._picture is None and not themes.is_painted(w.settings))

# ----- Chosen in Settings -----
w.settings.theme = themes.PLAIN; w.apply_colors()
w.open_settings("appearance"); qt.processEvents()
sw = w._settings_window
sw.themes.setCurrentRow([n for n, _ in themes.THEMES].index(themes.PICTURE)); qt.processEvents()
R.check("My Picture has its own button", sw.own_picture_options.isVisible() and not sw.color_options.isVisible()
        and not sw.picture_options.isVisible() and sw.choose_picture.isVisible())
real_dialog = QFileDialog.getOpenFileName
answers = []
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (answers.pop(0), ""))
answers[:] = ["", os.path.join(TMP, "not a picture.jpg"), picture("mine.png", colors=("#804020", "#804020"))]
note = sw.picture_note.text()
sw.choose_picture.click()
R.check("Cancel changes nothing", own_picture.stamp() is None and sw.picture_note.text() == note)
sw.choose_picture.click()
R.check("one that can't be opened is said so", own_picture.stamp() is None and "can't be opened" in sw.picture_note.text())
sw.choose_picture.click(); draw()
R.check("one that can is on the card at once", w.card._picture is not None and sw.picture_note.text() == note)
QFileDialog.getOpenFileName = real_dialog
R.check("...and after a restart", Settings().theme == themes.PICTURE and own_picture.stamp() is not None)

# ----- Corners and shadows -----
sw.themes.setCurrentRow(0); qt.processEvents()
show("John 11:35", "Jesus wept.")
corner = lambda: QColor.fromRgba(draw().pixel(17, 12)).alpha()  # just inside the card's corner
beside = lambda: QColor.fromRgba(draw().pixel(12, w.card.height() // 2)).alpha()  # just outside the card
usual = draw()
pick(sw.corners, "square"); square = corner(); R.check("square corners", square >= 130, square)
pick(sw.corners, "very"); very = corner(); R.check("very round ones", very < square, (very, square))
R.check("...are saved", Settings().card_corners == "very")
pick(sw.corners, "round")
R.check("Rounded is the card there was", draw() == usual)
R.check("there is a shadow", beside() > 0)
sw.card_shadow.setChecked(False)
R.check("the shadow can go", beside() == 0 and Settings().card_shadow is False, beside())
sw.card_shadow.setChecked(True)
R.check("...and come back", draw() == usual)

# ----- How see-through -----
sw.see_through.setValue(100)
R.check("quite see-through still takes clicks", 0 < QColor.fromRgba(draw().pixel(w.card.width() // 2, 25)).alpha() <= 40)
sw.see_through.setValue(0)
R.check("not see-through at all", QColor.fromRgba(draw().pixel(w.card.width() // 2, 25)).alpha() == 255)
R.check("it is saved once the slider rests", "backdrop" not in Settings().colors and sw._save_later.isActive())
sw._save_later.timeout.emit()
R.check("...with the colour itself unchanged", Settings().colors["backdrop"] == "#ff000000", Settings().colors)
next(b for b in sw.color_options.findChildren(QPushButton) if b.text() == "Reset to Defaults").click()
R.check("Reset gives the card a new user has", draw() != usual and sw.see_through.value() == 41 and get_colors()["backdrop"] == NEW_BACKDROP, sw.see_through.value())

# ----- The words on the widget -----
sw.show_page("text")


def words():
    """Where the words are: the first and last column of light pixels."""
    image = draw()
    columns = [x for x in range(20, image.width() - 20) if any(
        QColor.fromRgba(image.pixel(x, y)).lightness() > 200 for y in range(w.card.verse_label.y(), image.height() - 20))]
    return columns[0], columns[-1]


show("John 11:35", "Oh")
usual, middle = draw(), words()
pick(sw.text_align, "left"); left = words()
pick(sw.text_align, "right"); right = words()
R.check("left, middle and right", left[0] < middle[0] < right[0] and left[1] < middle[1] < right[1] and Settings().text_align == "right",
        (left, middle, right))
show("בראשית 1:1", "א", "he_modern")
hebrew = words(); pick(sw.text_align, "left")
R.check("left is left in Hebrew too", words()[0] < hebrew[0], (words(), hebrew))
pick(sw.text_align, "center")
show("John 11:35", "Oh")
R.check("Center is the card there was", draw() == usual)
sw.text_shadow.setChecked(True); shadowed = draw()
R.check("a shadow behind the words", shadowed != usual and Settings().text_shadow is True)
same_words = [(x, y) for x in range(middle[0], middle[1]) for y in range(w.card.verse_label.y(), usual.height() - 20)
              if QColor.fromRgba(usual.pixel(x, y)) == QColor(255, 255, 255)]
R.check("...with the words where they were, as white as they were", same_words and all(
    near(QColor.fromRgba(shadowed.pixel(x, y)), "#ffffff", 2) for x, y in same_words), len(same_words))
w.show_passage("Mark 1:1", "The beginning of the gospel.", "en_kjv")
R.check("a new verse still comes up softly", w.card.verse_label.graphicsEffect().opacity < 1
        and w.card.verse_label.graphicsEffect().shadow is not None)
w.card._fade.setCurrentTime(w.card._fade.duration()); qt.processEvents()
R.check("...and keeps its shadow", w.card.verse_label.graphicsEffect().opacity == 1.0)
sw.text_shadow.setChecked(False)
R.check("off: nothing is drawn differently", w.card.verse_label.graphicsEffect() is None)

# ----- Fonts -----
fonts = [sw.card_font.itemData(i) for i in range(sw.card_font.count()) if sw.card_font.itemData(i)]
R.check("every font on this PC, those for reading first", fonts[:len(app_style.installed_fonts())] == app_style.installed_fonts()
        and len(fonts) == len(set(fonts)) and not {"Wingdings", "Webdings", "Marlett", "Symbol"} & set(fonts), fonts[:12])
R.check("the dyslexia-friendly font comes first, and says what it is", fonts[0] == "OpenDyslexic"
        and sw.card_font.itemText(sw.card_font.findData("OpenDyslexic")) == "OpenDyslexic (dyslexia-friendly)", fonts[0])
pick(sw.card_font, "OpenDyslexic"); pick(sw.reading_font, "OpenDyslexic"); pick(sw.menu_font, "OpenDyslexic")
R.check("...on the widget, in the menu and in the Bible window, with its own bold", all(QFontInfo(f).family() == "OpenDyslexic" for f in (
    w.card.verse_label.font(), w.card.ref_label.font(), w._menu.font(), QFont(app_style.reading_fonts(Settings().reading_font, "")[0])))
    and "Bold" in QFontDatabase.styles("OpenDyslexic"))
R.check("...drawn evenly, without more space between its letters", all(
    f.hintingPreference() == QFont.PreferNoHinting for f in (w.card.verse_label.font(), w.card.ref_label.font(), w._menu.font()))
    and w.card.verse_label.font().letterSpacing() == w.card.ref_label.font().letterSpacing() == 0)
w.open_verses("read", ("John 3:16", "", "en_kjv"))
panel = w._verses_window.reader.panel
panel.show_tab("compare"); panel.texts[0].ensurePolished(); qt.processEvents()
R.check("...and in the Bibles compared beside the chapter", panel.texts[0].font().families()[0] == "OpenDyslexic"
        and panel.texts[0].font().hintingPreference() == QFont.PreferNoHinting, panel.texts[0].font().toString())
w._verses_window.close(); qt.processEvents()
import bible_loader as bl
letters = QRawFont(os.path.join(app_style.app_path("fonts"), "OpenDyslexic-Regular.otf"), 20)
lacking = {abbr[:2] for abbr, _, _ in bl.get_available_translations() for ref, text in (bl.get_verse_of_the_day(abbr),)
           if any(ch.isalpha() and not letters.supportsCharacter(ord(ch)) for ch in ref + text)}
R.check("it has the letters of every Bible but those the README names", lacking == {"ar", "fa", "he", "hi", "ja", "ta"}, lacking)
for ref, text in (("John 11:35", "Jesus wept."), ("Esther 8:9", "Then were the king's scribes called at that time. " * 9)):
    show(ref, text)
    R.check(f"{ref} fits the card in it", w.card.verse_label.heightForWidth(w.card.verse_label.width()) + 60 <= w.card.height(),
            (w.card.verse_label.heightForWidth(w.card.verse_label.width()), w.card.height()))
for combo, name in ((sw.card_font, "card_font"), (sw.reading_font, "reading_font"), (sw.menu_font, "menu_font")):
    pick(combo, fonts[-1])
    R.check(f"{name}: one of the others is saved", getattr(Settings(), name) == fonts[-1], getattr(Settings(), name))
    pick(combo, "")
R.check("the lists open quickly: no font is opened before", sw.card_font.itemData(4, Qt.FontRole) is None)
sw.card_font.showPopup(); qt.processEvents()
R.check("...then each is written in itself, 20 at a time", sw.card_font.itemData(4, Qt.FontRole).family() == sw.card_font.itemData(4)
        and sw.card_font.view().height() < 900, sw.card_font.view().height())
sw.card_font.hidePopup()
R.check("a font that would break the style is not offered", not settings.is_font("a'; color: red") and settings.is_font("Comic Sans MS"))

# ----- Menus and windows -----
sw.show_page("menus")
usual = w._menu.styleSheet(), w._menu.font().pointSize()
R.check("until you choose, menus are drawn as before", usual[0] == "" and not sw.menu_color_options.isVisible())
pick(sw.menu_look, "own")
R.check("your own colours can be chosen", sw.menu_color_options.isVisible() and w._menu.styleSheet() != "" and not sw.menu_note.isVisible())
import settings_window
real_picker = settings_window.QColorDialog.getColor
settings_window.QColorDialog.getColor = staticmethod(lambda *a, **k: QColor("#204060"))
sw.menu_swatches["menu"].click()
settings_window.QColorDialog.getColor = staticmethod(lambda *a, **k: QColor("#ffffff"))
sw.menu_swatches["text"].click()
R.check("...in the menu and the file", "background: #204060; color: #ffffff" in w._menu.styleSheet()
        and Settings().menu_colors == {"menu": "#204060", "text": "#ffffff"}, (Settings().menu_colors, w._menu.styleSheet()[:80]))
settings_window.QColorDialog.getColor = staticmethod(lambda *a, **k: QColor("#244464"))
sw.menu_swatches["text"].click()
settings_window.QColorDialog.getColor = real_picker
R.check("words that can't be read are drawn white, and it says so", "color: #ffffff" in w._menu.styleSheet() and sw.menu_note.isVisible())
submenu = next(a.menu() for a in w._menu.actions() if a.menu())
pick(sw.menu_size, 14)
w._open_context_menu(w.card.pos()); context = w._context_menu; context.close()
R.check("the submenu and the widget's own menu have the same look", all(
    m.styleSheet() == w._menu.styleSheet() and m.font().pointSize() == 14
    for m in (context, next(a.menu() for a in w._menu.actions() if a.menu()))))
sw.show_menu.click(); qt.processEvents()
R.check("Show Menu shows it", w._menu.isVisible())
w._menu.close(); qt.processEvents()

w.open_verses("read", ("John 3:16", "", "en_kjv")); qt.processEvents()
for look, c in app_style.LOOKS.items():
    pick(sw.window_look, look)
    ink = w._verses_window.reader.text.document().begin().next().charFormat().foreground().color()
    pairs = [("text", b) for b in ("window", "surface", "raised", "hover", "pressed", "yellow", "green", "blue", "pink", "purple")]
    pairs += [("muted", "window"), ("muted", "surface"), ("accent", "window"), ("accent", "surface"), ("on_accent", "accent"),
              ("on_selected", "selected")]
    low = [(a, b, round(contrast_ratio(QColor(c[a]), QColor(c[b])), 1)) for a, b in pairs if contrast_ratio(QColor(c[a]), QColor(c[b])) < 4.5]
    R.check(f"{look}: everything can be read", not low, low)
    R.check(f"{look}: on the windows at once, and saved", app_style.colors() is c and Settings().window_look == look
            and qt.palette().window().color() == QColor(c["window"]) and f"color: {c['text']}" in qt.styleSheet())
next(b for b in sw.pages.currentWidget().findChildren(QPushButton) if b.text() == "Reset to Defaults").click(); qt.processEvents()
s = Settings()
R.check("Reset to Defaults: menus and windows as they were", (s.window_look, s.menu_look, s.menu_colors, s.menu_font, s.menu_size)
        == ("", "", {}, "", 0) and (w._menu.styleSheet(), w._menu.font().pointSize()) == usual
        and all(c.currentIndex() == 0 for c in (sw.window_look, sw.menu_look, sw.menu_font, sw.menu_size)))
R.check("black or white can always be read", all(contrast_ratio(readable_on(QColor(g, g, g), QColor(g, g, g)), QColor(g, g, g)) >= 4.5
                                                 for g in range(256)))
w._verses_window.close()

# ----- Settings files from other versions, or changed by hand -----
R.check("nonsense falls back to the usual look", not any(settings.FIELDS[k][1](v) for k, v in (
    ("card_corners", 16), ("card_shadow", 1), ("text_align", "middle"), ("text_shadow", None), ("window_look", "pink"), ("menu_look", True),
    ("menu_colors", {"menu": 3}), ("menu_font", "x;y"), ("menu_size", 200), ("menu_size", True))))
w.settings.menu_colors = {"menu": "no colour", "other": "#123456"}; w.settings.menu_look = "own"
R.check("a colour that is none: the usual one", app_style.menu_colors()["menu"] == QColor(app_style.colors()["raised"]))
w.settings.menu_colors = {}; w.settings.menu_look = ""

# ----- It all fits a small screen, in the longest languages too -----
from menu_strings import get_available_languages
too_large, cut_off, wide = [], [], []
w.settings.verses = "favorites"  # with the line below it
w.open_verses("find")
w.settings.menu_look, w.settings.menu_colors = "own", {"menu": "#ffffff", "text": "#fafafa"}  # with all there is to show
for code, _ in get_available_languages():
    w.set_language(code); qt.processEvents()
    sw = w._settings_window
    w.open_verses("find"); qt.processEvents()
    if w._verses_window.minimumSizeHint().width() > 1000:
        wide.append((code, w._verses_window.minimumSizeHint().width()))
    for page, _ in settings_window.PAGES:
        sw.show_page(page)
        for theme in range(3) if page == "appearance" else (0,):
            sw.themes.setCurrentRow(theme); qt.processEvents()
            size = sw.size().expandedTo(sw.minimumSizeHint())
            if size.height() > 690 or size.width() > 1340:
                too_large.append((code, page, size.toTuple()))
    boxes = [sw.themes.visualItemRect(sw.themes.item(i)) for i in range(sw.themes.count())]
    if not all(sw.themes.viewport().rect().contains(b) for b in boxes):
        cut_off.append(code)
R.check("Settings fits a 1366x768 screen in every language", not too_large, too_large[:6])
R.check("...and its gallery is not cut off", not cut_off, cut_off)
R.check("the Bible window does, at 125% scaling too", not wide, wide)
w.set_language("en"); qt.processEvents(); w.open_verses("history"); qt.processEvents()
rows = []
for width in (1200, 640, 1200):
    w._verses_window.resize(width, 600)
    for _ in range(5):
        qt.processEvents()
    rows.append(len({b.mapTo(w._verses_window, QPoint(0, 0)).y() for b in w._verses_window.tabs.currentWidget().findChildren(QPushButton)
                     if b.isVisible() and b.text() != "Clear History"}))
R.check("the buttons below a list go on two rows where it is narrow, and back", rows == [1, 2, 1], rows)
R.finish()
