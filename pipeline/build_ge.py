"""
build_ge.py: general education requirements, one file per campus, for the
plan (site/ge.js).

    python3 pipeline/build_ge.py              (every campus with rules)
    python3 pipeline/build_ge.py --campus ucsb

It reads:
  data/ge/<campus>_rules.json    the rules, written by hand from the catalog
                                 (systems -> groups -> areas with counts)
  the GE areas of each course:   UCSB from data/ge/ucsb_courses.json
                                 (fetch_ge_ucsb.py); Davis from
                                 data/ge/ucd_courses.json (campuses/ucd/ge_tags.py);
                                 Santa Cruz, Irvine and Merced from the "tags"
                                 in their raw_courses.json
  the catalog's courses          for each course's title, units and terms

and writes site/data/<campus>/ge.json:
  {"source", "note", "systems": [...the rules...],
   "courses": {"ANTH 2": [["D", "NWC"], "Introductory Cultural Anthropology", "4", ["Fall"]], ...}}

Only courses still in the catalog are written. A rule's area matches a
course when the course carries the area's key, or one of its "tags".
"""

import argparse
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GE_DATA = os.path.join(ROOT, "data", "ge")
SITE_DATA = os.path.join(ROOT, "site", "data")


def raw_courses(campus):
    path = os.path.join(ROOT, "data", "raw_courses.json") if campus == "ucsb" else \
        os.path.join(ROOT, "data", campus, "raw_courses.json")
    with open(path) as f:
        data = json.load(f)
    items = data if isinstance(data, list) else data.get("courses", data)
    if isinstance(items, dict):
        items = list(items.values())
    return {c["code"]: c for c in items if isinstance(c, dict) and c.get("code")}


# Each campus's GE areas per course: {code: [area keys]}.
def ucsb_areas(catalog):
    with open(os.path.join(GE_DATA, "ucsb_courses.json")) as f:
        return json.load(f)["courses"]


def ucsc_tag(tag):
    """Santa Cruz: "CC", "PE-H", "PR-C"; "CC, ER" is two; "C1" is the old name of C."""
    return [{"C1": "C"}.get(t.strip(), t.strip()) for t in tag.split(",") if t.strip()]


UCI_ROMAN = {"IA": "Ia", "IB": "Ib", "II": "II", "III": "III", "IV": "IV", "VA": "Va", "VB": "Vb",
             "VI": "VI", "VII": "VII", "VIII": "VIII"}


def uci_tag(tag):
    """Irvine: "GE Ib", "GE VA", "GE V.B", "GE (VII or VIII)", "GE IB AND VII"
    -> the categories ("III or IV": the course counts for one of them)."""
    words = re.sub(r"^GE\s*", "", tag).replace("(", " ").replace(")", " ").replace(".", "")
    out = []
    for part in re.split(r"\s+(?:or|and)\s+", words, flags=re.I):
        key = UCI_ROMAN.get(part.strip().upper())
        if key:
            out.append(key)
    return out


def ucm_tag(tag):
    """Merced: "GE Approaches to Knowledge: Life Science" -> without "GE "."""
    return [tag[3:].strip()] if tag.startswith("GE ") else []


def ucd_areas(catalog):
    with open(os.path.join(GE_DATA, "ucd_courses.json")) as f:
        return json.load(f)["courses"]


def tag_lists(rewrite):
    """Areas from each course's catalog tags, through `rewrite(tag)` -> [area keys]."""
    def read(catalog):
        out = {}
        for code, course in catalog.items():
            keys = sorted({k for t in course.get("tags") or [] for k in rewrite(t)})
            if keys:
                out[code] = keys
        return out
    return read


AREA_SOURCES = {
    "ucsb": ucsb_areas,
    "ucsc": tag_lists(ucsc_tag),
    "uci": tag_lists(uci_tag),
    "ucm": tag_lists(ucm_tag),
    "ucd": ucd_areas,       # pipeline/campuses/ucd/ge_tags.py
}


def build(campus):
    with open(os.path.join(GE_DATA, campus + "_rules.json")) as f:
        rules = json.load(f)
    catalog = raw_courses(campus)
    areas = AREA_SOURCES[campus](catalog)
    wanted = set()
    for system in rules["systems"]:
        for group in system["groups"]:
            for area in group["areas"]:
                wanted.update(area.get("tags") or [area["key"]])
    courses = {}
    for code, keys in sorted(areas.items()):
        keys = [k for k in keys if k in wanted]
        course = catalog.get(code)
        if not keys or not course:
            continue
        courses[code] = [keys, course.get("title", ""), str(course.get("units") or ""), course.get("offered") or []]
    out = {k: rules[k] for k in ("source", "note", "checked") if k in rules}
    out["systems"] = rules["systems"]
    out["courses"] = courses
    path = os.path.join(SITE_DATA, campus, "ge.json")
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"), ensure_ascii=False)
    counts = {}
    for keys, *_ in courses.values():
        for k in keys:
            counts[k] = counts.get(k, 0) + 1
    print("%-5s %d courses, %d KB: %s" % (campus, len(courses), os.path.getsize(path) // 1024,
                                          ", ".join("%s %d" % kv for kv in sorted(counts.items()))))


def campuses_with_rules():
    return sorted(re.sub(r"_rules\.json$", "", f) for f in os.listdir(GE_DATA) if f.endswith("_rules.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--campus", nargs="*", default=None)
    for campus in parser.parse_args().campus or campuses_with_rules():
        build(campus)


if __name__ == "__main__":
    main()
