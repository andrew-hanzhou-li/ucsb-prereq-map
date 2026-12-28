"""
build_graph.py: combine a major (Part 3) with course prerequisites (Part 2)
into one ready-to-draw file per major.

    py pipeline/build_graph.py                      every major in data/majors/
    py pipeline/build_graph.py economics-ba         just one
    py pipeline/build_graph.py --campus ucsd        UC San Diego's departments
                                                    (data/ucsd/ -> site/data/ucsd/)

Reads   data/majors/*.json      what each major requires          (Part 3)
        prereqs.json          what each course requires         (Part 2)
        raw_courses.json      titles, units, descriptions       (Part 1)
Writes  site/data/ucsb/<major>.json   one graph per major
        site/data/ucsb/majors.json   list of majors, for the site's picker

What's in a graph
-----------------
nodes   one per course: the major's own courses, plus every outside course
        they need (Economics needs MATH 4A for some electives even though the
        major never lists it). Each node has a "column": how many quarters of
        prerequisites must come before it. The site lays courses out left to
        right by column.
edges   one arrow per prerequisite: from the course you take first to the
        course it unlocks.
pools   very large elective lists ("any upper-division L&S course") shown as
        one box instead of thousands of courses.
same_as the other codes of a course ("DATA C100" is also "STAT C100"), from
        same_courses.py. Each node has its own; the graph's table has those of
        the courses that are only in a pool, which have no node.

How "column" is computed (the earliest quarter you could take a course)
-----------------------------------------------------------------------
Think of it as: column = the number of quarters that must come before it.

    a course with no prerequisites              column 0
    A requires B                                column(A) = column(B) + 1
    A requires B, and B may be taken
      at the same time ("concurrently")          column(A) = column(B)
    A requires B AND C                          the LATER of the two:   max
    A requires B OR C                           the EARLIER of the two: min

So MATH 3A is column 0, MATH 3B (requires 3A) is 1, MATH 4A (requires 3B) is
2. For "ECON 10A or 100A", the earlier alternative decides.

This is the topological-sort idea from CS 24 (process a course only after
everything it depends on), with min for OR and max for AND. It's computed by
recursion with memoization: each course's column is worked out once and saved.

Upper-division floor
--------------------
Many upper-division courses list only "upper-division standing" (junior
year) instead of course prerequisites, which would put them in column 0. So
upper-division courses are never placed left of the major's first required
upper-division course that has real course prerequisites. This is a display
rule, not a catalog rule; see upper_division_floor().

Cycle check
-----------
Real prerequisites can't go in a circle. A cycle (A needs B, B needs A) almost
always means a parsing mistake, so the script reports every one. The only
allowed loops are lecture/lab pairs that must be taken together (each lists
the other as "concurrent enrollment"); those don't add a quarter, so they
can't make the columns wrong.
"""

import datetime
import json
import os
import re
import sys
from collections import Counter

from parser import all_courses
from same_courses import repeats, same_courses
from extra_courses import with_extra_courses

# Where each campus's inputs and output are. UCSB's came first, so its
# inputs sit at the top of data/.
CAMPUS_PATHS = {
    "ucsb": {"programs": os.path.join("data", "majors"), "prereqs": os.path.join("data", "prereqs.json"),
             "courses": os.path.join("data", "raw_courses.json"), "extra_courses": os.path.join("data", "extra_courses.json"),
             "offering_overrides": os.path.join("data", "offering_overrides.json")},
    "ucsd": {"programs": os.path.join("data", "ucsd", "programs"), "prereqs": os.path.join("data", "ucsd", "prereqs.json"),
             "courses": os.path.join("data", "ucsd", "raw_courses.json"), "offering_overrides": None},
    "ucla": {"programs": os.path.join("data", "ucla", "programs"), "prereqs": os.path.join("data", "ucla", "prereqs.json"),
             "courses": os.path.join("data", "ucla", "raw_courses.json"), "offering_overrides": None},
    "ucb": {"programs": os.path.join("data", "ucb", "programs"), "prereqs": os.path.join("data", "ucb", "prereqs.json"),
            "courses": os.path.join("data", "ucb", "raw_courses.json"), "offering_overrides": None,
            "renumbered": os.path.join("data", "ucb", "renumbered_courses.json"), "twins": True},
    "ucd": {"programs": os.path.join("data", "ucd", "programs"), "prereqs": os.path.join("data", "ucd", "prereqs.json"),
            "courses": os.path.join("data", "ucd", "raw_courses.json"), "offering_overrides": None, "twins": True,
            "other_codes": os.path.join("data", "ucd", "other_codes.json"),
            "replaced": os.path.join("data", "ucd", "replaced_courses.json")},
    "ucsc": {"programs": os.path.join("data", "ucsc", "programs"), "prereqs": os.path.join("data", "ucsc", "prereqs.json"),
             "courses": os.path.join("data", "ucsc", "raw_courses.json"), "offering_overrides": None, "twins": True},
    "ucr": {"programs": os.path.join("data", "ucr", "programs"), "prereqs": os.path.join("data", "ucr", "prereqs.json"),
            "courses": os.path.join("data", "ucr", "raw_courses.json"), "offering_overrides": None, "twins": True,
            "old_courses": os.path.join("data", "ucr", "old_courses.json")},
    "uci": {"programs": os.path.join("data", "uci", "programs"), "prereqs": os.path.join("data", "uci", "prereqs.json"),
            "courses": os.path.join("data", "uci", "raw_courses.json"), "offering_overrides": None, "twins": True},
    "ucm": {"programs": os.path.join("data", "ucm", "programs"), "prereqs": os.path.join("data", "ucm", "prereqs.json"),
            "courses": os.path.join("data", "ucm", "raw_courses.json"), "offering_overrides": None, "twins": True},
}
MAJORS_DIR = CAMPUS_PATHS["ucsb"]["programs"]
OUTPUT_DIR = os.path.join("site", "data", "ucsb")

# An elective list longer than this becomes one "pool" box. Computer
# Engineering's elective list (~70 courses) is drawn in full; "any upper-division
# course in Letters and Science" (~3,000) is not.
POOL_LIMIT = 100

# Files in site/data/ucsb written by other scripts, which the cleanup leaves alone
# (credit.json is the AP chart, from build_credit.py).
KEEP_IN_DATA = {"credit.json", "ge.json", "past-grades.json"}    # (build_ge.py, build_past_grades.py)


# ===========================================================================
# Step 1: the major's own courses
# ===========================================================================

def codes_named(major):
    """Every course code the major's requirement tree names."""
    codes, waiting = set(), [s["requirement"] for s in major["sections"]]
    while waiting:
        node = waiting.pop()
        if node.get("code"):   # (a course outside the catalog can have none)
            codes.add(node["code"])
        waiting.extend(node.get("items") or [])
    return codes


def asked_together(major):
    """The sets of courses that this program asks for as a whole: all of a list,
    and all of the sections that everyone takes."""
    sets = []

    def always(node):
        if node.get("optional"):
            return set()
        if node["type"] == "course":
            return {node["code"]} if node.get("code") else set()
        parts = [always(item) for item in node.get("items") or []]
        if node["type"] != "all" and not (node["type"] == "choose" and node.get("count") == len(parts)):
            return set()
        sets.append(set().union(*parts))
        return sets[-1]

    whole = [always(s["requirement"]) for s in major["sections"] if not s.get("optional")]
    return sets + [set().union(*whole)]


def one_credit(major, on_map=()):
    """The rules "no credit for both CSE 151A and COGS 188" that this program can
    meet: at least two different courses of the rule are in its tree. "No credit for
    BILD 10 after BILD 1" is written {"codes": ["BILD 10"], "after": ["BILD 1"]}, and
    with "units": 2 it earns 2 units then. (A department's list shows every course it
    has and asks for all of them, so it gets no rules.) For "no credit after MATH 10B"
    it is enough that MATH 10B is `on_map`, as another course's prerequisite. (With "no
    credit for both", such a rule is marked "outside" and only Auto-fill reads it:
    Riverside's MATH 9HC, a prerequisite, isn't planned beside MATH 5C.) A program that
    itself asks for two of a rule's courses knows better: the rule isn't used there (San
    Diego's Environmental Anthropology takes CSE 6R with CSE 8A). A rule about the
    major alone, like UCSB's "they will only receive major credit for one course", is
    marked "major_only": both courses give units toward the degree."""
    stem = major["id"].removeprefix("UCSD-MAJOR-").removeprefix("UCSD-MINOR-")
    if not ONE_CREDIT or major["kind"] == "department":
        return []
    named = codes_named(major)
    named |= {other for code in named for other in SAME_COURSES.get(code, [])}
    rules, outside, after, together = [], [], {}, asked_together(major)
    different = lambda codes: len({min([code] + SAME_COURSES.get(code, [])) for code in codes})
    for rule in ONE_CREDIT:
        if rule.get("programs") and stem not in rule["programs"]:
            continue
        codes = [code for code in rule["codes"] if code in named or (code == rule.get("first") and code in on_map)]
        if rule["kind"] == "one_of" and not any(len(asked & set(codes)) > 1 for asked in together):
            if different(codes) > 1:
                rules.append({"codes": codes, **({"major_only": True} if rule.get("programs") or "major credit" in rule.get("quote", "") else {})})
            more = [code for code in rule["codes"] if code in named or code in on_map]
            if codes and different(more) > max(different(codes), 1):
                outside.append({"codes": more, "outside": True})
        if different(codes) < 2:
            continue
        if rule["kind"] != "one_of" and rule["first"] in codes:
            for code in codes:
                if code != rule["first"]:
                    after.setdefault((code, rule.get("units", 0)), []).append(rule["first"])
    return rules + [{"codes": [code], "after": first, **({"units": units} if units else {})} for (code, units), first in after.items()] + outside


def collect_major_courses(major):
    """Walk the major's requirement tree. Returns (courses, pools).

    courses: {code: {"role": ..., "groups": [labels], "status": ...}}
    role is one of:
      required  only "complete ALL" lies between the section and the course:
                you must take it (ECON 1)
      choice    one of a short list of interchangeable courses, e.g.
                "MATH 2A or 3A", "PSTAT 120A or PSTATW 120A" -- you must
                take one of them
      elective  part of a "choose N" or "N units from" list (ECON area D)
    pools: list of big elective lists kept as one box each
    """
    courses = {}
    pools = []
    strength = {"required": 3, "choice": 2, "elective": 1}

    def visit(node, section, label, role):
        kind = node["type"]
        here = node.get("label") or label
        if kind == "course":
            code = node.get("code")
            if not code:
                return
            entry = courses.setdefault(code, {"role": role, "groups": [], "status": node["status"]})
            if strength[role] > strength[entry["role"]]:
                entry["role"] = role
            group = section + (": " + here if here and here != section else "")
            if group not in entry["groups"]:
                entry["groups"].append(group)
            return
        if kind == "text":
            return

        items = node["items"]
        course_items = [i for i in items if i["type"] == "course" and i.get("code")]
        if kind in ("choose", "units") and len(course_items) > POOL_LIMIT:
            pools.append({
                "id": "pool-%d" % (len(pools) + 1),
                "label": here or section,
                "section": section,
                "rule": describe_rule(node),
                "list_name": course_items[0].get("from_list"),
                "courses": [i["code"] for i in course_items],
            })
            # Courses a list's limit names ("at least two Society and Genetics
            # courses") stay on the map, so a plan can take them.
            limited = {code for limit in node.get("limits") or [] for code in limit.get("codes", [])}
            for item in course_items:
                if item["code"] in limited:
                    visit(item, section, here, "elective")
            return

        if node.get("optional"):
            # An honors program or substitute series: offered, not required.
            next_role = "elective"
        elif kind == "all":
            next_role = role
        elif kind == "choose" and node["count"] == 1 and len(items) <= 4 and role != "elective":
            next_role = "choice"
        else:
            next_role = "elective"
        for item in items:
            visit(item, section, here, next_role)

    for section in major["sections"]:
        visit(section["requirement"], section["name"], "", "required")
    return courses, pools


def describe_rule(node):
    if node["type"] == "units":
        return "at least %s units" % node["units"]
    if node["type"] == "choose":
        return "at least %d course%s" % (node["count"], "" if node["count"] == 1 else "s")
    return "all"


# ===========================================================================
# Step 2: add the outside courses they need
# ===========================================================================

def add_outside_prerequisites(codes, prereqs):
    """Follow prerequisites outward until nothing new appears.

    Every alternative is included ("ECON 5 or PSTAT 109 or PSTAT 120A" adds
    all three), because the student might take any of them."""
    seen = set(codes)
    to_visit = list(codes)
    while to_visit:
        code = to_visit.pop()
        for course in all_courses(requires_of(code, prereqs)):
            if course["code"] not in seen:
                seen.add(course["code"])
                to_visit.append(course["code"])
    return seen - set(codes)


def requires_of(code, prereqs):
    entry = prereqs.get(code)
    return entry["requires"] if entry else None


# ===========================================================================
# Step 3: edges
# ===========================================================================

def make_edges(code, tree):
    """One edge per course in the course's prerequisite tree.

    type "required"     the course is needed no matter what (only ANDs above it)
    type "alternative"  it's one option of an OR; edges from the same OR share
                        a "group" so the site can say "one of these"
    """
    edges = []
    counter = [0]

    def visit(node, or_group):
        if node is None:
            return
        if node["type"] == "course":
            if node["code"] == code:          # a course listing itself (multi-part courses)
                return
            edges.append({
                "from": node["code"],
                "to": code,
                "type": "alternative" if or_group else "required",
                "group": or_group,
                "concurrent": node.get("concurrent", False),
                "min_grade": node.get("min_grade"),
            })
        elif node["type"] in ("and", "or"):
            group = or_group
            if node["type"] == "or" and any(all_courses(i) for i in node["items"]):
                counter[0] += 1
                group = "%s/or%d" % (code, counter[0])
            for item in node["items"]:
                visit(item, group)

    visit(tree, None)
    return edges


# ===========================================================================
# Step 4: columns
# ===========================================================================

class ColumnFinder:
    """Computes each course's column (see the top of this file)."""

    def __init__(self, prereqs, preferred=(), upper_division_floor=0):
        self.prereqs = prereqs
        self.preferred = set(preferred)     # the major's own courses
        self.floor = upper_division_floor   # see "Upper-division floor" above
        self.column = {}           # memo: code -> column, once known
        self.in_progress = set()   # courses we're in the middle of computing
        self.cycles = []           # loops found along the way

    def of(self, code, path=()):
        if code in self.column:
            return self.column[code]
        if code in self.in_progress:
            # We came back to a course we're still computing: a loop.
            self.cycles.append(list(path[path.index(code):]) + [code])
            return 0
        self.in_progress.add(code)
        value = self.evaluate(requires_of(code, self.prereqs), code, path + (code,))
        if is_upper_division(code):
            value = max(value, self.floor)
        self.in_progress.discard(code)
        self.column[code] = value
        return value

    def evaluate(self, node, code, path):
        """Column a course would get from this piece of its prerequisite tree."""
        if node is None or node["type"] == "condition":
            return 0                       # "consent of instructor" adds no quarter
        if node["type"] == "course":
            if node["code"] == code:
                return 0
            if node.get("concurrent"):
                # Same quarter is fine. Pairs that each list the other as
                # concurrent would loop forever, so don't follow those.
                if node["code"] in self.in_progress:
                    return 0
                return self.of(node["code"], path)
            return self.of(node["code"], path) + 1
        if node["type"] == "and":
            return max(self.evaluate(item, code, path) for item in node["items"])
        # "or": the earliest alternative, choosing only among the ones a
        # student in this major would actually take:
        #  - conditions ("or consent of instructor", "or an AP exam") are
        #    skipped when there's a course to take instead;
        #  - alternatives that are part of the major win over outside ones.
        #    (An alternative counts as "in the major" if any course in it is.)
        #    Without this, "MATH 3B or 3BI" would place MATH 4A by 3BI (an
        #    honors course the catalog lists with no prerequisites), one
        #    column earlier than where Economics students actually take it.
        #  - a placement exam is the usual way in ("Math Placement Exam
        #    qualifying score, or MATH 4C or MATH 10A"), so the course needs
        #    no earlier quarter. Otherwise UCSD's MATH 20A would sit behind
        #    the precalculus chain MATH 3B, 3C, 4C on every map.
        if any(item["type"] == "condition" and re.search(r"(?<!advanced )placement|diagnostic (?:test|exam)", item.get("text") or "", re.IGNORECASE)
               for item in node["items"]):
            return 0
        options = [item for item in node["items"] if all_courses(item)] or node["items"]
        in_major = [item for item in options
                    if any(c["code"] in self.preferred for c in all_courses(item))]
        return min(self.evaluate(item, code, path) for item in (in_major or options))


# ===========================================================================
# Putting it together
# ===========================================================================

QUARTER_ORDER = ["Fall", "Winter", "Spring", "Summer"]
REPLACED = {}                # {"BIS 002A": "BIO 002"}, from replaced_courses.json: Auto-fill plans the new course
OFFERING_OVERRIDES = {}      # filled from offering_overrides.json in main()
OLD_COURSES = {}            # retired courses from earlier catalogs (old_catalogs.py), filled in main()
ONE_CREDIT = []             # courses of which only one earns credit (no_double_credit.json), filled in main()
SAME_COURSES = {}           # code -> the other codes of that course (same_courses.py), filled in main()
RETIRED_KNOWN = False       # True where old_courses.json exists: courses not in the catalog are retired


def offered_for(code, info):
    """When a course is usually offered, from the best source there is:
      1. offering_overrides.json, hand corrections with a source;
      2. the catalog's "quarters usually offered" field;
      3. the course's own notes or description, when they say so in so many
         words ("Quarters usually offered: Spring", "Offered every fall
         quarter", "summer only"). About ten courses do.
    An empty list means nobody says; the planner then assumes Fall, Winter
    and Spring and marks the course "assumed"."""
    if code in OFFERING_OVERRIDES:
        return OFFERING_OVERRIDES[code]["offered"]
    if info.get("offered"):
        return info["offered"]
    text = " ".join([info.get("comments") or "", info.get("description") or ""])
    found = []
    match = re.search(r"quarters usually offered:\s*([A-Za-z ,]+)", text, flags=re.IGNORECASE)
    if match:
        found = [q for q in QUARTER_ORDER if q.lower() in match.group(1).lower()]
    elif re.search(r"\bsummer( session)? only\b", text, flags=re.IGNORECASE):
        found = ["Summer"]
    else:
        match = re.search(r"\boffered every (fall|winter|spring)\b", text, flags=re.IGNORECASE)
        if match:
            found = [match.group(1).capitalize()]
    return found


def build_major(major, prereqs, catalog):
    major_courses, pools = collect_major_courses(major)
    outside = add_outside_prerequisites(major_courses.keys(), prereqs)
    floor = upper_division_floor(major_courses, prereqs)
    finder = ColumnFinder(prereqs, preferred=major_courses.keys(), upper_division_floor=floor)

    nodes = []
    edges = []
    for code in sorted(set(major_courses) | outside, key=sort_key):
        info = catalog.get(code, {})
        # A retired course (in an earlier catalog, not this one): what it was,
        # so a student who took it can recognize it and mark it taken.
        old = OLD_COURSES.get(code, {}) if not info else {}
        entry = prereqs.get(code, {})
        in_major = code in major_courses
        status = major_courses[code]["status"] if in_major else ("active" if info else "not_in_catalog")
        nodes.append({
            "id": code,
            "title": info.get("title", old.get("title", "")),
            "units": info.get("units", old.get("units", "")),
            "offered": offered_for(code, info),
            "level": info.get("level", ""),
            "status": status,
            "in_major": in_major,
            "role": major_courses[code]["role"] if in_major else "prerequisite",
            "groups": major_courses[code]["groups"] if in_major else [],
            "column": finder.of(code),
            "prereq_text": info.get("prereq_text", old.get("prereq_text", "")),
            "requires": entry.get("requires"),
            "ambiguous": entry.get("ambiguous", False),
            "description": info.get("description", old.get("description", "")),
            # Its page in the catalog, for campuses whose addresses can't be
            # built from the code alone (UCSD: one page per department).
            **({"url": info["url"]} if info.get("url") else {}),
            **({"url": old["url"], "last_catalog": old["last_catalog"]} if old else {}),
            # (Only where earlier catalogs were read: a course the program
            # names that the current catalog doesn't list can't be taken now.)
            **({"retired": True} if RETIRED_KNOWN and not info else {}),
            **({"replaced_by": REPLACED[code]} if code in REPLACED else {}),
            # The course's other codes (cross-listed, or from before a department's new name).
            **({"same_as": SAME_COURSES[code]} if SAME_COURSES.get(code) else {}),
            # (A topics course taken under two of its codes can be two courses.)
            **({"repeats": True} if SAME_COURSES.get(code) and repeats(info) else {}),
        })
        edges.extend(make_edges(code, entry.get("requires")))

    # Lecture/lab pairs that must be taken together list each other as
    # "concurrent", so the recursion stops at the loop and one of the pair can
    # end up a column early. One cleanup pass pushes every course right of
    # (or level with, for "concurrent") each course it REQUIRES. Repeat until
    # nothing moves; with no real loops this always stops.
    column = {n["id"]: n["column"] for n in nodes}
    for _ in range(len(nodes)):
        moved = False
        for edge in edges:
            if edge["type"] != "required":
                continue
            needed = column[edge["from"]] + (0 if edge["concurrent"] else 1)
            if column[edge["to"]] < needed:
                column[edge["to"]] = needed
                moved = True
        if not moved:
            break
    for node in nodes:
        node["column"] = column[node["id"]]

    # Columns start at the major's first course: if every course is at least
    # column 1 (e.g. all need an outside course), shift left.
    with_node = {n["id"] for n in nodes}
    # (From the whole tree: a long list can have an "X or Y" in it.)
    only_in_pools = {code: SAME_COURSES[code] for code in sorted(codes_named(major))
                     if code not in with_node and SAME_COURSES.get(code)}

    lowest = min((n["column"] for n in nodes), default=0)
    for node in nodes:
        node["column"] -= lowest

    return {
        "major": {
            "id": major["id"],
            "name": major["name"],
            "kind": major["kind"],
            "catalog_year": major["catalog_year"],
            "source": major["source"],
            "sections": major["sections"],
            # (One cap for the lists of the whole program: "no more than 8 units
            # of 195, 198 and 199 may be applied toward the major".)
            **({"limits": major["limits"]} if major.get("limits") else {}),
            "narrative": major["narrative"],
            "overrides_applied": major.get("overrides_applied", []),
        },
        "nodes": nodes,
        "edges": edges,
        "pools": pools,
        # The other codes of the courses that are only in a pool (they have no node).
        **({"same_as": only_in_pools} if only_in_pools else {}),
        **({"repeats": again} if (again := [c for c in only_in_pools if repeats(catalog.get(c, {}))]) else {}),
        # Courses of which only one earns credit.
        **({"one_credit": rules} if (rules := one_credit(major, {n["id"] for n in nodes})) else {}),
        "loops": real_cycles(finder.cycles, prereqs),
        "stats": {
            "courses_in_major": len(major_courses),
            "outside_prerequisites": len(outside),
            "edges": len(edges),
            "columns": max((n["column"] for n in nodes), default=0) + 1,
            "upper_division_floor": floor,
        },
    }


def is_upper_division(code):
    """Course numbers 100 and up are upper division (200+ is graduate)."""
    match = re.search(r"(\d+)[A-Z]*$", code)
    return bool(match) and int(match.group(1)) >= 100


def upper_division_floor(major_courses, prereqs):
    """The earliest column an upper-division course is placed in.

    Many upper-division courses list no course prerequisites, only "upper-
    division standing" (about 90 units, junior year) or a major restriction.
    By prerequisites alone they'd sit in column 0, next to first-quarter
    courses, which misleads anyone planning a schedule. So upper-division
    courses never go left of the earliest required (or "choice") course in
    the major's upper-division section that has course prerequisites
    (Economics: ECON 100B, 101 and 140A; Statistics: PSTAT 120A).
    """
    finder = ColumnFinder(prereqs, preferred=major_courses.keys())
    core = {code: info for code, info in major_courses.items()
            if info["role"] in ("required", "choice") and is_upper_division(code)
            and all_courses(requires_of(code, prereqs))}
    # Prefer courses from the major's upper-division section: Economics lets
    # PSTAT 120A replace ECON 5 in its preparation, and that shouldn't pull
    # every upper-division ECON course left to where PSTAT 120A sits.
    in_ud_section = [code for code, info in core.items()
                     if any(re.search(r"upper", g, re.IGNORECASE) for g in info["groups"])]
    columns = [finder.of(code) for code in (in_ud_section or core)]
    return min(columns) if columns else 0


def sort_key(code):
    match = re.match(r"^(.*?)\s*(\d+)(.*)$", code)
    if not match:
        return (code, 0, "")
    return (match.group(1), int(match.group(2)), match.group(3))


def real_cycles(cycles, prereqs):
    """Keep only loops that include at least one non-concurrent step, and
    where every step is required. (A loop made only of "take together" links
    is a lecture/lab pair. A loop through a "one of" choice, like UCSD's
    "CHIN 182A: any one of ... CHIN 182B ..." and "CHIN 182B: any one of ...
    CHIN 182A ...", can't stop anyone: the other choices are open.)"""
    found = []
    for cycle in cycles:
        steps = list(zip(cycle, cycle[1:]))       # (course, prerequisite it needs)
        through_choice = any(
            all(e["type"] != "required" for e in make_edges(course, requires_of(course, prereqs)) if e["from"] == needed)
            for course, needed in steps)
        if through_choice:
            continue
        concurrent_only = True
        for course, needed in steps:
            for c in all_courses(requires_of(course, prereqs)):
                if c["code"] == needed and not c["concurrent"]:
                    concurrent_only = False
        if not concurrent_only and cycle not in found:
            found.append(cycle)
    return found


def without_zeros(code):
    return re.sub(r"\b0+(?=\d)", "", code)


def codes_in(node):
    """Every course code a requisite names."""
    if not node:
        return set()
    return ({node["code"]} if node.get("code") else set()).union(*[codes_in(i) for i in node.get("items") or []])


def with_catalog_zeros(node, catalog, written):
    """A requisite that writes a course with other zeros than the catalog
    (Riverside's "CHEM 01HLA" is CHEM 1HLA) names the catalog's course.
    `written`: {the code without its zeros: the catalog's code}."""
    if not node:
        return node
    if node["type"] == "course" and node["code"] not in catalog:
        return dict(node, code=written.get(without_zeros(node["code"]), node["code"]))
    if node.get("items"):
        return dict(node, items=[with_catalog_zeros(i, catalog, written) for i in node["items"]])
    return node


def with_new_numbers(node, renumbered, catalog):
    """A requisite naming a course by its old number ("MATH 1A", now MATH 51)
    accepts the new one too: "MATH 1A" -> "MATH 1A or MATH 51"."""
    if not node:
        return node
    if node["type"] == "course":
        new = renumbered.get(node["code"])
        if new and node["code"] not in catalog:
            return {"type": "or", "items": [node, dict(node, code=new)]}
        return node
    if node.get("items"):
        return dict(node, items=[with_new_numbers(i, renumbered, catalog) for i in node["items"]])
    return node


def with_twins(node, catalog):
    """A requisite naming one of a cross-listed pair ("MECENG C85", the same
    course as CIVENG C30) accepts the twin too: the two are one course."""
    if not node:
        return node
    if node["type"] == "course":
        twins = [t for t in (catalog.get(node["code"]) or {}).get("cross_listed") or [] if t in catalog]
        if twins:
            return {"type": "or", "items": [node] + [dict(node, code=t) for t in twins]}
        return node
    if node.get("items"):
        items = [with_twins(i, catalog) for i in node["items"]]
        if node["type"] == "or":
            # (An "or" that already names both twins: each once.)
            flat, seen = [], set()
            for item in items:
                for part in (item["items"] if item["type"] == "or" else [item]):
                    key = json.dumps(part, sort_keys=True)
                    if key not in seen:
                        seen.add(key)
                        flat.append(part)
            items = flat
        return dict(node, items=items)
    return node


def main():
    global MAJORS_DIR, OUTPUT_DIR
    sys.stdout.reconfigure(errors="replace")
    args = sys.argv[1:]
    campus = "ucsb"
    if "--campus" in args:
        if args.index("--campus") + 1 >= len(args):
            sys.exit("build_graph.py: --campus needs a campus id (%s)" % ", ".join(CAMPUS_PATHS))
        campus = args[args.index("--campus") + 1]
        args = [a for a in args if a not in ("--campus", campus)]
    if campus not in CAMPUS_PATHS:
        sys.exit("build_graph.py: unknown campus %r (known: %s)" % (campus, ", ".join(CAMPUS_PATHS)))
    paths = CAMPUS_PATHS[campus]
    MAJORS_DIR = paths["programs"]
    OUTPUT_DIR = os.path.join("site", "data", campus)
    with open(paths["prereqs"], encoding="utf-8") as f:
        prereqs = {c["code"]: c for c in json.load(f)["courses"]}
    with open(paths["courses"], encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    if paths.get("extra_courses"):
        catalog.update({c["code"]: c for c in with_extra_courses(list(catalog.values()), paths["extra_courses"])})
    written = {without_zeros(code): code for code in catalog}
    # (The site had a box for the other spelling, "CHEM 01HLA", which a student can
    # have marked as taken: it's a second code of the course.)
    spelled = {(code, written[without_zeros(code)]) for course in prereqs.values() for code in codes_in(course.get("requires"))
               if code not in catalog and without_zeros(code) in written}
    for course in prereqs.values():
        course["requires"] = with_catalog_zeros(course.get("requires"), catalog, written)
    if paths.get("renumbered"):
        with open(paths["renumbered"], encoding="utf-8") as f:
            renumbered = json.load(f)["courses"]
        for course in prereqs.values():
            course["requires"] = with_new_numbers(course.get("requires"), renumbered, catalog)
    if paths.get("twins"):
        for course in prereqs.values():
            course["requires"] = with_twins(course.get("requires"), catalog)
    if paths.get("old_courses") and os.path.exists(paths["old_courses"]):
        with open(paths["old_courses"], encoding="utf-8") as f:
            OLD_COURSES.update({c["code"]: c for c in json.load(f)["courses"]})
        global RETIRED_KNOWN
        RETIRED_KNOWN = True
    more = sorted(spelled)
    if paths.get("other_codes"):
        with open(paths["other_codes"], encoding="utf-8") as f:
            more += json.load(f)["pairs"]
    SAME_COURSES.update(same_courses(catalog, more))
    if paths.get("replaced"):
        with open(paths["replaced"], encoding="utf-8") as f:
            REPLACED.update(json.load(f)["replaced"])
    # (Two files a campus may have: courses of which only one earns credit, and
    # courses its catalog marks as repeatable in a field and not in the text.)
    for name, take in (("no_double_credit.json", lambda found: ONE_CREDIT.extend(found["rules"])),
                       ("repeatable.json", lambda found: [catalog[c].update(repeats=True) for c in found["codes"] if c in catalog])):
        path = os.path.join("data", name) if campus == "ucsb" else os.path.join("data", campus, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                take(json.load(f))
    if paths["offering_overrides"]:
        with open(paths["offering_overrides"], encoding="utf-8") as f:
            OFFERING_OVERRIDES.update(json.load(f)["courses"])
    known = sum(1 for code, info in catalog.items() if offered_for(code, info))
    print("Courses with known offering quarters: %d of %d (catalog field %d, course text %d, hand corrections %d)" % (
        known, len(catalog), sum(1 for c in catalog.values() if c.get("offered")),
        sum(1 for code, c in catalog.items() if not c.get("offered") and code not in OFFERING_OVERRIDES and offered_for(code, c)),
        len(OFFERING_OVERRIDES)))
    with open(os.path.join(MAJORS_DIR, "index.json"), encoding="utf-8") as f:
        everything = json.load(f)["majors"]
    index = [m for m in everything if m["structured"]]

    wanted = [a.removesuffix(".json") for a in args]
    if wanted:
        index = [m for m in index if m["file"][:-5] in wanted]

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not wanted:
        # Start clean, so graphs for programs that were retired don't linger.
        for old in os.listdir(OUTPUT_DIR):
            if old.endswith(".json") and old not in KEEP_IN_DATA:
                os.remove(os.path.join(OUTPUT_DIR, old))
    listing = []
    catalog_years = []
    for entry in index:
        with open(os.path.join(MAJORS_DIR, entry["file"]), encoding="utf-8") as f:
            major = json.load(f)
        graph = build_major(major, prereqs, catalog)
        catalog_years.append(graph["major"].get("catalog_year"))
        with open(os.path.join(OUTPUT_DIR, entry["file"]), "w", encoding="utf-8") as f:
            json.dump(graph, f, ensure_ascii=False, separators=(",", ":"))
        listing.append({"id": entry["id"], "name": entry["name"], "kind": entry["kind"],
                        "department": entry["department"], "file": entry["file"],
                        "structured": True, **graph["stats"]})
    built = list(listing)

    if not wanted:
        # Programs with no course list in the catalog (College of Creative
        # Studies, Individual, Undeclared) are left out: the site only lists
        # programs it can draw.
        listing = sorted(listing, key=lambda m: m["name"])
        with open(os.path.join(OUTPUT_DIR, "majors.json"), "w", encoding="utf-8") as f:
            # The catalog year most programs use and the build date, for the
            # site's footer ("2026-27 General Catalog, data of 5 Dec 2026").
            years = Counter(graph_year for graph_year in catalog_years if graph_year)
            json.dump({"catalog_year": years.most_common(1)[0][0] if years else "",
                       "built": datetime.date.today().isoformat(),
                       "majors": listing}, f, indent=1, ensure_ascii=False)
        # For "Find a course" on the front page: every course that's part of
        # some program, its title, and the programs it's in. Each program is
        # its place in majors.json (0, 1, 2…), which keeps the file small.
        course_index = {}
        for position, entry in enumerate(listing):
            with open(os.path.join(OUTPUT_DIR, entry["file"]), encoding="utf-8") as f:
                for node in json.load(f)["nodes"]:
                    if node["in_major"] and node["status"] == "active":
                        entry = course_index.setdefault(node["id"], [node["title"], []])
                        entry[1].append(position)
                        if node.get("url") and len(entry) == 2:
                            entry.append(node["url"])       # [title, programs, catalog address]
        with open(os.path.join(OUTPUT_DIR, "course-index.json"), "w", encoding="utf-8") as f:
            json.dump(dict(sorted(course_index.items())), f, ensure_ascii=False, separators=(",", ":"))
        print("Course index: %d courses" % len(course_index))

    # The short requirement file and the campus comparison (build_reqindex.py).
    import build_reqindex
    build_reqindex.write([campus])

    kinds = {}
    for m in built:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    print("Built %d graph(s) in %s (%s)" % (len(built), OUTPUT_DIR,
          ", ".join("%d %ss" % (n, kind) for kind, n in sorted(kinds.items()))))
    skipped = sum(not e["structured"] for e in everything)
    if skipped and not wanted:
        print("Left out %d with no course list in the catalog" % skipped)
    for m in built[:10] if len(built) <= 10 else []:
        print("  %-45s %3d courses + %2d outside, %3d edges, %2d columns" % (
            m["name"], m["courses_in_major"], m["outside_prerequisites"], m["edges"], m["columns"]))

    loops = []
    for m in built:
        with open(os.path.join(OUTPUT_DIR, m["file"]), encoding="utf-8") as f:
            for cycle in json.load(f)["loops"]:
                if cycle not in loops:
                    loops.append(cycle)
    if loops:
        print("Prerequisite loops found (likely parsing mistakes; add an override):")
        for cycle in loops:
            print("  " + " -> needs -> ".join(cycle))
    else:
        print("No prerequisite loops.")


if __name__ == "__main__":
    main()
