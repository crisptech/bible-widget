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


def draw(style, scheme):
    """In a process of its own, as a program on that Windows: the contrast of the least readable words."""
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ.pop("QT_QPA_FONTDIR", None)
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QApplication
    qt = QApplication(["test", "-style", style])
    qt.styleHints().setColorScheme(Qt.ColorScheme[scheme])
    controller = isolate_widget()
    import app_style
    app_style.apply(qt)
    w = controller.AppController()
    menus = [w._menu, *(a.menu() for a in w._menu.actions() if a.menu())]
    lowest = []
    for menu in menus:
        menu.ensurePolished()
        menu.resize(menu.sizeHint())
        drawn = menu.grab().toImage()
        drawn.setDevicePixelRatio(1)
        picture = QImage(drawn.size(), QImage.Format_RGB32)
        picture.fill(QColor("#808080"))  # what shows through is neither dark nor light
        painter = QPainter(picture)
        painter.drawImage(0, 0, drawn)
        painter.end()
        scale = drawn.width() / menu.width()
        for action in menu.actions():
            if not action.isSeparator():
                area = menu.actionGeometry(action).adjusted(8, 4, -8, -4)
                area.setRect(*(round(n * scale) for n in area.getRect()))
                lowest.append(contrast(picture, area))
    print("contrast", len(menus), round(min(lowest), 1), qt.styleHints().colorScheme().name, flush=True)
    os._exit(0)


if __name__ == "__main__" and len(sys.argv) == 3:
    draw(*sys.argv[1:])

if sys.platform == "win32":
    cases = [(style, scheme) for style in ("windowsvista", "windows11") for scheme in ("Dark", "Light")]
    running = [subprocess.Popen([sys.executable, os.path.abspath(__file__), *case], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace") for case in cases]
    for (style, scheme), process in zip(cases, running):
        said = process.communicate(timeout=60)[0]
        answer = next((line.split()[1:] for line in said.splitlines() if line.startswith("contrast ")), None)
        R.check(f"the menu and its submenu can be read, style {style}, {scheme}", answer is not None
                and answer[0] == "2" and float(answer[1]) >= 4.5 and answer[2] == scheme, answer or said[-600:])
R.finish()
