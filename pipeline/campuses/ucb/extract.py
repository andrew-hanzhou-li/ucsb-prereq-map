"""
extract.py (UC Berkeley): read the downloaded catalog courses into a course list.

    python pipeline/campuses/ucb/extract.py

Reads   data/ucb/raw/courses.json      (from fetch.py)
Writes  data/ucb/raw_courses.json      every undergraduate course, in the same
                                       shape as UCSB's data/raw_courses.json

How a course record looks
-------------------------
Berkeley's catalog runs on Coursedog, like UCSB's. A record has:
    customFields.catalogCourseCode     "COMPSCI 61B"
    longName                           "Data Structures"
    credits.creditHours                {"min": 4, "max": 4}
    customFields.prerequisiteTextForCms  "COMPSCI 61A, COMPSCI 88, or ENGIN 7."
    requisites.requisitesSimple        the same requirement as rules (build_prereqs.py)
    career                             "Undergraduate" or "Graduate"

Graduate courses (career "Graduate", numbered 200 and up) are left out: the
site is for undergraduates.

Cross-listed courses have a "C" before the number and the same number and
title in each subject (COMPSCI C100, DATA C100, STAT C100); the catalog marks
them (customFields.crossListedCourse) but doesn't name the others, so they're
paired by number and title here.
"""

import collections
import html
import json
import os
import re

RAW = os.path.join("data", "ucb", "raw", "courses.json")
OUTPUT = os.path.join("data", "ucb", "raw_courses.json")
SITE = "https://undergraduate.catalog.berkeley.edu"


def plain_text(markup):
    """HTML -> one line of text."""
    text = re.sub(r"<[^>]+>", " ", markup or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def units_of(record):
    hours = (record.get("credits") or {}).get("creditHours") or {}
    low, high = hours.get("min"), hours.get("max")
    if low is None:
        return ""
    fmt = lambda x: str(int(x)) if float(x).is_integer() else str(x)
    return fmt(low) if high in (None, low) else fmt(low) + "-" + fmt(high)


def number_of(number):
    """"C100" -> 100, "61B" -> 61 (the digits, for the level and for sorting)."""
    digits = re.search(r"\d+", number)
    return int(digits.group(0)) if digits else 0


def requisite_text(record):
    """The requirement in words: the catalog's own sentence, and any
    corequisite marked so; recommended courses go to comments."""
    fields = record.get("customFields") or {}
    required, comments = [], []
    text = plain_text(fields.get("prerequisiteTextForCms"))
    if text:
        required.append(text.rstrip("."))
    for block in (record.get("requisites") or {}).get("requisitesSimple") or []:
        words = "; ".join(plain_text(r.get("value") if r.get("condition") == "freeformText" else r.get("name"))
                          for r in block.get("rules") or [])
        if not words:
            continue
        if block.get("type") == "Corequisite":
            required.append("(" + words.rstrip(".") + ") (may be taken concurrently)")
        elif block.get("type") == "Recommended":
            comments.append("Recommended: " + words)
    return "; and ".join(required), " ".join(comments)


def main():
    with open(RAW, encoding="utf-8") as f:
        records = json.load(f)["courses"]
    courses, skipped = [], 0
    for record in records:
        fields = record.get("customFields") or {}
        code = re.sub(r"\s+", " ", (fields.get("catalogCourseCode") or "").strip())
        if not code or record.get("career") != "Undergraduate" or number_of(code.rsplit(" ", 1)[1]) >= 200:
            skipped += 1
            continue
        subject, number = code.rsplit(" ", 1)
        prereq, comments = requisite_text(record)
        restriction = plain_text(fields.get("restrictionTextFromCms"))
        courses.append({
            "code": code, "subject": subject, "number": number,
            "level": "lower" if number_of(number) < 100 else "upper",
            "title": (record.get("longName") or "").strip(), "units": units_of(record),
            "offered": [], "offered_source": "",
            "prereq_text": prereq, "comments": " ".join(x for x in (comments, restriction) if x),
            "description": plain_text(record.get("description")),
            "departments": [subject], "cross_listed": [], "tags": [],
            "url": SITE + "/courses/" + str(record.get("courseGroupId") or ""),
            "group_id": str(record.get("courseGroupId") or ""),
            "cross_listed_flag": bool(fields.get("crossListedCourse")),
            "equivalent_group": fields.get("equivalentCourseGroupDisplayName") or "",
        })
    # Cross-listed: the same "C" number and title in several subjects.
    twins = collections.defaultdict(list)
    for course in courses:
        if course["cross_listed_flag"] and course["number"].startswith("C"):
            twins[(course["number"], course["title"].lower())].append(course["code"])
    # Some twins carry different numbers (CIVENG C30 = MECENG C85): the
    # catalog puts them in one "equivalent course group". Same title too, so
    # a loosely named group can't join different courses.
    equivalents = collections.defaultdict(list)
    for course in courses:
        if course["cross_listed_flag"] and course["equivalent_group"]:
            equivalents[(course["equivalent_group"], course["title"].lower())].append(course["code"])
    for course in courses:
        group = set(twins.get((course["number"], course["title"].lower())) or [])
        if course["cross_listed_flag"]:
            group |= set(equivalents.get((course["equivalent_group"], course["title"].lower())) or [])
        course["cross_listed"] = sorted(c for c in group if c != course["code"])
        del course["cross_listed_flag"]
        del course["equivalent_group"]
    courses.sort(key=lambda c: (c["subject"], number_of(c["number"]), c["number"]))
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"catalog_year": "2026-27", "courses": courses}, f, indent=1, ensure_ascii=False)
    print("Wrote %s: %d undergraduate courses (%d graduate left out), %d with requisites, %d cross-listed"
          % (OUTPUT, len(courses), skipped, sum(1 for c in courses if c["prereq_text"]),
             sum(1 for c in courses if c["cross_listed"])))


if __name__ == "__main__":
    main()
