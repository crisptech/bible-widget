"""Run every test file, a few at a time, and print the totals.

    python tests/run_tests.py            all of them
    python tests/run_tests.py widget     only files whose name contains "widget"
    python tests/run_tests.py --jobs 1   one after another

Everything runs offscreen with its files in a temp folder of its own: your settings, favorites,
history and Pictures folder are never touched."""

import os
import re
import sys
import time
import subprocess
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
JOBS = max(1, min(6, (os.cpu_count() or 2) // 2))  # leaves the computer usable meanwhile


# These take longest: started first, so none of them is left running alone at the end
SLOW = ("test_verses.py", "test_bible_texts.py", "test_share_image.py", "test_looks.py", "test_crash_log.py", "test_scripts.py")


def run_file(name):
    t0 = time.monotonic()
    run = subprocess.run([sys.executable, "-B", os.path.join(HERE, name)], cwd=HERE,
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    return run, time.monotonic() - t0


def main(argv):
    jobs = JOBS
    if "--jobs" in argv:
        at = argv.index("--jobs")
        jobs = max(1, int(argv[at + 1]))
        argv = argv[:at] + argv[at + 2:]
    names = sorted(n for n in os.listdir(HERE) if n.startswith("test_") and n.endswith(".py"))
    names.sort(key=lambda n: SLOW.index(n) if n in SLOW else len(SLOW))
    if argv:
        names = [n for n in names if any(a in n for a in argv)]
    total_passed = total_failed = 0
    broken = []
    t0 = time.monotonic()
    with ThreadPoolExecutor(jobs) as pool:
        for name, (run, seconds) in zip(names, pool.map(run_file, names)):
            found = re.findall(r"^(\d+) passed, (\d+) failed$", run.stdout, re.M)
            if found:
                passed, failed = map(int, found[-1])
            else:
                passed, failed = 0, 1
                broken.append(name)
            total_passed += passed
            total_failed += failed
            print(f"{name:<24} {passed:>4} passed {failed:>3} failed  {seconds:5.1f} s", flush=True)
            for line in run.stdout.splitlines():
                if line.startswith(("FAILED", "   ")):
                    print("    " + line.strip())
            if run.returncode != 0 and (failed == 0 or name in broken):
                print(run.stderr[-3000:])
    print(f"\nTotal: {total_passed} passed, {total_failed} failed in {time.monotonic() - t0:.0f} s")
    return 1 if total_failed or broken else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a failure can quote any language
    sys.exit(main(sys.argv[1:]))
