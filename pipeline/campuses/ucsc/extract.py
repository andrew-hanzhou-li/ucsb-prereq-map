"""
extract.py (UC Santa Cruz): the undergraduate courses out of the catalog pages.

    python pipeline/campuses/ucsc/extract.py

Reads   data/ucsc/raw/courses/*.html       (from fetch.py)
Writes  data/ucsc/raw_courses.json         one record per undergraduate course,
                                           in the same shape as the other campuses

Each subject page lists its courses as blocks: a heading (<h2 class="course-name">
with "CSE 101" and the title), the description, the credits, then labelled
fields: "Requirements" (the "Prerequisite(s): ..." line), "General Education
Code", "Instructor", "Repeatable for credit", "Quarter offered", and the
cross-listed codes.

Courses another department manages are repeated at the bottom of a page,
after "Cross-listed Courses"; they are read from their own department's page
instead. Graduate courses (200 and up) are left out.
"""

import html
import json
import os
import re
import sys

RAW_DIR = os.path.join("data", "ucsc", "raw", "courses")
OUTPUT = os.path.join("data", "ucsc", "raw_courses.json")
SITE = "https://catalog.ucsc.edu"
CATALOG_YEAR = "2026-27"
QUARTERS = {"Fall": "F", "Winter": "W", "Spring": "S", "Summer": "M"}


def plain_text(fragment):
    """Text without tags, entities decoded, spaces collapsed."""
    text = re.sub(r"<br\s*/?>", " ", fragment or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r" ([,;.])", r"\1", text)


def number_of(number):
    """The numeric part of a course number: "101M" -> 101, "5J" -> 5."""
    digits = re.search(r"\d+", number)
    return int(digits.group()) if digits else 0


def field(block, label):
    """The text under a block's <h4>label</h4>, or ""."""
    match = re.search(r"<h4>\s*%s\s*</h4>(.*?)</div>" % re.escape(label), block, re.S)
    return plain_text(match.group(1)) if match else ""


def course_from_block(block, subject_page):
    heading = re.search(r'<a href="([^"]+)"><span>([^<]+)</span>([^<]*)</a>', block)
    if not heading:
        return None
    code = plain_text(heading.group(2))
    if not re.match(r"^[A-Z]{2,5} \d+[A-Z]*$", code):
        return None
    subject, number = code.split(" ", 1)
    descriptions = [plain_text(d) for d in re.findall(r'<div class="desc">(.*?)</div>', block, re.S)]
    description = next((d for d in descriptions if d), "")
    credits = plain_text((re.search(r'<div class="credits">(.*?)</div>', block, re.S) or [None, ""])[1])
    requirements = field(block, "Requirements")
    prereq = ""
    comments = requirements
    found = re.search(r"Prerequisite\(s\):\s*(.*)$", requirements)
    if found:
        prereq = found.group(1).strip()
        comments = requirements[:found.start()].strip()
    quarters = field(block, "Quarter offered")
    offered = [QUARTERS[q.strip()] for q in quarters.split(",") if q.strip() in QUARTERS]
    cross = [plain_text(c) for c in re.findall(r'class="sc-crosslisted">(.*?)</p>', block, re.S)]
    return {
        "code": code, "subject": subject, "number": number,
        "level": "lower" if number_of(number) < 100 else "upper",
        "title": plain_text(heading.group(3)), "units": credits,
        "offered": offered, "offered_source": "catalog" if offered else "",
        "prereq_text": prereq.rstrip(". ") if prereq else "",
        "comments": comments,
        "description": description,
        "departments": [subject],
        "cross_listed": sorted(c for c in cross if c != code and re.match(r"^[A-Z]{2,5} \d+[A-Z]*$", c)),
        "tags": [t for t in [field(block, "General Education Code")] if t],
        "url": SITE + heading.group(1),
    }


def main():
    sys.stdout.reconfigure(errors="replace")
    courses = {}
    skipped_graduate = 0
    for name in sorted(os.listdir(RAW_DIR)):
        with open(os.path.join(RAW_DIR, name), encoding="utf-8") as f:
            page = f.read()
        # (Courses after this mark belong to other departments' pages.)
        page = page.split('<div class="cross-listed">')[0]
        for block in page.split('<h2 class="course-name">')[1:]:
            course = course_from_block(block, name[:-len(".html")])
            if course is None:
                continue
            if number_of(course["number"]) >= 200:
                skipped_graduate += 1
                continue
            courses[course["code"]] = course
    # Cross listings both ways: the catalog sometimes names the twin on one side only.
    for course in courses.values():
        for twin in course["cross_listed"]:
            if twin in courses and course["code"] not in courses[twin]["cross_listed"]:
                courses[twin]["cross_listed"] = sorted(courses[twin]["cross_listed"] + [course["code"]])
    result = sorted(courses.values(), key=lambda c: (c["subject"], number_of(c["number"]), c["number"]))
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"catalog_year": CATALOG_YEAR, "courses": result}, f, indent=1, ensure_ascii=False)
    print("Wrote %s: %d undergraduate courses (%d graduate left out), "
          "%d with prerequisites, %d with quarters, %d cross-listed"
          % (OUTPUT, len(result), skipped_graduate,
             sum(1 for c in result if c["prereq_text"]), sum(1 for c in result if c["offered"]),
             sum(1 for c in result if c["cross_listed"])))


if __name__ == "__main__":
    main()
