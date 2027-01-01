"""End-to-end updater test: real builds, the real self-installing exe and a local stand-in for GitHub.

    python tests/e2e/update_e2e.py                    build, then every scenario (about 4 minutes)
    python tests/e2e/update_e2e.py 1 9                only these scenarios
    python tests/e2e/update_e2e.py --no-build         reuse the last builds
    python tests/e2e/update_e2e.py --from OLD.zip     also update from an older release's zip

Three versions are built: this one, a good next one, and a next one that never starts (as a bad
release would). Each scenario runs in a process of its own, a few at a time, with its own temp
folder, APPDATA and user name. The app allows one copy per user name, so a widget you run is
never involved, and your settings and Startup folder are never touched. Everything is kept in
build/e2e. Needs requirements-dev.txt. Scenario 15 runs the real installer under another name and app id
("Bible Widget Test"), and needs Inno Setup; without it, it is skipped."""
import os, sys, json, time, shutil, ctypes, hashlib, zipfile, socket, subprocess, threading, tempfile
import argparse, functools, http.server
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.path.join(ROOT, "build", "e2e")
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True
from version import VERSION as OLD, version_tuple  # noqa: E402

SETUP = os.path.join(WORK, "setup.exe")

_v = version_tuple(OLD)[:3]
NEW = f"{_v[0]}.{_v[1]}.{_v[2] + 1}"
NEW_FILE = f"NEW_IN_{NEW}.txt"  # a file only the next version ships
TEST_ID = "{0E2E0E2E-0000-4000-8000-0E2E0E2E0E2E}"  # so the test installer never meets a real install
TEST_NAME = "Bible Widget Test"
SCENARIOS = [str(n) for n in range(1, 13)] + ["14", "15"]

options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
options.add_argument("scenarios", nargs="*", help="scenario numbers (all of them if none)")
options.add_argument("--no-build", action="store_true", help="reuse the builds of the last run")
options.add_argument("--from", dest="older", metavar="ZIP", help="an older release's zip to update from (scenario 13)")
options.add_argument("--jobs", type=int, default=4, help="scenarios at a time (default 4)")
options.add_argument("--scenario", help=argparse.SUPPRESS)  # one scenario, in this process
args = options.parse_args()


def zip_of(kind):
    return os.path.join(WORK, f"BibleWidget-{kind}.zip")


# ----- Building the versions -----
def build(kind):
    """Copy the sources to a folder of their own and build them there: 'old' is this version,
    'good' the next one, 'broken' a next one whose app exits at once on a normal start."""
    t0 = time.time()
    d = os.path.join(WORK, "src-" + kind)
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(ROOT, d, ignore=lambda folder, names: [
        n for n in names if n in ("build", "dist", "tests", "promo", "__pycache__", "dev") or n.startswith(".")
        or (os.path.samefile(folder, ROOT) and n.endswith((".txt", ".log", ".pid", ".json"))
            and n not in ("requirements.txt", "requirements-dev.txt"))])
    version = OLD
    if kind != "old":
        version = NEW
        p = os.path.join(d, "version.py")
        s = open(p, encoding="utf-8").read()
        assert f'VERSION = "{OLD}"' in s
        open(p, "w", encoding="utf-8").write(s.replace(f'VERSION = "{OLD}"', f'VERSION = "{NEW}"'))
    for name, find, put in (("installed.py", APP_ID, TEST_ID),
                            ("installer.iss", '#define AppName "Bible Widget"', f'#define AppName "{TEST_NAME}"')):
        p = os.path.join(d, name)
        s = open(p, encoding="utf-8").read()
        assert s.count(find) == 1
        open(p, "w", encoding="utf-8").write(s.replace(find, put))
    if kind == "broken":
        p = os.path.join(d, "widget_window.py")
        s = open(p, encoding="utf-8").read()
        anchor = "        from selftest import run\n        sys.exit(run())\n"
        assert s.count(anchor) == 1
        open(p, "w", encoding="utf-8").write(
            s.replace(anchor, anchor + "    raise SystemExit(3)  # test build: the app never starts\n"))
    if kind != "old":
        p = os.path.join(d, "build.py")
        s = open(p, encoding="utf-8").read()
        anchor = "    add_data(app_dir)\n"
        assert s.count(anchor) == 1
        with open(p, "w", encoding="utf-8") as f:
            f.write(s.replace(anchor, anchor + f"    open(os.path.join(app_dir, '{NEW_FILE}'), 'w').write('added by {NEW}')\n"))
    r = subprocess.run([sys.executable, "-B", "build.py"] + ([] if kind == "old" else ["--no-installer"]), cwd=d, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"building {kind} failed\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}")
    built = os.path.join(d, "dist", f"BibleWidget-{version}-win64.zip")
    shutil.move(built, zip_of(kind))
    if kind == "old" and find_inno_setup():
        shutil.move(os.path.join(d, "dist", f"BibleWidget-{version}-setup.exe"), SETUP)
    shutil.rmtree(d, ignore_errors=True)
    print(f"built {kind} ({version}) in {time.time() - t0:.0f} s", flush=True)


def run_all():
    os.makedirs(WORK, exist_ok=True)
    t0 = time.time()
    if not args.no_build:
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(build, ("old", "good", "broken")))
        no_installer_zip()
    names = args.scenarios or SCENARIOS + (["13"] if args.older else [])
    if "15" in names and not os.path.exists(SETUP):
        names = [n for n in names if n != "15"]
        print("SKIPPED 15 (the installer): Inno Setup was not found", flush=True)
    shutil.rmtree(os.path.join(WORK, "runs"), ignore_errors=True)

    def one(n):
        command = [sys.executable, "-B", os.path.abspath(__file__), "--scenario", n]
        if args.older:
            command += ["--from", os.path.abspath(args.older)]
        r = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        line = next((x for x in r.stdout.splitlines() if x.startswith(("PASS ", "FAIL "))), None)
        if line is None:
            line = f"FAIL {n} did not finish\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}"
        print(line, flush=True)
        return line.startswith("PASS ")
    with ThreadPoolExecutor(args.jobs) as pool:
        passed = list(pool.map(one, names))
    print(f"\nTotal: {sum(passed)} of {len(passed)} scenarios passed in {time.time() - t0:.0f} s")
    return 0 if all(passed) else 1


def no_installer_zip():
    """The next version, but its BibleWidget.exe is not a Bible Widget at all (a renamed rundll32),
    so its installer can never report in."""
    with zipfile.ZipFile(zip_of("good")) as src, \
            zipfile.ZipFile(zip_of("noinstaller"), "w", zipfile.ZIP_DEFLATED, compresslevel=1) as dst:
        for item in src.infolist():
            if item.filename.endswith("BibleWidget/BibleWidget.exe"):
                dst.write(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "rundll32.exe"), item.filename)
            else:
                dst.writestr(item, src.read(item.filename), compresslevel=1)


if args.scenario is None:
    # Only here: these load the updater, which a scenario must first point at its own server
    from installed import APP_ID
    from build import find_inno_setup
    sys.exit(run_all())

# ----- From here on: one scenario, in a process of its own -----
HERE = os.path.join(WORK, "runs", args.scenario)
SRV, RUNS, APPDATA = (os.path.join(HERE, n) for n in ("srv", "app", "appdata"))
TEMP = os.path.join(HERE, "temp")
for folder in (SRV, RUNS, APPDATA, TEMP):
    os.makedirs(folder, exist_ok=True)
REAL_USER = os.environ["USERNAME"]
# Inherited by every exe, installer and relaunch
REAL_LOCAL = os.environ["LOCALAPPDATA"]  # where an uninstaller looks: it does not go by the environment
os.environ.update(APPDATA=APPDATA, LOCALAPPDATA=APPDATA, TEMP=TEMP, TMP=TEMP,
                  USERNAME=f"bw-e2e-{args.scenario}-{os.getpid()}")
tempfile.tempdir = None


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ----- Fake GitHub -----
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


PORT = free_port()
BASE = f"http://127.0.0.1:{PORT}"


def publish(name, zip_src, sha_text=None):
    d = os.path.join(SRV, name)
    os.makedirs(d, exist_ok=True)
    zname = f"BibleWidget-{NEW}-win64.zip"
    shutil.copy2(zip_src, os.path.join(d, zname))
    with open(os.path.join(d, zname + ".sha256"), "w", encoding="utf-8-sig") as f:  # with a BOM on purpose
        f.write((sha_text or sha(zip_src)) + " *" + zname + "\r\n")
    release = {"tag_name": f"v{NEW}", "body": "## Test release\n- Something better", "html_url": f"{BASE}/page",
               "assets": [{"name": zname, "browser_download_url": f"{BASE}/{name}/{zname}"},
                          {"name": zname + ".sha256", "browser_download_url": f"{BASE}/{name}/{zname}.sha256"}]}
    with open(os.path.join(d, "latest.json"), "w") as f:
        json.dump(release, f)
    return f"{BASE}/{name}/latest.json"


URL_GOOD = publish("good", zip_of("good"))
URL_BADHASH = publish("badhash", zip_of("good"), sha_text="0" * 64) if args.scenario == "2" else ""
URL_BROKEN = publish("broken", zip_of("broken")) if args.scenario == "3" else ""
URL_NOINST = publish("noinstaller", zip_of("noinstaller")) if args.scenario == "4" else ""
http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT),
                                         functools.partial(http.server.SimpleHTTPRequestHandler, directory=SRV))
threading.Thread(target=server.serve_forever, daemon=True).start()

os.environ["BIBLE_WIDGET_UPDATE_URL"] = URL_GOOD
os.environ["BIBLE_WIDGET_UPDATE_TEST"] = "1"
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
app = QApplication(sys.argv[:1])
app.setQuitOnLastWindowClosed(False)
import updater  # noqa: E402
from settings import Settings  # noqa: E402

results = []
CHECKERS = []


def record(name, ok, **info):
    results.append({"scenario": name, "ok": bool(ok), **info})
    with open(os.path.join(HERE, "result.json"), "w", encoding="utf-8") as f:
        json.dump(results[-1], f, indent=1)
    print(("PASS " if ok else "FAIL ") + name, json.dumps(info), flush=True)


def run_loop(loop, ms):
    timer = QTimer(); timer.setSingleShot(True); timer.timeout.connect(loop.quit); timer.start(ms)
    loop.exec(); timer.stop()


def run_check(url, manual, settings=None):
    updater.API_URL = url
    checker = updater.UpdateChecker(settings or Settings(os.path.join(HERE, "settings.json")))
    CHECKERS.append(checker)
    out, loop = [], QEventLoop()
    checker.found.connect(lambda r: (out.append(("found", r)), loop.quit()))
    checker.up_to_date.connect(lambda: (out.append(("up_to_date", None)), loop.quit()))
    checker.failed.connect(lambda e: (out.append(("failed", e)), loop.quit()))
    checker.check(manual=manual)
    run_loop(loop, 20000)
    return checker, out[0] if out else ("timeout", None)


def run_download(checker, release):
    out, loop = [], QEventLoop()
    checker.downloaded.connect(lambda p: (out.append(("ok", p)), loop.quit()))
    checker.download_failed.connect(lambda e: (out.append(("failed", e)), loop.quit()))
    folder = tempfile.mkdtemp(prefix="BibleWidget-download-")  # where the app downloads to
    t0 = time.perf_counter()
    checker.download(release, folder)
    run_loop(loop, 60000)
    return (out[0] if out else ("timeout", None)), time.perf_counter() - t0, folder


USER_FILES = {"corner.txt": "br\nX\non", "colors.txt": "text=#ffffdc00\n", "translation.txt": "en_kjv",
              "updates.txt": "auto=off\nskip=\n",
              "favorites.json": '[{"ref": "John 3:16", "text": "For God", "translation": "en_kjv", "at": "x"}]',
              "notes.json": '[{"verse": "43.3.16", "color": "blue", "note": "By heart"}]',
              "plan.json": '[{"plan": "gospels", "read": ["40.1"], "active": true, "finished": "", "at": "2027-01-01T08:00:00"}]',
              "learn.json": '[{"ref": "John 3:16", "text": "For God", "translation": "en_kjv", "step": 2, '
                            '"due": "2027-01-01", "shown": "", "at": "2027-01-01T08:00:00"}]',
              "my_picture.jpg": "the picture you chose",
              os.path.join("recordings", "hays", "BSB_19_Psa_117_H.mp3"): "a chapter you listened to",
              "history.json": "[]", os.path.join("bibles", "my_added_bible.json"): '{"Genesis": {"1": {"1": "x"}}}'}


INSTALLED_DATA = os.path.join(APPDATA, "Bible Widget")  # where an installed copy keeps your files


def data_of(app_dir):
    return INSTALLED_DATA if os.path.exists(os.path.join(app_dir, "installed.txt")) else app_dir


def fresh_install(name, zip_path, installed=False):
    d = os.path.join(RUNS, name)
    if installed == "setup":
        app_dir = os.path.join(d, "Programs", TEST_NAME)
        r = subprocess.run([SETUP, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/DIR={app_dir}"], timeout=180)
        assert r.returncode == 0 and data_of(app_dir) == INSTALLED_DATA, f"setup ended with {r.returncode}"
    else:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(d)
        app_dir = os.path.join(d, "BibleWidget")
        if installed:
            open(os.path.join(app_dir, "installed.txt"), "w").close()
    data_dir = data_of(app_dir)
    os.makedirs(os.path.join(data_dir, "bibles"), exist_ok=True)
    for rel, content in USER_FILES.items():
        os.makedirs(os.path.dirname(os.path.join(data_dir, rel)), exist_ok=True)
        with open(os.path.join(data_dir, rel), "w", encoding="utf-8") as f:
            f.write(content)
    # The user named their added Bible in index.json, as the README says to
    idx = os.path.join(data_dir, "bibles", "index.json")
    data = json.load(open(idx, encoding="utf-8-sig")) if os.path.exists(idx) else []
    data.append({"language": "Test", "versions": [{"name": "My Added Bible", "abbreviation": "my_added_bible"}]})
    with open(idx, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    return app_dir, {rel: sha(os.path.join(data_dir, rel)) for rel in USER_FILES}


def program_hashes(app_dir):
    """Hashes of every program file (not user files, logs or the backup)."""
    out = {}
    skip = set(USER_FILES) | {"settings.json", "widget.log", "widget.pid", "update.log", "crash.log"}
    for root, dirs, files in os.walk(app_dir):
        dirs[:] = [x for x in dirs if x != ".update-backup"]
        for n in files:
            rel = os.path.relpath(os.path.join(root, n), app_dir)
            if rel not in skip and not n.startswith(".update-started-"):
                out[rel] = sha(os.path.join(root, n))
    return out


def read(path):
    try:
        return open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def wait_for(cond, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.25)
    return False


def start_exe(app_dir, version):
    p = subprocess.Popen([os.path.join(app_dir, "BibleWidget.exe")], cwd=app_dir)
    assert wait_for(lambda: f"starting (version {version}" in read(os.path.join(data_of(app_dir), "widget.log")), 30), f"{version} did not start"
    return p


def exe_version(app_dir):
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-Item -LiteralPath $env:BW_EXE).VersionInfo.ProductVersion"],
                         capture_output=True, text=True, env=dict(os.environ, BW_EXE=os.path.join(app_dir, "BibleWidget.exe")))
    return out.stdout.strip()


def running_from(app_dir):
    """Paths of BibleWidget.exe processes running now, among this app dir and temp staging folders."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "Get-Process BibleWidget -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"],
                         capture_output=True, text=True)
    return [p for p in out.stdout.splitlines() if p.strip()]


def kill_under(folder):
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-Process BibleWidget -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($env:BW_DIR, 'OrdinalIgnoreCase') } | Stop-Process -Force"],
                   capture_output=True, env=dict(os.environ, BW_DIR=folder))


def staging_folders():
    temp = tempfile.gettempdir()
    return sorted(n for n in os.listdir(temp) if n.startswith(updater.STAGING_PREFIX))


def update_scenario(name, url, expect, lock=None, temp_dir=None, install_name=None, lock_s=None, prepare=None, verify=None, leave_running=False,
                    old_zip=None, old=OLD, installed=False, before_exit=None):
    """expect: 'updated', 'rolled back' or 'not started'."""
    app_dir, user_before = fresh_install(install_name or "s" + name.split()[0], old_zip or zip_of("old"), installed)
    if prepare:
        prepare(app_dir)
    old_program = program_hashes(app_dir)
    proc = start_exe(app_dir, old)
    staging_before = staging_folders()
    old_temp = tempfile.tempdir
    if temp_dir:
        tempfile.tempdir = temp_dir
    handle = None
    try:
        checker, (kind, release) = run_check(url, manual=True)
        (dl_kind, path), dl_s, dl_folder = run_download(checker, release)
        if lock:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateFileW.restype = wintypes.HANDLE
            handle = k32.CreateFileW(os.path.join(app_dir, lock), 0x80000000, 0, None, 3, 0x80, None)  # no sharing
            assert handle not in (None, wintypes.HANDLE(-1).value), "lock failed"
            if lock_s:  # held only briefly, like antivirus scanning a file
                def release(h=handle):
                    ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(h))
                timer = threading.Timer(lock_s, release); timer.start()
                handle = None
        t0 = time.perf_counter()
        installer_started = updater.start_install(path, NEW, app_dir=app_dir, pid=proc.pid)
        handover_s = time.perf_counter() - t0
        download_folder_removed = not os.path.exists(dl_folder)
        if installer_started and not leave_running:
            proc.terminate()  # the app quits once the installer has reported in
        ulog = os.path.join(app_dir, "update.log")
        if expect == "updated":
            done = wait_for(lambda: "finished" in read(ulog), 180 if leave_running else 90)
        elif expect == "rolled back":
            done = wait_for(lambda: "Rolled back" in read(ulog) or "restoring the previous version" in read(ulog), 120)
        else:
            done = not installer_started
        total_s = time.perf_counter() - t0
        # The app started last writes its start line, then a moment for anything it might still do
        version, starts = {"updated": (NEW, 1), "rolled back": (old, 2)}.get(expect, (old, 1))
        wait_for(lambda: read(os.path.join(data_of(app_dir), "widget.log")).count(f"starting (version {version}") >= starts, 30)
        time.sleep(2)
    finally:
        tempfile.tempdir = old_temp
        if handle:
            ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(handle))
    wlog = read(os.path.join(data_of(app_dir), "widget.log"))
    after_user = {rel: sha(os.path.join(data_of(app_dir), rel)) for rel in USER_FILES}
    user_changed = sorted(rel for rel in USER_FILES if after_user[rel] != user_before[rel] and rel != "history.json")
    new_program = program_hashes(app_dir)
    running = [p for p in running_from(app_dir) if p.lower().startswith(app_dir.lower())]
    info = dict(check=kind, download=dl_kind, download_s=round(dl_s, 2), handover_s=round(handover_s, 1),
                total_s=round(total_s, 1), installer_started=installer_started, exe_version=exe_version(app_dir),
                running_copies=len(running), user_files_changed=user_changed,
                backup_left=os.path.exists(os.path.join(app_dir, ".update-backup")),
                started_markers_left=[n for n in os.listdir(app_dir) if n.startswith(".update-started-")],
                download_folder_removed=download_folder_removed,
                update_log=[l[20:] for l in read(os.path.join(app_dir, "update.log")).strip().splitlines()])
    settings_file = os.path.join(data_of(app_dir), "settings.json")
    saved = json.load(open(settings_file, encoding="utf-8")) if os.path.exists(settings_file) else {}
    exit_ok = before_exit(app_dir, info) if before_exit else True
    kill_under(app_dir)
    time.sleep(1)
    # The download is deleted once the installer has reported in; if it never does, the
    # download is kept so trying again needs no new download
    download_ok = download_folder_removed if installer_started else not download_folder_removed
    shutil.rmtree(dl_folder, ignore_errors=True)
    common = (kind == "found" and dl_kind == "ok" and done and not user_changed and not info["backup_left"]
              and not info["started_markers_left"] and download_ok and len(running) == 1)
    if expect == "updated":
        new_ok = NEW_FILE in new_program and new_program != old_program
        info["new_file_added"] = new_ok
        # The old settings files were brought into settings.json (and, checked above, left as they were)
        info["settings_brought_in"] = [saved.get(k) for k in ("translation", "corner", "auto_update", "colors")] \
            == ["en_kjv", "br", False, {"text": "#ffffdc00"}]
        idx = json.load(open(os.path.join(data_of(app_dir) if not installed else INSTALLED_DATA, "bibles", "index.json"),
                             encoding="utf-8-sig"))
        named = any(v.get("abbreviation") == "my_added_bible" for g in idx for v in g["versions"])
        info["added_bible_still_named"] = named
        ok = common and info["exe_version"] == NEW and f"starting (version {NEW}" in wlog and new_ok and named and exit_ok \
            and info["settings_brought_in"]
        if verify:
            extra_ok, extra = verify(app_dir)
            info.update(extra)
            ok = ok and extra_ok
    else:
        info["program_files_identical"] = new_program == old_program
        if new_program != old_program:
            info["differences"] = sorted(set(new_program.items()) ^ set(old_program.items()))[:6]
        # a rollback starts the old version a second time; a refused handover leaves the first one running
        starts = wlog.count(f"starting (version {old}")
        info["old_version_starts"] = starts
        ok = common and info["exe_version"] == old and new_program == old_program and \
            starts == (2 if expect == "rolled back" else 1)
        if expect == "not started":
            info["staging_left"] = [n for n in staging_folders() if n not in staging_before]
            ok = ok and not info["staging_left"]
    record(name, ok, **info)


def short_path(path):
    buf = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(path, buf, 1024)
    return buf.value


def want(n):
    return str(n) == args.scenario


if want(1):
    update_scenario("1 update succeeds, user files kept", URL_GOOD, "updated")

if want(2):
    checker, (kind, release) = run_check(URL_BADHASH, manual=True)
    (dl_kind, msg), _, folder = run_download(checker, release)
    # The failed download's own folder goes as a whole (it used to be left empty)
    left = os.listdir(folder) if os.path.isdir(folder) else None
    shutil.rmtree(folder, ignore_errors=True)
    record("2 bad checksum is refused", kind == "found" and dl_kind == "failed" and "checksum" in msg and left is None,
           download=dl_kind, message=msg, folder_left=left)

if want(3):
    update_scenario("3 new version fails to start: rolled back", URL_BROKEN, "rolled back")

if want(4):
    update_scenario("4 installer cannot start: current version keeps running", URL_NOINST, "not started")

if want(5):
    _, (kind, _) = run_check(f"http://127.0.0.1:{free_port()}/latest.json", manual=False)
    record("5 offline check fails quietly", kind == "failed", result=kind)

if want(6):
    s = Settings(os.path.join(HERE, "settings.json"))
    s.skip_version = f"v{NEW}"
    _, (auto_kind, _) = run_check(URL_GOOD, manual=False, settings=s)
    _, (manual_kind, _) = run_check(URL_GOOD, manual=True, settings=s)
    record("6 skipped version respected", auto_kind == "up_to_date" and manual_kind == "found",
           automatic=auto_kind, manual=manual_kind)

if want(7):
    ro = os.path.join(HERE, "readonly")
    os.makedirs(ro, exist_ok=True)
    user = REAL_USER  # icacls needs the real account
    subprocess.run(["icacls", ro, "/deny", f"{user}:(W,D,DC,AD)"], capture_output=True)
    writable_ok = updater.can_self_update(HERE)
    readonly_blocked = not updater.can_self_update(ro)
    subprocess.run(["icacls", ro, "/remove:d", user], capture_output=True)
    record("7 read-only folder falls back to the download page", writable_ok and readonly_blocked,
           writable_folder=writable_ok, readonly_folder_blocked=readonly_blocked)

if want(8):
    long_temp = os.path.join(HERE, "Temp Folder With A Long Name")
    os.makedirs(long_temp, exist_ok=True)
    short = short_path(long_temp)
    print("short temp path:", short, "(8.3 name)" if short != long_temp else "(8.3 names are off on this drive)")
    update_scenario("8 short temp path and [x] O'Brien's install path", URL_GOOD, "updated",
                    temp_dir=short, install_name="Apps [x] O'Brien's (test)")

if want(9):
    update_scenario("9 locked file midway: rolled back", URL_GOOD, "rolled back", lock="LICENSE")

if want(10):
    update_scenario("10 file held for 2 s: retried, update succeeds", URL_GOOD, "updated", lock="LICENSE", lock_s=2)

def prepare_yours(app_dir):
    with open(os.path.join(app_dir, NEW_FILE), "w", encoding="utf-8") as f:
        f.write("my own notes\n")  # the update ships a file of this name
    p = os.path.join(app_dir, "prayers", "prayers.json")
    data = json.load(open(p, encoding="utf-8-sig"))
    data["prayers"][0]["name"] = "My Edited Prayer"
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def verify_yours(app_dir):
    mine = read(os.path.join(app_dir, NEW_FILE))
    pdir = os.path.join(app_dir, "prayers")
    edited = [n for n in os.listdir(pdir) if n.startswith("prayers.json.edited-")]
    kept = bool(edited) and "My Edited Prayer" in read(os.path.join(pdir, edited[0]))
    updated = "My Edited Prayer" not in read(os.path.join(pdir, "prayers.json"))
    ok = mine == "my own notes\n" and kept and updated
    return ok, {"your_added_file_kept": mine == "my own notes\n", "your_edit_kept_as": edited,
                "shipped_prayers_installed": updated}


if want(11):
    update_scenario("11 your added and edited files are kept", URL_GOOD, "updated",
                    prepare=prepare_yours, verify=verify_yours)

if want(12):
    update_scenario("12 old app hangs instead of closing: ended, update succeeds", URL_GOOD, "updated",
                    leave_running=True)

if want(13):
    with zipfile.ZipFile(args.older) as z:
        manifest = next(n for n in z.namelist() if n.endswith("_internal/shipped.json"))
        older = json.loads(z.read(manifest))["version"]
    update_scenario(f"13 update from {older}, user files kept", URL_GOOD, "updated", old_zip=args.older, old=older)



def uninstall_step(app_dir, info):
    """What the uninstaller asks of the running, updated copy: quit, and take out its files."""
    r = subprocess.run([os.path.join(app_dir, "BibleWidget.exe"), "--installer", "uninstall"], timeout=60)
    info["uninstall_step"], info["left"] = r.returncode, sorted(os.listdir(app_dir))
    info["quit_reason"] = "being updated or uninstalled" in read(os.path.join(INSTALLED_DATA, "widget.log"))
    running = [p for p in running_from(app_dir) if p.lower().startswith(app_dir.lower())]
    return r.returncode == 10 and not running and info["quit_reason"] \
        and info["left"] == ["BibleWidget.exe", "_internal", "installed.txt", "update.log"]


def app_list_version():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{TEST_ID}_is1") as key:
            return winreg.QueryValueEx(key, "DisplayVersion")[0]
    except OSError:
        return None


def real_uninstall(app_dir, info):
    """Setup over the running copy, as winget upgrade does (it closes and starts the widget again),
    then the real uninstaller. Your files stay."""
    info["app_list_after_update"] = app_list_version()
    log_file = os.path.join(INSTALLED_DATA, "widget.log")
    starts = read(log_file).count("Bible Widget starting")
    setup = subprocess.run([SETUP, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/DIR={app_dir}"], timeout=180)
    info["setup_over_it"] = setup.returncode
    info["started_again"] = wait_for(lambda: read(log_file).count("Bible Widget starting") > starts, 30)
    info["new_version_files_gone"] = not os.path.exists(os.path.join(app_dir, NEW_FILE))
    yours = {rel: sha(os.path.join(INSTALLED_DATA, rel)) for rel in USER_FILES if rel != "history.json"}
    recordings = os.path.join(REAL_LOCAL, TEST_NAME, "recordings", "hays")
    os.makedirs(recordings)
    open(os.path.join(recordings, "BSB_19_Psa_117_H.mp3"), "w").close()
    subprocess.run([os.path.join(app_dir, "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=180)
    info["folder_gone"] = wait_for(lambda: not os.path.exists(app_dir), 30)  # it finishes from a copy of itself
    info["recordings_gone"] = not os.path.exists(os.path.dirname(recordings))
    shutil.rmtree(os.path.join(REAL_LOCAL, TEST_NAME), ignore_errors=True)  # the test's own
    info["app_list_after_uninstall"] = app_list_version()
    info["yours_kept"] = all(os.path.exists(os.path.join(INSTALLED_DATA, rel)) and sha(os.path.join(INSTALLED_DATA, rel)) == h
                             for rel, h in yours.items())
    return (info["app_list_after_update"] == NEW and setup.returncode == 0 and info["started_again"]
            and info["new_version_files_gone"] and info["folder_gone"] and info["yours_kept"] and info["recordings_gone"]
            and info["app_list_after_uninstall"] is None)


if want(14):
    update_scenario("14 installed copy: your files stay in the app data folder, and it quits when asked", URL_GOOD,
                    "updated", installed=True, before_exit=uninstall_step)

if want(15):
    update_scenario("15 real installer: install, update, install over it, uninstall", URL_GOOD, "updated",
                    installed="setup", before_exit=real_uninstall)

server.shutdown()
sys.exit(0 if results and all(r["ok"] for r in results) else 1)
