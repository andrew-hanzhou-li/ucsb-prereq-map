"""
test_ucla.py: checks on UCLA's program files, for rules the catalog states
in words and a hand fix (data/ucla/section_choices.json) or the converter
(pipeline/campuses/ucla/build_majors.py) adds.

    python3 tests/test_ucla.py

Reads the built graphs in site/data/ucla/ (python3 pipeline/build_graph.py
--campus ucla). If a check fails, a fix was lost (the catalog changed a
group's name) and the site could call a requirement finished that isn't.
"""

import json
import os

passed = failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, detail))


def read(program):
    with open(os.path.join("site", "data", "ucla", program + ".json"), encoding="utf-8") as f:
        return json.load(f)["major"]["sections"]


def nodes(node):
    yield node
    for item in node.get("items", []):
        yield from nodes(item)


def codes(node):
    return {part["code"] for part in nodes(node) if part.get("code")}


def group(program, label, inside=None, section_name=None):
    """The first group with that label (under the group `inside`, in the
    section of that name, if given)."""
    for section in read(program):
        if section_name and section["name"] != section_name:
            continue
        top = section["requirement"]
        if inside:
            top = next((n for n in nodes(top) if n.get("label") == inside), None)
            if top is None:
                continue
        found = next((n for n in nodes(top) if n.get("label") == label), None)
        if found is not None:
            return found
    return {"type": "missing", "items": []}


# Courses the catalog's words allow in a list that lacked them: program,
# group, the group or section it is in, courses.
ALLOWED = [
    ("chemical-engineering-bs", "Elective", "Semiconductor Manufacturing Engineering Option", ["CH ENGR 110", "CH ENGR C140"]),
    ("european-languages-and-transcultural-studies-with-scandinavian-ba", "Additional Electives", None, ["ELTS 191"]),
    ("human-biology-and-society-ba", "Electives", None, ["MIMG 106", "MIMG 107"]),
    ("human-biology-and-society-bs", "Electives", None, ["MIMG 106", "MIMG 107"]),
    ("linguistics-and-english-ba", "Upper-Division Linguistics Elective", None, ["LING 102", "LING 198A", "LING 199"]),
    ("linguistics-and-psychology-ba", "Upper-Division Linguistics Elective", None, ["LING 199"]),
    ("african-american-studies-ba", "Additional Upper-Division Electives", None, ["AF AMER 188A"]),
    ("cognitive-science-bs", "Upper-Division Electives", None, ["PSYCH 191CH"]),
    ("environmental-science-bs", "Earth and Environmental Science Minor", "The Major", ["EPS SCI 188SA", "EPS SCI 188SC"]),
]


def test_allowed_courses():
    for program, label, inside, wanted in ALLOWED:
        have = codes(group(program, label, inside) if inside != "The Major" else group(program, label, section_name=inside))
        check("%s: %r takes %s" % (program, label, ", ".join(wanted)), set(wanted) <= have, sorted(set(wanted) - have))
    # (The Semiconductor option requires CH ENGR C116; it isn't an elective there too.)
    check("chemical-engineering-bs: Semiconductor elective doesn't offer the required CH ENGR C116",
          "CH ENGR C116" not in codes(group("chemical-engineering-bs", "Elective", "Semiconductor Manufacturing Engineering Option")))
    check("cognitive-science-bs: PSYCH 191CH's approval is shown",
          "advising office" in group("cognitive-science-bs", "Upper-Division Electives").get("notes", ""))


if __name__ == "__main__":
    test_allowed_courses()
    print("%d checks passed, %d failed" % (passed, failed))
    if failed:
        raise SystemExit(1)
