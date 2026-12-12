"""
build_past_grades.py: past grades per course and per instructor, for the
course panel and the pick lists (site/past-grades.js).

    python3 pipeline/fetch_past_grades.py     (downloads; see that file)
    python3 pipeline/build_past_grades.py     (UCSB and Irvine)

It reads data/grades/raw/ and the catalog's course codes, and writes
site/data/<campus>/past-grades.json:

  {"source", "url", "note", "from": "Fall 2021", "to": "Summer 2026",
   "terms": ["Fall 2021", "Winter 2022", ...],
   "courses": {"MATH 3A": [n, gpa, [A, B, C, D, F], last,
                           [[instructor, n, gpa, last], ...]], ...}}

  n      letter grades counted (P/NP, S/U, W and In Progress are left out)
  gpa    average grade points (A+ and A 4.0, A- 3.7, ... F 0), 2 places
  A..F   letter grades by letter, with + and - in their letter
  last   index into "terms": the last term with grades

Only the last five academic years of each source count (grading in older
years says less about the course now). A course or an instructor with
fewer than MIN_GRADES letter grades in that time is left out, so that no
one student's grade can be worked out. Only codes in the current catalog
are kept. Instructors are as the source names them ("Dean, C. W."), most
recent first.
"""

import csv
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "grades", "raw")
SITE_DATA = os.path.join(ROOT, "site", "data")

MIN_GRADES = 10
YEARS = 5
SEASONS = ["Fall", "Winter", "Spring", "Summer"]
POINTS = {"Ap": 4.0, "A": 4.0, "Am": 3.7, "Bp": 3.3, "B": 3.0, "Bm": 2.7, "Cp": 2.3, "C": 2.0,
          "Cm": 1.7, "Dp": 1.3, "D": 1.0, "Dm": 0.7, "F": 0.0}

SOURCES = {
    "ucsb": {
        "source": "Daily Nexus Grades Search data (Public Records Act requests to the UCSB Registrar)",
        "url": "https://github.com/dailynexusdata/grades-data",
    },
    "uci": {
        "source": "Anteater API, from UC Irvine's public grade records (ICS Student Council)",
        "url": "https://github.com/icssc/anteater-api",
    },
}


def term_order(season, year):
    """Fall 2021 starts academic year 2021; Winter, Spring, Summer 2022 are in it too."""
    academic = year if season == "Fall" else year - 1
    return academic * 4 + SEASONS.index(season)


def term_name(order):
    academic, season = divmod(order, 4)
    return "%s %d" % (SEASONS[season], academic if season == 0 else academic + 1)


def tidy_name(name):
    """"DEAN C W" -> "Dean, C. W."; "PATTIS, R." -> "Pattis, R."."""
    name = re.sub(r"\s+", " ", name.strip())
    if not name:
        return ""
    if "," in name:
        last, first = name.split(",", 1)
        initials = first.replace(".", " ").split()
    else:
        words = name.split(" ")
        last, initials = words[0], words[1:]
    pretty = re.sub(r"[A-Za-z]+", lambda m: m.group(0).capitalize(), last)   # "D'ANCA-LEE" -> "D'Anca-Lee"
    pretty = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m.group(1).upper(), pretty)
    if initials:
        pretty += ", " + " ".join(i[0].upper() + "." if len(i) == 1 else i.capitalize() for i in initials)
    return pretty


def catalog_codes(campus):
    path = os.path.join(ROOT, "data", "raw_courses.json") if campus == "ucsb" else \
        os.path.join(ROOT, "data", campus, "raw_courses.json")
    with open(path) as f:
        data = json.load(f)
    items = data if isinstance(data, list) else data.get("courses", data)
    if isinstance(items, dict):
        items = list(items.values())
    return {c["code"] for c in items if isinstance(c, dict) and c.get("code")}


# Each source gives rows: (code, [instructors], term order, {letter: count}, gpa or None).
# gpa is None when it comes from the counts (UCSB, which counts + and -);
# Irvine counts only A-F, so its section average (with + and -) is used.

def ucsb_rows():
    with open(os.path.join(RAW, "ucsb_courseGrades.csv"), newline="") as f:
        for row in csv.DictReader(f):
            counts = {k: int(float(row[k] or 0)) for k in POINTS}
            yield (re.sub(r"\s+", " ", row["course"].strip()), [row["instructor"]],
                   term_order(row["quarter"], int(row["year"])), counts, None)


def uci_rows():
    folder = os.path.join(RAW, "uci")
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name)) as f:
            sections = json.load(f).get("data") or []
        for s in sections:
            season = "Summer" if s["quarter"].startswith("Summer") else s["quarter"]
            counts = {"A": s["gradeACount"], "B": s["gradeBCount"], "C": s["gradeCCount"],
                      "D": s["gradeDCount"], "F": s["gradeFCount"]}
            yield ("%s %s" % (s["department"], s["courseNumber"]), s.get("instructors") or [],
                   term_order(season, int(s["year"])), counts, s.get("averageGPA"))


class Tally:
    def __init__(self):
        self.letters = [0, 0, 0, 0, 0]
        self.points = 0.0
        self.last = -1

    def add(self, counts, gpa, order):
        n = 0
        for key, count in counts.items():
            self.letters["ABCDF".index(key[0])] += count
            n += count
        if gpa is not None:
            self.points += gpa * n
        else:
            self.points += sum(POINTS[k] * c for k, c in counts.items())
        self.last = max(self.last, order)

    @property
    def n(self):
        return sum(self.letters)

    def gpa(self):
        return round(self.points / self.n, 2)


def build(campus, rows):
    rows = list(rows)
    latest = max(order for _, _, order, counts, _ in rows if sum(counts.values()))
    first = (latest // 4 - (YEARS - 1)) * 4          # Fall of the first of the five academic years
    codes = catalog_codes(campus)
    courses, people = {}, {}
    for code, instructors, order, counts, gpa in rows:
        if order < first or code not in codes or not sum(counts.values()):
            continue
        courses.setdefault(code, Tally()).add(counts, gpa, order)
        for person in instructors:
            person = tidy_name(person)
            if person and person.upper() not in ("STAFF", "TBA", "STAFF, ."):
                people.setdefault(code, {}).setdefault(person, Tally()).add(counts, gpa, order)
    out = {}
    for code in sorted(courses):
        tally = courses[code]
        if tally.n < MIN_GRADES:
            continue
        teachers = [(name, t) for name, t in people.get(code, {}).items() if t.n >= MIN_GRADES]
        teachers.sort(key=lambda p: (-p[1].last, -p[1].n, p[0]))
        out[code] = [tally.n, tally.gpa(), tally.letters, tally.last - first,
                     [[name, t.n, t.gpa(), t.last - first] for name, t in teachers]]
    data = dict(SOURCES[campus])
    data.update({
        "note": "Letter grades only, the last five academic years. Courses and instructors with fewer than "
                "%d letter grades are left out." % MIN_GRADES,
        "from": term_name(first), "to": term_name(latest),
        "terms": [term_name(o) for o in range(first, latest + 1)],
        "courses": out,
    })
    path = os.path.join(SITE_DATA, campus, "past-grades.json")
    with open(path, "w") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
        f.write("\n")
    print("%s: %d courses, %s to %s, %d KB" % (campus, len(out), data["from"], data["to"],
                                               os.path.getsize(path) // 1024))


def main():
    build("ucsb", ucsb_rows())
    build("uci", uci_rows())


if __name__ == "__main__":
    main()
