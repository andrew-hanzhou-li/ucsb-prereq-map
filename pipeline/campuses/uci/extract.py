"""
extract.py (UC Irvine): the undergraduate courses out of the catalogue pages.

    python pipeline/campuses/uci/extract.py

Reads   data/uci/raw/courses/*.html       (from fetch.py: one page per subject)
Writes  data/uci/raw_courses.json         one record per undergraduate course,
                                          in the same shape as the other campuses

Each subject page lists its courses as blocks ("courseblock"). The first line
has the code, title and units ("COMPSCI 116. Computational Photography and
Vision. 4 Units."); then the description; then one line per field, each in a
span with its own class: detail-prereqs ("Prerequisite: ..."), detail-coreqs
("Corequisite: ..."), detail-same_as ("Same as ..."), detail-restrictions,
detail-overlaps_with, detail-concurrent, detail-gened, and others.

Course codes keep the catalogue's spelling: subjects can have spaces, "&" or
"/" in them ("I&C SCI 46", "CHC/LAT 115C"), and numbers aren't zero-padded.
Graduate (200 and up) and professional (300 and up) courses are left out.

"Concurrent: X" means the course meets together with X (an undergraduate and
a graduate version), not that X must be taken at the same time; that is
"Corequisite: X". The catalogue lists no terms: "offered" lists the quarters
a course was scheduled in from Fall 2024 to Winter 2027, from the terms
fetch_terms.py saves (Anteater API, from the Schedule of Classes).
"""

import html
import json
import os
import re
import sys
from urllib.parse import quote

RAW_DIR = os.path.join("data", "uci", "raw", "courses")
TERMS_DIR = os.path.join("data", "uci", "raw", "terms")
QUARTERS = ("Fall", "Winter", "Spring", "Summer")
FIRST_TERM = (2024, 4)          # Fall 2024 (year, quarter in calendar order)
OUTPUT = os.path.join("data", "uci", "raw_courses.json")
SITE = "https://catalogue.uci.edu"
CATALOG_YEAR = "2026-27"


def plain_text(fragment):
    """Text without tags, entities decoded, spaces collapsed."""
    text = re.sub(r"<br\s*/?>", " ", fragment or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([.,;)])", r"\1", text).replace("( ", "(")


def number_of(number):
    """The numeric part of a course number: "6D" -> 6, "H2A" -> 2."""
    digits = re.search(r"\d+", number)
    return int(digits.group()) if digits else 0


def field(block, name):
    """The text of one detail-<name> span, without its label."""
    match = re.search(r'detail-%s\b[^>]*>(.*?)</span>\s*(?:&#160;)*\s*</div>' % name, block, re.S)
    if not match:
        return ""
    inner = re.sub(r'^\s*<span class="label">[^<]*</span>', "", match.group(1))
    return plain_text(inner)


def codes_in(text):
    """Course codes in a "Same as" or "Overlaps with" line."""
    return [c.strip() for c in re.split(r"\s*,\s*|\s+and\s+", text.rstrip(". ")) if re.search(r"\d", c)]


def recent_quarters():
    """{code: set of quarter names} the course ran in since FIRST_TERM.
    Summer sessions ("Summer1", "Summer2", "Summer10wk") are all "Summer"."""
    order = {"Winter": 1, "Spring": 2, "Summer": 3, "Fall": 4}
    found = {}
    if not os.path.isdir(TERMS_DIR):
        return found
    for name in sorted(os.listdir(TERMS_DIR)):
        with open(os.path.join(TERMS_DIR, name), encoding="utf-8") as f:
            for code, terms in json.load(f).items():
                for term in terms:
                    year, season = term.split(" ", 1)
                    quarter = next((q for q in QUARTERS if season.startswith(q)), None)
                    if quarter and (int(year), order[quarter]) >= FIRST_TERM:
                        found.setdefault(code, set()).add(quarter)
    return found


def course_from_block(block):
    head = re.search(r"detail-code[^>]*>(.*?)</span>", block, re.S)
    code = plain_text(head.group(1) if head else "").rstrip(".").strip()
    if not re.match(r"^[A-Z][A-Z0-9&/ ]* [A-Z]{0,2}\d+[A-Z]*$", code):
        return None
    subject, number = code.rsplit(" ", 1)
    title = plain_text((re.search(r"detail-title[^>]*>(.*?)</span>", block, re.S) or [None, ""])[1]).rstrip(".").strip()
    hours = plain_text((re.search(r"detail-hours_html[^>]*>(.*?)</span>", block, re.S) or [None, ""])[1])
    units = re.sub(r"\s*Units?\.?$", "", hours).strip()
    description = plain_text((re.search(r'courseblockextra[^>]*>(.*?)</div>', block, re.S) or [None, ""])[1])
    prereq = field(block, "prereqs").rstrip(". ")
    coreq = field(block, "coreqs").rstrip(". ")
    same_as = re.sub(r"^Same as\s*", "", field(block, "same_as"))
    overlaps = re.sub(r"^Overlaps with\s*", "", field(block, "overlaps_with"))
    restrictions = field(block, "restrictions")
    gened = field(block, "gened").strip("()").rstrip(".")
    comments = " ".join(x for x in (restrictions, ("Overlaps with " + overlaps) if overlaps else "",
                                    field(block, "repeatability")) if x)
    return {
        "code": code, "subject": subject, "number": number,
        "level": "lower" if number_of(number) < 100 else "upper",
        "title": title, "units": units,
        "offered": [], "offered_source": "",
        "prereq_text": prereq,
        "coreq_text": coreq,
        "comments": comments,
        "description": description,
        "departments": [subject],
        "cross_listed": sorted(c for c in codes_in(same_as) if c != code),
        "overlaps": codes_in(overlaps),
        "tags": ["GE " + g.strip() for g in re.split(r"\s+and\s+|,\s*", gened) if g.strip()] if gened else [],
        "url": "%s/search/?P=%s" % (SITE, quote(code)),
    }


def main():
    sys.stdout.reconfigure(errors="replace")
    courses = {}
    subjects = set()            # every subject named, graduate ones and links included
    skipped_graduate = 0
    unread = []
    for name in sorted(os.listdir(RAW_DIR)):
        with open(os.path.join(RAW_DIR, name), encoding="utf-8") as f:
            page = f.read()
        # (A prerequisite links each course it names: "showCourse(this, 'MOL BIO 203')".)
        for name_ in re.findall(r"showCourse\(this, '([^']+)'\)", page):
            subjects.add(html.unescape(name_).rsplit(" ", 1)[0])
        for block in page.split('<div class="courseblock">')[1:]:
            course = course_from_block(block)
            if course is not None:
                subjects.add(course["subject"])
            if course is None:
                unread.append(plain_text(block[:200]))
                continue
            if number_of(course["number"]) >= 200:
                skipped_graduate += 1
                continue
            courses[course["code"]] = course
    quarters = recent_quarters()
    for code, course in courses.items():
        ran = quarters.get(code) or set()
        course["offered"] = [q for q in QUARTERS if q in ran]
        course["offered_source"] = "schedule 2024-27" if ran else ""
    # Cross listings both ways: the catalogue sometimes names the twin on one side only.
    for course in courses.values():
        for twin in course["cross_listed"]:
            if twin in courses and course["code"] not in courses[twin]["cross_listed"]:
                courses[twin]["cross_listed"] = sorted(courses[twin]["cross_listed"] + [course["code"]])
    result = sorted(courses.values(), key=lambda c: (c["subject"], number_of(c["number"]), c["number"]))
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"catalog_year": CATALOG_YEAR, "subjects": sorted(subjects), "courses": result}, f, indent=1, ensure_ascii=False)
    print("Wrote %s: %d undergraduate courses (%d graduate left out), %d with prerequisites, "
          "%d with corequisites, %d cross-listed, %d with recent quarters"
          % (OUTPUT, len(result), skipped_graduate, sum(1 for c in result if c["prereq_text"]),
             sum(1 for c in result if c["coreq_text"]), sum(1 for c in result if c["cross_listed"]),
             sum(1 for c in result if c["offered"])))
    for line in unread[:10]:
        print("  not read:", line[:120])


if __name__ == "__main__":
    main()
