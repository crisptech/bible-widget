from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor
import settings

VALID_KEYS = (
    "backdrop",
    "text",
    "separator",
    "accent",
    "button_bg",
    "button_border",
    "button_hover",
    "button_pressed",
    "scroll_track",
    "scroll_handle",
    "shadow",
)

DEFAULT_COLORS = {
    "backdrop": QColor(0, 0, 0, 130),
    "text": QColor(255, 255, 255, 255),
    "separator": QColor(180, 180, 180, 120),
    "accent": QColor(100, 149, 237, 200),
    "button_bg": QColor(0, 0, 0, 100),
    "button_border": QColor(255, 255, 255, 100),
    "button_hover": QColor(255, 255, 255, 30),
    "button_pressed": QColor(255, 255, 255, 50),
    "scroll_track": QColor(0, 0, 0, 30),
    "scroll_handle": QColor(255, 255, 255, 80),
    "shadow": QColor(0, 0, 0, 100),
}


# The plain card since 3.4.0: on a white wallpaper its reference could hardly be read on the one above,
# which those who used the app before keep
NEW_BACKDROP = QColor(0, 0, 0, 150)

MIN_CONTRAST = 4.5  # WCAG AA for normal text: the verse
REF_CONTRAST = 3.0  # WCAG AA for large text: the reference line and the footer


def muted_color(text):
    """The reference line's colour: the verse colour, a little see-through."""
    color = QColor(text)
    color.setAlphaF(text.alphaF() * 0.65)
    return color


def luminance(c):
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(c.red()) + 0.7152 * channel(c.green()) + 0.0722 * channel(c.blue())


def over(top, bottom):
    """The colour seen where `top`, which may be see-through, lies on `bottom`."""
    a = top.alphaF()
    return QColor(*(round(t * a + b * (1 - a)) for t, b in
                    ((top.red(), bottom.red()), (top.green(), bottom.green()), (top.blue(), bottom.blue()))))


def contrast_ratio(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def mix(a, b, share):
    """The colour between `a` and `b`, with this share (0 to 1) of `b`."""
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * share) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def readable_on(background, text):
    """`text` if it can be read on this background, or else black or white, one of which always can."""
    if contrast_ratio(text, background) >= MIN_CONTRAST:
        return QColor(text)
    return max((QColor(0, 0, 0), QColor(255, 255, 255)), key=lambda c: contrast_ratio(c, background))


def rgba(color):
    """Stylesheet colour that keeps the alpha channel (QColor.name() drops it)."""
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})"


def separator_style(color):
    """Stylesheet for a 1px line that fades out at both ends."""
    c = rgba(color)
    return (
        f"border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        f"stop:0 transparent, stop:0.3 {c}, stop:0.7 {c}, stop:1 transparent);"
    )


def paint_card(painter, rect, backdrop, shadow, radius=16, spread=8, offset=2):
    """Paint the rounded card with a soft drop shadow in one pass.

    QGraphicsDropShadowEffect is not used because on a translucent window it asks
    Windows to update an area larger than the window; that update fails and leaves
    stale, darker pixels behind."""
    rect = QRectF(rect)
    painter.setPen(Qt.NoPen)
    # Stacked layers: the shadow is darkest under the card and fades out over `spread` px
    target = shadow.alphaF() * backdrop.alphaF()
    if target > 0:
        layer = QColor(shadow)
        layer.setAlphaF(1 - (1 - target) ** (1 / spread))
        painter.setBrush(layer)
        for i in range(spread, 0, -1):
            painter.drawRoundedRect(rect.adjusted(-i, -i + offset, i, i + offset), radius + i, radius + i)
    painter.setBrush(backdrop)
    painter.drawRoundedRect(rect, radius, radius)


def get_colors():
    stored = settings.current().colors
    colors = {}
    for key in VALID_KEYS:
        c = QColor(stored[key]) if key in stored else QColor()
        colors[key] = c if c.isValid() else QColor(DEFAULT_COLORS[key])
    return colors


def set_color(key, color, save=True):
    if key not in VALID_KEYS:
        raise ValueError(f"Invalid color key: {key}")
    s = settings.current()
    s.colors = {**s.colors, key: color.name(QColor.NameFormat.HexArgb)}
    if save:
        s.save()


def reset_colors(keys):
    s = settings.current()
    s.colors = {k: v for k, v in s.colors.items() if k not in keys}
    if "backdrop" in keys:
        s.colors["backdrop"] = NEW_BACKDROP.name(QColor.NameFormat.HexArgb)
    s.save()
