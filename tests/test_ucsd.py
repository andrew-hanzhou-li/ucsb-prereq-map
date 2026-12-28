"""
test_ucsd.py: checks on UC San Diego's catalog reader and its parser rules.

    py tests/test_ucsd.py

Each case is a real catalog line (or a short made-up one) whose reading went
wrong once. Needs data/ucsd/raw_courses.json (from extract.py) for UCSD's
subject codes.
"""

import json
import os
import re
import sys
import time

sys.path.insert(0, "pipeline")
sys.path.insert(0, os.path.join("pipeline", "campuses", "ucsd"))

import build_prereqs   # noqa: E402
import extract         # noqa: E402
from notation import to_notation   # noqa: E402
from parser import Parser          # noqa: E402

passed = failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, detail))


def test_name_lines():
    cases = {
        "CSE 100": ["CSE 100"],
        "CSE 256/LING 256": ["CSE 256", "LING 256"],
        "AAS/ANSC 185": ["AAS 185", "ANSC 185"],
        "HIEU 160/260": ["HIEU 160", "HIEU 260"],
        "DSC 10/R": ["DSC 10", "DSC 10R"],
        "POLI 30 or 30D": ["POLI 30", "POLI 30D"],
        "MATH 20A-B-C": ["MATH 20A", "MATH 20B", "MATH 20C"],
        "ECE 145AL-BL-CL": ["ECE 145AL", "ECE 145BL", "ECE 145CL"],
        "VIS 128A–E": ["VIS 128A", "VIS 128B", "VIS 128C", "VIS 128D", "VIS 128E"],
        "EDS 128 A-B": ["EDS 128A", "EDS 128B"],
        "GSS 21-22-23": ["GSS 21", "GSS 22", "GSS 23"],
        "HITO 193/POLI 194/COM GEN 194": ["HITO 193", "POLI 194", "COM GEN 194"],
    }
    for text, expected in cases.items():
        got = extract.expand_codes(text)
        check("name line %r" % text, got == expected, got)
    match = extract.NAME_LINE.match("POLI 30 or 30D. Political Inquiry (4)")
    check("name line: 'or' doesn't end up in the title", match and match.group("title") == "Political Inquiry",
          match and match.group("title"))
    check("units of a sequence", extract.split_units("4-4-4", 3) == ["4", "4", "4"])


def test_notes_split():
    cases = [
        ("CSE 8B or CSE 11; restricted to undergraduates. Graduate students will be allowed as space permits.",
         "CSE 8B or CSE 11; restricted to undergraduates."),
        ("upper-division standing. Will not receive credit for SOCI 152 and SOCC 152.", "upper-division standing."),
        ("BIBC 100. Note: Students may not receive credit for both BIBC 102 and CHEM 114B.", "BIBC 100."),
        ("CSE 100; bioinformatics majors only. (S).", "CSE 100; bioinformatics majors only."),
        ("ECON 100A. Enrollment limited to majors in the Department of Economics.",
         "ECON 100A. Enrollment limited to majors in the Department of Economics."),
        ("AP Chemistry score of 4. Recommended: a physics course. Concurrent enrollment in MATH 20A.",
         "AP Chemistry score of 4. Concurrent enrollment in MATH 20A."),
        ("EDS 140, department approval. This form provides the instructor with information; EDS 139 must be taken "
         "as a corequisite.", "EDS 140, department approval. EDS 139 must be taken as a corequisite."),
    ]
    for text, expected in cases:
        got = extract.split_prereq_text(text)[0]
        check("notes split: %r" % text[:50], got == expected, got)


def test_recommendations():
    cases = {
        "CHEM 40B or 140B (a grade of C or higher in CHEM 40B or 140B is strongly recommended).": "CHEM 40B or 140B.",
        "upper-division standing and background in development psychology is recommended.": "upper-division standing.",
        "consent of instructor, MUS 171 recommended.": "consent of instructor.",
        "BILD 1, BILD 2 recommended.": "BILD 1.",
        "MUS 172; MUS 4, 8–10, or 120 recommended.": "MUS 172;",
    }
    for text, expected in cases.items():
        got = build_prereqs.without_recommendations(text)
        check("recommended: %r" % text[:40], got == expected, got)


def test_readings(parser):
    cases = [
        ("CSE 12", "CSE 8B or CSE 11; restricted to undergraduates.", "(CSE 11 | CSE 8B) & @restriction"),
        ("COMM 127", "COMM 10 and one from COMM 100A, 100B, 100C.", "(COMM 100A | COMM 100B | COMM 100C) & COMM 10"),
        ("MATH 104A", "MATH 100B or MATH 103B. Students who have not completed the listed prerequisite(s) may enroll "
                      "with consent of instructor.", "@consent | MATH 100B | MATH 103B"),
        ("SIO 121", "BILD 1, BILD 2, BILD 3, or consent of instructor.", "@consent | BILD 1 | BILD 2 | BILD 3"),
        ("MAE 175A", "senior standing; MAE 143B; and MAE 170, or consent of instructor.",
         "(@standing & MAE 143B & MAE 170) | @consent"),
        ("CSE 21", "CSE 20 or MATH 15A; students who have completed MATH 154 previously may not receive credit for "
                   "CSE 21; restricted to undergraduates.", "(CSE 20 | MATH 15A) & @restriction"),
        ("CHEM 43A", "CHEM 7L or 7LM and 40A, 40AH, or 41A.", "(CHEM 40A | CHEM 40AH | CHEM 41A) & (CHEM 7L | CHEM 7LM)"),
        ("DSC 40AR", "DSC 10/R and MATH 18.", "(DSC 10 | DSC 10R) & MATH 18"),
        ("ECE 190", "department stamp is required to enroll in ECE 190.", "@consent"),
        ("VIS 60", "none. Open to visual arts majors and minors.", "@restriction"),
        ("CHIN 165A", "any one of the following or department approval through placement interview: CHIN 100CM, "
                      "CHIN 100CN.", "@consent | CHIN 100CM | CHIN 100CN"),
        ("LIIT 1B", "LIIT 1A with a grade of C– or better, or equivalent and LIIT 1AX with a grade of D or better, or "
                    "equivalent.", "(@other | LIIT 1AX[D]) & (@other | LIIT 1A[C-])"),
        # Brackets group, and the subject carries into and out of them
        ("ASTR 122", "PHYS 2A/2AR-B-C-D or 4A-B-C-D-E.",
         "((PHYS 2A | PHYS 2AR) & PHYS 2B & PHYS 2C & PHYS 2D) | (PHYS 4A & PHYS 4B & PHYS 4C & PHYS 4D & PHYS 4E)"),
        ("DSC 97", "(MATH 20C or MATH 31BH), and (MATH 18 or MATH 31AH), and DSC 20.",
         "(MATH 18 | MATH 31AH) & (MATH 20C | MATH 31BH) & DSC 20"),
        ("X 1", "EDS (20S or 30 or 31) and EDS 117.", "(EDS 20S | EDS 30 | EDS 31) & EDS 117"),
        ("CHEM 43A", "CHEM 7L or 7LM and 40A, 40AH, or 41A.", "(CHEM 40A | CHEM 40AH | CHEM 41A) & (CHEM 7L | CHEM 7LM)"),
        ("POLI 161", "POLI/ECON 5(D) and POLI 30(D).", "(ECON 5 | ECON 5D | POLI 5 | POLI 5D) & (POLI 30 | POLI 30D)"),
        ("MUS 177", "MUS 172 (formerly MUS 161).", "MUS 172"),
        ("JAPN 140B", "previous course or consent of instructor.", "@consent | JAPN 140A"),
        ("MAE 105", "PHYS 2A and B, and MATH 20D.", "MATH 20D & PHYS 2A & PHYS 2B"),
        ("LISP 15", "LISP 1D/DX.", "LISP 1D | LISP 1DX"),
        ("EDS 130", "department approval required; EDS 139 must be taken as a corequisite.", "@consent & EDS 139*"),
        ("SIO 104", "undergraduate: BILD 3 or consent of instructor. Graduate: graduate-level standing.", "@consent | BILD 3"),
        ("PH 110", "PH 40. Restricted enrollment to sophomore, junior, and senior standing.", "@standing & PH 40"),
        ("EDS 102", "ED25 major and upper-division standing.", "@restriction & @standing"),
        ("CENG 101B", "admission to the major and a grade of C– or better in CENG 101A.", "@restriction & CENG 101A[C-]"),
        ("EDS 129A", "department approval required. Must have successfully completed EDS 135, 136, or 129A for 129B, "
                     "and 129B for 129C. EDS 129B and 129C are restricted for students applying to the program.",
         "@consent & @restriction"),
        ("EDS 129B", "Must have successfully completed EDS 135, 136, or 129A for 129B, and 129B for 129C.",
         "EDS 129A | EDS 135 | EDS 136"),
        ("LIFR 5B", "none for 5A; for 5B, two or more years of French in high school.", "@other"),
        ("LIFR 5A", "none for 5A; for 5B, two or more years of French in high school.", "-"),
        ("LISP 5D", "none for 5A; for 5B, two or more years of Spanish in high school.", "-"),
        # Chains of two-course pairs, and the or-groups they must not swallow
        ("LTWR 8B", "CAT 2 and 3 or CCE 1 and 2 or WARR 11A-B or WCWP 10A and WCWP 10B or SYN 1 and 2.",
         "(CAT 2 & CAT 3) | (CCE 1 & CCE 2) | (SYN 1 & SYN 2) | (WARR 11A & WARR 11B) | (WCWP 10A & WCWP 10B)"),
        ("COGS 150", "COGS 14A and COGS 14B or MATH 11 or PSYC 60.", "(COGS 14B | MATH 11 | PSYC 60) & COGS 14A"),
        ("MATH 20E", "MATH 18 or MATH 31AH and MATH 20C or MATH 31BH.", "(MATH 18 | MATH 31AH) & (MATH 20C | MATH 31BH)"),
        ("ECE 103", "ECE 65 and PHYS 2D or PHYS 4D and 4E.", "((PHYS 4D & PHYS 4E) | PHYS 2D) & ECE 65"),
        ("ANSC 191GS", "ANSC 121, ANSC 148, or ANTH 103, department approval required, and upper-division standing.",
         "(ANSC 121 | ANSC 148 | ANTH 103) & @consent & @standing"),
        ("PH 101", "PH 40 or FMPH 40 and PSYC 60, HDS 60, MATH 11, or COGS 14B, and upper-division standing.",
         "(COGS 14B | HDS 60 | MATH 11 | PSYC 60) & (FMPH 40 | PH 40) & @standing"),
        ("ETHN 100B", "ETHN 100A, ethnic studies major or minor, or consent of instructor.", "(@restriction & ETHN 100A) | @consent"),
        ("BENG 120", "CHEM 6A and 6B; majors only or consent of department.", "(@consent | @restriction) & CHEM 6A & CHEM 6B"),
        ("DSC 190", "department and instructor approval required to monitor enrollment. Restricted to students with "
                    "upper-division standing.", "@consent & @standing"),
        ("MATH 96", "AP Calculus AB score of 4 or more, or MATH 20A.", "@exam | MATH 20A"),
        ("BENG 187C", "BENG 187B; bioengineering, bioengineering: biotechnology, or bioengineering: bioinformatics "
                      "majors only or consent of instructor.", "(@restriction & BENG 187B) | @consent"),
        ("CLX 199", "students must meet with a faculty member for approval and to define course objectives.", "@consent"),
        ("CSE 12", "CSE 11 and CS majors only.", "@restriction & CSE 11"),
        ("MUIR 199", "upper-division status, approval by project advisor and by provost.", "@consent & @standing"),
        ("CENG 124A", "admission to chemical engineering major and grades of C– or better in CENG 113 and CENG 122, "
                      "or consent of instructor.", "(@restriction & CENG 113[C-] & CENG 122[C-]) | @consent"),
    ]
    for code, text, expected in cases:
        got = to_notation(build_prereqs.parse(parser, text, code)["requires"])
        check("reading %s" % code, got == expected, "%r -> %s" % (text[:60], got))


def test_grades_per_course():
    parser = Parser({"MATH", "PHYS", "ECE", "CHEM"})
    cases = {
        "CHEM 109A with a minimum grade of B+ or CHEM 109AH with a minimum grade of B.": "CHEM 109AH[B] | CHEM 109A[B+]",
        "MATH 3A; 4B with a grade of C and PHYS 1 with a grade of D": "MATH 3A & MATH 4B[C] & PHYS 1[D]",
        "ECE 10A; 10B with a grade of C or better and MATH 4A with a grade of B or better": "ECE 10A & ECE 10B[C] & MATH 4A[B]",
    }
    for text, expected in cases.items():
        result = parser.parse(text)
        check("grades: %r" % text[:50], to_notation(result["requires"]) == expected, to_notation(result["requires"]))
    result = parser.parse("MATH 3A extra with a grade of C and PHYS 1 with a grade of D")
    check("grades: leftover words listed once", result["unparsed"] == ["MATH 3A extra"], result["unparsed"])


def test_regex_speed():
    """Patterns that once took exponential time on long lists."""
    rule = [pattern for kind, pattern in build_prereqs.EXTRA_RULES if "majors?" in pattern][0]
    text = " or ".join("CS%02d" % i for i in range(60)) + " students"
    start = time.time()
    re.search(rule, text)
    check("major-code rule is fast on a long list", time.time() - start < 0.5, time.time() - start)
    start = time.time()
    build_prereqs.courses_for_this_course("1" * 60 + " and more", "5")
    check("'for' phrases are fast on a long run of digits", time.time() - start < 0.5, time.time() - start)


# ---- Programs (data/ucsd/programs, built by build_majors.py from data/ucsd/majors) ----

def program(stem):
    with open(os.path.join("data", "ucsd", "programs", stem + ".json"), encoding="utf-8") as f:
        return json.load(f)


def walk(node):
    yield node
    for item in node.get("items", []):
        yield from walk(item)


def program_nodes(stem, test=lambda n: True):
    return [n for s in program(stem)["sections"] for n in walk(s["requirement"]) if test(n)]


def codes_in(node):
    return {n["code"] for n in walk(node) if n.get("type") == "course"}


BIOLOGY_BS = ["ecology-behavior-and-evolution-bs", "general-biology-bs", "human-biology-bs", "microbiology-bs",
              "molecular-and-cell-biology-bs", "neurobiology-bs"]


def test_bisp_lab_or_elective():
    """A BISP 196/197/199 used for the lab can't be followed by another as an
    elective (BIOL-ug "Special Studies Courses"). The planner can't count
    that across two lists, so the sentence is shown on the electives."""
    for stem in BIOLOGY_BS:
        electives = program_nodes(stem, lambda n: n.get("label") == "Major electives")
        check("BISP lab sentence on %s electives" % stem,
              electives and all("cannot also use subsequent quarters of BISP 196, 197, or 199" in (n.get("notes") or "")
                                for n in electives), len(electives))


def test_philosophy_emphasis_five_courses():
    """Mind, Brain, and Cognitive Sciences: five emphasis courses (PHIL-ug
    "Optional Areas of Emphasis"), not three that assume both core picks are
    on the list; the total stays fifteen. (A shared list would be truer to the
    page, but Auto-fill then plans five courses too many.)"""
    stem = "philosophy-ba-mind-brain-and-cognitive-sciences"
    emphasis = [s["requirement"] for s in program(stem)["sections"] if s["name"].startswith("Area of Emphasis")][0]
    check("philosophy emphasis: five of the nine", emphasis.get("count") == 5 and len(emphasis["items"]) == 9, emphasis.get("count"))
    total = [s["requirement"] for s in program(stem)["sections"] if s["name"] == "Total course requirement"][0]
    core = [s["requirement"] for s in program(stem)["sections"] if s["name"].startswith("Core")][0]
    core_count = sum(1 if n["type"] == "course" else n.get("count", len(n.get("items", []))) for n in core["items"])
    check("philosophy: fifteen courses in all", core_count + emphasis["count"] + sum(n["count"] for n in total["items"]) == 15,
          (core_count, [n["count"] for n in total["items"]]))


def test_world_literature_language_shared():
    """World Literature and Culture: the secondary-language terminal course
    (LTFR 2C, ...) may also finish the lower-division language sequence."""
    stem = "world-literature-and-culture-ba"
    terminal = [s["requirement"] for s in program(stem)["sections"] if s["name"] == "Secondary Language and Literature"][0]
    lower = [s["requirement"] for s in program(stem)["sections"] if s["name"] == "Lower Division"][0]
    check("world literature: terminal course shared", terminal.get("may_share") is True)
    check("world literature: LTFR 2C in both lists", "LTFR 2C" in codes_in(terminal) and "LTFR 2C" in codes_in(lower))


def test_retired_code_soc_117():
    """Linguistics, Speech and Language Sciences: the page's SOC 117 is now
    SOCI 117 (same as EDS 117); the retired code alone matched nothing."""
    stem = "linguistics-ba-speech-and-language-sciences"
    codes = set().union(*[codes_in(s["requirement"]) for s in program(stem)["sections"]])
    check("SOC 117 replaced by SOCI 117 and EDS 117", "SOC 117" not in codes and {"SOCI 117", "EDS 117"} <= codes)


def test_physics_biophysics_electives():
    """Physics B.S. restricted electives: the Biophysics focus area's
    "BI** 100-185" is a course list, without BISP courses and BIEB 176."""
    electives = [s["requirement"] for s in program("physics-bs")["sections"] if s["name"] == "Restricted Electives"][0]
    codes = codes_in(electives)
    check("physics: BI** 100-185 counted", {"BIBC 100", "BICD 100", "BIEB 102", "BIMM 100", "BIPN 100"} <= codes)
    check("physics: not BISP, BIEB 176 or BIPN 194", not any(c.startswith("BISP") for c in codes)
          and "BIEB 176" not in codes and "BIPN 194" not in codes)
    check("physics: no BI** words left", not any(n.get("type") == "text" and "BI**" in n["text"] for n in walk(electives)))


def test_series_read_as_choices():
    """A series named in a list of single courses is a choice of its parts:
    ICAM "Choose one interdisciplinary course: ... MUS 174A-C", and
    Pharmacological Chemistry "Two quarters of physical chemistry (CHEM
    126A-B recommended; CHEM 130, 131, and 132 acceptable)"."""
    interdisciplinary = program_nodes("interdisciplinary-computing-and-the-arts-ba",
                                      lambda n: n.get("label") == "Interdisciplinary" and "MUS 174A" in codes_in(n))[0]
    check("ICAM: MUS 174A, B, C each one option", interdisciplinary["count"] == 1 and
          {"MUS 174A", "MUS 174B", "MUS 174C"} <= {i.get("code") for i in interdisciplinary["items"]})
    physical = program_nodes("pharmacological-chemistry-bs", lambda n: n.get("label") == "Physical chemistry")[0]
    shapes = sorted((i["type"], i.get("count"), tuple(sorted(codes_in(i)))) for i in physical["items"])
    check("pharmacological chemistry: 126A-B, or two of 130-132",
          shapes == [("all", None, ("CHEM 126A", "CHEM 126B")), ("choose", 2, ("CHEM 130", "CHEM 131", "CHEM 132"))], shapes)


def test_four_bieb_courses():
    """Ecology, Behavior, and Evolution: "Four upper-division BIEB courses (at
    least four units each)" is four courses, not 16 units that a two-unit
    BIEB 194 could help fill."""
    four = program_nodes("ecology-behavior-and-evolution-bs", lambda n: n.get("label") == "Four upper-division BIEB courses")[0]
    check("EBE: four BIEB courses", four["type"] == "choose" and four["count"] == 4, (four["type"], four.get("count")))
    check("EBE: no BIEB 194, 102 or 150 among them", not {"BIEB 194", "BIEB 102", "BIEB 150"} & codes_in(four)
          and "BIEB 121" in codes_in(four))


def test_at_most_four_194_seminars():
    """"Students may receive credit for up to four Advanced Topics in Modern
    Biology (194) courses" (BIOL-ug): a limit on each biology major's electives."""
    seminars = {"BIBC 194", "BICD 194", "BIEB 194", "BIMM 194", "BIPN 194", "BISP 194"}
    for stem in BIOLOGY_BS + ["biology-bs-bioinformatics"]:
        electives = program_nodes(stem, lambda n: n.get("label") == "Major electives")
        check("at most four 194 seminars in %s" % stem, electives and all(
            any(l.get("most") == 4 and set(l["codes"]) == seminars for l in n.get("limits", [])) and "up to four" in n["notes"]
            for n in electives))


def test_se_199_four_units_shown():
    """Structural Engineering: SE 199 is a technical elective only when taken
    for four units with a petition (SE-ug). The planner can't count that
    condition, so the technical electives show it."""
    for stem in ["structural-engineering-bs", "structural-engineering-bs-aerospace-structures",
                 "structural-engineering-bs-civil-structures", "structural-engineering-bs-geotechnical-engineering",
                 "structural-engineering-bs-structural-health-monitoring-non-destructive-evaluation"]:
        electives = program_nodes(stem, lambda n: n.get("label") == "Technical Electives (three courses)")
        check("SE 199 condition shown in %s" % stem, len(electives) == 1 and "SE 199" in codes_in(electives[0])
              and "total of four units" in electives[0].get("notes", ""))


def test_business_psychology_open_elective_units():
    """Business Psychology: "PSYC 100-111, 122-193, 195P (four units)" is a
    four-unit elective, so the one-unit PSYC 192 alone doesn't finish it."""
    for stem in ["business-psychology-bs", "business-psychology-bs-marketing", "business-psychology-bs-operations",
                 "business-psychology-bs-stem"]:
        elective = program_nodes(stem, lambda n: n.get("label") == "One Open Elective in Psychology")
        check("open psychology elective is four units in %s" % stem, len(elective) == 1 and elective[0]["type"] == "units"
              and elective[0]["units"] == 4 and "(four units)" in elective[0].get("notes", "")
              and {"PSYC 101", "PSYC 195P", "AIP 197"} <= codes_in(elective[0]))


def test_biology_labs_counted():
    """The biology majors' lab requirements are lists the planner counts
    (open, since the catalog keeps no list), not words that never need a
    course (branch review, points 1 and 5)."""
    for stem in BIOLOGY_BS:
        texts = program_nodes(stem, lambda n: n.get("type") == "text")
        check("labs counted in %s: no lab left as words" % stem, not texts, [t["text"][:40] for t in texts])
        six = program_nodes(stem, lambda n: n.get("label") == "Six-unit lab course")
        labs = program_nodes(stem, lambda n: n.get("type") == "choose" and
                             {"BIBC 103", "BIPN 145"} <= {i.get("code") for i in n["items"]})
        check("labs counted in %s: lab lists" % stem, labs and all(n.get("open") for n in labs + six))
        if stem != "ecology-behavior-and-evolution-bs":
            check("labs counted in %s: six-unit lab option" % stem,
                  len(six) == 1 and codes_in(six[0]) == {"BIPN 103", "BIPN 105"})
    two = program_nodes("general-biology-bs", lambda n: n.get("label") == "Two upper-division lab courses")
    check("general biology: two labs, at most one BISP", len(two) == 1 and two[0]["count"] == 2 and
          two[0]["limits"] == [{"most": 1, "codes": ["BISP 196", "BISP 197", "BISP 199"]}])
    bieb = program_nodes("ecology-behavior-and-evolution-bs", lambda n: n.get("label") == "BIEB lab or field course")
    check("ecology: BIEB lab counted", len(bieb) == 1 and "BIEB 121" in codes_in(bieb[0]) and
          all(c.startswith("BIEB") for c in codes_in(bieb[0])))


def test_one_special_studies_elective():
    """"One quarter of BISP 193, 196, 197, or 199 may count toward the
    upper-division elective requirement for any biology major"; BISP 198 is
    P/NP only, and only BISP 193, 195P, 196, 197 and 199 are excused from
    letter grades (BIOL-ug)."""
    cap = {"most": 1, "codes": ["BISP 193", "BISP 196", "BISP 197", "BISP 199"]}
    for stem in BIOLOGY_BS + ["biology-bs-bioinformatics"]:
        electives = program_nodes(stem, lambda n: n.get("label") == "Major electives")
        check("one special-studies elective in %s" % stem, electives and all(
            cap in n["limits"] and "BISP 198" not in codes_in(n) and "BISP 193" in codes_in(n) for n in electives))


def site_graph(stem):
    with open(os.path.join("site", "data", "ucsd", stem + ".json"), encoding="utf-8") as f:
        return json.load(f)


def test_bisp_lab_or_elective_counted():
    """The BISP lab-or-elective rule (BIOL-ug) is counted now: in the six
    majors whose lab takes BISP 196, 197 or 199, only one of them earns
    credit (data/ucsd/no_double_credit.json)."""
    for stem in BIOLOGY_BS:
        rules = site_graph(stem).get("one_credit", [])
        check("one BISP 196/197/199 in %s" % stem, {"codes": ["BISP 196", "BISP 197", "BISP 199"]} in rules)
    check("no BISP lab rule outside those majors",
          not any("BISP 196" in r["codes"] for r in site_graph("biology-bs-bioinformatics").get("one_credit", [])))


def test_shm_capstone_elective_counted():
    """SHM/NDE: "SE 165 as the capstone course and an additional technical
    elective" (SE-ug). The additional elective is a list the planner counts."""
    for stem in ["structural-engineering-bs-structural-health-monitoring-non-destructive-evaluation", "structural-engineering-bs"]:
        capstone = program_nodes(stem, lambda n: n.get("label") == "SHM/NDE Capstone")
        check("SHM/NDE capstone elective counted in %s" % stem, len(capstone) == 1 and
              not any(i["type"] == "text" for i in capstone[0]["items"]) and
              any(i.get("label") == "Additional technical elective" and "SE 181" in codes_in(i) and "SE 165" not in codes_in(i)
                  for i in capstone[0]["items"]))


def test_world_literature_twelve_upper_division():
    """World Literature and Culture: "Upper division (twelve courses)"; the
    remaining electives "can be from any literature subject"."""
    up = [s["requirement"] for s in program("world-literature-and-culture-ba")["sections"] if s["name"] == "Upper Division"][0]
    rest = [i for i in up["items"] if i.get("label") == "Remaining upper-division electives"]
    check("world literature: three remaining upper-division courses", len(rest) == 1 and rest[0]["count"] == 3
          and {"LTEN 107", "LTWL 100", "LTWR 100"} & codes_in(rest[0]) and not any(i["type"] == "text" for i in up["items"]))
    concentration = [i for i in up["items"] if i.get("label") == "Upper-Division Concentration"][0]
    breadth = [i for i in up["items"] if i.get("label") == "Comparative breadth"][0]
    check("world literature: 6 + 3 + 3 = 12", 6 + len(breadth["items"]) + rest[0]["count"] == 12)


def test_icam_vis_110_topics():
    """ICAM advanced interdisciplinary list: "VIS 110A-K. Advanced-Various
    Topics" are courses the planner counts (VIS 110J doesn't exist)."""
    advanced = program_nodes("interdisciplinary-computing-and-the-arts-ba",
                             lambda n: n.get("label") == "Interdisciplinary" and "VIS 108" in codes_in(n))
    check("ICAM: VIS 110A-K listed", len(advanced) == 1 and {"VIS 110" + l for l in "ABCDEFGHIK"} <= codes_in(advanced[0])
          and not any(i["type"] == "text" for i in advanced[0]["items"]))


def test_cogs_107c_or_psyc_108():
    """Linguistics, Speech and Language Sciences: "COGS 107C and PSYC 108 may
    not both be taken for credit toward the major" (LING-ug), across lists."""
    rules = site_graph("linguistics-ba-speech-and-language-sciences").get("one_credit", [])
    check("linguistics SLS: only one of COGS 107C, PSYC 108", {"codes": ["COGS 107C", "PSYC 108"]} in rules, rules)


def test_ecology_electives_by_lab():
    """Ecology, Behavior, and Evolution: "Major electives totaling at least
    ten to twelve units depending on the course options used" (48 units in
    all): ten with a six-unit lab, twelve with a four-unit lab."""
    option = program_nodes("ecology-behavior-and-evolution-bs", lambda n: n.get("label") == "Upper-division lab and major electives")
    got = sorted((o["label"], [i.get("units") for i in o["items"] if i["type"] == "units"]) for o in option[0]["items"]) if option else None
    check("ecology: electives 10 or 12 units by lab", got == [("A four-unit lab", [12]), ("One six-unit lab", [10])], got)


def test_se_notes_read_well():
    """The SE 199 sentence added to the technical electives starts a new
    sentence and isn't said twice (branch review, point 9)."""
    for stem in ["structural-engineering-bs", "structural-engineering-bs-aerospace-structures",
                 "structural-engineering-bs-civil-structures", "structural-engineering-bs-geotechnical-engineering",
                 "structural-engineering-bs-structural-health-monitoring-non-destructive-evaluation"]:
        notes = program_nodes(stem, lambda n: n.get("label") == "Technical Electives (three courses)")[0]["notes"]
        check("SE notes read well in %s" % stem, "TE SE 199" not in notes and notes.count("restrictive conditions") == 1, notes)


def test_biology_lab_notes_say_elective_slot():
    """The lab notes name the thing the site has, an "elective slot"."""
    for stem in ["ecology-behavior-and-evolution-bs", "general-biology-bs", "human-biology-bs", "microbiology-bs",
                 "molecular-and-cell-biology-bs", "neurobiology-bs"]:
        notes = [n.get("notes") or "" for n in program_nodes(stem)]
        check("lab notes say elective slot in %s" % stem, any("elective slot" in t for t in notes)
              and not any("elective place" in t or "keeps no list" in t for t in notes))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join("data", "ucsd", "raw_courses.json"), encoding="utf-8") as f:
        ucsd_parser = build_prereqs.make_parser(json.load(f)["courses"])
    test_name_lines()
    test_notes_split()
    test_recommendations()
    test_readings(ucsd_parser)
    test_grades_per_course()
    test_regex_speed()
    test_bisp_lab_or_elective()
    test_philosophy_emphasis_five_courses()
    test_world_literature_language_shared()
    test_retired_code_soc_117()
    test_physics_biophysics_electives()
    test_series_read_as_choices()
    test_four_bieb_courses()
    test_at_most_four_194_seminars()
    test_se_199_four_units_shown()
    test_business_psychology_open_elective_units()
    test_biology_labs_counted()
    test_one_special_studies_elective()
    test_bisp_lab_or_elective_counted()
    test_shm_capstone_elective_counted()
    test_world_literature_twelve_upper_division()
    test_icam_vis_110_topics()
    test_cogs_107c_or_psyc_108()
    test_ecology_electives_by_lab()
    test_se_notes_read_well()
    test_biology_lab_notes_say_elective_slot()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
