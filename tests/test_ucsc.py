"""
test_ucsc.py: checks on UC Santa Cruz's prerequisite reader.

    py tests/test_ucsc.py

Each case is a real catalog line (or a short made-up one) whose reading went
wrong once. Needs data/ucsc/raw_courses.json (from extract.py) for Santa
Cruz's subject codes. The last check scores the reader on tests/ucsc_labels.json.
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
    "ucsc_build_prereqs", os.path.join("pipeline", "campuses", "ucsc", "build_prereqs.py"))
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
    tidy = build_prereqs.tidy
    check("bare number takes the subject", tidy("PHYS 5A and 5C") == "PHYS 5A and PHYS 5C", tidy("PHYS 5A and 5C"))
    check("course and its lab", tidy("STAT 7 /L") == "(STAT 7 and STAT 7L)", tidy("STAT 7 /L"))
    check("previous or concurrent", tidy("previous or concurrent enrollment in CSE 100") == "CSE 100 [conc]")
    check("concurrent list in brackets",
          tidy("concurrent enrollment in MUSC 5B, MUSC 5C, or MUSC 8") == "(MUSC 5B [conc], MUSC 5C [conc], or MUSC 8 [conc])")
    check("own subject for a bare number", tidy("Concurrent enrollment in 100L required", "ENVS 100") == "ENVS 100L [conc]",
          tidy("Concurrent enrollment in 100L required", "ENVS 100"))
    check("grade", tidy("MATH 19A with a grade of C or better") == "MATH 19A [grade:C]", tidy("MATH 19A with a grade of C or better"))
    check("repeated word", tidy("Placement into SPHS 4 via via assessment") == "placement by assessment",
          tidy("Placement into SPHS 4 via via assessment"))


def test_readings(parser):
    cases = {
        # ";" and "and"; "and" binds tighter than "or"; a comma looser.
        "CSE 12 or BME 160; CSE 13E or ECE 13 or CSE 13S; and CSE 16; and CSE 30":
            "(CSE 12 | BME 160) & (CSE 13E | ECE 13 | CSE 13S) & CSE 16 & CSE 30",
        "MATH 21 or AM 10 and either MATH 100 or CSE 101": "MATH 21 | (AM 10 & (MATH 100 | CSE 101))",
        "MATH 22 or MATH 23A, PHYS 5B or PHYS 6B, and PHYS 102":
            "(MATH 22 | MATH 23A) & (PHYS 5B | PHYS 6B) & PHYS 102",
        "BIOE 20C or BIOE 21C, and CHEM 3C, or CHEM 4B, or CHEM 1C":
            "(BIOE 20C | BIOE 21C) & (CHEM 3C | CHEM 4B | CHEM 1C)",
        "PHYS 5L, PHYS 5M, and PHYS 5N, or PHYS 6L, PHYS 6M, and PHYS 6N; concurrent enrollment in ECE 130":
            "((PHYS 5L & PHYS 5M & PHYS 5N) | (PHYS 6L & PHYS 6M & PHYS 6N)) & ECE 130*",
        "AM 20 and AM 30, or MATH 24, or PHYS 116A, and AM 129 or CSE 30":
            "((AM 20 & AM 30) | MATH 24 | PHYS 116A) & (AM 129 | CSE 30)",
        # "; or" in the middle is local; at the end, it covers everything before it.
        "MATH 19A or MATH 20A; and PHYS 5A or PHYS 15A and PHYS 5L; or PHYS 6A and PHYS 6L; and AM 10 or MATH 21":
            "(MATH 19A | MATH 20A) & (PHYS 5A | (PHYS 15A & PHYS 5L) | (PHYS 6A & PHYS 6L)) & (AM 10 | MATH 21)",
        # Permission: ", or" covers the sentence; a plain " or" only its part.
        "HIS 100, and two upper-division history courses, or permission of instructor":
            "(HIS 100 & @other) | @consent",
        "satisfaction of the Entry Level Writing and Composition requirements; and TIM 50 or permission of instructor":
            "@exam & (TIM 50 | @consent)",
        "CHIN 1, placement by assessment, or instructor permission": "CHIN 1 | @exam | @consent",
        # Sentences: each is needed; credit notes and pointers are left out.
        "PHYS 5B or PHYS 6B. Exceptions require instructor approval": "PHYS 5B | PHYS 6B | @consent",
        "MATH 2 or mathematics placement (MP) score of 200 or higher. Students may not enroll in or receive credit "
        "for MATH 3 after receiving credit with a 'C' or better in AM 11A, MATH 19A or equivalents": "MATH 2 | @exam",
        "ECE 103. Enrollment is restricted to School of Engineering majors or permission of instructor":
            "ECE 103 & (@restriction | @consent)",
        "BIOL 105. Enrollment is restricted to declared Biology B.S.; Neuroscience B.S. majors. "
        "Other majors may enroll by permission of the instructor": "BIOL 105 & (@restriction | @consent)",
        "MUSC 30A. Enrollment is restricted to music majors. Anthropology majors may enroll with permission of instructor":
            "MUSC 30A & (@restriction | @consent)",
        "MATH 117. Enrollment priority is given to seniors; juniors may request permission from the undergraduate vice chair":
            "MATH 117",
        "PSYC 100. Enrollment is restricted to sophomore, junior, and senior majors, proposed majors, and minors in sociology":
            "PSYC 100 & @restriction",
        "SOCY 15. Enrollment is restricted to junior and senior students, and graduate students in applied mathematics":
            "SOCY 15 & @standing",
        # Counts from a list, and "one from".
        "ART 20I, and two courses from ART 15, ART 20G, ART 20H. Enrollment is restricted to art majors":
            "ART 20I & @other & @restriction",
        "ENVS 25; and one from: ENVS 26, ANTH 2, SOCY 1,10,15, or 80G":
            "ENVS 25 & (ENVS 26 | ANTH 2 | SOCY 1 | SOCY 10 | SOCY 15 | SOCY 80G)",
        "MATH 21 or AM 10; plus one of the following series: MATH 19A and MATH 19B (strongly preferred); "
        "or MATH 11A and MATH 11B": "(MATH 21 | AM 10) & ((MATH 19A & MATH 19B) | (MATH 11A & MATH 11B))",
        # Words for subjects and exams.
        "Spanish 150": "SPAN 150",
        "AM 3 or AM 6, or MATH 3 or higher level Mathematics course ( MATH 4, MATH 11A, or AM 11A /ECON 11A)":
            "AM 3 | AM 6 | MATH 3 | MATH 4 | MATH 11A | AM 11A | ECON 11A",
        "satisfaction of the Entry Level Writing Requirement and Composition requirements": "@exam",
    }
    for text, expected in cases.items():
        got = to_notation(build_prereqs.parse(parser, text)["requires"])
        check("reading of %r" % text, same(got, expected), "got " + got)
    got = build_prereqs.parse(parser, "CSE 101", "CSE 101")["requires"]
    check("a course doesn't require itself", got is None, got)


# Exactly right, by (group, set), when these tests were written (out of 67
# random and 33 major per group). measure.py --campus ucsc prints the current
# numbers; raise these when the reader gets better.
SCORE_FLOOR = {
    ("tuning", "random"): 65, ("tuning", "major"): 33,
    ("heldout", "random"): 67, ("heldout", "major"): 33,
    ("final", "random"): 65, ("final", "major"): 33,
}


def test_labels(parser):
    with open(os.path.join("tests", "ucsc_labels.json"), encoding="utf-8") as f:
        labels = json.load(f)["courses"]
    check("ucsc_labels.json has 300 courses", len(labels) == 300, len(labels))
    right = {}
    for label in labels:
        got = to_notation(build_prereqs.parse(parser, label["prereq_text"], label["code"])["requires"])
        key = (label["group"], label["set"])
        right[key] = right.get(key, 0) + same(got, label["expected"])
    for key, floor in SCORE_FLOOR.items():
        check("score %s/%s is at least %d" % (key + (floor,)), right.get(key, 0) >= floor, right.get(key, 0))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join("data", "ucsc", "raw_courses.json"), encoding="utf-8") as f:
        ucsc_parser = build_prereqs.make_parser(json.load(f)["courses"])
    test_tidy()
    test_readings(ucsc_parser)
    test_labels(ucsc_parser)
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
