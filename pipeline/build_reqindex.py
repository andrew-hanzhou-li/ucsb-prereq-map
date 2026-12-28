"""
build_reqindex.py: one small file per campus with every program's
requirements, for the features that look across programs:

  - "You're close to": the minors and majors a student is 1-3 courses
    away from (site/explore.js);
  - "Compare with another major": what carries over in a switch;
  - "Compare campuses": the same major at every UC (site/data/campuses.json).

    python3 pipeline/build_reqindex.py              (every campus)
    python3 pipeline/build_reqindex.py --campus ucd

It reads the program graphs in site/data/<campus>/ (written by
build_graph.py). build_graph.py runs it at its end; run it by hand only
after changing this file. It writes:

  site/data/<campus>/requirements.json
    {"programs": [{"file", "name", "kind", "department", "req": [...], "text": N}],
     "courses": {"MATH 3A": [units, "l" or "u"], ...},   (only the courses named)
     "same": {"STAT C100": "COMPSCI C100", ...}}         (one code for a course that has several)

A requirement is written short, because the file is downloaded whole:
    "MATH 3A"                   a course
    {"a": [...]}                all of
    {"c": N, "i": [...]}        N of
    {"u": N, "i": [...]}        N units from
Rules written only in words, and optional parts, are left out; "text"
counts the rules left out, so the site can say a program has more.

  site/data/campuses.json
    {"<campus>": [{"file", "name", "kind", "courses", "lower", "upper", "units"}]}
The fewest courses that finish each major and minor, and how many of
them are lower- and upper-division (from the index above, with the same
rules the site uses), for the campus comparison.
"""

import argparse
import json
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "site", "data")
CAMPUSES = ["ucsb", "ucsd", "ucla", "ucb", "ucd", "ucsc", "ucr", "uci", "ucm"]
DEFAULT_UNITS = 4
MAX_UNITS = 12      # more is a reading error in the source (UCR PSYC 112: 117)


def first_number(text):
    match = re.search(r"\d+(\.\d+)?", str(text or ""))
    return float(match.group()) if match else None


def compact(node, counts, most=None):
    """The short form of a requirement node, or None when it holds no course.
    `most`: {code: the most units the course can be taken for}."""
    most = most or {}
    if not node or node.get("optional"):
        return None
    kind = node.get("type")
    if kind == "course":
        return node.get("code") or None
    if kind == "text":
        counts["text"] += 1
        return None
    items = [c for c in (compact(i, counts, most) for i in node.get("items") or []) if c is not None]
    if not items:
        return None
    if kind == "all":
        return items[0] if len(items) == 1 else {"a": items}
    if kind == "choose":
        count = node.get("count") or 1
        if count >= len(items):
            return {"a": items}
        return {"c": count, "i": items}
    if kind == "units":
        # ("SAS 192, 2 units", a course taken for 1 to 12 units: it's one course.)
        if len(items) == 1 and isinstance(items[0], str) and most.get(items[0], 0) >= (node.get("units") or 0):
            return items[0]
        return {"u": node.get("units") or 0, "i": items}
    return None


def course_facts(graph, facts):
    for n in graph.get("nodes", []):
        units = first_number(n.get("units"))
        level = "u" if n.get("level") == "upper" else "l"
        facts.setdefault(n["id"], [units if units is not None else DEFAULT_UNITS, level])


# {code: the first of its codes}, from the graphs' `same_as` (same_courses.py).
def one_code(graph, same):
    groups = [(n["id"], n["same_as"]) for n in graph.get("nodes", []) if n.get("same_as")]
    for code, others in groups + list((graph.get("same_as") or {}).items()):
        codes = sorted([code] + others)
        same.update({c: codes[0] for c in codes[1:]})


def build_index(campus):
    folder = os.path.join(DATA, campus)
    with open(os.path.join(folder, "majors.json")) as f:
        listing = json.load(f)["majors"]
    programs, facts, same = [], {}, {}
    for entry in listing:
        if entry.get("kind") not in ("major", "minor"):
            continue      # UCSD's department course maps aren't programs
        path = os.path.join(folder, entry["file"])
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            graph = json.load(f)
        counts = {"text": 0}
        most = {n["id"]: float(re.findall(r"\d+(?:\.\d+)?", str(n.get("units") or "0"))[-1]) for n in graph.get("nodes", [])
                if re.search(r"\d", str(n.get("units") or ""))}
        req = [c for c in (compact(s.get("requirement"), counts, most) for s in graph["major"].get("sections", [])) if c is not None]
        course_facts(graph, facts)
        one_code(graph, same)
        programs.append({"file": entry["file"], "name": entry["name"], "kind": entry["kind"],
                         "department": entry.get("department", ""), "req": req, "text": counts["text"]})
    named = set()
    def codes(node):
        if isinstance(node, str):
            named.add(node)
        else:
            for item in node.get("a") or node.get("i") or []:
                codes(item)
    for program in programs:
        for node in program["req"]:
            codes(node)
    firsts = {same.get(c, c) for c in named}
    same = {c: first for c, first in sorted(same.items()) if first in firsts}
    for code in sorted(named):      # (units are looked up by the first code too)
        if code in same and code in facts:
            facts.setdefault(same[code], facts[code])
    return {"programs": programs, "courses": {c: facts[c] for c in sorted(named | firsts) if c in facts}, "same": same}


# An option of a list whose courses all count already, here or in another list.
def used_up(node, used, same):
    if isinstance(node, str):
        return same.get(node, node) in used
    return all(used_up(item, used, same) for item in node.get("a") or node["i"])


# The same "fewest courses" rule as site/explore.js (remaining()), so the
# comparison table and the site agree. Each course counts toward one list
# only (`used`, one code for each course), but a course required outright in two
# places is taken once. Returns the courses picked.
def fewest(node, facts, used, same):
    if isinstance(node, str):
        if same.get(node, node) in used:
            return []
        used.add(same.get(node, node))
        return [node]
    if "a" in node:
        return [c for item in node["a"] for c in fewest(item, facts, used, same)]
    items = [i for i in node["i"] if not used_up(i, used, same)]
    # Cheapest options first: a single course before a group of several.
    costs = sorted(((len(fewest(i, facts, set(used), same)), n) for n, i in enumerate(items)))
    picked, units = [], 0
    for _, n in costs:
        if "c" in node and len(picked) >= node["c"]:
            break
        if "u" in node and units >= node["u"]:
            break
        if used_up(items[n], used, same):
            continue        # (by an option just taken)
        got = fewest(items[n], facts, used, same)
        picked.append(got)
        units += sum(units_of(c, facts) for c in got)
    flat = [c for g in picked for c in g]
    if "u" in node and units < node["u"]:
        # Not enough listed courses for the units: a repeatable course again.
        per = units / len(flat) if flat else DEFAULT_UNITS
        flat += ["(again)"] * math.ceil((node["u"] - units) / (per or DEFAULT_UNITS))
    return flat


def units_of(code, facts):
    units = facts.get(code, [DEFAULT_UNITS])[0]
    return units if 0 < units <= MAX_UNITS else DEFAULT_UNITS


def summary(index):
    rows = []
    for p in index["programs"]:
        used = set()
        picked = [c for node in p["req"] for c in fewest(node, index["courses"], used, index["same"])]
        lower = sum(1 for c in picked if index["courses"].get(c, [0, "l"])[1] == "l")
        units = sum(units_of(c, index["courses"]) for c in picked)
        rows.append({"file": p["file"], "name": p["name"], "kind": p["kind"], "courses": len(picked),
                     "lower": lower, "upper": len(picked) - lower, "units": round(units), "text": p["text"]})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--campus", nargs="*", default=CAMPUSES)
    write(parser.parse_args().campus)


# build_graph.py calls this at its end, so the files never fall behind.
def write(campuses):
    table_path = os.path.join(DATA, "campuses.json")
    table = {}
    if os.path.exists(table_path):
        with open(table_path) as f:
            table = json.load(f)
    for campus in campuses:
        index = build_index(campus)
        out = os.path.join(DATA, campus, "requirements.json")
        with open(out, "w") as f:
            json.dump(index, f, separators=(",", ":"))
        table[campus] = summary(index)
        print("%-5s %d programs, %d courses, %d KB" % (campus, len(index["programs"]), len(index["courses"]),
                                                       os.path.getsize(out) // 1024))
    with open(table_path, "w") as f:
        json.dump({c: table[c] for c in CAMPUSES if c in table}, f, separators=(",", ":"))
    print("campuses.json %d KB" % (os.path.getsize(table_path) // 1024))


if __name__ == "__main__":
    main()
