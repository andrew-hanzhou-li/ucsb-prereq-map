"""
test_uci.py: checks on UC Irvine's prerequisite reader, and on program rules.

    py tests/test_uci.py

Each case is a real catalogue line whose reading went wrong once, or a kind
of line that only Irvine writes. Needs data/uci/raw_courses.json (from
extract.py) for Irvine's subject codes. The last check scores the reader on
tests/uci_labels.json.
"""

import importlib.util
import json
import os
import sys

sys.path.insert(0, "pipeline")

from measure import without_repeats              # noqa: E402
from notation import to_notation                  # noqa: E402

# (Loaded by its path: the other campuses have a build_prereqs module too.)
_spec = importlib.util.spec_from_file_location(
    "uci_build_prereqs", os.path.join("pipeline", "campuses", "uci", "build_prereqs.py"))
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
    """The same answer, the way measure.py compares them."""
    return without_repeats(a) == without_repeats(b)


def test_readings(parser):
    cases = {
        # Brackets, grades and AP scores, as the Registrar writes them.
        "I&C SCI 6D with a minimum grade of C and (MATH 3A with a minimum grade of C or I&C SCI 6N with a minimum grade of C) "
        "and (MATH 2B with a minimum grade of C or AP Calculus BC with a minimum score of 4) and I&C SCI 46 with a minimum grade of C":
            "I&C SCI 6D[C] & (MATH 3A[C] | I&C SCI 6N[C]) & (MATH 2B[C] | @exam) & I&C SCI 46[C]",
        # "(may be taken concurrently)" comes before the grade.
        "FRENCH 2C (may be taken concurrently) with a minimum grade of C or French Language and Culture with a minimum score of 4":
            "FRENCH 2C*[C] | @exam",
        # A corequisite is taken in the same quarter; named twice, it's one course that may be concurrent.
        "(BIO SCI 100 or BIO SCI 108) and BIO SCI E106. Corequisite: BIO SCI E106": "(BIO SCI 100 | BIO SCI 108) & BIO SCI E106*",
        "ECON 100B. Corequisite: ECON 100C or ECON 105C": "ECON 100B & (ECON 100C* | ECON 105C*)",
        # A corequisite that is one option of a "one of" is that option, taken in the same
        # quarter (CHEM 51A): not a second course, which put the CHEM 1 series in M2-series plans.
        "(CHEM 1C with a minimum grade of C- or CHEM M2C with a minimum grade of C-) and (CHEM 1LD with a minimum grade "
        "of C- or CHEM M2LB with a minimum grade of C-). Corequisite: CHEM 1LD":
            "(CHEM 1C[C-] | CHEM M2C[C-]) & (CHEM 1LD*[C-] | CHEM M2LB[C-])",
        "MATH 3A and (CHEM 132A or PHYSICS 113A). Corequisite: CHEM 132A": "MATH 3A & (CHEM 132A* | PHYSICS 113A)",
        "CHEM 1B or CHEM M2B. Corequisite: CHEM 1B or CHEM M2B": "CHEM 1B* | CHEM M2B*",
        # "Placement ... is also accepted" is another way to meet everything before it.
        "ARABIC 1B with a minimum grade of C or ARABIC S1AB with a minimum grade of C. Placement is also accepted":
            "ARABIC 1B[C] | ARABIC S1AB[C] | @exam",
        "Placement into KOREAN 1A or KOREAN 1B": "@exam",
        # Unbracketed: "or" binds tighter at the top of a line, "and" inside brackets.
        "MATH 2A or AP Calculus AB with a minimum score of 3 or AP Calculus BC with a minimum score of 3 and "
        "(MATH 2B or AP Calculus BC with a minimum score of 4)": "(MATH 2A | @exam) & (MATH 2B | @exam)",
        "I&C SCI 6B with a minimum grade of C and (STATS 67 with a minimum grade of C or (STATS 7 with a minimum grade of C "
        "or AP Statistics with a minimum score of 3) and STATS 120A with a minimum grade of C)":
            "I&C SCI 6B[C] & (STATS 67[C] | ((STATS 7[C] | @exam) & STATS 120A[C]))",
        # A bare number takes the subject before it.
        "(ENGLISH 101W or WRITING 101W) and (ENGLISH 100 and 102A) or (ENGLISH 102A and 102B)":
            "(ENGLISH 101W | WRITING 101W) & ((ENGLISH 100 & ENGLISH 102A) | (ENGLISH 102A & ENGLISH 102B))",
        # Sentences: writing requirements, advice, notes and counts.
        "ART 81A. Satisfactory completion of the Lower-Division Writing requirement": "ART 81A & @other",
        "HISTORY 40A. Satisfaction of the UC Entry Level Writing requirement": "HISTORY 40A & @exam",
        "Recommended: A passing score on the Pre-Calculus Self-Assessment exam. Not for students with a score of 3 or higher "
        "on the AP Calc AB exam": "-",
        "Prerequisites vary": "-",
        "Two quarters of EARTHSS 199. Satisfactory completion of the Lower-Division Writing requirement": "@other",
        "BME 180A. BME 180A, BME 180B, and BME 180C must be taken in the same academic year": "BME 180A",
        "Undergraduate or graduate advisor approval required": "@consent",
        "PSCI 192B": "PSCI 192B",
        "SOCECOL 195B. Acceptance to Advanced Field Study required": "SOCECOL 195B & @restriction",
    }
    for text, expected in cases.items():
        got = to_notation(build_prereqs.parse(parser, text)["requires"])
        check("reading of %r" % text, same(got, expected), "got " + got)
    got = build_prereqs.parse(parser, "COMPSCI 161", "COMPSCI 161")["requires"]
    check("a course doesn't require itself", got is None, got)


# Exactly right, by (group, set), when these tests were written (out of 67
# random and 33 major per group). measure.py --campus uci prints the current
# numbers; raise these when the reader gets better.
SCORE_FLOOR = {
    ("tuning", "random"): 67, ("tuning", "major"): 33,
    ("heldout", "random"): 67, ("heldout", "major"): 33,
    ("final", "random"): 67, ("final", "major"): 33,
}


def test_labels(parser):
    with open(os.path.join("tests", "uci_labels.json"), encoding="utf-8") as f:
        labels = json.load(f)["courses"]
    check("uci_labels.json has 300 courses", len(labels) == 300, len(labels))
    right = {}
    for label in labels:
        got = to_notation(build_prereqs.parse(parser, label["prereq_text"], label["code"])["requires"])
        key = (label["group"], label["set"])
        right[key] = right.get(key, 0) + same(got, label["expected"])
    for key, floor in SCORE_FLOOR.items():
        check("score %s/%s is at least %d" % (key + (floor,)), right.get(key, 0) >= floor, right.get(key, 0))


def program(stem):
    with open(os.path.join("data", "uci", "programs", stem + ".json"), encoding="utf-8") as f:
        return json.load(f)


def nodes_of(node):
    yield node
    for item in node.get("items") or []:
        yield from nodes_of(item)


def labelled(stem, section, label):
    """The first group of a program's section whose label starts with `label`."""
    for s in program(stem)["sections"]:
        if s["name"] == section:
            for node in nodes_of(s["requirement"]):
                if (node.get("label") or "").startswith(label):
                    return node
    return None


def codes_in(node):
    return [n["code"] for n in nodes_of(node or {}) if n.get("type") == "course"]


def test_programs():
    """Program rules from the catalogue's pages that a translation or a
    hand fix once got wrong."""
    # Chemistry: "CHEM 180 and CHEM H180 can be counted toward this requirement no
    # more than once" (the footnote on CHEM 180 in the laboratory list): honors
    # research counts as a laboratory elective, once.
    honors = ["CHEM 180", "CHEM H180A", "CHEM H180B", "CHEM H180C"]
    for stem in ("chemistry-b-s", "chemistry-b-s-american-chemical-society-certification",
                 "chemistry-b-s-concentration-in-chemical-biology", "chemistry-b-s-concentration-in-chemistry-education",
                 "chemistry-b-s-specialization-in-environmental-chemistry", "chemistry-b-s-specialization-in-medicinal-chemistry",
                 "chemistry-b-s-specialization-in-nuclear-and-radiochemistry", "chemistry-b-s-specialization-in-synthetic-chemistry"):
        node = labelled(stem, "Elective Requirements", "Laboratories")
        check("%s Laboratories takes honors research" % stem, node is not None and set(honors) <= set(codes_in(node)))
        check("%s Laboratories counts CHEM 180 or H180 once" % stem,
              node is not None and {"most": 1, "codes": honors} in (node.get("limits") or []))
        # (A limit holds inside one list only: research counts in the laboratory list
        # alone, so it can't count once there and again in "One more elective".)
        node = labelled(stem, "Elective Requirements", "One more elective")
        check("%s One more elective takes no research" % stem, node is not None and not set(honors) & set(codes_in(node)))
    node = labelled("chemistry-b-s-concentration-in-theoretical-and-computational-chemistry-and-quantum-science",
                    "Concentration in Theoretical and Computational Chemistry and Quantum Science", "Further courses")
    check("theoretical chemistry: further courses take honors research once",
          node is not None and set(honors) <= set(codes_in(node)) and {"most": 1, "codes": honors} in (node.get("limits") or []))

    # Computational Physics: "Students in the computational track can use one of these
    # courses [the programming list] to satisfy the major requirement" (PHYSICS 53).
    stem = "physics-b-s-concentration-in-computational-physics"
    node = labelled(stem, "Departmental Requirements", "Programming course")
    check("computational physics: any listed programming course meets the major's PHYSICS 53",
          node is not None and node["type"] == "choose" and node["count"] == 1 and
          {"PHYSICS 53", "I&C SCI 31", "EECS 12", "MATH 9"} <= set(codes_in(node)))
    top = [i for s in program(stem)["sections"] if s["name"] == "Departmental Requirements" for i in s["requirement"]["items"]]
    check("computational physics: PHYSICS 53 is no longer required outright", not any(i.get("code") == "PHYSICS 53" for i in top))

    # Pharmaceutical Sciences: "To count as an upper division elective, PHRMSCI H199 must be
    # taken in addition to at least 12 units of PHRMSCI 199 or ..." (no node holds it: a note).
    for stem in ("pharmaceutical-sciences-b-s", "pharmaceutical-sciences-b-s-medicinal-pharmacology-specialization"):
        node = labelled(stem, "E. Upper-Division Electives", "Upper-division electives")
        check("%s: the PHRMSCI H199 condition is shown" % stem,
              node is not None and "PHRMSCI H199" in codes_in(node) and "at least 12 units of PHRMSCI 199" in (node.get("notes") or ""))

    # Courses the page names for a list that the list lacked.
    # Applied Physics: "PHYSICS 20" is PHYSICS 20A, 20B, 20D and 20E in the catalogue.
    p20 = ["PHYSICS 20A", "PHYSICS 20B", "PHYSICS 20D", "PHYSICS 20E"]
    node = next(s["requirement"] for s in program("applied-physics-b-s")["sections"] if s["name"].startswith("H."))
    check("applied physics: section H takes PHYSICS 20A-20E, in the eight lower-division units",
          set(p20) <= set(codes_in(node)) and "PHYSICS 20" not in codes_in(node) and
          any(set(p20) <= set(l["codes"]) and l.get("most") == 8 for l in node.get("limits") or []))
    # Social Ecology: "A maximum of one PSY 196 course [and one CRM/LAW C196] may be counted toward the major."
    node = next(s["requirement"] for s in program("social-ecology-b-a")["sections"] if s["name"].startswith("B."))
    check("social ecology: list B takes PSY 196 and CRM/LAW C196", {"PSY 196", "CRM/LAW C196"} <= set(codes_in(node)))
    # "Seven additional courses (28 units ...)": SOCECOL 186A and 186B have 2 units each.
    check("social ecology: list B needs seven courses and 28 units", node["count"] == 7 and node.get("min_units") == 28)

    # Civic and Community Engagement minor: part D's list ends with the Leadership and
    # Public Policy theme, which the Poverty track and other students choose from too.
    stem = "civic-and-community-engagement-minor"
    leadership = {"UPPP 109", "MGMT 129", "SOC SCI 181A", "UNI STU 110", "UNI STU 85C", "INTL ST 152A"}
    for label in ("Poverty track electives", "Other students"):
        node = labelled(stem, "B-D. Track and electives", label)
        check("civic engagement: %s take the Leadership and Public Policy theme" % label,
              node is not None and leadership <= set(codes_in(node)) and "CRM/LAW C127" in codes_in(node))
    node = labelled(stem, "B-D. Track and electives", "Poverty track electives")
    check("civic engagement: the Poverty track still chooses four", node is not None and node["count"] == 4)

    # Rules that count courses, over series rows ("CHEM 1A - CHEM 1B - CHEM 1C"): each
    # course is one of the count, not the whole series.
    def singly(node, codes):
        return node is not None and all(any(i.get("code") == c for i in node["items"]) for c in codes)
    node = labelled("chemistry-b-s-concentration-in-theoretical-and-computational-chemistry-and-quantum-science",
                    "Concentration in Theoretical and Computational Chemistry and Quantum Science", "Further courses")
    check("theoretical chemistry: PHYSICS 111A-112B count one by one",
          singly(node, ["PHYSICS 111A", "PHYSICS 111B", "PHYSICS 112A", "PHYSICS 112B"]))
    node = labelled("language-science-b-a", "Additional Miscellaneous", "D. Select four")
    check("language science: CHINESE 100A-C, JAPANSE 100A-B and MUSIC 158A-C count one by one",
          singly(node, ["CHINESE 100A", "CHINESE 100C", "JAPANSE 100B", "MUSIC 158A", "MUSIC 158C"]) and node["count"] == 4)
    # "No more than two courses numbered LSCI 195A, LSCI 195B, LSCI 195C, or 199 may be counted
    # toward the major": C takes one of 195A-C (one place), D at most one of them or 199.
    research = ["LSCI 195A", "LSCI 195B", "LSCI 195C", "LSCI 199"]
    c = labelled("language-science-b-a", "Research Frontier", "C. Select any four")
    in_c = [i for i in (c or {}).get("items", []) if set(codes_in(i)) & set(research)]
    check("language science: at most two of LSCI 195A-C and 199 in C and D together",
          node is not None and {"most": 1, "codes": research} in node.get("limits", []) and
          len(in_c) == 1 and in_c[0].get("count") == 1)
    stem = "physics-b-s-concentration-in-physics-education"
    node = next(i for s in program(stem)["sections"] if s["name"] == "Physics Education: Requirements"
                for i in s["requirement"]["items"] if i.get("type") == "choose")
    check("physics education: four general science courses, CHEM 1A-1C and PHYSICS 20A-20B one by one",
          singly(node, ["CHEM 1A", "CHEM 1B", "CHEM 1C", "PHYSICS 20A", "PHYSICS 20B", "BIO SCI 93"]) and node["count"] == 4)
    # "Successful completion of EDUC 143AW - EDUC 143BW and EDUC 148 will be accepted in lieu
    # of PHYSICS 125A and PHYSICS 194 for Cal Teach students."
    top = next(s["requirement"] for s in program(stem)["sections"] if s["name"] == "Departmental Requirements")
    options = [sorted(codes_in(o)) for i in top["items"] if i.get("type") == "choose" and "PHYSICS 125A" in codes_in(i) for o in i["items"]]
    check("physics education: PHYSICS 125A and 194, or EDUC 143AW, 143BW and 148",
          options == [["PHYSICS 125A", "PHYSICS 194"], ["EDUC 143AW", "EDUC 143BW", "EDUC 148"]] and
          not any(i.get("code") in ("PHYSICS 125A", "PHYSICS 194") for i in top["items"]))
    stem = "physics-b-s-concentration-in-computational-physics"
    node = next(i for s in program(stem)["sections"] if s["name"] == "Computational Physics: upper-division electives"
                for i in s["requirement"]["items"] if i.get("count") == 3)
    check("computational physics: three upper-division courses, MATH 105A, 105B and 107 one by one",
          singly(node, ["MATH 105A", "MATH 105B", "MATH 107", "COMPSCI 166"]))
    # "Five additional coherently related four-unit courses": the 1-unit laboratories
    # MATH 105LA, 105LB and 107L are taken with their lectures and are no electives alone.
    # "ENGRCEE 20, EECS 10, EECS 12, and I&C SCI 31 are considered equivalent; only one counts
    # toward the lower division requirement": they are in three lists, so the rule is a
    # course-level one (data/uci/no_double_credit.json), and the graph carries it.
    with open(os.path.join("site", "data", "uci", stem + ".json"), encoding="utf-8") as f:
        rules = json.load(f).get("one_credit") or []
    check("computational physics: only one of ENGRCEE 20, EECS 10, EECS 12 and I&C SCI 31 counts",
          {"codes": ["ENGRCEE 20", "EECS 10", "EECS 12", "I&C SCI 31"], "major_only": True} in rules)
    # "A total of six elective courses": one programming course, three upper-division, two
    # more; statistics is allowed ("no more than one"), not a list of its own.
    lower = next(s["requirement"] for s in program(stem)["sections"] if s["name"] == "Computational Physics: lower-division electives")
    upper = next(s["requirement"] for s in program(stem)["sections"] if s["name"] == "Computational Physics: upper-division electives")
    check("computational physics: six electives, and no statistics course required",
          [i["count"] for i in lower["items"]] + [i["count"] for i in upper["items"]] == [1, 3, 2] and
          "STATS 7" not in codes_in(lower) and "STATS 7" in codes_in(upper))
    labs = {"MATH 105LA", "MATH 105LB", "MATH 107L"}
    upper = next(s["requirement"] for s in program(stem)["sections"] if s["name"] == "Computational Physics: upper-division electives")
    check("computational physics: no 1-unit laboratory counts as an elective",
          not labs & set(codes_in(upper)) and node.get("each_units") == 4)

    # Chicano/Latino Studies C: "one comparative ethnic studies course selected from African
    # American Studies, Asian American Studies, or CHC/LAT 183" sets no level.
    node = next(s["requirement"] for s in program("chicano-latino-studies-b-a")["sections"] if s["name"].startswith("C."))
    check("chicano/latino studies: lower-division AFAM and ASIANAM count for C",
          {"AFAM 40A", "ASIANAM 50", "AFAM 111A", "CHC/LAT 183"} <= set(codes_in(node)) and node["count"] == 1)

    # Psychology E: "seven additional four-unit COGS lecture courses": no COGS 112L laboratories.
    node = next(s["requirement"] for s in program("psychology-b-s")["sections"] if s["name"].startswith("E."))
    check("psychology: no laboratories among the lecture electives",
          not any(c.startswith("COGS 112L") for c in codes_in(node)) and {"COGS 112A", "COGS 199"} <= set(codes_in(node)))

    # "BIO SCI D103-D190, E106-E190, M114-M190, N110-N190" are lettered courses only.
    unlettered = {"BIO SCI 105", "BIO SCI 108", "BIO SCI M112", "BIO SCI 190"}
    node = labelled("human-biology-b-s", "Major Requirements for the B.S. in Human Biology", "C. Upper-Division Biology Electives")
    check("human biology: the elective ranges are lettered courses only",
          node is not None and not unlettered & set(codes_in(node)) and
          {"BIO SCI D103", "BIO SCI E106", "BIO SCI M114", "BIO SCI N190", "PHRMSCI 177"} <= set(codes_in(node)))
    node = labelled("physiology-and-exercise-science-b-s", "B. Upper-Division Electives", "Select one 4-unit course")
    check("physiology and exercise science: the elective ranges are lettered courses only, without N120A-C",
          node is not None and not unlettered & set(codes_in(node)) and "BIO SCI N120A" not in codes_in(node) and
          {"BIO SCI D103", "BIO SCI E106", "BIO SCI M114", "BIO SCI N110"} <= set(codes_in(node)))
    # "Four-unit courses": BIO SCI D113 and D114 (1 unit each) don't finish them.
    for stem, section, label in (("human-biology-b-s", "Major Requirements for the B.S. in Human Biology", "C. Upper-Division Biology Electives"),
                                 ("physiology-and-exercise-science-b-s", "B. Upper-Division Electives", "Select one 4-unit course")):
        node = labelled(stem, section, label)
        check("%s: each elective has 4 units or more" % stem, node is not None and node.get("each_units") == 4)

    # Environmental and Earth System Science C: "Any 4-unit upper-division EARTHSS courses ...
    # EARTHSS 199 or one quarter of EARTHSS H199A -B-C may count only once".
    node = labelled("environmental-and-earth-system-science-b-s", "Major Requirements", "C. Select three additional electives")
    research = ["EARTHSS 199", "EARTHSS H199A", "EARTHSS H199B", "EARTHSS H199C"]
    check("earth system science: research counts once in C, and no 1- or 2-unit EARTHSS course counts",
          node is not None and {"most": 1, "codes": research} in node.get("limits", []) and
          not {"EARTHSS 190A", "EARTHSS 190B", "EARTHSS 192"} & set(codes_in(node)) and "EARTHSS 190CW" in codes_in(node))

    # Environmental and Earth System Science: the Geosciences Education concentration (a
    # teaching credential, not planned) is shown in words, as an optional section.
    section = next((s for s in program("environmental-and-earth-system-science-b-s")["sections"]
                    if "Geosciences Education" in s["name"]), None)
    check("earth system science: the Geosciences Education concentration is shown, optional and uncounted",
          section is not None and section.get("optional") and section["requirement"]["type"] == "text" and
          "EDUC 158" in section["requirement"]["text"])

    # Chemistry ACS certification C and D: "One course or the lecture/lab pair": CHEM 133,
    # 150 or 177 alone is enough, and with its laboratory it is still one choice.
    node = labelled("chemistry-b-s-american-chemical-society-certification", "American Chemical Society Certification", "B, C and D")
    pairs = [i for i in (node or {}).get("items", []) if i.get("type") != "course"]
    check("chemistry ACS: each lecture/lab pair is one 'one of', not both required",
          node is not None and sorted(codes_in(p) for p in pairs) == [["CHEM 133", "CHEM 133L"], ["CHEM 150", "CHEM 150L"], ["CHEM 177", "CHEM 177L"]]
          and all(p["type"] == "choose" and p["count"] == 1 for p in pairs))

    # Public Health Sciences B: "Three additional upper-division courses with at least two
    # courses chosen from the Public Health Sciences topic area."
    stem, section = "public-health-sciences-b-s", "B. Upper-Division Requirements"
    topic, third = labelled(stem, section, "Public Health Sciences topic area"), labelled(stem, section, "One more upper-division course")
    check("public health sciences: two from the topic area and one more upper-division course",
          topic is not None and topic["count"] == 2 and third is not None and third["count"] == 1 and third.get("open")
          and set(codes_in(topic)) <= set(codes_in(third)))

    # Art History, Americas: "Art History 140" is ART HIS 140A and 140B in the catalogue.
    node = labelled("art-history-b-a", "Departmental Requirements for the Major", "Americas")
    check("art history: the Americas region takes ART HIS 140A and 140B",
          node is not None and {"ART HIS 140A", "ART HIS 140B", "ART HIS 163"} <= set(codes_in(node)) and "ART HIS 140" not in codes_in(node))

    # Classics, Greek Focus: "six upper-division courses in GREEK 100-104, GREEK 120": GREEK 120
    # isn't in the catalogue, but a student who has it can count it.
    node = labelled("classics-b-a-emphasis-in-greek-and-latin-language-and-literature", "A. Greek Focus or Latin Focus", "Greek Focus")
    units = next((i for i in (node or {}).get("items", []) if i.get("type") == "units"), None)
    check("classics: GREEK 120 counts in the Greek Focus, as a course not in the catalogue",
          units is not None and {"type": "course", "code": "GREEK 120", "status": "inactive"} in units["items"])

    # Rules in words that students didn't see.
    def notes_of(stem):
        return " ".join(n.get("notes") or "" for s in program(stem)["sections"] for n in nodes_of(s["requirement"]))
    check("biology/education: the U.S. Constitution course or exam is shown",
          "POL SCI 21A satisfies this requirement" in notes_of("biology-education-b-s"))
    check("chicano/latino studies: the study abroad in Mexico option is shown",
          "study abroad program in Mexico" in notes_of("chicano-latino-studies-b-a"))
    check("global health minor: the capstone symposium is shown",
          "presented at a symposium" in notes_of("global-health-minor"))

    # Asian Studies minor B: "Three quarters of course work in one Asian language ... beyond the
    # first-year level": no single course (JAPANSE 104A, KOREAN 104A, CHINESE 115) is enough.
    node = labelled("asian-studies-minor", "Requirements for the Interdisciplinary Minor in Asian Studies", "B. Three quarters")
    options = (node or {}).get("items", [])
    check("asian studies: each language option is three quarters",
          len(options) == 4 and all(o.get("type") == "choose" and o.get("count") == 3 for o in options))
    check("asian studies: JAPANSE 104A, KOREAN 104A and CHINESE 115 are quarters of a language, not whole options",
          all(o.get("type") != "course" for o in options) and
          {"JAPANSE 104A", "KOREAN 104A", "CHINESE 115", "CHINESE 2C", "CHINESE 103A"} <= set(codes_in(node)))

    # Chemistry Education: EDUC 143AW-143BW and EDUC 148 "in lieu of three electives", and the
    # remaining two in "any combination" of lectures and laboratories.
    stem = "chemistry-b-s-concentration-in-chemistry-education"
    top = next(s["requirement"] for s in program(stem)["sections"] if s["name"] == "Elective Requirements")
    cal_teach = next((o for o in top.get("items", []) if (o.get("label") or "").startswith("With the Cal Teach")), None)
    two = labelled(stem, "Elective Requirements", "Two more electives")
    check("chemistry education: five electives, or the Cal Teach courses and any two",
          top["type"] == "choose" and top["count"] == 1 and cal_teach is not None and
          {"EDUC 143AW", "EDUC 143BW", "EDUC 148"} <= set(codes_in(cal_teach)) and
          two is not None and two["count"] == 2 and {"CHEM 125", "CHEM 153", "BIO SCI M114L"} <= set(codes_in(two)))

    # Public Health minor: "Seven upper-division courses in Public Health with at least one
    # course from four of the five areas": the other three may be any upper-division PUBHLTH course.
    node = labelled("public-health-minor", "Requirements for the Minor", "Three more upper-division Public Health courses")
    check("public health minor: the three more courses take PUBHLTH 100 and 190-199 too",
          node is not None and {"PUBHLTH 100", "PUBHLTH 101", "PUBHLTH 189", "PUBHLTH 190", "PUBHLTH 199"} <= set(codes_in(node)))

    # School of Biological Sciences: "All students must meet the School Requirements." The
    # major lists showed only upper-division courses, so Auto-fill planned nothing.
    stems = ["biological-sciences-b-s", "biochemistry-and-molecular-biology-b-s", "biology-education-b-s",
             "developmental-and-cell-biology-b-s", "ecology-and-evolutionary-biology-b-s", "genetics-b-s",
             "human-biology-b-s", "microbiology-and-immunology-b-s", "neurobiology-b-s",
             "physiology-and-exercise-science-b-s"]
    core = {"BIO SCI 93", "BIO SCI 94", "BIO SCI 97", "BIO SCI 98", "BIO SCI 99", "CHEM 1A", "CHEM 1B", "CHEM 1C",
            "CHEM 1LC", "CHEM 1LD", "CHEM 51A", "CHEM 51B", "CHEM 51LB", "MATH 5A", "MATH 5B", "PHYSICS 3A",
            "PHYSICS 3B", "PHYSICS 3C", "PHYSICS 3LB", "PHYSICS 3LC"}
    # "BIO SCI 100, CHEM 51C, and CHEM 51LC are not required of Biology/Education majors."
    variation = {"BIO SCI 100", "CHEM 51C", "CHEM 51LC"}
    for stem in stems:
        section = next((s for s in program(stem)["sections"] if s["name"] == "School Requirements"), None)
        have = set(codes_in(section["requirement"])) if section else set()
        education = stem == "biology-education-b-s"
        check("%s: the School of Biological Sciences requirements are listed" % stem, core <= have,
              sorted(core - have))
        check("%s: BIO SCI 100 and CHEM 51C, 51LC" % stem,
              not variation & have if education else variation <= have, sorted(variation & have))
        # (The catalogue page itself, read 2026-12-28: a statistics course, BIO SCI 90L, a
        # seminar, the honors and majors courses, and each physics series with its own labs.)
        more = {"STATS 7", "STATS 8", "MATH 2D", "MATH 3A", "BIO SCI 90L", "BIO SCI 2A", "BIO SCI 190",
                "BIO SCI H93", "CHEM M2A", "CHEM M2LB", "CHEM M52LA"}
        check("%s: statistics, BIO SCI 90L, the seminar and the honors courses" % stem, more <= have,
              sorted(more - have))
        physics = next((n for n in nodes_of(section["requirement"]) if n.get("label", "").startswith("Physics")), None) if section else None
        check("%s: each physics series with its own labs, one choice" % stem,
              physics is not None and physics.get("type") == "choose" and
              [sorted(codes_in(o)) for o in physics["items"]] == [
                  ["PHYSICS 3A", "PHYSICS 3B", "PHYSICS 3C", "PHYSICS 3LB", "PHYSICS 3LC"],
                  ["PHYSICS 7C", "PHYSICS 7D", "PHYSICS 7E", "PHYSICS 7LC", "PHYSICS 7LD"]])


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join("data", "uci", "raw_courses.json"), encoding="utf-8") as f:
        uci_parser = build_prereqs.make_parser(json.load(f)["courses"])
    test_readings(uci_parser)
    test_labels(uci_parser)
    test_programs()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
