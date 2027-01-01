"""The look of the app's windows, light or dark as Windows is set: colours, and how buttons, lists and
text fields are drawn. The card on the desktop and the prayers have colours of their own."""

import functools
import logging
from PySide6.QtCore import Qt, QEvent, QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPainter, QPalette, QPen, QRawFont
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QMenu, QStyle, QStyleFactory, QStyleOptionButton,
    QToolButton, QWidget
)
import settings
from colors import contrast_ratio, mix, readable_on
from paths import app_path

LIGHT = {
    "window": "#f3f3f1", "surface": "#ffffff", "raised": "#ffffff", "hover": "#ebebe8", "pressed": "#deded9",
    "line": "#d9d9d4", "field_line": "#b9b9b2", "text": "#1d1e21", "muted": "#66686e", "accent": "#8a5a00",
    "on_accent": "#ffffff", "selected": "#f7e7c4", "on_selected": "#1d1e21", "scroll": "#c2c2bb",
    "yellow": "#fdeb8e", "green": "#c9ecb4", "blue": "#bfe0fa", "pink": "#fbcadb", "purple": "#dfd0f7",
}
DARK = {
    "window": "#17191d", "surface": "#1f2227", "raised": "#2a2e34", "hover": "#343941", "pressed": "#3e444d",
    "line": "#33373e", "field_line": "#4c525b", "text": "#e9e8e4", "muted": "#a0a3aa", "accent": "#f0c36a",
    "on_accent": "#1d1a12", "selected": "#4a3d1f", "on_selected": "#fbf6ea", "scroll": "#4b515a",
    "yellow": "#6b5a12", "green": "#30582b", "blue": "#1f4f73", "pink": "#74304c", "purple": "#50397d",
    "yellow_dot": "#e0c341", "green_dot": "#79c06a", "blue_dot": "#5aa9e0", "pink_dot": "#e0749c", "purple_dot": "#a283e0",
}


def _look(base, window, text, accent):
    """A look in other colours, light or dark as `base` is: its shades between the window and the words."""
    dark = base is DARK

    def shade(light_share, dark_share):
        return mix(window, text, dark_share if dark else light_share).name()
    return {**base, "window": window, "text": text, "accent": accent,
            "surface": shade(0, 0.04) if dark else mix(window, "#ffffff", 0.55).name(),
            "raised": shade(0, 0.09) if dark else mix(window, "#ffffff", 0.7).name(),
            "hover": shade(0.05, 0.14), "pressed": shade(0.11, 0.19), "line": shade(0.13, 0.13),
            "field_line": shade(0.3, 0.28), "scroll": shade(0.24, 0.25), "muted": mix(text, window, 0.28).name(),
            "on_accent": mix(window, "#000000", 0.2).name() if dark else "#ffffff",
            "selected": mix(window, accent, 0.26).name(), "on_selected": text}


LOOKS = {"light": LIGHT, "dark": DARK,
         "sepia": _look(LIGHT, "#f3e9d2", "#3a2d1c", "#874a0a"), "rose": _look(LIGHT, "#f9ebee", "#3b2229", "#a12c4c"),
         "midnight": _look(DARK, "#0f1a30", "#e2e9f6", "#8db4ff"), "forest": _look(DARK, "#12211a", "#e3ece4", "#98d08a"),
         "plum": _look(DARK, "#25162d", "#f0e6f3", "#e0a3ec")}
_DARK_LOOKS = ("dark", "midnight", "forest", "plum")

READING_FONTS = ["Sitka Text", "Sitka", "Georgia", "Segoe UI"]
DYSLEXIC = "OpenDyslexic"  # comes with the app: heavier at the foot of each letter, to tell them apart
# To choose from, those of them Windows has: made for reading, and in Windows 10 and 11
FONTS = (DYSLEXIC, "Segoe UI", "Calibri", "Verdana", "Trebuchet MS", "Sitka Text", "Georgia", "Cambria", "Constantia",
         "Palatino Linotype", "Times New Roman")


# Pictures and signs instead of letters, and drawn in fixed sizes
_NO_LETTERS = ("Marlett", "Modern", "Roman", "Script", "Terminal", "System", "Fixedsys", "Symbol", "OpenSymbol", "Webdings",
               "Wingdings", "Wingdings 2", "Wingdings 3", "Segoe MDL2 Assets", "Segoe Fluent Icons", "HoloLens MDL2 Assets")


@functools.lru_cache(maxsize=None)
def load_own_font():
    """Make the font that comes with the app known to Qt. Not installed in Windows."""
    for style in ("Regular", "Bold"):
        if QFontDatabase.addApplicationFont(app_path("fonts", f"{DYSLEXIC}-{style}.otf")) < 0:
            logging.getLogger("bible_widget").warning("Could not load the %s font (%s)", DYSLEXIC, style)


def even(font, chosen):
    """The font that comes with the app is thin and uneven in small sizes when fitted to whole pixels."""
    if chosen == DYSLEXIC:
        load_own_font()
        font.setHintingPreference(QFont.PreferNoHinting)
    return font


def letter_spacing(chosen, usual):
    """Between the letters, in pixels: that font has its own, and more of it."""
    return 0 if chosen == DYSLEXIC else usual


def installed_fonts():
    load_own_font()
    return [name for name in FONTS if QFontDatabase.hasFamily(name)]


def other_fonts():
    """The other fonts on this PC, also those you installed yourself."""
    return [name for name in QFontDatabase.families() if name not in FONTS and name not in _NO_LETTERS
            and not name.startswith("@") and settings.is_font(name)]


def _there(names):
    """Those of these fonts that this PC has."""
    return [name for name in names if name and QFontDatabase.hasFamily(name)] or ["Segoe UI"]


def reading_fonts(chosen, text):
    """The font for a text of the Bible, and those that stand in for it if it lacks a letter. Only
    then: for a list of fonts Qt first looks through every font on the PC, which takes a quarter of
    a second, or several when the PC is busy."""
    if chosen == DYSLEXIC:
        load_own_font()
    names = _there([chosen] + READING_FONTS)
    font = _raw_font(names[0])
    return names[:1] if all(c.isspace() or font.supportsCharacter(ord(c)) for c in set(text)) else names


@functools.lru_cache(maxsize=4)
def _raw_font(name):
    return QRawFont.fromFont(QFont(name))


def card_font(chosen, size):
    """A font for the card on the desktop and the prayers."""
    font = even(QFont("Segoe UI", size), chosen)
    if chosen:
        font.setFamilies(_there([chosen, "Segoe UI"]))
    return font


def is_dark():
    look = settings.current().window_look
    if look:
        return look in _DARK_LOOKS
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def colors():
    return LOOKS.get(settings.current().window_look) or (DARK if is_dark() else LIGHT)


def dot_color(name):
    """A highlight colour as a small dot: in dark windows the ones behind the text are too dim for that."""
    c = colors()
    return QColor(c.get(name + "_dot", c[name]))


def _palette(c):
    p = QPalette()
    roles = QPalette.ColorRole
    for role, name in ((roles.Window, "window"), (roles.WindowText, "text"), (roles.Base, "surface"),
                       (roles.AlternateBase, "window"), (roles.Text, "text"), (roles.Button, "raised"),
                       (roles.ButtonText, "text"), (roles.Highlight, "selected"), (roles.HighlightedText, "on_selected"),
                       (roles.Link, "accent"), (roles.PlaceholderText, "muted"), (roles.ToolTipBase, "raised"),
                       (roles.ToolTipText, "text"), (roles.Accent, "accent"), (roles.Mid, "line")):
        p.setColor(role, QColor(c[name]))
    for role in (roles.WindowText, roles.Text, roles.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor(c["muted"]))
    return p


_SHEET = """
QToolTip {{ background: {raised}; color: {text}; border: 1px solid {line}; padding: 4px; }}
QPushButton, QToolButton {{
    background: {raised}; color: {text}; border: 1px solid {line}; border-radius: 6px; padding: 6px 14px; min-height: 18px; }}
QPushButton:hover, QToolButton:hover {{ background: {hover}; }}
QPushButton:pressed, QToolButton:pressed, QToolButton:checked {{ background: {pressed}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {accent}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {muted}; background: transparent; }}
QPushButton[main="true"] {{ background: {accent}; color: {on_accent}; border-color: {accent}; font-weight: 600; }}
QPushButton[main="true"]:disabled {{ background: transparent; color: {muted}; border-color: {line}; }}
QToolButton[arrow="true"] {{ padding: 0 0 4px 0; }}
QToolButton[small="true"] {{ padding: 0; }}
QToolButton:checked {{ border-color: {accent}; }}
QLineEdit, QComboBox {{
    background: {surface}; color: {text}; border: 1px solid {field_line}; border-radius: 6px; padding: 6px 10px; min-height: 18px;
    selection-background-color: {selected}; selection-color: {on_selected}; }}
QComboBox {{ padding: 6px 12px; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {accent}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: none; }}
QComboBox QAbstractItemView {{ background: {raised}; color: {text}; border: 1px solid {line}; outline: 0;
    selection-background-color: {selected}; selection-color: {on_selected}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {line}; top: -1px; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; color: {muted}; border: none; border-bottom: 2px solid transparent;
    padding: 9px 14px; margin: 0 2px; }}
QTabBar::tab:hover {{ color: {text}; }}
QTabBar::tab:selected {{ color: {text}; border-bottom-color: {accent}; font-weight: 600; }}
QTabBar::tab:focus {{ color: {accent}; }}
QTreeWidget, QListWidget, QTextBrowser, QPlainTextEdit {{ background: {surface}; color: {text}; border: 1px solid {line}; border-radius: 8px; outline: 0; }}
QPlainTextEdit {{ padding: 6px; }}
QPlainTextEdit:focus {{ border-color: {accent}; }}
QSplitter::handle {{ background: transparent; }}
QTreeWidget::item {{ padding: 6px 4px; border: none; }}
QTreeWidget::item:hover, QListWidget::item:hover {{ background: {hover}; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: {selected}; color: {on_selected}; }}
QListWidget::item {{ padding: 7px 10px; border-radius: 6px; }}
QHeaderView::section {{ background: {surface}; color: {muted}; border: none; border-bottom: 1px solid {line}; padding: 7px 6px; }}
QHeaderView {{ background: {surface}; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: {scroll}; border-radius: 4px; }}
QScrollBar::handle:vertical {{ min-height: 36px; }}
QScrollBar::handle:horizontal {{ min-width: 36px; }}
QScrollBar::handle:hover {{ background: {muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QLabel[muted="true"] {{ color: {muted}; }}
QFrame[panel="true"] {{ background: {surface}; border: 1px solid {line}; border-radius: 8px; }}
QProgressBar {{ background: {pressed}; border: none; border-radius: 4px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 4px; }}
"""


# Where Windows does not draw the menus itself
_MENU_SHEET = """
QMenu {{ background: {raised}; color: {text}; border: 1px solid {line}; padding: 5px; }}
QMenu::item {{ padding: 6px 26px; border-radius: 4px; }}
QMenu::item:selected {{ background: {hover}; }}
QMenu::item:disabled {{ color: {muted}; }}
QMenu::separator {{ height: 1px; background: {line}; margin: 5px 8px; }}
"""


def _windows_menus():
    """Whether Windows' own menus are used: only Windows 11's. Those of Windows 10 stay light in
    dark mode, where the words on them are white."""
    return getattr(QApplication.instance(), "_bible_widget_style", "") == "windows11"


# In the colours chosen in Settings, rounded as Windows 11's are
_OWN_MENU_SHEET = """
QMenu {{ background: {menu}; color: {text}; border: 1px solid {line}; border-radius: 8px; padding: 5px; }}
QMenu::item {{ background: transparent; padding: 6px 26px; border-radius: 4px; }}
QMenu::item:selected {{ background: {highlight}; color: {on_highlight}; }}
QMenu::item:disabled {{ background: transparent; color: {muted}; }}
QMenu::separator {{ height: 1px; background: {line}; margin: 5px 8px; }}
"""
MENU_COLORS = (("menu", "raised"), ("text", "text"), ("highlight", "pressed"))  # yours, and what they are until you choose


def menu_colors():
    """Your colours for the menus: {"menu", "text", "highlight"}, as chosen."""
    chosen, usual = settings.current().menu_colors, colors()
    picked = {name: QColor(chosen.get(name, "")) for name, _ in MENU_COLORS}
    return {name: picked[name] if picked[name].isValid() else QColor(usual[default]) for name, default in MENU_COLORS}


def menu_words_changed():
    """Whether the colour you chose for the words can't be read on one of the others, and black or white is used there."""
    c = menu_colors()
    return any(readable_on(c[behind], c["text"]) != c["text"] for behind in ("menu", "highlight"))


def _menu_sheet():
    """How a menu is drawn, or "" for the way Windows is set."""
    look = settings.current().menu_look
    if not look:
        return ""
    c = menu_colors() if look == "own" else {name: QColor(colors()[default]) for name, default in MENU_COLORS}
    text = readable_on(c["menu"], c["text"])
    muted = next(m for m in (mix(text, c["menu"], share) for share in (0.4, 0.3, 0.2, 0.1, 0))
                 if contrast_ratio(m, c["menu"]) >= 3 or m == text)
    return _OWN_MENU_SHEET.format(menu=c["menu"].name(), text=text.name(), line=mix(c["menu"], text, 0.2).name(),
                                  highlight=c["highlight"].name(), on_highlight=readable_on(c["highlight"], c["text"]).name(),
                                  muted=muted.name())


class Menu(QMenu):
    """A menu as Windows 11 draws them, rounded and in its colours; before it, in the app's. Or in the
    colours, font and size chosen in Settings."""

    def __init__(self, *args):
        super().__init__(*args)
        chosen = settings.current()
        sheet = _menu_sheet()
        if chosen.menu_font or chosen.menu_size:
            font = self.font()
            if chosen.menu_font:
                font.setFamilies(_there([chosen.menu_font, "Segoe UI"]))
            if chosen.menu_size:
                font.setPointSize(chosen.menu_size)
            self.setFont(even(font, chosen.menu_font))
        if sheet:
            self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
            self.setAttribute(Qt.WA_TranslucentBackground)  # what is outside the round corners
            self.setStyleSheet(sheet)
        elif _windows_menus():
            style = QStyleFactory.create("windows11")
            style.setParent(self)
            self.setStyle(style)

    def addMenu(self, title):
        menu = Menu(title, self)
        super().addMenu(menu)
        return menu


def apply(app):
    """Give the whole app its look; again when Windows changes between light and dark, or you choose another."""
    if not hasattr(app, "_bible_widget_style"):
        app._bible_widget_style = app.style().name()
        app.setStyle(QStyleFactory.create("Fusion"))
        app.styleHints().colorSchemeChanged.connect(lambda _: apply(app))
    look = settings.current().window_look  # also for what Windows draws: title bars, and its menus
    scheme = Qt.ColorScheme.Unknown if not look else Qt.ColorScheme.Dark if look in _DARK_LOOKS else Qt.ColorScheme.Light
    if scheme != getattr(app, "_bible_widget_scheme", Qt.ColorScheme.Unknown):
        app._bible_widget_scheme = scheme
        app.styleHints().setColorScheme(scheme)
    c = colors()
    app.setPalette(_palette(c))
    app.setPalette(_palette({**c, "text": "#ffffff" if is_dark() else "#000000"}), "QMenu")
    app.setStyleSheet((_SHEET if _windows_menus() else _SHEET + _MENU_SHEET).format(**c))


class Bar(QWidget):
    """Two groups of controls, one at each end of a row; the second goes below the first where the
    window is too narrow for both, as it is sooner in some languages than in others. With `together`,
    both stand at the end of the row, for more buttons than fit there."""

    def __init__(self, first, second, together=False):
        super().__init__()
        self._together = together
        self._groups = []
        for widgets in (first, second):
            group = QWidget()
            row = QHBoxLayout(group)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)
            for widget in widgets:
                row.addWidget(widget)
            self._groups.append(group)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(8)
        self._grid.setColumnStretch(0, 1)
        self._rows = 0
        self._arrange(1)

    def _arrange(self, rows):
        if rows != self._rows:
            self._rows = rows
            first, second = self._groups
            self._grid.addWidget(first, 0, 0, Qt.AlignRight if self._together else Qt.AlignLeft)
            self._grid.addWidget(second, rows - 1, 2 - rows, Qt.AlignRight)

    def _widths(self):
        return [group.minimumSizeHint().width() for group in self._groups]

    def minimumSizeHint(self):
        return QSize(max(self._widths()), super().minimumSizeHint().height())

    def sizeHint(self):
        size = super().sizeHint()
        if self._together:  # all in one row, also while it is on two: it goes back when there is room
            size.setWidth(sum(self._widths()) + self._grid.spacing())
        return size

    def _fit(self):
        self._arrange(1 if sum(self._widths()) + (self._grid.spacing() if self._together else 24) <= self.width() else 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def event(self, event):
        if event.type() == QEvent.LayoutRequest:  # a label got longer, or a button came or went
            self._fit()
        return super().event(event)


class Swatch(QToolButton):
    """A round button in one of the highlight colours; "" is the one that takes the highlight away."""

    def __init__(self, color, label):
        super().__init__()
        self.color = color
        self.setFixedSize(26, 26)
        self.setToolTip(label)
        self.setAccessibleName(label)
        self.setCheckable(True)

    def paintEvent(self, event):
        c = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.35)
        ring = self.isChecked() or self.hasFocus() or (self.underMouse() and self.isEnabled())
        painter.setPen(QPen(QColor(c["accent" if ring else "field_line"]), 2 if ring else 1))
        painter.setBrush(dot_color(self.color) if self.color else Qt.NoBrush)
        painter.drawEllipse(QRectF(4, 4, 18, 18))
        if not self.color:
            painter.setPen(QPen(QColor(c["muted"]), 1.6))
            painter.drawLine(QPointF(8.5, 17.5), QPointF(17.5, 8.5))


class CheckBox(QCheckBox):
    """A box that can be seen in every window colour: Fusion mixes its own from the background, and
    hardly differs from it in the dark ones."""
    BOX = 16
    GAP = 6  # more than Fusion leaves between the box and its words

    def _roomy(self, size):
        return (size + QSize(self.GAP, 0)).expandedTo(QSize(0, 26))

    def sizeHint(self):
        return self._roomy(super().sizeHint())

    def minimumSizeHint(self):
        return self._roomy(super().minimumSizeHint())

    def paintEvent(self, event):
        option = QStyleOptionButton()
        self.initStyleOption(option)
        c, style = colors(), self.style()
        indicator = QRectF(style.subElementRect(QStyle.SE_CheckBoxIndicator, option, self))
        box = QRectF(0, 0, self.BOX, self.BOX)
        box.moveCenter(indicator.center())
        box.moveLeft(min(max(0, box.left()), self.width() - self.BOX))  # it is wider than Fusion's
        label = QStyleOptionButton(option)
        label.rect = style.subElementRect(QStyle.SE_CheckBoxContents, option, self).translated(
            -self.GAP if self.layoutDirection() == Qt.RightToLeft else self.GAP, 0)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        style.drawControl(QStyle.CE_CheckBoxLabel, label, painter, self)
        on, lit = self.isChecked(), self.underMouse() or self.hasFocus()
        painter.setPen(QPen(QColor(c["accent"] if on or lit else c["muted"]), 1.2))
        painter.setBrush(QColor(c["accent"] if on else c["surface"]))
        painter.drawRoundedRect(box.adjusted(0.6, 0.6, -0.6, -0.6), 3, 3)
        if on:
            painter.setPen(QPen(QColor(c["on_accent"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            x, y = box.left(), box.top()
            painter.drawPolyline([QPointF(x + 4, y + 8.3), QPointF(x + 7, y + 11.2), QPointF(x + 12, y + 5)])
        if self.hasFocus():
            painter.setPen(QPen(QColor(c["accent"]), 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)


class Combo(QComboBox):
    """A drop-down list with an arrow in the text's colour."""

    in_own_fonts = False  # a list of fonts, each written in itself

    def showPopup(self):
        if self.in_own_fonts:  # only now: every font has to be opened for it, which takes a moment
            self.in_own_fonts = False
            for i in range(self.count()):
                if self.itemData(i):
                    self.setItemData(i, even(QFont(self.itemData(i), 10), self.itemData(i)), Qt.FontRole)
        super().showPopup()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        role = QPalette.ColorRole.PlaceholderText
        painter.setPen(QPen(self.palette().color(role), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x = 15 if self.layoutDirection() == Qt.RightToLeft else self.width() - 15
        y = self.height() / 2
        painter.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])
