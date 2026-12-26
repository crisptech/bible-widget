"""Listen with a person's voice: which file and when each verse begins, the download, playing it, and what
happens when it can't be had. The recordings here are silence, and come from a server in the test."""
import hashlib
import io
import os
import re
import sys
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from support import Results, TMP, app, isolate_widget

ac = isolate_widget()
qt = app()
import bible_loader as bl
import recordings
import settings
import verses

R = Results()
BSB = settings.RECORDED_BIBLE


def until(done, seconds=15):
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        qt.processEvents()
        time.sleep(0.002)
    return done()


# ----- When each verse begins, for every reader and chapter -----
for reader in settings.READERS:
    wrong, missing, names, unread, chapters = [], [], set(), 0, 0
    for number, book in enumerate(bl.get_books(BSB), 1):
        for n in bl.get_chapters(BSB, book):
            chapters += 1
            c, rows = recordings.find(reader, book, n), verses.chapter_verses(BSB, book, n)
            if c is None:
                missing.append(f"{book} {n}")
                continue
            known = [s for s in c.starts if s is not None]
            unread += len(rows) - len(known)
            names.add(c.name)
            if (len(c.starts) != len(rows) or not known or any(b <= a for a, b in zip(known, known[1:])) or c.size < 100_000
                    or not re.fullmatch(rf"BSB_{number:02}_\w+_{n:03}(_[HG])?\.mp3", c.name) or not re.fullmatch("[0-9a-f]{16}", c.sha)):
                wrong.append((book, n))
    R.check(f"{reader}: every chapter has its file, and a time for its verses in order", chapters == 1189 and not wrong
            and len(names) == 1189 - len(missing), (chapters, len(names), wrong[:5]))
    R.check(f"{reader}: no other files left out than the ones that hold another chapter", missing == (
        ["Judges 17", "2 Samuel 7", "2 Chronicles 16", "Luke 14"] if reader == "gilbert" else []), missing)
    R.check(f"{reader}: hardly a verse without a time", unread <= (4 if reader == "gilbert" else 0), unread)
R.check("a chapter there is not", recordings.find("souer", "Jude", 2) is None and recordings.find("souer", "Judas", 1) is None)

# ----- A server with a silent chapter: 6 seconds, a verse in every second or two -----
sound = io.BytesIO()
with wave.open(sound, "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(8000)
    f.writeframes(bytes(2 * 8000 * 6))
SILENCE = sound.getvalue()
asked, answer = [], [200, SILENCE, 0]


class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append((self.path, self.headers.get("User-Agent")))
        code, data, wait = answer
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            for i in range(0, len(data), 20000):
                self.wfile.write(data[i:i + 20000])
                time.sleep(wait)
        except OSError:
            pass  # the app hung up

    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
Thread(target=server.serve_forever, daemon=True).start()
recordings.SITE = f"http://127.0.0.1:{server.server_port}/"
SHA = hashlib.sha256(SILENCE).hexdigest()[:16]
recordings.find = lambda reader, book, chapter: recordings.Chapter(
    reader, f"BSB_19_Psa_117.mp3 {len(SILENCE)} {SHA} 10 20")  # verse 1 at 1.0 s, verse 2 at 3.0 s

w = ac.AppController()
w._notify = lambda *a, **k: None
said = []
w.say = lambda message, over: said.append(message)
w.show()
w.open_verses("read", ("Psalms 117:1", "", BSB))
vw = w._verses_window
reader = vw.reader
reader.go(BSB, "Psalms", 117); qt.processEvents()
questions = []
heard = []
real = reader.text.follow
reader.text.follow = lambda verse: (heard.append(verse), real(verse))[1]
spoke = []
reader._start_speech = lambda rows: spoke.append([v for v, _ in rows])
file = os.path.join(TMP, "recordings", settings.DEFAULT_READER, "BSB_19_Psa_117.mp3")
bar = lambda: not reader.listen_bar.isHidden()

# ----- The first time it asks -----
vw.ask = lambda question, buttons: questions.append((question, buttons)) or -1
reader.listen.click()
R.check("it asks before the first download, and Cancel does nothing", len(questions) == 1 and not asked and not spoke
        and not bar() and not reader.listen.isChecked() and w.settings.listen_reader == "", (questions, asked))
R.check("nothing of the player is loaded yet", "player" not in sys.modules and "PySide6.QtMultimedia" not in sys.modules)
vw.ask = lambda question, buttons: questions.append((question, buttons)) or 1
reader.listen.click()
R.check("Windows' voice, if you prefer it", spoke == [[1, 2]] and not asked and w.settings.listen_reader == "windows", spoke)
reader.listen.click()
R.check("and it does not ask again", len(questions) == 2 and len(spoke) == 2)
w.set_listen_reader("")
vw.ask = lambda question, buttons: 0
spoke.clear(); heard.clear()
reader.listen.click()
R.check("a person", w.settings.listen_reader == settings.DEFAULT_READER and reader.listen.isChecked() and bar()
        and reader.person_button.isHidden())
R.check("it says that it is loading", reader.listen_label.text() == "Loading... 0%", reader.listen_label.text())
R.check("one download, from the right place", until(lambda: heard) and len(asked) == 1
        and asked[0][0] == f"/{settings.DEFAULT_READER}/BSB_19_Psa_117.mp3" and asked[0][1].startswith("BibleWidget/"), asked)
began = time.monotonic()
R.check("played to its end", until(lambda: not reader._recording.playing), heard)
took = time.monotonic() - began
R.check("in the time it takes", 5 < took < 9, took)
R.check("the chapter's name first, then each verse marked, then none", heard == [None, 1, 2, None], heard)
R.check("then all is as before", not reader.listen.isChecked() and not bar() and not said and not spoke, (said, spoke))
R.check("kept on this PC", open(file, "rb").read() == SILENCE and recordings.size_kept() == len(SILENCE))

# ----- From the chosen verse, without a second download -----
reader.choose(2, 2); heard.clear(); reader.listen.click()
began = time.monotonic(); until(lambda: not reader._recording.playing); took = time.monotonic() - began
R.check("from the chosen verse on, from this PC", heard == [2, None] and 2 < took < 5 and len(asked) == 1, (heard, took, asked))
R.check("its label", reader.listen_label.text() == "Psalms 117:2", reader.listen_label.text())
reader.choose(None, None)

# ----- Speed, Pause, Stop -----
w.set_listen_speed("faster"); heard.clear(); reader.listen.click()
until(lambda: heard); began = time.monotonic()
until(lambda: 2 in heard); took = time.monotonic() - began
R.check("faster, verse 2 comes sooner", 1.4 < took < 2.7, took)
w.set_listen_speed("slow")
R.check("a new speed at once", abs(reader._recording._player.playbackRate() - 0.8) < 0.001)
R.check("and the voice keeps its pitch", reader._recording._player.pitchCompensation())
reader.pause_button.click()
until(lambda: False, 0.3); at = reader._recording._player.position()
until(lambda: False, 0.6)
R.check("Pause", reader._recording._player.position() == at and reader.pause_button.text() == "Continue")
reader.pause_button.click()
R.check("Continue", until(lambda: reader._recording._player.position() > at) and reader.pause_button.text() == "Pause")
reader.stop_button.click()
R.check("Stop", not reader._recording.playing and reader._recording._player is None and not bar() and reader.text._spoken is None)
w.set_listen_speed("normal")

# ----- A file that is damaged, and one that can't be had -----
open(file, "wb").write(b"x" * len(SILENCE)); heard.clear()
reader.listen.click(); until(lambda: heard)
R.check("a damaged file is downloaded again", len(asked) == 2 and open(file, "rb").read() == SILENCE, asked)
reader.listen.click()
for name, reply in (("another recording than the one timed", [200, SILENCE[:-2] + b"\1\1", 0]), ("a longer file", [200, SILENCE * 3, 0]),
                    ("not found", [404, b"no", 0]), ("a page instead of it", [200, b"<html>", 0])):
    os.remove(file); said.clear(); spoke.clear()
    answer[:] = reply
    reader.listen.click()
    R.check(f"{name}: it says so, and Windows' voice reads", until(lambda: spoke) and spoke == [[1, 2]] and len(said) == 1
            and "could not be loaded" in said[0] and not os.path.exists(file) and not reader._recording.playing, (said, spoke))
    answer[:] = [200, SILENCE, 0]
    recordings.Chapter(settings.DEFAULT_READER, f"BSB_19_Psa_117.mp3 {len(SILENCE)} {SHA} 10").save(SILENCE)
R.check("your choice of reader stays", w.settings.listen_reader == settings.DEFAULT_READER)

# ----- Stopped, or paused, while it loads -----
os.remove(file); said.clear(); spoke.clear(); heard.clear()
answer[2] = 0.15
reader.listen.click(); until(lambda: "%" in reader.listen_label.text() and reader.listen_label.text() != "Loading... 0%")
R.check("how far it is", re.fullmatch(r"Loading\.\.\. \d+%", reader.listen_label.text()) is not None, reader.listen_label.text())
reader.stop_button.click(); until(lambda: False, 1)
R.check("Stop while it loads", not said and not spoke and not bar() and not os.path.exists(file) and heard == [None], (said, spoke, heard))
reader.listen.click(); reader.pause_button.click(); until(lambda: reader._recording._at == 0); until(lambda: False, 0.4)
R.check("Pause while it loads", reader._recording.paused and reader._recording._player.position() == 0)
reader.pause_button.click()
R.check("then Continue", until(lambda: reader.text._spoken == 1))
reader.step(1); qt.processEvents()
R.check("another chapter stops it", not reader._recording.playing and not bar())
answer[2] = 0

# ----- A chapter this reader does not have -----
stand_in = recordings.find
recordings.find = lambda reader, *place: None if reader == "gilbert" else stand_in(reader, *place)
w.set_listen_reader("gilbert"); reader.go(BSB, "Psalms", 117); reader.listen.click()
R.check("another person reads it", until(lambda: reader._recording._at == 0) and reader._recording._chapter.reader == settings.DEFAULT_READER)
reader.stop_listening()
recordings.find = stand_in; w.set_listen_reader(settings.DEFAULT_READER)

# ----- From another Bible to the one that was recorded -----
del reader._start_speech
import speech
speech.ENGINES = ("mock",)
reader.go("en_kjv", "Psalms", 117); reader.listen.click()
R.check("in another English Bible Windows' voice reads, and a person is offered", reader._speech.playing and not reader.person_button.isHidden())
until(lambda: reader.text._spoken == 2)
reader.person_button.click()
R.check("a click goes to the verse it was at, read by a person", until(lambda: reader._recording.playing and reader._recording._at == 0)
        and not reader._speech.playing and (reader.translation, reader.chosen, reader.text._spoken) == (BSB, (2, 2), 2),
        (reader.translation, reader.chosen, reader.text._spoken))
reader.stop_listening()
reader.change_translation("fi_finnish"); reader.listen.click()
R.check("not offered in another language", reader._speech.playing and reader.person_button.isHidden())
reader.stop_listening()

# ----- Settings -----
w.open_settings("text")
sw = w._settings_window
R.check("the readers in Settings", [sw.listen_reader.itemText(i) for i in range(sw.listen_reader.count())]
        == [*settings.READERS.values(), "Windows' voice"] and sw.listen_reader.currentData() == settings.DEFAULT_READER)
R.check("how much is kept", sw.delete_recordings.isEnabled() and "9" in sw.recordings_size.text(), sw.recordings_size.text())
mine = os.path.join(TMP, "recordings", "souer", "my notes.txt")
os.makedirs(os.path.dirname(mine), exist_ok=True); open(mine, "w").write("mine")
sw.delete_recordings.click()
R.check("they can be deleted, and nothing else is", recordings.size_kept() == 0 and not os.path.exists(file) and os.path.exists(mine)
        and not sw.delete_recordings.isEnabled() and sw.recordings_size.text() == "")
sw.listen_reader.setCurrentIndex(1); sw.listen_reader.activated.emit(1)
R.check("another reader is saved", w.settings.listen_reader == list(settings.READERS)[1])
sw.close()

# ----- Closing the window -----
reader.change_translation(BSB); reader.go(BSB, "Psalms", 117); reader.listen.click(); until(lambda: reader._recording._at == 0)
voice = reader._recording
vw.close()
R.check("closing the window stops it", not voice.playing)
until(lambda: False, 0.3)
server.shutdown()
R.finish()
