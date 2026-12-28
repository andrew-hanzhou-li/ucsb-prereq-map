"""
build_majors.py: turn the catalog's major and minor requirements into one file each.

    py pipeline/build_majors.py

Reads   raw_programs.json       every program in the catalog, with its
                                requirements (from fetch_programs.py)
        raw_courses.json        from Part 1, to check every course exists
        program_overrides.json  hand corrections for rules stated only in notes
                                ("add" courses, "exclude" courses, "count" a
                                list, "choose" one of several groups the catalog
                                lists as all required, "change" a rule, or
                                "one_of_sections"; see apply_overrides)
Writes  data/majors/<name>.json      one file per current bachelor's degree or minor,
                                e.g. data/majors/economics-ba.json, data/majors/mathematics-minor.json
        data/majors/index.json       list of all of them, for the site's major picker

Retired programs (the catalog marks them "Inactive", e.g. Geological
Sciences - BS, replaced by Earth Science) are left out. Current programs with
no course list in the catalog (College of Creative Studies majors,
Undeclared, Individual major) are listed in the index with
"structured": false and no file, so the site can explain why there's no map.

Where the data comes from
-------------------------
Unlike course prerequisites (free English that Part 2 had to parse), the
catalog stores major requirements as structured rules. For example, Economics
area D is stored as:

    {"condition": "completedAtLeastXOf", "restriction": 6,
     "value": {"condition": "courses", "values": [
         {"value": ["ECON 100C"], "logic": "and"},
         {"value": ["ECON 106"],  "logic": "and"}, ...]}}

which means "complete at least 6 of these courses". So this script doesn't
parse anything; it translates the catalog's rule types into a smaller set of
our own (below), looks up IDs, and expands named course lists.

Our requirement types
---------------------
    {"type": "course", "code": "ECON 1", "status": "active"}
    {"type": "all",    "items": [...]}                 complete every item
    {"type": "choose", "count": 6, "items": [...]}     complete at least `count` items
    {"type": "units",  "units": 16, "items": [...]}    earn at least `units` units from the items
    {"type": "text",   "text": "Level 1-6 of a language..."}   no course list; shown as words

Any node may also have "label" ("A.", "Pre-Major"), "description" and "notes"
(plain text copied from the catalog), and "from_list" (the name of a catalog
course list it was expanded from).

A course's "status" is:
    active      in the current course list (raw_courses.json)
    inactive    named in the major, but not in the current course list. Usually
                "hibernated": the catalog keeps the course but it isn't
                currently offered (e.g. ECON 141).
    unresolved  the catalog referred to it by an internal ID we couldn't look up
"""

import copy
import html
import json
import os
import re
import sys

from extra_courses import with_extra_courses

OUTPUT_DIR = os.path.join("data", "majors")

# The catalog's rule types, and how each maps to ours.
#   completedAllOf        -> all
#   completedAnyOf        -> choose 1
#   completedAtLeastXOf   -> choose X     (X is the rule's "restriction")
#   minimumCredits        -> units N      (N is the rule's "credits")
#   allOf / anyOf         -> all / choose, over sub-rules instead of courses
#   freeformText          -> text
#   completeVariableCoursesAndVariableCredits -> choose minCourses, with a units minimum


def clean_text(text):
    """Catalog HTML -> plain text, keeping list items on their own lines."""
    if not text:
        return ""
    text = re.sub(r"<\s*(br|/p|/li)\s*/?>", "\n", text)
    text = re.sub(r"<li[^>]*>", "- ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace(" ", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


class Converter:
    def __init__(self, data, active_codes, overrides, units=None, facts=None):
        self.course_sets = data["course_sets"]
        self.group_ids = data["course_group_ids"]
        self.active = active_codes
        self.units = units or {}          # code -> fewest units it can be taken for
        self.facts = facts or {}          # code -> its "departments" and "college", for list tests,
                                          # and "not_for_major" (see not_for_major)
        self.overrides = overrides
        # The rules whose list a hand fix makes a choice of (their old type no longer counts).
        changes = [change["node"] for fix in overrides.values() for change in fix.get("change", {}).values() if "node" in change]
        self.made_choices = {rule_id for node in changes for rule_id in lists_used(node)}

    # ------------------------------------------------------------- courses
    def course(self, ref):
        """A catalog course reference -> a course node.

        Most references are codes ("ECON 1"). Some are internal IDs
        ("3bqcxdGsNgF83jgVOQYD") that we looked up when downloading."""
        code = ref if " " in ref else self.group_ids.get(ref)
        if code is None:
            return {"type": "course", "code": None, "status": "unresolved", "catalog_id": ref}
        code = re.sub(r"\s+", " ", code).strip()
        status = "active" if code in self.active else "inactive"
        return {"type": "course", "code": code, "status": status}

    def value_items(self, value):
        """The list inside a rule's "value" -> a list of nodes.

        Each entry is a group of one or more courses joined by "and" (take
        them all, e.g. a sequence) or "or" (take any one of them). A course
        the list names twice (once by its code and once by an internal ID that
        stands for the same code, or twice by its code) is in it once."""
        items = []
        kind = value.get("condition")
        listed = lambda code: any(item["type"] == "course" and code and item.get("code") == code for item in items)
        for entry in value.get("values") or []:
            refs = entry.get("value") or []
            if kind == "courseSets":
                for set_id in refs:
                    items.extend(node for node in self.expand_set(set_id) if not listed(node.get("code")))
                continue
            courses = [self.course(ref) for ref in refs]
            if len(courses) == 1:
                if not listed(courses[0]["code"]):
                    items.append(courses[0])
            elif entry.get("logic") == "or":
                items.append({"type": "choose", "count": 1, "items": courses})
            else:
                items.append({"type": "all", "items": courses})
        return items

    def expand_set(self, set_id):
        """A named catalog list ("Upper Division Statistics Courses") -> its courses.

        These lists are defined by a rule (e.g. "PSTAT, numbered 100-199"), and
        the catalog's copy of the list also holds every old course that ever
        matched the rule, including long-retired ones. We keep only courses in
        the current course list, which is what the rule means today. The copy
        also lacks the newest courses that match the rule (ANTH 104AH, WRIT
        105AI): those are added (newer_courses)."""
        course_set = self.course_sets.get(set_id)
        if course_set is None:
            return [{"type": "text", "text": "Unknown course list " + set_id}]
        refs = course_set["courses"] or self.impossible_set(course_set.get("structure") or {})
        nodes = [self.course(ref) for ref in refs]
        listed = {n["code"] for n in nodes if n["status"] == "active"}
        nodes += [self.course(code) for code in self.newer_courses(course_set, listed)]
        nodes = [n for n in nodes if n["status"] == "active"]
        nodes = [n for i, n in enumerate(nodes) if n["code"] not in {m["code"] for m in nodes[:i]}]   # each code once
        for node in nodes:
            node["from_list"] = course_set["name"]
        nodes.sort(key=lambda n: sort_key(n.get("code") or ""))
        return nodes

    def newer_courses(self, course_set, listed):
        """Current courses that a catalog list's rule takes ("ANTH, numbered
        100-199") but that its copy of the list doesn't have yet: courses newer
        than the copy. Only when every test of the rule can be read and every
        current course of the copy passes it, so a rule read wrongly adds nothing.
        A course whose own entry keeps it out of a major or minor ("Does NOT
        count towards UD Comm major requirements") isn't added."""
        structure = course_set.get("structure")
        if not course_set["courses"] or not structure:
            return []
        facts = lambda code: self.facts.get(code) or {}
        if any(admits(code, structure, facts(code)) is not True for code in listed):
            return []
        return sorted((code for code in self.active if code not in listed and not facts(code).get("not_for_major")
                       and admits(code, structure, facts(code))), key=sort_key)

    def impossible_set(self, structure):
        """Two lists of the catalog ("Feminist Studies Electives") say a course
        must be FEMST 120 *and* FEMST 121 *and* ..., which no course is, so the
        catalog's copy is empty. Such parts, each with its own subject and
        number, are read as "any of these"."""
        parts = structure.get("rules") or []
        names_courses = [{"subjectCode", "courseNumber"} <= {test.get("name") for test in part.get("rules") or []}
                         for part in parts]
        if structure.get("condition") != "all" or len(parts) < 2 or not all(names_courses):
            return []
        return [code for code in self.active if any(all(passes(code, test) for test in part["rules"]) for part in parts)]

    # --------------------------------------------------------------- rules
    def rule(self, rule):
        """One catalog rule -> one of our requirement nodes."""
        condition = rule.get("condition")
        value = rule.get("value") if isinstance(rule.get("value"), dict) else {}
        count = rule.get("restriction")
        units = rule.get("credits")

        if rule.get("subRules") is not None:
            items = [self.rule(sub) for sub in rule["subRules"]]
            if condition == "anyOf":
                node = {"type": "choose", "count": count or 1, "items": items}
            else:
                node = {"type": "all", "items": items}
        elif condition == "freeformText":
            text = rule.get("value") if isinstance(rule.get("value"), str) else ""
            node = {"type": "text", "text": text or clean_text(rule.get("description"))}
        elif value.get("condition") in ("none", None):
            words = clean_text(rule.get("description")) or "See the catalog."
            node = {"type": "text", "text": words}
            if condition == "minimumCredits" and units and re.search(r"\bapproved\b", rule.get("notes") or ""):
                # "Earn at least 8 units from the following", "See the department
                # for a list of approved courses": the list isn't in the catalog,
                # but the units are. An open list, filled with slots.
                node = {"type": "units", "units": units, "open": True, "items": [
                    {"type": "text", "text": "At least %s units from the department's list, which isn't in the catalog." % units}]}
        else:
            items = self.value_items(value)
            if condition == "completedAllOf" and whole_list(items):
                node = self.list_rule(items, rule)
            elif condition == "completedAllOf":
                node = {"type": "all", "items": items}
            elif condition == "completedAnyOf" and whole_list(items) and total_asked(rule):
                node = self.list_rule(items, rule)
            elif condition == "completedAnyOf":
                node = {"type": "choose", "count": 1, "items": items}
            elif condition == "completedAtLeastXOf":
                node = {"type": "choose", "count": count or 1, "items": items}
            elif condition == "minimumCredits":
                node = {"type": "units", "units": units, "items": items}
                if count:
                    node["count"] = count
            elif condition == "completeVariableCoursesAndVariableCredits":
                node = {"type": "choose", "count": rule.get("minCourses") or 1,
                        "units": rule.get("minCredits"), "items": items}
            else:
                node = {"type": "text", "text": "Unrecognized rule type: %s" % condition}

        # "4 of" a single "any one of these 38" entry means 4 of the 38: the
        # list is unwrapped, or no plan could ever show the rule met.
        if node["type"] == "choose" and (node.get("count") or 1) > 1:
            inner = [i for i in node["items"] if i["type"] != "text"]
            if len(inner) == 1 and inner[0]["type"] == "choose" and inner[0].get("count", 1) == 1:
                node["items"] = inner[0]["items"] + [i for i in node["items"] if i["type"] == "text"]

        # Units on an all/choose node (e.g. "anyOf ... credits: 40") are kept as a note.
        if units and node["type"] in ("all", "choose") and "units" not in node:
            node["units"] = units

        # "6 quarters at 3-4 units per quarter" beside one course (music
        # lessons): the course is taken again each quarter, so it's "6 of" it.
        quarters, _ = quarters_asked(clean_text(rule.get("notes")))
        if quarters and node["type"] in ("all", "choose") and [i["type"] for i in node["items"]] == ["course"]:
            node["type"] = "choose"
            node["count"] = quarters

        # (A long list under "complete all of" is a choice only after its hand fix.)
        if rule.get("subRules") is None and (node["type"] in ("choose", "units") or
                                             node["type"] == "all" and rule.get("id") in self.made_choices):
            listed = {course.get("code") for course in walk(node)}
            node["items"] += [self.course(code) for code in self.lettered_topics(rule.get("notes")) if code not in listed]

        rule_id = rule.get("id")
        if rule_id:
            node["catalog_rule_id"] = rule_id
        for key, field in (("label", "name"), ("description", "description"), ("notes", "notes")):
            text = clean_text(rule.get(field)) if field != "name" else (rule.get(field) or "").strip()
            if text:
                node[key] = text
        return node

    def lettered_topics(self, notes):
        """The current courses of each note line that only names a topics series:
        "- ENGL 101AA-ZZ" is every lettered ENGL 101 (101ML, 101S), and
        "- HIST 168B-ZZ" each from 168B on. The catalog's list leaves them out."""
        codes = []
        for line in clean_text(notes).split("\n"):
            series = re.match(r"(?:- )?([A-Z][A-Z &]*?) ?(\d+)([A-Z]{1,2})-ZZ(?: \([Mm]ax of \d+ units\))?$", line)
            if not series:
                continue
            subject, number, first = series.groups()
            letters = re.compile(re.escape(subject + " " + number) + "([A-Z]{1,2})$")
            found = [(letters.match(code), code) for code in sorted(self.active, key=sort_key)]
            codes += [code for match, code in found if match and match.group(1) >= first[:1]]
        return codes

    def list_rule(self, items, rule):
        """A catalog list under "complete all of" ("Upper Division Music - All",
        90 courses) can't mean every course on it. The rule's words say how many:
          "Five courses from full Anthropology curriculum"   -> choose 5
          "Electives ... to bring the total UD units to at least 71"
                -> units from the list: 71 minus what the rest of the section
                   asks for (worked out in fill_totals, once the section is built)
        With neither, it asks for one course and says the catalog gives no number."""
        words = " ".join(clean_text(rule.get(k)) or "" for k in ("name", "description"))
        count = re.search(r"\b(%s|\d+)\s+(?:upper[- ]division\s+)?(?:courses|classes)\b" % "|".join(NUMBER_WORDS),
                          words, flags=re.IGNORECASE)
        total = total_asked(rule)
        if count:
            word = count.group(1).lower()
            return {"type": "choose", "count": NUMBER_WORDS.get(word) or int(word), "items": items}
        if total:
            return {"type": "units", "units": None, "to_total": total, "items": items}
        return {"type": "choose", "count": 1, "items": items,
                "list_note": "The catalog lists these courses without saying how many to take; ask the department."}

    def fill_totals(self, sections):
        """Units for "to bring the total to N units" lists: N minus the fewest
        units the section's other requirements can be met with."""
        for section in sections:
            top = section["requirement"]
            parts = top["items"] if top["type"] == "all" else [top]
            for node in parts:
                if "to_total" not in node:
                    continue
                others = sum(self.fewest_units(other) for other in parts if other is not node)
                needed = max(4, node["to_total"] - others)
                node["units"] = int(needed) if float(needed).is_integer() else needed
                others = int(others) if float(others).is_integer() else others
                note = ("The catalog: electives to bring the total to %d units. The rest of this section "
                        "comes to at least %g units, so this list needs %g (less if your courses there have more units)." % (node["to_total"], others, node["units"]))
                node["list_note"] = note
                del node["to_total"]

    def fewest_units(self, node):
        kind = node.get("type")
        if kind == "course":
            return self.units.get(node.get("code"), 4)
        if kind == "all":
            return sum(self.fewest_units(i) for i in node["items"])
        if kind == "units":
            return node.get("units") or 0
        if kind == "choose":
            # (A retired course has no units on record: the others say what the list asks.)
            items = [i for i in node["items"] if i.get("type") != "text"]
            known = [i for i in items if i.get("type") != "course" or i.get("code") in self.units]
            options = sorted(self.fewest_units(i) for i in known or items)
            count = node.get("count") or 1
            if options and count > len(options):
                # (More than the list has: its courses are taken again.)
                return count * (quarters_asked(node.get("notes"))[1] or options[0])
            return sum(options[:count])
        return 0

    # ------------------------------------------------------------ program
    def program(self, program):
        sections = []
        narrative = []
        for section in (program.get("requisites") or {}).get("requisitesSimple") or []:
            if section.get("type") == "Narrative Text" or not section.get("rules"):
                text = clean_text(section.get("notes"))
                if text:
                    narrative.append(text)
                continue
            requirement = {"type": "all", "items": [self.rule(r) for r in section["rules"]]}
            if len(requirement["items"]) == 1:
                requirement = requirement["items"][0]
            entry = {"name": (section.get("name") or "").strip(), "requirement": requirement}
            notes = clean_text(section.get("notes"))
            if notes:
                entry["notes"] = notes
            sections.append(entry)

        self.fill_totals(sections)
        result = {
            "id": program["programGroupId"],
            "name": program["name"],
            "type": program["type"],
            "kind": program_kind(program),
            "departments": program.get("departments") or [],
            "catalog_year": catalog_year(program.get("effectiveStartDate")),
            "source": "https://catalog.ucsb.edu/programs/" + program["programGroupId"],
            "narrative": narrative,
            "sections": sections,
        }
        self.apply_overrides(result)
        for section in result["sections"]:
            merge_list_notes(section["requirement"])
        result["courses"] = course_summary(result)
        return result

    # ----------------------------------------------------------- overrides
    def apply_overrides(self, result):
        fix = self.overrides.get(result["id"])
        if not fix:
            return
        result["overrides_applied"] = []

        for rule_id, addition in (fix.get("add") or {}).items():
            node = find_rule(result, rule_id)
            if node is None:
                print("WARNING: %s: override rule %s not found; catalog changed?" % (result["id"], rule_id))
                continue
            existing = {item.get("code") for item in node["items"]}
            for code in addition["courses"]:
                if code not in existing:
                    item = self.course(code)
                    item["added_by_override"] = True
                    node["items"].append(item)
            result["overrides_applied"].append(addition["why"])

        exclude = fix.get("exclude")
        if exclude:
            drop = set(exclude["courses"])
            remove_courses(result, drop)
            result["overrides_applied"].append(exclude["why"])

        # "choose": groups the catalog lists as all required, but students
        # take only one of (Computer Engineering's two capstone sequences).
        # The groups are taken out of the rule and put back as one
        # "choose 1" of them, so the map shows "one of" and the planner
        # schedules one.
        # "count": a rule the catalog marks "complete all" over a list nobody
        # takes whole; it becomes "choose N", with the reason as a note.
        for rule_id, change in (fix.get("count") or {}).items():
            node = find_rule(result, rule_id)
            if node is None:
                print("WARNING: %s: override rule %s not found; catalog changed?" % (result["id"], rule_id))
                continue
            node["type"] = "choose"
            node["count"] = change["count"]
            node["notes"] = ((node.get("notes") or "") + " " + change["note"]).strip()
            result["overrides_applied"].append(change["why"])

        for rule_id, choice in (fix.get("choose") or {}).items():
            node = find_rule(result, rule_id)
            wanted = [sorted(group) for group in choice["groups"]]
            found = [item for item in (node or {}).get("items", [])
                     if sorted(c.get("code") for c in item.get("items", [item])) in wanted]
            if node is None or len(found) != len(wanted):
                print("WARNING: %s: override rule %s or its groups not found; catalog changed?" % (result["id"], rule_id))
                continue
            node["items"] = [item for item in node["items"] if item not in found]
            node["items"].append({"type": "choose", "count": 1, "items": found,
                                  "label": choice.get("label", ""), "added_by_override": True})
            result["overrides_applied"].append(choice["why"])

        # "change": a rule whose words ask for more than its structure says
        # ("40 units, with at least one course from three subfields"). Its
        # "node" gives the new type, count, units, limits or items (see
        # written_node). What it leaves out (label, notes, items) stays as the
        # catalog has it; a "note" goes after the catalog's own notes.
        for rule_id, change in (fix.get("change") or {}).items():
            try:
                self.change_rule(result, rule_id, change["node"], change.get("note"))
                result["overrides_applied"].append(change["why"])
            except LookupError as missing:
                print("WARNING: %s: override rule %s: %s not found; catalog changed?" % (result["id"], rule_id, missing.args[0]))

        # "one_of_sections": sections the catalog lists one after the other,
        # though a student takes only one of them ("Concentration I" and
        # "Concentration II"). They become one section, "one of" the two.
        choice = fix.get("one_of_sections")
        if choice:
            parts = [s for s in result["sections"] if s["name"] in choice["sections"]]
            if len(parts) != len(choice["sections"]):
                print("WARNING: %s: override sections %s not found; catalog changed?" % (result["id"], choice["sections"]))
                return
            place = result["sections"].index(parts[0])
            result["sections"] = [s for s in result["sections"] if s not in parts]
            result["sections"].insert(place, {"name": choice["name"], "requirement": {
                "type": "choose", "count": 1, "added_by_override": True,
                "items": [section_as_option(part) for part in parts]}})
            result["overrides_applied"].append(choice["why"])

    def change_rule(self, result, rule_id, written, note=None):
        node = rule_or_error(result, rule_id)
        new = self.written_node(result, written)
        if "type" in new:
            node.pop("count", None)
            node.pop("units", None)
            node.pop("text", None)
        node.update(new)
        if note or "units" in written or "count" in written:
            # (The number was worked out by hand, not in fill_totals.)
            node.pop("list_note", None)
        if note:
            node["notes"] = ((node.get("notes") or "") + " " + note).strip()
        # A limit names courses of its own list only.
        for part in walk(node):
            own = {course.get("code") for course in walk(part) if course["type"] == "course"}
            for limit in part.get("limits") or []:
                limit["codes"] = [code for code in limit["codes"] if code in own]

    def written_node(self, result, written):
        """A node written by hand for a "change" -> one of our nodes. Its
        "items" may hold nodes and:
            "ECON 1"                      a course, by its code
            {"rule": "D3Anbiq6"}          the catalog's rule with that id; with a "count"
                                          or a "label" too, that is changed in it
            {"items_of": "D3Anbiq6"}      that rule's own items
            {"courses_of": ["D3Anbiq6"]}  every course of those rules, in one flat list
            {"numbered": "EEMB 185-199"}  the EEMB courses with those numbers, current
                                          or named somewhere in this program;
                                          "COMM 175" is COMM 175 and COMM 175AA-ZZ
        A limit's "codes" may hold courses, "courses_of" and "numbered"."""
        node = dict(written)
        if "items" in written:
            node["items"] = []
            for item in written["items"]:
                if isinstance(item, str) or "courses_of" in item or "numbered" in item:
                    listed = {course.get("code") for course in node["items"]}
                    node["items"] += [self.course(code) for code in self.written_codes(result, [item]) if code not in listed]
                elif "items_of" in item:
                    node["items"] += copy.deepcopy(rule_or_error(result, item["items_of"])["items"])
                elif "rule" in item:
                    changes = {key: value for key, value in item.items() if key != "rule"}
                    node["items"].append(dict(copy.deepcopy(rule_or_error(result, item["rule"])), **changes))
                else:
                    node["items"].append(self.written_node(result, item))
        if "limits" in written:
            node["limits"] = [dict(limit, codes=self.written_codes(result, limit["codes"])) for limit in written["limits"]]
        return node

    def written_codes(self, result, written):
        """The course codes that a written list stands for, each once."""
        codes = []
        for item in written:
            if isinstance(item, str):
                codes.append(item)
            elif "numbered" in item:
                codes += self.numbered(result, item["numbered"])
            else:
                for rule_id in item["courses_of"]:
                    codes += [node["code"] for node in walk(rule_or_error(result, rule_id)) if node.get("code")]
        return list(dict.fromkeys(codes))

    def numbered(self, result, words):
        """"EEMB 185-199" or "COMM 175" -> the courses with those numbers,
        whatever letters follow the number. A retired course that the
        program still lists elsewhere is one of them (students have taken it);
        a course the program leaves out ("exclude") isn't."""
        subject, first, last = re.match(r"(.+) (\d+)(?:-(\d+))?$", words).groups()
        named = {node["code"] for section in result["sections"] for node in walk(section["requirement"]) if node.get("code")}
        left_out = (self.overrides[result["id"]].get("exclude") or {}).get("courses", [])
        return [code for code in sorted((named | set(self.active)).difference(left_out), key=sort_key)
                if sort_key(code)[0] == subject and int(first) <= sort_key(code)[1] <= int(last or first)]


# =========================================================================
# Small helpers
# =========================================================================

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}


def lists_used(written):
    """The ids of the catalog rules whose lists a hand-written node uses."""
    if isinstance(written, list):
        return [rule_id for part in written for rule_id in lists_used(part)]
    if not isinstance(written, dict):
        return []
    named = [written["items_of"]] if "items_of" in written else written.get("courses_of", [])
    return named + lists_used(written.get("items", []))


def passes(code, test):
    """Does "FEMST 151AA" pass one test of a catalog list, such as
    "courseNumber contains 151" or "courseNumber greaterThan 160"?"""
    subject, number = code.rsplit(" ", 1)
    value = str(test["value"]).upper()
    if test["name"] == "subjectCode":
        return subject == value
    if test["type"] == "is":
        return number == value
    if test["type"] == "contains":
        return value in number
    if test["type"] == "doesNotContain":
        return value not in number
    if test["type"] == "greaterThan":
        return sort_key(code)[1] > int(value)
    if test["type"] == "lessThan":
        return sort_key(code)[1] < int(value)
    raise ValueError("a list test we don't know: %s" % test)


# A course's own entry that keeps it out of a major or minor: "Does NOT count
# towards UD Comm major requirements", "will not be applied to the Comparative
# Literature major or minor requirements", "cannot be used to satisfy any
# economics major requirements", "May not be applied toward the major".
NOT_FOR_MAJOR = re.compile(r"\b(?:not|n't|never|cannot)\b[^.;]{0,40}?\b(?:count|counts|apply|applied|applicable|use|used|"
                           r"satisfy|fulfill|credit)\b[^.;]{0,80}?\b(?:major|minor)s?\b", re.I)


def not_for_major(course):
    """Does the course's own entry (comments or description) say it doesn't
    count toward a major or minor?"""
    return bool(NOT_FOR_MAJOR.search("%s %s" % (course.get("comments") or "", course.get("description") or "")))


def admits(code, structure, facts):
    """Does a catalog list's rule take this current course? True, False, or
    None when the rule has a test we can't read. "facts" are the course's
    "departments" and "college". A test of "hibernateTerm" (courses not taught
    for a while) passes: our course list has only courses that aren't
    hibernating (fetch.py asks for those)."""
    if "rules" in structure:
        results = [admits(code, part, facts) for part in structure["rules"]]
        if None in results:
            return None
        return all(results) if structure.get("condition") == "all" else any(results)
    name, kind, value = structure.get("name"), structure.get("type"), structure.get("value")
    subject, number = code.rsplit(" ", 1)
    if name == "hibernateTerm":
        return True
    if name == "subjectCode" and kind in ("is", "contains"):
        return subject == str(value) if kind == "is" else str(value) in subject
    if name == "courseNumber" and kind == "isNot":
        return number != str(value).upper()
    if name == "courseNumber" and kind in ("is", "contains", "doesNotContain", "greaterThan", "lessThan"):
        return passes(code, structure)
    if name == "departments" and kind == "is":
        return bool(set(value if isinstance(value, list) else [value]) & set(facts.get("departments") or []))
    if name == "code" and kind == "is":
        return code.replace(" ", "") == str(value).replace(" ", "")
    if name == "collegeCode" and kind == "is":
        return facts.get("college") == value
    return None


def total_asked(rule):
    """The 71 of "Electives ... to bring the total UD units to at least 71", or None."""
    words = " ".join(clean_text(rule.get(k)) or "" for k in ("name", "description"))
    found = re.search(r"\b(?:bring|total)\b[^.]*?\bto\s+(?:at least\s+)?(\d+)\b", words, flags=re.IGNORECASE)
    return int(found.group(1)) if found else None


def quarters_asked(notes):
    """"6 quarters at 3-4 units per quarter" -> (6, 3): how many quarters, and
    the fewest units of each. "6 quarters" -> (6, None). "Up to 6 quarters"
    asks for no number, so it's (None, None), as are other notes."""
    found = re.match(r"(\d+|%s) quarters?(?: at (\d+)(?:-\d+)? units per quarter)?\.?$" % "|".join(NUMBER_WORDS),
                     (notes or "").strip(), flags=re.IGNORECASE)
    if not found:
        return None, None
    word, units = found.group(1).lower(), found.group(2)
    return NUMBER_WORDS.get(word) or int(word), int(units) if units else None


def merge_list_notes(node):
    """Put a list rule's explanation after the catalog's own notes."""
    if node.get("list_note"):
        before = (node.get("notes") or "").strip()
        if before and not before.endswith((".", "!", "?")):
            before += "."
        node["notes"] = (before + " " + node.pop("list_note")).strip()
    for item in node.get("items") or []:
        merge_list_notes(item)


def whole_list(items):
    """Is this a whole catalog list (six or more courses from a named list)?"""
    return sum(1 for i in items if i.get("from_list")) >= 6


def sort_key(code):
    """'MATH 3A' before 'MATH 108A' (number order, not text order)."""
    match = re.match(r"^(.*?)\s*(\d+)(.*)$", code)
    if not match:
        return (code, 0, "")
    return (match.group(1), int(match.group(2)), match.group(3))


def catalog_year(date):
    """'2026-09-20' -> '2026-27'."""
    if not date:
        return ""
    year = int(date[:4])
    if int(date[5:7]) < 7:
        year -= 1
    return "%d-%02d" % (year, (year + 1) % 100)


def walk(node):
    """Every node in a requirement tree, parents first."""
    yield node
    for item in node.get("items", []):
        yield from walk(item)


def find_rule(result, rule_id):
    for section in result["sections"]:
        for node in walk(section["requirement"]):
            if node.get("catalog_rule_id") == rule_id:
                return node
    return None


def rule_or_error(result, rule_id):
    rule = find_rule(result, rule_id)
    if rule is None:
        raise LookupError(rule_id)
    return rule


def section_as_option(section):
    """A whole section as one option of a "one of": its name becomes the
    option's label, and its notes stay with it."""
    option = dict(section["requirement"], label=section["name"])
    notes = [words for words in (section.get("notes"), option.get("notes")) if words]
    if notes:
        option["notes"] = "\n".join(notes)
    return option


def remove_courses(result, codes):
    def prune(node):
        if "items" in node:
            node["items"] = [i for i in node["items"] if not (i["type"] == "course" and i.get("code") in codes)]
            for item in node["items"]:
                prune(item)
    for section in result["sections"]:
        prune(section["requirement"])


def course_summary(result):
    """Every course mentioned anywhere in the major, once, with the section it's in."""
    seen = {}
    for section in result["sections"]:
        for node in walk(section["requirement"]):
            if node["type"] != "course":
                continue
            key = node.get("code") or node.get("catalog_id")
            if key not in seen:
                seen[key] = {"code": node.get("code"), "status": node["status"], "section": section["name"]}
                if node["status"] == "unresolved":
                    seen[key]["catalog_id"] = node["catalog_id"]
    return sorted(seen.values(), key=lambda c: sort_key(c["code"] or ""))


def department_name(codes, names):
    """The program's department, by name, for grouping the site's list:
    ["ECE"] -> "Electrical & Computer Engineering". The first one listed, if
    a program belongs to several."""
    for code in codes:
        if names.get(code):
            return names[code]
    return "Other programs"


def program_kind(program):
    """"major" for a bachelor's degree, "minor" for a minor."""
    return "minor" if program.get("type") == "Minor" else "major"


def file_name(name):
    """'Economics - BA ' -> 'economics-ba.json'."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") + ".json"


# =========================================================================

def main():
    sys.stdout.reconfigure(errors="replace")
    with open("data/raw_programs.json", encoding="utf-8") as f:
        data = json.load(f)
    with open("data/raw_courses.json", encoding="utf-8") as f:
        courses = with_extra_courses(json.load(f)["courses"])
    active = {c["code"] for c in courses}
    units = {}
    for c in courses:
        numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(c.get("units") or ""))]
        if numbers:
            units[c["code"]] = min(numbers)
    with open("data/program_overrides.json", encoding="utf-8") as f:
        overrides = json.load(f)["programs"]

    facts = {c["code"]: {"departments": c.get("departments") or [], "college": c.get("college"),
                         "not_for_major": not_for_major(c)} for c in courses}
    converter = Converter(data, active, overrides, units, facts)
    dept_names = data.get("department_names") or {}
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    undergrad = [p for p in data["programs"]
                 if "Bachelor" in (p.get("type") or "") or p.get("type") == "Minor"]
    current = [p for p in undergrad if p.get("status") != "Inactive"]
    retired = len(undergrad) - len(current)
    # A name could appear twice under different program codes (an old and a
    # new code); those files get the code added so neither overwrites the other.
    name_counts = {}
    for program in current:
        name_counts[program["name"]] = name_counts.get(program["name"], 0) + 1

    # Start clean, so files for programs that were retired since the last
    # run don't linger.
    for old in os.listdir(OUTPUT_DIR):
        if old.endswith(".json"):
            os.remove(os.path.join(OUTPUT_DIR, old))

    index = []
    for program in current:
        result = converter.program(program)
        if name_counts[program["name"]] > 1:
            name_for_file = result["name"] + " " + result["id"]
        else:
            name_for_file = result["name"]
        has_rules = bool(result["sections"])
        statuses = [c["status"] for c in result["courses"]]
        entry = {
            "id": result["id"],
            "name": result["name"],
            "kind": result["kind"],
            "department": department_name(result["departments"], dept_names),
            "file": file_name(name_for_file),
            "source": result["source"],
            "structured": has_rules,
            "courses": len(statuses),
            "inactive": statuses.count("inactive"),
            "unresolved": statuses.count("unresolved"),
        }
        index.append(entry)
        if has_rules:
            with open(os.path.join(OUTPUT_DIR, entry["file"]), "w", encoding="utf-8") as f:
                json.dump(result, f, indent=1, ensure_ascii=False)

    index.sort(key=lambda e: e["name"])
    with open(os.path.join(OUTPUT_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"catalog_id": data["catalog_id"], "fetched_at": data["fetched_at"], "majors": index},
                  f, indent=1, ensure_ascii=False)

    structured = [e for e in index if e["structured"]]
    for kind in ("major", "minor"):
        of_kind = [e for e in index if e["kind"] == kind]
        print("Current %ss in catalog:          %d" % (kind, len(of_kind)))
        print("  with structured requirements:   %d  (written to data/majors/)" % sum(e["structured"] for e in of_kind))
        print("  no course list in the catalog:  %d" % sum(not e["structured"] for e in of_kind))
    print("Retired programs left out:        %d" % retired)
    print("Courses referenced:               %d" % sum(e["courses"] for e in structured))
    print("  inactive (not offered now):     %d" % sum(e["inactive"] for e in structured))
    print("  unresolved catalog IDs:         %d" % sum(e["unresolved"] for e in structured))


if __name__ == "__main__":
    main()
