"""Plays the recordings of recordings.py. Imported when it is first used, as most people never do."""

import bisect
import logging
from PySide6.QtCore import QBuffer, QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from version import VERSION

log = logging.getLogger("bible_widget")


def request_for(chapter):
    request = QNetworkRequest(QUrl(chapter.url))
    request.setHeader(QNetworkRequest.UserAgentHeader, f"BibleWidget/{VERSION}")
    if chapter.part is not None:
        request.setRawHeader(b"Range", b"bytes=%d-%d" % (chapter.part, chapter.part + chapter.size - 1))
    request.setTransferTimeout(30000)
    return request


class Recording(QObject):
    """Plays as Speech speaks: `reading(n)` as part n begins, `ended()` after the last, also when it was stopped
    or failed. `loading(percent)` while a chapter is downloaded."""
    reading = Signal(int)
    ended = Signal()
    failed = Signal()
    loading = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._net = QNetworkAccessManager(self)
        self._reply = None
        self._player = None
        self._sound = None
        self._chapter, self._starts, self._at = None, [], -1
        self._speed = 1.0
        self.playing = self.paused = False

    def start(self, chapter, starts, speed=1.0):
        """Play from the first of `starts` (seconds, one for each part) to the end of the chapter."""
        self.stop()
        self._chapter, self._starts, self._at, self._speed = chapter, starts, -1, speed
        self.playing, self.paused = True, False
        data = chapter.saved()
        if data is None:
            self._download()
        else:
            self._play(data)

    def set_speed(self, speed):
        self._speed = speed
        if self._player is not None:
            self._player.setPlaybackRate(speed)

    def pause(self):
        self.paused = True
        if self._player is not None:
            self._player.pause()

    def resume(self):
        self.paused = False
        if self._player is not None:
            self._player.play()

    def stop(self):
        if self.playing:
            self._finish()
            self.ended.emit()

    def _finish(self):
        self.playing = self.paused = False
        reply, self._reply = self._reply, None
        if reply is not None:
            reply.abort()
        player, self._player = self._player, None
        if player is not None:
            player.blockSignals(True)
            player.stop()
            player.deleteLater()  # with the sound and its output, which belong to it

    def _fail(self, why):
        log.warning("Playing %s failed: %s", self._chapter.name, why)
        self.stop()
        self.failed.emit()

    # ----- Getting the chapter -----

    def _download(self):
        reply = self._reply = self._net.get(request_for(self._chapter))
        self.loading.emit(0)
        reply.downloadProgress.connect(lambda done, total: self._on_progress(reply, done))
        reply.finished.connect(lambda: self._on_downloaded(reply))

    def _on_progress(self, reply, done):
        if reply is not self._reply:
            return
        if done > self._chapter.size:
            return self._fail("not the file it should be")
        self.loading.emit(100 * done // self._chapter.size)

    def _on_downloaded(self, reply):
        reply.deleteLater()
        if reply is not self._reply:
            return  # stopped meanwhile
        self._reply = None
        if reply.error() != QNetworkReply.NoError:
            return self._fail(reply.errorString())
        data = bytes(reply.readAll())
        if not self._chapter.is_right(data):
            return self._fail("not the file it should be")
        self._chapter.save(data)
        self._play(data)

    # ----- Playing it -----

    def _play(self, data):
        player = self._player = QMediaPlayer(self)
        player.setAudioOutput(QAudioOutput(player))  # a new one each time: the sound device may have changed
        self._sound = QBuffer(player)
        self._sound.setData(data)
        self._sound.open(QBuffer.ReadOnly)
        player.mediaStatusChanged.connect(self._on_status)
        player.positionChanged.connect(self._on_position)
        player.errorOccurred.connect(lambda _, message: self._fail(message))
        player.setSourceDevice(self._sound, QUrl("chapter.mp3"))

    def _on_status(self, status):
        if status == QMediaPlayer.LoadedMedia and self._at < 0:
            self._player.setPlaybackRate(self._speed)
            self._player.setPosition(round(self._starts[0] * 1000))
            self._read(0)
            if self._player is not None and not self.paused:
                self._player.play()
        elif status == QMediaPlayer.EndOfMedia:
            self._finish()
            self.ended.emit()
        elif status == QMediaPlayer.InvalidMedia and self.playing:
            self._fail("it can't be played")

    def _on_position(self, position):
        at = bisect.bisect_right(self._starts, position / 1000) - 1
        if self._at >= 0 and at > self._at:  # only onward: right after a jump it can still say 0
            self._read(at)

    def _read(self, n):
        self._at = n
        self.reading.emit(n)
