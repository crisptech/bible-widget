"""The Berean Standard Bible read by one of three people, for Listen: which file a chapter is, when each verse
begins in it, and the chapters kept on this PC.

A chapter is downloaded from openbible.com when it is first listened to, and kept in the recordings folder.
study/times_<reader>.txt says when each verse begins, and which file that was worked out from: any other file
is not played, as its verses could be marked in the wrong place."""

import functools
import hashlib
import logging
import os
import re
import bible_loader as bl
from paths import app_path, data_path
from settings import RECORDED_BIBLE

log = logging.getLogger("bible_widget")

SITE = "https://openbible.com/audio/"
FOLDER = "recordings"
_FILE = re.compile(r"BSB_\d\d_\w+\.mp3")


class Chapter:
    """One chapter of a recording: a line of study/times_<reader>.txt, with the file's name, size and the start
    of its SHA-256, then when the first verse begins and how much later each next one does, in tenths of a
    second ("-" for a verse that is not read)."""

    def __init__(self, reader, line):
        self.reader = reader
        self.name, size, self.sha, *steps = line.split()
        self.size = int(size)
        self.starts, at = [], 0
        for step in steps:
            if step != "-":
                at += int(step)
            self.starts.append(None if step == "-" else at / 10)

    @property
    def url(self):
        return f"{SITE}{self.reader}/{self.name}"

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
        """Keep it for the next time. Without room for it, it is downloaded again."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".tmp", "wb") as f:
                f.write(data)
            os.replace(self.path + ".tmp", self.path)
        except OSError as e:
            log.warning("Could not keep a recording: %s", e)


@functools.lru_cache(maxsize=1)
def _lines(reader):
    with open(app_path("study", f"times_{reader}.txt"), encoding="ascii") as f:
        return f.read().splitlines()


def find(reader, book, chapter):
    """The recording of a chapter of the Berean Standard Bible, or None. A few of the files hold another chapter
    than they should: those are left out."""
    at = 0
    try:
        for name in bl.get_books(RECORDED_BIBLE):
            chapters = bl.get_chapters(RECORDED_BIBLE, name)
            if name == book:
                line = _lines(reader)[at + chapters.index(chapter)]
                return None if line == "-" else Chapter(reader, line)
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
