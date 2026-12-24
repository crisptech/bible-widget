"""What installer.iss (setup and uninstall) asks of the app, and its entry in Windows' app list.

    BibleWidget.exe --installer update      before setup copies a new version over this one
    BibleWidget.exe --installer uninstall   before the uninstaller removes this copy

Both close the running widget if it is this copy, and remove the files this copy shipped, keeping
any you edited or added. Setup then replaces _internal and the exe, which can't remove themselves.
The exit code tells setup whether the widget was running, so that it can start it again."""

import os
import sys
import time
import getpass
import logging
from PySide6.QtNetwork import QLocalSocket
import paths
import startup
import updater
from version import VERSION

log = logging.getLogger("bible_widget")
APP_ID = "{EB4E6148-4EC2-4715-A9E4-CE2B0F5F8601}"  # never change it: Windows knows the app by it
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"
QUIT = b"quit "  # sent with the program folder of the copy that should quit
QUIT_TIMEOUT_S = 15
NOT_RUNNING, WAS_RUNNING, STILL_RUNNING = 0, 10, 11


def pipe_name():
    """The local pipe the one running copy of this user answers on."""
    return f"BibleWidget-{getpass.getuser()}"


def _same_folder(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def asks_to_quit(message):
    """True if a message on the pipe asks this very copy to quit (not one in another folder)."""
    return message.startswith(QUIT) and _same_folder(message[len(QUIT):].decode("utf-8", "replace"), paths.APP_DIR)


def _running_pid():
    """The process number of the running widget, if it is this copy."""
    try:
        pid = int(paths.read_text(paths.data_path("widget.pid")).split()[0])
    except (OSError, ValueError, IndexError):
        return None
    exe = updater._process_exe(pid)
    return pid if exe and _same_folder(exe, paths.app_path(updater.EXE_NAME)) else None


def close_running():
    """Ask this copy's running widget to quit, and end it if it hangs."""
    pid = _running_pid()
    if pid is None:
        return NOT_RUNNING
    socket = QLocalSocket()
    socket.connectToServer(pipe_name())
    if socket.waitForConnected(2000):
        socket.write(QUIT + paths.APP_DIR.encode("utf-8"))
        socket.waitForBytesWritten(1000)
        socket.disconnectFromServer()
    gone = updater._close_old_app(pid, paths.app_path(updater.EXE_NAME), QUIT_TIMEOUT_S)
    return WAS_RUNNING if gone else STILL_RUNNING


def remove_shipped_files():
    """Remove what this copy put outside _internal, so a Bible a new version no longer includes does
    not stay behind. A file you edited is kept as <name>.edited-<date>; files you added stay."""
    shipped = updater._read_manifest(os.path.join(paths.APP_DIR, "_internal", updater.MANIFEST)) or {}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for key, digest in shipped.items():
        rel = updater.inside_app(key)
        if rel is None or rel == updater.EXE_NAME:
            continue
        path = paths.app_path(rel)
        try:
            if not os.path.isfile(path):
                continue
            if updater.sha256_of(path) != digest:
                os.replace(path, f"{path}.edited-{stamp}")
            else:
                os.remove(updater._writable(path))
            os.removedirs(os.path.dirname(path))  # only while they are empty
        except OSError:
            pass  # a folder that still holds something, or a file in use: setup overwrites it


def main(argv):
    step = argv[argv.index("--installer") + 1:][:1]
    if step not in (["update"], ["uninstall"]) or not paths.is_installed():
        return 2  # never touches a copy that was not installed
    result = close_running()
    if result == STILL_RUNNING:
        return result
    if step == ["uninstall"]:
        startup.set_mode(None)  # leaves an entry that starts another copy alone
    remove_shipped_files()
    return result


def refresh_entry():
    """After an update from inside the app, Windows' list of apps still shows the version setup
    installed: bring it up to date."""
    if sys.platform != "win32" or not paths.is_installed():
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            folder = winreg.QueryValueEx(key, "InstallLocation")[0]
            if _same_folder(folder, paths.APP_DIR) and winreg.QueryValueEx(key, "DisplayVersion")[0] != VERSION:
                winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
                log.info("Windows' app list now shows version %s", VERSION)
    except OSError:
        pass  # no entry: installed by hand, or its entry was removed
