"""Plays the recordings of recordings.py. Imported when it is first used, as most people never do."""

import bisect
import logging
import os
from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from paths import data_path
from recordings import FOLDER, PLAYING
from version import VERSION

log = logging.getLogger("bible_widget")

# Seconds of silence before the first word. Qt loses up to 0.45 s of the sound as it starts, and
# headphones that were asleep can lose more
LEAD = 1.0
# MP3: samples in a second and thousands of bits in a second, for version 1 (3 in the file) and the later ones
_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}
_BITS = {3: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)}
_BITS[2] = _BITS[0] = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)


def _frame_size(data, at):
    """How many bytes the MP3 frame here has, or 0 if none begins here."""
    if data[at] != 0xFF or data[at + 1] >> 5 != 7:
        return 0
    version, layer, bits, rate = data[at + 1] >> 3 & 3, data[at + 1] >> 1 & 3, data[at + 2] >> 4, data[at + 2] >> 2 & 3
    if layer != 1 or version == 1 or bits in (0, 15) or rate == 3:
        return 0
    return (144 if version == 3 else 72) * _BITS[version][bits] * 1000 // _RATES[version][rate] + (data[at + 2] >> 1 & 1)


def _info_size(frame):
    """How many bytes say what a frame's sound is like, before the sound."""
    first, mono = frame[1] >> 3 & 3 == 3, frame[3] >> 6 == 3
    return (17 if mono else 32) if first else (9 if mono else 17)


def _silenced(data, at, size):
    """This frame without its sound. Its bytes stay: the next one's sound can begin in them."""
    frame = bytearray(data[at:at + size])
    info = 4 if frame[1] & 1 else 6
    begins = frame[info], frame[info + 1] & 0x80 if frame[1] >> 3 & 3 == 3 else 0  # where its own sound began
    frame[info:info + _info_size(frame)] = bytes(_info_size(frame))
    frame[info:info + 2] = begins
    return bytes(frame)


def with_lead(data, start, lead):
    """(MP3 data with `lead` seconds of silence and then the sound from `start` seconds on, how many seconds
    earlier than in `data` everything comes in it). The sound itself is copied as it is."""
    at = 0
    if data[:3] == b"ID3":
        at = 10 + (data[6] << 21 | data[7] << 14 | data[8] << 7 | data[9])
    frames = []
    while at + 4 <= len(data):
        size = _frame_size(data, at)
        if size:
            frames.append((at, size))
        at += size or 1
    if not frames:
        raise ValueError("no sound in it")
    at = frames[0][0]
    version = data[at + 1] >> 3 & 3
    rate, samples = _RATES[version][data[at + 2] >> 2 & 3], 1152 if version == 3 else 576
    unheard = 0
    if any(mark in data[at:at + 64] for mark in (b"Xing", b"Info")):  # not sound; and players skip what the encoder put first
        frames, unheard = frames[1:] or frames, 1105
    first = min(int((start * rate + unheard) / samples), len(frames) - 1)
    before = min(2, first)
    at = frames[first][0]
    header = bytes((data[at], data[at + 1] | 1, data[at + 2] & ~2, data[at + 3]))
    silent = header + bytes(_frame_size(header, 0) - 4)
    count = max(before, round(lead * rate / samples))
    # How many frames there are: players guess the length from the first ones, and count the time only that far
    said = bytearray(silent)
    tag = b"Xing" + (1).to_bytes(4, "big") + (count + len(frames) - first).to_bytes(4, "big")
    said[4 + _info_size(silent):4 + _info_size(silent) + len(tag)] = tag
    return (bytes(said) + silent * (count - before) + b"".join(_silenced(data, *frame) for frame in frames[first - before:first])
            + data[at:], (first * samples - unheard) / rate - count * samples / rate)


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
        self._chapter, self._starts, self._at = None, [], -1
        self._earlier = 0.0  # how much earlier everything comes in what is played than in the chapter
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
            player.setSource(QUrl())  # lets go of the file now
            player.deleteLater()  # with its output, which belongs to it
            try:
                os.remove(data_path(FOLDER, PLAYING))
            except OSError:
                pass  # written over the next time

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
        if not self._chapter.save(data):
            return self._fail("there is no room to keep it")
        self._play(data)

    # ----- Playing it -----

    def _play(self, data):
        """From the first verse asked for, after a moment of silence, which takes a file of its own: what Qt
        loses as it starts was the first word. From a file, never from a QBuffer: Qt reads it on a thread of its
        own, which for a buffer made in Python needs Python's lock. The main thread holds that while stop() waits
        for the reading: the app froze."""
        path = data_path(FOLDER, PLAYING)
        try:
            sound, self._earlier = with_lead(data, self._starts[0], LEAD * self._speed)
            with open(path, "wb") as f:
                f.write(sound)
        except (OSError, ValueError) as e:
            return self._fail(e)
        player = self._player = QMediaPlayer(self)
        player.setAudioOutput(QAudioOutput(player))  # a new one each time: the sound device may have changed
        player.mediaStatusChanged.connect(self._on_status)
        player.positionChanged.connect(self._on_position)
        player.errorOccurred.connect(lambda _, message: self._fail(message))
        player.setSource(QUrl.fromLocalFile(path))

    def _on_status(self, status):
        if status == QMediaPlayer.LoadedMedia and self._at < 0:
            self._player.setPlaybackRate(self._speed)
            self._read(0)
            if self._player is not None and not self.paused:
                self._player.play()
        elif status == QMediaPlayer.EndOfMedia:
            self._finish()
            self.ended.emit()
        elif status == QMediaPlayer.InvalidMedia and self.playing:
            self._fail("it can't be played")

    def _on_position(self, position):
        at = bisect.bisect_right(self._starts, position / 1000 + self._earlier) - 1
        if self._at >= 0 and at > self._at:  # only onward: the silence comes before the first
            self._read(at)

    def _read(self, n):
        self._at = n
        self.reading.emit(n)
