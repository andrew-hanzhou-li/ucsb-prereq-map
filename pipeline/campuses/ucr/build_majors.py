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


CODE = r"[A-Z]{2,5} (?:\d{3}[A-Z]{0,3}|\d{2}[A-Z]{1,3}|\d[A-Z]{2,3})"


def versions_of(catalog):
    """{code: its other versions}: a course and its summer, writing or honors
    version (ANTH 127 and ANTH 127S, HIST 010 and HIST 010W, RLST 013 and
    RLST 013H): one subject, a number that differs by one S, W or H, the same
    title and units, and each entry says "Credit is awarded for one of ..."
    with the other. A student gets credit for one of them only."""
    def credit_codes(info):
        found = set()
        for sentence in re.findall(r"Credit is awarded for (?:only )?one of (?!the following sequences)([^.]*)", info.get("description") or ""):
            found |= set(re.findall(CODE, sentence))
        return found

    def one_letter_more(short, long):
        return any(long[:i] + long[i + 1:] == short for i in range(len(long)) if long[i] in "SWH")
    versions = {}
    for code, info in catalog.items():
        subject, number = code.split(" ")
        for other in credit_codes(info):
            if other == code or other not in catalog or not other.startswith(subject + " "):
                continue
            o = catalog[other]
            if (one_letter_more(number, other.split(" ")[1]) or one_letter_more(other.split(" ")[1], number)) and \
                    code in credit_codes(o) and o["title"].lower() == info["title"].lower() and o["units"] == info["units"]:
                versions.setdefault(code, set()).add(other)
                versions.setdefault(other, set()).add(code)
    return versions


def with_versions_joined(node, versions):
    """In a list of several courses, a course and its other version ("ANTH 127
    or ANTH 127S", two items of "two courses from ...") are one choice: credit
    is given for one of them. In a list counted in units, at most one of them
    counts."""
    if "items" not in node:
        return node
    node["items"] = [with_versions_joined(i, versions) for i in node["items"]]
    if node.get("type") not in ("choose", "units") or (node.get("type") == "choose" and node.get("count") == 1):
        return node
    codes = [i.get("code") if i.get("type") == "course" else None for i in node["items"]]
    groups = []
    for code in codes:
        if code and code in versions and not any(code in g for g in groups):
            group = [code] + [c for c in codes if c and c != code and c in versions[code]]
            if len(group) > 1:
                groups.append(group)
    for group in groups:
        if node["type"] == "units":
            limits = node.setdefault("limits", [])
            if not any(limit.get("most") == 1 and set(limit["codes"]) == set(group) for limit in limits):
                limits.append({"most": 1, "codes": group})
            continue
        at = codes.index(group[0])
        joined = {"type": "choose", "count": 1, "items": [i for i in node["items"] if i.get("code") in group]}
        node["items"] = [joined if k == at else i for k, i in enumerate(node["items"]) if k == at or i.get("code") not in group]
        codes = [i.get("code") if i.get("type") == "course" else None for i in node["items"]]
    return node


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
    versions = versions_of(catalog)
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
                requirement = with_versions_joined(with_twins_joined(requirement, catalog), versions)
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
