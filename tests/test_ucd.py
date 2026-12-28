"""
test_ucd.py: checks on UC Davis's prerequisite reader.

    py tests/test_ucd.py

Each case is a real catalog line (or a short made-up one) whose reading went
wrong once. Needs data/ucd/raw_courses.json (from extract.py) for Davis's
subject codes. The last check scores the reader on tests/ucd_labels.json.
"""

import glob
import importlib.util
import json
import os
import re
import sys

sys.path.insert(0, "pipeline")

from measure import without_repeats              # noqa: E402
from notation import from_notation, to_notation   # noqa: E402

# (Loaded by its path: the other campuses have a build_prereqs module too.)
_spec = importlib.util.spec_from_file_location(
    "ucd_build_prereqs", os.path.join("pipeline", "campuses", "ucd", "build_prereqs.py"))
build_prereqs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_prereqs)

passed = failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, detail))


def same(a, b):
    """The same answer, the way measure.py compares them (a condition said
    twice counts once)."""
    return without_repeats(a) == without_repeats(b)


def test_tidy():
    check("grade after a course", build_prereqs.tidy("CHE 002B C- or better") == "CHE 002B [grade:C-]")
    check("can be concurrent", build_prereqs.tidy("PHY 009A (can be concurrent)") == "PHY 009A [conc]")
    check("can be concurrent in braces", build_prereqs.tidy("PHY 110B { can be concurrent }") == "PHY 110B [conc]")
    check("bracketed 'required concurrently'",
          build_prereqs.tidy("MIC 199 (required concurrently)") == "MIC 199 [conc]")
    check("unclosed bracket closed before ';'",
          build_prereqs.closed_brackets("( A or B; C") == "( A or B); C")
    check("stray ')' left out", build_prereqs.closed_brackets("(( A ) or B ))") == "(( A ) or B )")


def test_recommendations():
    cases = {
        "( PSC 001 or PSC 001Y ), PSC 041 recommended": "( PSC 001 or PSC 001Y )",
        "SOC 001 , SOC 002 , or SOC 003 recommended": "",
        "PHY 009A , PHY 009B or PHY 007A , PHY 007B recommended": "",
        "Consent of instructor. Sophomore standing preferred": "Consent of instructor",
        "BIS 002B; STA 100 recommended; some familiarity (e.g., classes in statistics) highly encouraged": "BIS 002B",
    }
    for text, expected in cases.items():
        got = build_prereqs.without_recommendations(text)
        check("advice left out of %r" % text, got == expected, repr(got))


def test_readings(parser):
    cases = {
        # Semicolons, "; or", brackets.
        "( CHE 002B or CHE 002BH ); BIS 002A ; or consent of instructor":
            "((CHE 002B | CHE 002BH) & BIS 002A) | @consent",
        "STA 013 or STA 013Y ; or equivalent of STA 013": "STA 013 | STA 013Y | @other",
        "ECS 050 ; ECS 020 ; ( ECS 034 or 036C ); ECS 150 recommended": "ECS 050 & ECS 020 & (ECS 034 | ECS 036C)",
        # A comma joins more loosely than "or".
        "MAT 067 or ( MAT 022A or MAT 027A or BIS 027A , ( MAT 108 or MAT 108V ))":
            "MAT 067 | ((MAT 022A | MAT 027A | BIS 027A) & (MAT 108 | MAT 108V))",
        "( BIS 027A C- or better or MAT 027A C- or better) or ( MAT 022A C- or better, ( ECS 036A C- or better or EME 005 C- or better))":
            "BIS 027A[C-] | MAT 027A[C-] | (MAT 022A[C-] & (ECS 036A[C-] | EME 005[C-]))",
        "HIN 022 , or consent of instructor": "HIN 022 | @consent",
        # Conditions.
        "Lower division standing in Exercise Biology or related biological science and consent of instructor":
            "@standing & @consent",
        "Upper division standing in Theatre Dance, Art Studio, or Design": "@standing",
        "Completion of Entry Level Writing Requirement (ELWR), upper division standing, or consent of instructor":
            "@exam | @standing | @consent",
        "CHN 111 ; consent of instructor, or equivalent language proficiency": "CHN 111 & (@consent | @other)",
        "Open only to majors of senior standing who qualify for Honors Program": "@restriction",
        "IST 009 ; consent of instructor; completion of 45 units with a minimum GPA of 3.250":
            "IST 009 & @consent & @standing",
        "CHN 002 ; or placement exam or consent of instructor": "CHN 002 | @exam | @consent",
        "Upper division standing; approval of project prior to period of internship": "@standing & @consent",
        "A lower division Classics (CLA) course or consent of instructor": "@other | @consent",
        # Concurrency, said twice.
        "EXB 099 (can be concurrent); EXB 099 required concurrently": "EXB 099*",
        "upper division standing, and completion or concurrent enrollment in MCB 121": "@standing & MCB 121*",
    }
    for text, expected in cases.items():
        got = to_notation(build_prereqs.parse(parser, text)["requires"])
        check("reading of %r" % text, same(got, expected), "got " + got)
    got = build_prereqs.parse(parser, "ECS 193A ECS 193A", "ECS 193A")["requires"]
    check("a course doesn't require itself", got is None, got)


# Exactly right, by (group, set), when these tests were written (out of 67
# random and 33 major per group). measure.py --campus ucd prints the current
# numbers; raise these when the reader gets better.
SCORE_FLOOR = {
    ("tuning", "random"): 67, ("tuning", "major"): 33,
    ("heldout", "random"): 67, ("heldout", "major"): 33,
    ("final", "random"): 67, ("final", "major"): 33,
}


def test_replaced_courses():
    """BIO 1, 2 and 3 took the place of BIS 2B, 2A and 2C: a prerequisite takes either."""
    replaced = {"BIS 002A": "BIO 002", "BIS 002B": "BIO 001", "BIS 002C": "BIO 003"}

    def text(node):      # (as written, with the options in their order)
        return node["code"] if node["type"] == "course" else "(" + (" & " if node["type"] == "and" else " | ").join(map(text, node["items"])) + ")"
    cases = [
        ("BIS 002A", "(BIO 002 | BIS 002A)"),
        ("BIS 002A | BIO 002", "(BIO 002 | BIS 002A)"),
        ("BIS 002A & CHE 002B", "((BIO 002 | BIS 002A) & CHE 002B)"),
        ("(BIS 002A & BIS 002B) | (BIO 001 & BIO 002)", "((BIO 001 & BIO 002) | (BIS 002A & BIS 002B))"),
        ("PLS 002 | BIS 002C", "(PLS 002 | BIO 003 | BIS 002C)"),
        ("BIS 002A | BIS 010", "(BIS 010 | BIO 002 | BIS 002A)"),
        ("CHE 002A | CHE 002B", "(CHE 002A | CHE 002B)"),
    ]
    for before, after in cases:
        got = text(build_prereqs.with_replacements(from_notation(before), replaced, {"BIS 002A": "BIS 010"}))
        check("replaced course: %s" % before, got == after, got)
    with open(os.path.join("data", "ucd", "prereqs.json"), encoding="utf-8") as f:
        requires = {c["code"]: c["requires"] for c in json.load(f)["courses"]}
    check("PLB 111 takes the new biology series and the old one", text(requires["PLB 111"]).startswith("((BIO 002 | BIS 002A) & (BIO 001 | BIS 002B) & (BIO 003 | BIS 002C)"), text(requires["PLB 111"]))
    check("BIO 002 doesn't ask for itself", "BIO 002" not in text(requires["BIO 002"]), text(requires["BIO 002"]))


def test_labels(parser):
    with open(os.path.join("tests", "ucd_labels.json"), encoding="utf-8") as f:
        labels = json.load(f)["courses"]
    check("ucd_labels.json has 300 courses", len(labels) == 300, len(labels))
    right = {}
    for label in labels:
        got = to_notation(build_prereqs.parse(parser, label["prereq_text"], label["code"])["requires"])
        key = (label["group"], label["set"])
        right[key] = right.get(key, 0) + same(got, label["expected"])
    for key, floor in SCORE_FLOOR.items():
        check("score %s/%s is at least %d" % (key + (floor,)), right.get(key, 0) >= floor, right.get(key, 0))


def test_printed_units():
    """The units the program pages print beside a choice (build_majors.py)."""
    spec = importlib.util.spec_from_file_location("ucd_build_majors", os.path.join("pipeline", "campuses", "ucd", "build_majors.py"))
    majors = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(majors)
    catalog = {"AAS 100": {"units": "4"}, "AAS 101": {"units": "4"}, "AAS 102": {"units": "3"}, "AAS 190": {"units": "2"},
               "AAS 198": {"units": "1-5"}, "AAS 191": {"units": "1"}}

    def one(code, **more):
        return dict({"type": "course", "code": code}, **more)

    def choice(count, codes, printed, **more):
        return majors.with_printed_units(dict({"type": "choose", "count": count, "items": [one(c) for c in codes], "printed": printed}, **more), catalog)

    check("units: a list with a 1-5 unit course gets the printed units", choice(2, ["AAS 100", "AAS 101", "AAS 198"], "8").get("min_units") == 8)
    check("units: a list of whole courses needs no minimum", "min_units" not in choice(2, ["AAS 100", "AAS 101"], "8"))
    check("units: a named 3-unit course is enough where 4 are printed", choice(1, ["AAS 100", "AAS 102", "AAS 198"], "4").get("min_units") == 3)
    check("units: so is a named 2-unit course", choice(1, ["AAS 100", "AAS 190", "AAS 198"], "4").get("min_units") == 2)
    check("units: in 'any upper division course' a 2-unit seminar isn't", choice(1, ["AAS 100", "AAS 102", "AAS 190", "AAS 198"], "4", printed_for="any").get("min_units") == 3)
    check("units: where the page says 'one 4-unit course', 3 units aren't enough", choice(1, ["AAS 100", "AAS 102", "AAS 198"], "4", printed_for="exact").get("min_units") == 4)
    check("units: a printed range has counted its smaller courses", choice(2, ["AAS 100", "AAS 102", "AAS 198"], "8-9", printed_for="any").get("min_units") == 8)
    check("units: nothing printed, nothing asked", "min_units" not in majors.with_printed_units(
        {"type": "choose", "count": 1, "items": [one("AAS 100"), one("AAS 198")]}, catalog))
    got = majors.with_printed_units(one("AAS 198", printed="3", label="Internship"), catalog)
    check("units: a required internship is that many units of it", got == {"type": "units", "units": 3, "items": [one("AAS 198")], "label": "Internship"}, got)
    check("units: a required course with fixed units stays a course", majors.with_printed_units(one("AAS 100", printed="4"), catalog) == one("AAS 100"))
    programs = {"type": "choose", "count": 1, "printed": "20", "items": [
        {"type": "choose", "count": 5, "items": [one("AAS 100"), one("AAS 198")]}, {"type": "all", "items": [{"type": "choose", "count": 1, "items": [one("AAS 198")]}]}]}
    check("units: a choice between whole programs of study keeps their own rules", "min_units" not in majors.with_printed_units(programs, catalog))

    result = {"name": "Test", "sections": [{"name": "Depth", "requirement": {"type": "all", "items": [
        {"type": "choose", "count": 1, "items": [one("AAS 198"), one("AAS 190")]}, {"type": "choose", "count": 3, "items": [one("AAS 198"), one("AAS 100")]}]}}]}
    majors.with_units_by_hand(result, {"units": [{"section": "Depth", "with": "AAS 198", "count": 3, "units": 12},
                                                 {"section": "Depth", "with": "AAS 198", "count": 1, "units": 3, "only": True}]})
    first, second = result["sections"][0]["requirement"]["items"]
    check("units by hand: found by a course and the count", second.get("printed") == "12" and "printed" not in first, result)
    small = {"name": "Test", "sections": [{"name": "Core", "requirement": {"type": "choose", "count": 1, "items": [
        one("AAS 100"), one("AAS 191"), one("AAS 198"), {"type": "text", "text": "or another course"}]}}]}
    majors.with_units_by_hand(small, {"units": [{"section": "Core", "with": "AAS 198", "units": 4, "enough": ["AAS 191"]}]})
    got = majors.with_printed_units(small["sections"][0]["requirement"], catalog)
    check("units by hand: a small course the page names is enough, the others keep the minimum", got == {"type": "choose", "count": 1, "items": [
        {"type": "choose", "count": 1, "items": [one("AAS 100"), one("AAS 198")], "min_units": 4}, one("AAS 191"), {"type": "text", "text": "or another course"}]}, got)
    check("units by hand: or for that course only", first["items"][0].get("printed") == "3" and "printed" not in first["items"][1], result)


def davis_majors():
    spec = importlib.util.spec_from_file_location("ucd_build_majors", os.path.join("pipeline", "campuses", "ucd", "build_majors.py"))
    majors = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(majors)
    return majors


def program(stem):
    with open(os.path.join("data", "ucd", "programs", stem + ".json"), encoding="utf-8") as f:
        return json.load(f)


def lists_with(node, code):
    """Every choice or unit list whose own options include the course."""
    if node.get("type") in ("choose", "units") and any(i.get("type") == "course" and i["code"] == code for i in node["items"]):
        yield node
    for item in node.get("items") or []:
        yield from lists_with(item, code)


def in_program(stem, code):
    return [n for s in program(stem)["sections"] for n in lists_with(s["requirement"], code)]


def test_retired_codes():
    """A retired code the page names stays an inactive option (the proposal in
    review/retired-courses.md); exclusions never become options."""
    majors = davis_majors()
    rows = majors.shared_rows
    catalog = {"MMG 102": {"title": "Introductory Microbiology", "comments": "Not open for credit to students who have taken MIC 102.",
                           "description": "", "subject": "MMG", "units": "3"},
               "ANT 101": {"title": "A", "comments": "", "description": "", "subject": "ANT", "units": "4"},
               "ANT 133": {"title": "B", "comments": "", "description": "", "subject": "ANT", "units": "4"}}
    rows.MARK_PAGE_CODES = True
    try:
        both = majors.with_page_codes({"type": "choose", "count": 1, "items": [rows.course_node("MMG 102", catalog),
                                                                               rows.course_node("MIC 102", catalog)]})
        alone = majors.with_page_codes({"type": "all", "items": [rows.course_node("MIC 102", catalog)]})
        nested = majors.with_page_codes({"type": "units", "units": 10, "items": [
            {"type": "choose", "count": 1, "items": [rows.course_node("MIC 102", catalog), rows.course_node("MIC 103L", catalog)]},
            {"type": "choose", "count": 1, "items": [rows.course_node("MMG 102", catalog), rows.course_node("MIC 102", catalog)]}]})
    finally:
        rows.MARK_PAGE_CODES = False
    check("retired: 'MMG 102 or MIC 102' keeps the page's old code, inactive",
          both == {"type": "choose", "count": 1, "items": [{"type": "course", "code": "MMG 102", "status": "active"},
                                                         {"type": "course", "code": "MIC 102", "status": "inactive"}]}, both)
    check("retired: an old code by itself is still the course that replaced it",
          alone == {"type": "all", "items": [{"type": "course", "code": "MMG 102", "status": "active"}]}, alone)
    check("retired: the old code stays where the new one is elsewhere in the same list",
          [c["code"] for c in majors.courses_under(nested)] == ["MIC 102", "MIC 103L", "MMG 102", "MIC 102"], nested)
    check("retired: no marks are left", "page_code" not in json.dumps([both, alone, nested]))
    # (Real pages, rebuilt: data/ucd/programs.)
    got = [[c["code"] + ("" if c["status"] == "active" else "*") for c in n["items"]] for n in in_program("biochemical-engineering-bs", "MIC 102")]
    check("retired: Biochemical Engineering: MMG 102 or MIC 102 (inactive)", got == [["MMG 102", "MIC 102*"]], got)
    got = [[c["code"] for c in n["items"]] for n in in_program("sexuality-studies-minor", "WMS 170")]
    check("retired: Sexuality Studies: WMS 170 or GSW 170, not GSW 170 twice", got == [["WMS 170", "GSW 170"]], got)

    # Discontinued courses the pages list, kept in hand-written rules too
    # (section_choices.json, majors_translated.json): each is an inactive option.
    named = {"animal-science-minor": ["NUT 122", "NUT 123", "NUT 123L"], "anthropology-ab": ["ANT 001Y", "ANT 140A", "ANT 140B"],
             "anthropology-minor": ["ANT 140A", "ANT 140B"], "biological-sciences-ab": ["EVE 105", "EVE 106", "EVE 110", "EVE 140"],
             "community-regional-development-bs": ["HIS 109B", "ARE 171A", "SOC 154", "SOC 158", "SOC 180B", "HDE 101", "HDE 140L"],
             "design-ab": ["DES 132B"], "electrical-engineering-bs": ["ENG 160", "PHY 160"],
             "environmental-horticulture-urban-forestry-bs": ["ENH 150", "ESP 155", "ESP 155L"],
             "environmental-science-management-bs": ["ESP 155", "EVE 149", "ESP 116N"],
             "geophysics-minor": ["GEL 130", "GEL 142", "GEL 147", "GEL 149", "GEL 156", "HYD 146"],
             "international-agricultural-development-bs": ["ENH 150"], "international-relations-ab": ["ANT 103", "PHY 160", "RST 170"],
             "international-science-studies-minor": ["ANT 103", "EVE 138"], "marine-coastal-science-bs": ["GEL 182", "ESP 155", "ESP 155L", "EVE 106", "GEL 156", "HYD 146"],
             "nutrition-science-bs": ["EXB 102"], "plant-biology-minor": ["EVE 140"], "psychology-bs": ["EXB 102"],
             "religious-studies-ab": ["RST 001A", "RST 001D", "RST 001E"], "science-technology-studies-ab": ["STS 161"],
             "entomology-bs": ["MIC 102", "MIC 162"], "global-disease-biology-minor": ["MIC 162"], "quantitative-biology-bioinformatics-minor": ["MIC 105"],
             "cell-biology-bs": ["MIC 102", "MIC 170", "MIC 172", "MIC 175"]}
    missing = [(stem, code) for stem, codes in named.items() for code in codes
               if not any(c.get("code") == code and c["status"] == "inactive" for n in in_program(stem, code) for c in n["items"])]
    check("retired: discontinued courses the pages list are inactive options", not missing, missing)
    got = [[c.get("code") for c in n["items"]] for n in in_program("electrical-engineering-bs", "ENG 190")]
    check("retired: Electrical Engineering: ENG 160, PHY 160 or ENG 190", ["ENG 160", "PHY 160", "ENG 190"] in got, got[:1])
    limits = [l["codes"] for n in in_program("plant-biology-minor", "EVE 140") for l in n.get("limits", [])]
    check("retired: Plant Biology minor: EVE 140 counts for group (a)", any("EVE 140" in l and "PLB 105" in l for l in limits), limits)
    got = [[c.get("code") for c in n["items"]] for n in in_program("science-technology-studies-ab", "STS 162")]
    got = [codes for codes in got if ("CRD 140" in codes or "STS 152" in codes) and "STS 100" not in codes]
    check("retired: Science & Technology Studies: STS 162 in the Law and the Data emphasis lists (options 1-3)", len(got) == 6, len(got))

    # Exclusions: "any upper division ANT course except ANT 101 and ANT 140A".
    made = rows.resolved({"type": "any", "subject": "ANT", "level": "upper", "except": ["ANT 101", "ANT 140A"]}, catalog)
    check("retired: an excluded course is never an option", [c["code"] for c in made["items"]] == ["ANT 133"], made)
    # Every exclusion written by hand (section_choices.json, majors_translated.json):
    # none of its courses is an option of the same rule.
    with open(os.path.join("data", "ucd", "raw_courses.json"), encoding="utf-8") as f:
        real = {c["code"]: c for c in json.load(f)["courses"]}
    with open(os.path.join("data", "ucd", "section_choices.json"), encoding="utf-8") as f:
        fixes = json.load(f)["programs"]
    with open(os.path.join("data", "ucd", "majors_translated.json"), encoding="utf-8") as f:
        translated = json.load(f)

    def with_except(node):
        if isinstance(node, dict):
            if node.get("except"):
                yield node
            for value in node.values():
                yield from with_except(value)
        elif isinstance(node, list):
            for value in node:
                yield from with_except(value)

    wrong, seen = [], 0
    for node in list(with_except(fixes)) + list(with_except(translated)):
        seen += 1
        options = {c["code"] for c in majors.courses_under({"items": [rows.resolved(node, real)]})}
        wrong += sorted(options & set(node["except"]))
    check("retired: no course a hand rule excludes is its option (%d rules)" % seen, seen > 0 and not wrong, wrong)


def test_missing_courses():
    """A course the page's own words put in a list is an option there, with
    the page's limit on it (course-missing-from-list)."""
    def limit_on(lists, code, most, units=False):
        return any(l.get("most") == most and bool(l.get("units")) == units and code in l["codes"]
                   for n in lists for l in n.get("limits") or [])

    # (Each: program, course the page names, a list it must be in found by
    # another course there.)
    cases = [
        ("biological-systems-engineering-bs", "EAE 130A", "BIM 102"),
        ("biological-systems-engineering-bs", "ECS 198", "BIM 102"),
        ("classical-civilization-ab", "CLA 104", "CLA 101A"),
        ("classical-civilization-ab", "LAT 124", "LAT 111"),
        ("classical-civilization-ab", "GRK 199", "GRK 100"),
        ("comparative-literature-ab", "COM 001", "COM 005"),
        ("east-asian-studies-ab", "RST 170", "EAS 190"),
        ("geology-ab", "ECI 175", "ECI 171"),
        ("geology-ab", "EPS 116", "ECI 171"),
        ("geology-bs", "EPS 120", "ECI 171"),
        ("german-ab", "ECN 160B", "ECN 162"),
        ("viticulture-enology-bs", "ITA 021", "FRE 021"),
        ("viticulture-enology-bs", "POR 022", "FRE 021"),
    ]
    for stem, code, beside in cases:
        lists = [n for n in in_program(stem, code) if any(i.get("code") == beside for i in n["items"])]
        check("missing: %s lists %s beside %s" % (stem, code, beside), lists, in_program(stem, code)[:1])

    check("missing: classical civilization keeps CLA 194HA/HB out",
          not in_program("classical-civilization-ab", "CLA 194HA") and not in_program("classical-civilization-ab", "CLA 194HB"))
    check("missing: at most 4 units of CLA 197TC",
          limit_on(in_program("classical-civilization-ab", "CLA 197TC"), "CLA 197TC", 4, True))
    for stem in ("geology-ab", "geology-bs"):
        check("missing: %s caps GEL 115-120 at 3 units" % stem, limit_on(in_program(stem, "EPS 116"), "EPS 120", 3, True))
    check("missing: Viticulture's language area is at most 12 units",
          limit_on(in_program("viticulture-enology-bs", "SPA 021"), "ITA 021", 12, True))
    # ("Upper division Microbiology courses": any MMG course numbered 100 and
    # up, with at most 3 units of 192, 198 and 199.)
    extra = [n for s in program("molecular-medical-microbiology-ab")["sections"] for n in lists_with(s["requirement"], "BIS 104")]
    check("missing: MMG's additional units take any upper division MMG course",
          any(i.get("code") == "MMG 111" for n in extra for i in n["items"]), extra[:1])
    check("missing: at most 3 units of MMG 192/198/199", limit_on(extra, "MMG 199", 3, True))
    eas = program("east-asian-studies-ab")["sections"][0]["requirement"]["items"]
    check("missing: East Asian Studies takes another East Asian language",
          any(i.get("type") == "text" and "East Asian language" in i["text"] for n in eas for i in n.get("items") or []))


def test_unit_caps():
    """A page's cap in units ("Only 4 units from JPN 192, 197T, 198, 199") is
    a limit in units, not one course; "Choose one: PLS 120 or STA 100" inside
    a list counted in units counts one of them; "Two quarters" of a course is
    two of it."""
    majors = davis_majors()
    one = lambda code: {"type": "course", "code": code}
    made = majors.with_one_of_limits({"type": "units", "units": 9, "items": [
        one("PLS 100C"), {"type": "choose", "count": 1, "items": [one("PLS 120"), one("STA 100")]},
        {"type": "choose", "count": 1, "items": [{"type": "all", "items": [one("A 1"), one("A 2")]}, one("B 1")]}]})
    check("caps: a one-of row in a unit list gets a one-course limit",
          made.get("limits") == [{"most": 1, "codes": ["PLS 120", "STA 100"]}], made.get("limits"))
    made = majors.with_one_of_limits({"type": "choose", "count": 2, "items": [
        {"type": "choose", "count": 1, "items": [one("PLS 120"), one("STA 100")]}, one("SSC 109")]})
    check("caps: not in a list counted in courses", "limits" not in made, made)

    def limits_on(stem, code):
        found = []
        for section in program(stem)["sections"]:
            stack = [section["requirement"]]
            while stack:
                node = stack.pop()
                stack.extend(node.get("items") or [])
                found += [l for l in node.get("limits") or [] if code in l["codes"]]
        return found

    check("caps: Precision Agriculture counts PLS 120 or STA 100",
          {"most": 1, "codes": ["PLS 120", "STA 100"]} in limits_on("precision-agriculture-minor", "PLS 120"))
    check("caps: Genetics & Genomics counts BIS 027A or 027B",
          any(l.get("most") == 1 and set(l["codes"]) == {"BIS 027A", "BIS 027B"} for l in limits_on("genetics-genomics-bs", "BIS 027A")))
    for stem, code, most in [("japanese-minor", "JPN 192", 4), ("japanese-ab", "JPN 198", 4), ("japanese-ab", "JPN 194H", 4),
                             ("chinese-minor", "CHN 192", 4), ("biological-systems-engineering-bs", "EBS 192", 4),
                             ("biomedical-engineering-bs", "BIM 192", 4), ("molecular-medical-microbiology-bs", "MMG 199", 3),
                             ("spanish-ab", "SPA 199", 6), ("materials-science-engineering-bs", "ENG 035", 5),
                             ("materials-science-engineering-bs", "EMS 199", 4), ("education-minor", "EDU 199", 4)]:
        check("caps: %s: at most %d units of %s" % (stem, most, code),
              any(l.get("most") == most and l.get("units") is True for l in limits_on(stem, code)), limits_on(stem, code))
    led = [n for n in in_program("landscape-architecture-bs", "LED 190")]
    check("caps: Landscape Architecture asks two quarters of LED 190",
          len(led) == 1 and led[0]["type"] == "choose" and led[0]["count"] == 2, led)

    # (No limit in courses where the list's own words give the cap in units.)
    cap = re.compile(r"\b(?:only|up to|no more than|a maximum of|max)\s+(\d+)\s+units?\b", re.I)
    wrong = []
    for path in sorted(glob.glob(os.path.join("data", "ucd", "programs", "*.json"))):
        with open(path, encoding="utf-8") as f:
            found = json.load(f)
        stack = [s["requirement"] for s in found.get("sections") or []]
        while stack:
            node = stack.pop()
            stack.extend(node.get("items") or [])
            for limit in node.get("limits") or []:
                for sentence in re.split(r"[.;]", node.get("notes") or ""):
                    counted = any(l.get("units") and set(limit["codes"]) & set(l["codes"]) for l in node["limits"])
                    if not limit.get("units") and not counted and cap.search(sentence) and \
                            any(re.search(r"\b%s\b" % re.escape(c.split()[1]), sentence) for c in limit["codes"]):
                        wrong.append((os.path.basename(path), limit["codes"][:3], sentence.strip()[:80]))
    check("caps: no cap in units written as a cap in courses", not wrong, wrong)


def test_bulleted_lists():
    """A bulleted list on the Requirements tab is read with the sentence it
    follows ("Successful completion of the minor requires the following:"),
    not dropped."""
    majors = davis_majors()
    parts = majors.page_parts('<p>Successful completion of the minor requires the following:</p>'
                              '<ul><li>All courses must be taken for a letter grade.</li>'
                              '<li>No more than one course can be counted towards both the major and the minor.</li></ul>'
                              '<ul><li>Alone.</li></ul>')
    check("lists: bullets join the sentence they follow", parts == [
        ("paragraph", "Successful completion of the minor requires the following: All courses must be taken for a letter grade; "
                      "No more than one course can be counted towards both the major and the minor."),
        ("paragraph", "Alone.")], parts)
    for stem in ("agricultural-systems-environment-minor", "biomedical-engineering-minor",
                 "environmental-horticulture-minor", "landscape-restoration-minor"):
        check("lists: %s shows its major/minor overlap rule" % stem,
              any("counted towards both" in n for n in program(stem)["narrative"]))
    check("lists: Plant Biology shows its organic chemistry combinations",
          any("CHE 128A - CHE 128B - CHE 129A - CHE 118C" in n for n in program("plant-biology-bs")["narrative"]))


def test_page_replacements():
    """The page's own "PLS/PLB 102 & PLB/EVE 108 are replaced by PLS/EVE/PLB
    127": where a list offers the old course it offers PLS 127 too."""
    majors = davis_majors()
    catalog = {"PLS 127": {}, "EVE 127": {}, "PLB 127": {}}
    replaced = majors.page_replacements(["PLS/PLB 102 & PLB/EVE 108 are replaced by PLS/EVE/PLB 127."], catalog)
    check("replaced: the page's sentence is read",
          replaced == {"PLS 102": "PLS 127", "PLB 102": "PLS 127", "PLB 108": "PLS 127", "EVE 108": "PLS 127"}, replaced)
    one = lambda code: {"type": "course", "code": code}
    made = majors.with_page_replacements({"type": "choose", "count": 1, "items": [one("PLS 102"), one("PLB 108"), one("PLS 116")]}, replaced)
    check("replaced: the new course once, after the old ones",
          [i["code"] for i in made["items"]] == ["PLS 102", "PLB 108", "PLS 127", "PLS 116"], made)
    for stem, beside in [("ecological-management-restoration-bs", "PLS 116"), ("environmental-horticulture-urban-forestry-bs", "PLB 117"),
                         ("environmental-horticulture-urban-forestry-bs", "ESM 141")]:
        check("replaced: %s offers PLS 127 beside %s" % (stem, beside),
              any(any(i.get("code") == beside for i in n["items"]) for n in in_program(stem, "PLS 127")))


def test_lists_can_be_filled():
    """A list counted in units can be filled from its own courses (at their
    most units), or says why not: Agricultural & Environmental Education's
    Applied Biological Systems Technology area asks 16 units from courses the
    page lists at 14."""
    with open(os.path.join("data", "ucd", "raw_courses.json"), encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}

    def most(code):
        found = re.findall(r"\d+(?:\.\d+)?", str((catalog.get(code) or {}).get("units") or ""))
        return float(found[-1]) if found else None

    short = []
    for path in sorted(glob.glob(os.path.join("data", "ucd", "programs", "*.json"))):
        with open(path, encoding="utf-8") as f:
            found = json.load(f)
        stack = [s["requirement"] for s in found.get("sections") or []]
        while stack:
            node = stack.pop()
            stack.extend(node.get("items") or [])
            if node.get("type") != "units" or any(i.get("type") in ("text", "any", "range") for i in node["items"]):
                continue
            codes, todo = [], list(node["items"])
            while todo:
                item = todo.pop()
                codes += [item["code"]] if item.get("type") == "course" else []
                todo += item.get("items") or []
            units = [most(c) for c in set(codes)]
            if None not in units and sum(units) < node["units"] and "page lists only" not in (node.get("notes") or ""):
                short.append((os.path.basename(path), node.get("label"), node["units"], sum(units)))
    check("filled: every unit list can be filled or says why not", not short, short)
    abt = [n for n in in_program("agricultural-environmental-education-bs", "ABT 161") if n.get("units") == 16]
    check("filled: Agricultural & Environmental Education's ABT area says the page lists only 14 units",
          len(abt) == 1 and "only 14 units" in abt[0].get("notes", ""), abt)


def test_topic_conditions():
    """A row's words on which offerings count, "ECN 190 Topics in Economics
    (selected topics only)", reach the student as a note on the list."""
    majors = davis_majors()
    parts = [("row", {"kind": "course", "text": "ECN 190", "title": "Topics in Economics (selected topics only)", "units": ""}),
             ("row", {"kind": "course", "text": "MUS 198", "title": "Directed Group Study (Topic: Mariachi Ensemble only)", "units": ""}),
             ("row", {"kind": "course", "text": "UWP 001", "title": "Introduction to Academic Literacies (recommended)", "units": ""})]
    found = majors.topic_conditions(parts)
    check("topics: the row's words are read (and only topic words)",
          found == {"ECN 190": "Selected topics only", "MUS 198": "Topic: Mariachi Ensemble only"}, found)

    def notes_with(stem, code):
        return [n.get("notes") or "" for n in in_program(stem, code)]

    check("topics: Economics says ECN 190 counts for selected topics only",
          notes_with("economics-ab", "ECN 190") and all("ECN 190: Selected topics only." in n for n in notes_with("economics-ab", "ECN 190")))
    check("topics: Latin American & Hemispheric Studies says MUS 198 is Mariachi Ensemble only",
          any("MUS 198: Topic: Mariachi Ensemble only." in n for n in notes_with("latin-american-hemispheric-studies-minor", "MUS 198")))


def test_excluded_courses():
    """A course the page excludes from a list isn't an option there:
    Mathematics BS's enrichment courses are 'MAT 111 - MAT 185B ... excluding
    MAT 180'; Physics AB's 'fixed-unit upper division Physics course' (3-4
    units) isn't finished by the 1-unit PHY 190."""
    enrichment = in_program("mathematics-bs", "MAT 111")
    check("excluded: Mathematics BS's two enrichment lists leave out MAT 180",
          len(enrichment) == 2 and not any(i.get("code") == "MAT 180" for n in enrichment for i in n["items"]), len(enrichment))
    check("excluded: MAT 180 stays a capstone course", in_program("mathematics-bs", "MAT 180"))
    physics = [n for n in in_program("physics-ab", "PHY 190") if n.get("count") == 1]
    check("excluded: Physics AB's fixed-unit course needs 3 units", len(physics) == 1 and physics[0].get("min_units") == 3, physics[:1])


def test_course_in_two_categories():
    """A course the page lists in two categories counts against the cap of the
    one it's used for; a cap that would charge it to both leaves it out."""
    caps = [l for n in in_program("film-studies-minor", "ART 150") for l in n.get("limits") or []]
    check("two categories: Film Studies' (e) cap leaves out ART 150, (d) keeps it",
          any("AMS 130" in l["codes"] and "ART 150" not in l["codes"] for l in caps) and
          any(l["codes"] == ["ART 117", "ART 150"] for l in caps), caps)
    fields = [n for n in in_program("political-science-ab", "POL 126") if n.get("count") == 9]
    check("two categories: Political Science says POL 126 and POL 187 are in two fields",
          len(fields) == 1 and "POL 126 under both Comparative Politics and International Relations" in fields[0].get("notes", ""), fields[:1])


def test_one_row_across_groups():
    """Psychology AB's Core Group D row 'PSC 140 or ... HDE 100BV' is one
    course: the site can't limit it across Group D and the second-course list,
    so both say so."""
    lists = [n for n in in_program("psychology-ab", "HDE 100A") if n["type"] == "choose"]
    check("one row: both core lists with HDE 100A say only one of the row counts",
          len(lists) == 2 and all("only one of them counts in the core groups" in n.get("notes", "") for n in lists), len(lists))


def test_field_notes_plain():
    """The notes on courses listed twice say what to do, in students' words."""
    notes = [n.get("notes", "") for stem, code in [("political-science-ab", "POL 126"), ("psychology-ab", "HDE 100A")]
             for n in in_program(stem, code)]
    check("plain words: no 'cap here' or 'row on the page'; Political Science says to count each once",
          not any("cap here" in t or "row on the page" in t for t in notes)
          and any("Count each in one field only; check this yourself." in t for t in notes), notes)


def test_emphasis_totals():
    """Animal Science minor's Animal Biology emphasis is 'additional units to
    complete the 20-unit total' (printed 8): with ANS 015 the three picks are
    11 units, so the list says 9 more are needed then."""
    extra = [n for n in in_program("animal-science-minor", "NUT 115") if n.get("label") == "Additional units to complete the 20-unit total"]
    check("totals: Animal Biology says how many units complete the 20",
          any("9 more units" in n.get("notes", "") for n in extra), [n.get("notes") for n in extra])


def test_waivers():
    """Applied Physics' Physical Oceanography: 'Physics 102 is waived for
    students who take Physics 104B': PHY 102 or PHY 104B, shared with the
    Additional Electives that list PHY 104B."""
    waiver = [n for n in in_program("applied-physics-bs", "PHY 102") if n.get("may_share")]
    check("waivers: Physical Oceanography takes PHY 102 or PHY 104B, shared",
          len(waiver) == 1 and [i["code"] for i in waiver[0]["items"]] == ["PHY 102", "PHY 104B"], waiver)


def test_series_as_courses():
    """Asian American Studies AB: 'six upper division ASA courses: 24' with
    the ASA 194 & ASA 195 series on one row: two of the six, not one; at most
    6 units of ASA 198/199."""
    six = [n for n in in_program("asian-american-studies-ab", "ASA 194") if n.get("count") == 6]
    check("series: ASA 194 and ASA 195 are two of the six courses",
          len(six) == 1 and any(i.get("code") == "ASA 195" for i in six[0]["items"]), six[:1])
    check("series: at most 6 units of ASA 198/199",
          six and {"most": 6, "units": True, "codes": ["ASA 198", "ASA 199"]} in six[0].get("limits", []))


def test_focus_area_math():
    """Marine & Coastal Science: 'students in Marine Ecology & Organismal
    Biology focus area must take MAT 017A-017C or MAT 021A-021B'; the other
    focus areas need a full series. The internship/research words say 3 units."""
    found = program("marine-coastal-science-bs")
    focus = [s for s in found["sections"] if s["name"] == "Focus Area"][0]["requirement"]
    rules = {o["label"]: [i for i in o["items"] if i.get("label", "").startswith("Mathematics for this focus area")] for o in focus["items"]}
    meob = rules.get("Marine Ecology & Organismal Biology") or [{}]
    check("focus math: Marine Ecology takes MAT 017A-C or MAT 021A-B, shared",
          meob[0].get("may_share") and [[c["code"] for c in i["items"]] for i in meob[0].get("items", [])] ==
          [["MAT 017A", "MAT 017B", "MAT 017C"], ["MAT 021A", "MAT 021B"]], meob)
    check("focus math: the other focus areas need a full series",
          all(len(r) == 1 and ["MAT 021A", "MAT 021B", "MAT 021C"] in [[c["code"] for c in i["items"]] for i in r[0]["items"]]
              for label, r in rules.items() if label != "Marine Ecology & Organismal Biology") and len(rules) == 3, list(rules))
    research = [s for s in found["sections"] if s["name"] == "Internship/Research"][0]["requirement"]
    check("focus math: Internship/Research says 3 units", research.get("text", "").startswith("3 units"), research)


def test_competencies_share():
    """Environmental Engineering: 'you can demonstrate achieving the required
    competencies, while also meeting your major requirements'."""
    section = [s for s in program("environmental-engineering-bs")["sections"] if "Competencies" in s["name"]]
    check("competencies: Environmental Engineering's competencies may share courses",
          len(section) == 1 and section[0]["requirement"].get("may_share") is True, section[:1])


def test_suggested_double_count():
    """Plant Sciences BS, Applied Plant Ecology Option: 'Suggest selecting one
    of these to meet the major's Ecology depth requirement' (ENH 160 & 160L,
    PLB 117, PLS 147 & 147L): one of them counts in both places."""
    shared = [n for n in in_program("plant-sciences-bs", "PLB 117") if n.get("may_share")]
    check("suggested: the footnoted Ecology courses may count in the option too",
          len(shared) == 1 and {"ENH 160", "PLB 117", "PLS 147"} <=
          {c for i in shared[0]["items"] for c in ([i.get("code")] + [j.get("code") for j in i.get("items") or []])}, shared)


def test_two_more_from_lists():
    """Design AB: 'Choose two from list A, B, or C that have not been
    previously counted', and List B includes 'One from the following approved
    list may count': those courses are options of the two, one at most."""
    two = [n for n in in_program("design-ab", "CDM 100") if n.get("count") == 2]
    check("two more: Design's last two may include one approved non-DES course",
          len(two) == 1 and any(l.get("most") == 1 and "DRA 124A" in l["codes"] for l in two[0].get("limits", [])), two[:1])


def test_technical_electives_counted():
    """Biochemical Engineering's technical electives were words only, so no
    course could count: now 8 units of upper division engineering or science
    courses, at least 3 of them engineering, at most 4 of ECH 192/198/199."""
    lists = [n for n in in_program("biochemical-engineering-bs", "ECH 155") if n.get("units") == 8]
    limits = lists[0].get("limits", []) if lists else []
    check("technical: Biochemical Engineering counts 8 units of technical electives",
          len(lists) == 1 and any(i.get("code") == "MCB 120L" or i.get("code") == "STA 108" for i in lists[0]["items"]), len(lists))
    check("technical: at least 3 engineering units, at most 4 of ECH 192/198/199",
          any(l.get("least") == 3 and l.get("units") and "ECH 155" in l["codes"] and "STA 108" not in l["codes"] for l in limits) and
          {"most": 4, "units": True, "codes": ["ECH 192", "ECH 198", "ECH 199"]} in limits, limits[:0])
    check("technical: no 190C, and no outside 192/198/199",
          lists and not any(i.get("code") in ("ECH 190C", "ECS 199", "BIS 192", "MAT 198") for i in lists[0]["items"]))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join("data", "ucd", "raw_courses.json"), encoding="utf-8") as f:
        ucd_parser = build_prereqs.make_parser(json.load(f)["courses"])
    test_tidy()
    test_recommendations()
    test_readings(ucd_parser)
    test_labels(ucd_parser)
    test_replaced_courses()
    test_printed_units()
    test_retired_codes()
    test_missing_courses()
    test_unit_caps()
    test_bulleted_lists()
    test_page_replacements()
    test_lists_can_be_filled()
    test_topic_conditions()
    test_excluded_courses()
    test_course_in_two_categories()
    test_one_row_across_groups()
    test_field_notes_plain()
    test_emphasis_totals()
    test_waivers()
    test_series_as_courses()
    test_focus_area_math()
    test_competencies_share()
    test_suggested_double_count()
    test_two_more_from_lists()
    test_technical_electives_counted()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
