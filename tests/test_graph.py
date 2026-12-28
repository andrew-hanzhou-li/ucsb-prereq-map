"""
test_graph.py: checks for build_graph.py.

    py tests/test_graph.py

Two kinds of tests:

1. Small made-up examples, one per rule in build_graph.py (AND takes the
   later column, OR the earlier, "concurrent" adds no quarter, loops get
   reported...). If one fails, the rule it's named after is broken.

2. Checks on the real graphs in site/data/ucsb (run build_graph.py first):
   - every arrow for a REQUIRED prerequisite points left to right
   - every arrow starts and ends at a course in the graph
   - courses you know come in the right order (MATH 3A before 3B before 4A,
     PSTAT 120A before 120B before 120C, ...)
   - Santa Barbara's hand corrections (program_overrides.json) are in them
   - every course with other codes (cross-listed) has them, on all campuses

Also here, because it needs no browser: no name is declared in two of the
site's scripts.
"""

import glob
import json
import os
import re
import sys

# build_graph.py lives in pipeline/; tell Python to look there for it.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
from build_graph import (CAMPUS_PATHS, OFFERING_OVERRIDES, ONE_CREDIT, POOL_LIMIT, SAME_COURSES, ColumnFinder,
                         add_outside_prerequisites, build_major, with_catalog_zeros,
                         collect_major_courses, describe_rule, is_upper_division, make_edges, offered_for,
                         real_cycles, sort_key, upper_division_floor, one_credit)

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, detail))


# ---------------------------------------------------------------------------
# Helpers to write small prerequisite trees by hand
# ---------------------------------------------------------------------------

def course(code, concurrent=False):
    return {"type": "course", "code": code, "concurrent": concurrent, "min_grade": None}


def AND(*items):
    return {"type": "and", "items": list(items)}


def OR(*items):
    return {"type": "or", "items": list(items)}


def condition(kind):
    return {"type": "condition", "kind": kind, "text": ""}


def columns(prereq_trees, preferred=(), floor=0):
    """Run ColumnFinder on a dict like {"B": course("A")}."""
    prereqs = {code: {"requires": tree} for code, tree in prereq_trees.items()}
    finder = ColumnFinder(prereqs, preferred=preferred, upper_division_floor=floor)
    return finder, {code: finder.of(code) for code in prereq_trees}


# ---------------------------------------------------------------------------
# 1. Rules, on made-up courses
# ---------------------------------------------------------------------------

def test_rules():
    _, col = columns({"A 1": None, "A 2": course("A 1"), "A 3": course("A 2")})
    check("chain: each course one column right of its prerequisite",
          (col["A 1"], col["A 2"], col["A 3"]) == (0, 1, 2), col)

    _, col = columns({"A 1": None, "A 2": course("A 1"), "B 1": None,
                      "C 1": AND(course("A 2"), course("B 1"))})
    check("AND: the later prerequisite decides", col["C 1"] == 2, col)

    _, col = columns({"A 1": None, "A 2": course("A 1"), "B 1": None,
                      "C 1": OR(course("A 2"), course("B 1"))})
    check("OR: the earlier alternative decides", col["C 1"] == 1, col)

    _, col = columns({"A 1": None, "A 2": course("A 1"),
                      "A 2L": course("A 2", concurrent=True)})
    check("concurrent: a lab sits in the same column as its lecture",
          col["A 2L"] == col["A 2"], col)

    _, col = columns({"A 1": None, "A 2": OR(course("A 1"), condition("consent"))})
    check("OR with 'consent of instructor': the course alternative decides",
          col["A 2"] == 1, col)

    _, col = columns({"M 1": None, "M 2": course("M 1"), "H 2": None,
                      "M 3": OR(course("M 2"), course("H 2"))}, preferred={"M 2", "M 3"})
    check("OR: an alternative in the major wins over an outside one",
          col["M 3"] == 2, col)

    _, col = columns({"X 101": None, "X 5": None}, floor=3)
    check("upper-division floor applies to course numbers 100+", col["X 101"] == 3, col)
    check("upper-division floor doesn't touch lower division", col["X 5"] == 0, col)

    finder, _ = columns({"A 1": course("A 2"), "A 2": course("A 1")})
    check("a real loop is reported", len(finder.cycles) == 1, finder.cycles)

    finder, _ = columns({"A 1": course("A 1L", concurrent=True),
                         "A 1L": course("A 1", concurrent=True)})
    check("a lecture/lab 'take together' pair is not a loop", finder.cycles == [], finder.cycles)

    edges = make_edges("C 1", AND(course("A 1"), OR(course("B 1"), course("B 2"))))
    kinds = sorted((e["from"], e["type"]) for e in edges)
    check("edges: AND gives 'required', OR gives 'alternative'",
          kinds == [("A 1", "required"), ("B 1", "alternative"), ("B 2", "alternative")], kinds)
    groups = {e["group"] for e in edges if e["type"] == "alternative"}
    check("edges: alternatives of the same OR share one group", len(groups) == 1, groups)

    edges = make_edges("A 1", AND(course("A 1"), course("B 1")))
    check("edges: a course listing itself gets no arrow",
          [e["from"] for e in edges] == ["B 1"], edges)

    edges = make_edges("C 1", OR(course("A 1"), condition("consent")))
    check("edges: 'A or consent' still makes A an alternative",
          [(e["type"], e["group"]) for e in edges] == [("alternative", "C 1/or1")], edges)
    check("edges: no prerequisite, no arrows", make_edges("C 1", None) == [])


def req_course(code, status="active"):
    return {"type": "course", "code": code, "status": status}


def test_major_rules():
    major = {"sections": [
        {"name": "Preparation", "requirement": {"type": "all", "items": [
            req_course("M 1"),
            {"type": "choose", "count": 1, "items": [req_course("M 2"), req_course("M 2H")]},
            {"type": "text", "text": "A language"},
            {"type": "course", "code": None, "status": "unresolved"}]}},
        {"name": "Upper Division", "requirement": {"type": "choose", "count": 2, "label": "Area A", "items": [
            req_course("M 2"), req_course("M 101"), req_course("M 102", "inactive")]}},
        {"name": "Electives", "requirement": {"type": "units", "units": 8, "items": [
            req_course("E %d" % n) for n in range(POOL_LIMIT + 1)]}},
    ]}
    courses, pools = collect_major_courses(major)
    roles = {code: info["role"] for code, info in courses.items()}
    check("major: 'all' makes a course required", roles.get("M 1") == "required", roles)
    check("major: a short 'choose 1' makes a choice", roles.get("M 2H") == "choice", roles)
    check("major: a 'choose 2' list is elective", roles.get("M 101") == "elective", roles)
    check("major: a course keeps its strongest role", roles.get("M 2") == "choice", roles)
    check("major: a course lists every group it's in",
          courses["M 2"]["groups"] == ["Preparation", "Upper Division: Area A"], courses["M 2"])
    check("major: status is kept", courses["M 102"]["status"] == "inactive")
    check("major: text and unresolved courses are skipped", None not in courses)
    check("major: a list longer than POOL_LIMIT becomes one pool",
          len(pools) == 1 and len(pools[0]["courses"]) == POOL_LIMIT + 1 and "E 0" not in courses, pools[:1])
    check("major: the pool says what it asks for", pools and pools[0]["rule"] == "at least 8 units", pools[:1])

    check("describe_rule", [describe_rule({"type": "choose", "count": 1}), describe_rule({"type": "choose", "count": 3}),
                            describe_rule({"type": "all"})] == ["at least 1 course", "at least 3 courses", "all"])

    prereqs = {"A 3": {"requires": AND(course("A 2"), condition("consent"))},
               "A 2": {"requires": OR(course("A 1"), course("B 1"))}}
    check("outside prerequisites: followed all the way, every alternative",
          add_outside_prerequisites(["A 3"], prereqs) == {"A 1", "A 2", "B 1"})

    check("upper division is 100 and up",
          [is_upper_division(c) for c in ["MATH 99", "MATH 100", "PSTAT 120A", "ECE 10AL", "X"]]
          == [False, True, True, False, False])
    check("sort_key puts 3A before 108A",
          sorted(["MATH 108A", "MATH 3B", "MATH 3A", "ECON 1"], key=sort_key) ==
          ["ECON 1", "MATH 3A", "MATH 3B", "MATH 108A"])

    core = {"U 101": {"role": "required", "groups": ["Upper Division"]},
            "U 102": {"role": "required", "groups": ["Upper Division"]},
            "P 120": {"role": "choice", "groups": ["Preparation"]},
            "L 1": {"role": "required", "groups": ["Preparation"]}}
    prereqs = {"U 101": {"requires": course("L 2")}, "L 2": {"requires": course("L 1")},
               "U 102": {"requires": condition("standing")}, "P 120": {"requires": course("L 1")}}
    check("upper-division floor: the earliest upper-division course in an upper-division section",
          upper_division_floor(core, prereqs) == 2, upper_division_floor(core, prereqs))
    check("upper-division floor: 0 when no upper-division course has prerequisites",
          upper_division_floor({"L 1": core["L 1"]}, prereqs) == 0)

    prereqs = {"A 1": {"requires": course("A 2")}, "A 2": {"requires": course("A 1")},
               "L 1": {"requires": course("L 1L", concurrent=True)},
               "L 1L": {"requires": course("L 1", concurrent=True)}}
    loops = real_cycles([["A 1", "A 2", "A 1"], ["A 1", "A 2", "A 1"], ["L 1", "L 1L", "L 1"]], prereqs)
    check("real_cycles: keeps real loops once, drops 'take together' pairs", loops == [["A 1", "A 2", "A 1"]], loops)

    # A lecture/lab pair where the recursion stops early: L 1L comes out in
    # column 0, and build_major's cleanup pass moves it (and Z 2 after it) right.
    # Z 2 must sort after L 1L, or computing it first would place L 1L directly.
    major = {"id": "m", "name": "M", "kind": "major", "catalog_year": "2026-27", "source": "s", "narrative": [],
             "sections": [{"name": "Prep", "requirement": {"type": "all", "items": [
                 req_course("L 1"), req_course("L 1L"), req_course("Z 2")]}}]}
    prereqs = {"L 1": {"requires": AND(course("O 2"), course("L 1L", concurrent=True))},
               "L 1L": {"requires": course("L 1", concurrent=True)},
               "O 2": {"requires": course("O 1")},
               "Z 2": {"requires": course("L 1L")}}
    graph = build_major(major, prereqs, {"L 1": {"title": "Lecture", "units": "4"}})
    nodes = {n["id"]: n for n in graph["nodes"]}
    check("build_major: courses in number order, outside prerequisites added",
          [n["id"] for n in graph["nodes"]] == ["L 1", "L 1L", "O 1", "O 2", "Z 2"], list(nodes))
    check("build_major: the cleanup pass puts a lab level with its lecture",
          {code: n["column"] for code, n in nodes.items()} == {"O 1": 0, "O 2": 1, "L 1": 2, "L 1L": 2, "Z 2": 3},
          {code: n["column"] for code, n in nodes.items()})
    check("build_major: outside courses are prerequisites; unknown ones are marked",
          (nodes["O 1"]["role"], nodes["O 1"]["status"], nodes["L 1"]["title"]) ==
          ("prerequisite", "not_in_catalog", "Lecture"), nodes["O 1"])
    check("build_major: stats", graph["stats"] == {"courses_in_major": 3, "outside_prerequisites": 2, "edges": 5,
                                                   "columns": 4, "upper_division_floor": 0}, graph["stats"])
    check("build_major: a lecture/lab pair is not a loop", graph["loops"] == [], graph["loops"])


def test_offered():
    check("offered: the catalog field", offered_for("X 1", {"offered": ["Fall"]}) == ["Fall"])
    check("offered: 'Quarters usually offered' in the comments",
          offered_for("X 1", {"comments": "Quarters usually offered: Winter, Fall."}) == ["Fall", "Winter"])
    check("offered: 'summer only' in the description",
          offered_for("X 1", {"description": "A field course. Summer session only."}) == ["Summer"])
    check("offered: 'Offered every spring'",
          offered_for("X 1", {"description": "Offered every spring quarter."}) == ["Spring"])
    check("offered: nothing said means an empty list", offered_for("X 1", {}) == [])
    OFFERING_OVERRIDES["X 1"] = {"offered": ["Winter"]}
    try:
        check("offered: a hand correction wins", offered_for("X 1", {"offered": ["Fall"]}) == ["Winter"])
    finally:
        del OFFERING_OVERRIDES["X 1"]


# ---------------------------------------------------------------------------
# 2. The real graphs
# ---------------------------------------------------------------------------

# Course chains that must run left to right, per campus (UCSB and UCSD both
# have an economics-ba, with different courses).
KNOWN_ORDER = {"ucsb": {
    "economics-ba": [
        ["ECON 1", "ECON 2", "ECON 10A", "ECON 100B", "ECON 100C"],
        ["MATH 3A", "MATH 3B"],
        ["ECON 140A", "ECON 140B"],
    ],
    "statistics-and-data-science-bs": [
        ["MATH 3A", "MATH 3B", "MATH 4A", "MATH 6A"],
        ["PSTAT 120A", "PSTAT 120B", "PSTAT 120C"],
        ["PSTAT 120B", "PSTAT 126", "PSTAT 131"],
        ["CMPSC 8", "CMPSC 9"],
    ],
    "computer-engineering-bs": [
        ["PHYS 7A", "PHYS 7B", "PHYS 7C", "PHYS 7D"],
        ["ECE 10A", "ECE 10B", "ECE 10C"],
        ["ECE 189A", "ECE 189B", "ECE 189C"],
        ["CMPSC 16", "CMPSC 24", "CMPSC 32"],
    ],
}, "ucsd": {
    # department maps
    "computer-science-and-engineering": [["CSE 11", "CSE 12", "CSE 100"], ["CSE 20", "CSE 21", "CSE 101"]],
    "mathematics": [["MATH 20A", "MATH 20B", "MATH 20C"]],
    # majors
    "computer-science-bs": [["CSE 11", "CSE 12", "CSE 100"], ["MATH 20A", "MATH 20B", "MATH 20C"]],
    "mathematics-bs": [["MATH 20A", "MATH 20B", "MATH 20C"], ["MATH 100A", "MATH 100B"]],
    "economics-ba": [["ECON 1", "ECON 3"], ["ECON 100A", "ECON 100B"]],
}}

# Courses a student can start with: a placement exam lets them in, so the
# precalculus chain shown beside them mustn't push them to a later step.
FIRST_STEP = {"ucsd": {"mathematics-bs": ["MATH 20A", "MATH 18"], "computer-science-bs": ["MATH 20A"]},
              "ucsb": {"music-studies-ba": ["MUS 5A"]}}

SAME_COLUMN = {"ucsb": {
    "computer-engineering-bs": [("ECE 10A", "ECE 10AL"), ("ECE 10B", "ECE 10BL"), ("ECE 10C", "ECE 10CL")],
}}


def test_real_graphs(campus):
    files = [f for f in glob.glob(os.path.join("site", "data", campus, "*.json"))
             if not f.endswith(("majors.json", "credit.json", "course-index.json", "requirements.json", "ge.json", "past-grades.json"))]   # not program graphs
    check("site/data/%s has graphs (run build_graph.py first)" % campus, len(files) > 0)

    for path in files:
        name = os.path.basename(path)
        with open(path, encoding="utf-8") as f:
            graph = json.load(f)
        column = {n["id"]: n["column"] for n in graph["nodes"]}
        check("%s: node ids are unique" % name, len(column) == len(graph["nodes"]))
        for edge in graph["edges"]:
            ends_ok = edge["from"] in column and edge["to"] in column
            check("%s: arrow %s -> %s ends at courses in the graph" % (name, edge["from"], edge["to"]), ends_ok)
            if not ends_ok or edge["type"] != "required":
                continue
            before, after = column[edge["from"]], column[edge["to"]]
            forward = before <= after if edge["concurrent"] else before < after
            check("%s: required arrow %s (col %d) -> %s (col %d) points right"
                  % (name, edge["from"], before, edge["to"], after), forward)
        check("%s: no prerequisite loops" % name, graph["loops"] == [], graph["loops"])

        stem = name[:-5]
        for chain in KNOWN_ORDER.get(campus, {}).get(stem, []):
            cols = [column.get(code) for code in chain]
            in_order = None not in cols and all(a < b for a, b in zip(cols, cols[1:]))
            check("%s: %s in increasing columns" % (stem, " < ".join(chain)), in_order, cols)
        for code in FIRST_STEP.get(campus, {}).get(stem, []):
            check("%s: %s is in the first step" % (stem, code), column.get(code) == 0, column.get(code))
        for a, b in SAME_COLUMN.get(campus, {}).get(stem, []):
            check("%s: %s and its lab %s share a column" % (stem, a, b), column.get(a) == column.get(b))


def test_condition_text(path):
    """Every condition has the catalog's words, so the site never shows a
    blank item (IMPROVEMENTS.md item 14). Hand corrections in overrides.json
    give them as @other{...}."""
    with open(path, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    empty = []

    def walk(node, code):
        if not node:
            return
        if node["type"] == "condition" and not (node.get("text") or "").strip():
            empty.append(code)
        for item in node.get("items", []):
            walk(item, code)

    for course in courses:
        walk(course.get("requires"), course["code"])
    check("no condition with empty text in %s" % path, not empty, sorted(set(empty))[:10])


def test_requirement_index():
    """site/data/<campus>/requirements.json and site/data/campuses.json
    (build_reqindex.py) must match the program graphs: run
    build_reqindex.py after build_graph.py."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
    import build_reqindex
    with open(os.path.join(build_reqindex.DATA, "campuses.json"), encoding="utf-8") as f:
        table = json.load(f)
    for campus in build_reqindex.CAMPUSES:
        index = build_reqindex.build_index(campus)
        with open(os.path.join(build_reqindex.DATA, campus, "requirements.json"), encoding="utf-8") as f:
            saved = json.load(f)
        check("requirements.json is current for %s (run build_reqindex.py)" % campus, saved == index)
        check("campuses.json is current for %s (run build_reqindex.py)" % campus,
              table.get(campus) == build_reqindex.summary(index))
    # The short form keeps choices: UCSB Economics has a "one of" somewhere.
    econ = [p for p in build_reqindex.build_index("ucsb")["programs"] if p["file"] == "economics-ba.json"][0]
    check("requirements.json keeps choices", '"c":' in json.dumps(econ["req"], separators=(",", ":")))


def test_ge_files():
    """site/data/<campus>/ge.json (build_ge.py) must match its rules, and
    every area a rule names must have courses."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
    import build_ge
    for campus in build_ge.campuses_with_rules():
        with open(os.path.join(build_ge.GE_DATA, campus + "_rules.json"), encoding="utf-8") as f:
            rules = json.load(f)
        with open(os.path.join(build_ge.SITE_DATA, campus, "ge.json"), encoding="utf-8") as f:
            ge = json.load(f)
        check("ge.json is current for %s (run build_ge.py)" % campus, ge["systems"] == rules["systems"])
        keys = {k for row in ge["courses"].values() for k in row[0]}
        for system in rules["systems"]:
            for group in system["groups"]:
                for area in group["areas"]:
                    check("GE area %s of %s %s has courses" % (area["key"], campus, system["id"]),
                          any(t in keys for t in area.get("tags") or [area["key"]]))
    check("UCSB GE: ANTH 2 is Area D and World Cultures",
          ge_row("ucsb", "ANTH 2") and set(ge_row("ucsb", "ANTH 2")[0]) == {"D", "NWC"})


def test_past_grades_files():
    """site/data/<campus>/past-grades.json (build_past_grades.py): every
    campus that CAMPUS_DETAILS marks pastGrades has one, its courses are in
    the catalog, and nothing under the 10-grade minimum is written."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
    import build_past_grades
    with open(os.path.join("site", "campus.js"), encoding="utf-8") as f:
        details = f.read().split("const CAMPUS_DETAILS", 1)[1]
    for campus in ("ucsb", "uci"):
        block = details.split("\n  %s: {" % campus, 1)[1].split("\n  },", 1)[0]
        check("campus.js marks %s pastGrades" % campus, "pastGrades: true" in block)
        with open(os.path.join("site", "data", campus, "past-grades.json"), encoding="utf-8") as f:
            data = json.load(f)
        codes = build_past_grades.catalog_codes(campus)
        rows = data["courses"]
        check("%s past grades: over 2000 courses" % campus, len(rows) > 2000, len(rows))
        check("%s past grades: five academic years" % campus,
              len(data["terms"]) <= 20 and data["terms"][0] == data["from"] and data["terms"][-1] == data["to"], data["terms"])
        bad = [code for code, row in rows.items()
               if code not in codes or row[0] < build_past_grades.MIN_GRADES or sum(row[2]) != row[0]
               or not 0 <= row[1] <= 4 or not 0 <= row[3] < len(data["terms"])
               or any(p[1] < build_past_grades.MIN_GRADES or not 0 <= p[2] <= 4 for p in row[4])]
        check("%s past grades: catalog codes, counts add up, 10 or more grades" % campus, not bad, bad[:5])
        named = [p[0] for row in rows.values() for p in row[4]]
        check("%s past grades: no STAFF instructors" % campus, not [n for n in named if n.upper().startswith("STAFF")])
    check("tidy_name: 'DEAN C W' -> 'Dean, C. W.'", build_past_grades.tidy_name("DEAN C W") == "Dean, C. W.")
    check("tidy_name: \"D'ANCA, C.\" -> \"D'Anca, C.\"", build_past_grades.tidy_name("D'ANCA, C.") == "D'Anca, C.")
    check("term names: Fall 2021 starts the academic year with Winter 2022",
          build_past_grades.term_name(build_past_grades.term_order("Winter", 2022)) == "Winter 2022" and
          build_past_grades.term_order("Winter", 2022) == build_past_grades.term_order("Fall", 2021) + 1)


def ge_row(campus, code):
    with open(os.path.join("site", "data", campus, "ge.json"), encoding="utf-8") as f:
        return json.load(f)["courses"].get(code)


# ---------------------------------------------------------------------------
# Santa Barbara's hand corrections (data/program_overrides.json)
# ---------------------------------------------------------------------------
# The catalog states some rules only in words, and a correction adds each of
# them. If one is lost (the catalog changed a rule's id), the site would call
# a requirement finished that isn't.

# What the site must ask for: program, the rule's id in the catalog, and the
# rule in a few words (see in_short).
CORRECTED_RULES = [
    # Mathematics: 2A and 2B, not one of them.
    ("mathematics-bs", "CRzo6LTg", "all"),
    ("mathematics-ba", "HnVLxtGz", "all"),
    ("mathematics-minor", "OVxYNXk2", "all"),
    ("mathematics-for-high-school-teaching-minor", "sCLCUTlu", "all"),
    # Units, and limits inside a list.
    ("political-science-ba", "D3Anbiq6", "all: choose 3, all"),
    ("computer-science-bs", "uTi3hqSv", "choose 14 (least 7, most 1)"),
    ("artificial-intelligence-bs", "fojqiY0Q", "choose 9 (most 1)"),
    ("psychological-brain-sciences-bs", "kZfnMTAk", "units 16 (most 12 units, most 8 units)"),
    ("actuarial-science-bs", "sq263rXN", "units 8"),
    ("actuarial-science-bs", "hNCaHO5F", "units 4"),
    # "Two courses ..., including at least two laboratory courses".
    ("physiology-bs", "BsJniSOK", "choose 2 (least 2)"),
    # "40 UD units are required, at least 28 of which must be in Mathematics".
    ("mathematics-ba", "JZDfKO0E", "all: all, choose 3, units 12, units 40 (least 28 units)"),
    # "Ten units from at least two of the following courses: Theater 122, 123, 124, 125. Eight additional units ...".
    ("theater-ba", "nl0gr3jW", "units 18 (least 10 units, least 2)"),
    ("communication-ba", "ChtyZ6ug", "units 40 (most 8 units, most 16 units, most 12 units, most 8 units)"),
    ("electrical-engineering-bs", "GttsdMau", "units 36 (most 4 units, most 1)"),
    ("mechanical-engineering-bs", "GKROlYLA", "all: choose 1, choose 1"),
    ("mechanical-engineering-bs", "uRpwLE1N", "units 9 (most 4 units, most 1)"),
    # Biology: "electives to bring the total to 48 units".
    ("biological-sciences-bs", "x7rWppbU", "all: choose 1"),
    ("biological-sciences-ba", "INJxNOR0", "all: choose 1"),
    ("aquatic-biology-bs", "jTRzrbBy", "all: choose 1"),
    ("ecology-and-evolution-ba", "CodZY2Il", "all: choose 1, choose 1, choose 1"),
    ("ecology-and-evolution-ba", "K8o8apC2", "all: choose 1"),
    ("ecology-and-evolution-bs", "A9EiSAy5", "all: choose 1, choose 1, choose 1"),
    ("ecology-and-evolution-bs", "SGaIYE23", "all: choose 1"),
    ("zoology-bs", "imKmcNlk", "all: choose 1"),
    # Other lists that asked for one course where the catalog asks for units.
    ("chemistry-ba", "W5KRtTGl", "units 3"),
    ("chemistry-bs", "Tzx6GiZQ", "units 12"),
    ("linguistics-ba", "SipzaeZ1", "choose 5 (most 4 units)"),
    ("linguistics-ba-language-and-speech-technologies-emphasis", "WJRFk911", "units 11 (most 4 units)"),
    ("linguistics-ba-speech-language-sciences-and-disorders-emphasis", "Da0hyd5I", "choose 3 (most 4 units)"),
    ("language-speech-technologies-minor", "W8LJoHa9", "units 3"),
    ("classics-ba-ancient-greek-and-roman-philosophy-emphasis", "X5Q98aqu", "units 12"),
    ("french-ba", "igbqTL1g", "units 14"),
    ("environmental-studies-bs", "NHOvLtNg", "units 12 (most 8 units, most 4 units, most 4 units, most 4 units, most 4 units)"),
    ("environmental-studies-ba", "xIuyj07O", "units 28 (most 8 units, most 4 units, most 4 units, most 4 units, most 4 units)"),
    ("applied-psychology-minor", "QtPndTTR", "units 12 (most 4 units)"),
    ("educational-studies-minor", "zDSh9L3y", "all: choose 1"),
    ("black-studies-ba", "KnfLBDM0", "units 20 (most 4 units)"),
    ("history-of-policy-law-and-governance-ba", "bwONV6Bt", "units 36"),
    # Courses from several areas.
    ("sociology-ba", "vzTcaQCk", "choose 1"),
    ("medieval-studies-ba", "yY0KljwZ", "all: choose 3, choose 2"),
    ("medieval-studies-ba", "LGkLsXCy", "all: choose 2, choose 2"),
    ("medieval-studies-minor", "L6wTtB7R", "choose 3"),
    ("medieval-studies-minor", "piuc24GP", "choose 2"),
    ("religious-studies-ba", "U7GWBG0j", "choose 2"),
    ("religious-studies-ba", "TkDgd5mw", "choose 1"),
    ("religious-studies-minor", "jlgnSDAf", "choose 2"),
    ("history-ba", "mUyl0qtP", "choose 4"),
    ("history-ba", "IV5SI2SX", "all: units 36, all"),
    ("childhood-and-youth-studies-minor", "AoULDXe2", "all: choose 2, choose 1"),
    ("geography-ba-geographic-information-science-emphasis", "YV6kCVjs", "choose 1"),
    ("geography-ba-geographic-information-science-emphasis", "dUTmtJRd", "units 4"),
    ("geography-ba", "GXMXK5AH", "units 4"),
    ("geography-ba", "dTi63k67", "units 12"),
    ("latin-american-and-iberian-studies-ba", "ZFjcfpZk", "choose 1"),
    ("latin-american-iberian-studies-minor", "w8b2bDI5",
     "all: units 20 (least 1, least 1, least 1), choose 1, choose 1, choose 1"),
    ("chicana-and-chicano-studies-minor", "wj0dXRLN", "choose 1"),
    ("jewish-studies-minor", "B21p26BK", "choose 1"),
    # A choice between two rules in words: nothing in it to plan.
    ("linguistics-ba", "ZGkMlquL", "text"),
    ("spanish-ba", "q5plI2h7", "choose 4"),
    ("global-studies-ba", "P40t0YMP", "all: choose 2"),
    ("global-studies-ba", "vHBI6lCy", "choose 1: all, all"),
    # Lists that lacked courses the catalog's words allow.
    ("environmental-humanities-minor", "ODHfseUx", "units 20 (least 3, least 1)"),
    # Mathematics BA, and minors with two options.
    ("mathematics-ba", "x46WIpe6", "units 12 (least 8 units)"),
    ("philosophy-ba", "yQF5PNPt", "units 20 (most 12 units)"),
    ("philosophy-ba", "erjyJZSt", "units 20 (most 12 units)"),
    ("iranian-studies-minor", "hIhDmQ61", "units 20 (least 1)"),
    ("english-minor", "MtP8TVH7", "all: units 20 (least 1, least 1), choose 1, choose 1"),
    # Whole lists marked "complete all" where the words say to pick from them.
    ("american-indian-and-indigenous-studies-minor", "j7V5WhTl",
     "units 20 (most 16 units, most 16 units, most 16 units, most 16 units, most 16 units)"),
    ("history-of-art-architecture-minor", "acAyXBvE", "choose 1"),
    ("history-of-art-architecture-minor", "hiluDKo3", "choose 1"),
    ("dance-ba", "n7Sh55fB", "all: choose 1"),
    ("earth-science-bs-geobiology-paleobiology-emphasis", "JCENVyKT", "all: all, all, choose 1"),
    ("classics-ba-greek-and-roman-culture-emphasis", "CHEMwjGV", "choose 5 (least 3, most 3, most 4, most 4, most 4, most 4)"),
    # "With at least ..." and "no more than ...".
    ("linguistics-ba-german-emphasis", "BZQNlVdx", "units 12 (most 4 units)"),
    ("linguistics-ba-slavic-emphasis", "sw8WgrH6", "units 12 (most 4 units)"),
    ("linguistics-ba-spanish-emphasis", "nTgAGL9E", "units 12 (most 4 units)"),
    ("film-and-media-studies-ba", "udZuRV1g", "all: units 4, units 8, choose 1"),
    ("architecture-urban-history-minor", "G7UcEtcu", "units 20 (least 12 units)"),
    ("museum-studies-minor", "AvVOoBIz", "units 16 (least 2)"),
    ("history-of-art-and-architecture-ba-museum-studies-emphasis", "GKj698a2", "units 4"),
    ("history-of-art-and-architecture-ba-museum-studies-emphasis", "hWXHFVPK", "choose 1"),
    ("history-of-art-and-architecture-ba-museum-studies-emphasis", "Wx01s29H", "units 20 (least 3)"),
    ("history-of-art-and-architecture-ba-architecture-and-environment-emphasis", "SG7lcPUX", "choose 3 (least 1)"),
    ("legal-humanities-minor", "O5UBwEI4", "units 20 (most 16 units, most 16 units, most 1)"),
    ("labor-studies-minor", "kwonnbbu", "choose 4 (most 3, most 3, most 3, most 3)"),
    ("chemical-engineering-bs", "IduScaJQ", "units 15 (least 9 units, most 3 units)"),
    ("astronomy-and-planetary-science-minor", "TvcYZzyF", "units 10 (most 5 units)"),
    ("biopsychology-bs", "lF1lsTE1", "choose 6 (most 3)"),
    ("music-minor", "RNiHTL4c", "units 18 (most 6 units)"),
    ("biochemistry-bs", "euAfQhUG", "units 5 (most 1)"),
    ("earth-science-bs-geophysics-emphasis", "v60p7TDq", "units 10 (least 1)"),
    # A course and its online version, printed as both required.
    ("geography-ba", "C8n4xQp8", "all: course, course, course, choose 1"),
]

# Courses a program's notes say don't count.
RULED_OUT = {
    "statistical-science-minor": ["PSTAT 182T", "PSTAT 188", "PSTAT 190", "PSTAT 193"],
    "mathematics-bs": ["MATH 193", "PSTAT 188", "PSTAT 190", "PSTAT 193"],
    "mathematics-ba": ["MATH 193", "PSTAT 188", "PSTAT 190", "PSTAT 193"],
    "applied-mathematics-bs": ["MATH 193", "PSTAT 188", "PSTAT 190", "PSTAT 193"],
    "mathematics-minor": ["MATH 193"],
    "biological-sciences-bs": ["EEMB 184", "MCDB 184", "MCDB 194MP"],
    "biological-sciences-ba": ["EEMB 184", "MCDB 184", "MCDB 194MP"],
    "aquatic-biology-bs": ["EEMB 184", "MCDB 184"],
    "ecology-and-evolution-ba": ["EEMB 184"],
    "ecology-and-evolution-bs": ["EEMB 184"],
    "physiology-bs": ["EEMB 184", "MCDB 184"],
    "zoology-bs": ["EEMB 184"],
    "chemistry-ba": ["CHEM 192", "CHEM 199"],
    "chemistry-bs": ["CHEM 192", "CHEM 199"],
    "chemistry-minor": ["CHEM 192", "CHEM 199"],
    "linguistics-minor": ["LING 191", "LING 192"],
    "history-ba": ["HIST 174Q", "HIST 196SJ"],
    "history-minor": ["HIST 174Q", "HIST 196SJ"],
    "economics-ba": ["ECON 199RA"],
    "economics-and-accounting-ba": ["ECON 199RA"],
    "comparative-literature-ba-interdisciplinary-emphasis": ["C LIT 193"],
    "comparative-literature-minor": ["C LIT 193"],
    "sociocultural-linguistics-minor": ["LING 191", "LING 192"],
    "chicana-and-chicano-studies-ba": ["CH ST 197HA", "CH ST 197HB", "CH ST 197HC"],
}

# Courses that a list lacked though its words allow them: program, rule, one of them.
ADDED = [
    ("electrical-engineering-bs", "GttsdMau", "ECE 194C"),
    ("actuarial-science-bs", "hNCaHO5F", "PSTAT 115"),
    ("earth-science-ba", "TLABfPJN", "EARTH 100"),
    ("economics-ba", "VGj1frfe", "ECON 100C"),
    ("statistics-and-data-science-bs", "OvP4tizc", "PSTAT 100"),
    ("statistics-and-data-science-ba", "su5zPStZ", "PSTAT 100"),
    ("history-of-art-and-architecture-ba-architecture-and-environment-emphasis", "auLPSkiB", "ANTH 117"),
    ("mathematics-ba", "p8YYntMc", "MATH 147B"),
    ("mathematics-ba", "p8YYntMc", "MATH 117"),
    ("english-minor", "iEZDHqdS", "ENGL 10"),
    ("classics-ba-ancient-greek-and-roman-philosophy-emphasis", "X5Q98aqu", "GREEK 110"),
    ("classics-ba-ancient-greek-and-roman-philosophy-emphasis", "X5Q98aqu", "LATIN 102"),
    # Courses newer than the catalog's copy of a list, which its rule takes.
    ("anthropology-ba", "oQQ8ule5", "ANTH 104AH"),
    ("anthropology-ba-biological-emphasis", "Ez7xsLEM", "ANTH 119R"),
    ("professional-writing-minor", "JJAScDXO", "WRIT 105AI"),
    ("professional-writing-minor", "JJAScDXO", "WRIT 105DS"),
    ("russian-and-east-european-studies-ba", "vEiorVS6", "SLAV 175C"),
    ("russian-minor", "vOgB7jKR", "SLAV 183"),
    ("english-minor", "MtP8TVH7", "ENGL 134RN"),
    ("history-ba", "VmGABvol", "HIST 110R"),
    # "Any upper division History course with the letter R": the catalog's list stops at 189.
    ("history-ba", "VmGABvol", "HIST 192R"),
    ("history-of-policy-law-and-governance-ba", "MSDw4ixb", "HIST 192R"),
    # Topics series a note names ("- 171AA-ZZ", "PORT 128AA-ZZ", "MUS A34 through A70AA-ZZ").
    ("asian-american-studies-minor", "yBCvO2kB", "AS AM 171BB"),
    ("asian-american-studies-minor", "x9wje3Hj", "AS AM 170"),
    ("global-studies-ba", "kciAVKUT", "PORT 128"),
    ("music-studies-ba", "ddOw0CsX", "MUS A 34"),
    ("music-studies-ba", "ddOw0CsX", "MUS A 70T"),
    # Courses a list's own words name ("FEMST 70 also qualifies").
    ("chicana-and-chicano-studies-ba", "q3R6VCaX", "WRIT 109CS"),
    ("feminist-studies-ba", "a9g6fXx6", "FEMST 70"),
    ("feminist-studies-minor", "MUjrEsue", "FEMST 70"),
    ("feminist-studies-minor", "tHX5B1wn", "FEMST 147Q"),
    ("music-bm-composition-emphasis", "FxEpGZfE", "MUS 109LD"),
    ("music-bm-composition-emphasis", "wrbr3xHg", "MUS 4C"),
    ("spanish-minor", "zJPE5ZNN", "SPAN 133E"),
    ("theater-minor", "eWwPT1an", "THTR 180G"),
    ("political-science-ba", "q5Eh7buk", "POL S 158"),
    ("political-science-ba", "q5Eh7buk", "POL SW 157"),
    ("portuguese-ba", "TAegytII", "SPAN 149E"),
    # "From C above, or the following" and "from Area B above or from the additional list".
    ("biochemistry-bs", "euAfQhUG", "CHEM 141"),
    ("feminist-studies-ba", "aPb1X3VS", "FEMST 120"),
    # Electives from other departments that the words name.
    ("earth-science-bs-geophysics-emphasis", "v60p7TDq", "MATH 104A"),
    ("earth-science-bs-geophysics-emphasis", "v60p7TDq", "ECE 130A"),
    ("physics-ba", "v5sqvmOd", "ME 151A"),
    ("physics-ba", "v5sqvmOd", "GEOG 115A"),
    # A course the catalog names only by an internal ID it can't resolve.
    ("theater-ba", "nl0gr3jW", "THTR 135"),
    ("theater-production-and-design-minor", "GRNIbT09", "THTR 135"),
    # "Or any courses from area B ... not used in that area".
    ("language-culture-and-society-ba", "xvkTDAHb", "LING 129"),
]

# Rules the plan can't check, told in the list's notes (program, rule, words).
NOTED = [
    ("zoology-bs", "imKmcNlk", "EARTH 121 and MCDB 101A count toward the 48 units only when they fill area A"),
    ("latin-american-iberian-studies-minor", "w8b2bDI5", "LAIS 100 and 100S count toward the 20 units only as your list A course"),
]

# "At least 14 courses and at least 56 units": the units too (program, rule, units).
MIN_UNITS = [
    ("computer-science-bs", "uTi3hqSv", 56),
]

# "At least 6 of the following" ensembles, where a list of six means six quarters,
# not every ensemble once: a count larger than the list (program, rule, count).
REPEATED = [
    ("music-bm-percussion-emphasis", "sgDyhyek", 6),
]

# Two concentrations or plans, of which a student takes one.
ONE_OF_SECTIONS = [
    ("mathematics-ba", "UPPER-DIVISION MAJOR - one concentration"),
    ("philosophy-ba", "Upper-Division Major - one concentration"),
    ("iranian-studies-minor", "One option"),
    ("english-minor", "UPPER-DIVISION - one plan"),
]

# Electives "to bring the total to N units". How many units that leaves depends
# on the student's other courses, so there are two ways: units of electives,
# or N units over all the lists of the section: (program, units of electives, N).
ELECTIVES_TO_TOTAL = [
    ("biological-sciences-bs", 17, 48),
    ("biological-sciences-ba", 16, 36),
    ("aquatic-biology-bs", 8, 48),
    ("ecology-and-evolution-ba", 9, 48),
    ("ecology-and-evolution-bs", 9, 48),
    ("physiology-bs", 4, 48),
    ("zoology-bs", 3, 48),
    ("dance-ba", 6, 36),
    ("earth-science-ba", 20, 45),
    ("earth-science-bs-geobiology-paleobiology-emphasis", 14, 54),
    ("earth-science-bs-geobiology-paleobiology-emphasis", 16, 54),
    ("political-science-ba", 28, 40),
    ("educational-studies-minor", 5, 23),
]

ELECTIVES_OUTSIDE_AREAS = ["ecology-and-evolution-ba", "ecology-and-evolution-bs"]

# A minor of N units in all with a course from each of its lists: one list for
# the units, which asks for a course of each: (program, N, how many lists).
UNITS_IN_ALL = [
    ("english-minor", 20, 2),
    ("latin-american-iberian-studies-minor", 20, 3),
]


def in_short(node):
    """A requirement in a few words: "units 28 (most 4 units)"."""
    words = node["type"]
    if node["type"] in ("choose", "units"):
        words += " %d" % node["count" if node["type"] == "choose" else "units"]
    limits = ["%s %d%s" % (kind, limit[kind], " units" if limit.get("units") else "")
              for limit in node.get("limits", []) for kind in ("most", "least") if kind in limit]
    return words + (" (%s)" % ", ".join(limits) if limits else "")


def test_ucsb_corrections():
    def read(program):
        with open(os.path.join("site", "data", "ucsb", program + ".json"), encoding="utf-8") as f:
            return json.load(f)["major"]["sections"]

    def nodes(node):
        yield node
        for item in node.get("items", []):
            yield from nodes(item)

    def codes(node):
        return {part["code"] for part in nodes(node) if part.get("code")}

    def rule(program, rule_id):
        found = [node for section in read(program) for node in nodes(section["requirement"])
                 if node.get("catalog_rule_id") == rule_id]
        return found[0] if found else {"type": "missing"}

    for program, rule_id, words in CORRECTED_RULES:
        node = rule(program, rule_id)
        got = in_short(node)
        if ":" in words:
            got += ": " + ", ".join(in_short(item) for item in node.get("items", []))
        check("%s: %s is '%s'" % (program, rule_id, words), got == words, got)
        for part in nodes(node):
            for limit in part.get("limits", []):
                check("%s: %s: a limit names courses of its list" % (program, rule_id),
                      limit["codes"] and set(limit["codes"]) <= codes(part), limit)
    for program, courses in RULED_OUT.items():
        listed = set().union(*[codes(section["requirement"]) for section in read(program)])
        check("%s: courses its notes rule out are in no list" % program, not listed & set(courses), listed & set(courses))
    for program, rule_id, course_code in ADDED:
        check("%s: %s has %s" % (program, rule_id, course_code), course_code in codes(rule(program, rule_id)))
    # Classics, Greek and Roman Culture: Greek and Latin courses are among the three Classics courses.
    node = rule("classics-ba-greek-and-roman-culture-emphasis", "CHEMwjGV")
    least = [limit for limit in node.get("limits", []) if limit.get("least") == 3]
    check("classics-ba-greek-and-roman-culture-emphasis: GREEK and LATIN count toward the three Classics courses",
          least and {"GREEK", "LATIN", "CLASS"} <= {code.rsplit(" ", 1)[0] for code in least[0]["codes"]}, least)
    # Dance B.A.: DANCE 173 and 174 are area C courses only, so the 36 units count at most C's 10 of them.
    total = [node for node in nodes(rule("dance-ba", "n7Sh55fB")) if node.get("may_share")]
    check("dance-ba: the 36 units count at most 10 units of DANCE 173 and 174",
          total and {"most": 10, "units": True, "codes": ["DANCE 173", "DANCE 174"]} in total[0].get("limits", []), total and total[0].get("limits"))
    for program, rule_id, words in NOTED:
        check("%s: %s tells the student '%s'" % (program, rule_id, words), words in (rule(program, rule_id).get("notes") or ""))
    for program, rule_id, units in MIN_UNITS:
        node = rule(program, rule_id)
        check("%s: %s asks for at least %d units" % (program, rule_id, units), node.get("min_units") == units, node.get("min_units"))
    for program, rule_id, count in REPEATED:
        node = rule(program, rule_id)
        listed = [item for item in node.get("items", []) if item.get("code")]
        check("%s: %s is %d quarters of %d courses, which may be taken again" % (program, rule_id, count, len(listed)),
              node["type"] == "choose" and node.get("count") == count and 0 < len(listed) < count, (node["type"], node.get("count"), len(listed)))
    for program, name in ONE_OF_SECTIONS:
        ways = [section["requirement"] for section in read(program) if section["name"] == name]
        check("%s: one of two ways through" % program,
              len(ways) == 1 and in_short(ways[0]) == "choose 1" and len(ways[0]["items"]) == 2, ways)
    # Units in all count every course of the lists beside them, also one that
    # one of them already counts.
    def beside(node, target, others):
        if node is target:
            return others
        for item in node.get("items", []):
            rest = [codes(other) for other in node["items"] if other is not item] if node["type"] == "all" else []
            found = beside(item, target, others.union(*rest))
            if found is not None:
                return found
        return None

    for program, electives, total in ELECTIVES_TO_TOTAL:
        words = ["units %d" % electives, "units %d" % total]
        tops = [section["requirement"] for section in read(program)]
        found = [(top, node) for top in tops for node in nodes(top)
                 if in_short(node) == "choose 1" and [in_short(way).split(" (")[0] for way in node["items"]] == words]
        check("%s: %d units of electives, or %d in all" % (program, electives, total), len(found) == 1, len(found))
        for top, node in found:
            check("%s: the %d units count the courses of every list" % (program, total),
                  node["items"][1].get("may_share") and beside(top, node, set()) <= codes(node["items"][1]),
                  sorted(beside(top, node, set()) - codes(node["items"][1])))
            # (Earth Science's 45 units also counted 117 ENV S courses, from a list the catalog attaches by mistake.)
            more = codes(node["items"][1]) - beside(top, node, set()) - codes(node["items"][0])
            check("%s: the %d units count no course of another list" % (program, total), not more, sorted(more)[:8])
            # (With the areas' courses in it, the electives list kept some that an area of a finished student needed.)
            if program in ELECTIVES_OUTSIDE_AREAS:
                both = beside(top, node, set()) & codes(node["items"][0])
                check("%s: its %d units of electives are outside the areas" % (program, electives), not both, sorted(both)[:8])
    for program, total, lists in UNITS_IN_ALL:
        tops = [section["requirement"] for section in read(program)]
        words = "units %d (%s)" % (total, ", ".join(["least 1"] * lists))
        found = [(top, node) for top in tops for node in nodes(top) if in_short(node) == words and node.get("may_share")]
        check("%s: %d units in all, with a course of %d lists" % (program, total, lists), len(found) == 1, len(found))
        for top, node in found:
            check("%s: the %d units count the courses of every list" % (program, total),
                  beside(top, node, set()) <= codes(node), sorted(beside(top, node, set()) - codes(node)))
            # A course that fills another section would count in both.
            elsewhere = set().union(*[codes(other) for other in tops if other is not top]) & codes(node)
            check("%s: no course of the %d units also fills another section" % (program, total), not elsewhere, sorted(elsewhere)[:8])


def test_ucsb_lists_once():
    """No list of a UCSB program names one course twice. (The catalog names some
    twice: by code and by an internal ID for it, PHIL 125 in Philosophy.)"""
    import glob
    def lists(node):
        yield node
        for item in node.get("items", []):
            yield from lists(item)
    twice = []
    for path in sorted(glob.glob(os.path.join("data", "majors", "*.json"))):
        if path.endswith("index.json"):
            continue
        with open(path, encoding="utf-8") as f:
            program = json.load(f)
        for section in program["sections"]:
            for node in lists(section["requirement"]):
                listed = [item["code"] for item in node.get("items", []) if item["type"] == "course" and item.get("code")]
                twice += ["%s: %s" % (os.path.basename(path), code) for code in sorted(set(listed)) if listed.count(code) > 1]
    check("UCSB: no list names a course twice", not twice, twice[:10])


def test_ucsb_not_for_major():
    """A course whose own entry keeps it out of the major stays out of the lists
    that newer_courses() fills: COMM 190 ("Does NOT count towards UD Comm major
    requirements"), C LIT 194, ARTHI 199H."""
    out = {"communication-ba": "COMM 190", "comparative-literature-minor": "C LIT 194",
           "comparative-literature-ba-interdisciplinary-emphasis": "C LIT 194",
           "history-of-art-and-architecture-ba": "ARTHI 199H", "art-ba": "ARTHI 199H", "history-of-art-architecture-minor": "ARTHI 199H"}
    for stem, code in out.items():
        with open(os.path.join("data", "majors", stem + ".json"), encoding="utf-8") as f:
            text = f.read()
        check("UCSB %s: %s, which its own entry keeps out of the major, is not listed" % (stem, code),
              '"code": "%s"' % code not in text)


def test_ucsb_lessons():
    """The advanced lessons of four B.M. emphases (double bass, trombone, tuba,
    percussion) are active courses that the catalog's course search leaves out;
    data/extra_courses.json brings them. Each is in its graph with the
    catalog's title, units and requisite, and the major's "six quarters of
    lessons" list holds it as an active course, so Auto-fill can plan the
    repeats (it left these four majors 5 units short without them)."""
    with open(os.path.join("data", "extra_courses.json"), encoding="utf-8") as f:
        extra = {c["code"]: c for c in json.load(f)["courses"]}
    with open(os.path.join("data", "prereqs.json"), encoding="utf-8") as f:
        prereqs = {c["code"]: c for c in json.load(f)["courses"]}
    lessons = {"MUS 126A": ("double-bass", "Advanced Double Bass"), "MUS 128B": ("trombone", "Advanced Trombone"),
               "MUS 128D": ("tuba", "Advanced Tuba"), "MUS 129": ("percussion", "Advanced Percussion")}
    for code, (emphasis, title) in lessons.items():
        stem = "music-bm-%s-emphasis" % emphasis
        check("UCSB %s: in extra_courses.json, 1-4 units, repeatable to 36" % code,
              code in extra and extra[code]["title"] == title and extra[code]["units"] == "1-4" and extra[code]["max_units"] == 36,
              extra.get(code))
        check("UCSB %s: its requisite is read (the sophomore audition)" % code,
              code in prereqs and "sophomore audition" in json.dumps(prereqs[code]["requires"]), prereqs.get(code))
        with open(os.path.join("site", "data", "ucsb", stem + ".json"), encoding="utf-8") as f:
            node = next((n for n in json.load(f)["nodes"] if n["id"] == code), {})
        check("UCSB %s: in the %s graph, active, with its title and units" % (code, stem),
              node.get("status") == "active" and node.get("in_major") and node.get("title") == title and node.get("units") == "1-4",
              {k: node.get(k) for k in ("status", "in_major", "title", "units")})
        with open(os.path.join("data", "majors", stem + ".json"), encoding="utf-8") as f:
            program = json.load(f)
        repeat_lists = []
        def walk(n):
            items = n.get("items") or []
            if n["type"] == "choose" and n.get("count", 0) > len(items) and any(i.get("code") == code for i in items):
                repeat_lists.append([(i.get("code"), i.get("status")) for i in items])
            for i in items:
                walk(i)
        for section in program["sections"]:
            walk(section["requirement"])
        check("UCSB %s: %s's six quarters of lessons list it as an active course" % (code, stem),
              repeat_lists == [[(code, "active")]], repeat_lists)


def test_other_codes():
    """One course, several codes: build_graph.py writes them into `same_as`."""
    catalog = {"CHEM 1HLA": {}, "CHEM 001A": {}}
    tree = AND(course("CHEM 01HLA", concurrent=True), OR(course("CHEM 001A"), course("CHEM 1B")))
    got = with_catalog_zeros(tree, catalog, {"CHEM 1HLA": "CHEM 1HLA", "CHEM 1A": "CHEM 001A"})
    check("zeros: a requisite's CHEM 01HLA is the catalog's CHEM 1HLA; other codes stay",
          got == AND(course("CHEM 1HLA", concurrent=True), OR(course("CHEM 001A"), course("CHEM 1B"))), got)

    long_list = [req_course("E %d" % n) for n in range(POOL_LIMIT + 1)] + [
        {"type": "choose", "count": 1, "items": [req_course("P 1"), req_course("Q 1")]}]
    major = {"id": "m", "name": "M", "kind": "major", "catalog_year": "2026-27", "source": "s", "narrative": [], "sections": [
        {"name": "Core", "requirement": {"type": "all", "items": [req_course("M 1")]}},
        {"name": "Electives", "requirement": {"type": "units", "units": 8, "items": long_list}}]}
    SAME_COURSES.update({"M 1": ["N 1"], "E 5": ["F 5"], "P 1": ["Q 1"], "Q 1": ["P 1"], "Z 9": ["Z 10"]})
    again = {"description": "May be repeated for credit with topic change."}
    graph = build_major(major, {}, {"M 1": again, "E 5": again, "E 6": again, "P 1": {}})
    SAME_COURSES.clear()
    check("other codes: which of them can be repeated is known on the map and off it",
          [n["id"] for n in graph["nodes"] if n.get("repeats")] == ["M 1"] and graph.get("repeats") == ["E 5"], graph.get("repeats"))
    check("other codes: a course on the map has its own", [n.get("same_as") for n in graph["nodes"] if n["id"] == "M 1"] == [["N 1"]])
    check("other codes: those of a long list, and of an 'or' in it, are in the graph's table",
          graph.get("same_as") == {"E 5": ["F 5"], "P 1": ["Q 1"], "Q 1": ["P 1"]}, graph.get("same_as"))


def test_other_codes_read_by_hand():
    """Courses that the catalogs list under several codes (read by hand, one of each
    way a catalog says it), and pairs that look alike and aren't one course."""
    together = {
        "ucb": [["COMPSCI C100", "DATA C100", "STAT C100"], ["DATA C104", "HISTORY C184D", "STS C104D"], ["EPS C181", "GEOG C139"],
                ["COMPSCI C187", "DATA C101"], ["ENERES C100", "PUBPOL C184"], ["AEROENG C184", "CIVENG C138", "MECENG C184"]],
        "ucd": [["ENT 117", "HDE 117"], ["EPS 107", "GEL 107"], ["GSW 020", "WMS 020"]],
        "ucsd": [["ANAR 164", "SIO 164"], ["ECON 5", "POLI 5D"], ["CENG 15", "NANO 15"], ["COGS 120", "CSE 170"], ["ETHN 172", "LTEN 183"]],
        "ucsb": [["ANTH 113", "CH ST 109"], ["CMPSC 181", "ECE 181"], ["EEMB 128", "ENV S 128"], ["MATH 170", "PSTAT 170"]],
        "ucla": [["AN N EA CM169", "ANTHRO CM110Q"]],
    }
    apart = {
        "ucm": [["NSED 023", "NSED 033"], ["ENG 115", "SPAN 115"]],         # (science, mathematics; two courses of one title)
        "ucsd": [["BICD 136", "BILD 36"], ["CGS 119", "LTCS 119GS"]],       # (upper and lower division; the one taught abroad)
        "ucsc": [["BIOL 100", "CHEM 103"], ["LIT 157A", "THEA 161Y"]],      # (the descriptions only begin alike)
        "ucb": [["GWS 80", "LS C180Y"]],
        "ucla": [["HIST 146A", "LBR STD M105"], ["ETHNMUS M6B", "MUSC M6C"]],     # (M105 is HIST M146B; two parts of a series)
        "ucd": [["ENT 180A", "EVE 180B"], ["GER 116", "JST 112"]],
        "ucsb": [["ARTHI 134C", "CHIN 134CA"]],
    }
    for campus in sorted(together.keys() | apart.keys()):
        known, named = {}, set()
        for path in glob.glob(os.path.join("site", "data", campus, "*.json")):
            with open(path, encoding="utf-8") as f:
                graph = json.load(f)
            if isinstance(graph, dict) and "nodes" in graph:
                named |= {n["id"] for n in graph["nodes"]} | set(graph.get("same_as") or {})
                known.update({n["id"]: n["same_as"] for n in graph["nodes"] if n.get("same_as")})
                known.update(graph.get("same_as") or {})
        for codes in together.get(campus, []):
            here = [c for c in codes if c in named]
            check("%s: %s are one course" % (campus, " = ".join(codes)),
                  here and all(set(codes) - {c} <= set(known.get(c) or []) for c in here), [(c, known.get(c)) for c in codes])
        for one, other in apart.get(campus, []):
            check("%s: %s and %s are two courses" % (campus, one, other), other not in (known.get(one) or []) and one not in (known.get(other) or []))


def test_one_credit():
    """Courses of which only one earns credit: a program gets the rules it can meet."""
    tree = {"type": "choose", "count": 2, "items": [req_course(code) for code in ("A 1", "B 1", "C 1", "D 1", "E 1")]}
    major = {"id": "UCSD-MAJOR-x", "kind": "major", "sections": [{"name": "Core", "requirement": tree}]}
    ONE_CREDIT.extend([
        {"codes": ["A 1", "B 1", "Z 1"], "kind": "one_of"}, {"codes": ["A 1", "Z 1"], "kind": "one_of"},
        {"codes": ["C 1", "A 1"], "kind": "not_after", "first": "A 1"}, {"codes": ["C 1", "B 1"], "kind": "not_after", "first": "B 1"},
        {"codes": ["D 1", "A 1"], "kind": "partial", "first": "A 1", "units": 2}, {"codes": ["D 1", "E 1"], "kind": "one_of", "programs": ["y"]},
        {"codes": ["E 1", "E 2"], "kind": "one_of"}, {"codes": ["C 1", "D 1"], "kind": "one_of", "quote": "... only receive major credit for one course."}])
    SAME_COURSES.update({"E 1": ["E 2"], "E 2": ["E 1"]})
    got, department = one_credit(major), one_credit(dict(major, kind="department"))
    beside = one_credit(dict(major, sections=[{"name": "C", "requirement": req_course("C 1")}]), {"B 1", "C 1"})
    both = {"type": "all", "items": [req_course("A 1"), req_course("B 1")]}
    asks = one_credit(dict(major, sections=major["sections"] + [{"name": "Both", "requirement": both}]))
    outside = one_credit(major, {"A 1", "Z 1"})
    ONE_CREDIT.clear()
    SAME_COURSES.clear()
    check("one credit: with Z 1 as a prerequisite, its rules are marked for Auto-fill only",
          outside == got + [{"codes": ["A 1", "B 1", "Z 1"], "outside": True}, {"codes": ["A 1", "Z 1"], "outside": True}], outside)
    check("one credit: the rules with two courses of the program", got == [
        {"codes": ["A 1", "B 1"]}, {"codes": ["C 1", "D 1"], "major_only": True}, {"codes": ["C 1"], "after": ["A 1", "B 1"]}, {"codes": ["D 1"], "after": ["A 1"], "units": 2}], got)
    check("one credit: a department's list has none", department == [])
    check("one credit: 'not after B 1' where B 1 is only a prerequisite", beside == [{"codes": ["C 1"], "after": ["B 1"]}], beside)
    check("one credit: no rule against two courses the program asks for", asks == got[1:], asks)


def always_taken(node, together):
    """The codes that doing this node always takes. `together` gets each such set:
    a "complete all" with both CHEM 132A and CHEM 132B in it wants both."""
    if node.get("optional"):
        return set()
    if node["type"] == "course":
        return {node["code"]} if node.get("code") else set()
    parts = [always_taken(item, together) for item in node.get("items") or []]
    if node["type"] != "all" and not (node["type"] == "choose" and node.get("count") == len(parts)):
        return set()
    codes = set().union(*parts)
    together.append(codes)
    return codes


def test_one_credit_fits_programs():
    """No rule says "only one of these earns credit" about two courses that the
    program itself asks for."""
    for campus in sorted(CAMPUS_PATHS):
        rules, against = 0, []
        for path in glob.glob(os.path.join("site", "data", campus, "*.json")):
            with open(path, encoding="utf-8") as f:
                graph = json.load(f)
            if not isinstance(graph, dict) or not graph.get("one_credit"):
                continue
            together = []
            sections = [always_taken(s["requirement"], together) for s in graph["major"]["sections"] if not s.get("optional")]
            together.append(set().union(*sections))
            for rule in graph["one_credit"]:
                rules += 1
                if not rule.get("after"):
                    against += [(os.path.basename(path), sorted(codes & set(rule["codes"]))) for codes in together if len(codes & set(rule["codes"])) > 1]
        check("%s: some programs know courses of which only one earns credit" % campus, rules > 0)
        check("%s: no such rule about two courses a program asks for" % campus, not against, against[:5])


def test_other_codes_everywhere():
    """In the site's data: two codes that name each other do so in every program."""
    for campus in sorted(CAMPUS_PATHS):
        known, missing = {}, []
        graphs = []
        for path in glob.glob(os.path.join("site", "data", campus, "*.json")):
            with open(path, encoding="utf-8") as f:
                graph = json.load(f)
            if isinstance(graph, dict) and "nodes" in graph:
                graphs.append((os.path.basename(path), graph))
                known.update({n["id"]: n["same_as"] for n in graph["nodes"] if n.get("same_as")})
                known.update(graph.get("same_as") or {})
        for name, graph in graphs:
            here = {n["id"] for n in graph["nodes"] if n.get("same_as")} | set(graph.get("same_as") or {})
            named = set()
            for section in graph["major"]["sections"]:
                waiting = [section["requirement"]]
                while waiting:
                    node = waiting.pop()
                    named.add(node.get("code"))
                    waiting.extend(node.get("items") or [])
            missing += [(name, code) for code in named if code in known and code not in here]
        check("%s: some courses have other codes" % campus, len(known) > 0)
        check("%s: every program knows the other codes of its courses" % campus, not missing, missing[:5])
        wrong = [(a, b) for a, others in known.items() for b in others if b in known and a not in known[b]]
        check("%s: the codes of a course name each other" % campus, not wrong, wrong[:5])


def test_site_names():
    """The site's scripts share one global scope: a second function with a name
    silently replaces the first."""
    declared = {}
    for path in glob.glob(os.path.join("site", "*.js")):
        if path.endswith("sw.js"):
            continue        # (The service worker runs on its own.)
        with open(path, encoding="utf-8") as f:
            for kind, name in re.findall(r"^(?:async )?(function|const|let|var|class) (\w+)", f.read(), re.M):
                declared.setdefault(name, []).append(os.path.basename(path))
    twice = {name: files for name, files in declared.items() if len(files) > 1}
    check("site scripts: no name is declared twice", len(declared) > 100 and not twice, twice)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_rules()
    test_major_rules()
    test_offered()
    test_real_graphs("ucsb")
    test_real_graphs("ucsd")
    test_condition_text(os.path.join("data", "prereqs.json"))
    test_condition_text(os.path.join("data", "ucsd", "prereqs.json"))
    test_ucsb_corrections()
    test_ucsb_lists_once()
    test_ucsb_lessons()
    test_ucsb_not_for_major()
    test_requirement_index()
    test_ge_files()
    test_past_grades_files()
    test_other_codes()
    test_other_codes_read_by_hand()
    test_one_credit()
    test_one_credit_fits_programs()
    test_other_codes_everywhere()
    test_site_names()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
