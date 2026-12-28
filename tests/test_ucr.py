"""
test_ucr.py: checks on UC Riverside's prerequisite reader.

    py tests/test_ucr.py

Each case is a real catalog line whose reading went wrong once. Needs
data/ucr/raw_courses.json (from extract.py) for Riverside's subject codes.
The last check scores the reader on tests/ucr_labels.json.
"""

import importlib.util
import glob
import json
import os
import re
import sys

sys.path.insert(0, "pipeline")

from measure import without_repeats              # noqa: E402
from notation import to_notation                  # noqa: E402

# (Loaded by its path: the other campuses have a build_prereqs module too.)
_spec = importlib.util.spec_from_file_location(
    "ucr_build_prereqs", os.path.join("pipeline", "campuses", "ucr", "build_prereqs.py"))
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
    """The same answer, the way measure.py compares them."""
    return without_repeats(a) == without_repeats(b)


def test_readings(parser):
    cases = {
        # Grades and concurrency, one course at a time.
        "MATH 005C with a grade of C- or better or MATH 009C with a grade of C- or better or MATH 09HC with a grade of C- "
        "or better; MATH 010B with a grade of C- or better; MATH 110 with a grade of C- or better, may be taken "
        "concurrently; or equivalent; or consent of instructor":
            "((MATH 005C[C-] | MATH 009C[C-] | MATH 09HC[C-]) & MATH 010B[C-] & MATH 110*[C-]) | @other | @consent",
        "CS 100, CS 111, and CS 170 with grades of “C-” or better; ENGR 180W; 8 additional upper-division units "
        "in Computer Science": "CS 100[C-] & CS 111[C-] & CS 170[C-] & ENGR 180W & @other",
        "BCH 110A or BCH 110HA with a grade of “C-” or better, BIOL 102 or consent of instructor. "
        "BCH 110B or BCH 110HB is highly recommended": "(BCH 110A[C-] | BCH 110HA[C-]) & (BIOL 102 | @consent)",
        "MATH 046; ME 010 with a grade of C- or better; ME 018B with a grade of C- or better or CS 010B or MATH 031":
            "MATH 046 & ME 010[C-] & (ME 018B[C-] | CS 010B | MATH 031)",
        "a grade of “C-” or better in one of the following courses or consent of instructor: CBNS 106, PSYC 110, PSYC 129":
            "CBNS 106[C-] | PSYC 110[C-] | PSYC 129[C-] | @consent",
        "BIOL 005C with a grade of “C-” or better or BIOL 010/GEO 003 with a grade of “C-” or better":
            "BIOL 005C[C-] | BIOL 010[C-] | GEO 003[C-]",
        "CHEM 001C or CHEM 01HC; MATH 010B; one of the following: PHYS 002C or PHYS 02HC with B- or better, "
        "PHYS 041C with a C- or better":
            "(CHEM 001C | CHEM 01HC) & MATH 010B & (PHYS 002C[B-] | PHYS 02HC[B-] | PHYS 041C[C-])",
        "concurrent enrollment in WRIT 003; WRIT 001 with a grade of S or better; or placement into WRIT 003 by the "
        "University Writing Program’s Writing Placement Process (WPP)": "(WRIT 003* & WRIT 001) | @exam",
        # A lecture with its lab, or another pair.
        "CHEM 008C with a grade of C- or better, CHEM 08LC with a grade of C- or better or CHEM 08HC with a grade of C- "
        "or better, CHEM 08HLC with a grade of C- or better":
            "(CHEM 008C[C-] & CHEM 08LC[C-]) | (CHEM 08HC[C-] & CHEM 08HLC[C-])",
        "BIOL 005C, CHEM 001C or CHEM 01HC, CHEM 008B or CHEM 08HB":
            "BIOL 005C & (CHEM 001C | CHEM 01HC) & (CHEM 008B | CHEM 08HB)",
        "CHEM 001B with a grade of C- or better or CHEM 01HB with a grade of C- or better; CHEM 01LB with a grade of C- "
        "or better or CHEM 1HLB with a grade of C- or better or CHEM 002B with a grade of C- or better, CHEM 02LB with "
        "a grade of C- or better":
            "(CHEM 001B[C-] | CHEM 01HB[C-]) & (CHEM 01LB[C-] | CHEM 1HLB[C-] | (CHEM 002B[C-] & CHEM 02LB[C-]))",
        "SPN 101A, SPN 101B or SPN 109A, SPN 109B; or consent of instructor":
            "(SPN 101A & SPN 101B) | (SPN 109A & SPN 109B) | @consent",
        "One of the following: PHYS 002B or PHYS 02HB with B- or better, PHYS 040C or PHYS 040HC with a C- or better, "
        "PHYS 041B with a C- or better, or consent of instructor":
            "PHYS 002B[B-] | PHYS 02HB[B-] | PHYS 040C[C-] | PHYS 040HC[C-] | PHYS 041B[C-] | @consent",
        "BUS 133 with a grade of C- or better; 2 of the following: BUS 106, ECON 134, BUS 132":
            "BUS 133[C-] & ((BUS 106 & ECON 134) | (BUS 106 & BUS 132) | (ECON 134 & BUS 132))",
        # Conditions.
        "restricted to class level standing of junior, or senior; or consent of instructor": "@standing | @consent",
        "Restricted to class level standing of sophomore, junior, or senior; Restricted to major(s) Anthropology, "
        "Art History, History/ Administrative Studies, History/Law and Society; or consent of instructor":
            "(@standing & @restriction) | @consent",
        "sophomore, junior, or senior standing; or consent of instructor": "@standing | @consent",
        "two upper-division courses in philosophy; senior standing in Philosophy or Philosophy/Law and Society or "
        "consent of instructor": "@other & (@standing | @consent)",
        "consent of the chair of the Humanities, Arts, and Social Sciences Interdisciplinary Program": "@consent",
        "Restricted to class level standing of Junior, or Senior; Or the consent of instructor; Examines politics in "
        "African countries, with a focus on the contemporary period": "@standing | @consent",
        "MATH 005A is recommended": "-",
    }
    for text, expected in cases.items():
        got = to_notation(build_prereqs.parse(parser, text)["requires"])
        check("reading of %r" % text, same(got, expected), "got " + got)
    got = build_prereqs.parse(parser, "CS 100", "CS 100")["requires"]
    check("a course doesn't require itself", got is None, got)
    topics = build_prereqs.with_topics_courses(
        {"type": "or", "items": [{"type": "course", "code": "PHIL 030E"}, {"type": "course", "code": "PHIL 030F"}]}, {"PHIL 030"})
    check("a topics segment is its topics course", topics == {"type": "course", "code": "PHIL 030"}, topics)


# Exactly right, by (group, set), when these tests were written (out of 67
# random and 33 major per group). measure.py --campus ucr prints the current
# numbers; raise these when the reader gets better.
SCORE_FLOOR = {
    ("tuning", "random"): 67, ("tuning", "major"): 33,
    ("heldout", "random"): 67, ("heldout", "major"): 33,
    ("final", "random"): 66, ("final", "major"): 32,
}


def test_labels(parser):
    with open(os.path.join("tests", "ucr_labels.json"), encoding="utf-8") as f:
        labels = json.load(f)["courses"]
    check("ucr_labels.json has 300 courses", len(labels) == 300, len(labels))
    right = {}
    for label in labels:
        got = to_notation(build_prereqs.parse(parser, label["prereq_text"], label["code"])["requires"])
        key = (label["group"], label["set"])
        right[key] = right.get(key, 0) + same(got, label["expected"])
    for key, floor in SCORE_FLOOR.items():
        check("score %s/%s is at least %d" % (key + (floor,)), right.get(key, 0) >= floor, right.get(key, 0))


def test_hand_corrections():
    """BUS 133 gives the credit of BUS 106 and BUS 132 together, so nobody has it beside them."""
    with open(os.path.join("data", "ucr", "prereqs.json"), encoding="utf-8") as f:
        courses = {c["code"]: c for c in json.load(f)["courses"]}
    overrides = build_prereqs.read_overrides(build_prereqs.OVERRIDES)
    check("every hand correction fits the catalog's present words",
          all(fix["for_text"] == courses[code]["prereq_text"] and courses[code]["source"] == "override" for code, fix in overrides.items()))
    got = to_notation(courses["BUS 131"]["requires"])
    check("BUS 131: BUS 133, or BUS 132 with BUS 106 or ECON 134", same(got, "(BUS 132 & (BUS 106 | ECON 134)) | BUS 133"), got)
    entry = {"code": "BUS 131", "prereq_text": "other words", "requires": None}
    check("a correction isn't used for other words", build_prereqs.apply_override(entry, overrides) == "stale" and entry["requires"] is None)


def test_links():
    """Every course and program links to the catalog PDF the site names (the
    registrar once put a corrected edition under a new name, and 232 programs
    linked to a page that was gone)."""
    with open(os.path.join("site", "campus.js"), encoding="utf-8") as f:
        home = re.search(r'catalogHome: "(https://documents\.ucr\.edu/[^"]+)"', f.read()).group(1)
    with open(os.path.join("data", "ucr", "raw_courses.json"), encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    with open(os.path.join("data", "ucr", "programs", "index.json"), encoding="utf-8") as f:
        programs = json.load(f)["majors"]
    link = re.compile(re.escape(home) + r"#page=[1-9]\d{0,2}$")
    wrong = [c["code"] for c in courses if not link.match(c["url"])] + [p["name"] for p in programs if not link.match(p["source"])]
    check("every course and program links to a page of the site's catalog PDF", not wrong, wrong[:5])


def test_programs_without_subject():
    """The programs whose section has no "Subject abbreviation" line, which
    the first reading of the catalog missed."""
    with open(os.path.join("data", "ucr", "programs", "index.json"), encoding="utf-8") as f:
        names = {p["name"]: p for p in json.load(f)["majors"]}
    for name in ("Classical Studies B.A.", "Classical Studies Minor", "Languages B.A.", "Arabic Minor", "Korean Minor",
                 "Chicano Bilingual-Bicultural Studies Minor", "Marxist Studies Minor",
                 "Medical and Health Humanities Studies Minor", "Western American Studies Minor"):
        check("Riverside has the " + name, name in names)
    # Each one's page is a page its text was cut from.
    texts = {"Classical Studies B.A.": "classical-studies", "Languages B.A.": "languages", "Korean Minor": "korean-minor",
             "Marxist Studies Minor": "marxist-studies-minor", "Western American Studies Minor": "western-american-studies-minor"}
    for name, slug in texts.items():
        with open(os.path.join("data", "ucr", "program_text", slug + ".txt"), encoding="utf-8") as f:
            pages = re.findall(r"^\[page (\d+)\]$", f.read(), re.M)
        check(name + " links to the page of its text", names[name]["source"].split("#page=")[1] in pages, names[name]["source"])


MATH_005C_PROGRAMS = ["mathematics-b-s-applied-mathematics-%s" % o for o in (
    "biology-option", "chemistry-option", "economics-option", "environmental-sciences-option",
    "general-applied-math-option", "physics-option")] + [
    "mathematics-b-s-computational-mathematics", "mathematics-b-s-pure-mathematics",
    "mathematics-for-secondary-school-teachers-b-s", "mathematics-minor"]


def test_math_005c_fills_two_rows():
    """The Mathematics programs' calculus rows: "b) MATH 005C or MATH 007B or
    MATH 009B or MATH 09HB; c) MATH 005C or MATH 009C" (catalog pp. 476-477).
    One MATH 005C fills both rows (it gives the credit of 009B and 009C), so
    row c may share its course; rows a and b don't, so 005C alone still
    leaves row a open and no other course counts twice."""
    def codes(node):
        return [node["code"]] if node.get("type") == "course" else [c for i in node.get("items") or [] for c in codes(i)]
    for stem in MATH_005C_PROGRAMS:
        with open(os.path.join("data", "ucr", "programs", stem + ".json"), encoding="utf-8") as f:
            program = json.load(f)
        section = next(s for s in program["sections"] if "MATH 009C" in codes(s["requirement"]))
        rows = section["requirement"]["items"][:3]
        got = [(sorted(codes(r)), bool(r.get("may_share"))) for r in rows]
        check("Riverside %s: MATH 005C counts in calculus rows b and c, only row c is shared" % stem,
              got == [(["MATH 005B", "MATH 007A", "MATH 009A", "MATH 09HA"], False),
                      (["MATH 005C", "MATH 007B", "MATH 009B", "MATH 09HB"], False),
                      (["MATH 005C", "MATH 009C"], True)] and "MATH 005C" in rows[2].get("notes", ""), got)


def program_node(stem, section_start, *path):
    """A node of a Riverside program file: the section whose name starts
    so, then the items at `path`."""
    with open(os.path.join("data", "ucr", "programs", stem + ".json"), encoding="utf-8") as f:
        node = next(s for s in json.load(f)["sections"] if s["name"].startswith(section_start))["requirement"]
    for i in path:
        node = node["items"][i]
    return node


def test_either_or_in_unit_lists():
    """"CEE 125 or CEE 135", "EDUC 171 or EDUC 172", "BCH 110C or BCH 110HC
    or BIOL 107A" inside a list counted in units: only one of each counts
    (catalog pp. 204, 327, 384)."""
    def caps(node):
        return [sorted(limit["codes"]) for limit in node.get("limits") or [] if limit.get("most") == 1 and not limit.get("units")]
    electives = next(i for i in program_node("chemical-engineering-b-s", "Option requirements")["items"]
                     if i.get("label", "").startswith("Chemical Engineering option"))["items"][0]
    check("Riverside Chemical Engineering option: CEE 125 or CEE 135 counts once", caps(electives) == [["CEE 125", "CEE 135"]], caps(electives))
    upper = program_node("education-minor", "Requirements", 1)
    check("Riverside Education minor: EDUC 171 or 172, EDUC 177 or 178 count once",
          caps(upper) == [["EDUC 171", "EDUC 172"], ["EDUC 177", "EDUC 178"]] and
          any(limit.get("most") == 4 and limit.get("units") and limit["codes"] == ["EDUC 197"] for limit in upper["limits"]), upper.get("limits"))
    ensc = program_node("environmental-sciences-b-a-b-s", "2. Upper-division electives")
    check("Riverside Environmental Sciences: one course of each either-or entry, 16 units of ENSC/ENTX kept",
          caps(ensc) == [["BCH 100", "BCH 110A", "BCH 110HA"], ["BCH 100", "BCH 110B", "BCH 110HB"],
                         ["BCH 110C", "BCH 110HC", "BIOL 107A"], ["BIOL 102", "BIOL 121", "MCBL 121"]] and
          any(limit.get("least") == 16 and "ENSC 104" in limit["codes"] for limit in ensc["limits"]) and
          "only together with BCH 110B" in ensc["notes"], ensc.get("limits"))


def test_notes_say_no_row_or_list_entry():
    """Notes say what a student does, not "this row" or "list entries"."""
    notes = [program_node("environmental-sciences-b-a-b-s", "2. Upper-division electives").get("notes", "")]
    rows = program_node("mathematics-b-s-applied-mathematics-physics-option", "Lower-division requirements")
    notes += [item.get("notes", "") for item in rows["items"]]
    text = " ".join(notes)
    check("Riverside notes: no 'row' or 'list entries'; MATH 005C's note names what it meets",
          "list entries" not in text and "this row" not in text and "one of each" in text.lower()
          and "so it meets this requirement and the one above" in text, notes)


def test_finance_minor_two_routes():
    """Finance minor (p. 185): BUS 133 and three electives, or BUS 106, BUS 132
    and two; BUS 133 earns no credit beside the other two."""
    section = program_node("business-administration-finance-minor", "Upper-division")
    routes = []
    for route in section.get("items", []):
        routes.append(([i["code"] for i in route["items"] if i["type"] == "course"],
                       [(i["count"], len(i["items"])) for i in route["items"] if i["type"] == "choose"]))
    check("Riverside Finance minor: BUS 133 and three, or BUS 106 with BUS 132 and two",
          (section.get("type"), section.get("count"), routes) ==
          ("choose", 1, [(["BUS 133"], [(3, 12)]), (["BUS 106", "BUS 132"], [(2, 12)])]), routes)


def test_no_bare_lettered_series_heading():
    """"LWSO 175 (E-Z)" heads the lettered series (p. 452): no program lists
    LWSO 175 itself beside its lettered courses."""
    def codes(node):
        return {node.get("code")}.union(*[codes(i) for i in node.get("items", [])])
    both = []
    for path in glob.glob(os.path.join("data", "ucr", "programs", "*.json")):
        with open(path, encoding="utf-8") as f:
            sections = json.load(f).get("sections", [])
        both += [path for s in sections if "LWSO 175" in codes(s["requirement"])]
    check("Riverside: no program lists bare LWSO 175", not both, both)


def test_units_are_not_course_numbers():
    """The course reader took a course number for units: "ECON 060
    Engineering ECON 060 Engineering Economics 4" (the code printed twice)
    gave 60 units, and lines of a program's list ("PSYC 112 Neural Mechanisms
    of Animal Behavior" over "PSYC 117 ...") became entries of 117 units."""
    spec = importlib.util.spec_from_file_location("ucr_extract", os.path.join("pipeline", "campuses", "ucr", "extract.py"))
    extract = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extract)
    lines = ["ECON 060 Engineering ECON", "060 Engineering Economics 4 Lecture, 3", "hours; discussion, 1 hour."]
    got = extract.head_of(lines, 0)
    check("Riverside reader: a code printed twice is not units", got == ("ECON 060", "", "Engineering Economics", "4"), got)
    lines = ["PSYC 112 Neural Mechanisms of Animal", "Behavior", "PSYC 117 Cognitive Neuroscience of", "Memory and Conciousness"]
    got = extract.head_of(lines, 0)
    check("Riverside reader: a line of a list of courses is no entry", got is None, got)
    with open(os.path.join("data", "ucr", "raw_courses.json"), encoding="utf-8") as f:
        courses = {c["code"]: c for c in json.load(f)["courses"]}
    got = [(code, courses[code]["title"], courses[code]["units"]) for code in ("ECON 060", "PSYC 112", "ENGL 025")]
    check("Riverside ECON 060, PSYC 112 and ENGL 025 have their titles and units",
          got == [("ECON 060", "Engineering Economics", "4"), ("PSYC 112", "Neural Mechanisms of Animal Behavior", "4"),
                  ("ENGL 025", "Modern and Contemporary Lgbtqi Arts and Media", "5")], got)
    # (No Riverside course has units equal to its own number, or of three
    # digits; the largest is GRK 010, "Classical Greek: An Intensive Course", 14.)
    wrong = [c for c, info in courses.items() if any(len(u) > 2 or u == info["number"] for u in re.findall(r"\d+", info["units"]))]
    check("Riverside: no course's units are a course number", not wrong, wrong)


def test_courses_the_catalog_allows_are_in_lists():
    """Courses the catalog's words allow, which a list had left out: movement
    practice courses (at most 4 units) in Dance Making's electives, MATH 190-199
    (at most 4 units) in the Mathematics minor, the Neuroscience Core's BCH
    courses in the Third Tier, POSC 142L and 142M (inside the cap of two) in
    Political Science, ENGR 180W and STAT 155 in the Computer Science minor."""
    def codes(node):
        return [node["code"]] if node.get("type") == "course" else [c for i in node.get("items") or [] for c in codes(i)]

    def limit_of(node, code):
        return [limit for limit in node.get("limits") or [] if code in limit["codes"]]
    dance = program_node("dance-b-a-dance-making-emphasis", "Dance Making Emphasis", 0)
    check("Riverside Dance Making electives take movement practice courses, 4 units at most",
          {"DNCE 066A", "DNCE 075B", "DNCE 081"} <= set(codes(dance)) and
          [(l["most"], l.get("units")) for l in limit_of(dance, "DNCE 066A")] == [(4, True)], limit_of(dance, "DNCE 066A"))
    math = program_node("mathematics-minor", "2. Upper-division")
    check("Riverside Mathematics minor takes MATH 190-199, 4 units at most",
          {"MATH 190", "MATH 194", "MATH 197", "MATH 198I"} <= set(codes(math)) and
          [(l["most"], l.get("units")) for l in limit_of(math, "MATH 197")] == [(4, True)], limit_of(math, "MATH 197"))
    for stem in ("neuroscience-b-a", "neuroscience-b-s"):
        third = program_node(stem, "3. Upper-division", 2)
        check("Riverside %s: the Third Tier takes the Core's BCH courses" % stem,
              third["label"].startswith("Third Tier") and {"BCH 100", "BCH 100H", "BCH 110A", "BCH 110HA"} <= set(codes(third)), third["label"])
    for stem, section in (("political-science-b-a", "Upper-division"), ("political-science-law-and-society-b-a", "Political Science requirements (60 units): Upper")):
        five = program_node(stem, section, 1)
        check("Riverside %s: POSC 142L and 142M count, inside the cap of two with the 190 series" % stem,
              five["label"].startswith("b) Five") and {"POSC 142L", "POSC 142M"} <= set(codes(five)) and
              [l["most"] for l in limit_of(five, "POSC 142L")] == [2] and limit_of(five, "POSC 142L") == limit_of(five, "POSC 199"), five.get("limits"))
    electives = program_node("computer-science-minor", "Requirements", 2)
    check("Riverside Computer Science minor electives take ENGR 180W and STAT 155; at least two are CS courses",
          {"ENGR 180W", "STAT 155"} <= set(codes(electives)) and
          [l.get("least") for l in limit_of(electives, "CS 141")] == [2] and not limit_of(electives, "ENGR 180W"), electives.get("limits"))


def test_program_wide_rules_are_shown():
    """Rules of the whole program that no list can hold are in the program's
    notes: the online-unit limit of every Education, Society, and Human
    Development concentration (catalog p. 325), and the juries of the Music
    Performance Track (p. 513)."""
    def narrative(stem):
        with open(os.path.join("data", "ucr", "programs", stem + ".json"), encoding="utf-8") as f:
            return " ".join(json.load(f)["narrative"])
    for concentration in ("education-for-social-justice", "learning-and-behavioral-studies", "teaching-and-learning-with-multiple-subject"):
        stem = "education-society-and-human-development-b-a-%s-concentration" % concentration
        check("Riverside %s: the online-unit limit is in its notes" % stem,
              narrative(stem).count("No more than 50 percent of the units in the major may be completed in an online course") == 1)
    check("Riverside Music Performance Track: the juries are in its notes", "Juries are mandatory" in narrative("music-b-a-performance-track"))


def test_versions_of_one_course_count_once():
    """A course and its summer, writing or honors version ("ANTH 127 or ANTH
    127S", catalog p. 115): credit is given for one of them, so in a list of
    several courses they are one choice, and a list counted in units counts
    one of them."""
    spec = importlib.util.spec_from_file_location("ucr_build_majors", os.path.join("pipeline", "campuses", "ucr", "build_majors.py"))
    majors = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(majors)
    with open(os.path.join("data", "ucr", "raw_courses.json"), encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    versions = majors.versions_of(catalog)
    check("Riverside versions: ANTH 127S, HIST 010W, RLST 013H; not the parts of a language sequence",
          versions.get("ANTH 127") == {"ANTH 127S"} and versions.get("HIST 010") == {"HIST 010W"} and
          versions.get("RLST 013H") == {"RLST 013"} and "GER 001" not in versions and "EDUC 171" not in versions, versions.get("HIST 010"))
    course = lambda code: {"type": "course", "code": code}
    got = majors.with_versions_joined({"type": "choose", "count": 2, "items": [course("ANTH 103"), course("ANTH 127"), course("ANTH 127S")]}, versions)
    check("Riverside versions: one choice in a list of two courses",
          got["items"] == [course("ANTH 103"), {"type": "choose", "count": 1, "items": [course("ANTH 127"), course("ANTH 127S")]}], got)
    got = majors.with_versions_joined({"type": "units", "units": 8, "items": [course("TFDP 177"), course("TFDP 177S"), course("TFDP 112F")]}, versions)
    check("Riverside versions: one of them in a list counted in units",
          len(got["items"]) == 3 and got["limits"] == [{"most": 1, "codes": ["TFDP 177", "TFDP 177S"]}], got)
    minor = program_node("anthropology-minor", "Requirements", 0)
    check("Riverside Anthropology minor: ANTH 127 or 127S is one of the two cultural courses",
          {"type": "choose", "count": 1, "items": [{"type": "course", "code": "ANTH 127", "status": "active"},
                                                   {"type": "course", "code": "ANTH 127S", "status": "active"}]} in minor["items"], minor["label"])


def test_biomedical_math_grouping():
    """Biomedical Sciences d) "MATH 008B or MATH 009A, MATH 009B" (catalog
    p. 167) is (MATH 008B or 009A) and MATH 009B: MATH 008B alone is not enough."""
    def short(node):
        return node["code"] if node["type"] == "course" else [node["type"], node.get("count")] + [short(i) for i in node["items"]]
    d = next(i for i in program_node("biomedical-sciences-b-s", "Biological Sciences Core")["items"] if i.get("label") == "d)")
    check("Riverside Biomedical Sciences d): (MATH 008B or 009A) and 009B",
          short(d) == ["all", None, ["choose", 1, "MATH 008B", "MATH 009A"], "MATH 009B"], short(d))


def test_tfdp_minor_production_units():
    """Theatre, Film, and Digital Production minor: "Four (4) units from TFDP
    170, ... or TFDP 175" (catalog p. 640), courses of 1 to 4 or 5 units: 4
    units, not one course."""
    node = program_node("theatre-film-and-digital-production-minor", "Requirements", 3)
    check("Riverside TFDP minor: four units of production",
          node.get("label") == "Four units of production" and node["type"] == "units" and node["units"] == 4 and
          [i["code"] for i in node["items"]] == ["TFDP 170", "TFDP 171", "TFDP 172", "TFDP 173", "TFDP 174", "TFDP 175"], node)


def test_latin_american_minor_old_codes():
    """The Latin American Studies minor prints FVC 125, 171, 179 and 185 (catalog
    p. 448), old codes of MCS courses; no FVC course exists. The list names
    their SPN and LNST twins, which are the same courses as the MCS ones,
    and a note names the MCS codes."""
    node = program_node("latin-american-studies-minor", "Requirements")
    def codes(n):
        return [n["code"]] if n.get("type") == "course" else [c for i in n.get("items") or [] for c in codes(i)]
    with open(os.path.join("data", "ucr", "raw_courses.json"), encoding="utf-8") as f:
        same = {c["code"]: c["cross_listed"] for c in json.load(f)["courses"]}
    check("Riverside Latin American Studies minor: no FVC codes; MCS 125/171/179 are the same courses as listed ones",
          not [c for c in codes(node) if c.startswith("FVC")] and {"SPN 125", "SPN 171", "SPN 179"} <= set(codes(node)) and
          all("MCS %s" % n in same.get("SPN %s" % n, []) for n in ("125", "171", "179")) and "MCS 125" in node["notes"],
          [c for c in codes(node) if c.startswith("FVC")])


def test_japanese_mcs_134_misprint():
    """Japanese B.A.: the catalog prints "CPLT 134/GER 134/JPN 134/MCS 134"
    (p. 260), but the course listed with JPN 134 is MCS 114 (p. 261 and the
    course list); MCS 134 (Transmedia) doesn't count for Japanese literature."""
    def codes(n):
        return [n["code"]] if n.get("type") == "course" else [c for i in n.get("items") or [] for c in codes(i)]
    node = program_node("japanese-b-a", "2. Upper-division", 1)
    check("Riverside Japanese B.A.: MCS 134 is not in Japanese literature and culture; JPN 134 is",
          node["label"] == "Japanese literature and culture" and "MCS 134" not in codes(node) and "JPN 134" in codes(node) and
          "MCS 114" in node["notes"], node["label"])

def test_anthropology_concentration_units():
    """Anthropology: "At least 6 courses (24 units) in one area of
    concentration" (p. 114): the two courses in two subdisciplines (four, one
    in each, for the four field approach) come on top of the concentration's
    list, so they are counted, not only words: 24 units for the B.A., 28 for
    the B.S. (one more course in the list). Also inside Anthropology/Law and
    Society, which takes the B.A. requirements."""
    def counted(node):
        return sum(i["units"] for i in node["items"] if i["type"] == "units"), [i["type"] for i in node["items"] if i["type"] == "text"]
    names = {"archeology": "Archeology", "medical-anthropology": "Medical Anthropology",
             "black-and-black-diaspora-studies": "Black and Black Diaspora Studies", "four-field-approach": "Four field approach"}
    for degree, units in (("b-a", 24), ("b-s", 28)):
        for stem, name in names.items():
            got = counted(program_node("anthropology-%s-%s-concentration" % (degree, stem), "3. At least 6 courses"))
            check("Riverside Anthropology %s %s: the concentration counts %d units" % (degree.upper(), name, units), got == (units, []), got)
    options = program_node("anthropology-law-and-society-b-a", "1. Anthropology requirements", 2)
    for option in options["items"]:
        got = counted(option)
        check("Riverside Anthropology/Law and Society %s: the concentration counts 24 units" % option["label"], got == (24, []), got)

def test_law_and_society_two_per_department():
    """Law and Society majors: "For sections 2.d) and 2.e) combined, not more
    than two courses may be taken from the same department" (pp. 115, 155,
    ...). Lists d) and e) are one choice of five (three from d, two from e)
    so the cap holds across both: History (HISA and HISE), Political Science
    and Sociology are the departments with more than two courses in them.
    The minor's page has no such sentence."""
    d = {"ANTH 127", "ECON 119", "HISE 153", "PHIL 165", "POSC 167", "PSYC 175", "SOC 159"}
    caps = [{"HISA 120A", "HISA 120B", "HISE 123", "HISE 153"}, {"POSC 111", "POSC 166", "POSC 167", "POSC 168", "POSC 186"},
            {"SOC 147", "SOC 149", "SOC 159", "SOC 180"}]
    for stem in ("anthropology", "economics", "history", "philosophy", "political-science", "psychology", "sociology", "sociology-b-s", None):
        name = "law-and-society-b-a" if stem is None else stem.replace("-b-s", "") + "-law-and-society-" + ("b-s" if stem.endswith("-b-s") else "b-a")
        with open(os.path.join("data", "ucr", "programs", name + ".json"), encoding="utf-8") as f:
            section = next(s for s in json.load(f)["sections"] if "Law and Society" in s["name"] and "36 units" in s["name"])
        both = [i for i in section["requirement"]["items"] if i.get("count") == 5]
        limits = both[0].get("limits", []) if len(both) == 1 else []
        got = (sorted(len(l["codes"]) for l in limits if l.get("least")), [set(l["codes"]) for l in limits if l.get("most") == 2],
               {l["least"] for l in limits if set(l["codes"]) == d})
        check("Riverside %s: at most two courses from one department across d) and e)" % name, got == ([7, 12], caps, {3}), got)
    minor = program_node("law-and-society-minor", "Upper Division")
    check("Riverside Law and Society minor: its lists stay apart (no department cap on its page)",
          [i.get("count") for i in minor["items"]] == [None, 3, 2], [i.get("count") for i in minor["items"]])

def test_creative_writing_minor_languages():
    """Creative Writing minor 2.a: "Any upper-division course in English,
    Comparative Literature and Foreign Languages, or Theatre (except ...
    SPN 101A ...)" (p. 285): the exceptions name Spanish, so every foreign
    language counts, not only French, German, Russian and Spanish; the
    catalog's exceptions stay out."""
    def codes(n):
        return [n["code"]] if n.get("type") == "course" else [c for i in n.get("items") or [] for c in codes(i)]
    node = program_node("creative-writing-minor", "2. Upper-division", 0)
    have = set(codes(node))
    wanted = {"CHN 101A", "JPN 116", "ITAL 139", "ARBC 101A", "KOR 110", "LATN 107", "GRK 107", "VNM 166", "PORT 101A", "SPN 110", "FREN 132"}
    left_out = {"ENGL 101", "FREN 100", "GER 103A", "RUSN 103"}
    check("Riverside Creative Writing minor: any foreign language's upper-division course counts, the listed exceptions don't",
          node["type"] == "units" and node["units"] == 4 and wanted <= have and not (left_out & have) and "Every foreign language counts" in node["notes"],
          (sorted(wanted - have), sorted(left_out & have)))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join("data", "ucr", "raw_courses.json"), encoding="utf-8") as f:
        ucr_parser = build_prereqs.make_parser(json.load(f)["courses"])
    test_readings(ucr_parser)
    test_labels(ucr_parser)
    test_hand_corrections()
    test_links()
    test_programs_without_subject()
    test_math_005c_fills_two_rows()
    test_either_or_in_unit_lists()
    test_notes_say_no_row_or_list_entry()
    test_finance_minor_two_routes()
    test_no_bare_lettered_series_heading()
    test_units_are_not_course_numbers()
    test_courses_the_catalog_allows_are_in_lists()
    test_program_wide_rules_are_shown()
    test_versions_of_one_course_count_once()
    test_biomedical_math_grouping()
    test_tfdp_minor_production_units()
    test_latin_american_minor_old_codes()
    test_japanese_mcs_134_misprint()
    test_anthropology_concentration_units()
    test_law_and_society_two_per_department()
    test_creative_writing_minor_languages()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
