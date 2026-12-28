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
    # (Two of the four electives must be Spanish 160 topics; more may be.)
    ("spanish-and-linguistics-ba", "Other upper-division Spanish electives", None, ["SPAN 160"]),
    # Independent study and research courses the catalog lets count (up to a limit).
    ("ancient-near-east-and-egyptology-ba", "Required Elective Courses", "The Major", ["AN N EA 197", "AN N EA 199"]),
    ("arabic-ba", "Electives", "The Major", ["ARABIC 197", "ARABIC 199"]),
    ("arabic-ba", "Arabic or Islamic Studies", "The Major", ["ARABIC 197", "ARABIC 199"]),
    ("iranian-studies-ba", "Electives", "The Major", ["IRANIAN 197", "IRANIAN 199"]),
    ("jewish-studies-ba", "Electives", "The Major", ["JEWISH 197", "JEWISH 199"]),
    ("biology-bs", "Systems", "The Major", ["EE BIOL 198A", "EE BIOL 198D", "EE BIOL 199"]),
    ("biology-bs", "Evolution and Genetics", "The Major", ["EE BIOL 198A", "EE BIOL 199"]),
    ("european-languages-and-transcultural-studies-ba", "Electives", "The Major", ["ELTS 195"]),
    ("european-languages-and-transcultural-studies-with-german-ba", "Additional Electives", "The Major", ["ELTS 195"]),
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


# Rules the site can't count, shown to students in a group's notes: program,
# group, the section it is in (or None), words the note must have.
NOTES = [
    ("ethnomusicology-ba", "Performance Ensembles", "The Major", "outside the Ethnomusicology Department"),
    ("ethnomusicology-ba", "Ensembles: World Music Performance Organizations, Private Instruction in Music, and World Music Specializations",
     "Preparation for the Major", "outside the Ethnomusicology Department"),
    ("linguistics-ba", "Upper-Division Electives", "The Major", "from another department"),
    ("theater-ba", "Additional Electives", "The Major", "Film, Television, and Digital Media"),
    # The words of a group the converter used to drop: the outer group of a
    # course taken twice, and a "complete the following" line with a rule after it.
    ("ethnomusicology-ba", "Performance/Composition Capstone", "The Major", "public performance that is 25 to 45 minutes"),
    ("ethnomusicology-ba", "Scholarly Research Capstone", "The Major", "30 to 40 pages"),
    ("ethnomusicology-ba", "Independent Capstone", "The Major", "5 to 10 pages of writing"),
    ("music-education-ba", "Capstone Project", "The Major", "electronic portfolio"),
    ("aerospace-engineering-bs", "Departmental Breadth Courses", "The Major", "replacement upper-division course"),
    ("mechanical-engineering-bs", "Departmental Breadth Courses", "The Major", "replacement upper-division course"),
    ("european-languages-and-transcultural-studies-ba", "Language (Beginner Level)", "Preparation for the Major", "Danish, Dutch, Finnish"),
    ("african-and-middle-eastern-studies-ba", "Capstone", "The Major", "travel-abroad program"),
    # A list of examples.
    ("asian-humanities-ba", "Asian 30, Civilization, Introduction to Religions, or Culture", "Preparation for the Major", "are examples"),
    # Limits the plan can't count (across lists, by department, unnamed courses).
    ("computer-science-and-engineering-bs", "Computer Science Elective", "The Major", "Computer Science 170A and Electrical and Computer Engineering 133A"),
    ("computer-science-and-engineering-bs", "Electrical and Computer Engineering Elective", "The Major", "Computer Science 170A and Electrical and Computer Engineering 133A"),
    ("molecular-cell-and-developmental-biology-bs", "Electives", "The Major", "138, C141, and 143"),
    ("molecular-cell-and-developmental-biology-bs", "Electives", "The Major", "4 units of approved seminar"),
    ("biology-bs", "The Major", "The Major", "only one of each pair counts toward the major"),
    ("african-american-studies-ba", "The Major", "The Major", "No more than 8 graded units of African American Studies 195"),
    ("asian-american-studies-ba", "The Major", "The Major", "No more than 12 graded units of courses numbered 195, 197, 198, and 199"),
    ("molecular-cell-and-developmental-biology-bs", "The Major", "The Major", "A maximum of 12 units of upper-division independent research courses"),
    ("african-and-middle-eastern-studies-ba", "Area Studies", "The Major", "2-unit courses must either be taken twice"),
    ("asian-studies-ba", "Area Studies", "The Major", "2-unit courses must either be taken twice"),
    ("latin-american-studies-ba", "Area Studies", "The Major", "2-unit courses must either be taken twice"),
    ("neuroscience-bs", "The Major", "The Major", "No more than eight courses may be from any one department"),
    ("public-affairs-ba", "Upper-Division Electives", "The Major", "one honors contract course"),
    ("spanish-ba", "Upper-Division Electives", "The Major", "up to three 4-unit Spanish 197 or 199"),
    ("spanish-and-portuguese-ba", "Upper-Division Elective Courses", "The Major", "up to three 4-unit Portuguese 197"),
    # Courses that count only on some topics.
    ("american-literature-and-culture-ba", "American Literature English Courses", "The Major", "only when they treat American topics"),
    ("american-literature-and-culture-ba", "Seminar", "The Major", "M191D and M191E count only when they treat American topics"),
]

# Limits inside a list: program, group, section, the limit (most N, units or
# courses), some of its courses.
LIMITS = [
    ("theater-ba", "Additional Electives", "The Major", {"most": 8, "units": True}, ["FILM TV 101A", "FILM TV 199"]),
    ("applied-linguistics-ba", "Upper-Division Linguistics Electives", "The Major", {"most": 1}, ["LING 197", "LING 198A", "LING 199"]),
    ("spanish-ba", "Upper-Division Electives", "The Major", {"most": 3}, ["SPAN 197", "SPAN 199"]),
    ("spanish-and-portuguese-ba", "Upper-Division Elective Courses", "The Major", {"most": 3}, ["PORTGSE 197", "SPAN 199"]),
    # "Not open for credit to students with credit for ..."
    ("biology-bs", "Evolution and Genetics", "The Major", {"most": 1}, ["EE BIOL 120", "EE BIOL 185"]),
    ("biology-bs", "Information Flow", "The Major", {"most": 1}, ["PHYSCI 166", "EE BIOL 170"]),
    ("biology-bs", "Systems", "The Major", {"most": 1}, ["PHYSCI 166", "EE BIOL 170"]),
    ("ancient-near-east-and-egyptology-ba", "Required Elective Courses", "The Major", {"most": 8, "units": True}, ["AN N EA 197", "AN N EA 199"]),
    ("arabic-ba", "Electives", "The Major", {"most": 2}, ["ARABIC 197", "ARABIC 199"]),
    ("iranian-studies-ba", "Electives", "The Major", {"most": 2}, ["IRANIAN 197", "IRANIAN 199"]),
    ("jewish-studies-ba", "Electives", "The Major", {"most": 2}, ["JEWISH 197", "JEWISH 199"]),
    ("biology-bs", "Systems", "The Major", {"most": 8, "units": True}, ["EE BIOL 198A", "EE BIOL 198D"]),
    ("biology-bs", "Systems", "The Major", {"most": 4, "units": True}, ["EE BIOL 199"]),
    ("european-languages-and-transcultural-studies-with-italian-ba", "Additional Electives", "The Major", {"most": 4, "units": True}, ["ELTS 195"]),
    # Unit caps for the whole major, on each list that has those courses.
    ("african-american-studies-ba", "Areas of Concentration", "The Major", {"most": 8, "units": True}, ["AF AMER 195"]),
    ("african-american-studies-ba", "Additional Upper-Division Electives", "The Major", {"most": 8, "units": True}, ["AF AMER 198A", "AF AMER 199"]),
    ("asian-american-studies-ba", "Elective Courses", "The Major", {"most": 4, "units": True}, ["ASIA AM 192", "ASIA AM 196"]),
    ("asian-american-studies-ba", "Elective Courses", "The Major", {"most": 12, "units": True}, ["ASIA AM 195", "ASIA AM 199"]),
    ("asian-american-studies-ba", "Additional Upper-Division Courses", "The Major", {"most": 12, "units": True}, ["ASIA AM 199"]),
    ("ecology-behavior-and-evolution-bs", "Coursework", "The Major", {"most": 8, "units": True}, ["EE BIOL 198A", "EE BIOL 198D"]),
    ("ecology-behavior-and-evolution-bs", "Coursework", "The Major", {"most": 4, "units": True}, ["EE BIOL 199"]),
    ("molecular-cell-and-developmental-biology-bs", "Molecular, Cell, and Developmental Biology Upper-Division", "The Major", {"most": 12, "units": True}, ["MCD BIO 196A"]),
    # (The limit the list had already stays beside the new one.)
    ("spanish-and-portuguese-ba", "Upper-Division Elective Courses", "The Major", {"least": 2}, ["SPAN 100A"]),
]


# Lists the department keeps (examples, or courses it approves): program, group, section.
OPEN = [
    ("asian-humanities-ba", "Asian 30, Civilization, Introduction to Religions, or Culture", "Preparation for the Major"),
]


def test_notes_and_limits():
    for program, label, section in OPEN:
        check("%s: %r is an open list" % (program, label), group(program, label, section_name=section).get("open") is True)
    english = [n.get("text", "") for section in read("english-ba") for n in nodes(section["requirement"]) if n["type"] == "text"]
    check("english-ba: the IGETC way to the language requirement is shown", any("IGETC" in t for t in english))
    for program, label, section, words in NOTES:
        node = group(program, label, section_name=section)
        check("%s: %r shows %r" % (program, label, words), words in node.get("notes", ""), node.get("notes"))
    for program, label, section, limit, some in LIMITS:
        node = group(program, label, section_name=section)
        found = [l for l in node.get("limits", []) if all(l.get(k) == v for k, v in limit.items()) and set(some) <= set(l["codes"])]
        check("%s: %r has the limit %s on %s" % (program, label, limit, ", ".join(some)), found, node.get("limits"))
        for l in node.get("limits", []):
            check("%s: %r: a limit names courses of its list" % (program, label), set(l["codes"]) <= codes(node), sorted(set(l["codes"]) - codes(node))[:5])


def test_one_of_groups():
    """A rule over groups, of which the student completes one, is a choice
    between the groups, not one list of all their courses."""
    node = group("computer-engineering-bs", "Capstone Design")
    ways = [(w["type"], w.get("units"), sorted(codes(w))) for w in node.get("items", [])]
    check("computer-engineering-bs: Capstone Design is 8 units of Systems Design or of Robotic Systems",
          node.get("type") == "choose" and node.get("count") == 1 and
          ways == [("units", 8, ["EC ENGR 180DA", "EC ENGR 180DW"]), ("units", 8, ["EC ENGR 183DA", "EC ENGR 183DB"])], ways)
    node = group("linguistics-and-anthropology-ba", "Upper-Division Electives")
    sociology = [i for i in node.get("items", []) if "SOCIOL CM124A" in codes(i)]
    check("linguistics-and-anthropology-ba: 'Sociology CM124A or CM125' is one of the three electives",
          len(sociology) == 1 and sociology[0]["type"] == "choose" and sociology[0]["count"] == 1 and
          codes(sociology[0]) == {"SOCIOL CM124A", "COMM M144A", "SOCIOL CM125", "COMM M125"}, sociology)


def test_equivalent_credit():
    """Cognitive Science: M117A-C stand for PSYCH 115, and M117B and M117C are two
    of the five electives, so Auto-fill plans PSYCH 115 (one course, not a series
    with its own prerequisites) and a student with the series takes three more."""
    slot = group("cognitive-science-bs", "Psychology 115")
    options = slot.get("items", [])
    check("cognitive-science-bs: PSYCH 115 or the whole M117 series, which also counts as electives",
          slot.get("count") == 1 and slot.get("may_share") and len(options) == 2
          and options[0].get("code") == "PSYCH 115"
          and codes(options[1]) == {"PSYCH M117A", "PSYCH M117B", "PSYCH M117C"} and options[1]["type"] == "all"
          and "equivalent credit for course 115 and two upper-division" in slot.get("notes", ""), slot)
    electives = group("cognitive-science-bs", "Upper-Division Electives")
    check("cognitive-science-bs: five electives (20 units), M117B and M117C among them",
          electives.get("count") == 5 and electives.get("min_units") == 20
          and {"PSYCH M117B", "PSYCH M117C"} <= codes(electives) and "PSYCH M117A" not in codes(electives)
          and "all of M117A, M117B and M117C" in electives.get("notes", ""), (electives.get("count"), electives.get("min_units")))
    check("cognitive-science-bs: no separate list of two more electives",
          not any(n.get("label") == "Two more upper-division electives" for section in read("cognitive-science-bs") for n in nodes(section["requirement"])))


# Courses the catalog's words rule out of a program, in no list (honors sections aside).
RULED_OUT = {
    "data-theory-bs": ["STATS 189", "STATS 189HC"],
    "electrical-engineering-bs": ["EC ENGR 100", "EC ENGR CM182"],
    "physiological-science-bs": ["PHYSCI 189HC", "PHYSCI 191H", "PHYSCI 192", "PHYSCI 193", "PHYSCI 195", "PHYSCI 196"],
}


def test_ruled_out():
    for program, courses in RULED_OUT.items():
        listed = set()
        for section in read(program):
            if not section.get("optional"):
                listed |= codes(section["requirement"])
                listed |= {c for n in nodes(section["requirement"]) for l in n.get("limits", []) for c in l["codes"]}
        check("%s: courses the catalog rules out are in no list or limit" % program, not listed & set(courses), sorted(listed & set(courses)))


# A list made of the courses of other lists of the program, and only those:
# program, the list, the lists it takes from.
FROM_LISTS = [
    ("asian-american-studies-ba", "Additional Upper-Division Courses",
     ["Asian American and Pacific Islander Communities and Social Movements", "Global and Transnational Perspectives",
      "Comparative and Intersectional Ethnic Studies", "Methodology, Creative Production, and Community Engagement"]),
    ("data-theory-bs", "Additional Electives", ["Mathematics Elective", "Statistics Elective"]),
]


def test_from_lists():
    for program, label, sources in FROM_LISTS:
        node = group(program, label, section_name="The Major")
        wanted = set().union(*[codes(group(program, source, section_name="The Major")) for source in sources])
        check("%s: %r has the courses of %s and no others" % (program, label, ", ".join(sources)),
              wanted and codes(node) == wanted and not node.get("open"), sorted(codes(node) ^ wanted)[:8])


def test_unit_totals():
    node = group("philosophy-ba", "Electives", section_name="The Major")
    check("philosophy-ba: the three electives bring 12 of the 52 units", node.get("min_units") == 12, node.get("min_units"))
    node = group("portuguese-and-brazilian-studies-ba", "At least 45 units in all", section_name="The Major")
    lists = codes(group("portuguese-and-brazilian-studies-ba", "Linguistics and Literature Core Courses")) | \
        codes(group("portuguese-and-brazilian-studies-ba", "Upper-Division Elective Courses"))
    check("portuguese-and-brazilian-studies-ba: 45 units in all over the core and the electives, shared with them",
          node.get("type") == "units" and node.get("units") == 45 and node.get("may_share") and lists and codes(node) == lists,
          (node.get("type"), node.get("units"), sorted(codes(node) ^ lists)[:5]))


# Courses that "must be taken together to satisfy" one place: program, list,
# the pairs (each one option of the list, and neither course alone).
TOGETHER = [
    ("biology-bs", "Information Flow", [["MIMG 100L", "MIMG 101"]]),
    ("biology-bs", "Structure Function", [["MIMG 100L", "MIMG 101"]]),
    ("biology-bs", "Systems", [["MIMG 100L", "MIMG 101"]]),
    ("disability-studies-ba", "Category 1: Health Humanities and Bioethics", [["DIS STD M172", "DIS STD M172XP"], ["NURSING M172", "NURSING M172XP"]]),
    ("disability-studies-ba", "Category 2: Access and Social Change", [["DIS STD M172", "DIS STD M172XP"], ["NURSING M172", "NURSING M172XP"]]),
]


def test_together():
    for program, label, pairs in TOGETHER:
        node = group(program, label, section_name="The Major")
        # (The list may be inside a group of the same name.)
        while len(node.get("items", [])) == 1 and node["items"][0].get("label") == label:
            node = node["items"][0]
        for pair in pairs:
            options = [i for i in node.get("items", []) if i["type"] == "all" and sorted(codes(i)) == sorted(pair)]
            alone = [i for i in node.get("items", []) if i["type"] == "course" and i["code"] in pair]
            check("%s: %r takes %s together, as one option" % (program, label, " and ".join(pair)),
                  len(options) == 1 and not alone, (len(options), [i["code"] for i in alone]))


def test_substitutes_in_a_choice():
    # "Select three courses from: EPS SCI 1, 51, 61, M71", with substitutes for 1
    # and M71: a substitute takes its course's place, it isn't a fourth and fifth
    # course of the three.
    node = group("engineering-geology-bs", "Earth, Planetary, and Space Sciences", section_name="Preparation for the Major")
    options = [sorted(codes(i)) for i in node["items"]]
    check("engineering-geology-bs: three of EPS SCI 1 (or a substitute), 51, 61, M71 (or C&EE M20)",
          node.get("count") == 3 and len(options) == 4 and ["C&EE M20", "EPS SCI M71"] in options
          and any("EPS SCI 1" in o and "CLUSTER 70A" in o and "EPS SCI 17" in o for o in options)
          and not any(i.get("optional") for i in node["items"]), options)
    node = group("earth-and-environmental-science-ba", "EPS SCI M71 or C&EE M20")
    check("earth-and-environmental-science-ba: C&EE M20 is a substitute for EPS SCI M71",
          node.get("type") == "choose" and sorted(codes(node)) == ["C&EE M20", "EPS SCI M71"], node.get("type"))


def test_older_open_points():
    # Latin American Studies: two language sequences, counted by their last course.
    node = group("latin-american-studies-ba", "Foreign Language", section_name="Preparation for the Major")
    check("latin-american-studies-ba: two language sequences are counted, open to other languages",
          node.get("type") == "choose" and node.get("count") == 2 and node.get("open")
          and {"PORTGSE 3", "SPAN 5"} <= codes(node)
          and {"most": 1, "codes": ["SPAN 5", "SPAN 7A"]} in node.get("limits", []), node.get("type"))
    prep = [s for s in read("latin-american-studies-ba") if s["name"] == "Preparation for the Major"][0]
    check("latin-american-studies-ba: the language words are shown once",
          sum("foreign language sequences" in json.dumps(i) for i in prep["requirement"]["items"]) == 1)
    # Environmental Science, Conservation Biology minor: the field and marine quarters' courses.
    node = group("environmental-science-bs", "Additional Courses", "Conservation Biology Minor", section_name="The Major")
    check("environmental-science-bs: Conservation Biology takes the Field and Marine Biology Quarter courses",
          {"EE BIOL 124A", "EE BIOL 151B", "EE BIOL 123A", "EE BIOL 148"} <= codes(node), sorted(codes(node))[:3])
    apart = group("environmental-science-bs", "At least 20 units of the minor that do not count toward the major", "Conservation Biology Minor", section_name="The Major")
    check("environmental-science-bs: the minor's 20 units apart take them too", {"EE BIOL 124A", "EE BIOL 148"} <= codes(apart))

    # Dance: at most 10 of the 40 units from Group 2, so all 40 may be Group 1.
    node = group("dance-ba", "Group 2", section_name="The Major")
    check("dance-ba: the last 10 units may be Group 1 courses too",
          node.get("units") == 10 and codes(group("dance-ba", "Group 1", section_name="The Major")) <= codes(node))
    # Geophysics: the grouped courses are only suggestions.
    node = group("geophysics-bs", "Area Requirement", section_name="The Major")
    have = codes(node)
    check("geophysics-bs: any 100-level EPS SCI course but M187, 189-199 and the core",
          node.get("count") == 3 and {"EPS SCI 101", "EPS SCI 119", "EPS SCI 188", "PHYSICS M122"} <= have
          and not have & {"EPS SCI M187", "EPS SCI 199", "EPS SCI 136A", "EPS SCI M171"} and len(node["items"]) == len(have),
          sorted(have & {"EPS SCI M187", "EPS SCI 199", "EPS SCI 136A", "EPS SCI M171"}))


# "Each course must be at least 4 units": each_units on the lists the rule covers
# that have a smaller (or variable-unit) course: program, list, section, inside.
EACH_UNITS = [
    ("applied-mathematics-bs", "Electives", "The Major", None),
    ("asian-american-studies-ba", "Elective Courses", "The Major", None),
    ("digital-humanities-ba", "Upper-Division Elective Courses", "The Major", None),
    ("ecology-behavior-and-evolution-bs", "Coursework", "The Major", None),
    ("ecology-behavior-and-evolution-bs", "Microbiology", "The Major", None),
    ("marine-biology-bs", "Mentored research", "The Major", None),
    ("education-and-social-transformation-ba", "Community Engagement Course", "The Major", None),
    ("english-ba", "(3) Elective Courses", "The Major", None),
    ("environmental-science-bs", "Additional Courses", "The Major", "Atmospheric and Oceanic Sciences Minor"),
    ("american-literature-and-culture-ba", "American Culture Courses from Other Departments", "The Major", None),
    ("african-american-studies-ba", "Additional Upper-Division Electives", "The Major", None),
    # (Two 2-unit courses count as one only by department exception.)
    ("jewish-studies-ba", "Hebrew", "The Major", None),
    ("middle-eastern-studies-ba", "Required Elective Courses", "The Major", None),
    ("ancient-near-east-and-egyptology-ba", "Required Elective Courses", "The Major", None),
]


def test_each_units():
    for program, label, section, inside in EACH_UNITS:
        node = group(program, label, inside, section_name=section)
        check("%s: each course of %r is at least 4 units" % (program, label), node.get("each_units") == 4, node.get("each_units"))
    # (Only where the rule reaches: the applied electives, not the computing lists.)
    check("applied-mathematics-bs: the computing electives have no unit minimum",
          "each_units" not in group("applied-mathematics-bs", "Program in Computing Electives"))
    # (A variable-unit course stays in the list: it counts with enough units.)
    check("english-ba: ENGL 199 stays an elective", "ENGL 199" in codes(group("english-ba", "(3) Elective Courses")))
    check("english-ba: the 5-unit maximum is shown", "4 or 5 units" in group("english-ba", "(3) Elective Courses").get("notes", ""))


def test_note_sentences():
    """Notes made of two parts read as sentences, not run together."""
    cse = "computer-science-and-engineering-bs"
    for label, start in [("Electrical and Computer Engineering Elective", "Minimum of 4 units. Credit is not"),
                         ("Computer Science Elective", "Minimum of 12 units; up to 8 units of Computer Science 188. Credit is not")]:
        notes = group(cse, label).get("notes", "")
        check("%s: %s note reads in sentences" % (cse, label), notes.startswith(start), notes)
    notes = group("public-affairs-ba", "Upper-Division Electives").get("notes", "")
    check("public affairs electives note reads in sentences",
          notes.startswith("Additional upper-division public affairs courses. Students may"), notes)
    notes = group("american-literature-and-culture-ba", "Seminar").get("notes", "")
    check("American literature seminar note reads in sentences",
          notes.startswith("Choose one course. English 180,"), notes)


if __name__ == "__main__":
    test_note_sentences()
    test_each_units()
    test_older_open_points()
    test_substitutes_in_a_choice()
    test_together()
    test_unit_totals()
    test_from_lists()
    test_ruled_out()
    test_equivalent_credit()
    test_one_of_groups()
    test_allowed_courses()
    test_notes_and_limits()
    print("%d checks passed, %d failed" % (passed, failed))
    if failed:
        raise SystemExit(1)
