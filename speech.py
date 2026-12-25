"""Reading aloud with the voices Windows has. Imported when it is first used, as most people never do.

One verse is handed over at a time, and the next when it has been said. Qt has a queue for this, but with
the newer Windows voices ("winrt") it loses all but the last of what is put in it before the first begins."""

import logging
import math
from PySide6.QtCore import QLocale, QObject, QTimer, Signal
from PySide6.QtTextToSpeech import QTextToSpeech

log = logging.getLogger("bible_widget")
State = QTextToSpeech.State
ENGINES = ("winrt", "sapi")  # voices added in Windows' settings are only in the first


def _rate(engine, speed):
    """Qt's -1 to 1 for a speed (1.25: a quarter faster), which each engine takes differently."""
    if engine == "winrt":
        return (speed - 1) / 5 if speed >= 1 else (speed - 1) * 2
    return math.log(speed, 3)


class Speech(QObject):
    """`reading(n)` as part n begins, `ended()` after the last, also when it was stopped or failed."""
    reading = Signal(int)
    ended = Signal()
    failed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._engine = None
        self._language = None
        self._parts, self._at = [], -1
        self._speed = 1.0
        self.playing = self.paused = False
        self._saying = False  # a part was handed over and is not finished
        self._soon = QTimer(self, singleShot=True, interval=0)  # Qt must be done with one part before the next
        self._soon.timeout.connect(self._next)

    def find_voice(self, language):
        """Get a voice for a language code ("en"); whether there is one."""
        wanted = QLocale(language).language()
        if self._engine is not None and self._language == wanted:
            return True
        self.stop()
        for name in ENGINES if wanted != QLocale.Language.C else ():
            engine = QTextToSpeech(name, self)
            if engine.state() != State.Error and self._choose_voice(engine, wanted):
                if self._engine is not None:
                    self._engine.blockSignals(True)
                    self._engine.deleteLater()
                self._engine, self._language = engine, wanted
                engine.stateChanged.connect(self._on_state)
                engine.errorOccurred.connect(self._on_error)
                return True
            engine.deleteLater()
        return False

    @staticmethod
    def _choose_voice(engine, language):
        """The voice chosen in Windows if it speaks this language, or else the first that does."""
        if engine.voice().name() and engine.voice().locale().language() == language:
            return True
        for locale in engine.availableLocales():
            if locale.language() == language:
                engine.setLocale(locale)
                return True
        return False

    def start(self, parts, speed=1.0):
        self._parts, self._at, self._speed = parts, -1, speed
        self.playing, self.paused, self._saying = True, False, False
        if self._engine.state() == State.Ready:
            self._soon.start()
        else:  # still saying something: _on_state goes on when that has stopped
            self._engine.stop()

    def set_speed(self, speed):
        """From the next part on."""
        self._speed = speed

    def pause(self):
        """Going on starts at the beginning of the same part: after Qt's own pause the older voices
        ("sapi") do not always say when they are done."""
        self.paused = True
        self._soon.stop()
        if self._saying:
            self._saying = False
            self._at -= 1
            self._engine.stop()

    def resume(self):
        self.paused = False
        self._soon.start()

    def stop(self):
        if self.playing:
            self.playing = self.paused = False
            self._engine.stop()
            self.ended.emit()

    def _next(self):
        if not self.playing or self.paused or self._engine.state() != State.Ready:
            return
        self._at += 1
        while self._at < len(self._parts) and not any(c.isalpha() for c in self._parts[self._at]):
            self._at += 1  # nothing to say: the older voices would never finish it
        if self._at >= len(self._parts):
            self.playing = False
            return self.ended.emit()
        self._engine.setRate(_rate(self._engine.engine(), self._speed))
        self.reading.emit(self._at)
        if self.playing:  # not stopped by whoever was told
            self._saying = True
            self._engine.say(self._parts[self._at])

    def _on_state(self, state):
        if state == State.Speaking and (self.paused or not self.playing):
            self._engine.stop()  # this was asked for just before it could be heard
        elif state == State.Ready:
            self._saying = False
            if self.playing and not self.paused:
                self._soon.start()

    def _on_error(self, reason, message):
        log.warning("Reading aloud failed: %s, %s", reason, message)
        if self.playing:
            self.stop()
            self.failed.emit()
