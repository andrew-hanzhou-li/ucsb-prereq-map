"""
program_text.py (UC Riverside): each department's program text out of the catalog.

    python pipeline/campuses/ucr/program_text.py

Reads   data/ucr/raw/columns.txt          (pdf_text.py: the PDF, column by column)
Writes  data/ucr/program_text/<slug>.txt  one file per department or program
                                          section: its text from the heading to
                                          the start of its course list, with
                                          "[page N]" marks
        data/ucr/program_text/index.json  [{slug, name, subjects, first_page, last_page, file}]
        data/ucr/program_text/degrees.txt the catalog's table of degrees (pages 6-8), which
                                          says which majors are B.A. and which B.S.

Riverside's catalog gives each department (and each interdisciplinary
program) a section that opens with its name and "Subject abbreviation: CS".
The section describes the department, then its majors and minors in
numbered prose ("1. Lower-division requirements (65 units minimum) a) ...
b) ..."), then lists its courses under "Lower-Division Courses". The
majors and minors are written as prose, so they are turned into program
files by translation (see data/ucr/TRANSLATE.md), not by a parser; this
script only cuts out the text each translation reads.

A few programs have no "Subject abbreviation" line, because they have no
courses of their own (Marxist Studies) or stand before the first language's
courses (Classical Studies). They are listed by hand in WITHOUT_SUBJECT.
"""

import json
import os
import re

COLUMNS = os.path.join("data", "ucr", "raw", "columns.txt")
OUT_DIR = os.path.join("data", "ucr", "program_text")
PAGE = re.compile(r"^=== page (\d+) ")
PAGE_NUMBER = re.compile(r"^(\|\s*\d+|\d+\s*\|)$")
SUBJECTS = re.compile(r"^Subject abbreviations?:\s*(.*)$", re.I)
COURSE_LIST = re.compile(r"^(Lower-Division|Upper-Division|Graduate|Professional) Courses$")

# Programs without a "Subject abbreviation" line: the name, the lines the text
# starts at, and the line it stops before.
WITHOUT_SUBJECT = [
    ("Chicano Bilingual-Bicultural Studies Minor", ["The Chicano Bilingual-Bicultural Studies minor"], "See Minors under the College of Humanities,"),
    ("Arabic Minor", ["Arabic Minor"], "Arabic Language"),
    ("Classical Studies", ["Classical Studies", "College of Humanities, Arts,"], "Subject abbreviation: CLA"),
    ("Korean Minor", ["Korean Minor"], "Korean Courses"),
    ("Languages", ["Languages", "Committee in Charge"], "Subject abbreviation: LTLG"),
    ("Marxist Studies Minor", ["Marxist Studies", "Minor"], "See Minors under the College of Humanities,"),
    ("Medical and Health Humanities Studies Minor", ["Medical and Health", "Humanities Studies", "Minor"], "Purpose"),
    ("Western American Studies Minor", ["The Western American Studies minor is"], "See Minors under the College of Humanities,"),
]


def slug_of(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def read_lines():
    """[(page, line)] without the page marks and page numbers."""
    lines, page = [], 0
    for raw in open(COLUMNS, encoding="utf-8").read().splitlines():
        match = PAGE.match(raw)
        if match:
            page = int(match.group(1))
            continue
        if PAGE_NUMBER.match(raw.strip()):
            continue
        lines.append((page, raw.rstrip()))
    return lines


def heading_before(lines, i):
    """The section's name: the short lines right above "Subject abbreviation"
    ("Computer", "Science and", "Engineering")."""
    name = []
    j = i - 1
    while j >= 0 and len(name) < 4:
        text = lines[j][1].strip()
        if not text or len(text) > 45 or text.endswith((".", ",", ";", ":")) or re.search(r"\d", text):
            break
        name.insert(0, text)
        j -= 1
    return " ".join(name), j + 1


def part_without_subject(lines, name, first_lines, stop):
    """The lines of a program in WITHOUT_SUBJECT."""
    texts = [text.strip() for _, text in lines]
    for i in range(len(texts)):
        if texts[i:i + len(first_lines)] == first_lines:
            for j in range(i + 1, len(texts)):
                if texts[j].startswith(stop):
                    return lines[i:j]
    raise ValueError("%s: its text isn't where WITHOUT_SUBJECT says; look it up in %s" % (name, COLUMNS))


def main():
    lines = read_lines()
    starts = []
    for i, (page, text) in enumerate(lines):
        match = SUBJECTS.match(text.strip())
        if match:
            name, first = heading_before(lines, i)
            subjects = re.findall(r"\b[A-Z]{2,5}\b", match.group(1))
            starts.append((first, i, name, subjects))
    parts = []      # [(name, subjects, lines)]
    for k, (first, at, name, subjects) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        # The program text ends where the course list begins.
        for j in range(at, end):
            if COURSE_LIST.match(lines[j][1].strip()):
                end = j
                break
        parts.append((name, subjects, lines[first:end]))
    parts += [(name, [], part_without_subject(lines, name, first_lines, stop)) for name, first_lines, stop in WITHOUT_SUBJECT]

    os.makedirs(OUT_DIR, exist_ok=True)
    index, used = [], set()
    for name, subjects, body in parts:
        text = "\n".join(t for _, t in body)
        if not re.search(r"(?i)\b(major|minor)\b", text):
            continue
        slug = slug_of(name) or slug_of(" ".join(subjects))
        while slug in used:
            slug += "-2"
        used.add(slug)
        out, page = [], None
        for p, t in body:
            if p != page:
                out.append("[page %d]" % p)
                page = p
            out.append(t)
        path = os.path.join(OUT_DIR, slug + ".txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("# %s (subjects: %s)\n" % (name, ", ".join(subjects)))
            f.write("\n".join(out) + "\n")
        index.append({"slug": slug, "name": name, "subjects": subjects,
                      "first_page": body[0][0], "last_page": body[-1][0], "file": slug + ".txt",
                      "lines": len(body)})
    with open(os.path.join(OUT_DIR, "degrees.txt"), "w", encoding="utf-8") as f:
        text = open(COLUMNS, encoding="utf-8").read()
        f.write(text[text.index("=== page 6 "):text.index("=== page 9 ")])
    with open(os.path.join(OUT_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1)
    print("Wrote %d sections to %s" % (len(index), OUT_DIR))


if __name__ == "__main__":
    main()
