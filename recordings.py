"""The Bibles read by people, for Listen: where a chapter is, when each verse begins in it, and the chapters
kept on this PC.

A chapter is downloaded when it is first listened to, and kept in the recordings folder. The Berean Standard
Bible has a file for each chapter; LibriVox has long files, of which a chapter is a part. study/times_<reader>.txt
says when each verse begins, and which file that was worked out from: any other file is not played, as its verses
could be marked in the wrong place."""

import functools
import hashlib
import logging
import os
import re
import bible_loader as bl
from paths import app_path, data_path
from settings import READERS, RECORDED

log = logging.getLogger("bible_widget")

SOURCES = {
    **{reader: f"https://openbible.com/audio/{reader}/" for reader in READERS},
    "armenta": "https://archive.org/download/bible_kjv_complete_2001_librivox/",
    "altman": "https://archive.org/download/biblewebcomplete_2510_librivox/",
    "khand": "https://archive.org/download/basicbible_oldtestament_2409_librivox/",
}
FOLDER = "recordings"
PLAYING = "playing.mp3"  # what is being listened to, from its first verse on
_FILE = re.compile(r"(BSB_\d\d_\w+|\w+_64kb_\d+|playing)\.mp3")


class Chapter:
    """One chapter of a recording: a line of study/times_<reader>.txt, with the file's name (and "@" where in it
    the chapter begins, if it is a part of it), the chapter's size and the start of its SHA-256, then when the
    first verse begins and how much later each next one does, in tenths of a second ("-" for a verse that is not
    read)."""

    def __init__(self, reader, line):
        self.reader = reader
        name, size, self.sha, *steps = line.split()
        self.size = int(size)
        self.file, _, part = name.partition("@")
        self.part = int(part) if part else None
        self.name = f"{self.file[:-4]}_{part}.mp3" if part else name  # on this PC
        self.starts, at = [], 0
        for step in steps:
            if step != "-":
                at += int(step)
            self.starts.append(None if step == "-" else at / 10)

    @property
    def url(self):
        return SOURCES[self.reader] + self.file

    @property
    def path(self):
        return data_path(FOLDER, self.reader, self.name)

    def is_right(self, data):
        return len(data) == self.size and hashlib.sha256(data).hexdigest().startswith(self.sha)

    def saved(self):
        """What is on this PC already, or None."""
        try:
            with open(self.path, "rb") as f:
                data = f.read()
        except OSError:
            return None
        return data if self.is_right(data) else None

    def save(self, data):
        """Keep it, to play it from there now and the next time. False if there is no room for it."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".tmp", "wb") as f:
                f.write(data)
            os.replace(self.path + ".tmp", self.path)
            return True
        except OSError as e:
            log.warning("Could not keep a recording: %s", e)
            return False


@functools.lru_cache(maxsize=2)
def _lines(reader):
    with open(app_path("study", f"times_{reader}.txt"), encoding="ascii") as f:
        return f.read().splitlines()


def find(translation, book, chapter, reader=None):
    """The recording of a chapter by this reader, or else by another one who reads this Bible, or None. A few
    chapters are left out: their file holds another one."""
    readers = RECORDED.get(translation, ())
    at = 0
    try:
        for name in bl.get_books(translation) if readers else ():
            chapters = bl.get_chapters(translation, name)
            if name == book:
                at += chapters.index(chapter)
                for reader in dict.fromkeys(([reader] if reader in readers else []) + list(readers)):
                    line = _lines(reader)[at]
                    if line != "-":
                        return Chapter(reader, line)
                return None
            at += len(chapters)
    except (OSError, ValueError, IndexError) as e:
        log.warning("No recording of %s %s: %s", book, chapter, e)
    return None


def _kept():
    for folder, _, names in os.walk(data_path(FOLDER)):
        for name in names:
            if _FILE.fullmatch(name.removesuffix(".tmp")):
                yield os.path.join(folder, name)


def size_kept():
    """How many bytes of recordings are on this PC."""
    total = 0
    for path in _kept():
        try:
            total += os.path.getsize(path)
        except OSError:
            pass
    return total


def delete_kept():
    """Delete the downloaded recordings, and nothing else that may be in their folder."""
    for path in list(_kept()):
        try:
            os.remove(path)
        except OSError as e:
            log.warning("Could not delete a recording: %s", e)
    for folder, _, _ in os.walk(data_path(FOLDER), topdown=False):
        try:
            os.rmdir(folder)
        except OSError:
            pass  # not empty
