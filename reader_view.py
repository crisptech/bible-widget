"""The Read tab: a chapter of the Bible as text to read. Click a verse to choose it, Shift+click for
several; what can be done with it is in the bar below."""

import bisect
import math
from PySide6.QtCore import Qt, QPoint, QPointF, QRectF, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QGuiApplication, QKeySequence, QPainter, QPainterPath, QPen, QShortcut, QTextBlockFormat, QTextCharFormat,
    QTextCursor, QTextDocument, QTextLength, QTextLine, QTextTableFormat
)
from PySide6.QtWidgets import (
    QApplication, QLabel, QPushButton, QSplitter, QTextEdit, QToolButton, QVBoxLayout, QWidget
)
import app_style
import bible_loader as bl
import plans
import recordings
import verses
import versification
from app_style import Bar, Combo, Swatch
from notes import COLORS, verse_key
from settings import DEFAULT_READER, LISTEN_SPEEDS, READING_SIZE, READING_SIZES, WINDOWS_VOICE
from study_panel import StudyPanel

TEXT_WIDTH = 640  # the widest a line of text of the usual size gets: longer ones are hard to follow
SIDE = 16  # beside the text: room for the marking around it, and for the dot of a note
LINE_HEIGHT = 126  # percent
TALL_SCRIPTS = ("hi", "ta")  # their fonts have wide spacing of their own
SMALL_DIGITS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")  # raised by the font itself, so every line stays equally tall
POETRY = {18, 19, 20, 22, 25}  # Job, Psalms, Proverbs, Song of Solomon, Lamentations: a line for each verse


class ChapterText(QTextEdit):
    """One chapter. `clicked(verse, extend)` when a verse is clicked."""
    clicked = Signal(int, bool)
    zoomed = Signal(int)  # Ctrl+wheel: 1 for larger, -1 for smaller text

    def __init__(self, settings):
        super().__init__()
        self._settings = settings
        self.setReadOnly(True)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QTextEdit { background: palette(base); border: 1px solid palette(mid); border-radius: 8px; }")
        self.viewport().setCursor(Qt.ArrowCursor)
        self._starts, self._spans = [], []  # where each verse starts, and (verse, start, end)
        self._chosen = None
        self._spoken = None  # the verse being read aloud
        self._highlights, self._noted = {}, set()  # {verse: colour}, and the verses with a note
        self._pressed = None
        self._columns = 1

    def _formats(self, text):
        """How this text and the small verse numbers look."""
        c = app_style.colors()
        body = QTextCharFormat()
        body.setFontFamilies(app_style.reading_fonts(self._settings.reading_font, text + "0123456789".translate(SMALL_DIGITS)))
        if self._settings.reading_font == app_style.DYSLEXIC:
            body.setFontHintingPreference(QFont.PreferNoHinting)  # see app_style.even
        body.setFontPointSize(self._settings.reading_size)
        body.setForeground(QColor(c["text"]))
        number = QTextCharFormat(body)
        number.setForeground(QColor(c["accent"]))
        return body, number

    def _title_size(self):
        """Large text needs no title that is larger still in proportion."""
        return self._settings.reading_size + 10

    def _new_document(self):
        document = QTextDocument(self)
        document.setUndoRedoEnabled(False)
        document.setDocumentMargin(0)
        page = document.rootFrame().frameFormat()
        page.setTopMargin(26)
        page.setBottomMargin(30)
        page.setLeftMargin(SIDE)
        page.setRightMargin(SIDE)
        document.rootFrame().setFrameFormat(page)
        self._starts, self._spans = [], []
        return document

    def _write_verse(self, cursor, verse, text, number, body, shown=None):
        start = cursor.position()
        cursor.insertText((shown or str(verse)).translate(SMALL_DIGITS) + "\u00a0", number)
        cursor.insertText(text, body)
        self._starts.append(start)
        self._spans.append((verse, start, cursor.position()))

    def _show_document(self, document, columns):
        self._chosen, self._columns = None, columns
        self.setDocument(document)  # this also deletes the last one
        self._fit()
        # Lay out all of it now: until it has, Qt only guesses how far the text scrolls
        self.verticalScrollBar().setMaximum(max(0, math.ceil(document.size().height()) - self.viewport().height()))
        self.verticalScrollBar().setValue(0)

    def show_columns(self, title, names, rows):
        """A chapter in several Bibles side by side. names: [(Bible, right to left)];
        rows: [(verse, [text])], the first of the texts being that of the Bible being read."""
        c = app_style.colors()
        body, number = self._formats(title + "".join(texts[0] + "".join(text for other in texts[1:] for _, text in other) for _, texts in rows))
        head = QTextCharFormat()
        head.setFontFamilies(["Segoe UI"])
        head.setFontPointSize(self._settings.reading_size * 10 / READING_SIZE)
        head.setFontWeight(QFont.DemiBold)
        head.setForeground(QColor(c["muted"]))
        big = QTextCharFormat(body)
        big.setFontPointSize(self._title_size())
        document = self._new_document()
        cursor = QTextCursor(document)
        cursor.beginEditBlock()
        cursor.insertText(title, big)
        look = QTextTableFormat()
        look.setBorder(0)
        look.setCellPadding(7)
        look.setCellSpacing(0)
        look.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        look.setColumnWidthConstraints([QTextLength(QTextLength.PercentageLength, 100 / len(names))] * len(names))
        table = cursor.insertTable(len(rows) + 1, len(names), look)
        for column, (name, rtl) in enumerate(names):
            line = QTextBlockFormat()
            line.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
            table.cellAt(0, column).firstCursorPosition().insertText(name, head)
            for row, (verse, texts) in enumerate(rows, start=1):
                cell = table.cellAt(row, column).firstCursorPosition()
                cell.setBlockFormat(line)
                if column:
                    for i, (own, text) in enumerate(texts[column]):
                        cell.insertText((" " if i else "") + own.translate(SMALL_DIGITS) + "\u00a0", number)
                        cell.insertText(text, body)
                else:
                    self._write_verse(cell, verse, texts[0], number, body)
        cursor.endEditBlock()
        # Where the verses are is read once all of the table is filled: filling one cell moves the next
        self._starts, self._spans = [], []
        for row, (verse, _) in enumerate(rows, start=1):
            cell = table.cellAt(row, 0)
            self._starts.append(cell.firstPosition())
            self._spans.append((verse, cell.firstPosition(), cell.lastPosition()))
        self._show_document(document, len(names))

    def show_chapter(self, title, rows, headings, breaks, poetry, rtl, spaced=True, line_height=LINE_HEIGHT):
        """rows: [(verse, text)]; headings: {verse: text}; breaks: verses that start a paragraph."""
        c = app_style.colors()
        body, number = self._formats(title + "".join(text for _, text in rows))
        heading = QTextCharFormat()
        heading.setFontFamilies(["Segoe UI"])
        heading.setFontPointSize(self._settings.reading_size * 12 / READING_SIZE)
        heading.setFontWeight(QFont.DemiBold)
        heading.setForeground(QColor(c["muted"]))
        big = QTextCharFormat(body)
        big.setFontPointSize(self._title_size())

        def block(above, below, line=line_height):
            f = QTextBlockFormat()
            f.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
            f.setAlignment(Qt.AlignLeft)  # the side the text starts from
            f.setTopMargin(above)
            f.setBottomMargin(below)
            f.setLineHeight(line, QTextBlockFormat.ProportionalHeight.value)
            return f

        document = self._new_document()
        cursor = QTextCursor(document)
        cursor.beginEditBlock()
        cursor.setBlockFormat(block(0, 10, 100))
        cursor.insertText(title, big)
        fresh = True  # the next verse starts a paragraph
        for verse, text in rows:
            if verse in headings:
                cursor.insertBlock(block(20, 3, 110), heading)
                cursor.insertText(headings[verse], heading)
                fresh = True
            if fresh or poetry or verse in breaks:
                cursor.insertBlock(block(9 if poetry else 10, 0), body)
            elif spaced:
                cursor.insertText(" ", body)
            fresh = False
            self._write_verse(cursor, verse, text, number, body)
        cursor.endEditBlock()
        self._show_document(document, 1)

    def mark(self, highlights, noted):
        """Colour these verses, and put a dot beside the ones with a note."""
        if (highlights, noted) != (self._highlights, self._noted):
            self._highlights, self._noted = highlights, noted
            self.viewport().update()

    def choose(self, first, last, scroll=False):
        """Mark the chosen verses; `scroll`: and bring the first of them into view."""
        self._chosen = (first, last) if first is not None else None
        self.viewport().update()
        if scroll and self._chosen:
            self._bring_into_view(first)

    def _bring_into_view(self, verse):
        start = next((s for v, s, _ in self._spans if v >= verse), None)
        if start is not None:
            top, height = self._top(start), self.viewport().height()
            if not 0 <= top <= height * 0.7:
                self.verticalScrollBar().setValue(int(self.verticalScrollBar().value() + top - height * 0.3))

    def follow(self, verse):
        """Mark the verse being read aloud (None: none), and scroll along unless you scrolled elsewhere."""
        before = next(((s, e) for v, s, e in self._spans if v == self._spoken), None)
        if verse is not None and (before is None or self._in_view(*before)):
            self._bring_into_view(verse)
        self._spoken = verse
        self.viewport().update()

    def _shapes(self, start, end):
        """Where the text between two positions is: a rectangle for each line of it."""
        layout, shapes = self.document().documentLayout(), []
        block = self.document().findBlock(start)
        while block.isValid() and block.position() < end:
            text = block.layout()
            corner = layout.blockBoundingRect(block).topLeft()
            first, last = max(0, start - block.position()), min(block.length() - 1, end - block.position())
            for i in range(text.lineCount()):
                line = text.lineAt(i)
                here, there = max(first, line.textStart()), min(last, line.textStart() + line.textLength())
                if here < there:
                    # Both sides of the first and last letters: a number runs left to right in Arabic too
                    ends = (*range(here, min(here + 4, there)), there - 1)
                    sides = [line.cursorToX(at, side)[0] for at in ends for side in (QTextLine.Leading, QTextLine.Trailing)]
                    x1, x2 = min(sides), max(sides)
                    shapes.append(QRectF(corner.x() + x1 - 3, corner.y() + line.y() - 3,
                                         x2 - x1 + 6, line.ascent() + line.descent() + 6))
            block = block.next()
        return shapes

    def _in_view(self, start, end):
        """Is any paragraph that this text is in on show?"""
        layout, scrolled = self.document().documentLayout(), self.verticalScrollBar().value()
        top = layout.blockBoundingRect(self.document().findBlock(start)).top()
        bottom = layout.blockBoundingRect(self.document().findBlock(end)).bottom()
        return top - scrolled < self.viewport().height() and bottom - scrolled > 0

    def paintEvent(self, event):
        """The chosen verses are marked behind the text."""
        if self._chosen or self._highlights or self._noted or self._spoken:
            c = app_style.colors()
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(0, -self.verticalScrollBar().value())
            for verse, start, end in self._spans:
                chosen = self._chosen is not None and self._chosen[0] <= verse <= self._chosen[1]
                color = self._highlights.get(verse)
                spoken = verse == self._spoken
                if not (chosen or color or spoken or verse in self._noted) or not self._in_view(start, end):
                    continue
                shapes = self._shapes(start, end)
                if chosen or color or spoken:
                    path = QPainterPath()
                    for shape in shapes:
                        one = QPainterPath()
                        one.addRoundedRect(shape, 4, 4)
                        path = path.united(one)
                    painter.setPen(QPen(QColor(c["accent"]), 1.5) if chosen else Qt.NoPen)
                    painter.setBrush(QColor(c[color or "selected"]))
                    painter.drawPath(path)
                    if spoken:
                        tint = QColor(c["accent"])
                        tint.setAlpha(70)
                        painter.setPen(Qt.NoPen)
                        painter.setBrush(tint)
                        painter.drawPath(path)
                if verse in self._noted and shapes:
                    first = shapes[0]
                    rtl = self.document().findBlock(start).textDirection() == Qt.RightToLeft
                    x = self.document().size().width() - SIDE / 2 if rtl and self._columns == 1 else SIDE / 2
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(c["accent"]))
                    painter.drawEllipse(QPointF(x, first.center().y()), 3, 3)
            painter.end()
        super().paintEvent(event)

    def _fit(self):
        """Keep the text in a column of a comfortable width, in the middle."""
        widest = TEXT_WIDTH * self._settings.reading_size // READING_SIZE if self._columns == 1 else 10 ** 4
        side = max(10, (self.width() - widest) // 2)
        self.setViewportMargins(side, 0, max(8, side - 14), 0)

    def resizeEvent(self, event):
        self._fit()
        super().resizeEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:  # Qt's own zoom does not reach text with a size of its own
            if event.angleDelta().y():
                self.zoomed.emit(1 if event.angleDelta().y() > 0 else -1)
            return event.accept()
        super().wheelEvent(event)

    def anchor(self):
        """What to keep in place while the look of the text changes: (position in it, height on show)."""
        chosen = next((s for v, s, _ in self._spans if self._chosen and v == self._chosen[0]), None)
        for position in (chosen, self.cursorForPosition(QPoint(self.viewport().width() // 2, 4)).position()):
            if position is not None:
                top = self._top(position)
                if 0 <= top <= self.viewport().height():
                    break
        return position, top

    def _top(self, position):
        cursor = QTextCursor(self.document())
        cursor.setPosition(min(position, self.document().characterCount() - 1))
        return self.cursorRect(cursor).top()

    def put_back(self, anchor):
        position, top = anchor
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + self._top(position) - top)

    def verse_at(self, point):
        cursor = self.cursorForPosition(point)
        i = bisect.bisect_right(self._starts, cursor.position()) - 1
        if i < 0 or cursor.position() > self._spans[i][2]:
            return None
        return self._spans[i][0]

    def mousePressEvent(self, event):
        self._pressed = event.position().toPoint() if event.button() == Qt.LeftButton else None
        if self._pressed is not None and event.modifiers() & Qt.ShiftModifier:
            return event.accept()  # up to this verse; Qt would mark the words up to here instead
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self._pressed is None or self.textCursor().hasSelection():
            return  # words were marked by dragging, to copy them
        verse = self.verse_at(event.position().toPoint())
        if verse is not None:
            self.clicked.emit(verse, bool(event.modifiers() & Qt.ShiftModifier))


class ReaderView(QWidget):
    def __init__(self, controller):
        super().__init__()
        self._controller = controller
        self._tr = tr = controller.tr
        self.translation = self.book = self.chapter = None
        self.chosen = None  # (first verse, last verse)
        self._keys = {}  # {verse of the chapter: what its note is kept under}

        self.previous = self._arrow("\u2039", tr("Previous chapter"), -1)
        self.next = self._arrow("\u203a", tr("Next chapter"), 1)
        self.books = Combo()
        self.chapters = Combo()
        self.translations = Combo()
        for combo, name in ((self.books, "Book"), (self.chapters, "Chapter"), (self.translations, "Translation")):
            combo.setMaxVisibleItems(20)
            combo.setAccessibleName(tr(name))
            combo.setToolTip(tr(name))
        self.books.setMinimumWidth(170)
        self.chapters.setMinimumWidth(76)
        for abbr, name, _ in bl.get_available_translations():
            self.translations.addItem(name, abbr)
        self.books.activated.connect(lambda _: self.go(self.translation, self.books.currentText(), None))
        self.chapters.activated.connect(lambda _: self.go(self.translation, self.book, self.chapters.currentData()))
        self.translations.activated.connect(lambda _: self.change_translation(self.translations.currentData()))
        self.smaller = self._size_button("A\u2212", tr("Smaller Text"), -1)
        self.larger = self._size_button("A+", tr("Larger Text"), 1)
        self.side_by_side = self._toggle(tr("Side by Side"), self._show_columns)
        self.study = self._toggle(tr("Study"), self._show_panel)
        self.listen = QToolButton()
        self.listen.setText(tr("Listen"))
        self.listen.setCheckable(True)
        self.listen.setMaximumHeight(32)
        self.listen.clicked.connect(lambda on: self.start_listening() if on else self.stop_listening())
        # Each made when it is first needed: Windows' voice, and the recordings. _voice is the one in use
        self._speech = self._recording = self._voice = None
        self.translations.setSizeAdjustPolicy(Combo.AdjustToMinimumContentsLengthWithIcon)
        self.translations.setMinimumContentsLength(20)
        top = Bar((self.previous, self.books, self.chapters, self.next, self.smaller, self.larger),
                  (self.translations, self.listen, self.side_by_side, self.study))

        self.text = ChapterText(controller.settings)
        self.text.setAccessibleName(self._tr("Read"))
        self.text.clicked.connect(self._on_click)
        self.text.zoomed.connect(self.zoom)

        self.chosen_label = QLabel()
        font = QFont(self.chosen_label.font())
        font.setWeight(QFont.DemiBold)
        self.chosen_label.setFont(font)
        self.swatches = []
        for color, label in (*zip(COLORS, ("Yellow", "Green", "Blue", "Pink", "Purple")), ("", "No Highlight")):
            swatch = Swatch(color, tr(label))
            swatch.clicked.connect(lambda _=False, c=color: self._highlight(c))
            self.swatches.append(swatch)
        self.actions = []
        for label, slot in (("Add to Favorites", self._toggle_favorite), ("Learn This Verse", self._learn), ("Copy Verse", self._copy),
                            ("Save as Image", self._save_image), ("Show on Widget", self._show)):
            button = QPushButton(tr(label))
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, s=slot: s())
            self.actions.append(button)
        self.favorite_button = self.actions[0]
        self.favorite_button.setText(tr("Remove from Favorites"))
        self.favorite_button.setMinimumWidth(self.favorite_button.sizeHint().width())
        self.actions[-1].setProperty("main", True)
        bar = Bar((self.chosen_label, *self.swatches), self.actions)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(top)
        self.panel = StudyPanel(controller)
        self.panel.go.connect(self._go_related)
        self.panel.back.connect(self._go_back)
        self.panel.bibles_changed.connect(lambda: self.side_by_side.isChecked() and self._redraw())
        self._way_back = []  # where related verses were clicked
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(12)
        self.split.addWidget(self.text)
        self.split.addWidget(self.panel)
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([640, 300])
        self.study.setChecked(controller.settings.study_panel)
        self.panel.setVisible(controller.settings.study_panel)
        layout.addWidget(self.split, 1)
        # Under the text while it is read aloud
        self.listen_label = QLabel()
        self.pause_button, self.stop_button = QPushButton(tr("Pause")), QPushButton(tr("Stop"))
        self.pause_button.clicked.connect(self._pause)
        self.stop_button.clicked.connect(self.stop_listening)
        for button in (self.pause_button, self.stop_button):
            button.setAutoDefault(False)
        self.person_button = QPushButton(tr("Hear a Person Read"))
        self.person_button.setAutoDefault(False)
        self.person_button.clicked.connect(self._hear_person)
        self.listen_bar = Bar((self.listen_label,), (self.person_button, self.pause_button, self.stop_button))
        self.listen_bar.hide()
        layout.addWidget(self.listen_bar)
        # Under a chapter that belongs to the reading plan
        self.plan_label = QLabel()
        self.plan_button = QPushButton()
        self.plan_button.setAutoDefault(False)
        self.plan_button.clicked.connect(lambda: self._plan_step())
        self._plan_step = lambda: None
        self.plan_bar = Bar((self.plan_label,), (self.plan_button,))
        layout.addWidget(self.plan_bar)
        layout.addWidget(bar)
        for keys, step in (("Ctrl+Left", -1), ("Ctrl+Right", 1)):
            QShortcut(QKeySequence(keys), self, lambda s=step: self.step(s if self.layoutDirection() == Qt.LeftToRight else -s))
        for keys, step in (("Ctrl+Up", -1), ("Ctrl+Down", 1)):
            QShortcut(QKeySequence(keys), self, lambda s=step: self._step_verse(s))
        for keys, step in (("Ctrl++", 1), ("Ctrl+=", 1), ("Ctrl+-", -1), ("Ctrl+0", 0)):
            QShortcut(QKeySequence(keys), self, lambda s=step: self.zoom(s))
        QShortcut(QKeySequence.Copy, self, self._copy_key, context=Qt.WidgetWithChildrenShortcut)
        self._update_bar()
        self._update_size_buttons()

    def _arrow(self, sign, label, step):
        button = QToolButton()
        button.setText(sign)
        button.setFont(QFont("Segoe UI", 15))
        button.setFixedSize(38, 32)
        button.setProperty("arrow", True)
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.clicked.connect(lambda: self.step(step))
        return button

    def _size_button(self, sign, label, step):
        button = QToolButton()
        button.setText(sign + "\u200e")  # not turned around in Arabic
        button.setFixedSize(38, 32)
        button.setProperty("small", True)
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.clicked.connect(lambda: self.zoom(step))
        return button

    def _toggle(self, label, slot):
        button = QToolButton()
        button.setText(label)
        button.setCheckable(True)
        button.setMaximumHeight(32)
        button.toggled.connect(slot)
        return button

    def _others(self):
        """The Bibles to stand beside this one: the first two chosen under Compare."""
        return [abbr for abbr in dict.fromkeys(self.panel.bibles()) if abbr != self.translation][:2]

    def _show_columns(self, on):
        if on and not self._others():  # choose one first
            self.study.setChecked(True)
            self.panel.show_tab("compare")
        self._redraw()

    def _show_panel(self, shown):
        if shown != self._controller.settings.study_panel:
            self._controller.settings.study_panel = shown
            self._controller.settings.save()
        self.panel.setVisible(shown)

    # ----- Where we are -----

    def go(self, translation, book, chapter, first=None, last=None):
        """Show a chapter (None: the book's first), with these verses chosen."""
        chapters = bl.get_chapters(translation, book)
        if not chapters:
            return False
        if chapter is None:
            chapter = chapters[0]
        elif chapter not in chapters:
            return False
        if translation != self.translation:
            self.books.clear()
            self.books.addItems(bl.get_books(translation))
            self.translations.setCurrentIndex(self.translations.findData(translation))
        if (translation, book) != (self.translation, self.book):
            self.books.setCurrentIndex(self.books.findText(book))
            self.chapters.clear()
            for number in chapters:
                self.chapters.addItem(str(number), number)
        self.stop_listening()
        self.translation, self.book, self.chapter = translation, book, chapter
        self.chapters.setCurrentIndex(self.chapters.findData(chapter))
        self.previous.setEnabled(bl.step_chapter(translation, book, chapter, -1) is not None)
        self.next.setEnabled(bl.step_chapter(translation, book, chapter, 1) is not None)
        self._way_back = []
        self.panel.show_back(None)
        self._draw()
        self.choose(first, last, scroll=True)
        self._update_plan()
        return True

    # ----- Reading aloud -----

    def start_listening(self, reader=None):
        """Read aloud from the chosen verse, or from the top, to the end of the chapter: by a person if this
        chapter was recorded, unless you chose Windows' voice."""
        self.stop_listening()
        self.listen.setChecked(False)
        if self.book is None:
            return
        rows = [(verse, text) for _, text, verse in verses.chapter_verses(self.translation, self.book, self.chapter)
                if text.strip()]
        if recordings.find(self.translation, self.book, self.chapter):
            reader = reader or self._controller.settings.listen_reader or self._ask_reader()
            if not reader:
                return
            if reader != WINDOWS_VOICE and self._start_recording(reader, rows):
                return
        self._start_speech(rows)

    def _ask_reader(self):
        """Once, before the first download."""
        answer = self.window().ask(
            "A person can read this Bible to you. Each chapter is downloaded from openbible.com or archive.org when "
            "you first listen to it (2 to 5 MB on average) and kept on this PC. You can change this in Settings.",
            ("Hear a Person Read", "Use Windows' Voice"))
        reader = (DEFAULT_READER, WINDOWS_VOICE, None)[answer]
        if reader:
            self._controller.set_listen_reader(reader)
        return reader

    def _start_recording(self, reader, rows):
        chapter = recordings.find(self.translation, self.book, self.chapter, reader)
        if chapter is None or len(chapter.starts) != len(rows):
            return False
        parts = [(verse, start) for (verse, _), start in zip(rows, chapter.starts)
                 if start is not None and (not self.chosen or verse >= self.chosen[0])]
        if not self.chosen:
            parts.insert(0, (None, 0.0))
        if not parts:
            return False
        if self._recording is None:
            from player import Recording
            self._recording = Recording(self)
            self._recording.reading.connect(self._on_reading)
            self._recording.ended.connect(self._on_ended)
            self._recording.failed.connect(self._no_recording)
            self._recording.loading.connect(lambda percent: self.listen_label.setText(
                f"{self._tr('Loading...')} {percent}%"))
        self._begin(self._recording, [verse for verse, _ in parts])
        self._recording.start(chapter, [start for _, start in parts], self._speed())
        return True

    def _no_recording(self):
        """It could not be downloaded or played: Windows reads instead."""
        self._controller.say(self._tr("The recording could not be loaded. Windows' voice reads instead."), self.window())
        self.start_listening(WINDOWS_VOICE)

    def _start_speech(self, rows):
        QApplication.setOverrideCursor(Qt.WaitCursor)  # finding the voices can take a second
        try:
            if self._speech is None:
                from speech import Speech
                self._speech = Speech(self)
                self._speech.reading.connect(self._on_reading)
                self._speech.ended.connect(self._on_ended)
                self._speech.failed.connect(lambda: self._controller.say(
                    self._tr("Windows could not read this aloud."), self.window()))
            found = self._speech.find_voice(self.translation.split("_")[0])
        finally:
            QApplication.restoreOverrideCursor()
        if not found:
            if self.window().confirm("Windows has no voice for this Bible's language. You may be able to add one in "
                                     "Windows' speech settings.", "Open Speech Settings"):
                QDesktopServices.openUrl(QUrl("ms-settings:speech"))
            return
        rows = [(verse, text) for verse, text in rows if not self.chosen or verse >= self.chosen[0]]
        if not self.chosen:
            rows.insert(0, (None, f"{self.book} {self.chapter}"))
        self._begin(self._speech, [verse for verse, _ in rows])
        self._speech.start([text for _, text in rows], self._speed())

    def _begin(self, voice, spoken):
        self._voice, self._spoken_verses = voice, spoken
        self.listen.setChecked(True)
        self.pause_button.setText(self._tr("Pause"))
        offered = voice is self._speech and self.translation.startswith("en_")
        self.person_button.setToolTip(bl.get_translation_name(self._recorded_bible()) if offered else "")
        self.person_button.setVisible(offered)
        self.listen_bar.show()

    def _recorded_bible(self):
        """This Bible if this chapter of it was recorded, or else the nearest one in English that was."""
        nearest = ("en_bsb",) if self.translation in ("en_bbe", "en_web") else ("en_kjv", "en_bsb")
        return next((bible for bible in (self.translation, *nearest)
                     if recordings.find(bible, self.book, self.chapter)), "en_bsb")

    def _hear_person(self):
        """From the verse Windows' voice has come to, in a Bible that was recorded."""
        verse = self.text._spoken
        reader = self._controller.settings.listen_reader
        if reader == WINDOWS_VOICE:
            reader = DEFAULT_READER
            self._controller.set_listen_reader(reader)
        self.stop_listening()
        if verse is not None:
            self.choose(verse, verse)
        bible = self._recorded_bible()
        if self.translation != bible:
            self.change_translation(bible)
        self.start_listening()

    def _speed(self):
        return LISTEN_SPEEDS[self._controller.settings.listen_speed]

    def _on_reading(self, n):
        verse = self._spoken_verses[n]
        self.listen_label.setText(f"{self.book} {self.chapter}" + (f":{verse}" if verse else ""))
        self.text.follow(verse)

    def _pause(self):
        if self._voice.paused:
            self._voice.resume()
        else:
            self._voice.pause()
        self.pause_button.setText(self._tr("Continue" if self._voice.paused else "Pause"))

    def stop_listening(self):
        if self._voice is not None:
            self._voice.stop()

    def _on_ended(self):
        self.listen.setChecked(False)
        self.listen_bar.hide()
        self.text.follow(None)

    def set_listen_speed(self, speed):
        if self._voice is not None:
            self._voice.set_speed(LISTEN_SPEEDS[speed])

    def _update_plan(self):
        """Under a chapter of today's reading: tick it off, then go on to the next."""
        progress = self._controller.plans
        plan = progress.active()
        for day in progress.reading(plan) if plan and self.book else ():
            chapters = plans.days(plan)[day]
            here = [c for c in chapters if (plans.place(c, self.translation) or ())[:2] == (self.book, self.chapter)]
            if here:
                break
        else:
            return self.plan_bar.hide()
        tr, left = self._tr, [c for c in chapters if not progress.is_read(plan, c)]
        name = lambda chapter: plans.label(chapter, self.translation)
        self.plan_label.setText(tr("Day {n} of {days}").format(n=day + 1, days=len(plans.days(plan))) + ":  "
                                + ",  ".join(map(name, chapters)) if left else tr("Today's reading is done."))
        unread = [c for c in here if c in left]
        if unread:
            self.plan_button.setText(tr("Mark as Read"))
            self._plan_step = lambda: self._controller.mark_read(unread, True, over=self.window())
        elif left:
            self.plan_button.setText(tr("Next: {chapter}").format(chapter=name(left[0])))
            self._plan_step = lambda: self.window().read_chapter(left[0])
        self.plan_button.setVisible(bool(left))
        self.plan_bar.show()

    def _draw(self):
        translation, book, chapter = self.translation, self.book, self.chapter
        rows = [(verse, text) for _, text, verse in verses.chapter_verses(translation, book, chapter)]
        number = versification.book_number(translation, book)
        breaks = set()
        for verse, _ in rows if number else ():
            standard = versification.to_standard(translation, number, chapter, verse)
            if standard and standard[1] in versification.starts_section(number, standard[0]):
                breaks.add(verse)
        self._keys = {verse: verse_key(translation, book, chapter, verse) for verse, _ in rows}
        sample = rows[0][1] if rows else ""
        others = self._others() if self.side_by_side.isChecked() else []
        if others:
            self._draw_columns(rows, others, verses.is_rtl(sample))
            return self._mark_notes()
        self.text.show_chapter(f"{book} {chapter}", rows, bl.get_headings(translation, book, chapter), breaks,
                               number in POETRY, verses.is_rtl(sample),
                               spaced=not translation.startswith(bl._NO_SPACE_SCRIPTS),
                               line_height=100 if translation.startswith(TALL_SCRIPTS) else LINE_HEIGHT)
        self._mark_notes()

    def _draw_columns(self, rows, others, rtl):
        """The chapter beside the same verses in other Bibles, lined up verse by verse."""
        table, names = [(verse, [text]) for verse, text in rows], [(bl.get_translation_name(self.translation), rtl)]
        for other in others:
            shown, sample = set(), ""
            for verse, texts in table:
                cell = []
                for place in versification.matching(self.translation, self.book, self.chapter, verse, other):
                    if place in shown:
                        continue  # it stands beside the verse before, which is a part of the same one
                    shown.add(place)
                    name, chapter, number = place
                    text = bl.clean_text(bl._load_data(other)[name][chapter][str(number)], other)
                    sample = sample or text
                    cell.append((str(number) if chapter == self.chapter else f"{chapter}:{number}", text))
                texts.append(cell)
            names.append((bl.get_translation_name(other), verses.is_rtl(sample)))
        self.text.show_columns(f"{self.book} {self.chapter}", names, table)

    def _redraw(self):
        if self.book is not None:
            chosen, bar = self.chosen, self.text.verticalScrollBar()
            at = bar.value()
            self._draw()
            bar.setValue(at)
            self.choose(*(chosen or (None, None)), scroll=True)

    def zoom(self, step):
        """Larger text (1), smaller (-1) or the usual size (0)."""
        sizes, settings = READING_SIZES, self._controller.settings
        at = sizes.index(settings.reading_size) + step if step else sizes.index(READING_SIZE)
        size = sizes[max(0, min(at, len(sizes) - 1))]
        if size != settings.reading_size:
            self._controller.set_reading(size=size)

    def restyle(self):
        """The size or the font of the text was changed: the same words stay in view."""
        anchor = self.text.anchor() if self.book is not None else None
        self._redraw()
        self.panel.restyle()
        if anchor:
            self.text.put_back(anchor)
        self._update_size_buttons()

    def _update_size_buttons(self):
        size = self._controller.settings.reading_size
        self.smaller.setEnabled(size > READING_SIZES[0])
        self.larger.setEnabled(size < READING_SIZES[-1])

    def recolor(self):
        """Windows changed between light and dark: the colours are in the text."""
        self._redraw()
        self.panel.refresh()

    def _mark_notes(self):
        notes = {e["verse"]: e for e in self._controller.notes.entries}
        found = {verse: notes[key] for verse, key in self._keys.items() if key in notes}
        self.text.mark({v: e["color"] for v, e in found.items() if e["color"] in COLORS},
                       {v for v, e in found.items() if e["note"]})

    def open_passage(self, reference, translation):
        """Show a passage, such as "John 3:16-18", in its chapter."""
        found = verses.parse_reference(reference, translation)
        return found is not None and self.go(translation, *found)

    def step(self, step):
        to = bl.step_chapter(self.translation, self.book, self.chapter, step) if self.book else None
        if to:
            self.go(self.translation, *to)

    def change_translation(self, translation):
        """The same place in another Bible, which may count it differently."""
        self._controller.set_reading_bible(translation)
        verse = self.chosen[0] if self.chosen else None
        first = verse or next(iter(self.text._spans), (1,))[0]
        place = versification.same_verse(self.translation, self.book, self.chapter, first, translation)
        if place is None:
            place = (bl.get_books(translation)[0], None, None)
        self.go(translation, *place[:2], *((place[2], place[2]) if verse else ()))

    # ----- The chosen verses -----

    def _on_click(self, verse, extend):
        if extend and self.chosen:
            self.choose(min(verse, self.chosen[0]), max(verse, self.chosen[1]))
        elif self.chosen == (verse, verse):
            self.choose(None, None)
        else:
            self.choose(verse, verse)

    def _step_verse(self, step):
        numbers = [v for v, _, _ in self.text._spans]
        if not numbers:
            return
        at = numbers.index(self.chosen[0]) + step if self.chosen and self.chosen[0] in numbers else 0
        verse = numbers[max(0, min(at, len(numbers) - 1))]
        self.choose(verse, verse, scroll=True)

    def choose(self, first, last, scroll=False):
        self.chosen = (first, last if last is not None else first) if first is not None else None
        self.text.choose(*(self.chosen or (None, None)), scroll=scroll)
        self.panel.show_place((self.translation, self.book, self.chapter, *self.chosen) if self.chosen else None,
                              self._chosen_keys())
        self._update_bar()

    def _chosen_keys(self):
        """What the notes and highlights of the chosen verses are kept under."""
        return [key for verse, key in self._keys.items() if self.chosen and self.chosen[0] <= verse <= self.chosen[1]]

    def _highlight(self, color):
        if self.chosen:
            self._controller.set_note(self._chosen_keys(), color=color)
            self.refresh()

    def _go_related(self, book, chapter, first, last):
        self._way_back.append((self.translation, self.book, self.chapter, *self.chosen, self.passage()[0]))
        way_back = self._way_back
        self.go(self.translation, book, chapter, first, last)
        self._way_back = way_back
        self.panel.show_back(way_back[-1][-1])

    def _go_back(self):
        if self._way_back:
            way_back = self._way_back
            self.go(*way_back.pop()[:-1])
            self._way_back = way_back
            self.panel.show_back(way_back[-1][-1] if way_back else None)

    def passage(self, fits=None):
        """(reference, text, translation) of the chosen verses, or None."""
        if not self.chosen:
            return None
        return (*verses.get_passage(self.translation, self.book, self.chapter, *self.chosen, fits=fits), self.translation)

    def _update_bar(self):
        passage = self.passage()
        self.chosen_label.setText(passage[0] if passage else self._tr("Click a verse to choose it"))
        for button in self.actions:
            button.setEnabled(passage is not None)
        self.favorite_button.setText(self._tr(self._controller.favorite_label(passage)))
        colors = {self._controller.notes.get(key)[0] for key in self._chosen_keys()}
        for swatch in self.swatches:
            swatch.setEnabled(passage is not None)
            swatch.setChecked(bool(swatch.color) and colors == {swatch.color})

    def refresh(self):
        """Favorites or notes were changed."""
        if self.book is not None:
            self._mark_notes()
        self.panel.refresh_note()
        self._update_bar()
        self._update_plan()

    def _toggle_favorite(self):
        if self.chosen:
            self._controller.toggle_favorite(self.passage(), over=self.window())
            self._update_bar()

    def _learn(self):
        if self.chosen:
            self._controller.learn(self.passage())

    def _copy_key(self):
        """Ctrl+C: the words marked with the mouse, or else the chosen verses."""
        for view in (self.panel.related, self.text):
            if view.hasFocus() and view.textCursor().hasSelection():
                return view.copy()
        label = next((t for t in self.panel.texts if t.hasFocus() and t.hasSelectedText()), None)
        if label is not None:
            return QGuiApplication.clipboard().setText(label.selectedText())
        self._copy()

    def _copy(self):
        if self.chosen:
            self._controller.copy_verse(self.passage())

    def _save_image(self):
        if self.chosen:
            self._controller.save_image(*self.passage())

    def _show(self):
        if self.chosen:
            self._controller.show_passage(*self.passage(fits=self._controller.card.fits))
