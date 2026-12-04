"""
build_majors.py (UC Riverside): the translated majors and minors as program files.

    python pipeline/campuses/ucr/build_majors.py [--unfixed]

Reads   data/ucr/majors_translated/*.json   the programs, translated from the
                                            catalog's prose (data/ucr/TRANSLATE.md;
                                            checked by check_translations.py)
        data/ucr/raw_courses.json           the catalog's courses (extract.py)
        data/ucr/section_choices.json       hand fixes from the audits
Writes  data/ucr/programs/<name>.json       one file per major or minor, in the
                                            format every campus uses
        data/ucr/programs/index.json

Riverside's catalog is a PDF whose majors are written as numbered prose
("1. Lower-division requirements (65 units minimum) a) ENGR 001-I b) CS 010A,
CS 010B, ..."). There are no tables to read, so every program was translated
from the text that program_text.py cuts out, in the node format of the other
campuses. Here the translations are made ready: a course written as a plain
string becomes a course node with its status, "any"/"range" items become the
courses they stand for (UC Davis's helper), a segment of a topics course
("ENGR 001I") becomes the topics course ("ENGR 001"), and the hand fixes are
applied (Davis's "replace"/"remove" and Berkeley's "edits").

--unfixed writes the files without the hand fixes to data/ucr/raw/unfixed/,
which is what a hand fix is written against.
"""

import glob
import importlib.util
import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

import build_majors as shared   # noqa: E402  (pipeline/build_majors.py: file names, summaries)

TRANSLATED_DIR = os.path.join("data", "ucr", "majors_translated")
COURSES = os.path.join("data", "ucr", "raw_courses.json")
SECTION_CHOICES = os.path.join("data", "ucr", "section_choices.json")
OUTPUT_DIR = os.path.join("data", "ucr", "programs")
UNFIXED_DIR = os.path.join("data", "ucr", "raw", "unfixed")
CATALOG_URL = "https://documents.ucr.edu/registrar/UCR%20Catalog%202026-2027_updated.pdf"
CATALOG_YEAR = "2026-27"
DEGREE_NAMES = {"BA": "B.A.", "BS": "B.S.", "BA/BS": "B.A./B.S.", "Minor": "Minor"}


def campus_module(campus, name):
    """Another campus's converter, loaded by its path (every campus has a
    build_majors module)."""
    path = os.path.join(PIPELINE, "campuses", campus, "build_majors.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


davis = campus_module("ucd", "ucd_build_majors")
santa_cruz = campus_module("ucsc", "ucsc_build_majors")


def aliases_of(catalog):
    """{code: listed code} for codes the catalog names only as the
    cross-listing of another course ("CLA 121" is listed as CPAC 121,
    "Cross-listed with CLA 121 ...")."""
    found = {}
    for code, info in catalog.items():
        for twin in info.get("cross_listed") or []:
            if twin not in catalog:
                found.setdefault(twin, code)
    return found


def catalog_code(code, catalog, topics, aliases):
    """The catalog's code for a code as a program's text prints it: a
    topics segment ("ENGR 001I") is its topics course, a printed form with
    one zero too many ("MATH 009HA", "PHYS 002LA") is the catalog's
    "MATH 09HA", a cross-listing is its listed twin."""
    if code in catalog:
        return code
    if code[:-1] in topics:
        return code[:-1]
    subject, number = code.split(" ", 1)
    # "MATH 009HA" for MATH 09HA; "CHEM 01HLB" and "CHEM 001HLC" for CHEM 1HLB, 1HLC.
    for zeros in (1, 2):
        if number.startswith("0" * zeros) and re.match(r"^\d+[A-Z]+$", number) and \
                "%s %s" % (subject, number[zeros:]) in catalog:
            return "%s %s" % (subject, number[zeros:])
    # "TFDP 198" for the internship TFDP 198I, when the catalog has no
    # other course of that number with a letter.
    lettered = [c for c in catalog if re.fullmatch(re.escape(code) + r"[A-Z]", c)]
    if len(lettered) == 1 and lettered[0].endswith("I"):
        return lettered[0]
    return aliases.get(code, code)


def expanded(node, catalog, topics, aliases):
    """Plain-string courses as course nodes, with the catalog's codes."""
    if isinstance(node, str):
        node = {"type": "course", "code": node}
    if node.get("type") == "course":
        return dict(node, code=catalog_code(node["code"], catalog, topics, aliases))
    out = dict(node)
    if "items" in node:
        out["items"] = [expanded(i, catalog, topics, aliases) for i in node["items"]]
    if "except" in node:
        out["except"] = [catalog_code(c, catalog, topics, aliases) for c in node["except"]]
    if out.get("limits"):
        out["limits"] = [planner_limit(limit, catalog, topics, aliases) for limit in out["limits"]]
    return out


def planner_limit(limit, catalog, topics, aliases):
    """A limit as the planner reads it. The translations write a unit cap as
    {"most": 1, "codes": [...], "units": 4} ("CS 179 (E-Z) (4 units
    maximum)"); the planner reads {"most": 4, "units": true, "codes": [...]}:
    when "units" is set, the count is in units."""
    limit = dict(limit, codes=[catalog_code(c, catalog, topics, aliases) for c in limit["codes"]])
    units = limit.get("units")
    if units is not None and type(units) is not bool:
        limit["most" if "most" in limit else "least"] = units
        limit["units"] = True
    return limit


def written_out(fixes, catalog, topics, aliases):
    """A program's hand fixes with their nodes written out as the
    translations are (plain-string courses as course nodes)."""
    if not fixes:
        return fixes
    fixes = json.loads(json.dumps(fixes))
    for fix in fixes.get("replace") or []:
        fix["node"] = expanded(fix["node"], catalog, topics, aliases)
    for edit in fixes.get("edits") or []:
        if edit.get("add"):
            edit["add"] = [expanded(n, catalog, topics, aliases) for n in edit["add"]]
    return fixes


def without_repeats(node):
    """A choice that names the same course twice (a topics course reached
    through two segments: "ENGR 001I or ENGR 001M") names it once."""
    if "items" not in node:
        return node
    items, seen = [], set()
    for item in (without_repeats(i) for i in node["items"]):
        key = item.get("code") if item.get("type") == "course" else None
        if key and key in seen and node.get("type") in ("choose", "units"):
            continue
        seen.add(key)
        items.append(item)
    node["items"] = items
    if node.get("type") == "choose" and node.get("count", 1) > len(items):
        node["count"] = len(items)
    if node.get("type") == "choose" and len(items) == 1 and node.get("count") == 1:
        kept = {k: node[k] for k in ("label", "notes", "optional", "may_share") if node.get(k)}
        return dict(items[0], **kept)
    return node


def with_shared_sections(result, fixes):
    """A fix's "shared" names sections whose courses may also count
    elsewhere: Mathematics's "Natural Sciences requirement" is met by the
    same CHEM 001A-C an option requires."""
    for name in (fixes or {}).get("shared") or []:
        section = next((s for s in result["sections"] if s["name"] == name), None)
        if section is None:
            print("WARNING: %s: section %r not found" % (result["name"], name))
            continue
        section["requirement"]["may_share"] = True


def with_twins_joined(node, catalog):
    """In a list to choose from, a course and its cross-listed twins
    ("ENSC 103" and "ENTX 103", listed one after the other) are one choice:
    the planner would otherwise count them as two courses."""
    if "items" not in node:
        return node
    node["items"] = [with_twins_joined(i, catalog) for i in node["items"]]
    if node.get("type") not in ("choose", "units"):
        return node
    if node.get("type") == "choose" and node.get("count") == 1:
        # A "one of" inside a "one of" ("BIOL 102 or BIOL 121/MCBL 121") is one list.
        flat = []
        for item in node["items"]:
            nested = item.get("type") == "choose" and item.get("count") == 1 and \
                not any(item.get(k) for k in ("label", "notes", "optional", "limits", "min_units"))
            flat += item["items"] if nested else [item]
        node["items"] = flat
        return node     # (twins in a "one of" are already one choice)

    def codes_of(item):
        if item.get("type") == "course":
            return [item["code"]]
        if item.get("type") == "choose" and item.get("count") == 1 and \
                all(i.get("type") == "course" for i in item["items"]) and not item.get("label"):
            # (Only a group of twins: "HIST 130A or HIST 130B" is two courses,
            # and RLST 135A and RLST 135B, their twins, don't join it.)
            codes = [i["code"] for i in item["items"]]
            if all(b in ((catalog.get(a) or {}).get("cross_listed") or []) for a in codes for b in codes if a != b):
                return codes
        return None

    groups = []     # [codes, items] or [None, [item]]
    for item in node["items"]:
        codes = codes_of(item)
        twins = set()
        for code in codes or []:
            twins |= set((catalog.get(code) or {}).get("cross_listed") or [])
        group = next((g for g in groups if g[0] and twins & set(g[0])), None)
        if group and codes:
            group[0] += codes
            group[1] += item["items"] if item.get("type") == "choose" else [item]
        else:
            groups.append([codes, item["items"][:] if codes and item.get("type") == "choose" else [item]])
    items = []
    for codes, members in groups:
        if len(members) == 1:
            items.append(members[0])
        elif codes and len(codes) > 1:
            items.append({"type": "choose", "count": 1, "items": members})
        else:
            items += members
    node["items"] = items
    if node.get("type") == "choose" and node.get("count", 1) > len(items):
        node["count"] = len(items)
    return node


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(COURSES, encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    topics = {c for c, info in catalog.items() if info.get("topics")}
    aliases = aliases_of(catalog)
    unfixed = "--unfixed" in sys.argv
    output_dir = UNFIXED_DIR if unfixed else OUTPUT_DIR
    choices = {}
    if os.path.exists(SECTION_CHOICES) and not unfixed:
        with open(SECTION_CHOICES, encoding="utf-8") as f:
            choices = json.load(f)["programs"]
    with_section_choices = davis.berkeley_corrections()

    os.makedirs(output_dir, exist_ok=True)
    for old in os.listdir(output_dir):
        if old.endswith(".json"):
            os.remove(os.path.join(output_dir, old))

    index, names = [], {}
    # A re-translation (rN.json, made after a department's text was cut out
    # of the PDF again) replaces the first translation (bN.json) of a
    # program with the same name.
    paths = sorted(glob.glob(os.path.join(TRANSLATED_DIR, "*.json")),
                   key=lambda p: (not os.path.basename(p).startswith("r"), p))
    for path in paths:
        with open(path, encoding="utf-8") as f:
            programs = json.load(f)["programs"]
        for program in programs:
            department = (program.get("departments") or ["?"])[0]
            pages = program.get("pages") or []
            name = program["name"]
            file_stem = shared.file_name(name)[:-5]
            if file_stem in names:
                if not os.path.basename(names[file_stem]).startswith("r"):
                    print("WARNING: %s and %s have the same name %r" % (names[file_stem], path, name))
                continue
            names[file_stem] = path
            result = {
                "id": shared.file_name(department)[:-5] + "__" + program["id"],
                "name": name, "type": program["type"], "kind": program["kind"],
                "departments": program.get("departments") or [], "catalog_year": CATALOG_YEAR,
                "source": CATALOG_URL + ("#page=%d" % pages[0] if pages else ""),
                "pages": pages, "narrative": list(program.get("narrative") or []),
                "sections": [],
            }
            for section in program["sections"]:
                requirement = davis.resolved(expanded(section["requirement"], catalog, topics, aliases), catalog)
                result["sections"].append({"name": section["name"], "requirement": requirement})
            fixes = written_out(choices.get(file_stem), catalog, topics, aliases)
            davis.with_replacements(result, fixes, catalog)
            with_section_choices(result, fixes, catalog)
            with_shared_sections(result, fixes)
            kept = []
            for section in result["sections"]:
                requirement = section["requirement"]
                davis.without_text_only_choices({"items": [requirement]})
                requirement = with_twins_joined(requirement, catalog)
                requirement = santa_cruz.without_single_option_choices(without_repeats(requirement))
                section["requirement"] = requirement
                kept.append(section)
            result["sections"] = kept
            result["courses"] = shared.course_summary(result)
            statuses = [c["status"] for c in result["courses"]]
            entry = {
                "id": result["id"], "name": name, "kind": program["kind"], "department": department,
                "file": file_stem + ".json", "source": result["source"], "structured": True,
                "courses": len(statuses), "inactive": statuses.count("inactive"), "unresolved": 0,
            }
            index.append(entry)
            with open(os.path.join(output_dir, entry["file"]), "w", encoding="utf-8") as f:
                json.dump(result, f, indent=1, ensure_ascii=False)

    index.sort(key=lambda e: e["name"])
    with open(os.path.join(output_dir, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"catalog_year": CATALOG_YEAR, "majors": index}, f, indent=1, ensure_ascii=False)
    for kind in ("major", "minor"):
        print("%ss written: %d" % (kind.capitalize(), sum(1 for e in index if e["kind"] == kind)))
    print("Courses referenced: %d; not in the catalog %d" % (sum(e["courses"] for e in index), sum(e["inactive"] for e in index)))


if __name__ == "__main__":
    main()
