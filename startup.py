"""Run on Startup: a small launcher in Windows' Startup folder that starts this copy at sign-in."""

import os
import re
import sys
import logging
from paths import APP_DIR, FROZEN

log = logging.getLogger("bible_widget")


def folder():
    appdata = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def file_path():
    return os.path.join(folder(), "BibleWidget.vbs")


def _read():
    p = file_path()
    if not os.path.isfile(p):
        return None
    try:
        with open(p, "rb") as f:
            raw = f.read()
    except OSError:
        return None
    if raw.startswith(b"\xff\xfe"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("mbcs" if sys.platform == "win32" else "latin-1", errors="replace")


def current_mode():
    """How Run on Startup starts this copy, or None. A launcher that starts another copy
    (such as an older version in another folder) does not count as on."""
    content = _read()
    if content is None or _starts_other_copy(content):
        return None
    return _launcher_mode(content)


def _starts_other_copy(content):
    target = _target(content)
    return bool(target) and os.path.normcase(os.path.dirname(target)) != os.path.normcase(APP_DIR)


def _launcher_mode(content):
    """The mode a launcher's text was written for."""
    if FROZEN:
        return "silent"
    if "mode=console" in content:
        return "console"
    if "mode=silent" in content or "pythonw" in content or "pyw" in content:
        return "silent"
    return "console"


def content_for(mode):
    script = os.path.join(APP_DIR, "widget_window.py")
    if FROZEN:
        mode = "silent"
        cmd = f'""{sys.executable}""'
        show = 1
    elif mode == "silent":
        pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        exe = f'""{pythonw}""' if os.path.isfile(pythonw) else "pyw -3"
        cmd = f'{exe} ""{script}""'
        show = 0
    else:
        cmd = f'py -3 ""{script}"" --verbose'
        show = 1
    return (
        f"' Bible Widget startup launcher (mode={mode})\r\n"
        f'Set sh = CreateObject("Wscript.Shell")\r\n'
        f'sh.CurrentDirectory = "{APP_DIR}"\r\n'
        f'sh.Run "{cmd}", {show}, False\r\n'
    )


def set_mode(mode):
    p = file_path()
    try:
        if mode is None:
            content = _read()
            if content is not None and _starts_other_copy(content) \
                    and os.path.exists(_target(content)):
                log.info("Run on Startup: the launcher starts another copy; leaving it")
            elif os.path.exists(p):
                os.remove(p)
        else:
            os.makedirs(folder(), exist_ok=True)
            # UTF-16 with BOM so Windows Script Host reads non-ASCII paths correctly
            with open(p, "w", encoding="utf-16", newline="") as f:
                f.write(content_for(mode))
    except OSError:
        log.exception("Could not update the startup launcher")


def _target(content):
    """The widget_window.py or BibleWidget.exe a launcher starts, or None."""
    found = re.findall(r'""([^"]*?(?:widget_window\.py|BibleWidget\.exe))""', content, re.IGNORECASE)
    return found[-1] if found else None


def repair():
    """Rewrite the startup launcher only if it no longer matches this install. A launcher
    that starts another copy that still exists (say, the exe next to a source copy) is left
    alone, so two copies never fight over it."""
    content = _read()
    if content is None:
        return
    target = _target(content)
    if _starts_other_copy(content) and os.path.exists(target):
        log.info("Startup launcher starts another copy (%s); leaving it", target)
        return
    mode = _launcher_mode(content)  # the copy it started is gone: start this one the same way
    if content != content_for(mode):
        log.info("Repairing startup launcher (mode=%s)", mode)
        set_mode(mode)
