"""
test_ucd.py: checks on UC Davis's prerequisite reader.

    py tests/test_ucd.py

Each case is a real catalog line (or a short made-up one) whose reading went
wrong once. Needs data/ucd/raw_courses.json (from extract.py) for Davis's
subject codes. The last check scores the reader on tests/ucd_labels.json.
"""

import importlib.util
import json
import os
import sys

sys.path.insert(0, "pipeline")

from measure import without_repeats              # noqa: E402
from notation import to_notation                  # noqa: E402

# (Loaded by its path: the other campuses have a build_prereqs module too.)
_spec = importlib.util.spec_from_file_location(
    "ucd_build_prereqs", os.path.join("pipeline", "campuses", "ucd", "build_prereqs.py"))
build_prereqs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_prereqs)

passed = failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, detail))


def same(a, b):
    """The same answer, the way measure.py compares them (a condition said
    twice counts once)."""
    return without_repeats(a) == without_repeats(b)


def test_tidy():
    check("grade after a course", build_prereqs.tidy("CHE 002B C- or better") == "CHE 002B [grade:C-]")
    check("can be concurrent", build_prereqs.tidy("PHY 009A (can be concurrent)") == "PHY 009A [conc]")
    check("can be concurrent in braces", build_prereqs.tidy("PHY 110B { can be concurrent }") == "PHY 110B [conc]")
    check("bracketed 'required concurrently'",
          build_prereqs.tidy("MIC 199 (required concurrently)") == "MIC 199 [conc]")
    check("unclosed bracket closed before ';'",
          build_prereqs.closed_brackets("( A or B; C") == "( A or B); C")
    check("stray ')' left out", build_prereqs.closed_brackets("(( A ) or B ))") == "(( A ) or B )")


def test_recommendations():
    cases = {
        "( PSC 001 or PSC 001Y ), PSC 041 recommended": "( PSC 001 or PSC 001Y )",
        "SOC 001 , SOC 002 , or SOC 003 recommended": "",
        "PHY 009A , PHY 009B or PHY 007A , PHY 007B recommended": "",
        "Consent of instructor. Sophomore standing preferred": "Consent of instructor",
        "BIS 002B; STA 100 recommended; some familiarity (e.g., classes in statistics) highly encouraged": "BIS 002B",
    }
    for text, expected in cases.items():
        got = build_prereqs.without_recommendations(text)
        check("advice left out of %r" % text, got == expected, repr(got))


def test_readings(parser):
    cases = {
        # Semicolons, "; or", brackets.
        "( CHE 002B or CHE 002BH ); BIS 002A ; or consent of instructor":
            "((CHE 002B | CHE 002BH) & BIS 002A) | @consent",
        "STA 013 or STA 013Y ; or equivalent of STA 013": "STA 013 | STA 013Y | @other",
        "ECS 050 ; ECS 020 ; ( ECS 034 or 036C ); ECS 150 recommended": "ECS 050 & ECS 020 & (ECS 034 | ECS 036C)",
        # A comma joins more loosely than "or".
        "MAT 067 or ( MAT 022A or MAT 027A or BIS 027A , ( MAT 108 or MAT 108V ))":
            "MAT 067 | ((MAT 022A | MAT 027A | BIS 027A) & (MAT 108 | MAT 108V))",
        "( BIS 027A C- or better or MAT 027A C- or better) or ( MAT 022A C- or better, ( ECS 036A C- or better or EME 005 C- or better))":
            "BIS 027A[C-] | MAT 027A[C-] | (MAT 022A[C-] & (ECS 036A[C-] | EME 005[C-]))",
        "HIN 022 , or consent of instructor": "HIN 022 | @consent",
        # Conditions.
        "Lower division standing in Exercise Biology or related biological science and consent of instructor":
            "@standing & @consent",
        "Upper division standing in Theatre Dance, Art Studio, or Design": "@standing",
        "Completion of Entry Level Writing Requirement (ELWR), upper division standing, or consent of instructor":
            "@exam | @standing | @consent",
        "CHN 111 ; consent of instructor, or equivalent language proficiency": "CHN 111 & (@consent | @other)",
        "Open only to majors of senior standing who qualify for Honors Program": "@restriction",
        "IST 009 ; consent of instructor; completion of 45 units with a minimum GPA of 3.250":
            "IST 009 & @consent & @standing",
        "CHN 002 ; or placement exam or consent of instructor": "CHN 002 | @exam | @consent",
        "Upper division standing; approval of project prior to period of internship": "@standing & @consent",
        "A lower division Classics (CLA) course or consent of instructor": "@other | @consent",
        # Concurrency, said twice.
        "EXB 099 (can be concurrent); EXB 099 required concurrently": "EXB 099*",
        "upper division standing, and completion or concurrent enrollment in MCB 121": "@standing & MCB 121*",
    }
    for text, expected in cases.items():
        got = to_notation(build_prereqs.parse(parser, text)["requires"])
        check("reading of %r" % text, same(got, expected), "got " + got)
    got = build_prereqs.parse(parser, "ECS 193A ECS 193A", "ECS 193A")["requires"]
    check("a course doesn't require itself", got is None, got)


# Exactly right, by (group, set), when these tests were written (out of 67
# random and 33 major per group). measure.py --campus ucd prints the current
# numbers; raise these when the reader gets better.
SCORE_FLOOR = {
    ("tuning", "random"): 67, ("tuning", "major"): 33,
    ("heldout", "random"): 67, ("heldout", "major"): 33,
    ("final", "random"): 67, ("final", "major"): 33,
}


def test_labels(parser):
    with open(os.path.join("tests", "ucd_labels.json"), encoding="utf-8") as f:
        labels = json.load(f)["courses"]
    check("ucd_labels.json has 300 courses", len(labels) == 300, len(labels))
    right = {}
    for label in labels:
        got = to_notation(build_prereqs.parse(parser, label["prereq_text"], label["code"])["requires"])
        key = (label["group"], label["set"])
        right[key] = right.get(key, 0) + same(got, label["expected"])
    for key, floor in SCORE_FLOOR.items():
        check("score %s/%s is at least %d" % (key + (floor,)), right.get(key, 0) >= floor, right.get(key, 0))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join("data", "ucd", "raw_courses.json"), encoding="utf-8") as f:
        ucd_parser = build_prereqs.make_parser(json.load(f)["courses"])
    test_tidy()
    test_recommendations()
    test_readings(ucd_parser)
    test_labels(ucd_parser)
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
