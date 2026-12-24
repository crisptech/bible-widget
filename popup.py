"""A short message over the window it is about, gone after a moment. It is drawn by the app, so it
also shows while Windows' notifications are off (Do Not Disturb), and it takes no clicks or focus."""

from PySide6.QtCore import Qt, QEasingCurve, QPropertyAnimation, QRectF, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel

SHOW_MS, FADE_MS = 2200, 300


class Popup(QLabel):
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setTextFormat(Qt.PlainText)
        self.setAlignment(Qt.AlignCenter)
        self.setContentsMargins(22, 14, 22, 14)
        self.setStyleSheet("color: white; font: 600 11pt 'Segoe UI';")
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade)
        self._animation = QPropertyAnimation(self, b"windowOpacity", self)
        self._animation.setDuration(FADE_MS)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._animation.finished.connect(self.hide)

    def say(self, text, over):
        """Show `text` in the middle of the widget `over`, in place of any earlier message."""
        self._animation.stop()
        self.setWindowOpacity(1)
        self.setText(text)
        self.adjustSize()
        where = self.rect()
        where.moveCenter(over.mapToGlobal(over.rect().center()))
        screen = over.screen().availableGeometry()
        self.move(max(screen.left(), min(where.left(), screen.right() + 1 - self.width())),
                  max(screen.top(), min(where.top(), screen.bottom() + 1 - self.height())))
        self.show()
        self.raise_()
        self._timer.start(SHOW_MS)

    def _fade(self):
        self._animation.setStartValue(1.0)
        self._animation.setEndValue(0.0)
        self._animation.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor(80, 84, 94))
        painter.setBrush(QColor(28, 30, 36))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        painter.end()
        super().paintEvent(event)
