"""Listen: a chapter read aloud verse by verse. Runs on Qt's silent test voice, which speaks English,
Norwegian and Finnish and makes no sound."""
import sys
import time

from support import Results, app, isolate_widget

ac = isolate_widget()
qt = app()

R = Results()
w = ac.AppController()
w._notify = lambda *a, **k: None
w.set_listen_reader("windows")  # a person reads the King James too: that is in test_recordings.py
w.set_translation("en_kjv")
w.show()
w.open_verses("read", ("John 11:35", "", "en_kjv"))
vw = w._verses_window
reader = vw.reader
R.check("nothing of it is loaded before the first click", "speech" not in sys.modules
        and "PySide6.QtTextToSpeech" not in sys.modules and reader._speech is None)
import speech
speech.ENGINES = ("mock",)
heard = []
real_say = speech.QTextToSpeech.say


def until(done, seconds=10):
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        qt.processEvents()
        time.sleep(0.002)
    return done()


def listened(parts):
    """Follow what is read, and which verse is marked meanwhile."""
    heard.clear()
    reader._speech.reading.connect(lambda n: heard.append((reader.text._spoken, reader._speech._parts[n])))


# ----- From the chosen verse to the end -----
reader.go("en_kjv", "Psalms", 117); qt.processEvents()
reader.listen.click()
listened(None)
R.check("Listen starts, with its bar", reader._speech.playing and reader.listen.isChecked() and not reader.listen_bar.isHidden())
R.check("the whole chapter to its end", until(lambda: not reader._speech.playing), heard)
R.check("its name first, then each verse, marked as it is read", [v for v, _ in heard] == [None, 1, 2]
        and heard[0][1] == "Psalms 117", heard)
R.check("then all is as before", not reader.listen.isChecked() and reader.listen_bar.isHidden() and reader.text._spoken is None)
reader.choose(2, 2)
heard.clear(); reader.listen.click(); until(lambda: not reader._speech.playing)
R.check("from the chosen verse on", [v for v, _ in heard] == [2], heard)

# ----- Pause, Stop, another chapter -----
reader.go("en_kjv", "John", 11)
heard.clear(); reader.listen.click(); until(lambda: len(heard) == 2)
R.check("the label says where it is", reader.listen_label.text() == "John 11:1", reader.listen_label.text())
reader.pause_button.click(); reader._speech.pause()  # twice does no harm
at = len(heard)
until(lambda: False, 0.6)
R.check("Pause", len(heard) == at and reader.pause_button.text() == "Continue" and reader.text._spoken == 1, heard)
reader.pause_button.click(); until(lambda: len(heard) >= at + 2)
R.check("Continue reads that verse again, and goes on", [v for v, _ in heard] == [None, 1, 1, 2]
        and reader.pause_button.text() == "Pause", heard)
reader.stop_button.click(); at = len(heard)
until(lambda: False, 0.4)
R.check("Stop", len(heard) == at and not reader._speech.playing and reader.listen_bar.isHidden())
reader.listen.click(); until(lambda: len(heard) > at)
reader.step(1); until(lambda: False, 0.2)
R.check("another chapter stops it", not reader._speech.playing and reader.text._spoken is None and reader.chapter == 12)
reader.listen.click(); until(lambda: reader._speech._at >= 0)
reader.listen.click()
R.check("a second click on Listen stops it", not reader._speech.playing and not reader.listen.isChecked())
reader.listen.click(); until(lambda: reader.text._spoken == 1)
reader.zoom(1); qt.processEvents()
R.check("larger text does not stop it", reader._speech.playing and reader.text._spoken == 1)
reader.zoom(0)

# ----- Following along -----
bar = reader.text.verticalScrollBar()
last = reader.text._spans[-1][0]
bar.setValue(0)
reader.text.follow(1); reader.text.follow(last)
R.check("the text scrolls along", bar.value() > 0)
bar.setValue(0)
reader.text.follow(last - 1)
R.check("but not away from where you scrolled", bar.value() == 0)
reader.stop_listening()

# ----- Speed -----
for engine, speeds in (("winrt", {0.8: -0.4, 1.0: 0, 1.25: 0.05, 1.5: 0.1}), ("sapi", {0.8: -0.203, 1.0: 0, 1.25: 0.203, 1.5: 0.369})):
    R.check(f"the speeds for {engine}", all(abs(speech._rate(engine, s) - r) < 0.001 for s, r in speeds.items()),
            [speech._rate(engine, s) for s in speeds])
reader.listen.click(); until(lambda: reader._speech._at >= 0)
w.set_listen_speed("fast")
R.check("a new speed is saved, and used from the next verse", w.settings.listen_speed == "fast" and reader._speech._speed == 1.25)
reader.stop_listening()

# ----- No voice for the language -----
asked = []
vw.confirm = lambda *a: asked.append(a) or False
reader.change_translation("la_vulgate"); qt.processEvents()
reader.listen.click()
R.check("no voice: it says so, and nothing starts", len(asked) == 1 and not reader._speech.playing and not reader.listen.isChecked(), asked)
R.check("a Bible of your own in no known language", not speech.Speech().find_voice("mine"))
reader.change_translation("fi_finnish"); qt.processEvents()
reader.listen.click()
R.check("Finnish gets a Finnish voice", reader._speech.playing and reader._speech._engine.voice().locale().name() == "fi_FI",
        reader._speech._engine.voice().locale().name())

# ----- Trouble -----
said = []
w.say = lambda message, over: said.append(message)
reader._speech._on_error(None, "test")
R.check("an error stops it and says so", said == ["Windows could not read this aloud."] and not reader._speech.playing
        and reader.listen_bar.isHidden(), said)
heard.clear()
s = speech.Speech(); s.find_voice("en"); s.reading.connect(lambda n: heard.append(n))
s.start(["Amen.", "\u2014", "", "Amen."]); until(lambda: not s.playing)
R.check("a part without words is passed over", heard == [0, 3], heard)

# ----- From the widget, and closing -----
w._display("Jude 1:24", "Now unto him that is able to keep you from falling", "en_kjv")
w._open_context_menu(w.card.pos())
item = next(a for a in w._context_menu.actions() if a.text() == "Listen")
item.trigger(); w._context_menu.close()
R.check("Listen in the widget's menu", reader._speech.playing and (reader.book, reader.chapter) == ("Jude", 1)
        and until(lambda: reader.text._spoken == 24), (reader.book, reader.chapter, reader.text._spoken))
voice = reader._speech
vw.close()
R.check("closing the window stops it", not voice.playing)
qt.processEvents()
w.open_verses("read", ("John 11:35", "", "en_kjv")); w._verses_window.reader.start_listening()
w._verses_window.close(); qt.processEvents(); until(lambda: False, 0.3)
R.check("also right after it began", w._verses_window is None)
R.finish()
