"""
build_majors.py (UC Berkeley): one file per bachelor's degree and minor.

    python pipeline/campuses/ucb/build_majors.py

Reads   data/ucb/raw/programs.json        (from fetch_programs.py)
        data/ucb/raw_courses.json         (from extract.py)
        data/ucb/program_overrides.json   hand corrections, as UCSB's (optional)
Writes  data/ucb/programs/<name>.json     e.g. computer-science-ba.json
        data/ucb/programs/index.json

Berkeley's catalog runs on Coursedog, like UCSB's, and stores requirements as
the same structured rules, so the conversion is UCSB's (pipeline/build_majors.py,
its Converter). What differs:

- Which programs: Berkeley's records hold every plan the registrar has
  (graduate degrees, certificates, retired plans under short names like
  "Afr Amer Stds-Humanities"). Kept: current bachelor's degrees and minors
  whose catalog page lists requirements.
- Names: Berkeley names a program once for every degree ("Computer Science"
  is a BA and a PhD), so the degree is added: "Computer Science - BA".
- Each program's page: undergraduate.catalog.berkeley.edu/programs/<id>.
- Only the major's own sections: the UC, campus and college requirements
  (writing, American History, breadth) are left to the program's page.
"""

import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

import build_majors as shared   # noqa: E402  (pipeline/build_majors.py)

PROGRAMS = os.path.join("data", "ucb", "raw", "programs.json")
COURSES = os.path.join("data", "ucb", "raw_courses.json")
RAW_COURSES = os.path.join("data", "ucb", "raw", "courses.json")
OLD_IDS = os.path.join("data", "ucb", "old_course_ids.json")          # retired ids, mapped by hand
OVERRIDES = os.path.join("data", "ucb", "program_overrides.json")
TRANSLATED = os.path.join("data", "ucb", "majors_translated.json")   # hand translations of text rules, by rule id
PROSE_OUT = os.path.join("data", "ucb", "majors_prose.json")         # text rules still to translate
OUTPUT_DIR = os.path.join("data", "ucb", "programs")
SITE = "https://undergraduate.catalog.berkeley.edu"

DEGREE_SHORT = {"Bachelor of Arts": "BA", "Bachelor of Science": "BS", "BA/BS": "BA/BS"}


def is_undergraduate(program):
    return (program.get("classification") == "Bachelor's Degree" or (program.get("degree") or "").startswith("Bachelor")
            or program.get("type") == "Minor") and not (program.get("degree") or "").startswith(("Master", "Doctor"))


def display_name(program):
    """"Computer Science" + "Bachelor of Arts" -> "Computer Science - BA"; a minor -> "… - Minor"."""
    name = re.sub(r"\s+", " ", program["name"]).strip()
    if program.get("type") == "Minor":
        return name + " - Minor"
    degree = DEGREE_SHORT.get(program.get("degree") or "")
    return name + " - " + degree if degree else name


NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "any": 1}
HEADER = re.compile(r"^(?:Complete|Earn|Select)\s+(?:at\s+least\s+)?(?P<n>\d+|" + "|".join(NUMBER_WORDS) + r")"
                    r"(?:\s+(?P<units>units|credits))?(?:\s+(?:courses|course))?\s+(?:of|from)(?:\s+the\s+following(?:\s+courses)?)?\s*:\s*",
                    re.IGNORECASE)
ANY_RANGE = re.compile(r"^(?:Any\s+(?:(?P<min>\d+)(?:\+|-unit|\+\s*unit)\s*(?:units?\s+)?)?)?(?P<subject>[A-Z][A-Z&]+)\s+"
                       r"(?:courses\s+numbered\s+)?(?P<lo>[A-Z]{0,2}\d+[A-Z]*)\s*-\s*(?P<hi>[A-Z]{0,2}\d+[A-Z]*)"
                       r"(?:\s+level)?(?:\s+courses?)?(?:,?\s+(?:not\s+including|excluding)\s+(?P<except>[^.]+))?\.?$")
COURSE_LINE = re.compile(r"^(?P<subject>[A-Z][A-Z&]+)\s+(?P<number>[A-Z]{0,2}\d+[A-Z]*)$")
EXCLUDED = re.compile(r"^(?P<subjects>[A-Z][A-Z&]+(?:,\s*(?:and\s+)?[A-Z][A-Z&]+)*(?:,?\s+and\s+[A-Z][A-Z&]+)?)\s+"
                      r"(?P<numbers>[A-Z]{0,2}\d+[A-Z]*(?:(?:,\s*|\s+and\s+|,\s+and\s+)[A-Z]{0,2}\d+[A-Z]*)*)\s+(?:is|are)\s+excluded\.?$")


SUBJECT_WORDS = None


def number_list(line, catalog):
    """"CHMENG 143, 148, 170A" or "Anthropology 1, C100, C103" -> the codes;
    None unless every number names a course of that subject. Notes in
    brackets and a "+" ("12B+") are dropped; "1A and 1AL (must take both)"
    lists both courses."""
    global SUBJECT_WORDS
    if SUBJECT_WORDS is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("ucb_prereqs", os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_prereqs.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        SUBJECT_WORDS = {k.lower(): v for k, v in module.SUBJECT_NAMES.items()}
    text = re.sub(r"\([^)]*\)", " ", line).replace("+", " ").rstrip(";. ")
    found = re.match(r"^(?P<subject>[A-Za-z][A-Za-z& ]*?)\s+(?P<numbers>[A-Z]{0,2}\d+[A-Z]*(?:\s*(?:,|and|or|/)\s*[A-Z]{0,2}\d+[A-Z]*)*)$",
                     re.sub(r"\s+", " ", text).strip())
    if not found:
        return None
    words = found.group("subject").strip()
    subject = words if any(i["subject"] == words for i in catalog.values()) else SUBJECT_WORDS.get(words.lower())
    if not subject:
        return None
    numbers = re.findall(r"[A-Z]{0,2}\d+[A-Z]*", found.group("numbers"))
    codes = [subject + " " + n for n in numbers]
    # (Graduate courses, 200 and up, aren't in the undergraduate list; they're left out.)
    codes = [c for c in codes if int(re.search(r"\d+", c.rsplit(" ", 1)[1]).group(0)) < 200]
    # (A course no longer in the catalog is left out, as long as most are there.)
    known = [c for c in codes if c in catalog]
    if not known or len(known) * 2 < len(codes):
        return None
    return known


def translated(text, catalog):
    """A rule the catalog writes as a list ("Complete at least 4 of:", then
    "- Any 3+ unit AFRICAM 100-196 level course" or "- BANGLA 101A" lines)
    -> a choose or units node over the courses it names; None if any line
    isn't one of those shapes (those wait for a hand translation)."""
    header = HEADER.match(text.strip())
    if not header:
        return None
    lines = [l.strip() for l in re.split(r"\n|(?<=:)\s*-\s+|\s+-\s+(?=[A-Z])", text[header.end():]) if l.strip()]
    lines = [l[1:].strip() if l.startswith("-") else l for l in lines]
    codes, skip = [], set()
    for line in lines:
        # (Spellings of the same thing: "100–191-level", "(excluding …)", "3+ Unit".)
        line = re.sub(r"\s*\((excluding|not including)\s+([^)]*)\)", r", \1 \2", line.replace("–", "-"))
        line = re.sub(r"(\d)-level\b", r"\1 level", re.sub(r"\bUnit\b", "unit", line))
        excluded = EXCLUDED.match(line)
        if excluded:
            subjects = re.split(r",\s*(?:and\s+)?|\s+and\s+", excluded.group("subjects"))
            numbers = re.split(r",\s*(?:and\s+)?|\s+and\s+", excluded.group("numbers"))
            skip |= {s.strip() + " " + n.strip() for s in subjects for n in numbers}
            continue
        ranged = ANY_RANGE.match(line)
        if ranged:
            lo, hi = (int(re.search(r"\d+", ranged.group(x)).group(0)) for x in ("lo", "hi"))
            least = float(ranged.group("min") or 0)
            left_out = set()
            if ranged.group("except"):
                for number in re.findall(r"[A-Z]{0,2}\d+[A-Z]*", ranged.group("except")):
                    left_out.add(ranged.group("subject") + " " + number)
                # ("not including … or any Pass/Fail course": courses graded P/NP only.)
                if re.search(r"(?i)pass/fail", ranged.group("except")):
                    left_out |= {c for c, i in catalog.items() if i["subject"] == ranged.group("subject")
                                 and re.search(r"(?i)\bpass/(?:no\s*pass|not\s*pass|fail)\b", i.get("description") or "")
                                 and not re.search(r"(?i)letter", i.get("description") or "")}
            for code, info in sorted(catalog.items(), key=lambda kv: shared.sort_key(kv[0])):
                if info["subject"] != ranged.group("subject"):
                    continue
                digits = int(re.search(r"\d+", info["number"]).group(0))
                most = max([float(x) for x in re.findall(r"\d+(?:\.\d+)?", info.get("units") or "")] or [4])
                if lo <= digits <= hi and most >= least and code not in left_out:
                    codes.append(code)
            continue
        course = COURSE_LINE.match(line)
        if course:
            codes.append(course.group("subject") + " " + course.group("number"))
            continue
        listed = number_list(line, catalog)
        if listed:
            codes.extend(listed)
            continue
        # (A line of policy with no course in it, "Pass/Fail courses will not be accepted", is kept in the notes.)
        if not re.search(r"\d", line) and re.search(r"(?i)\b(?:pass/fail|letter\s+grade|not\s+be\s+accepted|approval)\b", line):
            continue
        return None
    codes = [c for c in dict.fromkeys(codes) if c not in skip]
    if not codes:
        return None
    count = NUMBER_WORDS.get(header.group("n").lower()) or int(header.group("n"))
    items = [{"type": "course", "code": c, "status": "active" if c in catalog else "inactive"} for c in codes]
    if header.group("units"):
        return {"type": "units", "units": count, "items": items}
    return {"type": "choose", "count": count, "items": items}


KEPT_KEYS = ("label", "notes", "may_share", "optional", "limits", "open", "min_units", "weight")


def digits_of(code):
    """"COMPSCI C100" -> 100, "MATH H54" -> 54 (the number, for ranges)."""
    found = re.search(r"\d+", code.rsplit(" ", 1)[-1])
    return int(found.group(0)) if found else -1


def resolved(node, catalog):
    """A hand translation (data/ucb/majors_translated.json) made ready for the
    planner: each course gets its status, and the shorthand items ("range",
    "any") become the courses they stand for. Graduate courses (200 and up)
    can't be planned here, so they're left out of lists."""
    kind = node.get("type")
    if kind == "course":
        code = re.sub(r"\s+", " ", (node.get("code") or "").strip())
        out = {"type": "course", "code": code, "status": "active" if code in catalog else "inactive"}
        if node.get("weight"):
            out["weight"] = node["weight"]
        return out
    if kind == "text":
        return {k: v for k, v in node.items() if k in ("type", "text", "optional", "label", "notes")}
    if kind in ("range", "any"):
        if kind == "any":
            low, high = {"lower": (1, 99), "upper": (100, 199)}.get(node.get("level"), (1, 199))
        else:
            low, high = node.get("from", 0), node.get("to", -1)
        skip = set(node.get("except") or [])
        codes = [c for c, info in catalog.items() if info["subject"] == node.get("subject")
                 and low <= digits_of(c) <= high and digits_of(c) < 200 and c not in skip]
        codes.sort(key=shared.sort_key)
        return {"type": "choose", "count": 1, "expanded_from": kind,
                "items": [{"type": "course", "code": c, "status": "active"} for c in codes]}
    items = []
    for item in node.get("items") or []:
        made = resolved(item, catalog)
        # (A course list inside a choice joins that choice; a graduate course is dropped.)
        if made.get("expanded_from") and kind in ("choose", "units"):
            items.extend(made["items"])
        elif made.get("type") == "course" and digits_of(made["code"]) >= 200:
            continue
        else:
            made.pop("expanded_from", None)
            items.append(made)
    out = {"type": kind, "items": items}
    if kind == "choose":
        out["count"] = node.get("count", 1)
    if kind == "units":
        out["units"] = node.get("units", 0)
    for key in KEPT_KEYS:
        if node.get(key):
            out[key] = node[key]
    out.pop("expanded_from", None)
    return out


def with_translations(node, catalog, hand, misses):
    """Text rules -> nodes: a hand translation (by the rule's id) first,
    then the list shapes above; the rest stay text, listed in `misses`."""
    if not isinstance(node, dict):
        return node
    if node.get("type") == "text":
        rule = node.get("catalog_rule_id")
        if rule and rule in hand:
            made = resolved(hand[rule]["node"], catalog)
            return dict(made, label=node.get("label") or made.get("label"),
                        notes=node.get("text"), catalog_rule_id=rule)
        made = translated(node.get("text") or "", catalog)
        if made:
            return dict(made, label=node.get("label"), notes=node.get("text"), catalog_rule_id=rule)
        misses.append(node)
        return node
    if node.get("items"):
        node = dict(node, items=[with_translations(i, catalog, hand, misses) for i in node["items"]])
    return node


SECTION_CHOICES = os.path.join("data", "ucb", "section_choices.json")


def plain_name(name):
    return re.sub(r"\s+", " ", name or "").strip()


def labelled(label, wanted):
    """True if a node's label is the one a hand fix names (the fix may give
    only the label's start: "Physics B: Option 1")."""
    have, wanted = plain_name(label).lower(), plain_name(wanted).lower()
    return bool(wanted) and (have == wanted or have.startswith(wanted))


def find_labelled(node, wanted):
    """The first node under `node` (itself included) with that label."""
    if labelled(node.get("label"), wanted):
        return node
    for item in node.get("items") or []:
        found = find_labelled(item, wanted)
        if found is not None:
            return found
    return None


def course_codes(node):
    return [n["code"] for n in shared.walk(node) if n["type"] == "course" and n.get("code")]


def with_choices_within(result, section, within, catalog):
    """Rules side by side in one section that are alternatives ("Physics:
    Option 1" / "Option 2", five geographic regions): one "choose N" of them.
    An option may be several rules together (Option 2 = Math A + Math B +
    Statistics)."""
    top = section["requirement"]
    if top.get("type") != "all":
        top = section["requirement"] = {"type": "all", "items": [top]}
    options, used = [], []
    for option in within.get("options") or [{"label": None, "items": [l]} for l in within["items"]]:
        parts = []
        for wanted in option["items"]:
            part = next((i for i in top["items"] if labelled(i.get("label"), wanted) and not any(i is u for u in used)), None)
            if part is None:
                print("WARNING: %s: rule %r not found in %r" % (result["name"], wanted, section["name"]))
                return
            parts.append(part)
            used.append(part)
        if len(parts) == 1 and not option.get("label"):
            options.append(parts[0])
        else:
            options.append({"type": "all", "items": parts, "label": option.get("label") or parts[0].get("label")})
    if "units" in within:
        # ("Any 12 units from the clusters, in any combination": the courses
        # of every option, one list.)
        codes = []
        for option in options:
            codes += [c for c in course_codes(option) if c not in codes]
        made = {"type": "units", "units": within["units"], "items": [resolved({"type": "course", "code": c}, catalog) for c in codes]}
    else:
        made = {"type": "choose", "count": within.get("count", 1), "items": options}
    made["label"] = within.get("label") or "Choose one"
    if within.get("notes"):
        made["notes"] = within["notes"]
    first = min(next(n for n, i in enumerate(top["items"]) if i is u) for u in used)
    top["items"] = [i for i in top["items"] if not any(i is u for u in used)]
    top["items"].insert(first, made)


def with_edit(result, section, edit, catalog):
    """One hand fix to one rule, found by its label: a catalog "complete all"
    over a pick-list becomes "choose N", a count that is really units
    becomes units, a range the catalog names only in words is added, and so
    on (each fix names its reason)."""
    if "item" in edit:
        # (A rule with no label: the section's Nth rule, counting from 0.)
        items = section["requirement"].get("items") or []
        node = items[edit["item"]] if edit["item"] < len(items) else None
    else:
        node = section["requirement"]
        if edit.get("inside"):
            # (A label used in several places, "Core" in each track: look
            # only under the named rule.)
            node = find_labelled(node, edit["inside"])
        if node is not None and edit.get("label"):
            node = find_labelled(node, edit["label"])
    if node is None:
        print("WARNING: %s: rule %r not found in %r" % (result["name"], edit.get("label", edit.get("item")), section["name"]))
        return
    if edit.get("text"):
        # (A rule whose list the catalog record lost: its words, uncounted.)
        for key in ("items", "count", "units", "limits", "min_units"):
            node.pop(key, None)
        node.update(type="text", text=edit["text"])
        return
    if node.get("type") == "text" and ("count" in edit or "units" in edit or edit.get("all")):
        # (A rule the catalog gives only in words, now counted: its words
        # stay as the rule's notes.)
        node["notes"] = node.pop("text", "")
        node["items"] = []
    if "count" in edit:
        node.pop("units", None)
        node.update(type="choose", count=edit["count"])
    if "units" in edit:
        node.pop("count", None)
        node.update(type="units", units=edit["units"])
    if edit.get("all"):
        node.pop("count", None)
        node.pop("units", None)
        node["type"] = "all"
    if edit.get("drop"):
        drop = set(edit["drop"])
        shared.remove_courses({"sections": [{"requirement": node}]}, drop)

        def without_empty(n):
            if n.get("items") is not None:
                n["items"] = [i for i in n["items"] if not (i["type"] in ("all", "choose", "units") and not without_empty(i))]
            return n.get("items") if n["type"] != "course" and n["type"] != "text" else True
        without_empty(node)
    if edit.get("add"):
        have = set(course_codes(node))
        made = resolved({"type": "choose", "count": 1, "items": edit["add"]}, catalog)
        node["items"] = node.get("items", []) + [i for i in made["items"] if i.get("code") not in have]
    if "remove_item" in edit:
        # (An item the catalog lists twice in one rule: once is enough, or
        # the rule could never be finished.)
        del node["items"][edit["remove_item"]]
    if edit.get("split"):
        # (One catalog rule over two sequences, "PHYSICS 5A-5C or 7A-7C":
        # one of the groups of courses.)
        groups = []
        for codes in edit["split"]:
            items = [i for i in node["items"] if set(course_codes(i)) & set(codes)]
            groups.append(items[0] if len(items) == 1 else {"type": "all", "items": items})
        node.pop("units", None)
        node.update(type="choose", count=1, items=groups)
    if edit.get("pair"):
        # (Cross-listed twins the catalog lists as two required items.)
        twins = [i for i in node["items"] if set(course_codes(i)) <= set(edit["pair"])]
        rest = [i for i in node["items"] if not any(i is t for t in twins)]
        node["items"] = rest + [{"type": "choose", "count": 1, "items": twins}]
    for key in ("limits", "min_units"):
        if key in edit:
            node[key] = edit[key]
    for key in ("optional", "may_share"):
        if edit.get(key):
            node[key] = True
    if edit.get("note"):
        node["notes"] = ((node.get("notes") or "") + " " + edit["note"]).strip()
    if node.get("type") == "choose" and node["count"] > len(node.get("items", [])):
        print("WARNING: %s: %r asks for %d of %d" % (result["name"], node.get("label"), node["count"], len(node["items"])))


def with_section_choices(result, spec, catalog=None):
    """Hand fixes from data/ucb/section_choices.json, each checked against
    the catalog page: sections the catalog lists one after another but that
    are alternatives (a concentration, an emphasis, a track) become one
    section, "choose one" of them; rules side by side that are alternatives
    become one choice ("within"); single rules get their count fixed
    ("edits")."""
    if not spec:
        return
    by_name = {}
    for section in result["sections"]:
        by_name.setdefault(plain_name(section["name"]), section)
    # (Fixes name the catalog's sections; a fix to a section merged below
    # names the merged one, and waits for it.)
    later = {"within": [], "edits": []}

    def fix_rules(by_name, kind, fixes, last):
        for fix in fixes:
            section = by_name.get(plain_name(fix["section"]))
            if section is None:
                if last:
                    print("WARNING: %s: section %r not found" % (result["name"], fix["section"]))
                else:
                    later[kind].append(fix)
                continue
            if kind == "within":
                with_choices_within(result, section, fix, catalog)
            else:
                with_edit(result, section, fix, catalog)
                if fix.get("why"):
                    result.setdefault("overrides_applied", []).append(fix["why"])

    fix_rules(by_name, "within", spec.get("within") or [], False)
    fix_rules(by_name, "edits", spec.get("edits") or [], False)
    for choice in spec.get("sections") or []:
        options = choice["options"]
        if options == "all":
            options = [{"label": plain_name(s["name"]), "sections": [s["name"]]} for s in result["sections"]]
        used, items = [], []
        for option in options:
            parts = [by_name.get(plain_name(n)) for n in option["sections"]]
            if any(p is None for p in parts):
                print("WARNING: %s: section choice %r not found; catalog changed?" % (result["name"], option["label"]))
                continue
            used += parts
            requirement = parts[0]["requirement"] if len(parts) == 1 else {"type": "all", "items": [p["requirement"] for p in parts]}
            items.append(dict(requirement, label=option["label"]) if requirement["type"] != "course" else
                         {"type": "all", "items": [requirement], "label": option["label"]})
        if not items:
            continue
        first = min(result["sections"].index(p) for p in used)
        merged = {"name": choice["label"], "requirement": {"type": "choose", "count": 1, "items": items}}
        result["sections"] = [s for s in result["sections"] if not any(s is p for p in used)]
        result["sections"].insert(min(first, len(result["sections"])), merged)
    merged_names = {plain_name(s["name"]): s for s in result["sections"]}
    fix_rules(merged_names, "within", later["within"], True)
    fix_rules(merged_names, "edits", later["edits"], True)
    for inside in spec.get("inside") or []:
        section = by_name.get(plain_name(inside["section"]))
        if section is None or section["requirement"]["type"] != "all":
            print("WARNING: %s: section %r not found or not a list" % (result["name"], inside["section"]))
            continue
        requirement = section["requirement"]
        # (Its words, "All students must choose a cluster", stay shown.)
        notes = [i for i in requirement["items"] if i["type"] == "text"]
        options = [i for i in requirement["items"] if i["type"] != "text"]
        section["requirement"] = dict(requirement, type="choose", count=inside["count"], items=options)
        if notes:
            section["requirement"] = {"type": "all", "items": [dict(n, optional=True) for n in notes] + [section["requirement"]]}
    for inside in spec.get("inside_options") or []:
        section = by_name.get(plain_name(inside["section"]))
        if section is None:
            print("WARNING: %s: section %r not found" % (result["name"], inside["section"]))
            continue
        items = section["requirement"]["items"]
        options = []
        for option in inside["options"]:
            groups = [next((i for i in items if plain_name(i.get("label")) == plain_name(g)), None) for g in option["groups"]]
            if any(g is None for g in groups):
                print("WARNING: %s: option %r not found" % (result["name"], option["label"]))
                continue
            options.append({"type": "all", "items": groups, "label": option["label"]})
        if options:
            section["requirement"] = {"type": "choose", "count": 1, "items": options}
    for name in spec.get("optional") or []:
        section = by_name.get(plain_name(name))
        if section is None:
            print("WARNING: %s: optional section %r not found" % (result["name"], name))
            continue
        section["optional"] = True
        section["requirement"] = dict(section["requirement"], optional=True)


def without_graduate_choices(node):
    """Graduate courses (200 and up) taken out of lists to choose from:
    undergraduates can't plan them here (a catalog list of electives often
    names a few). A list made only of them stays, so the rule still shows."""
    items = node.get("items")
    if not items:
        return
    for item in items:
        without_graduate_choices(item)
    if node["type"] in ("choose", "units"):
        kept = [i for i in items if not (i["type"] == "course" and i.get("code") and digits_of(i["code"]) >= 200)]
        if kept and (node["type"] == "units" or len(kept) >= node.get("count", 1)):
            node["items"] = kept


def as_words(section):
    """A rule that points at a shared requirement set ("requisiteSets": a
    GPA or unit policy kept elsewhere in the catalog, not public) is shown as
    its name, in words, instead of as an unknown course."""
    def fix(rule):
        rule = dict(rule)
        if isinstance(rule.get("value"), dict) and rule["value"].get("condition") == "requisiteSets":
            return {"id": rule.get("id"), "condition": "freeformText", "name": rule.get("name") or "",
                    "value": (rule.get("name") or "See the program's page in the catalog.").strip()}
        if rule.get("subRules"):
            rule["subRules"] = [fix(r) for r in rule["subRules"]]
        return rule
    return dict(section, rules=[fix(r) for r in section.get("rules") or []])


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(PROGRAMS, encoding="utf-8") as f:
        data = json.load(f)
    with open(COURSES, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    active = {c["code"] for c in courses}
    units = {}
    for c in courses:
        numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(c.get("units") or ""))]
        if numbers:
            units[c["code"]] = min(numbers)
    overrides = {}
    if os.path.exists(OVERRIDES):
        with open(OVERRIDES, encoding="utf-8") as f:
            overrides = json.load(f)["programs"]

    # (Some programs still name a course by its old catalog id, kept on the
    # course as "deprecatedCourseGroupId": EECS's MATH 51 and COMPSCI 61A.)
    with open(RAW_COURSES, encoding="utf-8") as f:
        for course in json.load(f)["courses"]:
            old_id = course.get("deprecatedCourseGroupId")
            if old_id and old_id not in data["course_group_ids"]:
                data["course_group_ids"][old_id] = "%s %s" % (course["subjectCode"], course["courseNumber"])
    with open(OLD_IDS, encoding="utf-8") as f:
        for old_id, code in json.load(f)["ids"].items():
            data["course_group_ids"].setdefault(old_id, code)
    converter = shared.Converter(data, active, overrides, units)
    catalog = {c["code"]: c for c in courses}
    hand = {}
    if os.path.exists(TRANSLATED):
        with open(TRANSLATED, encoding="utf-8") as f:
            hand = json.load(f)
    misses = []
    choices = {}
    if os.path.exists(SECTION_CHOICES):
        with open(SECTION_CHOICES, encoding="utf-8") as f:
            choices = json.load(f)["programs"]
    dept_names = data.get("department_names") or {}
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for old in os.listdir(OUTPUT_DIR):
        if old.endswith(".json"):
            os.remove(os.path.join(OUTPUT_DIR, old))

    current = [p for p in data["programs"] if is_undergraduate(p) and p.get("status") == "Active"
               and (p.get("requisites") or {}).get("requisitesSimple")]
    for program in current:
        program["name"] = display_name(program)
        # Only the major's own requirements: the UC, campus and college
        # requirements (writing, American History, breadth) are shared sets
        # every student meets, listed on each program's page.
        sections = program["requisites"]["requisitesSimple"]
        program["requisites"] = dict(program["requisites"], requisitesSimple=[
            as_words(s) for s in sections if s.get("requirementLevel") in ("majorRequirements", None)])
    name_counts = {}
    for program in current:
        name_counts[program["name"]] = name_counts.get(program["name"], 0) + 1

    index = []
    for program in current:
        result = converter.program(program)
        result["source"] = SITE + "/programs/" + program["programGroupId"]
        for section in result["sections"]:
            section["requirement"] = with_translations(section["requirement"], catalog, hand, misses)
        stem = shared.file_name(result["name"] + (" " + result["id"] if name_counts[program["name"]] > 1 else ""))[:-5]
        with_section_choices(result, choices.get(stem), catalog)
        for section in result["sections"]:
            without_graduate_choices(section["requirement"])
        result["courses"] = shared.course_summary(result)
        name_for_file = result["name"] + (" " + result["id"] if name_counts[program["name"]] > 1 else "")
        if not result["sections"]:
            continue
        statuses = [c["status"] for c in result["courses"]]
        entry = {
            "id": result["id"], "name": result["name"], "kind": result["kind"],
            "department": shared.department_name(result["departments"], dept_names),
            "file": shared.file_name(name_for_file), "source": result["source"], "structured": True,
            "courses": len(statuses), "inactive": statuses.count("inactive"),
            "unresolved": statuses.count("unresolved"),
        }
        index.append(entry)
        with open(os.path.join(OUTPUT_DIR, entry["file"]), "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1, ensure_ascii=False)

    with open(PROSE_OUT, "w", encoding="utf-8") as f:
        json.dump([{"rule_id": m.get("catalog_rule_id"), "label": m.get("label"), "text": m.get("text")} for m in misses],
                  f, indent=1, ensure_ascii=False)
    print("Text rules translated by shape or by hand; %d left as text (%s)" % (len(misses), PROSE_OUT))
    index.sort(key=lambda e: e["name"])
    with open(os.path.join(OUTPUT_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"catalog_id": data["catalog_id"], "fetched_at": data["fetched_at"], "majors": index},
                  f, indent=1, ensure_ascii=False)
    for kind in ("major", "minor"):
        print("%ss written: %d" % (kind.capitalize(), sum(1 for e in index if e["kind"] == kind)))
    print("Courses referenced: %d; inactive %d; unresolved catalog ids %d"
          % (sum(e["courses"] for e in index), sum(e["inactive"] for e in index), sum(e["unresolved"] for e in index)))
    print("Repeated names (file names carry the id): %s" % sorted(n for n, k in name_counts.items() if k > 1))


if __name__ == "__main__":
    main()
