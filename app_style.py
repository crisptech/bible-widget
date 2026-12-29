"""The look of the app's windows, light or dark as Windows is set: colours, and how buttons, lists and
text fields are drawn. The card on the desktop and the prayers have colours of their own."""

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QComboBox, QGridLayout, QHBoxLayout, QMenu, QStyleFactory, QToolButton, QWidget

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

READING_FONTS = ["Sitka Text", "Sitka", "Georgia", "Segoe UI"]
# To choose from, those of them Windows has: made for reading, and in Windows 10 and 11
FONTS = ("Segoe UI", "Calibri", "Verdana", "Trebuchet MS", "Sitka Text", "Georgia", "Cambria", "Constantia",
         "Palatino Linotype", "Times New Roman")


def installed_fonts():
    return [name for name in FONTS if QFontDatabase.hasFamily(name)]


def reading_fonts(chosen):
    """The font for the text of the Bible, and those that stand in for it."""
    return ([chosen] if chosen else []) + READING_FONTS


def card_font(chosen, size):
    """A font for the card on the desktop and the prayers."""
    font = QFont("Segoe UI", size)
    if chosen:
        font.setFamilies([chosen, "Segoe UI"])
    return font


def is_dark():
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def colors():
    return DARK if is_dark() else LIGHT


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


class Menu(QMenu):
    """A menu as Windows 11 draws them, rounded and in its colours; before it, in the app's."""

    def __init__(self, *args):
        super().__init__(*args)
        if _windows_menus():
            style = QStyleFactory.create("windows11")
            style.setParent(self)
            self.setStyle(style)

    def addMenu(self, title):
        menu = Menu(title, self)
        super().addMenu(menu)
        return menu


def apply(app):
    """Give the whole app its look; again when Windows changes between light and dark."""
    if not hasattr(app, "_bible_widget_style"):
        app._bible_widget_style = app.style().name()
        app.setStyle(QStyleFactory.create("Fusion"))
        app.styleHints().colorSchemeChanged.connect(lambda _: apply(app))
    c = colors()
    app.setPalette(_palette(c))
    app.setPalette(_palette({**c, "text": "#ffffff" if is_dark() else "#000000"}), "QMenu")
    app.setStyleSheet((_SHEET if _windows_menus() else _SHEET + _MENU_SHEET).format(**c))


class Bar(QWidget):
    """Two groups of controls, one at each end of a row; the second goes below the first where the
    window is too narrow for both, as it is sooner in some languages than in others."""

    def __init__(self, first, second):
        super().__init__()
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
            self._grid.addWidget(first, 0, 0, Qt.AlignLeft)
            self._grid.addWidget(second, rows - 1, 2 - rows, Qt.AlignRight)

    def _widths(self):
        return [group.minimumSizeHint().width() for group in self._groups]

    def minimumSizeHint(self):
        return QSize(max(self._widths()), super().minimumSizeHint().height())

    def _fit(self):
        self._arrange(1 if sum(self._widths()) + 24 <= self.width() else 2)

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


class Combo(QComboBox):
    """A drop-down list with an arrow in the text's colour."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        role = QPalette.ColorRole.PlaceholderText
        painter.setPen(QPen(self.palette().color(role), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x = 15 if self.layoutDirection() == Qt.RightToLeft else self.width() - 15
        y = self.height() / 2
        painter.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])
