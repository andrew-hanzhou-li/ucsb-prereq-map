"""
check_converters.py: show which campuses a converter change touches.

    python3 pipeline/check_converters.py              (every campus)
    python3 pipeline/check_converters.py --only ucd   (fail if any other campus changes)

No campus converter loads another campus's converter. Code that several
campuses use is in pipeline/convert/ (edits.py, rows.py, prose.py,
shorthand.py) and pipeline/build_majors.py. A change there changes every
campus that uses it, and a change for one campus can still reach another
through them without anyone seeing it.

This script runs every campus's converter (build_majors.py) on a copy of the
working tree, in a temporary folder, and compares what it writes with the
files in the last commit (HEAD). It changes nothing in the working tree.

Use it after a change to any converter, before you rebuild:
  - "unchanged" for a campus means its programs are the same, byte for byte;
  - "N files differ" lists the files. If that campus is not the one you
    meant to change, the change leaks: fix it before you commit.
With --only, the exit code is 1 when a campus not named changes, so it can
guard a commit.

It needs each campus's catalog downloads in data/<campus>/raw/ (gitignored).
A campus whose downloads are missing is reported as "skipped".
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# campus -> (converter, the folders and files it writes, a raw input it needs)
CONVERTERS = {
    "ucsb": ("pipeline/build_majors.py", ["data/majors"], "data/raw_programs.json"),
    "ucsd": ("pipeline/campuses/ucsd/build_majors.py", ["data/ucsd/programs"], "data/ucsd/raw"),
    "ucla": ("pipeline/campuses/ucla/build_majors.py", ["data/ucla/programs"], "data/ucla/raw"),
    "ucb": ("pipeline/campuses/ucb/build_majors.py", ["data/ucb/programs"], "data/ucb/raw"),
    "ucd": ("pipeline/campuses/ucd/build_majors.py", ["data/ucd/programs"], "data/ucd/raw"),
    "ucsc": ("pipeline/campuses/ucsc/build_majors.py", ["data/ucsc/programs"], "data/ucsc/raw"),
    "ucr": ("pipeline/campuses/ucr/build_majors.py", ["data/ucr/programs"], "data/ucr/raw"),
    "uci": ("pipeline/campuses/uci/build_majors.py", ["data/uci/programs"], "data/uci/raw"),
    "ucm": ("pipeline/campuses/ucm/build_majors.py", ["data/ucm/programs"], "data/ucm/raw"),
}


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def copy_tree(work):
    """Copy pipeline/ and data/ (without the big raw downloads) into work;
    link each raw folder instead. The converters only read raw/ when they
    run without --unfixed, which is how this script runs them."""
    shutil.copytree(os.path.join(ROOT, "pipeline"), os.path.join(work, "pipeline"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "data"), os.path.join(work, "data"),
                    ignore=shutil.ignore_patterns("raw", "__pycache__"))
    for campus in os.listdir(os.path.join(ROOT, "data")):
        raw = os.path.join(ROOT, "data", campus, "raw")
        if os.path.isdir(raw):
            os.symlink(raw, os.path.join(work, "data", campus, "raw"))


def committed_files(paths):
    """{path: bytes} for every file under paths in HEAD."""
    listing = git("ls-tree", "-r", "--name-only", "HEAD", "--", *paths).decode().split("\n")
    return {path: git("show", "HEAD:" + path) for path in listing if path}


def written_files(work, paths):
    files = {}
    for path in paths:
        for folder, _, names in os.walk(os.path.join(work, path)):
            for name in names:
                full = os.path.join(folder, name)
                with open(full, "rb") as f:
                    files[os.path.relpath(full, work)] = f.read()
    return files


def check(campus, work):
    script, outputs, needs = CONVERTERS[campus]
    if not os.path.exists(os.path.join(ROOT, needs)):
        return None, "skipped (no %s)" % needs
    result = subprocess.run([sys.executable, script], cwd=work, capture_output=True, text=True)
    if result.returncode != 0:
        return ["(the converter failed)"], "FAILED:\n" + result.stderr[-2000:]
    before = committed_files(outputs)
    after = written_files(work, outputs)
    # Line ends don't count: the UCSB files were first committed from Windows.
    def same(path):
        old, new = before.get(path), after.get(path)
        return old is not None and new is not None and old.replace(b"\r\n", b"\n") == new.replace(b"\r\n", b"\n")
    differ = sorted(path for path in set(before) | set(after) if not same(path))
    if not differ:
        return [], "unchanged"
    return differ, "%d files differ" % len(differ)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", nargs="*", default=None, metavar="CAMPUS",
                        help="the campuses meant to change; any other change fails")
    parser.add_argument("--campus", nargs="*", default=list(CONVERTERS), help="campuses to run (default: all)")
    args = parser.parse_args()

    leaks = []
    with tempfile.TemporaryDirectory(prefix="check_converters_") as work:
        copy_tree(work)
        for campus in args.campus:
            differ, words = check(campus, work)
            print("%-5s %s" % (campus, words))
            for path in (differ or [])[:10]:
                print("        " + path)
            if differ and len(differ) > 10:
                print("        ... and %d more" % (len(differ) - 10))
            if differ and args.only is not None and campus not in args.only:
                leaks.append(campus)
    if leaks:
        print("\nChanged but not named in --only: " + ", ".join(leaks))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
