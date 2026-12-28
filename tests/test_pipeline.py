"""
test_pipeline.py: checks for the smaller pipeline scripts, on made-up data.

    py tests/test_pipeline.py

- build_majors.py: the catalog's rule types become our five requirement
  types, and hand corrections (program_overrides.json) are applied.
- fetch.py: catalog records become the flat shape in raw_courses.json.
- build_credit.py: "PSTAT 5AA-ZZ" expands to the current courses, an exam
  with two rows for one score is found, and so is an alternative ("one of")
  that isn't one of the exam's courses.
- campuses/ucla/build_ap.py: two AP exams under one short name are split.
- convert/edits.py, convert/prose.py: hand fixes that add a group, repeat a
  course or borrow another group's list.
- campuses/ucr/build_majors.py: "ANTH 115E-Z" means every lettered course.
- same_courses.py: which codes are one course, and which only look like it.
- .github/workflows/claude.yml: who can start the Claude workflow.

Nothing here reads data/ or the network.
"""

import contextlib
import importlib.util
import io
import os
import re
import sys

# The pipeline scripts live in pipeline/; tell Python to look there for them.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
sys.path.insert(1, os.path.join(sys.path[0], "campuses", "ucla"))
import build_ap
import build_credit
import build_majors
import fetch
from extra_courses import with_extra_courses
from build_majors import Converter
from convert import edits, prose, rows
from same_courses import repeats, same_courses

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, detail))


# ---------------------------------------------------------------------------
# build_majors.py
# ---------------------------------------------------------------------------

def courses_rule(condition, refs, **extra):
    """A catalog rule over a list of courses, each its own entry."""
    rule = {"condition": condition,
            "value": {"condition": "courses", "values": [{"value": [r], "logic": "and"} for r in refs]}}
    rule.update(extra)
    return rule


def converter(overrides=None):
    data = {
        "course_sets": {"set1": {"name": "Upper Division Math", "courses": ["MATH 108A", "MATH 104A", "MATH 100"]}},
        "course_group_ids": {"id123": "ECON  10A"},
    }
    return Converter(data, {"ECON 1", "ECON 2", "ECON 10A", "MATH 104A", "MATH 108A"}, overrides or {})


def codes(node):
    return [item.get("code") for item in node["items"]]


def test_build_majors():
    c = converter()

    check("course: a code in the course list is active", c.course("ECON 1") == {"type": "course", "code": "ECON 1", "status": "active"})
    check("course: a code not in the course list is inactive", c.course("ECON 141")["status"] == "inactive")
    check("course: an internal ID is looked up and its spaces tidied", c.course("id123")["code"] == "ECON 10A")
    check("course: an unknown ID is unresolved",
          c.course("zzz") == {"type": "course", "code": None, "status": "unresolved", "catalog_id": "zzz"})

    node = c.rule(courses_rule("completedAllOf", ["ECON 1", "ECON 2"], id="r1", name=" A. "))
    check("completedAllOf -> all", node["type"] == "all" and codes(node) == ["ECON 1", "ECON 2"], node)
    check("the rule id and label are kept", node["catalog_rule_id"] == "r1" and node["label"] == "A.", node)

    node = c.rule(courses_rule("completedAnyOf", ["ECON 1", "ECON 2"]))
    check("completedAnyOf -> choose 1", node["type"] == "choose" and node["count"] == 1, node)

    node = c.rule(courses_rule("completedAtLeastXOf", ["ECON 1", "ECON 2", "ECON 10A"], restriction=2))
    check("completedAtLeastXOf -> choose X", node["type"] == "choose" and node["count"] == 2, node)

    node = c.rule(courses_rule("minimumCredits", ["ECON 1"], credits=8))
    check("minimumCredits -> units", node["type"] == "units" and node["units"] == 8 and "count" not in node, node)

    node = c.rule(courses_rule("completeVariableCoursesAndVariableCredits", ["ECON 1", "ECON 2"],
                               minCourses=2, minCredits=8))
    check("variable courses and credits -> choose with units",
          (node["type"], node["count"], node["units"]) == ("choose", 2, 8), node)

    node = c.rule({"condition": "anyOf", "credits": 40, "subRules": [
        courses_rule("completedAllOf", ["ECON 1"]), courses_rule("completedAllOf", ["ECON 2"])]})
    check("anyOf over sub-rules -> choose 1, units kept as a note",
          node["type"] == "choose" and node["count"] == 1 and node["units"] == 40 and len(node["items"]) == 2, node)
    node = c.rule({"condition": "allOf", "subRules": [courses_rule("completedAllOf", ["ECON 1"])]})
    check("allOf over sub-rules -> all", node["type"] == "all", node)

    node = c.rule({"condition": "freeformText", "value": "Level 1-6 of a language"})
    check("freeformText -> text", node == {"type": "text", "text": "Level 1-6 of a language"}, node)
    node = c.rule({"condition": "completedAllOf", "value": {"condition": "none"},
                   "description": "<p>See the department.</p>"})
    check("no course list -> the description as text", node["type"] == "text" and node["text"] == "See the department.", node)
    node = c.rule(courses_rule("somethingNew", ["ECON 1"]))
    check("an unknown rule type is shown as text, not dropped",
          node == {"type": "text", "text": "Unrecognized rule type: somethingNew"}, node)

    node = c.rule({"condition": "completedAllOf", "value": {"condition": "courses", "values": [
        {"value": ["ECON 1", "ECON 2"], "logic": "or"}, {"value": ["ECON 1", "ECON 2"], "logic": "and"}]}})
    check("an 'or' entry -> choose 1, an 'and' entry -> all",
          [(i["type"], i.get("count")) for i in node["items"]] == [("choose", 1), ("all", None)], node)

    node = c.rule({"condition": "completedAtLeastXOf", "restriction": 1,
                   "value": {"condition": "courseSets", "values": [{"value": ["set1", "nope"]}]}})
    check("a course list keeps only current courses, in number order, with its name",
          codes(node)[:2] == ["MATH 104A", "MATH 108A"] and node["items"][0]["from_list"] == "Upper Division Math", node)
    check("an unknown course list is shown as text", node["items"][2] == {"type": "text", "text": "Unknown course list nope"})

    program = {
        "programGroupId": "econ", "name": "Economics - BA", "type": "Major", "departments": ["ECON"],
        "effectiveStartDate": "2026-09-20",
        "requisites": {"requisitesSimple": [
            {"type": "Narrative Text", "notes": "<p>Read this.</p>"},
            {"name": "Preparation ", "notes": "<ul><li>One</li><li>Two</li></ul>",
             "rules": [courses_rule("completedAllOf", ["ECON 1", "ECON 2"], id="prep")]},
            {"name": "Upper Division", "rules": [courses_rule("completedAnyOf", ["ECON 10A"], id="ud"),
                                                 courses_rule("completedAllOf", ["ECON 1"])]},
        ]},
    }
    result = c.program(program)
    check("program: narrative sections become narrative text", result["narrative"] == ["Read this."], result["narrative"])
    check("program: a section with one rule is that rule",
          result["sections"][0]["requirement"]["catalog_rule_id"] == "prep" and result["sections"][0]["name"] == "Preparation")
    check("program: section notes keep list items on their own lines", result["sections"][0]["notes"] == "- One\n- Two")
    check("program: a section with several rules is 'all' of them",
          result["sections"][1]["requirement"]["type"] == "all" and len(result["sections"][1]["requirement"]["items"]) == 2)
    check("program: kind, year and source",
          (result["kind"], result["catalog_year"], result["source"]) == ("major", "2026-27", "https://catalog.ucsb.edu/programs/econ"))
    check("program: every course listed once, with its first section",
          [(s["code"], s["section"]) for s in result["courses"]] ==
          [("ECON 1", "Preparation"), ("ECON 2", "Preparation"), ("ECON 10A", "Upper Division")], result["courses"])
    check("program: no overrides, no overrides_applied", "overrides_applied" not in result)

    overrides = {"econ": {
        "add": {"ud": {"courses": ["ECON 10A", "ECON 2"], "why": "added"}, "gone": {"courses": ["ECON 1"], "why": "x"}},
        "exclude": {"courses": ["ECON 1"], "why": "excluded"},
        "choose": {"prep": {"groups": [["ECON 2"], ["ECON 1"]], "label": "One of", "why": "chosen"}},
    }}
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        result = converter(overrides).program(program)
    check("override: a rule that isn't found is a warning, not a crash",
          printed.getvalue().count("WARNING") == 2, printed.getvalue())
    ud = result["sections"][1]["requirement"]["items"][0]
    check("override add: new courses only, marked as added",
          codes(ud) == ["ECON 10A", "ECON 2"] and ud["items"][1].get("added_by_override"), ud)
    check("override exclude: the course is gone everywhere",
          "ECON 1" not in [s["code"] for s in result["courses"]], result["courses"])
    check("override choose: groups not all found (ECON 1 was excluded) leaves the rule alone",
          codes(result["sections"][0]["requirement"]) == ["ECON 2"], result["sections"][0])
    check("override: each applied correction says why",
          result["overrides_applied"] == ["added", "excluded"], result["overrides_applied"])

    overrides = {"econ": {"choose": {"prep": {"groups": [["ECON 2"], ["ECON 1"]], "label": "One of", "why": "chosen"}}}}
    prep = converter(overrides).program(program)["sections"][0]["requirement"]
    check("override choose: the groups become one 'choose 1'",
          len(prep["items"]) == 1 and prep["items"][0]["type"] == "choose" and prep["items"][0]["count"] == 1
          and codes(prep["items"][0]) == ["ECON 1", "ECON 2"] and prep["items"][0]["label"] == "One of", prep)

    check("clean_text: tags, entities and blank lines",
          build_majors.clean_text("<p>A &amp; B</p><p></p><br/>C&nbsp; D") == "A & B\nC D",
          repr(build_majors.clean_text("<p>A &amp; B</p><p></p><br/>C&nbsp; D")))
    check("clean_text: nothing -> ''", build_majors.clean_text(None) == "")
    check("catalog_year: September starts a year, March is still the last one",
          [build_majors.catalog_year(d) for d in ("2026-09-20", "2027-03-29", "2099-12-01", None)] ==
          ["2026-27", "2026-27", "2099-00", ""])
    check("file_name", build_majors.file_name("Economics - BA ") == "economics-ba.json")
    check("program_kind", [build_majors.program_kind({"type": t}) for t in ("Minor", "Major", None)] ==
          ["minor", "major", "major"])
    check("department_name: the first one with a name",
          build_majors.department_name(["XX", "ECE"], {"ECE": "Electrical & Computer Engineering"}) ==
          "Electrical & Computer Engineering")
    check("department_name: none known", build_majors.department_name(["XX"], {}) == "Other programs")


def test_lists_without_a_number():
    """What a list asks for when only the catalog's words say it: lessons
    taken every quarter, "to bring the total to 71 units", a list the
    department keeps, and a list no course can be on."""
    c = converter()

    lessons = courses_rule("completedAllOf", ["ECON 1"], id="lessons", notes="<p>6 quarters at 3-4 units per quarter</p>")
    node = c.rule(lessons)
    check("a course for six quarters -> 6 of it", node["type"] == "choose" and node["count"] == 6 and codes(node) == ["ECON 1"], node)
    node = c.rule(dict(lessons, notes="<p>Up to 6 quarters at 3 units per quarter</p>"))
    check("'up to 6 quarters' asks for no number", node["type"] == "all" and "count" not in node, node)

    names = ["ECON %d" % n for n in range(100, 110)]
    c.active.update(names)
    c.course_sets["many"] = {"name": "Upper Division Economics", "courses": names}
    for condition in ("completedAllOf", "completedAnyOf"):
        electives = {"id": "more", "condition": condition, "value": {"condition": "courseSets", "values": [{"value": ["many"]}]},
                     "description": "<p>Electives: major courses to bring UD units to at least 71</p>"}
        program = {"programGroupId": "music", "name": "Music", "type": "Major", "requisites": {"requisitesSimple": [
            {"name": "Upper Division", "rules": [courses_rule("completedAllOf", ["ECON 2"], id="one"), lessons, electives]}]}}
        node = build_majors.find_rule(c.program(program), "more")
        check("%s, 'to at least 71 units': 71 less one course (4) and six quarters at 3" % condition,
              node["type"] == "units" and node["units"] == 49 and "needs 49" in node["notes"], node)

    node = c.rule({"condition": "minimumCredits", "credits": 8, "value": {"condition": "none", "values": []},
                   "notes": "<p>See the department for a list of approved courses.</p>"})
    check("units from a list the department keeps -> an open list",
          node["type"] == "units" and node["units"] == 8 and node["open"] and node["items"][0]["type"] == "text", node)

    def is_course(subject, number, test="is"):
        return {"condition": "all", "rules": [{"name": "subjectCode", "type": "is", "value": subject},
                                              {"name": "courseNumber", "type": test, "value": number}]}
    c.course_sets["both"] = {"name": "Electives", "courses": [], "structure": {
        "condition": "all", "rules": [is_course("ECON", "1"), is_course("MATH", "104", "contains"), is_course("ECON", "108", "greaterThan")]}}
    in_list = {"condition": "completedAnyOf", "value": {"condition": "courseSets", "values": [{"value": ["both"]}]}}
    check("a list whose courses are joined by 'and' -> any of them",
          codes(c.rule(in_list)) == ["ECON 1", "ECON 109", "MATH 104A"], c.rule(in_list))
    c.course_sets["both"]["structure"]["rules"].append({"condition": "any", "rules": [{"name": "courseNumber", "type": "is", "value": "1"}]})
    check("an empty list of another kind stays empty", codes(c.rule(in_list)) == [], c.rule(in_list))

    # A course named twice in one list, by its code and by an internal ID for the same code.
    c.course_sets["twice"] = {"name": "Philosophy", "courses": ["MATH 104A", "id123", "ECON 10A", "MATH 104A"]}
    twice = {"condition": "completedAnyOf", "value": {"condition": "courseSets", "values": [{"value": ["twice"]}]}}
    check("a catalog list that names a course twice has it once", codes(c.rule(twice)) == ["ECON 10A", "MATH 104A"], codes(c.rule(twice)))
    node = c.rule(courses_rule("completedAllOf", ["ECON 1", "id123", "ECON 10A", "ECON 1"], id="twice"))
    check("a rule that names a course twice has it once", codes(node) == ["ECON 1", "ECON 10A"], codes(node))

    # The catalog's copy of a list lacks courses newer than the copy; its rule takes them.
    c.active.update(["ANTH 104AH", "ANTH 99", "ANTH 250", "ANTH 200", "SOC 108", "WRIT 109HU"])
    c.facts = {"SOC 108": {"departments": ["ANTH"], "college": "L&S"}, "ANTH 104AH": {"departments": ["ANTH"]}}
    upper = lambda *more: {"condition": "all", "rules": [
        {"name": "subjectCode", "type": "is", "value": "ANTH"}, {"name": "courseNumber", "type": "greaterThan", "value": "99"},
        {"name": "courseNumber", "type": "lessThan", "value": "200"},
        {"condition": "any", "rules": [{"name": "hibernateTerm", "type": "isEmpty"}]}] + list(more)}
    c.course_sets["anth"] = {"name": "Upper Division Anthropology", "courses": ["ANTH 300"], "structure": upper()}
    anth = {"condition": "completedAnyOf", "value": {"condition": "courseSets", "values": [{"value": ["anth"]}]}}
    check("a list's rule adds current courses its copy lacks; a retired one on the copy stays out",
          codes(c.rule(anth)) == ["ANTH 104AH"], codes(c.rule(anth)))
    c.course_sets["anth"]["courses"] = ["ANTH 300", "ECON 101"]
    check("... but not when a current course of the copy fails the rule (the rule is read wrongly)",
          codes(c.rule(anth)) == ["ECON 101"], codes(c.rule(anth)))
    c.course_sets["anth"] = {"name": "x", "courses": ["ANTH 300"], "structure": upper({"name": "termsOffered", "type": "is", "value": "F"})}
    check("... nor when the rule has a test we can't read", codes(c.rule(anth)) == [], codes(c.rule(anth)))
    c.course_sets["anth"] = {"name": "x", "courses": ["ANTH 104AH"], "structure": {"condition": "any", "rules": [
        {"name": "departments", "type": "is", "value": ["ANTH"]}, {"name": "code", "type": "is", "value": "WRIT109HU"}]}}
    check("... departments and codes without spaces are read",
          codes(c.rule(anth)) == ["ANTH 104AH", "SOC 108", "WRIT 109HU"], codes(c.rule(anth)))
    c.facts["SOC 108"]["not_for_major"] = True
    check("... and a course whose own entry keeps it out of the major is not added (COMM 190)",
          codes(c.rule(anth)) == ["ANTH 104AH", "WRIT 109HU"], codes(c.rule(anth)))
    del c.facts["SOC 108"]["not_for_major"]
    said = {"Does NOT count towards UD Comm major requirements.": True,
            "This course will not be applied to the Comparative Literature major or minor requirements.": True,
            "Course cannot be used to satisfy any economics major requirements.": True,
            "May be repeated for credit to a maximum of 5 units. May not be applied toward the major.": True,
            "This course will not impact GPA, nor will count towards any major/minor requirements.": True,
            "May be repeated for credit to a maximum of 12 units.": False,
            "Not open for credit to students who have completed ECON 1. Open to majors only.": False,
            "Not applicable to course requirements for PhD degree": False}
    got = {words: build_majors.not_for_major({"comments": words}) for words in said}
    check("not_for_major: a course's own words that keep it out of a major or minor", got == said,
          [words for words in said if got[words] != said[words]])

    c.active.update(["MUS 101", "MUS 101A", "MUS 101ML", "MUS 168A", "MUS 168B", "MUS 168CC", "MUS 1010A"])
    topics = "<p>- MUS 101AA-ZZ</p><p>- MUS 168B-ZZ (max of 8 units)</p><p>MUS 101AA-ZZ counts once.</p>"
    check("'MUS 101AA-ZZ' as a line of the notes -> every lettered course from that letter on",
          c.lettered_topics(topics) == ["MUS 101A", "MUS 101ML", "MUS 168B", "MUS 168CC"], c.lettered_topics(topics))
    node = c.rule(courses_rule("completedAnyOf", ["MUS 168B", "ECON 1"], id="topics", notes=topics))
    check("... and they join the rule's list, each once",
          sorted(codes(node)) == ["ECON 1", "MUS 101A", "MUS 101ML", "MUS 168B", "MUS 168CC"], node)
    # "Complete all of" a long list: nobody has to take every topic, unless a hand fix makes a choice of the list.
    every = courses_rule("completedAllOf", ["MUS 168B", "ECON 1"], id="topics", notes=topics)
    check("... but not a list of required courses", codes(c.rule(every)) == ["MUS 168B", "ECON 1"], c.rule(every))
    for items in ([{"items_of": "topics"}], [{"type": "choose", "count": 1, "items": [{"courses_of": ["other", "topics"]}]}]):
        fixed = converter({"program": {"change": {"above": {"node": {"items": items}, "why": "The page"}}}})
        fixed.active.update(c.active)
        check("... unless a hand fix makes a choice of it", len(codes(fixed.rule(every))) == 5, fixed.rule(every))


def test_changed_rules():
    """The corrections "change" (a rule asks for more than its structure
    says) and "one_of_sections" (a student takes only one of them)."""
    program = {
        "programGroupId": "math", "name": "Math - BA", "type": "Major", "departments": ["MATH"],
        "requisites": {"requisitesSimple": [
            {"name": "Preparation", "rules": [courses_rule("completedAllOf", ["ECON 1"], id="prep")]},
            {"name": "Concentration I", "notes": "The first.", "rules": [
                courses_rule("completedAnyOf", ["MATH 104A", "MATH 108A", "ECON 2"], id="list", name="A.", notes="Any three.")]},
            {"name": "Concentration II", "rules": [courses_rule("completedAllOf", ["ECON 10A", "ECON 141"], id="two")]},
        ]},
    }

    def corrected(fix):
        """The program with this correction, and the warnings printed."""
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            result = converter({"math": fix}).program(program)
        return result, printed.getvalue().count("WARNING")

    def changed(node, **more):
        result, warnings = corrected({"change": {"list": dict({"node": node, "why": "the text says so"}, **more)}})
        return build_majors.find_rule(result, "list")

    node = changed({"type": "units", "units": 12}, note="Twelve units.")
    check("change: a new type and number, the rest stays",
          (node["type"], node.get("units"), node["label"], codes(node)) == ("units", 12, "A.", ["MATH 104A", "MATH 108A", "ECON 2"])
          and "count" not in node, node)
    check("change: a note goes after the catalog's own", node["notes"] == "Any three. Twelve units.", node["notes"])

    node = changed({"limits": [{"most": 4, "units": True, "codes": ["ECON 2", "ECON 1", {"numbered": "MATH 100-107"}]}]})
    check("change: a limit names only courses of its own list",
          node["type"] == "choose" and node["limits"] == [{"most": 4, "units": True, "codes": ["ECON 2", "MATH 104A"]}], node)

    node = changed({"type": "all", "items": [
        "ECON 1", {"numbered": "ECON 10"}, {"rule": "two", "label": "Theory"},
        {"type": "choose", "count": 2, "items": [{"courses_of": ["list", "prep"]}]}, {"items_of": "prep"}]})
    check("change: items by code, by number, by rule and by the courses of rules",
          codes(node)[:2] == ["ECON 1", "ECON 10A"] and node["items"][2]["label"] == "Theory" and codes(node["items"][2]) == ["ECON 10A", "ECON 141"]
          and codes(node["items"][3]) == ["MATH 104A", "MATH 108A", "ECON 2", "ECON 1"] and codes(node)[4] == "ECON 1", node)

    result, warnings = corrected({"exclude": {"courses": ["ECON 10A"], "why": "ruled out"},
                                  "change": {"list": {"node": {"items": [{"numbered": "ECON 1-141"}]}, "why": "y"}}})
    check("change: numbered courses are the current ones and retired ones the program names, without those it rules out",
          codes(build_majors.find_rule(result, "list")) == ["ECON 1", "ECON 2", "ECON 141"], result["sections"])

    result, warnings = corrected({"change": {"gone": {"node": {"count": 2}, "why": "x"},
                                             "list": {"node": {"type": "all", "items": [{"rule": "gone too"}]}, "why": "y"}}})
    check("change: a rule that isn't found is a warning, and nothing changes",
          warnings == 2 and result["overrides_applied"] == []
          and build_majors.find_rule(result, "list")["type"] == "choose", (warnings, result))

    both = {"sections": ["Concentration I", "Concentration II"], "name": "Concentrations", "why": "one of the two"}
    result, warnings = corrected({"one_of_sections": both})
    joined = result["sections"][1]
    check("one_of_sections: the two become one section, 'one of' them",
          [s["name"] for s in result["sections"]] == ["Preparation", "Concentrations"]
          and (joined["requirement"]["type"], joined["requirement"]["count"]) == ("choose", 1)
          and [option["label"] for option in joined["requirement"]["items"]] == ["Concentration I", "Concentration II"], result["sections"])
    check("one_of_sections: a section's notes stay with it",
          joined["requirement"]["items"][0]["notes"] == "The first.\nAny three.", joined["requirement"]["items"][0])
    result, warnings = corrected({"one_of_sections": dict(both, sections=["Concentration I", "Concentration III"])})
    check("one_of_sections: a name that isn't found is a warning, and nothing changes",
          warnings == 1 and len(result["sections"]) == 3, (warnings, result["sections"]))


# ---------------------------------------------------------------------------
# fetch.py
# ---------------------------------------------------------------------------

def test_fetch():
    check("clean_text: the example in its docstring",
          fetch.clean_text("<p>PHYS 5/PHYS 5L or PHYS 7D &amp; 7L.</p>") == "PHYS 5/PHYS 5L or PHYS 7D & 7L.")
    check("clean_text: a 'Comments:' label and extra spaces go",
          fetch.clean_text("Comments:  Open to<br/>majors only.") == "Open to majors only.")
    check("clean_text: nothing -> ''", fetch.clean_text(None) == "")

    check("course_level", [fetch.course_level(n) for n in ("5", "99L", "100", "199RA", "200", "", None)] ==
          ["lower", "lower", "upper", "upper", "graduate", "unknown", "unknown"])

    check("format_units: fixed", fetch.format_units({"creditHours": {"min": 4, "max": 4}}) == "4")
    check("format_units: a range", fetch.format_units({"creditHours": {"min": 1, "max": 4}}) == "1-4")
    check("format_units: variable units come from contactHours",
          fetch.format_units({"creditHours": {"min": 0, "max": 0}, "contactHours": {"min": 1, "max": 4}}) == "1-4")
    check("format_units: missing", fetch.format_units(None) == "" and fetch.format_units({}) == "")

    check("quarters_offered: in quarter order",
          fetch.quarters_offered({"quartersUsuallyOffered": ["Spring", "Fall"]}) == ["Fall", "Spring"])
    check("quarters_offered: not listed", fetch.quarters_offered({}) == [])

    raw = {"subjectCode": "MATH ", "courseNumber": " 3A", "longName": "Calculus &amp; Applications",
           "credits": {"creditHours": {"min": 4, "max": 4}},
           "requisites": {"requisitesFreeform": {"value": "<p>None.</p>"}},
           "customFields": {"quartersUsuallyOffered": ["Fall"], "advisorEnrollmentComments": "Comments: Hi"},
           "departments": [{"id": "MATH"}, "PSTAT"]}
    course = fetch.simplify(raw)
    check("simplify", course == {
        "code": "MATH 3A", "subject": "MATH", "number": "3A", "level": "lower",
        "title": "Calculus & Applications", "units": "4", "offered": ["Fall"], "prereq_text": "None.",
        "comments": "Hi", "description": "", "college": "", "departments": ["MATH", "PSTAT"]}, course)
    check("simplify: an almost empty record still works", fetch.simplify({})["code"] == " ")

    courses = [{"code": "MATH 108A", "subject": "MATH", "number": "108A", "v": 1},
               {"code": "MATH 3A", "subject": "MATH", "number": "3A", "v": 1},
               {"code": "MATH 3A", "subject": "MATH", "number": "3A", "v": 2}]
    kept = fetch.remove_duplicates(courses)
    check("remove_duplicates keeps the last copy", len(kept) == 2 and kept[1]["v"] == 2, kept)
    check("sort_key: 3A before 108A", [c["number"] for c in sorted(kept, key=fetch.sort_key)] == ["3A", "108A"])

    url = fetch.build_url(2000)
    check("build_url asks for the right page and catalog",
          "skip=2000" in url and "limit=%d" % fetch.PAGE_SIZE in url and fetch.CATALOG_ID in url, url)


def test_extra_courses():
    """data/extra_courses.json: courses the catalog's search leaves out, added
    after the fetched ones; a course a later fetch brings is taken from the fetch."""
    import json
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "extra.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"courses": [{"code": "MUS 129", "v": "extra"}, {"code": "MUS 128B", "v": "extra"}]}, f)
        got = with_extra_courses([{"code": "MUS 128B", "v": "fetched"}, {"code": "MUS 128A", "v": "fetched"}], path)
    check("extra courses: added after the fetched ones, and a fetched copy wins",
          got == [{"code": "MUS 128B", "v": "fetched"}, {"code": "MUS 128A", "v": "fetched"}, {"code": "MUS 129", "v": "extra"}], got)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "extra_courses.json"), encoding="utf-8") as f:
        extra = json.load(f)["courses"]
    fields = set(fetch.simplify({}))
    check("extra courses: each has every field fetch.py writes", extra and all(fields <= set(c) for c in extra),
          [c["code"] for c in extra if not fields <= set(c)])
    check("extra courses: the four lessons", [c["code"] for c in extra] == ["MUS 126A", "MUS 128B", "MUS 128D", "MUS 129"])


# ---------------------------------------------------------------------------
# build_credit.py
# ---------------------------------------------------------------------------

def test_build_credit():
    current = {"PSTAT 5LS", "PSTAT 5AB", "PSTAT 5", "PSTAT 5LSX", "PSTAT 50AA"}
    check("expand: AA-ZZ means every current two-letter version",
          build_credit.expand("PSTAT 5AA-ZZ", current) == ["PSTAT 5AB", "PSTAT 5LS"],
          build_credit.expand("PSTAT 5AA-ZZ", current))
    check("expand: other codes are unchanged", build_credit.expand("MATH 3A", current) == ["MATH 3A"])

    two = [{"name": "US", "rows": [{"scores": [3, 4, 5]}, {"scores": [5]}]}, {"name": "Biology", "rows": [{"scores": [3]}, {"scores": [4, 5]}]}]
    check("repeated_scores: two rows of one exam for the same score", build_credit.repeated_scores(two) == ["US: score 5"],
          build_credit.repeated_scores(two))

    choice = ["COMM 87", "PSTAT 5AA-ZZ", ["MATH 2A", "MATH 2B"]]
    got = build_credit.expand_choice(choice, current)
    check("one_of: AA-ZZ is expanded there too, and a pair stays a pair",
          got == ["COMM 87", "PSTAT 5AB", "PSTAT 5LS", ["MATH 2A", "MATH 2B"]], got)
    row = {"equivalents": ["MATH 2A", "MATH 3A"], "one_of": [["MATH 2A", ["MATH 3A", "MATH 3B"]]]}
    check("one_of: a course that isn't an equivalent is found", build_credit.not_equivalents(row) == ["MATH 3B"],
          build_credit.not_equivalents(row))
    check("one_of: a row without it is fine", build_credit.not_equivalents({"equivalents": ["MATH 2A"]}) == [])


def test_ucla_ap_names():
    """UCLA's table can have two exams under one short name; each gets its own full name."""
    row = lambda scores, courses, note="": {"scores": scores, "units": 4, "equivalents": courses, "note": note}
    page = {"US": [row([3, 4, 5], [], "credit as POL SCI (United States)"), row([3, 4, 5], [], "credit as HIST (United States)")],
            "If taken May 2021 or after": [row([3, 4], []), row([5], ["ECON 2"]), row([3, 4], []), row([5], ["ECON 1"])],
            "Biology": [row([3], []), row([4, 5], ["LIFESCI 7A"])]}
    named, was = build_ap.name_exams(page)
    check("UCLA AP: Government and History are two exams, and so are Macro and Microeconomics",
          sorted(named) == ["Biology", "Macroeconomics (taken May 2021 or after)", "Microeconomics (taken May 2021 or after)",
                            "United States Government and Politics", "United States History"], sorted(named))
    check("UCLA AP: each keeps its own rows", named["Microeconomics (taken May 2021 or after)"] == page["If taken May 2021 or after"][2:] and
          named["Biology"] == page["Biology"], named)
    check("UCLA AP: the old name goes with the exam it counted as",
          was == {"United States Government and Politics": "US", "Macroeconomics (taken May 2021 or after)": "If taken May 2021 or after"}, was)


# ---------------------------------------------------------------------------
# .github/workflows/claude.yml
# ---------------------------------------------------------------------------

def starts_claude(event):
    """The workflow's "if:", worked out here for a made-up event. The names
    in it (github.event.issue.user.login) are looked up in `event`; one that
    isn't there is empty, as on GitHub."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".github", "workflows", "claude.yml")
    with open(path, encoding="utf-8") as f:
        condition = re.search(r"if: \|\n(.*?)\n    runs-on:", f.read(), re.S).group(1)

    def look_up(match):
        value = event
        for name in match.group(0).split(".")[1:]:
            value = value.get(name, {})
        return repr(value or "")
    condition = re.sub(r"github(\.\w+)+", look_up, condition)
    condition = condition.replace("&&", " and ").replace("||", " or ")
    return bool(eval("(" + condition + ")", {"contains": lambda text, part: part in text}))


def test_claude_workflow():
    andrew = {"login": "andrew-hanzhou-li"}
    other = {"login": "somebody-else"}

    def event(kind, actor, author, text="@claude fix this"):
        """An issue, a comment on one, or a review comment on a pull request."""
        about = {"user": author}
        body = {"body": text}
        inside = {"issues": {"issue": dict(about, **body)},
                  "issue_comment": {"issue": dict(about, body="A report"), "comment": body},
                  "pull_request_review_comment": {"pull_request": about, "comment": body}}[kind]
        return {"actor": actor["login"], "event_name": kind, "event": inside}

    for kind in ("issues", "issue_comment", "pull_request_review_comment"):
        check("claude workflow: %s: Andrew on his own starts it" % kind, starts_claude(event(kind, andrew, andrew)))
        check("claude workflow: %s: nobody else can" % kind, not starts_claude(event(kind, other, other)))
        check("claude workflow: %s: only with @claude" % kind, not starts_claude(event(kind, andrew, andrew, "thanks")))
    for kind in ("issue_comment", "pull_request_review_comment"):
        check("claude workflow: %s: not where somebody else wrote the text above" % kind, not starts_claude(event(kind, andrew, other)))
        check("claude workflow: %s: a stranger can't use Andrew's" % kind, not starts_claude(event(kind, other, andrew)))


def one(code):
    return {"type": "course", "code": code, "status": "active"}


def test_hand_fixes():
    """The keys of a hand fix (section_choices.json) for rules that the
    catalog's record leaves out."""
    catalog = {code: {"subject": code.split()[0]} for code in ("MUS 1", "MUS 2", "MUS 3", "MUS 4")}

    def fixed(requirement, *fixes):
        program = {"name": "Music", "sections": [{"name": "Major", "requirement": requirement}]}
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            edits.with_section_choices(program, {"edits": [dict(f, section="Major") for f in fixes]}, catalog)
        return program["sections"][0]["requirement"], printed.getvalue()

    node, printed = fixed({"type": "all", "items": [one("MUS 1"), one("MUS 2")]}, {"course": "MUS 2", "times": 3, "note": "Three quarters."})
    lessons = node["items"][1]
    check("times: a course to take three times becomes 'choose 3' of it",
          lessons["type"] == "choose" and lessons["count"] == 3 and codes(lessons) == ["MUS 2"] and lessons["notes"] == "Three quarters.", node)
    check("times: more than the list has is meant, so no warning", printed == "", printed)
    check("times: the other course stays as it was", node["items"][0] == one("MUS 1"), node)

    tracks = {"type": "choose", "count": 1, "items": [{"type": "all", "items": [one("MUS 1"), one("MUS 3")]},
                                                     {"type": "all", "items": [one("MUS 2"), one("MUS 3")]},
                                                     {"type": "choose", "count": 1, "items": [one("MUS 3"), one("MUS 4")]}]}
    node, _ = fixed(tracks, {"course": "MUS 3", "times": 2})
    check("times: in every track that requires the course, but not where a list only offers it",
          [t["items"][-1].get("count") for t in node["items"][:2]] == [2, 2] and node["items"][2]["items"][0] == one("MUS 3"), node)
    _, printed = fixed({"type": "all", "items": [one("MUS 1")]}, {"course": "MUS 4", "times": 2})
    check("times: a course that isn't there gives a warning", "not found" in printed, printed)

    node, _ = fixed({"type": "all", "items": [one("MUS 1")]}, {"new": "Practicum", "count": 1, "may_share": True, "add": [one("MUS 2"), one("MUS 3")]})
    check("new: a group of its own at the end of the section",
          node["items"][0] == one("MUS 1") and node["items"][1]["label"] == "Practicum" and node["items"][1]["may_share"]
          and codes(node["items"][1]) == ["MUS 2", "MUS 3"], node)
    node, _ = fixed({"type": "choose", "count": 1, "items": [one("MUS 1"), one("MUS 2")]}, {"new": "First", "position": 0, "count": 1, "add": [one("MUS 3")]})
    check("new: beside a section that was one list, which stays whole",
          node["type"] == "all" and node["items"][0]["label"] == "First" and node["items"][1]["count"] == 1 and codes(node["items"][1]) == ["MUS 1", "MUS 2"], node)

    lists = {"type": "all", "items": [{"type": "choose", "count": 1, "label": "Electives", "items": [one("MUS 1"), {"type": "choose", "count": 1, "items": [one("MUS 2"), one("MUS 3")]}]},
                                      {"type": "text", "label": "One more", "text": "One more course from Electives."}]}
    node, _ = fixed(lists, {"label": "One more", "count": 1, "add_from": ["Electives"]})
    more = node["items"][1]
    check("add_from: a rule in words gets the other group's list, and its words become the note",
          more["type"] == "choose" and len(more["items"]) == 2 and more["items"] == node["items"][0]["items"] and more["notes"].startswith("One more course"), node)

    minor = {"type": "all", "items": [{"type": "choose", "count": 2, "label": "Minor", "items": [one("MUS 1"), one("MUS 2"), one("MUS 3")]}]}
    node, _ = fixed(minor, {"label": "Minor", "apart": {"units": 8, "label": "8 units of its own"}})
    both, own = node["items"][0]["items"]
    check("apart: the rule's courses may count elsewhere too, except for that many units",
          both["may_share"] and both["count"] == 2 and own["type"] == "units" and own["units"] == 8 and "may_share" not in own and codes(own) == codes(both), node)

    six = {"type": "choose", "count": 6, "items": [one("MUS 1"), one("MUS 2")]}
    check("a list that asks for more than it has keeps its number", prose.without_repeats(six)["count"] == 6)


def test_lettered_courses():
    spec = importlib.util.spec_from_file_location("ucr_majors", os.path.join(sys.path[0], "campuses", "ucr", "build_majors.py"))
    ucr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ucr)
    catalog = {code: {"code": code, "title": "", "status": "active"} for code in ("ANTH 100", "ANTH 115", "ANTH 115E", "ANTH 115M", "ANTH 115A", "ANTH 1150")}
    listed = ucr.with_lettered_courses({"type": "choose", "count": 2, "items": [one("ANTH 100"), one("ANTH 115")]}, ["ANTH 115"], catalog)
    check("lettered: a list gets every course from E to Z", codes(listed) == ["ANTH 100", "ANTH 115", "ANTH 115E", "ANTH 115M"], listed)
    required = ucr.with_lettered_courses({"type": "all", "items": [one("ANTH 115")]}, ["ANTH 115"], catalog)
    check("lettered: required by itself, it's 'one of' them",
          required["items"][0]["type"] == "choose" and required["items"][0]["count"] == 1 and codes(required["items"][0]) == ["ANTH 115", "ANTH 115E", "ANTH 115M"], required)


def test_same_courses():
    def course(code, title, units="4", listed=(), **more):
        subject, number = code.rsplit(" ", 1)
        return code, dict({"code": code, "subject": subject, "number": number, "title": title, "units": units, "cross_listed": list(listed)}, **more)

    got = same_courses(dict([course("DATA C100", "Data Science", listed=["STAT C100"]), course("STAT C100", "Data Science"),
                             course("INFO C100", "Data Science", listed=["DATA C100"]), course("MATH 1", "Calculus")]))
    check("same course: every code of a group knows the others", got == {
        "DATA C100": ["INFO C100", "STAT C100"], "INFO C100": ["DATA C100", "STAT C100"], "STAT C100": ["DATA C100", "INFO C100"]}, got)

    got = same_courses(dict([course("CH ST 168A", "History of the Chicano", comments="Same course as History 168A."),
                             course("HIST 168A", "History of the Chicanos"), course("ART 168A", "Drawing")]))
    check("same course: said in words, found by number and title", got == {"CH ST 168A": ["HIST 168A"], "HIST 168A": ["CH ST 168A"]}, got)

    words = "ANTH 134A, LAIS 101, and SPAN 107 are the same course. LAIS 101S is a legal repeat."
    got = same_courses(dict([course("ANTH 134A", "Iberia", comments=words), course("LAIS 101", "Iberia", comments=words), course("SPAN 107", "Iberia", comments=words)]))
    check("same course: 'A, B, and C are the same course'", sorted(got) == ["ANTH 134A", "LAIS 101", "SPAN 107"] and got["LAIS 101"] == ["ANTH 134A", "SPAN 107"], got)
    got = same_courses(dict([course("ANAR 164", "Archaeology", description="(Cross-listed with SIO 164.) Digs."), course("SIO 164", "Archaeology")]))
    check("same course: '(Cross-listed with SIO 164.)'", got == {"ANAR 164": ["SIO 164"], "SIO 164": ["ANAR 164"]}, got)
    prose = [course("ETHN 172", "Afro-American Prose", description="(Cross-listed with LTEN 183.) Students discuss the novel."),
             course("LTEN 183", "African American Prose", description="(Cross-listed with ETHN 172.) Analysis of the novel and the essay.")]
    check("same course: two that name each other by code, under two titles", same_courses(dict(prose)) == {"ETHN 172": ["LTEN 183"], "LTEN 183": ["ETHN 172"]})
    prose[1][1]["description"] = "Analysis of the novel and the essay."
    check("same course: under two titles, one naming the other isn't enough", same_courses(dict(prose)) == {})
    got = same_courses(dict([course("CHEM 596", "Directed Reading", comments="Same course as BMB 596."), course("EARTH 596", "Directed Reading"), course("HIST 596", "Directed Reading")]))
    check("same course: every department's 'Directed Reading' 596 stays its own", got == {}, got)

    # The catalog says nothing, but prints one course in two departments.
    text = "This course explores how data are made, who makes them, and what follows from it for the people they describe."
    got = same_courses(dict([course("DATA C104", "Human Contexts", description=text), course("HISTORY C184D", "Human Contexts", description=text),
                             course("ENGLISH 104", "Human Contexts", description="Another text about something else, long enough to be compared with the first one.")]))
    check("same course: one title and one description in two departments", got == {"DATA C104": ["HISTORY C184D"], "HISTORY C184D": ["DATA C104"]}, got)
    got = same_courses(dict([course("CSE 170", "Interaction Design", description=text), course("COGS 120", "Interaction Design", description=text.replace("how data are", "how the new data are"))]))
    check("same course: the description may have a word more", got == {"CSE 170": ["COGS 120"], "COGS 120": ["CSE 170"]}, got)
    longer = " ".join("word%d" % i for i in range(60))
    got = same_courses(dict([course("BIOL 100", "Biochemistry", description=text + " " + longer),
                             course("CHEM 103", "Biochemistry", description=text + " " + longer.replace("word", "other"))]))
    check("same course: two descriptions that only begin alike are two courses", got == {}, got)
    got = same_courses(dict([course("PHYS 3L", "Physics Laboratory", "1"), course("PHYS 4L", "Physics Laboratory", "1"),
                             course("PHYS 7L", "Physics Laboratory", "1", comments="Physics 3L is the same course as Physics 7L.")]))
    check("same course: two of one department, said in words", got == {"PHYS 3L": ["PHYS 7L"], "PHYS 7L": ["PHYS 3L"]}, got)
    again = " May be repeated for credit with consent of instructor."
    pair = lambda one, other: same_courses(dict([course("PHYSCI 192B", "Collaborative Learning", description=one), course("PHYSICS 192M", "Collaborative Learning", description=other)]))
    check("same course: a repeatable one needs the same text to the letter",
          [pair(text + again, text.replace("how data are", "how the new data are") + again), len(pair(text + again, text + again))] == [{}, 2])
    check("same course: a chain of pairs doesn't join courses with other units",
          same_courses(dict([course("A 1", "Data", "4", ["B 1"]), course("B 1", "Data", "", ["A 1", "C 1"]), course("C 1", "Data", "2", ["B 1"])])) ==
          {"A 1": ["B 1"], "B 1": ["A 1"]})
    said = {"May be repeated for credit with topic change.": True, "Course is repeatable to a maximum of 12 units.": True,
            "May be taken for credit up to three times.": True, "May be taken unlimited times as topics vary.": True, "May be taken for credit twice.": True,
            "Course may not be repeated.": False, "No seminars with the same suffix may be repeated.": False, "Cannot be repeated for credit.": False,
            "A repeated-measures design.": False, "LAIS 101S is a legal repeat of LAIS 101.": False, "May be taken concurrently with MATH 3A.": False,
            "Not repeatable for credit. Letter grading.": False}
    wrong = [words for words, yes in said.items() if repeats({"description": words}) != yes]
    check("repeatable: only where the catalog says so", not wrong, wrong)
    check("repeatable: or its own field does", repeats({"description": "", "repeats": True}))
    got = same_courses(dict([course("GRAD 280", "Writing", description=text), course("WRIT 280AA", "Writing", description=text),
                             course("WRIT 280", "Writing", description=text.replace("how data are", "how the data are"))]))
    check("same course: a course has one twin in a department, the one to the letter", got == {"GRAD 280": ["WRIT 280AA"], "WRIT 280AA": ["GRAD 280"]}, got)
    for one, other in (("Organic Chemistry", "Inorganic Chemistry"), ("Microeconomic Theory", "Macroeconomic Theory"), ("Modern Art II", "Modern Art III")):
        got = same_courses(dict([course("A 1", one, listed=["B 1"]), course("B 1", other)]))
        check("same course: %s isn't %s" % (one, other), got == {}, got)
    got = same_courses(dict([course("A 10A", "Statistics", description=text), course("A 10B", "Statistics", description=text),
                             course("B 10A", "Statistics", description=text), course("B 10B", "Statistics", description=text)]))
    check("same course: a series with one description, part by part", got == {"A 10A": ["B 10A"], "B 10A": ["A 10A"], "A 10B": ["B 10B"], "B 10B": ["A 10B"]}, got)
    check("same course: not the lower-division version of an upper-division course",
          same_courses(dict([course("BICD 136", "AIDS", description=text), course("BILD 36", "AIDS", description=text)])) == {})
    got = same_courses(dict([course("EARTH 137", "Geomorphology", description=text), course("GEOG 137", "Geomorphology", description=text),
                             course("EARTH 237", "Geomorphology", description=text)]))
    check("same course: a graduate version with the same text stays apart", got == {"EARTH 137": ["GEOG 137"], "GEOG 137": ["EARTH 137"]}, got)
    check("same course: not a title every department has",
          same_courses(dict([course("A 98", "Special Topics", description=text), course("B 98", "Special Topics", description=text)])) == {})

    apart = [course("A 1", "Teaching Science", listed=["B 1"], description="Teaching science in schools."),
             course("B 1", "Teaching Mathematics", listed=["A 1"], description="Teaching mathematics in schools.")]
    check("same course: one other word can make another course", same_courses(dict(apart)) == {})
    check("same course: other units, another course", same_courses(dict([course("A 1", "Film", listed=["B 1"]), course("B 1", "Film", units="5")])) == {})
    renamed = [course("A 1", "Nature Writing", listed=["B 1"], description="Reads poems about the natural world."),
               course("B 1", "Environmental Literature", listed=["A 1"], description="Reads poems about the natural world.")]
    check("same course: another title over the same description is one course", same_courses(dict(renamed)) == {"A 1": ["B 1"], "B 1": ["A 1"]})
    topics = [course("SOC 183W", "Social Mobility", listed=["SEHE 170"]), course("SOC 183P", "Poverty", listed=["SEHE 170"])]
    check("same course: a code the catalog lacks, named by two courses, joins neither", same_courses(dict(topics)) == {})
    got = same_courses(dict([course("EPS 1", "The Earth")]), [["GEL 1", "EPS 1"]])
    check("same course: an old code a campus found is one more", got == {"EPS 1": ["GEL 1"], "GEL 1": ["EPS 1"]}, got)


def test_without_doubles():
    def choose(count, *names, **more):
        return dict({"type": "choose", "count": count, "items": [one(c) for c in names]}, **more)

    check("doubles: 'GEL 108 or EPS 108' is EPS 108", rows.without_doubles(choose(1, "EPS 108", "EPS 108")) == one("EPS 108"))
    check("doubles: a list has each course once", codes(rows.without_doubles(choose(2, "A 1", "A 2", "A 1", "A 3"))) == ["A 1", "A 2", "A 3"])
    check("doubles: a list never gets shorter than its count", len(rows.without_doubles(choose(2, "A 1", "A 1"))["items"]) == 2)
    kept = rows.without_doubles(choose(1, "A 1", "A 1", label="Geology"))
    check("doubles: a labeled choice keeps its label", kept.get("label") == "Geology" and codes(kept) == ["A 1"], kept)

def test_release_notes():
    """The LAIS minor's LAIS 100 / 100S counts as the list A course and in no
    area, once; a broken word in ECE 199's prerequisite reads whole."""
    import json

    def read(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def names(node):
        found = {node["code"]} if node.get("code") else set()
        return found.union(*[names(item) for item in node.get("items", [])]) if node.get("items") else found

    minor = read("site/data/ucsb/latin-american-iberian-studies-minor.json")
    list_a, rest = minor["major"]["sections"][1]["requirement"]["items"]
    areas = [item for item in rest["items"] if item.get("label", "").startswith("Area ")]
    both = {"LAIS 100", "LAIS 100S"}
    check("LAIS minor: 100 and 100S are list A courses", both <= names(list_a), names(list_a))
    check("LAIS minor: 100 and 100S are in none of the three areas",
          len(areas) == 3 and not both & set().union(*[names(area) for area in areas]), areas)
    check("LAIS minor: only one of 100 and 100S counts",
          any(set(rule["codes"]) == both and "after" not in rule for rule in minor.get("one_credit", [])), minor.get("one_credit"))
    check("LAIS minor: the note says nothing of the plan over-counting", "the plan also counts" not in rest["notes"], rest["notes"])
    requires = json.dumps([course["requires"] for course in read("data/prereqs.json")["courses"] if course["code"] == "ECE 199"])
    check("ECE 199: 'upper-division courses', not 'upper-diviscourse'",
          "upper-division courses" in requires and "diviscourse" not in requires, requires)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_build_majors()
    test_lists_without_a_number()
    test_changed_rules()
    test_fetch()
    test_extra_courses()
    test_build_credit()
    test_ucla_ap_names()
    test_claude_workflow()
    test_hand_fixes()
    test_lettered_courses()
    test_same_courses()
    test_without_doubles()
    test_release_notes()
    print("%d checks passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
