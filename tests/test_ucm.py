"""
test_ucm.py: checks on UC Merced's requisite reader and program files.

    py tests/test_ucm.py

Each case is a real catalog block whose reading went wrong once, or a kind
of line that only Merced writes. Needs data/ucm/raw_courses.json (from
extract.py) for Merced's subject codes. The last check scores the reader on
tests/ucm_labels.json.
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
    "ucm_build_prereqs", os.path.join("pipeline", "campuses", "ucm", "build_prereqs.py"))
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
        # The labeled lines: before, before or in the same semester, in the same semester.
        "Prerequisite Courses: CSE 015 and CSE 024 and (MATH 023 or MATH 023H). "
        "Prerequisite Courses with Concurrent Option: CSE 031 and (MATH 024 or MATH 041)":
            "CSE 015 & CSE 024 & (MATH 023 | MATH 023H) & CSE 031* & (MATH 024* | MATH 041*)",
        "Prerequisite Courses: (BIO 100 or BIO 012 or BIO 002) and (CHEM 010 or CHEM 010H or equivalent exam). "
        "Corequisite Courses: BIO 105": "(BIO 100 | BIO 012 | BIO 002) & (CHEM 010 | CHEM 010H | @exam) & BIO 105*",
        # Class levels, majors and consent are conditions.
        "Prerequisite Courses: (CSE 031 or EE 060) and CSE 100 and (MATH 024 OR MATH 041). "
        "Open only to the following class level(s): Senior": "(CSE 031 | EE 060) & CSE 100 & (MATH 024 | MATH 041) & @standing",
        "Prerequisite Courses: ANTH 003. Open only to following major/minor(s): Anthropology (Undergraduate)":
            "ANTH 003 & @restriction",
        "Instructor Permission Required: Yes. For Army ROTC students only": "@consent & @restriction",
        # Grades, with commas before "or".
        "Prerequisite Courses: (CHEM 002 with A- or better, or CHEM 002H with A- or better, or CHEM 010 or CHEM 010H "
        "or equivalent exam)": "CHEM 002[A-] | CHEM 002H[A-] | CHEM 010 | CHEM 010H | @exam",
        # Phrases that name no single course, whatever commas and "or"s they hold.
        "Prerequisite Courses: (WRI 010 or WRI 010H or equivalent exam) and any lower-division BIO, ECON, ENVE, ESS, "
        "POLI, or PUBP course or equivalent exam": "(WRI 010 | WRI 010H | @exam) & (@other | @exam)",
        "Prerequisite Courses: GASP 002 or GASP 076 or one course in the GASP 076 series":
            "GASP 002 | GASP 076 | @other",
        # "A or equivalent exam and (B or ...)": each exam goes with its course (BIOE 045).
        "Prerequisite Courses: CHEM 002 or equivalent exam and (MATH 021 or equivalent exam)":
            "(CHEM 002 | @exam) & (MATH 021 | @exam)",
        # Trailing sentences: advice is left out; a course line with no label counts (PHIL 126).
        "Prerequisite Courses with Concurrent Option: BIO 110. BIO 140 strongly recommended": "BIO 110*",
        "Open only to the following class level(s): Sophomore, Junior, Senior. PHIL 001 or PHIL 002":
            "@standing & (PHIL 001 | PHIL 002)",
        "Prerequisite Courses: PH 102. Students who have not completed PH 102 can enroll in CCST 113/PH 113 with "
        "permission of the instructor": "PH 102 | @consent",
        # Codes written short, glued or doubled "or"; a missing bracket.
        "Prerequisite Courses: ESS 148 or BIO 148 or ESS 170 or CE020": "ESS 148 | BIO 148 | ESS 170 | CE 020",
        "Prerequisite Courses: CSE 031 and CSE100": "CSE 031 & CSE 100",
        "Prerequisite Courses: ENGR 045 or ((PHYS 009 or PHYS 009H) and (CHEM 002 or or CHEM 002H))":
            "ENGR 045 | ((PHYS 009 | PHYS 009H) & (CHEM 002 | CHEM 002H))",
        "Prerequisite Courses: ((BIOE 002 and (PHYS 009 or PHYS 019)) or (BIO 002 and MATH 021)":
            "(BIOE 002 & (PHYS 009 | PHYS 019)) | (BIO 002 & MATH 021)",
        "Prerequisite Courses: ENVE 100 and ENVE 130, which may be taken concurrently, and ENVE 160":
            "ENVE 100 & ENVE 130* & ENVE 160",
    }
    for text, expected in cases.items():
        got = to_notation(build_prereqs.parse(parser, text)["requires"])
        check("reading of %r" % text, same(got, expected), "got " + got)
    got = build_prereqs.parse(parser, "Prerequisite Courses: CSE 100", "CSE 100")["requires"]
    check("a course doesn't require itself", got is None, got)
    # The class levels as words the planner reads for a first year.
    check("Junior, Senior is junior standing or higher",
          build_prereqs.standing_words("Junior, Senior") == "junior standing or higher")
    check("Freshman in the list sets no year", "standing" not in build_prereqs.standing_words("Freshman, Sophomore"))


# Exactly right, by (group, set), when these tests were written (out of 67
# random and 33 major per group). measure.py --campus ucm prints the current
# numbers; raise these when the reader gets better.
SCORE_FLOOR = {
    ("tuning", "random"): 67, ("tuning", "major"): 33,
    ("heldout", "random"): 67, ("heldout", "major"): 33,
    ("final", "random"): 67, ("final", "major"): 33,
}


def test_labels(parser):
    with open(os.path.join("tests", "ucm_labels.json"), encoding="utf-8") as f:
        labels = json.load(f)["courses"]
    check("ucm_labels.json has 300 courses", len(labels) == 300, len(labels))
    right = {}
    for label in labels:
        got = to_notation(build_prereqs.parse(parser, label["prereq_text"], label["code"])["requires"])
        key = (label["group"], label["set"])
        right[key] = right.get(key, 0) + same(got, label["expected"])
    for key, floor in SCORE_FLOOR.items():
        check("score %s/%s is at least %d" % (key + (floor,)), right.get(key, 0) >= floor, right.get(key, 0))


def program_rule(stem, section, label=None):
    """A rule of a built program file (data/ucm/programs/<stem>.json): the
    section's requirement, or the first rule under it whose label starts so."""
    with open(os.path.join("data", "ucm", "programs", stem + ".json"), encoding="utf-8") as f:
        sections = json.load(f)["sections"]

    def find(node):
        if (node.get("label") or "").lower().startswith(label.lower()):
            return node
        for item in node.get("items") or []:
            found = find(item)
            if found is not None:
                return found
        return None
    for s in sections:
        if s["name"] == section:
            return s["requirement"] if label is None else find(s["requirement"])
    return None


def rule_codes(node):
    """Every course code in a rule."""
    if node.get("type") == "course":
        return [node["code"]]
    return [c for item in node.get("items") or [] for c in rule_codes(item)]


def test_unit_headings():
    """Merced's headings give a list's units ("Upper Division Electives (20
    units)", "[15-16 units]": the low end). Courses of 2 or 3 units then need
    one more course, so each of these lists has the heading's units as its
    minimum."""
    cogs_ba, cogs_bs = "cognitive-science-b-a", "cognitive-science-b-s"
    dsc = "data-science-and-computing-b-s-%s-emphasis"
    mist = "management-of-innovation-sustainability-and-technology-b-a-%s-emphasis"
    elective = "Additional Upper Division Elective Requirement"
    wanted = [
        (cogs_ba, "Additional Upper Division Cognitive Science Requirement", "Additional Upper Division Cognitive Science Requirement", 16),
        (cogs_ba, elective, elective, 4),
        (cogs_bs, "Additional Upper Division Cognitive Science Requirement", "Additional Upper Division Cognitive Science Requirement", 16),
        (cogs_bs, elective, elective, 4),
        (cogs_ba + "-cognitive-neuroscience-emphasis", "Cognitive Neuroscience Emphasis Track Requirements", "Upper Division Emphasis Track Requirement", 16),
        (cogs_ba + "-cognitive-neuroscience-emphasis", "Cognitive Neuroscience Emphasis Track Requirements", elective, 4),
        (cogs_bs + "-cognitive-neuroscience-emphasis", "Cognitive Neuroscience Emphasis Track Requirements", "Fourth Emphasis Course", 4),
        (cogs_bs + "-cognitive-neuroscience-emphasis", "Cognitive Neuroscience Emphasis Track Requirements", elective, 4),
        (cogs_ba + "-language-and-culture-emphasis", "Language and Culture Emphasis Track Requirements", "Fourth Emphasis Course", 4),
        (cogs_ba + "-language-and-culture-emphasis", "Language and Culture Emphasis Track Requirements", elective, 4),
        (cogs_bs + "-language-and-culture-emphasis", "Language and Culture Emphasis Track Requirements", "Fourth Emphasis Course", 4),
        (cogs_bs + "-language-and-culture-emphasis", "Language and Culture Emphasis Track Requirements", elective, 4),
        (cogs_ba + "-computation-and-cognition-emphasis", "Computation and Cognition Emphasis Track Requirements", "Fourth Emphasis Course", 4),
        (cogs_ba + "-computation-and-cognition-emphasis", "Computation and Cognition Emphasis Track Requirements", elective, 4),
        (cogs_bs + "-computation-and-cognition-emphasis", "Computation and Cognition Emphasis Track Requirements", "Fourth Emphasis Course", 4),
        (cogs_bs + "-computation-and-cognition-emphasis", "Computation and Cognition Emphasis Track Requirements", elective, 4),
        ("communication-and-media-b-a", "Upper Division Major Requirements", "Upper Division Electives", 20),
        (mist % "custom", "Custom Emphasis Requirements", "MIST Core Elective Requirement", 15),
        (mist % "sustainability-management", "Sustainability Management Emphasis Requirements", "MIST Core Elective Requirement", 15),
        ("psychology-b-a", "Upper Division Major Requirements", "Upper Division Psychology Requirement", 8),
        ("psychology-b-a-health-psychology-emphasis", "Upper Division Major Requirements", "Upper Division Psychology Requirement", 8),
        ("psychology-b-a-social-psychology-emphasis", "Upper Division Major Requirements", "Upper Division Psychology Requirement", 8),
        ("history-b-a", "Lower Division Major Requirements", "Additional History Courses", 12),
    ] + [(dsc % e, "Upper Division Computational and Statistical Electives", "Upper Division Computational and Statistical Electives", 10)
         for e in ("applied-mathematics", "biology", "environmental-systems-science", "materials-science-and-engineering",
                   "physics", "chemistry", "custom")]
    wrong = []
    for stem, section, label, units in wanted:
        rule = program_rule(stem, section, label)
        if rule is None or rule.get("min_units") != units:
            wrong.append((stem, label, rule and rule.get("min_units")))
    check("a heading's units are the list's minimum", not wrong, wrong)


def test_courses_in_lists():
    """Courses the page offers that a list had left out: COGS 101 and 110
    ("upper division courses in Cognitive Science"), the R courses HIST 108R
    and 142R (the page's list is examples), MIST 132, ENGR 143 and 145
    ("ENGR 170 or ENGR 170L or ENGR 143 or ENGR 145"), BIO 101 in
    Neuroscience's Molecular, Cellular and System area, and BIOE 166 ("any
    other letter-graded Upper Division BIOE course")."""
    cogs = "Additional Upper Division Cognitive Science Requirement"
    wanted = [
        ("cognitive-science-b-a", cogs, cogs, ["COGS 101", "COGS 110"]),
        ("cognitive-science-b-s", cogs, cogs, ["COGS 101", "COGS 110"]),
        ("cognitive-science-minor", "Upper Division Minor Requirements", "Upper Division Minor Elective Courses", ["COGS 101", "COGS 110"]),
        ("history-b-a", "Upper Division Major Core Courses", "Research Intensive Requirement", ["HIST 108R", "HIST 142R"]),
        ("history-b-a-teaching-social-sciences-emphasis", "Upper Division Major Core Courses", "Research Intensive Requirement", ["HIST 108R", "HIST 142R"]),
        ("management-of-innovation-sustainability-and-technology-b-a-technology-management-emphasis",
         "Technology Management Emphasis Requirements", "MIST Core Elective Requirement", ["MIST 132"]),
        ("materials-science-and-engineering-b-s", "Technical Elective Requirement", None, ["ENGR 143", "ENGR 145"]),
        ("neuroscience-b-s", "Upper Division Elective Requirement", None, ["BIO 101"]),
        ("bioengineering-b-s-biomedical-instrumentation-emphasis",
         "Bioengineering Breadth Electives for the Biomedical Instrumentation Emphasis", None, ["BIOE 166"]),
    ]
    missing = []
    for stem, section, label, codes in wanted:
        rule = program_rule(stem, section, label)
        have = rule_codes(rule) if rule else []
        missing += [(stem, c) for c in codes if c not in have]
    check("a course the page offers is in its list", not missing, missing)
    # (COGS 110 is PHIL 110: one item, so it doesn't use up the one Philosophy course.)
    rule = program_rule("cognitive-science-b-a", cogs, cogs)
    twins = [i for i in rule["items"] if sorted(rule_codes(i)) == ["COGS 110", "PHIL 110"]]
    check("COGS 110 and PHIL 110 are one item of the list", len(twins) == 1 and twins[0]["type"] == "choose", twins)
    # (BIO 101 is CHEM 111: both count for the Molecular, Cellular and System area.)
    rule = program_rule("neuroscience-b-s", "Upper Division Elective Requirement")
    area = [l for l in rule.get("limits") or [] if "BIO 161" in l["codes"]]
    check("BIO 101 counts for its area of Neuroscience B.S.",
          len(area) == 1 and {"BIO 101", "CHEM 111"} <= set(area[0]["codes"]) and area[0].get("least") == 1, area)


def test_or_rows_in_units_lists():
    """In "Complete 12 units from the following course options", a row
    "PSY 130 or PSY 133 or PSY 134 or PSY 136" is one option: a units list
    counts every course of it, so each such row has a limit of one."""
    lists = [
        ("neuroscience-b-a", "Upper Division Elective Requirements"),
        ("neuroscience-b-s-neuroscience-of-human-health-and-development-emphasis",
         "Neuroscience of Human Health and Development Emphasis Requirements"),
        ("neuroscience-b-s-computational-perceptual-and-cognitive-neuroscience-emphasis",
         "Computational, Perceptual and Cognitive Neuroscience Emphasis Requirements"),
    ]
    def units_lists(node):
        if node.get("type") == "units":
            yield node
        for item in node.get("items") or []:
            yield from units_lists(item)

    unlimited = []
    for stem, section in lists:
        rows = 0
        for rule in units_lists(program_rule(stem, section)):
            most_one = [sorted(l["codes"]) for l in rule.get("limits") or [] if l.get("most") == 1 and not l.get("units")]
            for item in rule["items"]:
                if item["type"] == "choose" and item.get("count") == 1:
                    rows += 1
                    if sorted(rule_codes(item)) not in most_one:
                        unlimited.append((stem, rule_codes(item)))
        if not rows:
            unlimited.append((stem, "no or rows"))
    check("an or row of a units list counts one course", not unlimited, unlimited)


def test_limits_name_courses_of_their_list():
    """A limit is about courses of its own list. Environmental Engineering's
    "A maximum of 4 Undergraduate Research (ENGR 095 /ENGR 195) units may be
    used as technical elective units" named two courses the list didn't
    have, so they couldn't count at all. Every Merced program: a course a
    limit names is in its list, itself or under its other code."""
    import glob
    with open(os.path.join("data", "ucm", "raw_courses.json"), encoding="utf-8") as f:
        twins = {c["code"]: c.get("cross_listed") or [] for c in json.load(f)["courses"]}

    def walk(node):
        yield node
        for item in node.get("items") or []:
            yield from walk(item)

    outside = []
    for path in sorted(glob.glob(os.path.join("data", "ucm", "programs", "*.json"))):
        if path.endswith("index.json"):
            continue
        with open(path, encoding="utf-8") as f:
            sections = json.load(f)["sections"]
        for section in sections:
            for node in walk(section["requirement"]):
                have = set(rule_codes(node))
                for limit in node.get("limits") or []:
                    outside += [(os.path.basename(path), c) for c in limit["codes"]
                                if c not in have and not have & set(twins.get(c, []))]
    check("a limit names only courses of its list", not outside, outside[:10])


def test_statics_either_code():
    """Environmental Engineering: the list names CEE 057, but the page says
    "ENGR 057 and ENGR 120 are prerequisites for subsequent core courses, and
    therefore required". Both are Statics and Dynamics (4 units), and the
    11-unit heading has room for one, so either one meets the rule."""
    rule = program_rule("environmental-engineering-b-s", "Engineering Fundamentals", "Engineering Fundamentals Requirement")
    options = [i for i in rule["items"] if i["type"] == "choose"]
    check("Environmental Engineering takes CEE 057 or ENGR 057",
          rule["type"] == "all" and len(options) == 1 and options[0]["count"] == 1
          and sorted(rule_codes(options[0])) == ["CEE 057", "ENGR 057"], rule)
    check("... and still requires ENGR 120 and ENGR 155",
          {"ENGR 120", "ENGR 155"} <= {i.get("code") for i in rule["items"]}, rule)


def test_philosophy_additional_courses():
    """Philosophy B.A.: "Complete two additional upper division courses in
    Philosophy." Any upper division PHIL course counts, also one from the
    History, Core Areas or Applications lists (each course still counts
    once); PHIL 191 is required by name."""
    import re
    with open(os.path.join("data", "ucm", "raw_courses.json"), encoding="utf-8") as f:
        upper = {c["code"] for c in json.load(f)["courses"]
                 if c["code"].startswith("PHIL ") and 100 <= int(re.search(r"\d+", c["code"][5:]).group(0)) < 200}
    rule = program_rule("philosophy-b-a", "Upper Division Major Requirements", "Additional Elective Requirement")
    have = set(rule_codes(rule))
    check("Philosophy's additional electives are any upper division PHIL course",
          rule["count"] == 2 and upper - {"PHIL 191"} <= have and "PHIL 191" not in have,
          sorted(upper - {"PHIL 191"} - have))


def test_catalog_typo_his_123():
    """Liberal Studies (Social Science): the page prints "HIS 123", a code no
    course has, in Analytics of Prosperity; it is HIST 123 (CRES 123)."""
    stem = "liberal-studies-b-a-social-science-emphasis"
    rule = program_rule(stem, "Social Sciences Specializations", "Analytics of Prosperity")
    with open(os.path.join("data", "ucm", "programs", stem + ".json"), encoding="utf-8") as f:
        text = f.read()
    check("Analytics of Prosperity takes HIST 123, not HIS 123",
          "HIST 123" in rule_codes(rule) and '"HIS 123"' not in text, rule_codes(rule))


def test_nsed_constitution_note():
    """Natural Sciences Education minor with credential: the page's note on
    the US Constitution requirement is shown with Stage One (text, not
    counted)."""
    rule = program_rule("natural-sciences-education-minor-with-teaching-credential", "Stage One")
    texts = [i["text"] for i in rule["items"] if i["type"] == "text"]
    check("the NSED minor shows the US Constitution note",
          any(t.startswith("Completion of the US Constitution requirement for the California Teaching credential") for t in texts), texts)


def test_cse_175_as_cogs_125():
    """Data Science and Analytics (Behavioral Modeling Analytics): the page
    reads "CSE 175 ... or COGS 125". COGS 125 is not in the catalog's course
    list, but CSE 175's catalog entry names it as the same course, so the
    graph gives CSE 175 that other code and the planner counts a student's
    COGS 125 there (codesOf() in site/map-marks.js)."""
    with open(os.path.join("site", "data", "ucm", "data-science-and-analytics-b-a-behavioral-modeling-analytics-emphasis.json"),
              encoding="utf-8") as f:
        nodes = {n["id"]: n for n in json.load(f)["nodes"]}
    check("CSE 175 is also COGS 125 in Behavioral Modeling Analytics",
          "COGS 125" in (nodes.get("CSE 175") or {}).get("same_as", []), nodes.get("CSE 175", {}).get("same_as"))


def test_more_unit_headings():
    """The same heading units in three more lists (found beside the audit's
    rows): Media Production's "Upper Division Electives (20 units)" holds
    GASP 141A (2 units); History's "Additional History Courses Requirement
    [8 units]" and Teaching Social Sciences' "Additional History Course
    Requirement [4 units]" hold variable-unit and 2-unit HIST courses."""
    wanted = [
        ("communication-and-media-b-a-media-production-emphasis", "Upper Division Major Requirements", "Upper Division Electives", 5, 20),
        ("history-b-a", "Additional Upper Division Courses in History", "Additional History Courses", 2, 8),
        ("history-b-a-teaching-social-sciences-emphasis", "Upper Division History Elective Requirement", "Additional History Course", 1, 4),
    ]
    wrong = []
    for stem, section, label, count, units in wanted:
        rule = program_rule(stem, section, label)
        if rule is None or rule.get("count") != count or rule.get("min_units") != units:
            wrong.append((stem, label, rule and (rule.get("count"), rule.get("min_units"))))
    # (History's lower division list keeps its own 12 units.)
    lower = program_rule("history-b-a", "Lower Division Major Requirements", "Additional History Courses")
    if lower is None or lower.get("min_units") != 12:
        wrong.append(("history-b-a", "lower division", lower and lower.get("min_units")))
    check("three more lists need their heading's units", not wrong, wrong)


def test_catalog_typo_his_123_humanities():
    """Liberal Studies (Humanities and Arts): the page prints "HIS 123" in
    the Chicanx Studies upper division list too; it is HIST 123. No Merced
    program keeps the code HIS 123."""
    import glob
    rule = program_rule("liberal-studies-b-a-humanities-and-arts-emphasis", "Humanities and Arts Specializations", "Chicanx Studies")
    upper = [i for i in (rule or {}).get("items", []) if i["type"] == "choose" and i.get("count") == 4]
    check("Chicanx Studies takes HIST 123 among its four upper division courses",
          len(upper) == 1 and "HIST 123" in rule_codes(upper[0]) and len(rule_codes(upper[0])) == 25,
          upper and rule_codes(upper[0]))
    left = []
    for path in glob.glob(os.path.join("data", "ucm", "programs", "*.json")):
        with open(path, encoding="utf-8") as f:
            if '"code": "HIS 123"' in f.read():
                left.append(os.path.basename(path))
    check("no program has the code HIS 123", not left, left)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join("data", "ucm", "raw_courses.json"), encoding="utf-8") as f:
        ucm_parser = build_prereqs.make_parser(json.load(f)["courses"])
    test_readings(ucm_parser)
    test_labels(ucm_parser)
    test_unit_headings()
    test_courses_in_lists()
    test_or_rows_in_units_lists()
    test_limits_name_courses_of_their_list()
    test_statics_either_code()
    test_philosophy_additional_courses()
    test_catalog_typo_his_123()
    test_nsed_constitution_note()
    test_cse_175_as_cogs_125()
    test_more_unit_headings()
    test_catalog_typo_his_123_humanities()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
