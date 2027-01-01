"""The Plan tab: choose a reading plan, see what today's reading is, and tick off what you have read."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QStackedWidget,
    QToolButton, QVBoxLayout, QWidget
)
import plans
from app_style import Bar, CheckBox

WIDTH = 620  # of the column in the middle


def _heading(text, size):
    label = QLabel(text)
    font = QFont("Segoe UI", size)
    font.setWeight(QFont.DemiBold)
    label.setFont(font)
    label.setWordWrap(True)
    return label


def _muted(text=""):
    label = QLabel(text)
    label.setProperty("muted", True)
    label.setWordWrap(True)
    return label


class PlanView(QWidget):
    def __init__(self, controller, window):
        """`window` is the Bible window: it opens chapters, and asks before anything is cleared."""
        super().__init__()
        self._controller, self._window, self._read = controller, window, window.read_chapter
        self._tr = controller.tr
        self._day = None  # the day on show, from 0
        self._choosing = False
        self.boxes = []  # [(chapter, its check box)]
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_choice())
        self.pages.addWidget(self._build_day())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.addWidget(self.pages)

    def _column(self, widget):
        """A column of a comfortable width in the middle, that scrolls if the window is low."""
        widget.setMaximumWidth(WIDTH)
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 8, 0, 8)
        row.addStretch(1)
        row.addWidget(widget, 100)
        row.addStretch(1)
        scroll = QScrollArea()
        scroll.setAccessibleName(self._tr("Plan"))
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        return scroll

    def _button(self, label, slot, main=False):
        button = QPushButton(self._tr(label))
        button.setAutoDefault(False)
        button.setProperty("main", main)
        button.clicked.connect(lambda: slot())
        return button

    # ----- Choosing a plan -----

    def _build_choice(self):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        column.addWidget(_heading(self._tr("Choose a Reading Plan"), 15))
        column.addWidget(_muted(self._tr("Go at your own pace: a day you miss waits for you, and nothing piles up.")))
        self.rows = {}
        for plan, name, count, _ in plans.PLANS:
            row = QFrame()
            row.setProperty("panel", True)
            inside = QGridLayout(row)
            inside.setContentsMargins(16, 12, 12, 12)
            inside.setHorizontalSpacing(12)
            inside.addWidget(_heading(self._tr(name), 11), 0, 0)
            about = _muted()
            inside.addWidget(about, 1, 0)
            button = self._button("Start", lambda p=plan: self._follow(p))
            inside.addWidget(button, 0, 1, 2, 1)
            inside.setColumnStretch(0, 1)
            self.rows[plan] = about, button
            column.addWidget(row)
        column.addStretch(1)
        return self._column(page)

    def _fill_choice(self):
        progress = self._controller.plans
        for plan, _, count, _ in plans.PLANS:
            about, button = self.rows[plan]
            reached = progress.reached(plan)
            text = self._tr("{days} days, about {minutes} minutes a day").format(days=count, minutes=plans.minutes(plan))
            if reached:
                text += "  \u00b7  " + self._tr("Day {n} of {days}").format(n=min(reached + 1, count), days=count)
            about.setText(text)
            started = progress.started(plan)
            button.setText(self._tr("Continue" if started else "Start"))
            button.setProperty("main", plan == progress.active())
            button.style().polish(button)

    def _follow(self, plan):
        self._controller.plans.follow(plan)
        self._choosing, self._day = False, None
        self._controller.plan_changed()

    # ----- A day of the plan -----

    def _build_day(self):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        self.name = _heading("", 15)
        column.addWidget(self.name)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        column.addWidget(self.bar)
        self.day_label = _heading("", 11)
        self.day_label.setWordWrap(False)
        self.back, self.forward = (self._arrow(sign, label, step) for sign, label, step in
                                   (("\u2039", "Previous day", -1), ("\u203a", "Next day", 1)))
        self.today = self._button("Today", self._go_to_today)
        column.addWidget(Bar((self.back, self.day_label, self.forward), (self.today,)))
        panel = QFrame()
        panel.setProperty("panel", True)
        self.list = QGridLayout(panel)
        self.list.setContentsMargins(16, 12, 12, 12)
        self.list.setVerticalSpacing(8)
        self.list.setColumnStretch(0, 1)
        column.addWidget(panel)
        self.status = _muted()
        column.addWidget(self.status)
        self.open = self._button("Read", self._read_next, main=True)
        self.start_over = self._button("Start Over", self._start_over)
        column.addWidget(Bar((self._button("Choose Another Plan", self._choose), self.start_over), (self.open,)))
        column.addStretch(1)
        return self._column(page)

    def _arrow(self, sign, label, step):
        button = QToolButton()
        button.setText(sign)
        button.setFont(QFont("Segoe UI", 15))
        button.setFixedSize(38, 32)
        button.setProperty("arrow", True)
        button.setToolTip(self._tr(label))
        button.setAccessibleName(self._tr(label))
        button.clicked.connect(lambda: self._step(step))
        return button

    def _fill_day(self, plan):
        tr, progress = self._tr, self._controller.plans
        all_days = plans.days(plan)
        today, done = progress.today(plan)
        if self._day is None:
            self._day = today
        chapters = all_days[self._day]
        self.name.setText(tr(plans.NAMES[plan]))
        self.bar.setMaximum(len(all_days))
        self.bar.setValue(progress.reached(plan))
        self.bar.setAccessibleName(tr("Day {n} of {days}").format(n=progress.reached(plan), days=len(all_days)))
        self.day_label.setText(tr("Day {n} of {days}").format(n=self._day + 1, days=len(all_days)))
        self.back.setEnabled(self._day > 0)
        self.forward.setEnabled(self._day < len(all_days) - 1)
        self.today.setVisible(self._day != today)
        if [c for c, _ in self.boxes] != chapters:
            while self.list.count():
                self.list.takeAt(0).widget().deleteLater()
            self.boxes = []
            for row, chapter in enumerate(chapters):
                box = CheckBox()
                box.toggled.connect(lambda on, c=chapter: self._controller.mark_read([c], on))
                self.list.addWidget(box, row, 0)
                self.list.addWidget(self._button("Read Chapter", lambda c=chapter: self._read(c)), row, 1)
                self.boxes.append((chapter, box))
        translation = self._controller.reading_translation()
        for chapter, box in self.boxes:
            box.blockSignals(True)
            box.setText(plans.label(chapter, translation).replace("&", "&&"))
            box.setChecked(progress.is_read(plan, chapter))
            box.blockSignals(False)
        finished = progress.reached(plan) == len(all_days)
        self.status.setText(tr("You have finished this plan.") if finished
                            else tr("Today's reading is done.") if done and self._day == today else "")
        self.status.setVisible(bool(self.status.text()))
        left = [c for c in chapters if not progress.is_read(plan, c)]
        self.open.setVisible(bool(left))
        self.start_over.setEnabled(progress.started(plan))

    def _step(self, step):
        self._day += step
        self.refresh()

    def _go_to_today(self):
        self._day = None
        self.refresh()

    def _read_next(self):
        """Open the first chapter of this day that is not read yet."""
        plan = self._controller.plans.active()
        for chapter in plans.days(plan)[self._day]:
            if not self._controller.plans.is_read(plan, chapter):
                return self._read(chapter)

    def _choose(self):
        self._choosing = True
        self.refresh()

    def _start_over(self):
        if self._window.confirm("Start this plan over? Every chapter you ticked off in it is cleared.", "Start Over"):
            self._controller.plans.start_over(self._controller.plans.active())
            self._day = None
            self._controller.plan_changed()

    # -----

    def show_today(self):
        self._choosing, self._day = False, None
        self.refresh()

    def refresh(self):
        plan = self._controller.plans.active()
        if plan is None or self._choosing or not plans.days(plan):
            self._fill_choice()
            self.pages.setCurrentIndex(0)
        else:
            self._fill_day(plan)
            self.pages.setCurrentIndex(1)
