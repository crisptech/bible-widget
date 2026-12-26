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
BSB = "en_bsb"


def until(done, seconds=15):
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        qt.processEvents()
        time.sleep(0.002)
    return done()


# ----- When each verse begins, for every reader and chapter -----
LEFT_OUT = {"gilbert": ["Judges 17", "2 Samuel 7", "2 Chronicles 16", "Luke 14"],  # the files hold another chapter
            "armenta": ["Exodus 22", "2 Samuel 19", "2 Chronicles 4", "2 Chronicles 8", "Job 14"],  # not read, or only a part
            "khand": ["Zechariah 4"]}
UNREAD = {"gilbert": 4, "armenta": 33, "khand": 46}  # verses the reader left out
for bible, readers in settings.RECORDED.items():
    books = [(book, n) for book in bl.get_books(bible) for n in bl.get_chapters(bible, book)]
    if bible == "en_bbe":
        books = books[:929]  # the Old Testament
    for reader in readers:
        wrong, missing, names, unread = [], [], set(), 0
        for book, n in books:
            c, rows = recordings.find(bible, book, n, reader), verses.chapter_verses(bible, book, n)
            if c is None or c.reader != reader:
                missing.append(f"{book} {n}")
                continue
            known = [s for s in c.starts if s is not None]
            unread += len(rows) - len(known)
            names.add(c.name)
            number = bl.get_books(bible).index(book) + 1
            right_name = (rf"BSB_{number:02}_\w+_{n:03}(_[HG])?\.mp3" if bible == BSB else r"\w+_64kb_\d+\.mp3")
            if (len(c.starts) != len(rows) or not known or any(b <= a for a, b in zip(known, known[1:])) or c.size < 60_000
                    or not re.fullmatch(right_name, c.name) or not recordings._FILE.fullmatch(c.name)
                    or (c.part is None) != (bible == BSB) or not re.fullmatch("[0-9a-f]{16}", c.sha)
                    or known[-1] > c.size / (8000 if c.part else 7000)):  # after the end of the file
                wrong.append((book, n))
        R.check(f"{reader}: every chapter has its file, and a time for its verses in order", not wrong
                and len(names) == len(books) - len(missing), (len(books), len(names), wrong[:5]))
        R.check(f"{reader}: no chapters left out but those that were not recorded", missing == LEFT_OUT.get(reader, []), missing)
        R.check(f"{reader}: hardly a verse without a time", unread <= UNREAD.get(reader, 0), unread)
R.check("a chapter there is not", recordings.find(BSB, "Jude", 2) is None and recordings.find(BSB, "Judas", 1) is None
        and recordings.find("en_bbe", "Matthew", 1) is None and recordings.find("en_asv", "Jude", 1) is None)
R.check("a chapter this reader does not have: another person reads it",
        recordings.find(BSB, "Luke", 14, "gilbert").reader == settings.DEFAULT_READER)
R.check("the King James without a chapter: there is none, and none by the readers of another Bible", recordings.find("en_kjv", "Job", 14, "hays") is None)
R.check("a reader of another Bible", recordings.find("en_kjv", "Jude", 1, "souer").reader == "armenta")

# ----- A server with a silent chapter: 6 seconds, a verse in every second or two -----
sound = io.BytesIO()
with wave.open(sound, "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(8000)
    f.writeframes(bytes(2 * 8000 * 6))
SILENCE = sound.getvalue()
asked, answer = [], [200, SILENCE, 0]


class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append((self.path, self.headers.get("User-Agent"), self.headers.get("Range")))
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
for name in recordings.SOURCES:
    recordings.SOURCES[name] = f"http://127.0.0.1:{server.server_port}/{name}/"
SHA = hashlib.sha256(SILENCE).hexdigest()[:16]
FILES = {BSB: "BSB_19_Psa_117.mp3", "en_kjv": "bible_056_kjv_64kb.mp3@5000"}
recordings.find = lambda bible, book, chapter, reader=None: recordings.Chapter(  # verse 1 at 1.0 s, verse 2 at 3.0 s
    settings.DEFAULT_READER if bible == BSB else "armenta", f"{FILES[bible]} {len(SILENCE)} {SHA} 10 20") if bible in FILES else None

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

# ----- A Bible whose files hold many chapters -----
asked.clear(); heard.clear(); said.clear()
reader.go("en_kjv", "Psalms", 117); reader.listen.click()
R.check("the King James by a person, only its part of the file", until(lambda: not reader._recording.playing) and heard == [None, 1, 2, None]
        and len(asked) == 1 and asked[0][0] == "/armenta/bible_056_kjv_64kb.mp3" and asked[0][2] == f"bytes=5000-{4999 + len(SILENCE)}"
        and not said, (heard, asked, said))
R.check("kept under a name of its own", os.path.exists(os.path.join(TMP, "recordings", "armenta", "bible_056_kjv_64kb_5000.mp3")))

# ----- From another Bible to the one that was recorded -----
del reader._start_speech
import speech
speech.ENGINES = ("mock",)
reader.go("en_bbe", "Psalms", 117); reader.listen.click()
R.check("in another English Bible Windows' voice reads, and a person is offered", reader._speech.playing and not reader.person_button.isHidden()
        and reader.person_button.toolTip() == bl.get_translation_name(BSB), reader.person_button.toolTip())
until(lambda: reader.text._spoken == 2)
reader.person_button.click()
R.check("a click goes to the verse it was at, read by a person", until(lambda: reader._recording.playing and reader._recording._at == 0)
        and not reader._speech.playing and (reader.translation, reader.chosen, reader.text._spoken) == (BSB, (2, 2), 2),
        (reader.translation, reader.chosen, reader.text._spoken))
reader.stop_listening()
R.check("from an older English to the King James", [reader._recorded_bible() for reader.translation in ("en_geneva", "en_ylt", "en_bbe", BSB)]
        == ["en_kjv", "en_kjv", BSB, BSB])
del FILES["en_kjv"]
R.check("a chapter the King James lacks: to the Berean Standard Bible", [reader._recorded_bible() for reader.translation in ("en_kjv", "en_ylt")]
        == [BSB, BSB])
reader.change_translation("fi_finnish"); reader.listen.click()
R.check("not offered in another language", reader._speech.playing and reader.person_button.isHidden())
reader.stop_listening()

# ----- Settings -----
w.open_settings("text")
sw = w._settings_window
R.check("the readers in Settings", [sw.listen_reader.itemText(i) for i in range(sw.listen_reader.count())]
        == [*settings.READERS.values(), "Windows' voice"] and sw.listen_reader.currentData() == settings.DEFAULT_READER)
R.check("how much is kept", sw.delete_recordings.isEnabled() and "188" in sw.recordings_size.text(), sw.recordings_size.text())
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
