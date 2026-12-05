"""
old_catalogs.py (UC Riverside): courses that earlier catalogs list and the current one doesn't.

    python pipeline/campuses/ucr/old_catalogs.py

Reads   data/ucr/raw/old/<2025-26>-columns.txt   an earlier year's catalog (<year>.pdf from
                                                 OLD_CATALOGS), column by column:
                                                 pdf_text.py <pdf> <out> 1
        data/ucr/raw_courses.json                the current catalog's courses
Writes  data/ucr/old_courses.json                one record per retired course

A requirement can name a course that the current catalog no longer lists
(SOC 003, TFDP 020, CHEM 112A). A junior or senior may have taken it
before it was retired; the planner lets them mark it taken, and shows what
it was: its title, units and description from the newest earlier catalog
that lists it, the year of that catalog, and a link to its page there.
Retired courses are never planned (they aren't offered).

The earlier catalogs are on the Registrar's archive page
(https://registrar.ucr.edu/registering/catalog); OLD_CATALOGS names the
years read and their addresses.
"""

import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OLD_DIR = os.path.join("data", "ucr", "raw", "old")
CURRENT = os.path.join("data", "ucr", "raw_courses.json")
OUTPUT = os.path.join("data", "ucr", "old_courses.json")
# Newest first: a course takes its record from the newest catalog that lists it.
OLD_CATALOGS = [
    ("2025-26", "https://documents.ucr.edu/registrar/UCR%20Catalog_2025-2026.pdf"),
    ("2024-25", "https://documents.ucr.edu/registrar/UCR_Catalog_2024-25_Updated.pdf"),
    ("2023-24", "https://documents.ucr.edu/registrar/UCR_Catalog_2023-24.pdf"),
    ("2022-23", "https://documents.ucr.edu/registrar/UCR_Catalog_2022-23.pdf"),
    ("2021-22", "https://documents.ucr.edu/registrar/UCR_Catalog_2021-22.pdf"),
    ("2020-21", "https://documents.ucr.edu/registrar/ucr_catalog_2020-2021.pdf"),
    ("2019-20", "https://documents.ucr.edu/registrar/UCR_Catalog_2019-2020.pdf"),
]


def extract_module():
    """extract.py, which reads the current catalog's entries the same way."""
    spec = importlib.util.spec_from_file_location("ucr_extract", os.path.join(HERE, "extract.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def courses_in(extract, year, url):
    """{code: record} for the undergraduate courses of one earlier catalog."""
    path = os.path.join(OLD_DIR, year + "-columns.txt")
    if not os.path.exists(path):
        print("WARNING: %s is missing; run pdf_text.py on the %s catalog first" % (path, year))
        return {}
    extract.PAGES.clear()       # (clean_lines records each line's page here)
    lines = extract.clean_lines(open(path, encoding="utf-8").read())
    found = {}
    for code, topics, title, units, text, page in extract.entries_of(lines):
        if extract.number_of(code.split(" ")[1]) >= 200:
            continue
        hours, prereq, description, cross = extract.fields_of(code, topics, title, units, text)
        record = {
            "code": code, "title": title, "units": units.replace(" to ", "-").replace(" or ", "-"),
            "prereq_text": prereq, "description": description[:600], "cross_listed": cross,
            "last_catalog": year, "url": "%s#page=%d" % (url, page),
        }
        # (Listed in two departments: keep the longer entry, as extract.py does.)
        if code not in found or len(text) > len(found[code]["description"]) + len(found[code]["prereq_text"]):
            found[code] = record
    return found


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(CURRENT, encoding="utf-8") as f:
        current = {c["code"] for c in json.load(f)["courses"]}
    extract = extract_module()
    retired = {}
    for year, url in OLD_CATALOGS:
        courses = courses_in(extract, year, url)
        new = 0
        for code, record in courses.items():
            if code not in current and code not in retired:
                retired[code] = record
                new += 1
        print("%s: %d undergraduate courses, %d not in the current catalog (new here)" % (year, len(courses), new))
    with open(OUTPUT, "w", encoding="utf-8") as out:
        json.dump({"about": "Courses earlier Riverside catalogs list and the current one doesn't (old_catalogs.py).",
                   "courses": sorted(retired.values(), key=lambda r: r["code"])}, out, indent=1, ensure_ascii=False)
    print("Wrote %s: %d retired courses" % (OUTPUT, len(retired)))


if __name__ == "__main__":
    main()
