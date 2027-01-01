"""The Learn tab: your verses to learn by heart, and practising one: some of its words are blank, and a
click on a blank shows the word."""

import datetime
import math
from PySide6.QtCore import QLocale, QUrl, Qt
from PySide6.QtGui import QColor, QFont, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextOption
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget
import app_style
import learn
from app_style import Bar
from bible_loader import get_translation_name
from verses import is_rtl

LINE_HEIGHT, TALL_LINE_HEIGHT = 160, 115  # percent: room for the line under each blank
TALL_SCRIPTS = ("hi_", "ta_")  # their fonts have wide spacing of their own
WIDTH = 760  # of the column in the middle


class Practice(QTextBrowser):
    """A verse with blanks."""

    def __init__(self, settings):
        super().__init__()
        self._settings = settings
        self.setOpenLinks(False)
        self.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.anchorClicked.connect(self._on_blank)
        self._text, self._blanks, self._seen, self._tall = "", [], set(), False

    def show_verse(self, text, blanks, translation):
        self._text, self._blanks, self._seen = text, blanks, set()
        self._tall = translation.startswith(TALL_SCRIPTS)
        self.draw()

    def hidden(self):
        """How many blanks are still blank."""
        return len(self._blanks) - len(self._seen)

    def show_all(self):
        self._seen = set(range(len(self._blanks)))
        self.draw()

    def _on_blank(self, url):
        self._seen.add(int(url.toString().lstrip("#")))
        self.draw()

    def draw(self):
        """The words of the blanks are there, but see-through: nothing moves when one is shown."""
        c, settings = app_style.colors(), self._settings
        body = QTextCharFormat()
        body.setFontFamilies(app_style.reading_fonts(settings.reading_font, self._text))
        if settings.reading_font == app_style.DYSLEXIC:
            body.setFontHintingPreference(QFont.PreferNoHinting)  # see app_style.even
        body.setFontPointSize(settings.reading_size + 6)
        body.setForeground(QColor(c["text"]))
        document = QTextDocument(self)
        document.setUndoRedoEnabled(False)
        document.setDocumentMargin(0)
        frame = document.rootFrame().frameFormat()
        frame.setMargin(20)
        frame.setBottomMargin(4)  # there is room below the last line already
        document.rootFrame().setFrameFormat(frame)
        option = QTextOption(Qt.AlignLeft)
        option.setTextDirection(Qt.RightToLeft if is_rtl(self._text) else Qt.LeftToRight)
        document.setDefaultTextOption(option)
        cursor = QTextCursor(document)
        block = QTextBlockFormat()
        block.setLineHeight(TALL_LINE_HEIGHT if self._tall else LINE_HEIGHT, QTextBlockFormat.ProportionalHeight.value)
        cursor.setBlockFormat(block)
        last = 0
        for n, (start, end) in enumerate(self._blanks):
            cursor.insertText(self._text[last:start], body)
            word = QTextCharFormat(body)
            word.setFontUnderline(True)
            word.setUnderlineColor(QColor(c["muted"]))
            if n in self._seen:
                word.setForeground(QColor(c["accent"]))
            else:
                word.setForeground(QColor(0, 0, 0, 0))
                word.setAnchor(True)
                word.setAnchorHref(f"#{n}")
            cursor.insertText(self._text[start:end], word)
            last = end
        cursor.insertText(self._text[last:], body)
        at = self.verticalScrollBar().value()
        self.setDocument(document)
        self._fit()
        self.verticalScrollBar().setValue(at)

    def _fit(self):
        """No taller than the verse, so that the buttons are right below it; a long one scrolls."""
        self.document().setTextWidth(self.viewport().width())
        self.setMaximumHeight(math.ceil(self.document().size().height()) + 2 * self.frameWidth())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def loadResource(self, kind, url):
        return None  # nothing here is loaded from anywhere

    def setSource(self, url, *_):
        super().setSource(QUrl())


class LearnView(QWidget):
    def __init__(self, controller, window):
        """`window` is the Bible window: it makes the list, and asks before a verse is taken off it."""
        super().__init__()
        self._controller, self._window = controller, window
        self._tr = controller.tr
        self._verse = None  # (reference, translation) of the one being practised
        self._done = False  # it was just answered, and comes back on another day
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_list())
        self.pages.addWidget(self._build_practice())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.addWidget(self.pages)

    def _build_list(self):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        self.tree = self._window.make_list("learn")
        self.tree.setHeaderLabels([self._tr("Reference"), self._tr("Verse"), self._tr("Comes back")])
        column.addWidget(self.tree, 1)
        column.addWidget(self._window.make_buttons(self.tree, "learn"))
        return page

    def _build_practice(self):
        inside = QWidget()
        inside.setMaximumWidth(WIDTH)
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 8, 0, 0)
        column.setSpacing(12)
        self.name = QLabel()
        font = QFont("Segoe UI", 15)
        font.setWeight(QFont.DemiBold)
        self.name.setFont(font)
        self.name.setWordWrap(True)
        self.bible = self._muted()
        self.step_label = self._muted()
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setMaximum(learn.STEPS)
        self.text = Practice(self._controller.settings)
        self.text.setAccessibleName(self._tr("Learn by Heart"))
        self.text.anchorClicked.connect(lambda _: self._update_buttons())
        self.all_verses = self._button("All Verses", self.show_list)
        self.show_all = self._button("Show All", self._show_all)
        self.not_yet = self._button("Not Yet", lambda: self._answer(False))
        self.knew = self._button("I Knew It", lambda: self._answer(True), main=True)
        self.go_on = self._button("Continue", lambda: self._answer(True), main=True)
        self.next = self._button("Next Verse", self._next, main=True)
        for widget in (self.name, self.bible, self.bar, self.step_label):
            column.addWidget(widget)
        column.addWidget(self.text, 100)
        column.addWidget(Bar((self.all_verses, self.show_all), (self.not_yet, self.knew, self.go_on, self.next)))
        column.addStretch(1)
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        row.addWidget(inside, 100)
        row.addStretch(1)
        return page

    def _muted(self):
        label = QLabel()
        label.setProperty("muted", True)
        label.setWordWrap(True)
        return label

    def _button(self, label, slot, main=False):
        button = QPushButton(self._tr(label))
        button.setAutoDefault(False)
        button.setProperty("main", main)
        button.clicked.connect(lambda: slot())
        return button

    # ----- The list -----

    def _day(self, entry):
        if self._controller.learning.is_due(entry):
            return self._tr("Today")
        date = datetime.date.fromisoformat(entry["due"])
        return QLocale(self._controller.menu_lang).toString(date, QLocale.ShortFormat)

    def show_list(self):
        self._verse = None
        self.refresh()

    def _fill_list(self):
        due = self._controller.learning.due()
        later = sorted((e for e in self._controller.learning.entries if e not in due), key=lambda e: e["due"])
        entries = due + later
        self._window.fill_list(self.tree, [(e["ref"], e["text"], e["translation"]) for e in entries])
        for i, entry in enumerate(entries):
            self.tree.topLevelItem(i).setText(2, self._day(entry))
        self.pages.setCurrentIndex(0)

    # ----- One verse -----

    def practise(self, ref, translation):
        self._verse, self._done = (ref, translation), False
        self._fill_verse()

    def _entry(self):
        return self._controller.learning.entry(*self._verse) if self._verse else None

    def _fill_verse(self):
        tr, entry = self._tr, self._entry()
        step = entry["step"]
        text = " ".join(entry["text"].split())
        self.name.setText(entry["ref"])
        self.bible.setText(get_translation_name(entry["translation"]))
        self.bar.setValue(min(step, learn.STEPS))
        self.bar.setAccessibleName(tr("Step {n} of {total}").format(n=min(step + 1, learn.STEPS), total=learn.STEPS))
        if self._done:
            self.step_label.setText(tr("Well done. This verse comes back on {date}.").format(
                date=QLocale(self._controller.menu_lang).toString(datetime.date.fromisoformat(entry["due"]), QLocale.LongFormat)))
        else:
            how = tr("Read it aloud a few times." if step == 0
                     else "Say it, and fill in the blanks. Click a blank to see what belongs there.")
            self.step_label.setText(how if step >= learn.STEPS
                                    else tr("Step {n} of {total}").format(n=step + 1, total=learn.STEPS) + "  \u00b7  " + how)
        self.text.show_verse(text, [] if self._done else learn.blanks(text, step, entry["ref"]), entry["translation"])
        self._update_buttons()
        self.pages.setCurrentIndex(1)

    def _others(self):
        """What is still to practise today, besides this one."""
        return [e for e in self._controller.learning.due() if (e["ref"], e["translation"]) != self._verse]

    def _update_buttons(self):
        step = self._entry()["step"]
        self.show_all.setVisible(not self._done and step > 0)
        self.show_all.setEnabled(self.text.hidden() > 0)
        self.not_yet.setVisible(not self._done and step > 0)
        self.knew.setVisible(not self._done and step > 0)
        self.go_on.setVisible(not self._done and step == 0)
        self.next.setVisible(self._done and bool(self._others()))

    def _show_all(self):
        self.text.show_all()
        self._update_buttons()

    def _answer(self, knew):
        entry = self._entry()
        if entry is None:
            return self.show_list()
        self._controller.answer_learning(entry, knew)
        entry = self._entry()
        self._done = not self._controller.learning.is_due(entry) if entry else False
        if entry is None:
            return self.show_list()
        self._fill_verse()

    def _next(self):
        others = self._others()
        if others:
            self.practise(others[0]["ref"], others[0]["translation"])

    # -----

    def restyle(self):
        """The colours, or the size or the font of the text, were changed."""
        self.text.draw()

    def refresh(self):
        if self._entry() is None:
            self._verse = None
            self._fill_list()
