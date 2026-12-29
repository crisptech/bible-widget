"""Can the words in the menus be read, in the menu styles of Windows 10 and 11, dark and light?
Drawn by Windows itself (Qt's test screen draws these styles differently), but never shown."""

import os
import sys
import subprocess
from support import Results, isolate_widget

R = Results()


def contrast(picture, area):
    """How well what is drawn in an area stands out from its background: 1 is not at all, 21 is black on white."""
    def light(c):
        r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (c.redF(), c.greenF(), c.blueF()))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    shades = sorted(light(picture.pixelColor(x, y)) for x in range(area.left(), area.right())
                    for y in range(area.top(), area.bottom()))
    behind = shades[len(shades) // 2]
    return max((max(s, behind) + 0.05) / (min(s, behind) + 0.05) for s in (shades[0], shades[-1]))


# What can be chosen for the menus: the way Windows is set, colours of your own, also ones that can't be read by
# themselves (white on white, with a black bar) or hardly, and like the windows
CHOICES = [{}, {"menu_font": "Georgia", "menu_size": 14}, *({"menu_look": "own", "menu_colors": dict(zip(
    ("menu", "text", "highlight"), colors))} for colors in (
        ("#ffffff", "#ffffff", "#000000"), ("#000000", "#101010", "#ffffff"), ("#808080", "#7a7a7a", "#808080"),
        ("#5b1f3a", "#ffe9c9", "#8d3a5e"))),
    *({"menu_look": look, "window_look": colors} for colors in ("light", "dark", "sepia", "rose", "midnight", "forest", "plum")
      for look in ("app", ""))]


def draw(style, scheme):
    """In a process of its own, as a program on that Windows: the contrast of the least readable words."""
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ.pop("QT_QPA_FONTDIR", None)
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    qt = QApplication(["test", "-style", style])
    this_pc = qt.styleHints().colorScheme()
    qt.styleHints().setColorScheme(Qt.ColorScheme[scheme])
    controller = isolate_widget()
    import app_style
    app_style.apply(qt)
    w = controller.AppController()
    usual = {name: getattr(w.settings, name) for name in ("menu_look", "menu_colors", "menu_font", "menu_size")}
    lowest = []
    for choice in CHOICES:
        w.set_look(**{**usual, **choice})
        # What Windows draws itself has to be as dark as the app, or its words are lost on it
        as_dark = app_style.is_dark() == (qt.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        if len(lowest) == 0:
            as_dark = as_dark and qt.styleHints().colorScheme() == Qt.ColorScheme[scheme]
        lowest.append(measure(w._menu) if as_dark else 0)
    w.set_look(window_look="", **usual)
    print("contrast", round(min(lowest), 1), len(lowest), qt.styleHints().colorScheme() == this_pc,
          CHOICES[lowest.index(min(lowest))], flush=True)
    os._exit(0)


def measure(menu):
    """The least readable words in a menu and its submenu, also of the item under the mouse."""
    menus = [menu, *(a.menu() for a in menu.actions() if a.menu())]
    found = []
    for menu in menus:
        menu.ensurePolished()
        menu.resize(menu.sizeHint())
        items = [a for a in menu.actions() if not a.isSeparator()]
        found += read(menu, items)
        menu.setActiveAction(items[1])
        found += read(menu, items[1:2])
    return min(found) if len(menus) == 2 else 0


def read(menu, items):
    from PySide6.QtGui import QColor, QImage, QPainter
    drawn = menu.grab().toImage()
    drawn.setDevicePixelRatio(1)
    picture = QImage(drawn.size(), QImage.Format_RGB32)
    picture.fill(QColor("#808080"))  # what shows through is neither dark nor light
    painter = QPainter(picture)
    painter.drawImage(0, 0, drawn)
    painter.end()
    scale = drawn.width() / menu.width()
    found = []
    for action in items:
        area = menu.actionGeometry(action).adjusted(8, 4, -8, -4)
        area.setRect(*(round(n * scale) for n in area.getRect()))
        found.append(contrast(picture, area))
    return found


if __name__ == "__main__" and len(sys.argv) == 3:
    draw(*sys.argv[1:])

if sys.platform == "win32":
    cases = [(style, scheme) for style in ("windowsvista", "windows11") for scheme in ("Dark", "Light")]
    running = [subprocess.Popen([sys.executable, os.path.abspath(__file__), *case], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace") for case in cases]
    for (style, scheme), process in zip(cases, running):
        said = process.communicate(timeout=60)[0]
        answer = next((line.split()[1:] for line in said.splitlines() if line.startswith("contrast ")), None)
        R.check(f"the menu and its submenu can be read in every colour, style {style}, {scheme}", answer is not None
                and float(answer[0]) >= 4.5 and int(answer[1]) == len(CHOICES) and answer[2] == "True", answer or said[-600:])
R.finish()
