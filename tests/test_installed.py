"""A copy put in place by the installer: what setup and the uninstaller ask of the app, its entry in
Windows' list of apps, and what the installer script and the winget manifest say. Everything runs on a
fake program folder; the registry test uses a key of its own."""
import os
import sys
import json
import re
from support import Results, TMP, ROOT, isolate_widget

R = Results()
isolate_widget()
import paths
import installed
import startup
import updater
from version import VERSION

app_dir, data = os.path.join(TMP, "Programs", "Bible Widget é"), os.path.join(TMP, "data")
os.makedirs(data)


def write(rel, text):
    path = os.path.join(app_dir, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def tree():
    return sorted(os.path.relpath(os.path.join(r, f), app_dir).replace(os.sep, "/")
                  for r, _, fs in os.walk(app_dir) for f in fs)


outside = os.path.join(TMP, "Programs", "outside.txt")
SHIPPED = ("BibleWidget.exe", "README.md", "bibles/en_kjv.json", "bibles/index.json", "licenses/Qt.txt", "prayers/prayers.json")
files = {rel: updater.sha256_of(write(rel, "shipped " + rel)) for rel in SHIPPED}
with open(outside, "w") as f:
    f.write("not the app's")
files["../outside.txt"] = updater.sha256_of(outside)
files["_internal/python313.dll"] = updater.sha256_of(write("_internal/python313.dll", "dll"))
write("_internal/" + updater.MANIFEST, json.dumps({"version": VERSION, "files": files}))
write("bibles/my_bible.json", "{}")
write("prayers/prayers.json", "edited by you")
paths.APP_DIR, paths.DATA_DIR = app_dir, data
before = tree()

# ----- Only an installed copy answers to setup -----
turned_off, real_set_mode = [], startup.set_mode
startup.set_mode = turned_off.append
R.check("a copy that was not installed refuses", installed.main(["x", "--installer", "uninstall"]) == 2
        and tree() == before and not turned_off)
write(paths.INSTALLED_MARK, "")
R.check("an unknown request is refused", installed.main(["x", "--installer", "format"]) == 2
        and installed.main(["x", "--installer"]) == 2 and not turned_off)

# ----- Before a new version is installed over it -----
R.check("setup's update step: nothing was running", installed.main(["x", "--installer", "update"]) == installed.NOT_RUNNING)
left = tree()
edited = [n for n in left if n.startswith("prayers/prayers.json.edited-")]
R.check("...the shipped files are out, yours and edited ones stay", len(edited) == 1 and sorted(set(left) - set(edited)) == [
    "BibleWidget.exe", "_internal/python313.dll", "_internal/shipped.json", "bibles/my_bible.json", "installed.txt"], left)
R.check("...the edited one with your text", open(os.path.join(app_dir, edited[0])).read() == "edited by you")
R.check("...empty folders go too", not os.path.exists(os.path.join(app_dir, "licenses")))
R.check("...and nothing outside the program folder is touched", os.path.exists(outside))
R.check("...Run on Startup stays as it is", turned_off == [])

# ----- Uninstalling -----
R.check("the uninstall step also turns Run on Startup off", installed.main(["x", "--installer", "uninstall"]) == 0
        and turned_off == [None])
startup.set_mode = real_set_mode

# ----- Quitting the running copy -----
quit_message = installed.QUIT + app_dir.encode("utf-8")
R.check("a running copy quits when asked by its own installer", installed.asks_to_quit(quit_message))
R.check("...not when another copy's installer asks", not installed.asks_to_quit(installed.QUIT + TMP.encode()))
R.check("...nor for the usual request to show itself", not installed.asks_to_quit(b"show") and not installed.asks_to_quit(b""))
with open(os.path.join(data, "widget.pid"), "w") as f:
    f.write(f"{os.getpid()}\n")  # a number Windows has given to another program since
R.check("a process that is not this copy's exe is left alone", installed.close_running() == installed.NOT_RUNNING)

# ----- Windows' list of apps -----
if sys.platform == "win32":
    import winreg
    installed.UNINSTALL_KEY = rf"Software\BibleWidgetTest-{os.getpid()}"

    def listed():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, installed.UNINSTALL_KEY) as key:
            return winreg.QueryValueEx(key, "DisplayVersion")[0]
    try:
        installed.refresh_entry()  # no entry: nothing happens
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, installed.UNINSTALL_KEY) as key:
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "1.0.0")
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, TMP + "\\")
        installed.refresh_entry()
        R.check("another copy's entry is left alone", listed() == "1.0.0", listed())
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, installed.UNINSTALL_KEY) as key:
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, app_dir + "\\")
        installed.refresh_entry()
        R.check("after an update from inside the app, Windows shows the new version", listed() == VERSION, listed())
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, installed.UNINSTALL_KEY)

# ----- The installer script and the winget manifest -----
sys.path.insert(0, ROOT)
import build
with open(os.path.join(ROOT, "installer.iss"), encoding="utf-8") as f:
    script = f.read()
R.check("setup needs no admin rights and installs for one user", "PrivilegesRequired=lowest" in script
        and r"DefaultDirName={localappdata}\Programs" in script)
deletes = re.findall(r'^Type: (\w+); Name: "([^"]+)"', script, re.M)
R.check("uninstalling never deletes the whole program folder", deletes and ("filesandordirs", "{app}") not in deletes, deletes)
R.check("setup and the app agree on the exit codes", f"Code = {installed.WAS_RUNNING}" in script
        and f"Code = {installed.STILL_RUNNING}" in script)
R.check("setup and the app agree on your files' folder", r"{localappdata}\Bible Widget'" in script
        and paths._data_dir(app_dir).endswith("Bible Widget"))
R.check("the app id is a GUID", re.fullmatch(r"\{[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}\}", installed.APP_ID) is not None)
real_dist, build.DIST = build.DIST, TMP
try:
    setup = write("x/BibleWidget-setup.exe", "setup")
    folder = build.write_winget(setup)
finally:
    build.DIST = real_dist
texts = {n: open(os.path.join(folder, n), encoding="utf-8").read() for n in os.listdir(folder)}
R.check("the winget manifest has its three files", sorted(texts) == [
    "CrispTech.BibleWidget.installer.yaml", "CrispTech.BibleWidget.locale.en-US.yaml", "CrispTech.BibleWidget.yaml"], sorted(texts))
R.check("...with this version, the installer's checksum and the app id",
        all(f"PackageVersion: {VERSION}\n" in t for t in texts.values())
        and updater.sha256_of(setup).upper() in texts["CrispTech.BibleWidget.installer.yaml"]
        and f"'{installed.APP_ID}_is1'" in texts["CrispTech.BibleWidget.installer.yaml"])
entry = texts["CrispTech.BibleWidget.installer.yaml"].split("AppsAndFeaturesEntries:")[1]
R.check("...and the name and maker setup writes in Windows' list of apps", '#define AppName "Bible Widget"' in script
        and "AppPublisher=Crisp Tech" in script and "- DisplayName: Bible Widget\n  Publisher: Crisp Tech\n" in entry, entry)
build.write_checksum(setup)
line = open(setup + ".sha256", "rb").read()
R.check("a .sha256 file is one line that sha256sum -c can read",
        line == f"{updater.sha256_of(setup)}  {os.path.basename(setup)}\n".encode(), line)
R.finish()
