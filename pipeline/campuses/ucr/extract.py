"""
extract.py (UC Riverside): the undergraduate courses out of the catalog text.

    python pipeline/campuses/ucr/extract.py

Reads   data/ucr/raw/columns.txt          (pdf_text.py: the PDF, column by column)
        data/ucr/raw/schedule/*.json      (fetch.py: courses run in recent terms)
Writes  data/ucr/raw_courses.json         one record per undergraduate course,
                                          in the same shape as the other campuses

A course entry in the catalog reads

    CS 010A C++ Programming I 4 Lecture, 3 hours; laboratory, 3 hours.
    Prerequisite(s): ... . <description> Cross-listed with ... .

The code may carry "(E-Z)" (topics courses: CHN 118E, 118M, ... run under
it). Units are "4", "1 to 4" or "4 or 5". An entry runs to the next entry,
or to a "... Courses" heading. Graduate courses (200 and up) are left out.

Codes keep the catalog's zero-padded numbers ("CS 010A"), as the schedule
does. "offered" lists the quarters a course ran in during the terms
fetch.py reads (Fall 2024 to Fall 2026). Without the saved schedule (a new
edition of the PDF needs only the PDF), each course keeps the quarters it has
in raw_courses.json.
"""

import glob
import json
import os
import re

COLUMNS = os.path.join("data", "ucr", "raw", "columns.txt")
SCHEDULE_DIR = os.path.join("data", "ucr", "raw", "schedule")
OUTPUT = os.path.join("data", "ucr", "raw_courses.json")
CATALOG_YEAR = "2026-27"
QUARTERS = ("Fall", "Winter", "Spring", "Summer")

CODE = r"[A-Z]{2,5} (?:\d{3}[A-Z]{0,3}|\d{2}[A-Z]{1,3}|\d[A-Z]{2,3})"  # "CS 010A", "MATH 09HB", "PHYS 02HLC", "CHEM 1HLA"
START = re.compile(r"^(%s)(?: \(([A-Z]-[A-Z])\))? ([A-Z0-9\"'“(].*)$" % CODE)
# Title, units, then what follows the units: the kinds of class time
# ("Lecture, 3 hours"), "Prerequisite(s):", "variable", or a sentence.
UNITS = re.compile(r"^(?P<title>.+?) (?P<units>\d+(?:\.\d+)?(?: (?:to|or) \d+(?:\.\d+)?)?) "
                   r"(?=[A-Z]|variable\b)")
HEADING = re.compile(r"^(Lower-Division|Upper-Division|Graduate|Professional) Courses$")
PAGE_NUMBER = re.compile(r"^(\|\s*\d+|\d+\s*\|)$")
# Words that come before a hyphen at a line's end and keep it ("upper-division").
KEEP_HYPHEN = re.compile(r"(?i)(?:^|[^a-z])(upper|lower|non|co|self|mid|cross|well|full|part|"
                         r"first|second|third|fourth|one|two|three|four|five|six|long|short|"
                         r"pre|post|re|multi|inter|anti|semi|sub|socio|bio|e|x|in|on)$")


def join_lines(lines):
    """One string from wrapped lines. A hyphen at a line's end is kept when it
    belongs to the words ("upper-division", "C- or better") and dropped when
    it breaks a word ("Exam-ines")."""
    text = ""
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if text.endswith("-"):
            before = text[:-1]
            if re.search(r"(?:^|\W)[A-F][+]?$", before):        # a grade: "C-"
                text += " " + line
            elif KEEP_HYPHEN.search(before) or not re.search(r"[a-z]$", before) or not line[:1].islower():
                text += line
            else:
                text = before + line
        else:
            text = (text + " " + line) if text else line
    return re.sub(r"\s+", " ", text).strip()


def number_of(number):
    digits = re.search(r"\d+", number)
    return int(digits.group()) if digits else 0


def head_of(lines, i):
    """(code, topics, title, units, rest of the text from the units on) if
    the line starts a course entry, else None."""
    match = START.match(lines[i])
    if not match:
        return None
    head = join_lines(lines[i:i + 4])
    after_code = head[len(match.group(1)):].lstrip()
    if match.group(2):
        after_code = after_code[len(match.group(2)) + 2:].lstrip()
    units = UNITS.match(after_code)
    if units and re.search(r"(?:^|\s)(%s)$" % CODE, units.group("title") + " " + units.group("units")):
        # The "units" is a course number. On a line of a program's list it is
        # the next course ("PSYC 112 Neural Mechanisms of Animal Behavior" over
        # "PSYC 117 Cognitive ..."): no entry. In one entry the catalog prints
        # the code twice ("ECON 060 Engineering ECON 060 Engineering Economics
        # 4 Lecture"): the title follows the second.
        if not (units.group("title") + " " + units.group("units")).endswith(" " + match.group(1)):
            return None
        units = UNITS.match(after_code[units.end():])
    if not units or len(units.group("title")) > 110 or re.search(CODE, units.group("title")):
        return None
    return match.group(1), match.group(2) or "", units.group("title").strip(), units.group("units")


CATALOG_URL = "https://documents.ucr.edu/registrar/UCR_Catalog_2026-2027_Updated_V2.pdf"
PAGES = []      # the PDF page of each line clean_lines keeps


def clean_lines(text):
    lines, page = [], 0
    for line in text.splitlines():
        if line.startswith("=== page"):
            page = int(line.split()[2])
            continue
        if PAGE_NUMBER.match(line.strip()):
            continue
        lines.append(line)
        PAGES.append(page)
    return lines


def entries_of(lines):
    """[(code, topics, title, units, text, page)] in catalog order."""
    starts = []
    for i in range(len(lines)):
        head = head_of(lines, i)
        if head:
            starts.append((i, head))
    entries = []
    for k, (i, head) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        for j in range(i + 1, end):
            if HEADING.match(lines[j].strip()):
                end = j
                break
        entries.append(head + (join_lines(lines[i:end]), PAGES[i]))
    return entries


def fields_of(code, topics, title, units, text):
    """The parts of an entry's text: class hours, prerequisites, description,
    cross-listed codes."""
    # Everything after the units.
    units_at = text.find(" " + units + " ", len(code))
    body = text[units_at + len(units) + 2:] if units_at >= 0 else text
    prereq = ""
    hours = body
    description = ""
    found = re.search(r"Prerequisite\(s\):\s*", body)
    if found:
        hours = body[:found.start()].strip(" .,;")
        after = body[found.end():]
        # The requisite is one sentence: up to a period before a capital
        # letter that starts the description ("... CS 012. Covers ...",
        # "... consent of instructor. A study of ..."; once with no period at all:
        # "... BIOL 107A An overview of genome organization").
        stop = re.search(r"\.\s+(?=[A-Z][a-z]|An?\s)|(?<=\d[A-Z]) (?=(?:An?|The)\s+[a-z]+\s+(?:of|to|on|in)\b)", after)
        # ("Prerequisite(s): none General approach ...": "none" with no period.)
        none = re.match(r"(?i)none\b\.?\s*", after)
        if none:
            prereq, description = "none", after[none.end():].strip()
        elif stop:
            prereq, description = after[:stop.start()].strip(), after[stop.end():].strip()
        else:
            prereq, description = after.strip(" ."), ""
    else:
        stop = re.search(r"(?:hours?|variable|arranged)\.\s+", body)
        if stop:
            hours, description = body[:stop.end()].strip(" ."), body[stop.end():].strip()
        else:
            hours, description = "", body.strip()
    cross = []
    for sentence in re.findall(r"Cross-listed with (.+?)(?:\.\s|\.$|$)", description):
        cross += re.findall(CODE, sentence)
    return hours, prereq, description[:1500], sorted(set(cross) - {code})


def offerings():
    """{code: set of quarter names} from the saved schedule terms."""
    found = {}
    for path in sorted(glob.glob(os.path.join(SCHEDULE_DIR, "*.json"))):
        term = json.load(open(path))
        quarter = next((q for q in QUARTERS if term["name"].startswith(q)), None)
        if not quarter:
            continue
        for code in term["courses"]:
            found.setdefault(code, set()).add(quarter)
    return found


def known_offerings():
    """{code: list of quarter names} from the courses as they were last written."""
    if not os.path.exists(OUTPUT):
        return {}
    with open(OUTPUT, encoding="utf-8") as f:
        return {course["code"]: course["offered"] for course in json.load(f)["courses"]}


def main():
    lines = clean_lines(open(COLUMNS, encoding="utf-8").read())
    ran = offerings()
    known = {} if ran else known_offerings()
    result, seen = [], {}
    for code, topics, title, units, text, page in entries_of(lines):
        subject, number = code.split(" ")
        if number_of(number) >= 200:
            continue
        hours, prereq, description, cross = fields_of(code, topics, title, units, text)
        quarters = set(ran.get(code) or known.get(code) or [])
        if topics:
            # Topics courses run as CHN 118E, 118M, ...
            for other, qs in ran.items():
                if re.fullmatch(re.escape(code) + r"[A-Z]", other):
                    quarters |= qs
        record = {
            "code": code, "subject": subject, "number": number,
            "level": "lower" if number_of(number) < 100 else "upper",
            "title": title, "units": units.replace(" to ", "-").replace(" or ", "-"),
            "offered": [q for q in QUARTERS if q in quarters],
            "offered_source": "schedule 2024-26" if quarters else "",
            "prereq_text": prereq, "comments": hours, "description": description,
            "departments": [subject], "cross_listed": cross,
            "topics": topics, "tags": [], "url": "%s#page=%d" % (CATALOG_URL, page),
        }
        if code in seen:
            # The same course in two departments' lists: keep the longer entry.
            if len(text) > len(seen[code]["description"]) + len(seen[code]["prereq_text"]):
                result[result.index(seen[code])] = record
                seen[code] = record
            continue
        seen[code] = record
        result.append(record)
    result.sort(key=lambda r: (r["subject"], number_of(r["number"]), r["number"]))
    with open(OUTPUT, "w", encoding="utf-8") as out:
        json.dump({"catalog_year": CATALOG_YEAR, "courses": result}, out, indent=1, ensure_ascii=False)
    with_prereq = sum(1 for r in result if r["prereq_text"])
    with_quarters = sum(1 for r in result if r["offered"])
    print("Courses: %d undergraduate (%d with requisites, %d with quarters)" % (len(result), with_prereq, with_quarters))


if __name__ == "__main__":
    main()
