"""Crash logging, with the real app in a child process (crash_driver.py: offscreen, its files in a
temp folder, a user name of its own, so a widget you run is never involved): however a run ends,
widget.log says how, and the next start reports a run that never quit, with the crash."""
import os
import re
import sys
import time
import shutil
import signal
import tempfile
import threading
import subprocess
from support import Results, ROOT, TMP

R = Results()
DRIVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "crash_driver.py")
FOLDER = tempfile.mkdtemp(prefix="bw-crash-")
ENV = dict(os.environ, USERNAME=f"bw-crash-test-{os.getpid()}", BIBLE_WIDGET_TEST_APP=ROOT)
LOG = os.path.join(FOLDER, "widget.log")
PID = os.path.join(FOLDER, "widget.pid")
STARTED = os.path.join(FOLDER, "started.txt")


def start(action, **popen):
    if os.path.exists(STARTED):
        os.remove(STARTED)
    p = subprocess.Popen([sys.executable, "-B", DRIVER, FOLDER, action], env=ENV, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **popen)
    end = time.monotonic() + 30
    while time.monotonic() < end and not os.path.exists(STARTED) and p.poll() is None:
        time.sleep(0.1)
    return p


def finish(p, timeout=90):  # a crashed app stays until Windows has written its report: slow on a busy PC
    try:
        return p.wait(timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        return "hung"


def log_since(mark):
    text = open(LOG, encoding="utf-8", errors="replace").read() if os.path.exists(LOG) else ""
    return text[mark:]


def log_size():
    return len(open(LOG, encoding="utf-8", errors="replace").read()) if os.path.exists(LOG) else 0


def report_after(action):
    """Start again (and quit): what the new start writes about the run before it."""
    mark = log_size()
    finish(start("quit"))
    return log_since(mark)


# Windows' crash and hang records, as wevtutil prints them: matched by process number
import crash_log
SAMPLE = ("<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><EventID>1000</EventID>"
          "<TimeCreated SystemTime='2026-11-10T20:47:51.58Z'/></System><EventData><Data Name='AppName'>python.exe</Data>"
          "<Data Name='ModuleName'>Qt6Core.dll</Data><Data Name='ExceptionCode'>c0000409</Data>"
          "<Data Name='FaultingOffset'>1be08</Data><Data Name='ProcessId'>0x1c4c0</Data><Data Name='Empty'/>"
          "</EventData></Event><Event xmlns='x'><System><EventID>1002</EventID><TimeCreated SystemTime='2026-11-11T09:08:50Z'/>"
          "</System><EventData><Data Name='AppName'>A &amp; B.exe</Data><Data Name='ProcessId'>0x10</Data></EventData></Event>")
crash = crash_log.windows_reports(0x1c4c0, runner=lambda command: SAMPLE)
hang = crash_log.windows_reports(16, runner=lambda command: SAMPLE)
R.check("a Windows crash record is read: module, code, time", [(r["kind"], r["module"], r["code"], r["time"]) for r in crash]
        == [("crash", "Qt6Core.dll", "c0000409", "2026-11-10T20:47:51.58Z")], crash)
R.check("...a hang record too, and only the asked-for process's", [(r["kind"], r["app"]) for r in hang] == [("hang", "A & B.exe")], hang)
R.check("...and nothing for another process", crash_log.windows_reports(99, runner=lambda command: SAMPLE) == [])

# Windows ends the app just while the regular "still running" note is being written: what ended it
# must be what widget.pid says, not that note
race_dir = os.path.join(TMP, "race")
os.makedirs(race_dir, exist_ok=True)
real_state, real_write = dict(crash_log._state), crash_log.write_text


def slow_write(path, text, *a, **k):
    if "alive=" in text:
        time.sleep(0.4)
    real_write(path, text, *a, **k)


crash_log._state.update(app_dir=race_dir, ended=False, started=crash_log._now(), last_summary=time.monotonic(), marked=None)
crash_log.write_text = slow_write
try:
    beat = threading.Thread(target=crash_log.heartbeat)
    beat.start()
    time.sleep(0.1)
    crash_log.mark_ended("Windows is shutting down")
    beat.join()
    crash_log.heartbeat()  # one more before the process is gone
    noted = open(os.path.join(race_dir, "widget.pid"), encoding="utf-8").read()
finally:
    crash_log.write_text = real_write
    crash_log._state.clear()
    crash_log._state.update(real_state)
R.check("an ending is not overwritten by a 'still running' note written at the same moment",
        "ended=Windows is shutting down" in noted, noted)

# A PC that restarted while the widget ran: five real cases (widget.pid as it was left, and when
# Windows started again), none of them a crash. The third also held an error Windows had handled.
import datetime
import logging
HANDLED = ("Windows fatal exception: code 0x8001010d\n\nCurrent thread 0x00004434 (most recent call first):\n"
           '  File "widget_window.py", line 1623 in run_widget\n  File "widget_window.py", line 1629 in <module>')
REAL_CRASH = "Windows fatal exception: access violation\n\nCurrent thread 0x00001234 (most recent call first):\n  <no Python frame>"
CASES = [(3568, "2026-11-18T20:10:25", "2026-11-19T08:30:25", "2026-11-19T08:39:15", ""),
         (24168, "2026-11-20T08:43:47", "2026-11-23T15:53:51", "2026-11-23T15:58:00", ""),
         (20752, "2026-11-23T16:00:49", "2026-11-27T08:40:54", "2026-11-27T09:10:41", HANDLED),
         (6764, "2026-11-27T09:12:54", "2026-12-06T07:43:05", "2026-12-06T14:36:12", ""),
         (20580, "2026-12-06T14:42:23", "2026-12-18T11:52:41", "2026-12-18T11:59:46", "")]
POWER_LOSS = ("<Event xmlns='x'><System><Provider Name='Microsoft-Windows-Kernel-Power'/><EventID>41</EventID>"
              "<TimeCreated SystemTime='2026-12-18T16:59:49.74Z'/></System><EventData><Data Name='BugcheckCode'>{}</Data>"
              "</EventData></Event>")


class Lines(logging.Handler):
    def emit(self, record):
        self.lines.append((record.levelname, record.getMessage()))


def previous_run(pid, started, alive, boot, crash_text="", system="", application="", ended=""):
    """What a start logs about the run before it: (its report, the log lines)."""
    lines = Lines()
    lines.lines = []
    real_boot, real_run = crash_log._boot_time, crash_log._run
    crash_log._boot_time = lambda: datetime.datetime.fromisoformat(boot)
    crash_log._run = lambda command: system if command[2] == "System" else application
    crash_log.log.addHandler(lines)
    crash_log.log.setLevel(logging.INFO)
    try:
        text = f"{pid}\nstarted={started}\nalive={alive}\nresources=60 MB memory\n{ended}"
        report = crash_log._report_previous(text, crash_log._without_handled(crash_text))
        for t in threading.enumerate():
            if t.name == "windows-report":
                t.join(10)
    finally:
        crash_log._boot_time, crash_log._run = real_boot, real_run
        crash_log.log.removeHandler(lines)
    return report, lines.lines


for case in CASES:
    report, lines = previous_run(*case, system=POWER_LOSS.format(0))
    text = "\n".join(m for _, m in lines)
    R.check(f"PC restarted under it ({case[3]}): said so, not called a crash", report is None
            and "ended because the PC was restarted" in text and "ended without quitting" not in text
            and "without being shut down: a power cut" in text and all(level == "INFO" for level, _ in lines), lines)
report, lines = previous_run(*CASES[0], system=POWER_LOSS.format(209))
R.check("...a blue screen is named with its stop code", any("a blue screen, stop code 0xd1" in m for _, m in lines), lines)
report, lines = previous_run(*CASES[0])
R.check("...and an ordinary restart is called one", any("as a normal one" in m for _, m in lines), lines)
report, lines = previous_run(*CASES[0][:4], REAL_CRASH)
R.check("a real crash before the PC restarted is still reported", report and "access violation" in report, lines)
report, lines = previous_run(0x1c4c0, "2026-11-10T01:00:00", "2026-11-10T09:00:00", "2026-11-12T09:00:00", application=SAMPLE)
R.check("...also when only Windows recorded it", any("Windows crash report for pid 115904" in m for _, m in lines), lines)
report, lines = previous_run(5, "2026-11-19T08:41:13", "2026-11-20T08:30:00", "2026-11-19T08:39:15", HANDLED + "\n" + REAL_CRASH)
R.check("no restart since: reported, with the crash and without the error Windows handled",
        report and "access violation" in report and "0x8001010d" not in report, report)
report, lines = previous_run(5, "2026-11-19T08:41:13", "", "2026-11-20T08:35:00", HANDLED,
                             ended="ended_at=2026-11-20T08:34:40\nended=Windows is shutting down or signing out\n")
R.check("a shutdown with the error Windows handled is not a warning", report is None and lines
        and all(level == "INFO" for level, _ in lines), lines)


def after_a_normal_stop(crash_text):
    """What a start logs when the last run quit normally (no widget.pid) and crash.log holds this."""
    d = tempfile.mkdtemp(dir=TMP)
    with open(os.path.join(d, "crash.log"), "w", encoding="utf-8") as f:
        f.write(crash_text)
    lines = Lines()
    lines.lines = []
    state = dict(crash_log._state)
    crash_log.log.addHandler(lines)
    crash_log.log.setLevel(logging.INFO)
    try:
        with open(os.path.join(d, "crash.log"), "ab") as f:
            crash_log._state.update(app_dir=d, crash_file=f, ended=False, marked=None)
            crash_log.start_run()
        # Depends on the program that started the tests, not on crash.log
        said = [line for line in lines.lines if not line[1].startswith("Windows crash reports are off")]
        return said, os.path.getsize(os.path.join(d, "crash.log"))
    finally:
        crash_log._state.clear()
        crash_log._state.update(state)
        crash_log.log.removeHandler(lines)


# A real case (2026-12-24): the widget ran on after it, and was then stopped
lines, left = after_a_normal_stop(HANDLED)
R.check("a normal stop with the error Windows handled is not a warning", all(level == "INFO" for level, _ in lines)
        and any("handled it itself" in m and "0x8001010d" in m for _, m in lines) and left == 0, lines)
lines, left = after_a_normal_stop(HANDLED + "\n" + REAL_CRASH)
R.check("...but a real error next to it still is", [m for level, m in lines if level == "WARNING" and "access violation" in m
        and "0x8001010d" not in m] and left == 0, lines)
lines, left = after_a_normal_stop("")
R.check("...and with nothing in crash.log, nothing is said of it", not any("crash.log" in m for _, m in lines), lines)
# Windows can write its report a moment after the crash, on a slow PC after the widget is running again
def late_report(alive_ago_s, empty_looks):
    """The log lines, and the number of look-ups, when Windows' report shows up after `empty_looks`."""
    now = datetime.datetime.now()
    looks, waits, real_sleep = [], [], time.sleep
    sample = SAMPLE.replace("2026-11-10T20:47:51.58Z", datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.00Z"))

    def run(command):
        looks.append(command)
        return sample if len(looks) > empty_looks else ""
    lines = Lines()
    lines.lines = []
    real_run, crash_log._run = crash_log._run, run
    real_boot, crash_log._boot_time = crash_log._boot_time, lambda: now - datetime.timedelta(days=1)
    crash_log.time.sleep = lambda s: waits.append(s)
    crash_log.log.addHandler(lines)
    crash_log.log.setLevel(logging.INFO)
    try:
        seen = (now - datetime.timedelta(seconds=alive_ago_s)).isoformat(timespec="seconds")
        started = (now - datetime.timedelta(seconds=alive_ago_s + 60)).isoformat(timespec="seconds")
        crash_log._report_previous(f"{0x1c4c0}\nstarted={started}\nalive={seen}\nresources=60 MB memory\n", "")
        for t in threading.enumerate():
            if t.name == "windows-report":
                t.join(10)
    finally:
        crash_log.time.sleep = real_sleep
        crash_log._run, crash_log._boot_time = real_run, real_boot
        crash_log.log.removeHandler(lines)
    return "\n".join(m for _, m in lines.lines), len(looks), sum(waits)


text, looks, waited = late_report(30, 2)
R.check("a Windows crash report written late is still found", "Windows crash report for pid 115904" in text
        and "made no crash" not in text, (looks, text))
text, looks, waited = late_report(30, 99)
R.check("...and with none after a few looks, it says so once", text.count("made no crash or hang report") == 1
        and 1 < looks <= 6 and waited <= 15, (looks, waited, text))
text, looks, waited = late_report(3600, 99)
R.check("...without waiting when the last run ended long ago", "made no crash or hang report" in text
        and looks == 1 and waited == 0, (looks, waited, text))

boot = crash_log._boot_time()
R.check("the PC's start time is read, and lies in the past", boot is not None and boot < datetime.datetime.now(), boot)

try:
    # 1. A normal Exit: logged, widget.pid removed, and the next start reports nothing
    mark = log_size()
    p = start("quit")
    code = finish(p)
    text = log_since(mark)
    R.check("Exit: the app ends normally", code == 0, code)
    R.check("...widget.log says why it stopped", "Stopping: Exit was chosen" in text, text[-300:])
    R.check("...and how it was started, with versions", re.search(r"Running on Python \d+\.\d+.*PySide6", text), text[-400:])
    R.check("...naming the program that started it", "started by py" in text, text[-300:])
    R.check("...and widget.pid is removed", not os.path.exists(PID))
    text = report_after("quit")
    R.check("after a normal Exit, the next start reports nothing", "ended without quitting" not in text, text[-300:])

    # 2. Ended from outside (as Task Manager or a crash with no report would): widget.pid kept it alive
    p = start("run")
    time.sleep(1.5)
    heartbeat = open(PID, encoding="utf-8").read() if os.path.exists(PID) else ""
    R.check("while running, widget.pid says when it was last seen and its memory",
            re.search(r"^\d+\nstarted=.+\nalive=.+\nresources=\d+ MB memory", heartbeat), heartbeat)
    stop_widget_style = heartbeat.splitlines()[0].isdigit() if heartbeat else False
    R.check("...with the process number alone on the first line (stop_widget.bat reads that)", stop_widget_style)
    p.kill()
    p.wait()
    text = report_after("run")
    R.check("killed: the next start reports the run that never quit", f"The last run (pid {p.pid}) ended without quitting" in text,
            text[-500:])
    R.check("...with when it was last seen running and its memory",
            re.search(r"last seen running \d{4}-\d\d-\d\dT[\d:]+ \(\d+ MB memory", text), text[-500:])
    R.check("...and that Windows made no crash report for it", f"no crash or hang report for pid {p.pid}" in text, text[-400:])

    # 3. An error in another thread is logged with its traceback, and the app keeps going
    mark = log_size()
    code = finish(start("thread-error"))
    text = log_since(mark)
    R.check("an error in another thread is logged", "Unhandled exception in thread test-thread" in text
            and "ZeroDivisionError: a test error in another thread" in text, text[-500:])
    R.check("...and the app carries on to a normal Exit", code == 0 and "Stopping: Exit was chosen" in text, code)

    # 4. A fatal error in native code: the Python stack of every thread, and Windows' crash report
    p = start("segfault")
    code = finish(p)
    R.check("an access violation ends the app", code not in (0, "hung"), code)
    text = report_after("segfault")
    R.check("...the next start reports it with the stack it happened in",
            "Windows fatal exception: access violation" in text and "crash_driver.py" in text, text[-800:])
    R.check("...and Windows' own crash report, found by its process number",
            re.search(rf"Windows crash report for pid {p.pid} .* exception code 0xc0000005", text), text[-500:])
    crash_file = os.path.join(FOLDER, "crash.log")
    R.check("...and crash.log is emptied once reported", os.path.exists(crash_file) and os.path.getsize(crash_file) == 0)

    # 5. Qt's fatal error (what a crash inside Qt looks like): its message, and Windows' report
    p = start("qt-fatal")
    code = finish(p)
    text = report_after("qt-fatal")
    R.check("Qt's fatal error ends the app", code not in (0, "hung"), code)
    whole = log_since(0)
    R.check("...its message is in widget.log", "Qt: a test fatal error" in whole and "CRITICAL Qt:" in whole,
            whole[-400:])
    R.check("...and the next start reports the run that never quit, with Windows' report",
            f"The last run (pid {p.pid}) ended without quitting" in text
            and re.search(rf"Windows crash report for pid {p.pid} .* exception code 0x", text), text[-600:])

    # 6. Ctrl+Break in its console ends it: logged as it happens, and not reported as a crash
    p = start("run", creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    time.sleep(1)
    os.kill(p.pid, signal.CTRL_BREAK_EVENT)
    code = finish(p)
    text = report_after("run")
    whole = log_since(0)
    R.check("Ctrl+Break in its console is logged as it ends the app",
            "Ending: Ctrl+Break was pressed in its console" in whole, whole[-300:])
    R.check("...and the next start says so instead of reporting a crash",
            f"The last run (pid {p.pid}) was ended at" in text and "ended without quitting" not in text, text[-400:])

    # 7. A widget.pid from a version before this one (only a number) is still reported
    with open(PID, "w") as f:
        f.write("4000000")
    text = report_after("run")
    R.check("an old widget.pid (a number alone) is reported as a run that never quit",
            "The last run (pid 4000000) ended without quitting" in text and "did not record when" in text, text[-400:])

    # 8. Started by a program that turned Windows' crash reports off: said at the start
    env = dict(ENV, BW_TEST_ERROR_MODE="3")
    mark = log_size()
    p = subprocess.Popen([sys.executable, "-B", DRIVER, FOLDER, "quit"], env=env, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    finish(p)
    text = log_since(mark)
    R.check("crash reports turned off by the program that started it are noted",
            "Windows crash reports are off for this run" in text, text[-400:])
    text = report_after("quit")
    R.check("...and not with them on", "crash reports are off" not in text, text[-300:])
finally:
    shutil.rmtree(FOLDER, ignore_errors=True)

R.finish()
