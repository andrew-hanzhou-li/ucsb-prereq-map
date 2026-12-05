"""
program_text.py (UC Merced): each undergraduate program page as a plain outline to translate.

    python pipeline/campuses/ucm/program_text.py

Reads   data/ucm/raw/catalog_clean.json   the catalog, saved on Andrew's computer;
                                          each program's page is already text
Writes  data/ucm/program_text/<stem>.txt  one outline per major or minor
        data/ucm/program_text/index.json  [{"stem", "name", "category", "url"}]

Merced's program pages are lists already ("## Section [30 Units]",
"### Group [20 units]", "Complete the following five courses:",
"- MATH 023: Vector Calculus Units: 4 or MATH 023H"). The outline is the
page's text with its address on top. Emphases are programs of their own in
the catalog, so there is one outline per page. Graduate degrees and the
"Programs" pages (honors, pathways) are left out.
"""

import json
import os
import re

CATALOG = os.path.join("data", "ucm", "raw", "catalog_clean.json")
OUT_DIR = os.path.join("data", "ucm", "program_text")
CATEGORIES = ("Undergraduate Degrees", "Minors")


def stem_of(name):
    """"Computer Science and Engineering, B.S." -> "computer-science-and-engineering-bs"."""
    words = re.sub(r"[^a-z0-9]+", "-", name.lower().replace(".", "")).strip("-")
    return words


def main():
    with open(CATALOG, encoding="utf-8") as f:
        catalog = json.load(f)
    os.makedirs(OUT_DIR, exist_ok=True)
    for old in os.listdir(OUT_DIR):
        os.remove(os.path.join(OUT_DIR, old))
    index = []
    for poid in catalog["program_order"]:
        program = catalog["programs"][poid]
        if program["category"] not in CATEGORIES:
            continue
        stem = stem_of(program["name"])
        text = program["text"].strip()
        with open(os.path.join(OUT_DIR, stem + ".txt"), "w", encoding="utf-8") as out:
            out.write("URL: %s\nCATEGORY: %s\nSCHOOL: %s\n\n%s\n" % (
                program["url"], program["category"], program.get("school_or_section") or "", text))
        index.append({"stem": stem, "name": program["name"], "category": program["category"], "url": program["url"]})
    with open(os.path.join(OUT_DIR, "index.json"), "w", encoding="utf-8") as out:
        json.dump(index, out, indent=1, ensure_ascii=False)
    print("Wrote %d outlines to %s (%d majors, %d minors)" % (
        len(index), OUT_DIR, sum(1 for i in index if i["category"] != "Minors"),
        sum(1 for i in index if i["category"] == "Minors")))


if __name__ == "__main__":
    main()
