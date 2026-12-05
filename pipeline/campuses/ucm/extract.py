"""
extract.py (UC Merced): one record per undergraduate course.

    python pipeline/campuses/ucm/extract.py

Reads   data/ucm/raw/catalog_clean.json  the 2026-27 General Catalog, saved
                                         on Andrew's computer (the catalog
                                         site answers a cloud machine with a
                                         firewall challenge)
        data/ucm/raw/schedule/*.json     the semesters each course ran in
                                         (fetch_terms.py)
Writes  data/ucm/raw_courses.json        the same record shape as the other
                                         campuses' raw_courses.json

Each catalog course page ends in a "Requisites and Restrictions" block, one
line per kind:

    Prerequisite Courses: CSE 015 and CSE 024 and (MATH 023 or MATH 023H)
    Prerequisite Courses with Concurrent Option: CSE 031 and (MATH 024 or MATH 041)
    Corequisite Courses: BIO 105
    Open only to the following class level(s):  - Junior  - Senior
    Open only to following major/minor(s):  - Anthropology (Undergraduate) - ANTH
    Course cannot be taken for credit after successfully completing: BIOE 103
    Cannot also be taken due to similarity of content: ENGR 190, ENGR 193
    Instructor Permission Required: Yes

The lines that limit who may enroll are joined into one `prereq_text`, each
under its own label, so the reader (build_prereqs.py) and the labels see the
same words. The two "cannot also be taken" lines aren't requisites: they go to
`overlaps` and `comments`.
"""

import json
import os
import re
import sys

CATALOG = os.path.join("data", "ucm", "raw", "catalog_clean.json")
SCHEDULE_DIR = os.path.join("data", "ucm", "raw", "schedule")
OUTPUT = os.path.join("data", "ucm", "raw_courses.json")
CATALOG_YEAR = "2026-27"
SEMESTERS = ("Fall", "Spring", "Summer")
# Banner term codes end in 10 (Spring), 20 (Summer) or 30 (Fall).
SEASON = {"10": "Spring", "20": "Summer", "30": "Fall"}

# The requisite lines, in the order they're joined into prereq_text.
PREREQ = "Prerequisite Courses"
CONCURRENT = "Prerequisite Courses with Concurrent Option"
COREQ = "Corequisite Courses"
LEVELS = "Open only to the following class level(s)"
MAJORS = "Open only to following major/minor(s)"
CONSENT = "Instructor Permission Required"
AFTER = "Course cannot be taken for credit after successfully completing"
SIMILAR = "Cannot also be taken due to similarity of content"


def number_of(number):
    """The numeric part of a course number: "036A" -> 36."""
    digits = re.search(r"\d+", number)
    return int(digits.group()) if digits else 0


def requisite_block(full_text):
    """{label: text} from the "Requisites and Restrictions" block. A label
    followed by a "- item" list (class levels, majors) gets the items joined
    with ", "; "For Army ROTC students only." lines are kept under "other"."""
    if "Requisites and Restrictions" not in full_text:
        return {}
    block = full_text.split("Requisites and Restrictions", 1)[1]
    found, current = {}, None
    for line in block.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("- ") and current:
            item = line[2:].strip()
            # "Anthropology (Undergraduate) - ANTH": the program's name, without its code.
            item = re.sub(r"\s+-\s+[A-Z]{2,6}$", "", item)
            found[current] = (found[current] + ", " if found[current] else "") + item
            continue
        label, colon, rest = line.partition(":")
        if colon and label in (PREREQ, CONCURRENT, COREQ, LEVELS, MAJORS, CONSENT, AFTER, SIMILAR):
            current = label
            found[label] = rest.strip()
        else:
            current = None
            found["other"] = (found.get("other", "") + " " + line).strip()
    return found


def course_details(full_text):
    """{"crosslisted": [...], "conjoined": [...], "notes": [...], "ge": [...]} from "Course Details"."""
    match = re.search(r"Course Details\n(.*?)(?:Requisites and Restrictions|\Z)", full_text, re.S)
    details = {"crosslisted": [], "conjoined": [], "notes": [], "ge": []}
    if not match:
        return details
    for line in match.group(1).split("\n"):
        line = line.strip()
        if line.startswith("Crosslisted with:"):
            details["crosslisted"] = codes_in(line.split(":", 1)[1])
        elif line.startswith("Conjoined with:"):
            details["conjoined"] = codes_in(line.split(":", 1)[1])
        elif line.startswith("- "):
            details["ge"].append(line[2:].strip())
        elif line and not line.startswith(("Repeats Allowed", "GE Requirements")):
            details["notes"].append(line)
    return details


def codes_in(text):
    return re.findall(r"\b[A-Z]{2,5} \d{3}[A-Z]{0,2}\b", text)


def prereq_text(block):
    """The lines that limit who may enroll, each with its label, joined by
    ". ". The class levels and majors are lists; consent is only "Yes"."""
    parts = []
    for label in (PREREQ, CONCURRENT, COREQ, LEVELS, MAJORS):
        if block.get(label):
            parts.append("%s: %s" % (label, block[label].strip().rstrip(".")))
    if block.get(CONSENT, "").lower().startswith("yes"):
        parts.append("Instructor Permission Required: Yes")
    if block.get("other"):
        parts.append(block["other"].strip().rstrip("."))
    return ". ".join(parts)


def recent_semesters():
    """{code: set of semester names} the course ran in."""
    found = {}
    if not os.path.isdir(SCHEDULE_DIR):
        return found
    for name in sorted(os.listdir(SCHEDULE_DIR)):
        with open(os.path.join(SCHEDULE_DIR, name), encoding="utf-8") as f:
            term = json.load(f)
        season = SEASON.get(term["term"][-2:])
        for code in term["courses"]:
            found.setdefault(code, set()).add(season)
    return found


def course_record(raw):
    code = raw["code"].strip()
    subject, number = code.rsplit(" ", 1)
    full = raw.get("full_text") or ""
    block = requisite_block(full)
    details = course_details(full)
    overlaps = codes_in(block.get(AFTER, "")) + codes_in(block.get(SIMILAR, ""))
    comments = []
    if block.get(AFTER):
        comments.append("Cannot be taken for credit after " + block[AFTER].rstrip(".") + ".")
    if block.get(SIMILAR):
        comments.append("Cannot also be taken (similar content): " + block[SIMILAR].rstrip(".") + ".")
    comments += [n.rstrip(".") + "." for n in details["notes"]]
    return {
        "code": code, "subject": subject, "number": number,
        "level": "lower" if number_of(number) < 100 else "upper",
        "title": (raw.get("title") or "").strip(),
        "units": (raw.get("units") or "").strip(),
        "offered": [], "offered_source": "",
        "prereq_text": prereq_text(block),
        "coreq_text": "",
        "comments": " ".join(comments),
        "description": (raw.get("description") or "").strip(),
        "departments": [subject],
        "cross_listed": sorted(c for c in details["crosslisted"] if c != code),
        "overlaps": sorted(set(overlaps)),
        "tags": ["GE " + g for g in details["ge"]],
        "url": raw.get("url") or "",
    }


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(CATALOG, encoding="utf-8") as f:
        catalog = json.load(f)
    courses = {}
    subjects = set()
    graduate = 0
    for raw in catalog["courses"].values():
        if not re.match(r"^[A-Z]{2,5} \d{3}[A-Z]{0,2}$", raw["code"].strip()):
            print("  not read:", raw["code"])
            continue
        subjects.add(raw["code"].split()[0])
        if number_of(raw["code"].split()[1]) >= 200:
            graduate += 1
            continue
        record = course_record(raw)
        courses[record["code"]] = record
    semesters = recent_semesters()
    for code, course in courses.items():
        ran = semesters.get(code) or set()
        course["offered"] = [s for s in SEMESTERS if s in ran]
        course["offered_source"] = "schedule 2024-27" if ran else ""
    # Cross listings both ways: the catalog sometimes names the twin on one side only.
    for course in courses.values():
        for twin in course["cross_listed"]:
            if twin in courses and course["code"] not in courses[twin]["cross_listed"]:
                courses[twin]["cross_listed"] = sorted(courses[twin]["cross_listed"] + [course["code"]])
    result = sorted(courses.values(), key=lambda c: (c["subject"], number_of(c["number"]), c["number"]))
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"catalog_year": CATALOG_YEAR, "subjects": sorted(subjects), "courses": result},
                  f, indent=1, ensure_ascii=False)
    print("Wrote %s: %d undergraduate courses (%d graduate left out), %d with requisites, "
          "%d cross-listed, %d with recent semesters"
          % (OUTPUT, len(result), graduate, sum(1 for c in result if c["prereq_text"]),
             sum(1 for c in result if c["cross_listed"]), sum(1 for c in result if c["offered"])))


if __name__ == "__main__":
    main()
