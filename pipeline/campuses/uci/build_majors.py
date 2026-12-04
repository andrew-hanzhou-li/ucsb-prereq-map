"""
build_majors.py (UC Irvine): the translated majors and minors as program files.

    python pipeline/campuses/uci/build_majors.py [--unfixed]

Reads   data/uci/majors_translated/*.json   the programs, translated from the
                                            page outlines (data/uci/TRANSLATE.md;
                                            checked by check_translations.py)
        data/uci/program_text/<stem>.txt    each outline's first lines: the page's address
        data/uci/raw_courses.json           the catalogue's courses (extract.py)
        data/uci/section_choices.json       hand fixes from the audits
Writes  data/uci/programs/<name>.json       one file per major or minor, in the
                                            format every campus uses
        data/uci/programs/index.json

Irvine's program pages have course tables, but the tables' counts and rules
are in comment rows written as prose ("Complete nine courses from the list
below"), so every program was translated from its outline, as at Riverside.
Here the translations are made ready: a course written as a plain string
becomes a course node with its status, "any"/"range" items become the
courses they stand for (UC Davis's helper), a code the catalogue lists only
as the "Same as" twin of another course becomes that course, and the hand
fixes are applied (Davis's "replace"/"remove", Berkeley's "edits" and
Riverside's "shared").

--unfixed writes the files without the hand fixes to data/uci/raw/unfixed/,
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

TRANSLATED_DIR = os.path.join("data", "uci", "majors_translated")
OUTLINE_DIR = os.path.join("data", "uci", "program_text")
COURSES = os.path.join("data", "uci", "raw_courses.json")
SECTION_CHOICES = os.path.join("data", "uci", "section_choices.json")
OUTPUT_DIR = os.path.join("data", "uci", "programs")
UNFIXED_DIR = os.path.join("data", "uci", "raw", "unfixed")
CATALOG_YEAR = "2026-27"


def campus_module(campus, name):
    """Another campus's converter, loaded by its path."""
    path = os.path.join(PIPELINE, "campuses", campus, "build_majors.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


davis = campus_module("ucd", "ucd_build_majors")
santa_cruz = campus_module("ucsc", "ucsc_build_majors")
riverside = campus_module("ucr", "ucr_build_majors")


def page_address(outline_name):
    """The program page's address, from the outline's "URL:" line."""
    path = os.path.join(OUTLINE_DIR, outline_name or "")
    if not outline_name or not os.path.exists(path):
        return "https://catalogue.uci.edu/"
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("URL: "):
                return line[5:].strip() or "https://catalogue.uci.edu/"
    return "https://catalogue.uci.edu/"


def with_slash_codes(node, catalog):
    """A row that writes two cross-listed courses as one code ("HUMAN/EDUC 52",
    "INTL ST/UPPP 115") is a choice of the two. (A subject can have a "/" of
    its own, "CHC/LAT 115C": only a code the catalogue lacks is split.)"""
    if isinstance(node, str):
        node = {"type": "course", "code": node}
    if node.get("type") == "course":
        code = node["code"]
        subjects, _, number = code.rpartition(" ")
        if code not in catalog and "/" in subjects:
            parts = ["%s %s" % (s.strip(), number) for s in subjects.split("/")]
            if all(p in catalog for p in parts):
                kept = {k: node[k] for k in ("label", "notes", "optional") if node.get(k)}
                return dict({"type": "choose", "count": 1, "items": [{"type": "course", "code": p} for p in parts]}, **kept)
        return node
    if node.get("type") == "range" and node.get("prefix"):
        return prefixed_range(node, catalog)
    out = dict(node)
    if "items" in node:
        items = []
        for item in node["items"]:
            made = with_slash_codes(item, catalog)
            # (A lettered range in a list to choose from joins that list: "three
            # of BIO SCI N110-N190" is three of those courses, not one.)
            if isinstance(item, dict) and item.get("type") == "range" and item.get("prefix") and \
                    node.get("type") in ("choose", "units") and not made.get("label"):
                items.extend(made["items"])
            else:
                items.append(made)
        out["items"] = items
    return out


def prefixed_range(node, catalog):
    """A range whose numbers carry a letter ("BIO SCI D103-D190": the D
    courses numbered 103 to 190) is those courses only; a plain range
    ignores letters."""
    letter = node["prefix"]
    skip = set(node.get("except") or [])
    codes = []
    for code, info in catalog.items():
        found = re.match(r"^([A-Z]*)(\d+)", info["number"])
        if info["subject"] == node["subject"] and found and found.group(1) == letter and \
                node.get("from", 0) <= int(found.group(2)) <= node.get("to", -1) and code not in skip:
            codes.append(code)
    kept = {k: node[k] for k in ("label", "notes", "optional") if node.get(k)}
    return dict({"type": "choose", "count": 1, "items": [{"type": "course", "code": c} for c in sorted(codes, key=shared.sort_key)]}, **kept)


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(COURSES, encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    aliases = riverside.aliases_of(catalog)
    topics = set()          # (Irvine has no topics segments in its codes.)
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
    # A re-translation (rN.json) replaces the first translation (bN.json)
    # of a program with the same name.
    paths = sorted(glob.glob(os.path.join(TRANSLATED_DIR, "*.json")),
                   key=lambda p: (not os.path.basename(p).startswith("r"), p))
    for path in paths:
        with open(path, encoding="utf-8") as f:
            programs = json.load(f)["programs"]
        for program in programs:
            department = (program.get("departments") or ["?"])[0]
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
                "source": page_address(program.get("source")),
                "outline": program.get("source"),       # (the outline it was translated from)
                "narrative": list(program.get("narrative") or []),
                "sections": [],
            }
            for section in program["sections"]:
                node = riverside.expanded(with_slash_codes(section["requirement"], catalog), catalog, topics, aliases)
                result["sections"].append({"name": section["name"], "requirement": davis.resolved(node, catalog)})
            fixes = riverside.written_out(choices.get(file_stem), catalog, topics, aliases)
            for fix in (fixes or {}).get("replace") or []:
                fix["node"] = with_slash_codes(fix["node"], catalog)
            for edit in (fixes or {}).get("edits") or []:
                if edit.get("limits"):
                    edit["limits"] = [riverside.planner_limit(l, catalog, topics, aliases) for l in edit["limits"]]
                if edit.get("add"):
                    edit["add"] = [with_slash_codes(n, catalog) for n in edit["add"]]
            davis.with_replacements(result, fixes, catalog)
            with_section_choices(result, fixes, catalog)
            riverside.with_shared_sections(result, fixes)
            for section in result["sections"]:
                requirement = section["requirement"]
                davis.without_text_only_choices({"items": [requirement]})
                requirement = riverside.with_twins_joined(requirement, catalog)
                section["requirement"] = santa_cruz.without_single_option_choices(riverside.without_repeats(requirement))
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
    print("Courses referenced: %d; not in the catalogue %d" % (sum(e["courses"] for e in index), sum(e["inactive"] for e in index)))


if __name__ == "__main__":
    main()
