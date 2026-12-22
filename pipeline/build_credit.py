"""
build_credit.py: check the AP credit table and copy it to the site.

    py pipeline/build_credit.py
    py pipeline/build_credit.py --campus ucsd     (data/ucsd/ -> site/data/ucsd/)

Reads   ap_credit.json          UCSB's AP chart, typed in from the catalog
        raw_courses.json        the current course list (Part 1)
Writes  site/data/ucsb/credit.json   the table, ready for the site's Credit box,
                                plus the catalog's subject codes (for the
                                transcript reader)

The AP chart is a page of text in the catalog, not data, so ap_credit.json
was copied from it by hand. That's exactly the kind of file that goes
wrong quietly, so this script checks every course code against the current
catalog and lists any that don't match. A code that doesn't match isn't
necessarily a typo: the chart still names some courses the catalog has
since retired (ARTHI 1, EEMB 22). Those stay in the table; they just never
appear on a map.

It also expands "PSTAT 5AA-ZZ" (every lettered version of PSTAT 5) into
the courses that exist now (PSTAT 5LS).

One exam can't have two rows for the same score: the site uses the first
row with the score (apRow, site/student.js), so the other would never count.
That happens when two exams end up under one name, so it stops the script.

`equivalents` lists every course a row names, because each one is done as
far as prerequisites go. Where the exam counts as only one of them, the row
also has `one_of`, so that one exam isn't counted as three courses in a
requirement or in GE (examSpent, site/student.js):

    "one_of": [["MATH 2A", "MATH 3A", "MATH 34A"]]          one of the three
    "one_of": [[["MATH 11A", "MATH 11B"], ["MATH 19A", "MATH 19B"]]]
                                                            one pair or the other

A row can have several such lists (2A or 3A, and 2B or 3B). Equivalents in
none of them all count. Only what a chart or a catalog says goes in here;
the script stops if a list names a course that isn't an equivalent.
"""

import json
import os
import re
import sys


def expand(code, current):
    """'PSTAT 5AA-ZZ' -> every current code like 'PSTAT 5LS'; others unchanged."""
    if code.endswith("AA-ZZ"):
        base = code[:-len("AA-ZZ")]
        return sorted(c for c in current if re.fullmatch(re.escape(base) + "[A-Z]{2}", c))
    return [code]


def repeated_scores(exams):
    """'Exam name: score 5' for every score that two rows of one exam have."""
    repeated = []
    for exam in exams:
        scores = [score for row in exam["rows"] for score in row["scores"]]
        repeated += ["%s: score %s" % (exam["name"], s) for s in sorted(set(scores)) if scores.count(s) > 1]
    return repeated


def expand_all(codes, current):
    return [c for code in codes for c in expand(code, current)]


def expand_choice(choice, current):
    """One list of a row's `one_of`, expanded. An option is a course, or a list of courses that go together."""
    options = []
    for option in choice:
        options += [expand_all(option, current)] if isinstance(option, list) else expand(option, current)
    return options


def not_equivalents(row):
    """The courses a row's `one_of` names that aren't among its equivalents."""
    named = [c for choice in row.get("one_of", []) for option in choice for c in (option if isinstance(option, list) else [option])]
    return sorted(set(named) - set(row["equivalents"]))


def main():
    sys.stdout.reconfigure(errors="replace")
    campus = sys.argv[sys.argv.index("--campus") + 1] if "--campus" in sys.argv[:-1] else "ucsb"
    # UCSB's files came first, so they sit at the top of data/.
    folder = "data" if campus == "ucsb" else os.path.join("data", campus)
    courses_path = os.path.join(folder, "raw_courses.json")
    with open(os.path.join(folder, "ap_credit.json"), encoding="utf-8") as f:
        table = json.load(f)
    with open(courses_path, encoding="utf-8") as f:
        current = {c["code"] for c in json.load(f)["courses"]}

    repeated = repeated_scores(table["exams"])
    if repeated:
        sys.exit("ap_credit.json has two rows for the same score (two exams under one name?): " + "; ".join(repeated))

    missing = set()
    for exam in table["exams"]:
        for row in exam["rows"]:
            row["equivalents"] = expand_all(row["equivalents"], current)
            if "one_of" in row:
                row["one_of"] = [expand_choice(choice, current) for choice in row["one_of"]]
            if not_equivalents(row):
                sys.exit("%s: one_of names courses that aren't equivalents: %s" % (exam["name"], ", ".join(not_equivalents(row))))
            missing.update(c for c in row["equivalents"] if c not in current)

    # Every subject code in the catalog ("ECE", "CMPSC", "ENV S"), so the
    # transcript reader (site/transcript.js) can tell a course line from
    # any other line of text.
    with open(courses_path, encoding="utf-8") as f:
        subjects = {c["subject"] for c in json.load(f)["courses"]}
    # (A campus's full subject list, where there is one: a transcript can
    # name a subject that has no undergraduate course this year.)
    listed = os.path.join(folder, "subjects.json")
    if os.path.exists(listed):
        with open(listed, encoding="utf-8") as f:
            subjects |= set(json.load(f))
    subjects = sorted(subjects)
    out = {"source": table["source"], "catalog_year": table["catalog_year"], "ap": table["exams"], "subjects": subjects}
    out_path = os.path.join("site", "data", campus, "credit.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)

    print("AP exams: %d" % len(table["exams"]))
    if missing:
        print("Named in the AP chart but not in the current catalog (kept): " + ", ".join(sorted(missing)))
    print("Wrote " + out_path)


if __name__ == "__main__":
    main()
