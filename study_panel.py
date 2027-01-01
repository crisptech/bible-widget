"""Beside the text in the Read tab: verses related to the chosen one, the same verse in other Bibles,
and your note on it."""

import html
from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QLabel, QPlainTextEdit, QPushButton, QScrollArea, QTabWidget, QTextBrowser, QVBoxLayout, QWidget
)
import app_style
import bible_loader as bl
import crossrefs
import verses
import versification
from app_style import Combo
from settings import READING_SIZE

LONGEST = 220  # characters shown of a related passage
NOTE_SAVE_MS = 700  # after the last key


def passage_text(translation, book, first, last):
    """The words from one (chapter, verse) to another in a book, cut short if they are many."""
    bible, texts, length = bl._load_data(translation)[book], [], 0
    for chapter in range(first[0], last[0] + 1):
        for verse in sorted(map(int, bible.get(chapter, ()))):
            if first <= (chapter, verse) <= last and length <= LONGEST:
                texts.append(bl.clean_text(bible[chapter][str(verse)], translation))
                length += len(texts[-1])
    text = ("" if translation.startswith(bl._NO_SPACE_SCRIPTS) else " ").join(texts)
    if len(text) > LONGEST:
        text = text[:LONGEST].rsplit(" ", 1)[0].rstrip(",;:. ") + "\u2026"
    return text


class StudyPanel(QWidget):
    go = Signal(str, int, int, int)  # book, chapter, first and last verse, in the Bible being read
    back = Signal()
    bibles_changed = Signal()
    TABS = ("related", "compare", "note")

    def __init__(self, controller):
        super().__init__()
        self._controller = controller
        self._tr = tr = controller.tr
        self._place = None  # (translation, book, chapter, first verse, last verse)
        self._keys = []  # what the note is kept under
        self._links = []
        self._typed = False  # is there something in the note that is not saved yet?
        self.setMinimumWidth(250)

        self.back_button = QPushButton()
        self.back_button.setAutoDefault(False)
        self.back_button.clicked.connect(self.back)
        self.back_button.hide()
        self.related = QTextBrowser()
        self.related.setAccessibleName(tr("Related"))
        self.related.setOpenLinks(False)
        self.related.anchorClicked.connect(self._on_link)
        self.related.document().setDocumentMargin(12)
        related = self._page(self.back_button, self.related)

        self.pickers, self.texts = [], []
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 0, 8, 0)
        for n in range(3):
            picker = Combo()
            picker.setAccessibleName(tr("Compare"))
            picker.addItem(tr("Choose a Bible"), "")
            for abbr, name, _ in bl.get_available_translations():
                picker.addItem(name, abbr)
            picker.setMaxVisibleItems(20)
            picker.setSizeAdjustPolicy(Combo.AdjustToMinimumContentsLengthWithIcon)
            chosen = controller.settings.compare
            picker.setCurrentIndex(max(0, picker.findData(chosen[n] if n < len(chosen) else "")))
            picker.activated.connect(lambda _: self._bibles_changed())
            text = QLabel()
            text.setWordWrap(True)
            text.setTextInteractionFlags(Qt.TextSelectableByMouse)
            text.setTextFormat(Qt.PlainText)
            text.setContentsMargins(2, 2, 2, 12)
            column.addWidget(picker)
            column.addWidget(text)
            self.pickers.append(picker)
            self.texts.append(text)
        column.addStretch(1)
        scroll = QScrollArea()
        scroll.setAccessibleName(tr("Compare"))
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(inside)

        self.note_label = QLabel()
        self.note_label.setWordWrap(True)
        self.note = QPlainTextEdit()
        self.note.setTabChangesFocus(True)
        self.note.setAccessibleName(tr("Note"))
        self.note.textChanged.connect(self._note_typed)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(NOTE_SAVE_MS)
        self._timer.timeout.connect(self.save_note)

        self.tabs = QTabWidget()
        self.tabs.tabBar().setAccessibleName(tr("Study"))
        self.tabs.addTab(related, tr("Related"))
        self.tabs.addTab(self._page(scroll), tr("Compare"))
        self.tabs.addTab(self._page(self.note_label, self.note), tr("Note"))
        self.tabs.currentChanged.connect(lambda _: self._fill())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabs)
        self.restyle()
        self.show_place(None)

    def restyle(self):
        """Text in proportion to that of the chapter; the Bibles compared, in its font."""
        settings = self._controller.settings
        times = min(settings.reading_size / READING_SIZE, 1.6)  # the panel is narrow
        self.related.setStyleSheet(f"font-size: {round(10 * times)}pt;")
        self.note.setStyleSheet(f"font-size: {round(10 * times)}pt;")
        for label in self.texts:
            self._set_font(label, round(11 * times))

    def _set_font(self, label, size=None):
        """In a font that has the letters of what it says."""
        chosen = self._controller.settings.reading_font
        size = size or label.font().pointSize()
        families = app_style.reading_fonts(chosen, label.text())
        sheet = f"font-size: {size}pt; font-family: {', '.join(repr(name) for name in families)};"
        if sheet == label.styleSheet():
            return
        font = app_style.even(QFont(), chosen)
        font.setFamilies(families)
        font.setPointSize(size)
        label.setStyleSheet(sheet)  # or the window's own wins
        label.setFont(font)  # what a sheet can't say, see app_style.even

    @staticmethod
    def _page(*widgets):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        for widget in widgets:
            layout.addWidget(widget)
        return page

    def show_tab(self, name):
        self.tabs.setCurrentIndex(self.TABS.index(name))

    def show_place(self, place, keys=()):
        """`place`: (translation, book, chapter, first verse, last verse), or None: nothing is chosen."""
        self.save_note()
        self._place, self._keys = place, list(keys)
        self._fill()

    def show_back(self, reference):
        """The way back to where a related verse was clicked, or None."""
        self.back_button.setVisible(reference is not None)
        if reference is not None:
            self.back_button.setText(self._tr("Back to {reference}").format(reference=reference))

    def _fill(self):
        getattr(self, "_fill_" + self.TABS[self.tabs.currentIndex()])()

    def refresh(self):
        """Draw it again in the colours of now."""
        self._fill()

    def refresh_note(self):
        """The note may have been changed or removed in the Notes tab. What is being typed stays."""
        if not self._typed and self.TABS[self.tabs.currentIndex()] == "note":
            self._fill_note()

    # ----- Related verses -----

    def _fill_related(self):
        c = app_style.colors()
        self._links = []
        if self._place is None:
            return self._say(self._tr("Choose a verse first."))
        translation, book, chapter, verse, _ = self._place
        number = versification.book_number(translation, book)
        standard = versification.to_standard(translation, number, chapter, verse) if number else None
        rows = []
        for b, c1, v1, c2, v2 in crossrefs.related(number, *standard) if standard else ():
            first, last = (versification.from_standard(translation, b, *p) for p in ((c1, v1), (c2, v2)))
            name = versification.book_name(translation, b)
            if not first or not last or last < first:
                continue
            text = passage_text(translation, name, first, last)
            if not bl.has_words(text):
                continue
            reference = f"{name} {first[0]}:{first[1]}"
            if last != first:
                reference += f"-{last[1]}" if last[0] == first[0] else f"-{last[0]}:{last[1]}"
            rows.append(f'<p dir="{"rtl" if verses.is_rtl(text) else "ltr"}" style="margin: 0 0 12px 0;">'
                        f'<a href="{len(rows)}" style="color: {c["accent"]}; font-weight: 600; text-decoration: none;">'
                        f'{html.escape(reference)}</a><br>{html.escape(text)}</p>')
            self._links.append((name, first[0], first[1], last[1] if last[0] == first[0] else first[1]))
        if not rows:
            return self._say(self._tr("No related verses are listed for this one."))
        self.related.setHtml("".join(rows))

    def _say(self, message):
        self.related.setHtml(f'<p style="color: {app_style.colors()["muted"]};">{html.escape(message)}</p>')

    def _on_link(self, url: QUrl):
        self.go.emit(*self._links[int(url.toString())])

    # ----- The same verse in other Bibles -----

    def bibles(self):
        return [p.currentData() for p in self.pickers if p.currentData()]

    def _bibles_changed(self):
        self._controller.settings.compare = self.bibles()
        self._controller.settings.save()
        self._fill_compare()
        self.bibles_changed.emit()

    def _fill_compare(self):
        for picker, label in zip(self.pickers, self.texts):
            other = picker.currentData()
            label.setVisible(bool(other))
            if not other:
                continue
            if self._place is None:
                text = self._tr("Choose a verse first.")
            else:
                translation, book, chapter, first, last = self._place
                found = []
                for verse in range(first, last + 1):
                    found += [v for v in versification.matching(translation, book, chapter, verse, other) if v not in found]
                text = "\n".join(self._verse_text(other, *place) for place in found) or self._tr("Not in this Bible.")
            label.setProperty("muted", self._place is None)
            label.setText(text)
            self._set_font(label)
            label.setLayoutDirection(Qt.RightToLeft if verses.is_rtl(text) else Qt.LeftToRight)
            label.setAlignment(Qt.AlignTop | Qt.AlignLeft)

    @staticmethod
    def _verse_text(translation, book, chapter, verse):
        text = bl.clean_text(bl._load_data(translation)[book][chapter][str(verse)], translation)
        return f"{chapter}:{verse}  {text}"

    # ----- Your note -----

    def _fill_note(self):
        self.note.setEnabled(bool(self._keys))
        note = self._controller.notes.get(self._keys[0])[1] if self._keys else ""
        if note != self.note.toPlainText().strip():
            self.note.blockSignals(True)
            self.note.setPlainText(note)
            self.note.blockSignals(False)
        if self._keys:
            _, book, chapter, first, _ = self._place
            self.note_label.setText(f"{book} {chapter}:{first}")
            self.note.setPlaceholderText(self._tr("Write a note about this verse. It is saved as you type."))
        else:
            self.note_label.setText("")
            self.note.setPlaceholderText(self._tr("Choose a verse first."))

    def _note_typed(self):
        if self._keys:
            self._typed = True
            self._timer.start()

    def save_note(self):
        """Save what was typed, now: also before another verse is chosen or the window closes."""
        self._timer.stop()
        if self._typed:
            self._typed = False
            self._controller.set_note(self._keys[:1], note=self.note.toPlainText())
