"""
build_majors.py (UC Berkeley): one file per bachelor's degree and minor.

    python pipeline/campuses/ucb/build_majors.py

Reads   data/ucb/raw/programs.json        (from fetch_programs.py)
        data/ucb/raw_courses.json         (from extract.py)
        data/ucb/program_overrides.json   hand corrections, as UCSB's (optional)
Writes  data/ucb/programs/<name>.json     e.g. computer-science-ba.json
        data/ucb/programs/index.json

Berkeley's catalog runs on Coursedog, like UCSB's, and stores requirements as
the same structured rules, so the conversion is UCSB's (pipeline/build_majors.py,
its Converter). What differs:

- Which programs: Berkeley's records hold every plan the registrar has
  (graduate degrees, certificates, retired plans under short names like
  "Afr Amer Stds-Humanities"). Kept: current bachelor's degrees and minors
  whose catalog page lists requirements.
- Names: Berkeley names a program once for every degree ("Computer Science"
  is a BA and a PhD), so the degree is added: "Computer Science - BA".
- Each program's page: undergraduate.catalog.berkeley.edu/programs/<id>.
- Only the major's own sections: the UC, campus and college requirements
  (writing, American History, breadth) are left to the program's page.
"""

import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

import build_majors as shared   # noqa: E402  (pipeline/build_majors.py)

PROGRAMS = os.path.join("data", "ucb", "raw", "programs.json")
COURSES = os.path.join("data", "ucb", "raw_courses.json")
OVERRIDES = os.path.join("data", "ucb", "program_overrides.json")
OUTPUT_DIR = os.path.join("data", "ucb", "programs")
SITE = "https://undergraduate.catalog.berkeley.edu"

DEGREE_SHORT = {"Bachelor of Arts": "BA", "Bachelor of Science": "BS", "BA/BS": "BA/BS"}


def is_undergraduate(program):
    return (program.get("classification") == "Bachelor's Degree" or (program.get("degree") or "").startswith("Bachelor")
            or program.get("type") == "Minor") and not (program.get("degree") or "").startswith(("Master", "Doctor"))


def display_name(program):
    """"Computer Science" + "Bachelor of Arts" -> "Computer Science - BA"; a minor -> "… - Minor"."""
    name = re.sub(r"\s+", " ", program["name"]).strip()
    if program.get("type") == "Minor":
        return name + " - Minor"
    degree = DEGREE_SHORT.get(program.get("degree") or "")
    return name + " - " + degree if degree else name


def as_words(section):
    """A rule that points at a shared requirement set ("requisiteSets": a
    GPA or unit policy kept elsewhere in the catalog, not public) is shown as
    its name, in words, instead of as an unknown course."""
    def fix(rule):
        rule = dict(rule)
        if isinstance(rule.get("value"), dict) and rule["value"].get("condition") == "requisiteSets":
            return {"id": rule.get("id"), "condition": "freeformText", "name": rule.get("name") or "",
                    "value": (rule.get("name") or "See the program's page in the catalog.").strip()}
        if rule.get("subRules"):
            rule["subRules"] = [fix(r) for r in rule["subRules"]]
        return rule
    return dict(section, rules=[fix(r) for r in section.get("rules") or []])


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(PROGRAMS, encoding="utf-8") as f:
        data = json.load(f)
    with open(COURSES, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    active = {c["code"] for c in courses}
    units = {}
    for c in courses:
        numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(c.get("units") or ""))]
        if numbers:
            units[c["code"]] = min(numbers)
    overrides = {}
    if os.path.exists(OVERRIDES):
        with open(OVERRIDES, encoding="utf-8") as f:
            overrides = json.load(f)["programs"]

    converter = shared.Converter(data, active, overrides, units)
    dept_names = data.get("department_names") or {}
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for old in os.listdir(OUTPUT_DIR):
        if old.endswith(".json"):
            os.remove(os.path.join(OUTPUT_DIR, old))

    current = [p for p in data["programs"] if is_undergraduate(p) and p.get("status") == "Active"
               and (p.get("requisites") or {}).get("requisitesSimple")]
    for program in current:
        program["name"] = display_name(program)
        # Only the major's own requirements: the UC, campus and college
        # requirements (writing, American History, breadth) are shared sets
        # every student meets, listed on each program's page.
        sections = program["requisites"]["requisitesSimple"]
        program["requisites"] = dict(program["requisites"], requisitesSimple=[
            as_words(s) for s in sections if s.get("requirementLevel") in ("majorRequirements", None)])
    name_counts = {}
    for program in current:
        name_counts[program["name"]] = name_counts.get(program["name"], 0) + 1

    index = []
    for program in current:
        result = converter.program(program)
        result["source"] = SITE + "/programs/" + program["programGroupId"]
        name_for_file = result["name"] + (" " + result["id"] if name_counts[program["name"]] > 1 else "")
        if not result["sections"]:
            continue
        statuses = [c["status"] for c in result["courses"]]
        entry = {
            "id": result["id"], "name": result["name"], "kind": result["kind"],
            "department": shared.department_name(result["departments"], dept_names),
            "file": shared.file_name(name_for_file), "source": result["source"], "structured": True,
            "courses": len(statuses), "inactive": statuses.count("inactive"),
            "unresolved": statuses.count("unresolved"),
        }
        index.append(entry)
        with open(os.path.join(OUTPUT_DIR, entry["file"]), "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1, ensure_ascii=False)

    index.sort(key=lambda e: e["name"])
    with open(os.path.join(OUTPUT_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"catalog_id": data["catalog_id"], "fetched_at": data["fetched_at"], "majors": index},
                  f, indent=1, ensure_ascii=False)
    for kind in ("major", "minor"):
        print("%ss written: %d" % (kind.capitalize(), sum(1 for e in index if e["kind"] == kind)))
    print("Courses referenced: %d; inactive %d; unresolved catalog ids %d"
          % (sum(e["courses"] for e in index), sum(e["inactive"] for e in index), sum(e["unresolved"] for e in index)))
    print("Repeated names (file names carry the id): %s" % sorted(n for n, k in name_counts.items() if k > 1))


if __name__ == "__main__":
    main()
