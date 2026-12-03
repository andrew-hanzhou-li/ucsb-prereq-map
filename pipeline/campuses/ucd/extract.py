"""
extract.py (UC Davis): the undergraduate courses out of the catalog pages.

    python pipeline/campuses/ucd/extract.py

Reads   data/ucd/raw/courses/*.html       (from fetch.py)
Writes  data/ucd/raw_courses.json         one record per undergraduate course,
                                          in the same shape as the other campuses

Each subject page lists its courses as blocks: a heading ("ECS 036A — Introduction
to Programming (4 units)"), then lines with a label: "Course Description:",
"Prerequisite(s):", "Enrollment Restriction(s):", "Cross Listing:", and so on.

Course codes keep the catalog's spelling, with the zero padding ("ECS 036A"):
that's how the catalog, Schedule Builder and the prerequisite lines write them.
Graduate (200 and up) and professional (300 and up) courses are left out.

A course can have two versions on the page: the one that ended ("This version
has ended; see updated course, below.") and the current one. The current one is
kept. A course the catalog says is no longer offered from Fall 2026 is left
out; one that stops later in the year is kept, with a note.
"""

import html
import json
import os
import re
import sys

RAW_DIR = os.path.join("data", "ucd", "raw", "courses")
OUTPUT = os.path.join("data", "ucd", "raw_courses.json")
SITE = "https://catalog.ucdavis.edu"
CATALOG_YEAR = "2026-27"


def plain_text(fragment):
    """Text without tags, entities decoded, spaces collapsed."""
    text = re.sub(r"<br\s*/?>", " ", fragment or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def number_of(number):
    """The numeric part of a course number: "036A" -> 36, "H195" -> 195."""
    digits = re.search(r"\d+", number)
    return int(digits.group()) if digits else 0


def labelled_lines(block):
    """The block's "Label: text" lines, as {label: text}. Each line is one
    <li> (or <p>) that starts with its label in <em> or <i>."""
    lines = {}
    for match in re.finditer(r"<(li|p)\b[^>]*>(.*?)</\1>", block, re.S):
        inner = match.group(2)
        label = re.match(r"\s*(?:<span[^>]*>)?\s*<(?:em|i)>\s*([^<]+?)\s*:\s*</(?:em|i)>", inner)
        if not label:
            continue
        name = label.group(1).strip()
        text = plain_text(inner[label.end():])
        if name not in lines:              # (the page repeats the list, hidden)
            lines[name] = text
    return lines


def course_from_block(block, subject_page):
    code = plain_text((re.search(r"detail-code[^>]*>(.*?)</span>", block, re.S) or [None, ""])[1])
    if not re.match(r"^[A-Z]{2,4} \S+$", code):
        return None
    subject, number = code.split(" ", 1)
    title = plain_text((re.search(r"detail-title[^>]*>(.*?)</span>", block, re.S) or [None, ""])[1]).lstrip("— ").strip()
    hours = plain_text((re.search(r"detail-hours_html[^>]*>(.*?)</span>", block, re.S) or [None, ""])[1])
    units = re.sub(r"\s*units?\)?$", "", hours.strip("()")).strip()
    lines = labelled_lines(block)
    prereq = plain_text((re.search(r"detail-prerequisite[^>]*>(.*?)</p>", block, re.S) or [None, ""])[1])
    prereq = re.sub(r"^Prerequisite\(s\):\s*", "", prereq)
    ended = "This version has ended" in block
    stops = plain_text((re.search(r"detail-current_desc_effective_term[^>]*>(.*?)</", block, re.S) or [None, ""])[1])
    cross = re.findall(r"\b([A-Z]{2,4} \d{3}[A-Z]{0,3})\b", lines.get("Cross Listing", ""))
    restrictions = lines.get("Enrollment Restriction(s)") or lines.get("Enrollment Restrictions") or ""
    comments = " ".join(x for x in (restrictions, lines.get("Credit Limitation(s)", ""), stops) if x)
    return {
        "code": code, "subject": subject, "number": number,
        "level": "lower" if number_of(number) < 100 else "upper",
        "title": title, "units": units,
        "offered": [], "offered_source": "",
        "prereq_text": prereq.rstrip(". ") if prereq else "",
        "comments": comments,
        "description": lines.get("Course Description", ""),
        "departments": [subject],
        "cross_listed": sorted(c for c in cross if c != code),
        "tags": [],
        "url": "%s/courses-subject-code/%s/" % (SITE, subject_page),
        "_ended": ended, "_stops": stops,
    }


def main():
    sys.stdout.reconfigure(errors="replace")
    courses = {}
    skipped_graduate = skipped_gone = 0
    for name in sorted(os.listdir(RAW_DIR)):
        with open(os.path.join(RAW_DIR, name), encoding="utf-8") as f:
            page = f.read()
        for block in page.split('<div class="courseblock">')[1:]:
            course = course_from_block(block, name[:-len(".html")])
            if course is None:
                continue
            if number_of(course["number"]) >= 200:
                skipped_graduate += 1
                continue
            if "Fall Quarter 2026, this course is no longer offered" in course["_stops"]:
                skipped_gone += 1
                continue
            have = courses.get(course["code"])
            # (The current version wins over the one that ended.)
            if have and not have["_ended"] and course["_ended"]:
                continue
            courses[course["code"]] = course
    # Cross listings both ways: the catalog sometimes names the twin on one side only.
    for course in courses.values():
        for twin in course["cross_listed"]:
            if twin in courses and course["code"] not in courses[twin]["cross_listed"]:
                courses[twin]["cross_listed"] = sorted(courses[twin]["cross_listed"] + [course["code"]])
    result = []
    for course in courses.values():
        course.pop("_ended")
        course.pop("_stops")
        result.append(course)
    result.sort(key=lambda c: (c["subject"], number_of(c["number"]), c["number"]))
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"catalog_year": CATALOG_YEAR, "courses": result}, f, indent=1, ensure_ascii=False)
    print("Wrote %s: %d undergraduate courses (%d graduate left out, %d no longer offered), "
          "%d with prerequisites, %d cross-listed"
          % (OUTPUT, len(result), skipped_graduate, skipped_gone,
             sum(1 for c in result if c["prereq_text"]), sum(1 for c in result if c["cross_listed"])))


if __name__ == "__main__":
    main()
