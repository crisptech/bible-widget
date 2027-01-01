"""`BibleWidget.exe --self-test [report.json]`: exercise the app offscreen and report.

Used to prove a build works on its own. Settings go to a temp folder, so the user's files are
never touched. Exit code 0 when every check passes."""

import io
import os
import sys
import json
import time
import wave
import shutil
import tempfile
import traceback


def report_path(argv):
    """Where --self-test writes its report: the first argument after it that is not an option
    (--network may come before it), or None for the console."""
    rest = argv[argv.index("--self-test") + 1:] if "--self-test" in argv else []
    return next((a for a in rest if not a.startswith("-")), None)


def run():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)

    import colors
    import paths
    import settings
    import startup
    import updater
    import bible_loader as bl
    import verses
    import well_known
    from prayer_window import PrayerWindow
    from version import VERSION

    tmp = tempfile.mkdtemp(prefix="BibleWidget-selftest-")
    paths.DATA_DIR = tmp
    paths.SAFE_DIR = os.path.join(tmp, "safe")  # never your own favorites or notes
    paths.SAFE_NOTES_DIR = os.path.join(tmp, "safe-notes")
    paths.SAFE_PLANS_DIR = os.path.join(tmp, "safe-plans")
    paths.SAFE_LEARN_DIR = os.path.join(tmp, "safe-learn")
    settings.forget()
    startup.repair = lambda: None
    updater.FIRST_CHECK_DELAY_MS = 10 ** 9  # only the check asked for below goes online
    from app_controller import AppController

    checks = []

    def check(name, fn):
        try:
            ok = bool(fn())
            checks.append({"name": name, "ok": ok})
        except Exception:
            checks.append({"name": name, "ok": False, "error": traceback.format_exc(limit=3)})

    translations = bl.get_available_translations()
    check("36 translations found", lambda: len(translations) >= 36)  # more if the user added some
    for abbr, _, _ in translations:
        check(f"verse of the day: {abbr}", lambda a=abbr: bl.get_verse_of_the_day(a)[0] != "Error")
    def prayers():
        from prayer_window import get_prayers_list
        windows = [PrayerWindow("en_kjv", p["id"], "en") for p in get_prayers_list()]
        return len(windows) == 6 and all(win.text_label.text() for win in windows)
    check("6 prayers load", prayers)

    c = AppController()
    c.show()
    app.processEvents()
    check("widget shows a verse", lambda: all(c.current()))
    check("find by reference lists the chapter", lambda: (
        lambda r: r[2][0] == "John 3:16" and len(r[1]) == 36)(verses.find("John 3:16", "en_kjv")))
    check("find by words", lambda: len(verses.search_words("living water", "en_kjv")) > 0)
    check("verses window opens", lambda: (c.open_verses(), c._verses_window.isVisible())[1])
    for page in ("general", "appearance", "text", "menus", "listen", "updates", "about"):
        check(f"settings open: {page}", lambda p=page: (c.open_settings(p), c._settings_window.isVisible()
                                                        and c._settings_window.page() == p)[1])

    def reads():
        c.open_verses("read", ("John 3:16", "", "en_kjv"))
        reader = c._verses_window.reader
        reader.panel.show_tab("related")
        related = len(reader.panel._links)
        reader.change_translation("la_vulgate")
        reader.go("la_vulgate", "Psalmi", 22, 1, 1)
        reader.change_translation("en_kjv")
        return related > 5 and (reader.book, reader.chapter) == ("Psalms", 23)
    check("a chapter opens, with related verses and the right psalm", reads)

    def notes_kept():
        c.set_note(["43.3.16"], color="blue", note="self-test")
        return os.path.isfile(os.path.join(tmp, "notes.json")) and c.notes.get("43.3.16") == ("blue", "self-test")
    check("a note is saved", notes_kept)

    def plan_kept():
        c.plans.follow("year")
        c.mark_read([(1, 1)])
        c.open_verses("plan")
        return os.path.isfile(os.path.join(tmp, "plan.json")) and c._verses_window.plan.boxes[0][1].isChecked()
    check("a reading plan starts, and a chapter read is saved", plan_kept)
    check("the well-known verses are there", lambda: len(well_known.passages()) > 500)
    check("every topic has its verses", lambda: all(len(well_known.passages(name)) >= 60 for name in settings.TOPICS))

    def learns():
        c.learn(("John 3:16", "For God so loved the world", "en_kjv"))
        c.answer_learning(c.learning.entry("John 3:16", "en_kjv"), True)
        return os.path.isfile(os.path.join(tmp, "learn.json")) and c.learning.entry("John 3:16", "en_kjv")["step"] == 1
    check("a verse to learn is saved, and goes on a step", learns)

    def speech_loads():
        import speech
        # Whether there are voices is up to Windows; both ways of asking for them have to be here
        speech.Speech().find_voice("en")
        return all(speech.QTextToSpeech(name).engine() == name for name in speech.ENGINES)
    check("reading aloud: Windows' voices can be asked for", speech_loads)

    def listened(data, done):
        """Play a sound, silently, until done(player) or 10 seconds have passed. From a file: see player.py."""
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QMediaPlayer
        path = os.path.join(tmp, "sound")
        with open(path, "wb") as f:
            f.write(data)
        player = QMediaPlayer()
        player.setSource(QUrl.fromLocalFile(path))
        player.play()
        end = time.monotonic() + 10
        while not done(player) and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)
        found = done(player)
        player.stop()
        player.setSource(QUrl())
        return found

    def recordings_play():
        import player  # noqa: F401  (its parts are in the build)
        import recordings
        from PySide6.QtMultimedia import QMediaPlayer
        sound = io.BytesIO()
        with wave.open(sound, "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(8000)
            f.writeframes(bytes(16000))  # a second of silence
        return (all(recordings.find(bible, "Malachi", 3, reader).reader == reader
                    for bible, readers in settings.RECORDED.items() for reader in readers) and QMediaPlayer().pitchCompensation()
                and listened(sound.getvalue(), lambda p: p.position() > 300))
    check("the recordings for Listen can be played", recordings_play)
    check("settings are saved", lambda: (c.settings.save(), os.path.isfile(os.path.join(tmp, "settings.json")))[1])
    check("history records verses", lambda: len(c.history.entries) >= 1)

    def painted_themes():
        import themes
        from backgrounds import STYLES
        from PySide6.QtCore import QSize
        return all(not themes.paint_picture(name, 1, QSize(240, 200)).isNull() for name in STYLES)
    check("7 painted themes", painted_themes)

    def own_font():
        import app_style
        from app_style import DYSLEXIC, card_font
        from PySide6.QtGui import QFontInfo
        return DYSLEXIC in app_style.installed_fonts() and QFontInfo(card_font(DYSLEXIC, 20)).family() == DYSLEXIC
    check("the dyslexia-friendly font is there", own_font)

    def own_picture_kept():
        import own_picture
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QImage
        wide = QImage(400, 300, QImage.Format_RGB32)
        wide.fill(0xff3366cc)
        for kind in ("jpg", "webp", "png"):
            file = os.path.join(tmp, f"chosen.{kind}")
            if not (wide.save(file) and own_picture.take(file)):
                return False
        color = own_picture.cover(QSize(100, 100)).pixelColor(50, 50)
        return abs(color.blue() - 0xcc) < 8 and all(kind in own_picture.file_types() for kind in ("jpg", "png", "webp"))
    check("a picture of your own can be used: JPEG, PNG and WebP", own_picture_kept)

    def share():
        from share_image import render_card
        image = render_card("John 11:35", "Jesus wept.", "King James Version", colors.get_colors())
        return image.width() >= 1600 and image.height() >= 900
    check("share image renders", share)

    def share_unique():
        from share_image import render_card, MIN_CONTRAST
        a, b = (render_card("John 11:35", "Jesus wept.", "", colors.get_colors()) for _ in range(2))
        readable = all(float(i.text("Contrast")) >= MIN_CONTRAST for i in (a, b))
        return a.text("Background") != b.text("Background") and a != b and readable
    check("share image backgrounds are new each time and readable", share_unique)

    def qt_wording():
        # Qt's own translations ship with the build: Qt's German differs from the app's own strings
        # ("Voreinstellungen", not "Auf Standard zurücksetzen")
        from menu_strings import get_string
        return get_string("Reset to Defaults", "de") == "Voreinstellungen"
    check("Qt's translations of the standard buttons load", qt_wording)

    def crash_figures():
        # widget.pid records the memory and handles every 10 minutes, for a run that ends unexpectedly
        import crash_log
        found = crash_log.resources()
        return sys.platform != "win32" or (found.get("memory_mb", 0) > 0 and found.get("handles", 0) > 0)
    check("crash logging reads memory and handles", crash_figures)

    if paths.FROZEN:
        def shipped_list():
            # The next update reads this to keep the files you added or edited
            from updater import MANIFEST, _read_manifest
            files = _read_manifest(os.path.join(paths.APP_DIR, "_internal", MANIFEST))
            return files is not None and "BibleWidget.exe" in files and "bibles/en_kjv.json" in files
        check("the list of shipped files is there", shipped_list)

    network_result = []
    if "--network" in sys.argv:
        def https_update_check():
            from PySide6.QtCore import QEventLoop, QTimer
            outcome = []
            loop = QEventLoop()
            c.updater.found.connect(lambda r: (outcome.append("found"), loop.quit()))
            c.updater.up_to_date.connect(lambda: (outcome.append("up_to_date"), loop.quit()))
            c.updater.failed.connect(lambda e: (outcome.append("failed: " + e), loop.quit()))
            timeout = QTimer()
            timeout.setSingleShot(True)
            timeout.timeout.connect(loop.quit)
            timeout.start(25000)
            c.updater.check(manual=True)
            loop.exec()
            timeout.stop()
            network_result.extend(outcome)
            return bool(outcome) and not outcome[0].startswith("failed")
        check("update check over HTTPS", https_update_check)

        def recordings_there():
            # Of each reader the shortest chapter, from the web: still the file whose verses were timed
            import recordings
            from player import request_for
            from PySide6.QtCore import QEventLoop
            from PySide6.QtNetwork import QNetworkAccessManager
            for bible, readers in settings.RECORDED.items():
                for reader in readers:
                    chapter = recordings.find(bible, "Psalms", 117, reader)
                    reply = QEventLoop()
                    net = QNetworkAccessManager()
                    got = net.get(request_for(chapter))
                    got.finished.connect(reply.quit)
                    reply.exec()
                    data = bytes(got.readAll())
                    if not chapter.is_right(data) or not listened(data, lambda p: p.position() > 300):
                        return False
            return True
        check("each reader's recordings are there, and play", recordings_there)

    failed = [c for c in checks if not c["ok"]]
    report = {"version": VERSION, "frozen": paths.FROZEN, "python": sys.version.split()[0],
              "passed": len(checks) - len(failed), "failed": len(failed), "checks": checks,
              "update_check_result": network_result}
    for window in (c._verses_window, c._settings_window):
        window.close()  # each saves where it was, so before the folder goes
    shutil.rmtree(tmp, ignore_errors=True)
    text = json.dumps(report, indent=1)
    path = report_path(sys.argv)
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    elif sys.stdout is not None:
        print(text)
    return 0 if not failed else 1
