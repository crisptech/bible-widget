"""Bible Widget starts here: one running copy per user, logging, then the app itself
(app_controller) with its card on the desktop (verse_card)."""

import sys
import os
import logging
import traceback
from logging.handlers import RotatingFileHandler
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor
from PySide6.QtCore import QLocale, QTimer, qInstallMessageHandler, QtMsgType, QLockFile, QDir
from PySide6.QtNetwork import QLocalServer, QLocalSocket
import paths
import app_style
import bible_loader
import crash_log
import installed
import settings
import updater
from version import VERSION
from colors import NEW_BACKDROP
from menu_strings import first_language
from tray_icon import make_tray_icon
from app_controller import AppController

log = logging.getLogger("bible_widget")


def _setup_logging():
    """Everything runs without a console, so errors go to widget.log."""
    paths.make_data_dir()
    try:
        handler = RotatingFileHandler(
            paths.data_path("widget.log"), maxBytes=512 * 1024, backupCount=1, encoding="utf-8"
        )
    except OSError:
        handler = logging.NullHandler()  # read-only folder: run without a log file
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)

    crash_log.install(paths.DATA_DIR)  # errors in other threads, fatal errors, Windows ending the app

    def excepthook(exc_type, exc, tb):
        log.error("Unhandled exception:\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))
        if sys.__excepthook__ and sys.stderr is not None:
            sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = excepthook

    levels = {
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }

    def qt_handler(msg_type, context, message):
        if msg_type in levels:
            log.log(levels[msg_type], "Qt: %s", message)

    qInstallMessageHandler(qt_handler)


def _notify_running_instance(name):
    """If another widget is already running, ask it to show itself. Returns True if so."""
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(500):
        return False
    socket.write(b"show")
    socket.flush()
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def _claim_single_instance(server_name):
    """Keep to one running copy per user: returns the held lock, or None if a copy is already
    running (it is asked to show itself)."""
    lock = QLockFile(os.path.join(QDir.tempPath(), server_name + ".lock"))
    if not lock.tryLock(200):
        if lock.error() == QLockFile.LockFailedError:
            _notify_running_instance(server_name)
            log.info("Already running; asked the existing widget to show itself")
            return None
        # The lock file can't be made (the temp folder is missing or read-only): the pipe check
        # below still finds a running copy
        log.warning("Could not create the lock file in %s (%s)", QDir.tempPath(), lock.error())
    # Version 2.0.2 and older don't take the lock, only answer on the pipe: one may be running
    if _notify_running_instance(server_name):
        log.info("An older version is running; asked it to show itself")
        lock.unlock()
        return None
    return lock


def run_widget():
    if "--install-update" in sys.argv:
        # This exe is a newly downloaded version installing itself over the old one
        sys.exit(updater.install_main(sys.argv))
    if "--installer" in sys.argv:
        sys.exit(installed.main(sys.argv))  # asked by setup or the uninstaller
    if "--self-test" in sys.argv:
        from selftest import run
        sys.exit(run())
    first_start = settings.is_first_start()
    _setup_logging()
    app = QApplication(sys.argv)
    app_style.apply(app)
    app.setWindowIcon(make_tray_icon(light_taskbar=False))  # dialogs and windows show the cross
    # The widget is a tool window; closing a dialog must not end the app
    app.setQuitOnLastWindowClosed(False)

    server_name = installed.pipe_name()
    lock = _claim_single_instance(server_name)
    if lock is None:
        return

    QLocalServer.removeServer(server_name)
    server = QLocalServer()
    server.listen(server_name)

    log.info("Bible Widget starting (version %s, pid %s)", VERSION, os.getpid())
    # How the last run ended, if it never quit; then widget.pid, kept up to date while running
    crash_log.start_run()
    heartbeat = QTimer(app)
    heartbeat.timeout.connect(crash_log.heartbeat)
    heartbeat.start(crash_log.HEARTBEAT_MS)
    if first_start:
        language = first_language(QLocale.system().uiLanguages())
        settings.start_new(language, bible_loader.usual_translation(language), NEW_BACKDROP.name(QColor.NameFormat.HexArgb))
    controller = AppController()
    controller.show()

    def on_connection():
        conn = server.nextPendingConnection()
        if conn is None:
            return

        def answer():
            """Setup or the uninstaller asks this copy to quit; another copy, to show itself."""
            if installed.asks_to_quit(bytes(conn.readAll())):
                controller.exit_app("Bible Widget is being updated or uninstalled")
            else:
                controller.card.bring_back()

        conn.disconnected.connect(conn.deleteLater)
        if conn.bytesAvailable():
            answer()
        else:
            conn.readyRead.connect(answer)

    server.newConnection.connect(on_connection)
    # Once running: confirm to an installer that this new version started, and tidy up
    QTimer.singleShot(0, updater.confirm_started)
    QTimer.singleShot(0, installed.refresh_entry)
    QTimer.singleShot(30000, updater.clean_leftovers)
    code = app.exec()
    crash_log.end_run(f"the app's event loop ended (exit code {code})")
    sys.exit(code)


if __name__ == "__main__":
    run_widget()
