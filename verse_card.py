"""The card on the desktop: it shows a verse, keeps its size and place, and stays behind other
windows, or on top of them if the settings say so. What to show, and everything else the app does, is up to app_controller."""

import sys
import os
import html
import re
import time
import logging
from PySide6.QtWidgets import QWidget, QApplication, QVBoxLayout, QLabel, QFrame, QGraphicsEffect, QLayout
from PySide6.QtGui import QColor, QFont, QPainter, QGuiApplication, QPixmap
from PySide6.QtCore import Qt, QTimer, QPoint, QRectF, QPropertyAnimation, QVariantAnimation, QEasingCurve, Signal
import crash_log
from app_style import card_font, letter_spacing
from settings import CARD_CORNERS, CARD_SIZES
from verses import is_rtl
import themes
from colors import luminance, muted_color, paint_card, rgba, separator_style

MIN_VERSE_PT = 10
REF_GAP, VERSE_GAP = 12, 16  # space above and below the separator
VERSE_LINE_HEIGHT = 120  # percent
FADE_MS = 350  # how long a new verse takes to come up

log = logging.getLogger("bible_widget")

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_uint
    ]
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

    HWND_TOPMOST = wintypes.HWND(-1)
    HWND_NOTOPMOST = wintypes.HWND(-2)
    HWND_BOTTOM = wintypes.HWND(1)
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010
    SW_SHOWNOACTIVATE = 4
    WM_SETTINGCHANGE = 0x001A
    WM_ENDSESSION = 0x0016
    DESKTOP_CLASSES = ("WorkerW", "Progman")

    def front_window():
        """The window in use, as (process id, window class), or None."""
        window = _user32.GetForegroundWindow()
        if not window:
            return None
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
        name = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(window, name, 64)
        return pid.value, name.value


ALIGN = {"left": Qt.AlignLeft | Qt.AlignAbsolute, "center": Qt.AlignHCenter, "right": Qt.AlignRight | Qt.AlignAbsolute}
# The shadow behind the words: copies of them this far away, each a little of it
_SHADOW_AT = [(x, y) for x in (-2, -1, 0, 1, 2) for y in (-1, 0, 1, 2, 3) if abs(x) + abs(y - 1) <= 2 and (x, y) != (0, 0)]
_SHADOW_STRENGTH = 0.16


class TextEffect(QGraphicsEffect):
    """How the words are drawn while they come up, and with a shadow behind them."""

    def __init__(self, label):
        super().__init__(label)
        self.opacity, self.shadow = 1.0, None  # the shadow's colour

    def boundingRectFor(self, rect):
        return rect.adjusted(-3, -3, 3, 4) if self.shadow else rect

    def draw(self, painter):
        at = QPoint()
        words = self.sourcePixmap(Qt.LogicalCoordinates, at, QGraphicsEffect.PadToEffectiveBoundingRect)
        if words.isNull():
            return
        if self.shadow:
            dark = QPixmap(words)
            tint = QPainter(dark)
            tint.setCompositionMode(QPainter.CompositionMode_SourceIn)
            tint.fillRect(dark.rect(), self.shadow)
            tint.end()
            painter.setOpacity(self.opacity * _SHADOW_STRENGTH)
            for x, y in _SHADOW_AT:
                painter.drawPixmap(at + QPoint(x, y), dark)
        painter.setOpacity(self.opacity)
        painter.drawPixmap(at, words)


class VerseCard(QWidget):
    menu_requested = Signal(QPoint)  # right-clicked, at this place on the screen
    double_clicked = Signal()
    screens_changed = Signal()       # a screen was added, removed or changed
    system_changed = Signal()        # Windows' own settings changed (a light or dark taskbar, say)

    def __init__(self, settings):
        super().__init__()
        self._settings = settings
        self.setWindowTitle("Bible Widget")
        # Tool: no taskbar button. DoesNotAcceptFocus: clicking it never steals focus
        # (WS_EX_NOACTIVATE). Not WindowStaysOnBottomHint: Qt would force the window back
        # to the bottom on every z-order change, so it could never rise after Win+D.
        # The bottom layer is managed by _set_layer instead.
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        if sys.platform != "win32":
            self.setWindowFlag(Qt.WindowStaysOnTopHint if settings.on_top else Qt.WindowStaysOnBottomHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        self._on_top = False
        self._peek_until = 0.0
        if sys.platform == "win32":
            # Win+D and clicks on the desktop bring the desktop to the front; while the
            # desktop is focused the widget is lifted above it, then dropped back down.
            self._desktop_timer = QTimer(self)
            self._desktop_timer.timeout.connect(self._watch_desktop)
            self._desktop_timer.start(400)

        self._drag_pos = None
        self._dragging = False
        self._resizing = False
        self._base_size = (384, 324)  # replaced with 20% x 30% of the screen below
        self._snap_anim = None
        self._fade = None

        self._colors = themes.widget_colors(settings)
        self._picture = None  # a painted theme's picture, and what it was painted for
        self._picture_key = None
        self._setup_fonts()
        self._setup_ui()

        self._base_size = self._size_for(self.home_screen())
        self.resize(*self._base_size)
        self.place()

        # A screen added, removed or changed (resolution, scaling): size and place the card again
        app = QApplication.instance()
        for screen in app.screens():
            screen.geometryChanged.connect(self._on_screens_changed)
        app.screenAdded.connect(lambda screen: (screen.geometryChanged.connect(self._on_screens_changed),
                                                self._on_screens_changed()))
        app.screenRemoved.connect(lambda _: self._on_screens_changed())

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and event_type == b"windows_generic_MSG":
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_SETTINGCHANGE:
                    QTimer.singleShot(0, self.system_changed.emit)
                elif msg.message == WM_ENDSESSION and msg.wParam:
                    # Windows ends the app right after this: not a crash
                    crash_log.mark_ended("Windows is shutting down or signing out")
            except (TypeError, ValueError):
                pass
        return super().nativeEvent(event_type, message)

    def contextMenuEvent(self, event):
        self.menu_requested.emit(event.globalPos())

    # ----- Desktop layering (Windows) -----

    def _set_layer(self, on_top):
        hwnd = int(self.winId())
        flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
        if on_top:
            _user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)
        else:
            _user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, flags)
            _user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, flags)
        self._on_top = on_top

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == "win32" and not self._on_top:
            QTimer.singleShot(0, lambda: self._set_layer(self._settings.on_top))

    def _watch_desktop(self):
        if not self.isVisible():
            return
        hwnd = int(self.winId())
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)

        pid, name = front_window() or (0, "")
        if pid == os.getpid():
            return  # our own menu or dialog has focus; leave the layer alone
        want_top = self._settings.on_top or name in DESKTOP_CLASSES or time.monotonic() < self._peek_until
        if want_top != self._on_top:
            self._set_layer(want_top)

    def apply_colors(self):
        """Show the theme, the colours and the rest of the look in the settings."""
        self._colors = themes.widget_colors(self._settings)
        self._apply_label_styles()
        if self._fade is None or self._fade.state() != QVariantAnimation.Running:
            self._set_text_opacity(1.0)
        self.update()

    def apply_size_and_font(self):
        self._setup_fonts()
        self.redisplay()
        self.place()

    def _apply_label_styles(self):
        text = self._colors["text"]
        self.ref_label.setStyleSheet(f"color: {rgba(muted_color(text))};")
        self.verse_label.setStyleSheet(f"color: {rgba(text)};")
        self.separator.setStyleSheet(separator_style(self._colors["separator"]))
        for label in (self.ref_label, self.verse_label):
            label.setAlignment(ALIGN[self._settings.text_align] | Qt.AlignVCenter)

    def bring_back(self):
        """Show the widget and lift it above other windows for a few seconds."""
        self.show()
        if sys.platform == "win32":
            hwnd = int(self.winId())
            if _user32.IsIconic(hwnd):
                _user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            self._peek_until = time.monotonic() + 4
            self._set_layer(True)
        else:
            self.raise_()
        self.place()

    def set_on_top(self, enabled):
        """Keep the card above other windows, or behind them."""
        self._settings.on_top = bool(enabled)
        self._settings.save()
        if sys.platform == "win32":
            self._set_layer(self._settings.on_top)
        else:
            shown = self.isVisible()
            self.setWindowFlag(Qt.WindowStaysOnBottomHint, not enabled)
            self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(enabled))
            self.setVisible(shown)  # changing its flags hides a window

    def set_snap(self, enabled):
        """Keep the card in the nearest corner, or wherever it is put."""
        self._settings.snap = bool(enabled)
        if enabled:
            self._snap_to_corner(self._settings.corner)
        else:
            self._settings.free_position = [self.x(), self.y()]
        self._settings.save()

    # ----- UI -----

    def _setup_fonts(self):
        self.verse_font = card_font(self._settings.card_font, 26)
        self.verse_font.setWeight(QFont.Medium)
        # On the font rather than in the stylesheet so text measurement includes it
        self.verse_font.setLetterSpacing(QFont.AbsoluteSpacing, letter_spacing(self._settings.card_font, 0.5))
        self.ref_font = card_font(self._settings.card_font, 9)
        self.ref_font.setWeight(QFont.DemiBold)
        self.ref_font.setCapitalization(QFont.AllUppercase)
        self.ref_font.setLetterSpacing(QFont.AbsoluteSpacing, letter_spacing(self._settings.card_font, 1.5))

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(50, 34, 50, 34)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignCenter)
        # The window size is managed by _fit_text_size, not by the labels' size hints
        layout.setSizeConstraint(QLayout.SetNoConstraint)

        # Same structure as the prayer window: small-caps reference, one separator, text
        self.ref_label = QLabel()
        self.ref_label.setFont(self.ref_font)
        self.ref_label.setAlignment(Qt.AlignCenter)
        self.ref_label.setWordWrap(True)
        layout.addWidget(self.ref_label)
        layout.addSpacing(REF_GAP)

        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.HLine)
        self.separator.setFixedHeight(1)
        layout.addWidget(self.separator)
        layout.addSpacing(VERSE_GAP)

        self.verse_label = QLabel()
        self.verse_label.setFont(self.verse_font)
        self.verse_label.setTextFormat(Qt.RichText)
        self.verse_label.setAlignment(Qt.AlignCenter)
        self.verse_label.setWordWrap(True)
        layout.addWidget(self.verse_label)
        self._verse_text = ""
        self.passage = None  # (reference, text) on show; the labels can hold trial text
        self.blanked = None  # what it looks like with blanks, for a verse being learned

        self._apply_label_styles()
        self._set_text_opacity(1.0)

    # ----- The passage -----

    def show_passage(self, ref, text, blanked=None):
        """Show a passage as large as fits; a very long one makes the card taller. `blanked`: what to show
        of it (HTML) while it is being learned by heart; `passage` is all of it all the same."""
        new = self.passage is not None and self.passage != (ref, text)
        self.passage, self.blanked = (ref, text), blanked
        self._set_passage(ref, text, blanked)
        self._fit_text_size()
        if new and self.isVisible():
            self._fade_in()

    def _fade_in(self):
        """Let a new verse come up softly. Nothing runs, and nothing is drawn differently, afterwards."""
        if self._fade is None:
            self._fade = QVariantAnimation(self)
            self._fade.setDuration(FADE_MS)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.valueChanged.connect(self._set_text_opacity)
        self._fade.stop()
        self._set_text_opacity(0.0)
        self._fade.start()

    def _set_text_opacity(self, value):
        shadow = None
        if self._settings.text_shadow:  # dark behind light words, light behind dark ones
            shadow = QColor(0, 0, 0) if luminance(self._colors["text"]) > 0.18 else QColor(255, 255, 255)
        for label in (self.ref_label, self.verse_label):
            if value >= 1.0 and not shadow:
                label.setGraphicsEffect(None)
                continue
            effect = label.graphicsEffect()
            if effect is None:
                effect = TextEffect(label)
                label.setGraphicsEffect(effect)
            if (effect.opacity, effect.shadow) != (value, shadow):
                effect.opacity, effect.shadow = value, shadow
                effect.updateBoundingRect()
                effect.update()

    def redisplay(self):
        """Put the card's own passage back, after fits() measured others on it."""
        if self.passage is not None:
            self.show_passage(*self.passage, self.blanked)

    def fits(self, ref, text):
        """Would this passage fit the card at its normal size? Leaves it on the labels: call
        show_passage or redisplay afterwards."""
        self._set_passage(ref, text)
        return self._fit_text_size(allow_grow=False)

    # ----- Position and snapping -----

    def _clamp_to_screen(self):
        screen = self._screen_at_center()
        if screen is None:
            return
        geo = screen.availableGeometry()
        x = max(geo.x(), min(self.x(), geo.x() + geo.width() - self.width()))
        y = max(geo.y(), min(self.y(), geo.y() + geo.height() - self.height()))
        self.move(x, y)

    def home_screen(self):
        """The screen the card belongs on. Saved as name@x,y: Windows names a screen after its
        monitor's model, so two monitors of the same model share a name and only their place
        tells them apart. A name alone (as 2.0.2 saved it), or a screen since moved, is found by
        its name."""
        saved = self._settings.screen
        if saved:
            screens = QApplication.screens()
            for s in screens:
                if screen_id(s) == saved:
                    return s
            name = saved.rpartition("@")[0] if re.fullmatch(r".*@-?\d+,-?\d+", saved) else saved
            for s in screens:
                if s.name() == name:
                    return s
        return QApplication.primaryScreen()

    def _screen_at_center(self):
        center = self.frameGeometry().center()
        return QGuiApplication.screenAt(center) or self.screen() or QApplication.primaryScreen()

    def place(self):
        """Put the widget where the saved settings say: a corner, or its free position."""
        if self._settings.snap or self._settings.free_position is None:
            self._snap_to_corner(self._settings.corner)
        else:
            self.move(*self._settings.free_position)
            self._clamp_to_screen()

    def _snap_to_corner(self, corner: str) -> None:
        screen = self.home_screen()
        if screen is None:
            return
        sg = screen.availableGeometry()
        margin = 20
        w = self.width()
        h = self.height()
        x = sg.x() + margin if corner in ("tl", "bl") else sg.x() + sg.width() - w - margin
        y = sg.y() + margin if corner in ("tl", "tr") else sg.y() + sg.height() - h - margin
        x = max(sg.x(), min(x, sg.x() + sg.width() - w))
        y = max(sg.y(), min(y, sg.y() + sg.height() - h))
        target = QPoint(x, y)
        if self.isVisible() and self.pos() != target:
            self._animate_to(target)
        else:
            self.move(target)

    def _animate_to(self, target: QPoint) -> None:
        if self._snap_anim is None:
            self._snap_anim = QPropertyAnimation(self, b"pos", self)
            self._snap_anim.setDuration(200)
            self._snap_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._snap_anim.stop()
        self._snap_anim.setStartValue(self.pos())
        self._snap_anim.setEndValue(target)
        self._snap_anim.start()

    def _size_for(self, screen):
        """The card's size before a long verse makes it taller: 20% x 30% of its screen, times the
        size chosen in Settings."""
        geo, times = screen.geometry(), CARD_SIZES[self._settings.card_size]
        return int(geo.width() * 0.2 * times), int(geo.height() * 0.3 * times)

    def _set_passage(self, ref, text, blanked=None):
        """Show a passage. The verse label holds rich text for the line spacing,
        so the plain text is kept for copying and measuring."""
        self._verse_text = text
        # Letter spacing pulls joined Arabic letters apart (and breaks ligatures such as الله)
        self.verse_font.setLetterSpacing(QFont.AbsoluteSpacing, 0 if is_rtl(text) else letter_spacing(self._settings.card_font, 0.5))
        self.ref_font.setLetterSpacing(QFont.AbsoluteSpacing, 0 if is_rtl(ref) else letter_spacing(self._settings.card_font, 1.5))
        self.verse_label.setFont(self.verse_font)
        self.ref_label.setFont(self.ref_font)
        self.ref_label.setText(ref)
        self.verse_label.setText(
            f'<div style="line-height: {VERSE_LINE_HEIGHT}%;">{blanked or html.escape(text)}</div>'
        )

    def _set_font_size(self, size, fw):
        """Apply a verse font size; returns the height the reference and verse need."""
        self.verse_font.setPointSize(size)
        self.verse_label.setFont(self.verse_font)
        self.ref_font.setPointSize(max(9, min(16, size // 2)))
        self.ref_label.setFont(self.ref_font)
        return self.verse_label.heightForWidth(fw) + self.ref_label.heightForWidth(fw)

    def _fit_text_size(self, allow_grow=True):
        """Use the largest font that fits the card, down to MIN_VERSE_PT.
        Returns True if the text fits at the normal size. If it does not and allow_grow
        is set, the widget grows taller for this passage only."""
        screen = self.home_screen() or self.screen()
        if screen is None:
            return True

        # For the screen the card is on (it may have moved to another, or changed)
        geo = screen.geometry()
        self._base_size = base_w, base_h = self._size_for(screen)
        screen_height = geo.height()
        base_size = max(14, min(60, screen_height // 30)) * CARD_SIZES[self._settings.card_size]
        total_len = len(self._verse_text) + len(self.ref_label.text())
        if total_len > 500:
            size = int(base_size * 0.55)
        elif total_len > 300:
            size = int(base_size * 0.70)
        elif total_len > 200:
            size = int(base_size * 0.85)
        elif total_len > 100:
            size = int(base_size)
        else:
            size = int(base_size * 1.15)
        size = max(MIN_VERSE_PT, min(72, size))

        layout = self.layout()
        margins = layout.contentsMargins()
        fw = max(50, base_w - margins.left() - margins.right())
        self.verse_label.setFixedWidth(fw)
        self.ref_label.setFixedWidth(fw)

        # The separator and the gaps around it
        chrome = margins.top() + margins.bottom() + REF_GAP + 1 + VERSE_GAP
        available_h = base_h - chrome

        need = self._set_font_size(size, fw)
        if need > available_h and size > MIN_VERSE_PT:
            # The largest smaller size that fits (a smaller font never needs more room),
            # found in a few layouts instead of one per point
            best, lo, hi = MIN_VERSE_PT, MIN_VERSE_PT, size - 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if self._set_font_size(mid, fw) <= available_h:
                    best, lo = mid, mid + 1
                else:
                    hi = mid - 1
            size = best
            need = self._set_font_size(size, fw)
        fits = need <= available_h

        if allow_grow:
            max_h = int(screen.availableGeometry().height() * 0.85)
            card_w = base_w
            if chrome + need > max_h:
                # Even the smallest font is too tall for the screen (a long verse on a small
                # screen): widen the card, up to half the screen, until the whole verse shows
                max_w = max(base_w, int(screen.availableGeometry().width() * 0.5))
                while chrome + need > max_h and card_w < max_w:
                    card_w = min(max_w, card_w + max(20, base_w // 4))
                    fw = max(50, card_w - margins.left() - margins.right())
                    self.verse_label.setFixedWidth(fw)
                    self.ref_label.setFixedWidth(fw)
                    need = self._set_font_size(size, fw)
            target_h = base_h if fits else min(max_h, chrome + need)
            if (self.width(), self.height()) != (card_w, target_h):
                self._resizing = True
                self.resize(card_w, target_h)
                self._resizing = False
                if self.isVisible():
                    self.place()
            layout.activate()
            self.update()
        return fits

    def _on_screens_changed(self, *_):
        QTimer.singleShot(1000, self._refit)

    def _refit(self):
        """Size the card for its screen again and put it back in place (not mid-drag)."""
        self.screens_changed.emit()
        if not self._dragging:
            self._fit_text_size()
            self.place()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._resizing:
            self._resizing = True
            self._fit_text_size()
            self._resizing = False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # The card is inset (15, 10) from the window edge to leave room for its shadow
        rect = self.rect().adjusted(15, 10, -15, -10)
        backdrop = QColor(self._colors["backdrop"])
        backdrop.setAlpha(max(1, backdrop.alpha()))  # where nothing at all is drawn, clicks go to the desktop
        radius = CARD_CORNERS[self._settings.card_corners]
        paint_card(painter, rect, backdrop, self._colors["shadow"], radius)
        if themes.is_painted(self._settings):
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(QRectF(rect), self._theme_picture(rect.size()))
        else:
            self._picture = self._picture_key = None

    def _theme_picture(self, size):
        """The theme's picture for a card of this size, painted once and kept until something it
        depends on changes: the theme, the day or the verse, the size, or the screen's scaling."""
        reference = self.passage[0] if self.passage else ""
        key = (self._settings.theme, themes.picture_seed(self._settings, reference), size, self.devicePixelRatioF(),
               CARD_CORNERS[self._settings.card_corners])
        if key != self._picture_key:
            self._picture = themes.paint_picture(key[0], key[1], size, key[3], key[4])
            self._picture_key = key
        return self._picture

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint()
            self._dragging = True
            if self._snap_anim is not None:
                self._snap_anim.stop()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None:
            delta = event.globalPosition().toPoint() - self._drag_pos
            self.move(self.pos() + delta)
            self._drag_pos = event.globalPosition().toPoint()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            return
        self._drag_pos = None
        self._dragging = False
        screen = self._screen_at_center()
        if screen is None:
            return
        self._settings.screen = screen_id(screen)
        if not self._settings.snap:
            self._clamp_to_screen()
            self._settings.free_position = [self.x(), self.y()]
            self._settings.save()
            self._fit_text_size()  # sized for the screen it was dropped on
            return
        sg = screen.availableGeometry()
        center = self.frameGeometry().center()
        left = center.x() - sg.x() < sg.width() / 2
        top = center.y() - sg.y() < sg.height() / 2
        self._settings.corner = ("t" if top else "b") + ("l" if left else "r")
        self._settings.save()
        self._fit_text_size()  # sized for the screen it was dropped on
        self._snap_to_corner(self._settings.corner)


def screen_id(screen):
    """A screen's name and place, which tell apart two monitors of the same model."""
    geo = screen.geometry()
    return f"{screen.name()}@{geo.x()},{geo.y()}"
