"""Where the app's files live.

APP_DIR is the program: the source folder, or the folder holding BibleWidget.exe, with bibles/ and
prayers/ next to it. DATA_DIR is what is yours: settings, favorites, history and logs. Running from
source or from the unzipped download they are the same folder, so the whole app can be moved in one
piece. A copy put in place by the installer (which leaves INSTALLED_MARK next to the exe) keeps your
files in %LOCALAPPDATA%\\Bible Widget, where uninstalling leaves them alone.

SAFE_DIR, SAFE_NOTES_DIR, SAFE_PLANS_DIR and SAFE_LEARN_DIR hold a second copy of your favorites, your notes,
how far you are in a reading plan and the verses you are learning, away from both, so that deleting or
replacing a folder can't take them along."""

import os
import sys
import json
import time
import shutil
import hashlib
import logging
import datetime

FROZEN = getattr(sys, "frozen", False)
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
INSTALLED_MARK = "installed.txt"
_ANSI = "mbcs" if sys.platform == "win32" else "latin-1"  # Windows' own code page
log = logging.getLogger("bible_widget")


def is_installed(app_dir=None):
    """True for a copy the installer put in place."""
    return os.path.isfile(os.path.join(app_dir or APP_DIR, INSTALLED_MARK))


def _data_dir(app_dir):
    if not is_installed(app_dir):
        return app_dir
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "Bible Widget")


DATA_DIR = _data_dir(APP_DIR)
SAFE_DIR = os.path.join(os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming"),
                        "Bible Widget", "Favorites")
# Apart from the favorites: 2.3.1 and 2.4.0 look through that folder and take any other file for a damaged one
SAFE_NOTES_DIR = os.path.join(os.path.dirname(SAFE_DIR), "Notes")
SAFE_PLANS_DIR = os.path.join(os.path.dirname(SAFE_DIR), "Plans")
SAFE_LEARN_DIR = os.path.join(os.path.dirname(SAFE_DIR), "Learn")


def app_path(*parts):
    return os.path.join(APP_DIR, *parts)


def data_path(*parts):
    """Always looked up here, so tests can point DATA_DIR at a temp folder."""
    return os.path.join(DATA_DIR, *parts)


def safe_copy(safe_dir):
    """The second copy of this app's favorites, notes, reading plans or verses to learn. Each unzipped copy of the
    app has one of its own, named after its folder; the uninstaller knows the installed one's name."""
    if is_installed():
        return os.path.join(safe_dir, "installed.json")
    folder = os.path.normcase(os.path.realpath(DATA_DIR))
    return os.path.join(safe_dir, hashlib.sha256(folder.encode("utf-8", "replace")).hexdigest()[:16] + ".json")


def make_data_dir():
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
    except OSError:
        pass  # reported once the tray icon is up (folder_writable)


def write_text(path, text, encoding="utf-8", newline=None):
    """Replace a file's contents in one step: if the app is ended midway, the file holds the
    old contents or the new ones, never an empty or half-written file. (If another program keeps
    the file open for over a second, it is written in place instead.) Raises OSError."""
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding=encoding, newline=newline) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(10):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                # Another program has the file open (a backup or sync tool, a viewer): it usually
                # lets go within a moment. If not, write it in place rather than lose the save.
                if attempt == 9:
                    with open(path, "w", encoding=encoding, newline=newline) as f:
                        f.write(text)
                    os.remove(tmp)
                    return
                time.sleep(0.1)
    except BaseException:  # any failure: the old file stays and no temporary file is left
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def read_text(path):
    """A file people may edit by hand: UTF-8 with or without a byte order mark, or else Windows'
    own code page (what older editors save, e.g. "Português" in ANSI). A byte that code page
    can't read either (possible on Japanese, Chinese or Korean Windows) becomes U+FFFD instead of
    stopping the app. Raises OSError."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode(_ANSI, errors="replace")


def read_json(path):
    """A JSON file people may edit by hand (see read_text). Raises OSError if it can't be read
    and ValueError if it isn't JSON."""
    return json.loads(read_text(path))


class SavedFile:
    """A JSON file of yours that the app reads once and then writes. Its contents are never lost to
    a problem: one that can't be understood, or can't be opened just then, is moved aside as
    <name>.damaged-<date> before anything is written in its place."""

    def __init__(self, path):
        self.path = path
        self.blocked = False  # a file is there that could not be read

    def load(self, valid):
        """The file's contents, or None if there are none; `valid(data)` says if they make sense."""
        for attempt in range(10):
            try:
                data = read_json(self.path)  # also with a byte order mark, or saved in ANSI
                if valid(data):
                    return data
                log.warning("%s does not hold what it should", os.path.basename(self.path))
                self._keep_aside()
                return None
            except FileNotFoundError:
                return None
            except (ValueError, RecursionError):  # RecursionError: nested too deep to read
                log.exception("Could not read %s", os.path.basename(self.path))
                self._keep_aside()
                return None
            except OSError:  # a backup or sync tool has it open: it usually lets go in a moment
                if attempt == 9:
                    log.exception("Could not open %s", os.path.basename(self.path))
                    self.blocked = True
                else:
                    time.sleep(0.1)
        return None

    def _aside(self):
        return f"{self.path}.damaged-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}"

    def keep_as_is(self):
        """Keep a copy of the file as it is now, before a save leaves out a part that makes no sense."""
        kept = self._aside()
        try:
            shutil.copyfile(self.path, kept)
            log.warning("Kept a copy of %s as %s", os.path.basename(self.path), os.path.basename(kept))
        except OSError:
            log.exception("Could not keep a copy of %s", os.path.basename(self.path))

    def _keep_aside(self):
        kept = self._aside()
        self.blocked = True
        try:
            os.replace(self.path, kept)
            self.blocked = False
            log.warning("Kept %s as %s", os.path.basename(self.path), os.path.basename(kept))
        except FileNotFoundError:
            self.blocked = False
        except OSError:
            log.exception("Could not keep a copy of %s", os.path.basename(self.path))

    def save(self, data):
        if self.blocked:
            self._keep_aside()
            if self.blocked:
                return False  # still can't be moved: leave it rather than overwrite it
        try:
            # In one step: a crash never leaves a half-written file
            write_text(self.path, json.dumps(data, ensure_ascii=False, indent=1))
            return True
        except OSError:
            log.exception("Could not save %s", os.path.basename(self.path))
            return False


def folder_writable(folder=None):
    """True if a file can be created in `folder` (the app folder by default). In the unzipped
    download settings live there, so one that can't be written (Program Files) can't keep them.
    (Not tempfile: on Windows it retries "access denied" almost endlessly, and would hang here.)"""
    probe = os.path.join(folder or APP_DIR, f".write-test-{os.getpid()}")
    try:
        with open(probe, "w"):
            pass
    except OSError:
        return False
    try:
        os.remove(probe)
    except OSError:
        pass
    return True
