"""
test_ucsc.py: checks on UC Santa Cruz's prerequisite reader.

    py tests/test_ucsc.py

Each case is a real catalog line (or a short made-up one) whose reading went
wrong once. Needs data/ucsc/raw_courses.json (from extract.py) for Santa
Cruz's subject codes. One check scores the reader on tests/ucsc_labels.json. The
last checks are on small courses and labs in lists of electives (whole_courses.py)
and on rules of the built programs that an outside audit found missing.
"""

import importlib.util
import json
import os
import sys

sys.path.insert(0, "pipeline")
sys.path.insert(0, os.path.join("pipeline", "campuses", "ucsc"))

from measure import without_repeats              # noqa: E402
from notation import to_notation                  # noqa: E402
from whole_courses import codes_in, credits_of, with_whole_courses   # noqa: E402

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


def small_program(codes, count=1, limits=None):
    items = [{"type": "course", "code": code} for code in codes]
    group = {"type": "choose", "count": count, "label": "Electives", "items": items}
    if limits:
        group["limits"] = limits
    return {"name": "Test B.S.", "sections": [{"name": "Upper", "requirement": group}]}


def test_whole_courses():
    """A list of electives counts whole courses: no 2-credit lab alone."""
    catalog = {code: {"units": units} for code, units in {
        "AB 1": "5", "AB 1L": "2", "AB 2": "5", "AB 2L": "2", "AB 3": "5", "AB 3L": "5", "AB 4": "2", "AB 5": "1-5", "AB 6": "3", "AB 7": "2"}.items()}
    # AB 1 asks for its lab; AB 2 has one that is optional; AB 3's lab is a whole course.
    requires = {"AB 1": {"type": "course", "code": "AB 1L", "concurrent": True}}
    page = "Two electives of 5 credits or more. Lecture/lab combinations count as one course."

    def options(rule, codes, **more):
        program = small_program(codes, **more)
        with_whole_courses(program, [dict({"section": "Upper", "list": "Electives", "words": ["Lecture/lab combinations count as one course."]}, **rule)],
                           page, catalog, requires)
        group = program["sections"][0]["requirement"]
        return ["+".join(codes_in(item)) for item in group["items"]], group

    labs = ["AB 1", "AB 1L", "AB 2", "AB 2L", "AB 3", "AB 3L"]
    check("a lab goes with its lecture", options({"labs": "always"}, labs)[0] == ["AB 1+AB 1L", "AB 2+AB 2L", "AB 3", "AB 3L"], options({"labs": "always"}, labs)[0])
    check("... or only where the lecture asks for it", options({"labs": "required"}, labs)[0] == ["AB 1+AB 1L", "AB 2", "AB 3", "AB 3L"], options({"labs": "required"}, labs)[0])
    check("... or never", options({"labs": "never"}, labs)[0] == ["AB 1", "AB 2", "AB 3", "AB 3L"], options({"labs": "never"}, labs)[0])
    got, group = options({"credits": 5}, ["AB 1", "AB 4", "AB 5"], limits=[{"most": 1, "codes": ["AB 4", "AB 5"]}])
    check("courses under 5 credits are left out", got == ["AB 1", "AB 5"], got)
    check("... also out of the list's limits", group["limits"] == [{"most": 1, "codes": ["AB 5"]}], group["limits"])
    check("... and the list says so", group["notes"] == "Courses must be 5 credits or more.", group.get("notes"))
    got = options({"credits": 5, "pairs": [["AB 6", "AB 7"]]}, ["AB 1", "AB 6", "AB 7"])[0]
    check("two halves count as one course", got == ["AB 1", "AB 6+AB 7"], got)
    check("a course with no credits in the catalog is a whole one", credits_of("XY 9", catalog) == 5)

    def refused(rule, codes, **more):
        try:
            options(rule, codes, **more)
        except ValueError:
            return True
        return False
    check("a sentence that left the page stops the build", refused({"credits": 5, "words": ["Six electives"]}, ["AB 1", "AB 4"]))
    check("an entry without its list stops the build", refused({"credits": 5, "list": "Other"}, ["AB 1", "AB 4"]))
    check("too few options stop the build", refused({"credits": 5}, ["AB 1", "AB 4"], count=2))


def test_built_lists():
    """No list with a credit rule keeps a small course as an option of its own."""
    with open(os.path.join("data", "ucsc", "raw_courses.json"), encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    with open(os.path.join("data", "ucsc", "whole_courses.json"), encoding="utf-8") as f:
        rules = json.load(f)["programs"]

    def lists(node, label=None):
        label = node.get("label") or label
        if node["type"] == "choose":
            yield label, node
        for item in node.get("items") or []:
            yield from lists(item, label)

    small, labs = [], []
    for stem, entries in rules.items():
        with open(os.path.join("data", "ucsc", "programs", stem + ".json"), encoding="utf-8") as f:
            sections = json.load(f)["sections"]
        for rule in entries:
            for section in [s for s in sections if s["name"] == rule["section"]]:
                for label, node in lists(section["requirement"]):
                    if rule.get("list") not in (None, label):
                        continue
                    alone = [i["code"] for i in node["items"] if i["type"] == "course"]
                    small += [(stem, c) for c in alone if credits_of(c, catalog) < (rule.get("credits") or 0)]
                    labs += [(stem, c) for c in alone if rule.get("labs") and c.endswith("L") and c[:-1] in codes_in(node) and credits_of(c, catalog) < 5]
    check("no small course counts alone", not small, small[:5])
    check("no small lab counts alone", not labs, labs[:5])


def test_not_shared():
    """A course of these sections counts for nothing else (the pages say so),
    although a DC or exit course may elsewhere. Only a group that the hand fix
    itself marks may still share: the Global Musics portfolio course can't
    count with the modules, but it can with the electives."""
    with open(os.path.join("data", "ucsc", "section_choices.json"), encoding="utf-8") as f:
        programs = json.load(f)["programs"]

    def shared_groups(node):
        return bool(node.get("may_share")) + sum(shared_groups(i) for i in node.get("items") or [])

    shared, missing = [], []
    for stem, spec in programs.items():
        if not spec.get("not_shared"):
            continue
        with open(os.path.join("data", "ucsc", "programs", stem + ".json"), encoding="utf-8") as f:
            sections = {s["name"]: s["requirement"] for s in json.load(f)["sections"]}
        named = spec["not_shared"].get("sections", list(sections))
        missing += [(stem, name) for name in named if name not in sections]
        by_hand = {fix["section"]: shared_groups(fix["node"]) for fix in spec.get("replace") or []}
        shared += [(stem, name) for name in named if name in sections and shared_groups(sections[name]) > by_hand.get(name, 0)]
    check("a section that may not share doesn't", not shared, shared)
    check("... and each one named is on the page", not missing, missing)


def built_program(stem):
    with open(os.path.join("data", "ucsc", "programs", stem + ".json"), encoding="utf-8") as f:
        return json.load(f)


def lists_with(program, section, code):
    """The lists ("choose" or "units") of a section that offer `code`, alone or in a group."""
    found = []

    def visit(node):
        if node.get("type") in ("choose", "units") and code in codes_in(node):
            found.append(node)
        for item in node.get("items") or []:
            visit(item)
    for part in program["sections"]:
        if part["name"] == section:
            visit(part["requirement"])
    return found


def labelled_in(program):
    """Each label of a built program, with the first node that has it."""
    found = {}

    def visit(node):
        if node.get("label"):
            found.setdefault(node["label"], node)
        for item in node.get("items") or []:
            visit(item)
    for part in program["sections"]:
        visit(part["requirement"])
    return found


def options_of(node):
    return ["+".join(codes_in(item)) for item in node.get("items") or []]


def test_catalog_corrections():
    """Rules the outside audit found that the files missed (checked against each page)."""
    # "ENVS 115A and 115L, taken together, are approved as one elective."
    for stem, section, count in (("environmental-sciences-b-s", "Upper-Division Courses", 5), ("earth-sciences-minor", "Upper-Division Courses", 5),
                                 ("earth-sciences-b-s-general-earth-sciences-major", "Electives", 4), ("earth-sciences-b-s-geology-concentration", "Electives", 2),
                                 ("earth-sciences-b-s-geophysics-concentration", "Electives", 4), ("earth-sciences-b-s-ocean-sciences-concentration", "Electives", 4),
                                 ("earth-sciences-b-s-planetary-sciences-concentration", "Electives", 3)):
        found = [n for n in lists_with(built_program(stem), section, "ENVS 115A") if n.get("count") == count]
        got = options_of(found[0]) if found else []
        check("%s: ENVS 115A with 115L is one elective" % stem,
              "ENVS 115A+ENVS 115L" in got and "ENVS 115A" not in got and "ENVS 115L" not in got, got[-3:])
    # Courses the page names in words, beside the list's rows.
    for stem, section, code, also, most in (
            ("economics-b-a", "Upper-Division Courses", "ECON 105", ["ECON 195", "ECON 199"], ["ECON 195", "ECON 199"]),
            ("global-economics-b-a", "Upper-Division Courses", "CRWN 152", ["ECON 195", "ECON 199"], None),
            ("environmental-studies-economics-combined-major-b-a", "Electives", "ENVS 120", ["BIOE 151A", "BIOE 151B", "BIOE 151C", "BIOE 151D"], None),
            ("east-asian-studies-minor", "Upper-Division Courses", "ANTH 130C", ["HIS 199", "LIT 199A", "CHIN 199"], ["CHIN 199", "HIS 199", "JAPN 199"])):
        found = lists_with(built_program(stem), section, code)
        got = options_of(found[-1]) if found else []
        check("%s: %s in the list" % (stem, ", ".join(also)), all(c in got for c in also), got[-6:])
        if most:
            limits = found[-1].get("limits") or [] if found else []
            check("%s: at most one of %s" % (stem, ", ".join(most)),
                  any(l.get("most") == 1 and set(most) <= set(l["codes"]) for l in limits), limits)
    # (BIOE 151A-D also count toward the natural sciences course that the ENVS list needs.)
    found = lists_with(built_program("environmental-studies-economics-combined-major-b-a"), "Electives", "BIOE 151A")
    check("BIOE 151A is a natural sciences course", any(l.get("least") == 1 and "BIOE 151A" in l["codes"] for l in found[-1].get("limits") or []))
    # "NRS/BIOL 188, California Ecology and Conservation course, ... will satisfy 1/2 DC credit":
    # half a course can't be counted, and today's BIOL 188 is another course, so the words are shown.
    for stem in ("ecology-and-evolution-b-s", "marine-biology-b-s", "plant-sciences-b-s", "biology-b-a"):
        dc = [s["requirement"] for s in built_program(stem)["sections"] if s["name"] == "Disciplinary Communication (DC) Requirement"]
        notes = dc[0].get("notes") or "" if dc else ""
        check("%s: the DC notes tell of the half DC credit" % stem, "California Ecology and Conservation" in notes and "1/2 DC credit" in notes, notes[-200:])
        check("%s: BIOL 188 is no DC course" % stem, bool(dc) and "BIOL 188" not in codes_in(dc[0]))
    # "FMST 193, 198, and 199 do not count toward this five-course minimum" (of FMST courses):
    # they are still electives ("Courses may be chosen from FMST 100-199").
    found = lists_with(built_program("feminist-studies-b-a"), "Requirements", "FMST 100")
    found = [n for n in found if n.get("label") == "Upper-division electives"]
    got = options_of(found[0]) if found else []
    check("Feminist Studies: FMST 193, 198 and 199 are electives", all(c in got for c in ("FMST 193", "FMST 198", "FMST 199")), got[-5:])
    # "a minimum of five courses ... designated FMST, not including FMST 193, FMST 198, or FMST 199";
    # cross-listed courses count. FMST 1, the lower-division course, FMST 100 and the exit course give
    # four, so at least one elective must be another.
    limits = found[0].get("limits") or [] if found else []
    least = [l for l in limits if l.get("least") == 1]
    check("Feminist Studies: at least one elective is an FMST course",
          len(least) == 1 and "FMST 120" in least[0]["codes"] and "HIS 119" in least[0]["codes"] and "HIS 112" not in least[0]["codes"]
          and not {"FMST 193", "FMST 198", "FMST 199"} & set(least[0]["codes"]), limits)
    # "One thesis individual study course may also count toward both the thesis requirement as
    # well as one of the upper-division elective courses": one of SOCY 195A-C is in the list,
    # and the thesis (comprehensive) section shares its courses.
    thesis = ["SOCY 195A", "SOCY 195B", "SOCY 195C"]
    for stem in ("sociology-b-a-general-sociology-major", "sociology-b-a-sociology-major-with-intensive-concentration-in-djs"):
        program = built_program(stem)
        found = [n for n in lists_with(program, "Upper-Division Courses", "SOCY 111") if n.get("count") == 5]
        got = options_of(found[0]) if found else []
        limits = found[0].get("limits") or [] if found else []
        check("%s: a thesis course may be an elective" % stem, all(c in got for c in thesis), got[-4:])
        check("%s: ... only one" % stem, any(l.get("most") == 1 and set(l["codes"]) == set(thesis) for l in limits), limits)
        exit_part = [s["requirement"] for s in program["sections"] if s["name"] == "Comprehensive Requirement"]
        check("%s: ... and counts for the thesis too" % stem, bool(exit_part) and exit_part[0].get("may_share") is True)
        # "STAT 5, STAT 7, PSYC 2, or their articulated equivalents ... may substitute for SOCY 3B."
        stats = labelled_in(program).get("SOCY 3B or a substitute") or {}
        check("%s: STAT 5, STAT 7 or PSYC 2 may take SOCY 3B's place" % stem,
              stats.get("count") == 1 and options_of(stats) == ["SOCY 3B", "STAT 5", "STAT 7+STAT 7L", "PSYC 2"], options_of(stats))
    # "A number of courses offered by UC Online ... have been approved for substitution of major
    # requirements. Please see the GCH B.A. advisor": no list on the page, so the words are shown.
    upper = [s["requirement"] for s in built_program("global-and-community-health-b-a")["sections"] if s["name"] == "Upper-Division Courses"]
    notes = upper[0].get("notes") or "" if upper else ""
    check("Global and Community Health B.A.: the notes tell of the UC Online substitutes", "UC Online" in notes and "advisor" in notes, notes)
    # "Thesis (2-3 quarters): ... (POLI 195A, POLI 195B, POLI 195C)": the third quarter is optional.
    thesis = []

    def find_thesis(node):
        if node.get("label") == "Thesis (2-3 quarters)":
            thesis.append(node)
        for item in node.get("items") or []:
            find_thesis(item)
    for part in built_program("politics-b-a")["sections"]:
        find_thesis(part["requirement"])
    needed = [i["code"] for i in thesis[0]["items"] if not i.get("optional")] if thesis else []
    check("Politics B.A.: a thesis of two quarters is enough", needed == ["POLI 195A", "POLI 195B"] and "POLI 195C" in codes_in(thesis[0]), needed)
    # CSE 131 is in the page's table, though not in the course list: a student who took it may use it.
    found = lists_with(built_program("robotics-engineering-b-s"), "Electives", "CSE 140")
    got = options_of(found[0]) if found else []
    check("Robotics Engineering B.S.: CSE 131 is an elective", "CSE 131" in got, got[-6:])
    # "Advanced Robotics Elective. One of the following: ECE 215 ... ECE 263": graduate courses the
    # course data lacks, so an open list of one keeps the required course's place.
    advanced = labelled_in(built_program("robotics-engineering-b-s")).get("Advanced Robotics Elective") or {}
    check("Robotics Engineering B.S.: the Advanced Robotics Elective is counted",
          advanced.get("type") == "choose" and advanced.get("count") == 1 and advanced.get("open") is True and "ECE 215" in (advanced.get("notes") or ""), advanced)
    # Computer Science B.S.: "At most two courses can be from applied mathematics, statistics or mathematics,
    # of which at most one may be substituted with two physics classes" from four pairs.
    electives = labelled_in(built_program("computer-science-b-s")).get("List of B.S. electives:") or {}
    pairs = [o for o in options_of(electives) if o.startswith("PHYS")]
    physics = {"PHYS 6A", "PHYS 6B", "PHYS 6C", "PHYS 5A", "PHYS 15A", "PHYS 5B", "PHYS 5C", "PHYS 15C"}
    caps = [(l.get("most"), set(l["codes"])) for l in electives.get("limits") or [] if l.get("most")]
    check("Computer Science B.S.: two physics classes can be one elective, within the math limit, once",
          sorted(pairs) == sorted(["PHYS 6A+PHYS 6C", "PHYS 6A+PHYS 6B", "PHYS 5A+PHYS 5C", "PHYS 5A+PHYS 15C", "PHYS 15A+PHYS 5C",
                                   "PHYS 15A+PHYS 15C", "PHYS 5A+PHYS 5B", "PHYS 15A+PHYS 5B"])
          and any(most == 2 and physics <= codes and "MATH 110" in codes for most, codes in caps)
          and any(most == 1 and codes == physics for most, codes in caps), (pairs, [(m, len(c)) for m, c in caps]))
    # East Asian Studies minor: six courses, "five of which must be 5-credit upper-division courses";
    # "Additional lower-division coursework in Chinese or Japanese language may be needed": the language
    # series is shown from the student's placement, not counted.
    language = labelled_in(built_program("east-asian-studies-minor")).get("Language") or {}
    check("East Asian Studies minor: the lower-division language series isn't required in full",
          language.get("optional") is True and "placement exam" in (language.get("notes") or "") and "CHIN 1" in codes_in(language), language.get("optional"))
    # Earth Sciences/Anthropology: "Students may count courses either from the CHEM 3 series or the
    # CHEM 4 series, but they may not count both": the five science courses are one of two lists.
    science = labelled_in(built_program("earth-sciences-anthropology-combined-major-b-a")).get("Plus five lower-division science courses") or {}
    ways = science.get("items") or []
    check("Earth Sciences/Anthropology: CHEM 3 and CHEM 4 series don't count together",
          science.get("type") == "choose" and science.get("count") == 1 and len(ways) == 2 and all(w.get("count") == 5 for w in ways)
          and "CHEM 3A" in codes_in(ways[0]) and "CHEM 4A" not in codes_in(ways[0]) and "CHEM 4A" in codes_in(ways[1]) and "CHEM 3A" not in codes_in(ways[1])
          and all("BIOL 20A" in codes_in(w) for w in ways), [w.get("label") for w in ways])
    # Western Music: "an additional MUSC 105-series course, not already taken, or ... MUSC 120":
    # the comprehensive course can't also be the history elective, so nothing in it may share.
    program = built_program("music-b-a-western-music-concentration")
    exit_part = [s["requirement"] for s in program["sections"] if s["name"] == "Comprehensive Requirement"]

    def shares(node):
        return bool(node.get("may_share")) or any(shares(i) for i in node.get("items") or [])
    check("Western Music: the comprehensive MUSC 105 course is an additional one",
          bool(exit_part) and not shares(exit_part[0]) and "MUSC 120" in codes_in(exit_part[0]) and "MUSC 105A" in codes_in(exit_part[0]))
    # Computer Science B.A.: "CSE 195 can count toward ... upper-division electives ... or completing
    # the DC requirement, but not both": the DC section doesn't share, the senior thesis still does.
    # (The B.S. page: "Course CSE 195 may be used either as an elective, or to satisfy the DC
    # requirement, but not for both.")
    for stem in ("computer-science-b-a", "computer-science-b-s"):
        program = built_program(stem)
        parts = {s["name"]: s["requirement"] for s in program["sections"]}
        dc, exit_part = parts.get("Disciplinary Communication (DC) Requirement"), parts.get("Comprehensive Requirement")
        electives = lists_with(program, "Electives", "CSE 195")
        check("%s: CSE 195 is a DC course or an elective, not both" % stem,
              bool(dc and electives) and "CSE 195" in codes_in(dc) and not shares(dc))
        check("%s: ... and may still be the senior thesis" % stem, bool(exit_part) and shares(exit_part) and "CSE 195" in codes_in(exit_part))
    # "Courses used to satisfy the senior comprehensive requirement cannot also be used to fulfill the
    # upper-division elective requirement" (Earth sciences); "Courses used for the capstone requirement
    # cannot be used for the elective or concentration requirements" (Spanish Studies B.A.).
    for stem, course in (("earth-sciences-b-s-general-earth-sciences-major", "EART 195"), ("earth-sciences-b-s-geology-concentration", "EART 189B"),
                         ("earth-sciences-b-s-geophysics-concentration", "EART 195"), ("earth-sciences-b-s-ocean-sciences-concentration", "EART 195"),
                         ("earth-sciences-b-s-planetary-sciences-concentration", "EART 195"), ("earth-sciences-anthropology-combined-major-b-a", "EART 195"),
                         ("spanish-studies-b-a", "SPAN 151")):
        program = built_program(stem)
        parts = {s["name"]: s["requirement"] for s in program["sections"]}
        exit_part = parts.get("Comprehensive Requirement")
        elsewhere = [n for name in parts if name not in ("Comprehensive Requirement", "Disciplinary Communication (DC) Requirement")
                     for n in lists_with(program, name, course)]
        check("%s: the comprehensive course %s is not also an elective" % (stem, course),
              bool(exit_part and elsewhere) and course in codes_in(exit_part) and not shares(exit_part))
    # Computer Engineering B.S.: "CSE 195 (if not used to satisfy the DC or capstone requirement)".
    # Its DC group, inside "Course Requirements (all concentrations)", doesn't share; the capstone
    # group beside it still does (CSE 123A-B may also be electives), with the rule in its notes.
    program = built_program("computer-engineering-b-s")
    groups = {}

    def labelled_groups(node):
        if node.get("label"):
            groups.setdefault(node["label"], node)
        for item in node.get("items") or []:
            labelled_groups(item)
    for part in program["sections"]:
        labelled_groups(part["requirement"])
    dc, exit_part, capstone = (groups.get(k) for k in ("Disciplinary Communication (DC) Requirement", "Comprehensive Requirement", "Capstone Requirement"))
    check("Computer Engineering B.S.: the DC course CSE 195 is not also a concentration elective",
          bool(dc) and "CSE 195" in codes_in(dc) and not shares(dc) and bool(lists_with(program, "Concentration Courses", "CSE 195")))
    check("... the capstone still shares, and its notes tell of CSE 195 and ECE 118",
          bool(exit_part and capstone) and shares(exit_part) and "CSE 195" in (capstone.get("notes") or "") and "ECE 118" in (capstone.get("notes") or ""))
    check("... and the capstone note is whole sentences, with no list announced that isn't there",
          capstone.get("notes", "").startswith("All computer engineering students complete one capstone sequence. CSE 195"),
          capstone.get("notes"))
    # Global Economics B.A.: "No course may satisfy more than one requirement": ECON 104, the core's
    # DC course, is also in the fourth elective's ECON 100-189, so the core's DC group doesn't share.
    program = built_program("global-economics-b-a")
    groups = {}
    for part in program["sections"]:
        if part["name"] == "Upper-Division Courses":
            labelled_groups(part["requirement"])
    core_dc = groups.get("Plus one of the following disciplinary communication (DC) courses:")
    fourth = lists_with(program, "Upper-Division Courses", "CRWN 152")
    check("Global Economics B.A.: ECON 104 is the DC course or the fourth elective, not both",
          bool(core_dc and fourth) and "ECON 104" in codes_in(core_dc) and "ECON 104" in codes_in(fourth[-1]) and not shares(core_dc))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join("data", "ucsc", "raw_courses.json"), encoding="utf-8") as f:
        ucsc_parser = build_prereqs.make_parser(json.load(f)["courses"])
    test_tidy()
    test_readings(ucsc_parser)
    test_labels(ucsc_parser)
    test_whole_courses()
    test_built_lists()
    test_not_shared()
    test_catalog_corrections()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
