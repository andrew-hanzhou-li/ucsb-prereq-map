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
courses they stand for (pipeline/convert/rows.py), a segment of a topics course
("ENGR 001I") becomes the topics course ("ENGR 001"), and the hand fixes are
applied (Davis's "replace"/"remove" and Berkeley's "edits"; "narrative" adds
sentences of the catalog that apply to the whole program).

--unfixed writes the files without the hand fixes to data/ucr/raw/unfixed/,
which is what a hand fix is written against.
"""

import glob
import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

import build_majors as shared   # noqa: E402  (pipeline/build_majors.py: file names, summaries)
from convert import edits, rows, prose   # noqa: E402  (pipeline/convert/: code shared by several campuses)
from convert.prose import aliases_of, expanded, with_shared_sections, with_twins_joined, without_repeats, written_out   # noqa: E402  (pipeline/convert/)

TRANSLATED_DIR = os.path.join("data", "ucr", "majors_translated")
COURSES = os.path.join("data", "ucr", "raw_courses.json")
SECTION_CHOICES = os.path.join("data", "ucr", "section_choices.json")
OUTPUT_DIR = os.path.join("data", "ucr", "programs")
UNFIXED_DIR = os.path.join("data", "ucr", "raw", "unfixed")
CATALOG_URL = "https://documents.ucr.edu/registrar/UCR_Catalog_2026-2027_Updated_V2.pdf"
CATALOG_YEAR = "2026-27"
DEGREE_NAMES = {"BA": "B.A.", "BS": "B.S.", "BA/BS": "B.A./B.S.", "Minor": "Minor"}


def with_lettered_courses(node, numbers, catalog):
    """The catalog writes "ANTH 115E-Z" for every lettered course of a number
    (ANTH 115E North American Prehistory, ANTH 115M Prehistory of California,
    ...), each a course of its own. A list that names the bare number gets
    them too; required by itself, the number becomes "one of" them."""
    items = []
    for item in node.get("items") or []:
        items.append(with_lettered_courses(item, numbers, catalog))
        if item.get("code") not in numbers:
            continue
        lettered = [rows.course_node(c, catalog) for c in sorted(catalog) if re.fullmatch(re.escape(item["code"]) + "[E-Z]", c)]
        if node["type"] in ("choose", "units"):
            have = {i.get("code") for i in node["items"]}
            items += [c for c in lettered if c["code"] not in have]
        elif lettered:
            items[-1] = {"type": "choose", "count": 1, "items": [items[-1]] + lettered}
    return dict(node, items=items) if "items" in node else node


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
    with_section_choices = edits.with_section_choices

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
                requirement = rows.resolved(expanded(section["requirement"], catalog, topics, aliases), catalog)
                result["sections"].append({"name": section["name"], "requirement": requirement})
            fixes = written_out(choices.get(file_stem), catalog, topics, aliases)
            # (A rule of the whole program that the translation left out:
            # "Juries are mandatory for ... the Performance Track".)
            result["narrative"] += [note for note in (fixes or {}).get("narrative") or [] if note not in result["narrative"]]
            rows.with_replacements(result, fixes, catalog)
            with_section_choices(result, fixes, catalog)
            with_shared_sections(result, fixes)
            for section in result["sections"] if (fixes or {}).get("lettered") else []:
                section["requirement"] = with_lettered_courses(section["requirement"], fixes["lettered"], catalog)
            kept = []
            for section in result["sections"]:
                requirement = section["requirement"]
                rows.without_text_only_choices({"items": [requirement]})
                requirement = with_twins_joined(requirement, catalog)
                requirement = prose.without_single_option_choices(without_repeats(requirement))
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
