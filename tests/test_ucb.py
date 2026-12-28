"""
test_ucb.py: checks on UC Berkeley's program converter and its hand fixes.

    py tests/test_ucb.py

Each case is a real catalog rule (or a short made-up one) whose reading went
wrong once. Needs data/ucb/raw_courses.json and data/ucb/programs/ (from
build_majors.py).
"""

import json
import os
import sys

import importlib.util

sys.path.insert(0, "pipeline")
sys.path.insert(0, os.path.join("pipeline", "campuses", "ucb"))


def load(name, path):
    # (Under its own name: the converter loads pipeline/build_majors.py as "build_majors".)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ucb_majors = load("ucb_build_majors", os.path.join("pipeline", "campuses", "ucb", "build_majors.py"))
import check_translations           # noqa: E402

passed = failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, detail))


with open(os.path.join("data", "ucb", "raw_courses.json"), encoding="utf-8") as f:
    CATALOG = {c["code"]: c for c in json.load(f)["courses"]}


def program(stem):
    with open(os.path.join("data", "ucb", "programs", stem + ".json"), encoding="utf-8") as f:
        return json.load(f)


def nodes(node):
    yield node
    for item in node.get("items") or []:
        yield from nodes(item)


def labelled(stem, label, section=None):
    """The nodes of a program with that label (in that section, if given)."""
    return [n for s in program(stem)["sections"] if section is None or s["name"] == section
            for n in nodes(s["requirement"]) if n.get("label") == label]


def courses(node):
    return {n["code"]: n.get("status") for n in nodes(node) if n["type"] == "course"}


def test_retired_courses_kept():
    # A list of numbers keeps a retired course the page names, as long as most
    # are current: CHMENG C195A is no longer in the course list.
    got = ucb_majors.number_list("Chemical Engineering 143, 148, C195A", CATALOG)
    check("number list keeps a retired course", got == ["CHMENG 143", "CHMENG 148", "CHMENG C195A"], got)
    check("number list: still nothing when most numbers aren't courses",
          ucb_majors.number_list("Chemical Engineering 143, C191Y, C192Y", CATALOG) is None)
    made = ucb_majors.translated("Complete at least 1 of:\n- Chemical Engineering 143, 148, C195A", CATALOG)
    got = {i["code"]: i["status"] for i in made["items"]}
    check("a retired course in a list is an inactive option",
          got == {"CHMENG 143": "active", "CHMENG 148": "active", "CHMENG C195A": "inactive"}, got)
    # The same in the rebuilt program (ucb/chemical-engineering-bs/13 and 14).
    lists = labelled("chemical-engineering-bs", "Chemical Engineering Elective")
    check("Chemical Engineering's ChemE electives keep C195A, inactive",
          [courses(n).get("CHMENG C195A") for n in lists].count("inactive") >= 2, [courses(n).get("CHMENG C195A") for n in lists])


def test_retired_courses_in_hand_translations():
    # Every retired course a hand-translated rule's words name is in its node
    # (check_translations.py; KNOWN holds the codes left out on purpose).
    rows = [r for r in check_translations.missing() if not r["known"]]
    check("hand translations keep the retired courses their words name", rows == [],
          ["%s %s" % (r["program"], r["code"]) for r in rows[:10]])
    # Philosophy's electives (a hand fix): AFRICAM 124 is an option and one of
    # the non-PHILOS courses of which only one counts; PHILOS C167 isn't.
    node = labelled("philosophy-ba", "Electives", "Upper Division")[0]
    limit = node["limits"][0]["codes"]
    check("Philosophy: retired AFRICAM 124 is an inactive elective, inside the one-non-PHILOS limit",
          courses(node).get("AFRICAM 124") == "inactive" and "AFRICAM 124" in limit, courses(node).get("AFRICAM 124"))
    check("Philosophy: retired PHILOS C167 is an elective, outside the non-PHILOS limit",
          courses(node).get("PHILOS C167") == "inactive" and "PHILOS C167" not in limit)
    # MCB, Genetics track 1: INTEGBI 163 is in List A, so it is in List A's "at least one".
    node = labelled("molecular-and-cell-biology-ba", "Electives", "Emphasis (choose one)")
    node = [n for n in node if "INTEGBI 163" in courses(n)]
    # ... and retired PBHLTH 141 is in List B (ucb/molecular-and-cell-biology-ba/3, /5;
    # life-science-business-and-entrepreneurship-ba-bs/13, /16).
    for stem in ("molecular-and-cell-biology-ba", "life-science-business-and-entrepreneurship-ba-bs"):
        lists = [n for s in program(stem)["sections"] for n in nodes(s["requirement"]) if n.get("label") == "Electives"
                 and "PBHLTH 142" in courses(n) and "INTEGBI 163" in courses(n)]
        check("%s Genetics tracks: PBHLTH 141 is a List B option" % stem, len(lists) == 2 and all(
            courses(n).get("PBHLTH 141") == "inactive" and any("PBHLTH 141" in l["codes"] and "PBHLTH 142" in l["codes"] for l in n["limits"])
            for n in lists))
    check("MCB Genetics tracks: INTEGBI 163 is a List A option",
          len(node) == 2 and all(any("INTEGBI 163" in l["codes"] and "INTEGBI 162" in l["codes"] for l in n["limits"]) for n in node))


def test_exclusions_stay_out():
    # A code the words exclude is never made an option, retired or not.
    subjects = {c["subject"] for c in CATALOG.values()}
    words = check_translations.subject_words()
    text = ("Students have the option of using 3 units from the following:\n- EECS 16B\n"
            "- ELENG or COMPSCI 195, H196, 197 will not be accepted\n"
            "- Public Health: C102, 112. Not 141, PBHLTH 145\n"
            "Exclusions - technical electives cannot include:\n- INDENG 95, 171\n- MATH 153")
    got = check_translations.excluded_codes(text, subjects, words)
    check("exclusions: heading, line and sentence", {"INDENG 95", "INDENG 171", "MATH 153", "COMPSCI H196", "PBHLTH 145"} <= got
          and not {"EECS 16B", "PBHLTH C102", "PBHLTH 112"} & got, sorted(got))
    # Nuclear Engineering names retired ENGIN 170, INDENG 95, INTEGBI 88 and
    # MATH 153 only among its exclusions; its retired EECS 16B is an option.
    node = labelled("nuclear-engineering-bs", "Technical Electives")[0]
    have = courses(node)
    check("Nuclear Engineering: excluded retired courses aren't options",
          not {"ENGIN 170", "INDENG 95", "INTEGBI 88", "MATH 153"} & set(have) and have.get("EECS 16B") == "inactive",
          sorted({"ENGIN 170", "INDENG 95", "INTEGBI 88", "MATH 153"} & set(have)))
    node = labelled("electrical-engineering-and-computer-science-minor", "Electives")[0]
    check("EECS minor: COMPSCI H196 'will not be accepted', so it isn't an option", "COMPSCI H196" not in courses(node))
    made = ucb_majors.translated("Complete at least 1 of:\n- Chemical Engineering 143, 148, C195A\n- CHMENG C195A is excluded.", CATALOG)
    check("converter: an excluded retired course isn't an option", [i["code"] for i in made["items"]] == ["CHMENG 143", "CHMENG 148"],
          [i["code"] for i in made["items"]])
    # No hand-translated node holds a retired code that its own words exclude.
    hand = json.load(open(check_translations.TRANSLATED, encoding="utf-8"))
    wrong = []
    for stem, node in check_translations.translated_nodes(hand):
        excluded = check_translations.excluded_codes(node.get("notes") or "", subjects, words)
        wrong += ["%s %s" % (stem, c) for c in check_translations.codes_of(node) if c in excluded and c not in CATALOG]
    check("no translated list offers a retired course its words exclude", wrong == [], wrong[:10])


def test_excluded_courses():
    # "AGRS, GREEK, and LATIN H195 and 195B are excluded": H195 is the honors
    # course of two terms, H195A and H195B (ucb/ancient-greek-and-roman-studies-minor/1).
    made = ucb_majors.translated("Complete at least 20 units from the following:\n- Any AGRS 100-196 course\n"
                                 "AGRS, GREEK, and LATIN H195 and 195B are excluded.", CATALOG)
    got = [i["code"] for i in made["items"]]
    check("converter: an excluded number takes out both terms of its course", "AGRS H195A" not in got and "AGRS H195B" not in got
          and "AGRS 121" in got, got)
    have = courses(labelled("ancient-greek-and-roman-studies-minor", "Minor Coursework")[0])
    check("Classics minor: no H195A/H195B honors course counts",
          not {"AGRS H195A", "AGRS H195B", "GREEK H195A", "GREEK H195B", "LATIN H195A", "LATIN H195B"} & set(have), sorted(have)[:5])

    # "ENGIN ... 183 series ... excluded": the catalog's C183F is the series' F
    # (ucb/energy-engineering-bs/3, engineering-physics-bs/6, nuclear-engineering-bs/2,
    # materials-science-and-engineering-nuclear-engineering-bs/3).
    for stem, label in (("energy-engineering-bs", "Upper Division Engineering Electives"), ("engineering-physics-bs", "Engineering"),
                        ("nuclear-engineering-bs", "Technical Electives"),
                        ("materials-science-and-engineering-nuclear-engineering-bs", "Technical Electives")):
        have = courses(labelled(stem, label)[0])
        check("%s: no ENGIN 183-series course counts" % stem, not [c for c in have if c.startswith("ENGIN") and "183" in c]
              and "ENGIN 120" in have, [c for c in have if "183" in c])
    # Nuclear Engineering excludes "INDENG ... 171 (if taken Sp23 or later)" (ucb/nuclear-engineering-bs/1).
    have = courses(labelled("nuclear-engineering-bs", "Technical Electives")[0])
    check("Nuclear Engineering: INDENG 171 isn't a technical elective", "INDENG 171" not in have and "INDENG 160" in have)

    # "Any College of Engineering 100-193 course": the departments are the ones
    # the Nuclear Engineering page lists as engineering; CHMENG is not among them
    # (ucb/engineering-physics-bs/5).
    have = courses(labelled("engineering-physics-bs", "Engineering")[0])
    check("Engineering Physics: CHMENG courses aren't College of Engineering electives",
          not [c for c in have if c.startswith("CHMENG")] and "MECENG 104" in have)



def test_upper_division_only():
    # "Any BIOENG 100-level course" in Bioengineering's upper-division technical
    # topics: no lower-division BIOENG course (ucb/bioengineering-bs/3).
    have = courses(labelled("bioengineering-bs", "Technical Topics")[0])
    check("Bioengineering: lower-division BIOENG courses aren't upper-division technical topics",
          not [c for c in have if c.startswith("BIOENG ") and int("".join(filter(str.isdigit, c))) < 100] and "BIOENG 101" in have,
          [c for c in have if c.startswith("BIOENG")][:8])

    # History of Art: "upper division lecture or seminar" courses only, no
    # research, internship, group or independent study (ucb/history-of-art-ba/2, history-of-art-minor/2).
    for stem in ("history-of-art-ba", "history-of-art-minor"):
        node = [n for s in program(stem)["sections"] for n in nodes(s["requirement"]) if n["type"] in ("units", "choose")
                and "HISTART 141A" in courses(n)][0]
        have = courses(node)
        check("%s: no independent or group study in the upper division" % stem,
              not {"HISTART 198", "HISTART 199", "HISTART N199", "HISTART 194", "HISTART 189"} & set(have) and "HISTART 192A" in have)



def test_rule_notes_shown():
    # A rule's own notes, under its list, stay with a translated rule's words
    # (ucb/chemical-engineering-bs/16, electrical-engineering-and-computer-sciences-bs/2).
    node = labelled("chemical-engineering-bs", "Engineering Course")
    check("Chemical Engineering: the 4-unit lower-division cap is shown",
          any("A maximum of 4 units of lower division coursework total" in (n.get("notes") or "") for n in node))
    node = [n for s in program("electrical-engineering-and-computer-sciences-bs")["sections"] for n in nodes(s["requirement"])
            if n.get("catalog_rule_id") == "KitXFTJo"]
    check("EECS: 'may not use both EECS 151LA and 151LB' is shown",
          node and "may not use both EECS 151LA and 151LB" in node[0].get("notes", ""))

    # A hand fix that counts a rule written in words keeps the rule's notes
    # (ucb/italian-studies-ba/1: "- EAPITAL 132-118"); a translated rule keeps
    # its description when its words are elsewhere (the Life Science lists).
    node = labelled("italian-studies-ba", "Electives", "Upper Division")[0]
    check("Italian Studies: the EAPITAL line is shown", "EAPITAL 132-118" in node.get("notes", ""))
    node = [n for s in program("life-science-business-and-entrepreneurship-ba-bs")["sections"] for n in nodes(s["requirement"])
            if n.get("catalog_rule_id") == "l3Zc7D5c"]
    check("Life Science Genetics track 1: List A and List B are shown", node and "List B" in node[0].get("notes", "")
          and node[0]["notes"].count("Student must complete one course from each list") == 1)


def limits_of(stem, label):
    return [(l.get("most"), l.get("least"), set(l["codes"]), bool(l.get("units"))) for n in labelled(stem, label) for l in n.get("limits") or []]


def test_limits():
    # Limits the page writes inside one list.
    check("Chemical Engineering Energy & Environment: at most 4 units of lower-division engineering courses",
          (4, None, {"CHMENG 90", "CIVENG 11"}, True) in limits_of("chemical-engineering-bs", "Engineering Course"))
    node = [n for s in program("electrical-engineering-and-computer-sciences-bs")["sections"] for n in nodes(s["requirement"])
            if n.get("catalog_rule_id") == "KitXFTJo"][0]
    check("EECS: not both EECS 151LA and 151LB", any(l.get("most") == 1 and set(l["codes"]) == {"EECS 151LA", "EECS 151LB"}
                                                     for n in nodes(node) for l in n.get("limits") or []))
    # The design course: "151 and 151LA (must take both), 151 and 151LB (must take
    # both)" are two options; it is one of the 20 units, so it may count there too
    # (ucb/electrical-engineering-and-computer-sciences-bs/1).
    design = [n for n in nodes(node) if n.get("label") == "Design course"]
    pairs = [sorted(courses(i)) for i in design[0]["items"] if i["type"] == "all"] if design else []
    check("EECS design course: EECS 151 only with 151LA or 151LB", design and design[0].get("may_share")
          and pairs == [["EECS 151", "EECS 151LA"], ["EECS 151", "EECS 151LB"]]
          and not [i for i in design[0]["items"] if i["type"] == "course" and i["code"].startswith("EECS 151")], pairs)
    check("Civil Engineering: at most 3 units of CIVENG H194 in CEE Extensions",
          (3, None, {"CIVENG H194"}, True) in limits_of("civil-engineering-bs", "CEE Extensions"))
    got = limits_of("statistics-ba", "Approved Cluster Courses")
    check("Statistics cluster: one of COMPSCI 189 and INDENG 142; MATH 170 not with INDENG 160 or 162",
          all((1, None, codes, False) in got for codes in ({"COMPSCI 189", "INDENG 142"}, {"MATH 170", "INDENG 160"}, {"MATH 170", "INDENG 162"})))
    got = limits_of("ecosystem-management-and-forestry-bs-042e7u", "Choice B")
    check("Forestry Choice B: ESPM 102B with 102BL counts for Measurement and Assessment",
          any(least == 1 and {"ESPM 102B", "ESPM 102BL", "ESPM 157"} <= codes for _, least, codes, _ in got))
    # Gender and Women's Studies: every elective outside GWS, LGBT and QTP is in the at-most-one limit.
    node = [n for s in program("gender-and-women-s-studies-ba")["sections"] for n in nodes(s["requirement"]) if n.get("catalog_rule_id") == "yzYrcPD2"][0]
    outside = {c for c in courses(node) if c.split()[0] not in ("GWS", "LGBT", "QTP")}
    check("GWS: only one elective from outside the department, retired ones included",
          any(l.get("most") == 1 and outside <= set(l["codes"]) and "AFRICAM 163" in l["codes"] for l in node["limits"]))
    got = limits_of("molecular-and-cell-biology-ba", "Mathematics: Option 3")
    check("MCB math option 3: MATH N53, W53, N54, W54, N55 are List A", any(least == 1 and {"MATH N53", "MATH W54", "MATH N55"} <= codes for _, least, codes, _ in got))
    # Across lists: data/ucb/no_double_credit.json, with the page's words.
    with open(os.path.join("data", "ucb", "no_double_credit.json"), encoding="utf-8") as f:
        rules = json.load(f)["rules"]
    rules = [r for r in rules if r.get("programs") == [program("statistics-ba")["id"]]]     # (by the program's id; the others hold everywhere)
    check("no double credit: the Statistics page's two rules", len(rules) == 2)
    page = json.dumps(program("statistics-ba"))
    for rule in rules:
        have = {c["code"] for c in program("statistics-ba")["courses"]}
        check("no double credit: %s are courses of the program, and the quote is the page's" % ", ".join(rule["codes"]),
              set(rule["codes"]) <= have and rule["quote"] in page and rule["kind"] in ("one_of", "not_after", "partial"))

    # Transnational Italian Studies minor: five electives with 20 units
    # (ucb/transnational-italian-studies-minor/2).
    node = labelled("transnational-italian-studies-minor", "Electives", "Upper Division")[0]
    check("Transnational Italian Studies minor: 5 electives and at least 20 units", node.get("count") == 5 and node.get("min_units") == 20)


def test_sharing():
    # English: "If one of your English courses is being used to satisfy more than
    # one requirement, please make sure you have at least twelve courses for the
    # major" (ucb/english-ba/1, /2).
    for label in ("Pre-1800", "Literatures in English"):
        check("English %s may share a course" % label, labelled("english-ba", label)[0].get("may_share"))
    total = labelled("english-ba", "At least twelve courses for the major")
    every = {c["code"] for c in program("english-ba")["courses"]}
    check("English: twelve courses in all, seven upper division", total and total[0]["count"] == 12 and total[0].get("may_share")
          and set(courses(total[0])) == every and total[0]["limits"][0]["least"] == 7)
    # Engineering Physics: the 15 engineering and 14 physics units are totals of
    # upper-division coursework; the required upper-division courses are in them
    # (ucb/engineering-physics-bs/3, /4).
    for label, required in (("Engineering", {"MECENG 104", "MECENG 106", "ELENG 143", "MATSCI 111"}), ("Physics", {"PHYSICS 137A", "PHYSICS 137B", "PHYSICS 110A"})):
        node = labelled("engineering-physics-bs", label, "Upper Division Electives")[0]
        check("Engineering Physics %s units: shared, with the required courses" % label, node.get("may_share") and required <= set(courses(node)))


def test_pairs():
    # "EECS C191A and C191B" in a list of upper-division courses, with no "must
    # take both": each is an option (ucb/electrical-and-computer-engineering-bs/1).
    node = labelled("electrical-and-computer-engineering-bs", "Science Elective Option (One Course)")[0]
    check("ECE science elective: EECS C191A and C191B each alone",
          {"EECS C191A", "EECS C191B"} <= {i.get("code") for i in node["items"]})

    # Engineering Physics' CHEM pair: the catalog id of CHEM 3A, mapped in
    # old_course_ids.json (ucb/engineering-physics-bs/2).
    node = labelled("engineering-physics-bs", "Technical Electives", "Lower Division Electives")[0]
    check("Engineering Physics: CHEM 3A is in its technical electives", courses(node).get("CHEM 3A") == "active")

    # Engineering Physics: "May be satisfied with BIOLOGY 1A & 1AL or CHEM 3A &
    # 3AL plus one additional course": a pair is two of the three
    # (ucb/engineering-physics-bs/1).
    node = labelled("engineering-physics-bs", "Technical Electives", "Lower Division Electives")[0]
    options = {i.get("label"): i for i in node["items"]}
    bio = options.get("BIOLOGY 1A & 1AL plus one additional course")
    check("Engineering Physics: three courses, or a pair and one more",
          node["type"] == "choose" and node["count"] == 1 and options.get("Three courses", {}).get("count") == 3
          and bio and {"BIOLOGY 1A", "BIOLOGY 1AL"} <= {i.get("code") for i in bio["items"]}
          and courses(options.get("CHEM 3A & 3AL plus one additional course", {})).get("CHEM 3A") == "active", sorted(options))
    check("Engineering Physics: no unnamed course left", all(n.get("code") for n in nodes(node) if n["type"] == "course"))
    # Microbial Biology: the Core Electives' "PLANTBI 120 AND PLANTBI 120L" is one
    # item in every concentration list too (ucb/microbial-biology-bs/3).
    for label in ("Host-Pathogen Interactions", "Evolution/Computational Genomics", "Ecology & Environmental Microbiology", "Microbial Biotechnology"):
        node = labelled("microbial-biology-bs", label)[0]
        pairs = [i for i in node["items"] if i["type"] == "all" and set(courses(i)) == {"PLANTBI 120", "PLANTBI 120L"}]
        alone = [i for i in node["items"] if i["type"] == "course" and i["code"] in ("PLANTBI 120", "PLANTBI 120L")]
        check("Microbial Biology %s: PLANTBI 120 with 120L is one course" % label, len(pairs) == 1 and not alone)


def test_current_courses_added():
    # Current courses the page's words name, missing from the counted list.
    for stem, label, wanted in (
            ("american-studies-ba", "Core", {"AMERSTD C20"}),
            ("celtic-studies-ba", "Electives", {"CELTIC 102A", "CELTIC 126", "CELTIC 145A"}),
            ("comparative-literature-minor", "Introduction to Comparative Literature", {"COMLIT 100B"}),
            ("disability-studies-minor", "Electives", {"CYPLAN 120", "ENGLISH 100", "ENGLISH 175"}),
            ("ecosystem-management-and-forestry-bs-042e7u", "Choice B", {"EPS 117", "CIVENG C103N"}),
            ("ecosystem-management-and-forestry-bs-042e8u", "Choice B",
             {"EPS 117", "CIVENG C103N", "ENVECON C175", "ENVECON 153", "ESPM 160AC"}),
            ("energy-engineering-bs", "Upper Division Engineering Electives", {"DESINV 190E"}),
            ("energy-engineering-minor", "Electives", {"STAT 134"}),
            ("food-systems-minor", "Electives (two courses, 6 units)", {"ESPM 121", "ESPM 177A", "PBHLTH 118"}),
            ("society-and-environment-bs", "Thematic Area courses (7 in all, at least 12 units of them ESPM)", {"HISTART 105", "SOCIOL 139"})):
        found = labelled(stem, label)
        check("%s %s has %s" % (stem, label, ", ".join(sorted(wanted))), found and wanted <= set(courses(found[0])))
    check("Energy Engineering minor: not both INDENG 172 and STAT 134",
          {"most": 1, "codes": ["INDENG 172", "STAT 134"]} in labelled("energy-engineering-minor", "Electives")[0].get("limits", []))
    # ELENG 194 goes in "Technical Electives", not in "Technical Electives: Design".
    rules = {n.get("catalog_rule_id"): n for s in program("electrical-and-computer-engineering-bs")["sections"] for n in nodes(s["requirement"])}
    check("ECE: ELENG 194 is a technical elective, not a design course",
          "ELENG 194" in courses(rules["RxZFGdWt"]) and "ELENG 194" not in courses(rules["Pss6cx3h"]))


def test_listed_once_keeps_the_rest():
    # POLSCI 138E, typed twice in the catalog's list, is shown once, and the
    # list keeps its other courses.
    codes = [i.get("code") for i in labelled("political-economy-minor", "Globalization")[0]["items"]]
    check("Political Economy minor: Globalization keeps SOCIOL 127, POLSCI 138E once",
          "SOCIOL 127" in codes and codes.count("POLSCI 138E") == 1, codes)


def test_words_for_students():
    for stem in ("aerospace-engineering-and-business-administration-bs", "bioengineering-and-business-administration-bs",
                 "civil-engineering-and-business-administration-bs",
                 "electrical-engineering-and-computer-sciences-and-business-administration-bs",
                 "industrial-engineering-and-operations-research-and-business-bs",
                 "materials-science-and-engineering-and-business-administration-bs",
                 "mechanical-engineering-and-business-administration-bs"):
        words = " ".join(n.get("notes") or "" for s in program(stem)["sections"] for n in nodes(s["requirement"]))
        check("%s: UGBA 196 001 and 002 listed once" % stem,
              words.count("UGBA 196 001") == 1 and words.count("UGBA 196 002") == 1, words)
    for stem, gone, once in (
            ("buddhist-studies-minor", "Both are required", None),
            ("life-science-business-and-entrepreneurship-ba-bs", "not in the rule", None),
            ("molecular-and-cell-biology-ba", "not in the rule", None),
            ("environmental-engineering-science-bs", "not in the rule", None),
            ("city-and-regional-planning-minor", "not in the rule", None),
            ("music-minor", "the ensembles included. A maximum", "transfer"),
            ("dutch-studies-ba", None, "Please see an advisor for course approval"),
            ("south-and-southeast-asian-studies-ba", None, "A maximum of 2 courses is allowed outside")):
        words = " ".join(n.get(k) or "" for s in program(stem)["sections"] for n in nodes(s["requirement"])
                         for k in ("notes", "text"))
        if gone:
            check("%s: no %r" % (stem, gone), gone not in words)
        if once:
            check("%s: %r said once" % (stem, once), words.count(once) == 1, words.count(once))
    for n in [n for s in program("life-science-business-and-entrepreneurship-ba-bs")["sections"] for n in nodes(s["requirement"])]:
        for part in (n.get("notes") or "").split("List B")[1:]:
            lines = [l for l in part.split("\n")[1:] if l.startswith("- ")]
            check("Life Science Business: List B names each course once", len(lines) == len(set(lines)))


def main():
    test_words_for_students()
    test_listed_once_keeps_the_rest()
    test_retired_courses_kept()
    test_retired_courses_in_hand_translations()
    test_exclusions_stay_out()
    test_excluded_courses()
    test_upper_division_only()
    test_rule_notes_shown()
    test_limits()
    test_pairs()
    test_sharing()
    test_current_courses_added()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
