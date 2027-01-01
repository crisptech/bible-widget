"""The Bible window: read it, find a verse, and your favorites and history, each in a tab."""

import html
import logging
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTabWidget, QLineEdit, QPushButton,
    QTreeWidget, QTreeWidgetItem, QLabel, QHeaderView, QAbstractItemView, QApplication,
    QStyledItemDelegate, QStyle, QStyleOptionViewItem, QMessageBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QAbstractTextDocumentLayout, QColor, QFont, QGuiApplication, QIcon, QKeySequence, QPainter, QPalette, QPixmap,
    QShortcut, QTextDocument, QTextOption
)
import app_style
import plans
import verses
from app_style import Bar, Combo
from learn_view import LearnView
from plan_view import PlanView
from bible_loader import get_available_translations, get_books, get_short_name, REPLACED
from notes import COLORS, find_verse
from reader_view import ReaderView

log = logging.getLogger("bible_widget")

ROLE = Qt.UserRole  # each row carries (ref, text, translation)
KEY_ROLE = Qt.UserRole + 2  # in the Notes tab: what the note is kept under


class MarkedTextDelegate(QStyledItemDelegate):
    """Draws a verse with the words of `query` in bold, in the link colour. They are looked for as a
    row is drawn: a common word has thousands of rows, and only those in view need it."""
    query = None

    def paint(self, painter, option, index):
        if not self.query:
            return super().paint(painter, option, index)
        marked = _marked_html(self.query, index.data(Qt.DisplayRole) or "")
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        widget = opt.widget
        style = widget.style() if widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, widget)
        selected = opt.state & QStyle.State_Selected
        color = opt.palette.color(QPalette.HighlightedText if selected else QPalette.Text)
        mark = opt.palette.color(QPalette.HighlightedText if selected else QPalette.Link)
        rect = style.subElementRect(QStyle.SE_ItemViewItemText, opt, widget)
        doc = QTextDocument()
        doc.setDefaultFont(opt.font)
        doc.setDocumentMargin(0)
        if verses.is_rtl(index.data(Qt.DisplayRole) or ""):
            # Arabic starts at the right: one right-aligned line the width of the cell, so the
            # beginning of the verse is what shows (laid out from the left, only its end did)
            text_option = QTextOption(Qt.AlignRight)
            text_option.setTextDirection(Qt.RightToLeft)
            text_option.setWrapMode(QTextOption.NoWrap)
            doc.setDefaultTextOption(text_option)
            doc.setTextWidth(rect.width())
        marked = marked.replace("<b>", '<b style="color:%s">' % mark.name())
        doc.setHtml('<span style="color:%s">%s</span>' % (color.name(), marked))
        painter.save()
        painter.setClipRect(rect)
        painter.translate(rect.left(), rect.top() + (rect.height() - doc.size().height()) / 2)
        doc.documentLayout().draw(painter, QAbstractTextDocumentLayout.PaintContext())
        painter.restore()


def _marked_html(query, text):
    """The verse as HTML with the words of `query` in bold."""
    out, last = [], 0
    for start, end in verses.match_spans(query, text):
        out.append(html.escape(text[last:start]))
        out.append(f"<b>{html.escape(text[start:end])}</b>")
        last = end
    out.append(html.escape(text[last:]))
    return "".join(out)


class List(QTreeWidget):
    """A list that says what belongs in it while it is empty."""
    empty_text = ""

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.empty_text and not self.topLevelItemCount():
            painter = QPainter(self.viewport())
            painter.setPen(self.palette().color(QPalette.PlaceholderText))
            painter.drawText(self.viewport().rect().adjusted(40, 0, -40, 0), Qt.AlignCenter | Qt.TextWordWrap, self.empty_text)


EMPTY = {
    "favorites": "No favorites yet. Choose a verse in the Read tab and press {button}.",
    "learn": "Nothing to learn yet. Choose a verse in the Read tab and press {button}.",
    "notes": "No notes yet. Choose a verse in the Read tab to highlight it or write about it.",
    "history": "No history yet. The verses the widget shows are listed here.",
    "find": "Type a reference (John 3:16) or words",
}
NOT_FOUND = "Try other words, or another Bible."  # instead, once a search has found nothing


class VersesWindow(QWidget):
    TABS = ("read", "plan", "learn", "find", "favorites", "notes", "history")

    def __init__(self, controller):
        """`controller` is the AppController: it shows passages and owns the favorites/history lists."""
        super().__init__()
        self._controller = controller
        tr = controller.tr
        self._tr = tr
        self._favorite_buttons = []  # (list, button): each says what it does with the selected verse
        self._row_buttons = []  # (list, button): each does something with the selected verse
        self.setWindowTitle(f"Bible Widget - {tr('Bible')}")
        self.setMinimumHeight(460)  # the width follows from what is in it, which differs by language

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 16)
        self.tabs = QTabWidget()
        self.tabs.tabBar().setAccessibleName(tr("Bible"))
        layout.addWidget(self.tabs)
        self.reader = ReaderView(controller)
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._recolor)
        self.tabs.addTab(self.reader, tr("Read"))
        self.plan = PlanView(controller, self)
        self.tabs.addTab(self.plan, tr("Plan"))
        self.learn = LearnView(controller, self)
        self.tabs.addTab(self.learn, tr("Learn"))
        self.tabs.addTab(self._build_find(), tr("Find"))
        self.tabs.addTab(self._build_list("favorites"), tr("Favorites"))
        self.tabs.addTab(self._build_list("notes"), tr("Notes"))
        self.tabs.addTab(self._build_list("history"), tr("History"))
        # Beside the tabs, so it is there while reading too. The Find tab has its own
        self.quick = QLineEdit()
        self.quick.setPlaceholderText(tr("Search"))
        self.quick.setAccessibleName(tr("Search"))
        self.quick.setToolTip(tr("Type a reference (John 3:16) or words"))
        self.quick.setClearButtonEnabled(True)
        self.quick.setFixedWidth(190)
        self.quick.returnPressed.connect(self._quick_search)
        corner = QWidget()  # the tabs ask it how wide it is, and a bare box answers without its fixed width
        QHBoxLayout(corner).addWidget(self.quick)
        corner.layout().setContentsMargins(0, 0, 0, 2)
        self.tabs.setCornerWidget(corner, Qt.TopRightCorner)
        self.tabs.currentChanged.connect(self._on_tab)
        QShortcut(QKeySequence.Find, self, lambda: self.show_tab("find"))  # Ctrl+F
        self.refresh()

    def _on_tab(self, index):
        self.reader.panel.save_note()
        self.quick.setVisible(self.TABS[index] != "find")
        if self.TABS[index] == "read":
            self._open_reader()
        elif self.TABS[index] == "plan":
            self.plan.show_today()
        elif self.TABS[index] == "learn":
            self.learn.show_list()
        self.refresh()

    # ----- Building the tabs -----

    def make_list(self, kind):
        tree = List()
        tree.setAccessibleName(self._tr({"find": "Find", "learn": "Learn", "favorites": "Favorites", "notes": "Notes",
                                         "history": "History"}[kind]))
        tree.empty_text = self._tr(EMPTY[kind]).format(button=self._tr("Learn This Verse" if kind == "learn" else "Add to Favorites")) if kind in EMPTY else ""
        tree.setColumnCount(3)
        tree.setHeaderLabels([self._tr("Reference"), self._tr("Verse"), self._tr("Translation")])
        tree.setRootIsDecorated(False)
        tree.setUniformRowHeights(True)
        tree.setSelectionMode(QAbstractItemView.SingleSelection)
        tree.setTextElideMode(Qt.ElideRight)
        header = tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setStretchLastSection(False)
        # Activated = double-click or Enter on a row
        activated = {"notes": self._read, "learn": self._practise}.get(kind, self._show)
        tree.itemActivated.connect(lambda item, _: activated(item))
        tree.currentItemChanged.connect(lambda *_: self._update_buttons())
        tree.model().modelReset.connect(self._update_buttons)  # emptied, which changes no selection
        tree.marker = MarkedTextDelegate(tree)
        tree.setItemDelegateForColumn(1, tree.marker)
        tree.setContextMenuPolicy(Qt.CustomContextMenu)
        tree.customContextMenuRequested.connect(lambda pos: self._row_menu(tree, kind, pos))
        QShortcut(QKeySequence.Copy, tree, lambda: self._copy(tree.currentItem()), context=Qt.WidgetShortcut)
        remove = {"favorites": self._toggle_favorite, "notes": self._remove_note, "learn": self._stop_learning}.get(kind)
        if remove:
            QShortcut(QKeySequence.Delete, tree, lambda: remove(tree.currentItem()), context=Qt.WidgetShortcut)
        return tree

    def _actions(self, tree, kind):
        """(label, slot) for what can be done with the selected row on this tab."""
        item = tree.currentItem
        if kind == "learn":
            return [("Practice", lambda: self._practise(item())),
                    ("Read Chapter", lambda: self._read(item())),
                    ("Remove", lambda: self._stop_learning(item()))]
        actions = [("Show on Widget", lambda: self._show(item())),
                   ("Read Chapter", lambda: self._read(item()))]
        if kind != "favorites":
            actions.append((self._favorite_label(tree), lambda: self._toggle_favorite(item())))
        actions += [
            ("Learn This Verse", lambda: self._learn(item())),
            ("Copy Verse", lambda: self._copy(item())),
            ("Save as Image", lambda: self._save_image(item())),
        ]
        if kind == "favorites":
            actions.append(("Remove", lambda: self._toggle_favorite(item())))
        elif kind == "notes":
            actions.append(("Remove Note", lambda: self._remove_note(item())))
        return actions

    def _favorite_label(self, tree):
        item = tree.currentItem()
        return self._controller.favorite_label(item.data(0, ROLE) if item is not None else None)

    def _update_buttons(self):
        for tree, button in self._row_buttons:
            button.setEnabled(tree.topLevelItemCount() > 0 and tree.currentItem() is not None)
        for tree, button in self._favorite_buttons:
            button.setText(self._tr(self._favorite_label(tree)))

    def _row_menu(self, tree, kind, pos):
        item = tree.itemAt(pos)
        if item is None:
            return
        tree.setCurrentItem(item)
        menu = app_style.Menu(tree)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        for label, slot in self._actions(tree, kind):
            menu.addAction(self._tr(label).replace("&", "&&")).triggered.connect(slot)
        self._menu = menu  # kept so tests can reach it; replaced on the next right-click
        menu.popup(tree.viewport().mapToGlobal(pos))

    def fill_list(self, tree, rows, query=None):
        """Refill a list, keeping the selected verse selected (so a button never acts on a
        different row after a refresh). `query` marks the searched words in each verse."""
        current = tree.currentItem()
        keep = (current.data(0, ROLE)[0], current.data(0, ROLE)[2]) if current is not None else None
        tree.clear()
        tree.marker.query = query
        selected, items = None, []
        for ref, text, abbr in rows:
            flat = " ".join(text.split())
            item = QTreeWidgetItem([ref, flat, get_short_name(abbr)])
            item.setToolTip(1, text)
            item.setData(0, ROLE, (ref, text, abbr))
            items.append(item)
            if keep == (ref, abbr) and selected is None:
                selected = item
        tree.addTopLevelItems(items)
        if selected is None and rows:
            selected = tree.topLevelItem(0)
        if selected is not None:
            tree.setCurrentItem(selected)

    def _build_find(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.query = QLineEdit()
        self.query.setPlaceholderText(self._tr("Type a reference (John 3:16) or words"))
        self.query.setAccessibleName(self._tr("Search"))
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self.search)
        row.addWidget(self.query, 1)
        self.translation = Combo()
        self.translation.setAccessibleName(self._tr("Translation"))
        for abbr, name, _ in get_available_translations():
            self.translation.addItem(name, abbr)
        current = self._controller.translation or self._controller.shown_translation
        index = self.translation.findData(current)
        if index < 0:  # a translation taken out since: its replacement
            index = self.translation.findData(REPLACED.get(current, current) or "en_kjv")
        if index < 0:
            index = self.translation.findData("en_kjv")
        if index >= 0:
            self.translation.setCurrentIndex(index)
        row.addWidget(self.translation)
        search = QPushButton(self._tr("Search"))
        search.clicked.connect(self.search)
        row.addWidget(search)
        v.addLayout(row)

        self.find_status = QLabel()
        self.find_status.hide()  # until there is something to say
        v.addWidget(self.find_status)
        self.find_tree = self.make_list("find")
        v.addWidget(self.find_tree, 1)
        v.addWidget(self.make_buttons(self.find_tree, "find"))
        return page

    def _build_list(self, kind):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(12)
        tree = self.make_list(kind)
        v.addWidget(tree, 1)
        if kind == "favorites":
            self.favorites_tree = tree
            v.addWidget(self.make_buttons(tree, kind))
        elif kind == "notes":
            self.notes_tree = tree
            tree.setHeaderLabels([self._tr("Reference"), self._tr("Note"), self._tr("Translation")])
            v.addWidget(self.make_buttons(tree, kind))
        else:
            self.history_tree = tree
            # Clear History sits apart on the left, away from the everyday buttons
            v.addWidget(self.make_buttons(tree, kind, left=[("Clear History", self._clear_history)]))
        return page

    def make_buttons(self, tree, kind, left=()):
        buttons = []
        for label, slot in self._actions(tree, kind):
            button = self._button(label, slot)
            buttons.append(button)
            if label == "Add to Favorites":  # nothing is selected yet
                button.setText(self._tr("Remove from Favorites"))
                width = button.sizeHint().width()
                button.setText(self._tr(label))
                button.setMinimumWidth(max(width, button.sizeHint().width()))  # it changes, the row stays put
                self._favorite_buttons.append((tree, button))
            elif label == "Practice":
                button.setProperty("main", True)
        half = (len(buttons) + 1) // 2
        apart = [self._button(label, slot) for label, slot in left]
        self._row_buttons += [(tree, button) for button in buttons + apart]
        self._update_buttons()
        return Bar(apart, [Bar(buttons[:half], buttons[half:], together=True)])

    def _button(self, label, slot):
        b = QPushButton(self._tr(label))
        b.setAutoDefault(False)  # Enter in a list shows the verse; it never presses a button
        b.clicked.connect(slot)
        return b

    # ----- Actions -----

    def show_tab(self, name, passage=None):
        """`passage`: the (reference, text, translation) to open the Read tab at."""
        if name == "read":
            self._open_reader(passage)
        self.tabs.setCurrentIndex(self.TABS.index(name))
        if name == "learn" and passage and self._controller.learning.entry(passage[0], passage[2]):
            self.learn.practise(passage[0], passage[2])
        if name == "find":
            self.query.setFocus()
            self.query.selectAll()

    def _open_reader(self, passage=None):
        """At this passage; without one, where it was left, or at the verse on the widget."""
        reader = self.reader
        if passage is None and reader.book is not None:
            return
        ref, _, abbr = passage or self._controller.current()
        if abbr and reader.open_passage(ref, abbr):
            return
        if reader.book is None:  # no verse on show, or one from a Bible taken out since
            abbr = self.translation.currentData()
            reader.go(abbr, get_books(abbr)[0], None)

    def read_chapter(self, chapter):
        """Open a (book, chapter) of a reading plan, in the Bible being read."""
        abbr = self._controller.reading_translation()
        found = plans.place(chapter, abbr)
        if found is None:  # not in this Bible
            abbr, found = "en_kjv", plans.place(chapter, "en_kjv")
        name, number, verse = found
        self.reader.go(abbr, name, number, *((verse, verse) if verse > plans.TITLE_VERSES else ()))
        self.show_tab("read")

    def _read(self, item):
        if item is not None:
            self.show_tab("read", item.data(0, ROLE))

    def _quick_search(self):
        """The box beside the tabs: a reference opens in the Read tab, words are searched for in Find,
        both in the Bible being read."""
        text = self.quick.text().strip()
        if not text:
            return
        abbr = self.reader.translation or self.translation.currentData()
        found = verses.parse_reference(text, abbr)
        self.quick.clear()
        if found is not None:
            self.reader.go(abbr, *found)
            self.show_tab("read")
            return
        self.translation.setCurrentIndex(self.translation.findData(abbr))
        self.query.setText(text)
        self.show_tab("find")
        self.search()

    def search(self):
        text = self.query.text().strip()
        if not text:
            return
        abbr = self.translation.currentData()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            kind, results, passage = verses.find(text, abbr, fits=self._controller.card.fits)
        except Exception:
            # Measuring passages puts trial text on the widget: put its own passage back
            log.exception("Find failed for %r", text)
            self._controller.card.redisplay()
            kind, results, passage = "words", [], None
        finally:
            QApplication.restoreOverrideCursor()
        self.find_tree.clear()  # a new search starts with nothing selected
        self.fill_list(self.find_tree, [(ref, body, abbr) for ref, body, _ in results],
                   query=text if kind == "words" else None)
        self.find_tree.empty_text = self._tr(NOT_FOUND)
        self.find_status.show()
        if not results:
            self.find_status.setText(self._tr("No verses found"))
        else:
            self.find_status.setText(self._tr("1 verse found") if len(results) == 1
                                     else self._tr("{n} verses found").format(n=len(results)))
        if kind == "reference":
            self._show_in_chapter(results, passage, abbr)

    def _show_in_chapter(self, results, passage, abbr):
        """A reference lists its whole chapter: mark the verses asked for, scroll to them,
        and show exactly that passage on the widget."""
        ref, text, start, end = passage
        self.find_status.setText(f"{ref.rsplit(':', 1)[0]}  ·  {self.find_status.text()}")
        bold = QFont(self.find_tree.font())
        bold.setBold(True)
        first = None
        for i, (_, _, verse) in enumerate(results):
            if start <= verse <= end:
                item = self.find_tree.topLevelItem(i)
                for column in range(3):
                    item.setFont(column, bold)
                first = first or item
        if first is not None:
            self.find_tree.setCurrentItem(first)
            self.find_tree.scrollToItem(first, QAbstractItemView.PositionAtCenter)
        self._controller.show_passage(ref, text, abbr)

    def _show(self, item):
        if item is not None:
            self._controller.show_passage(*item.data(0, ROLE))

    def _learn(self, item):
        if item is not None:
            self._controller.learn(item.data(0, ROLE))

    def _practise(self, item):
        if item is not None:
            self.learn.practise(item.data(0, ROLE)[0], item.data(0, ROLE)[2])

    def _stop_learning(self, item):
        if item is not None and self.confirm(
                "Take this verse off the list? How far you are with it is forgotten.", "Remove"):
            self._controller.stop_learning(item.data(0, ROLE))

    def _toggle_favorite(self, item):
        if item is not None:
            self._controller.toggle_favorite(item.data(0, ROLE), over=self)

    def _save_image(self, item):
        if item is not None:
            self._controller.save_image(*item.data(0, ROLE))

    def _copy(self, item):
        if item is not None:
            self._controller.copy_verse(item.data(0, ROLE))

    def _confirm_clear(self):
        return self.confirm("Remove every verse from History? This can't be undone.", "Clear History")

    def confirm(self, question, button):
        """Ask before something is erased for good; Cancel is the default answer."""
        box = QMessageBox(QMessageBox.Question, self.windowTitle(), self._tr(question), parent=self)
        clear = box.addButton(self._tr(button), QMessageBox.DestructiveRole)
        cancel = box.addButton(self._tr("Cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() is clear

    def ask(self, question, buttons):
        """A question with a button for each answer, the first of them usual. Which was clicked; -1: none."""
        box = QMessageBox(QMessageBox.Question, self.windowTitle(), self._tr(question), parent=self)
        answers = [box.addButton(self._tr(text), QMessageBox.AcceptRole) for text in buttons]
        box.setEscapeButton(box.addButton(self._tr("Cancel"), QMessageBox.RejectRole))
        box.setDefaultButton(answers[0])
        box.exec()
        return answers.index(box.clickedButton()) if box.clickedButton() in answers else -1

    def _clear_history(self):
        if not self._controller.history.entries or not self._confirm_clear():
            return
        self._controller.clear_history()
        self.refresh()

    def _remove_note(self, item):
        """Take a verse's note and highlight away. A note is asked about first: it is your own words."""
        if item is None:
            return
        key = item.data(0, KEY_ROLE)
        if self._controller.notes.get(key)[1] and not self.confirm(
                "Remove this note? This can't be undone.", "Remove Note"):
            return
        self._controller.set_note([key], color="", note="")

    def _fill_notes(self):
        """Each note, or the verse where there is only a highlight, in the Bible open in the Read tab."""
        abbr = self.reader.translation or self._controller.shown_translation or "en_kjv"
        rows, more = [], []
        for entry in self._controller.notes.entries:
            place = find_verse(entry["verse"], abbr)
            if place is None:
                continue  # it belongs to a Bible that is not here
            own, book, chapter, verse = place
            ref, text = verses.get_passage(own, book, chapter, verse, verse)
            rows.append((ref, text, own))
            more.append(entry)
        self.fill_list(self.notes_tree, rows)
        c = app_style.colors()
        for i, entry in enumerate(more):
            item = self.notes_tree.topLevelItem(i)
            item.setData(0, KEY_ROLE, entry["verse"])
            if entry["note"]:
                item.setText(1, " ".join(entry["note"].split()))
                item.setToolTip(1, entry["note"])
            else:
                item.setForeground(1, QColor(c["muted"]))
            dot = QPixmap(14, 14)
            dot.fill(Qt.transparent)
            if entry["color"] in COLORS:
                painter = QPainter(dot)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(QColor(c["field_line"]))
                painter.setBrush(app_style.dot_color(entry["color"]))
                painter.drawEllipse(1, 1, 11, 11)
                painter.end()
            icon = QIcon(dot)
            icon.addPixmap(dot, QIcon.Selected)  # Qt would tint it
            item.setIcon(0, icon)

    def _recolor(self, _=None):
        self.reader.recolor()
        self.learn.restyle()
        self.refresh()

    def closeEvent(self, event):
        self.reader.stop_listening()
        self.reader.panel.save_note()
        super().closeEvent(event)

    def refresh(self):
        entries = lambda store: [(e["ref"], e["text"], e["translation"]) for e in store.entries]
        self.fill_list(self.favorites_tree, entries(self._controller.favorites))
        self.fill_list(self.history_tree, entries(self._controller.history))
        if self.TABS[self.tabs.currentIndex()] == "notes":  # the verses' text has to be looked up
            self._fill_notes()
        elif self.TABS[self.tabs.currentIndex()] == "plan":
            self.plan.refresh()
        elif self.TABS[self.tabs.currentIndex()] == "learn":
            self.learn.refresh()
        self._update_buttons()
        self.reader.refresh()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)
