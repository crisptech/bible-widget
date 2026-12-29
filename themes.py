"""Themes: what the card on the desktop is painted on. Plain is the see-through card in your own
colours; the others put a picture behind white text, one from backgrounds.py or your own, darkened
just enough that the verse and its reference stay readable on all of it."""

import functools
import hashlib
import math
import datetime
from PySide6.QtCore import Qt, QRectF, QSize
from PySide6.QtGui import QColor, QColorSpace, QFont, QImage, QLinearGradient, QPainter
from colors import DEFAULT_COLORS, get_colors, muted_color, luminance, over, contrast_ratio, MIN_CONTRAST, REF_CONTRAST
from settings import CARD_CORNERS, PICTURE, PLAIN
import own_picture

THEMES = ((PLAIN, "Plain"), (PICTURE, "My Picture"), ("starry_night", "Starry Night"), ("aurora", "Aurora"), ("sunrise", "Sunrise"),
          ("ocean", "Ocean"), ("heavenly_light", "Heavenly Light"), ("nebula", "Nebula"), ("bokeh", "Soft Lights"))
CHANGES = (("daily", "Every day"), ("verse", "With every verse"), ("same", "Never"))

MIN_VEIL = 30  # the black layer over a whole picture, at least (0 to 255)
USUAL = 0.85  # that layer suits this share of the picture; brighter spots are shaded by themselves
MARGIN = 1.06  # aim a little higher than the targets
CANVAS_W = 1200  # pictures are painted this wide and scaled to the card, so stars stay small on it

# What turns the red, green and blue of linear light into luminance, when QImage's own grey (11, 16
# and 5 parts of 32) is taken of a picture multiplied by this colour; the result is GREY_SCALE too small
_TO_GREY = QColor(110, 255, 82)
_GREY_SCALE = (16 / 32) / 0.7152


def is_painted(settings):
    """Whether there is a picture behind the verse. Not with a picture of your own that is not chosen yet, or gone."""
    return settings.theme != PLAIN and (settings.theme != PICTURE or own_picture.stamp() is not None)


def card_colors(settings):
    """The card's colours: yours, or the original ones on a painted theme, which they were made for."""
    return {k: QColor(v) for k, v in DEFAULT_COLORS.items()} if is_painted(settings) else get_colors()


def widget_colors(settings):
    """The same, with the shadow around the card only if you want one."""
    colors = card_colors(settings)
    if not settings.card_shadow:
        colors["shadow"] = QColor(0, 0, 0, 0)
    return colors


def picture_seed(settings, reference, today=None, theme=None):
    """Which picture of the theme to paint. Worked out from what it depends on rather than kept, so
    a restart (or going Back to a verse) shows the same picture again."""
    if (theme or settings.theme) == PICTURE:
        return own_picture.stamp() or 0
    depends_on = {"daily": lambda: (today or datetime.date.today()).isoformat(),
                  "verse": lambda: reference,
                  "same": lambda: "same"}[settings.theme_changes]()
    text = f"{theme or settings.theme}|{settings.theme_picture}|{depends_on}"
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest(), "big")


def _readable(grey):
    card, text = QColor(grey, grey, grey), DEFAULT_COLORS["text"]
    return (contrast_ratio(over(text, card), card) >= MIN_CONTRAST * MARGIN
            and contrast_ratio(over(muted_color(text), card), card) >= REF_CONTRAST * MARGIN)


def _grey(light):
    """The grey (0 to 255) of this luminance, rounded up."""
    return next((g for g in range(256) if luminance(QColor(g, g, g)) >= light - 1e-9), 255)


@functools.lru_cache(maxsize=None)
def _greys():
    """The lightest grey that white text and its reference are readable on, and the grey as light as
    each level of _brightness()."""
    limit = next(g for g in range(255, -1, -1) if _readable(g))
    return limit, [_grey(min(1.0, (level + 1) / (255 * _GREY_SCALE))) for level in range(256)]


def _brightness(picture, width, height):
    """The luminance of a picture as an 8-bit image of this size, made by Qt in one go: looking at
    every pixel from Python would take a second."""
    small = QImage(picture)
    small.setDevicePixelRatio(1)
    small = small.scaled(QSize(max(1, width), max(1, height)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    small.setColorSpace(QColorSpace(QColorSpace.SRgb))
    small.convertToColorSpace(QColorSpace(QColorSpace.SRgbLinear))
    small.setColorSpace(QColorSpace())
    p = QPainter(small)
    p.setCompositionMode(QPainter.CompositionMode_Multiply)
    p.fillRect(small.rect(), _TO_GREY)
    p.end()
    return small.convertToFormat(QImage.Format_Grayscale8)


def shade(painter, area, picture):
    """Darken `picture`, on which `painter` paints, until white text is readable everywhere on it: one
    black layer over the whole, and on spots brighter than the rest (a moon, a sun) also some of the
    picture's own average colour, so they do not take the colour out of everything else, nor turn
    into dull stains. Returns the black layer's darkness."""
    limit, greys = _greys()
    rough = _brightness(picture, 60, 60)
    levels = sorted(level for y in range(60) for level in bytes(rough.constScanLine(y))[:60])
    usual = greys[levels[int(len(levels) * USUAL)]]
    veil = max(MIN_VEIL, math.ceil(255 * (1 - limit / max(usual, limit))))
    left = 1 - veil / 255  # of the picture, under that layer
    average = picture.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).pixelColor(0, 0)
    # As light as it can be with room to spare, so the spot still glows a little
    lighter = limit * 0.8 / max(1, _grey(luminance(average)))
    tint = QColor(*(min(255, round(c * lighter)) for c in (average.red(), average.green(), average.blue())))
    dark = min(_grey(luminance(tint)), limit - 1)

    def strength(grey):
        # Mixing two colours never gives a lighter one than mixing the greys as light as they are
        return min(255, math.ceil(255 * max(0.0, grey * left - limit) / max(1.0, grey * left - dark)))
    spots = _brightness(picture, picture.width(), picture.height())
    spots.reinterpretAsFormat(QImage.Format_Indexed8)
    spots.setColorTable([QColor(tint.red(), tint.green(), tint.blue(), strength(g)).rgba() for g in greys])
    painter.fillRect(area, QColor(0, 0, 0, veil))
    painter.drawImage(area, spots.convertToFormat(QImage.Format_ARGB32_Premultiplied))
    return veil


def paint_picture(style, seed, size, ratio=1.0, radius=16):
    """A picture for a card of this size (in logical pixels), darkened, with rounded corners."""
    from backgrounds import paint_background  # only when a painted theme is used
    pixels = QSize(max(1, round(size.width() * ratio)), max(1, round(size.height() * ratio)))

    def blank(kind):
        image = QImage(pixels, kind)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.transparent if kind != QImage.Format_RGB32 else Qt.black)
        return image
    area = QRectF(0, 0, size.width(), size.height())
    picture = blank(QImage.Format_RGB32)
    p = QPainter(picture)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    if style == PICTURE:
        p.drawImage(area, own_picture.cover(pixels))
    else:
        scale = size.width() / CANVAS_W
        p.scale(scale, scale)
        paint_background(p, CANVAS_W, size.height() / scale, seed, style)
        p.resetTransform()
    veil = shade(p, area, picture)
    p.end()
    card = blank(QImage.Format_ARGB32_Premultiplied)
    p = QPainter(card)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(Qt.white)
    p.drawRoundedRect(area, radius, radius)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.drawImage(area, picture)
    p.end()
    card.setText("Veil", str(veil))
    return card


def thumbnail(theme, settings, reference, size, ratio=1.0):
    """A small card in this theme, with a sample of its text colour, for the gallery in Settings."""
    radius = min(CARD_CORNERS[settings.card_corners] * size.width() / 384, size.height() / 2)  # as on a card this wide
    empty = theme == PICTURE and own_picture.stamp() is None
    if theme == PLAIN or empty:
        colors = get_colors()
        card = QImage(size * ratio, QImage.Format_ARGB32_Premultiplied)
        card.setDevicePixelRatio(ratio)
        card.fill(Qt.transparent)
    else:
        colors = DEFAULT_COLORS
        card = paint_picture(theme, picture_seed(settings, reference, theme=theme), size, ratio, radius=radius)
    area = QRectF(0, 0, size.width(), size.height())
    p = QPainter(card)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    if theme == PLAIN:  # see-through, so on something like a desktop
        desktop = QLinearGradient(area.topLeft(), area.bottomRight())
        desktop.setColorAt(0, QColor(122, 167, 199))
        desktop.setColorAt(1, QColor(196, 214, 208))
        p.setPen(Qt.NoPen)
        for brush in (desktop, colors["backdrop"]):
            p.setBrush(brush)
            p.drawRoundedRect(area, radius, radius)
    if empty:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(128, 128, 128, 90))
        p.drawRoundedRect(area, radius, radius)
    font = QFont("Segoe UI")
    font.setPixelSize(round(size.height() * 0.3))
    p.setFont(font)
    p.setPen(QColor(128, 128, 128) if empty else colors["text"])
    p.drawText(area, Qt.AlignCenter, "+" if empty else "Aa")
    p.end()
    return card
