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
from convert.edits import digits_of, resolved, with_section_choices   # noqa: E402  (pipeline/convert/)
from convert.rows import with_replacements   # noqa: E402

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
    None unless at least half of the numbers name a course of that subject
    (the others are retired courses, kept). Notes in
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
    # (A course no longer in the catalog stays, as long as most are there: a
    # student who took it before it was retired still has it. The caller
    # marks it inactive, so Auto-fill doesn't plan it.)
    known = [c for c in codes if c in catalog]
    if not known or len(known) * 2 < len(codes):
        return None
    return codes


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
    # ("H195 ... excluded" where the catalog has H195A and H195B, a course of
    # two terms: both parts are excluded.)
    skip |= {c for s in skip if s not in catalog for c in catalog if re.fullmatch(re.escape(s) + r"[A-Z]", c)}
    codes = [c for c in dict.fromkeys(codes) if c not in skip]
    if not codes:
        return None
    count = NUMBER_WORDS.get(header.group("n").lower()) or int(header.group("n"))
    items = [{"type": "course", "code": c, "status": "active" if c in catalog else "inactive"} for c in codes]
    if header.group("units"):
        return {"type": "units", "units": count, "items": items}
    return {"type": "choose", "count": count, "items": items}




def with_translations(node, catalog, hand, misses):
    """Text rules -> nodes: a hand translation (by the rule's id) first,
    then the list shapes above; the rest stay text, listed in `misses`."""
    if not isinstance(node, dict):
        return node
    if node.get("type") == "text":
        rule = node.get("catalog_rule_id")
        # (The rule's own notes, under its list, "A maximum of 4 units of lower
        # division coursework total ...", stay with its words.)
        # (So do the rule's description, when its words are elsewhere: the lists
        # "List A ... List B ..." of a rule whose words are one sentence.)
        words = node.get("text") or ""
        for other in (node.get("description"), node.get("notes")):
            more = [line for line in (other or "").split("\n") if line.strip() and line.strip() not in words]
            words = "\n".join([words] + more).strip()
        words = without_repeats(words)
        if "UGBA 196 001" in words and "UGBA 196 002" in words:
            words = MET_TOPICS
        if rule and rule in hand:
            made = resolved(hand[rule]["node"], catalog)
            if words == MET_TOPICS and made.get("text"):
                made["text"] = words
            return dict(made, label=node.get("label") or made.get("label"),
                        notes=words, catalog_rule_id=rule)
        made = translated(node.get("text") or "", catalog)
        if made:
            return dict(made, label=node.get("label"), notes=words, catalog_rule_id=rule)
        misses.append(node)
        return node
    if node.get("items"):
        node = dict(node, items=[with_translations(i, catalog, hand, misses) for i in node["items"]])
    return node


# (The M.E.T. programs' record says this list twice, in a sentence and as a
# list: students read it once.)
MET_TOPICS = ("Take both: UGBA 196 001, \u201cManaging Technological Innovation\u201d, and "
              "UGBA 196 002, \u201cEntrepreneurship and Strategic Growth\u201d (4 units).")


def without_repeats(words):
    """A course the catalog's list names twice under one heading ("List B" of
    a Life Science track is typed out twice) is shown once."""
    lines, listed = [], set()
    for line in words.split("\n"):
        heading = re.match(r"List \w+", line)
        course = line[heading.end() if heading else 0:].strip()
        if heading:
            listed = set()
        elif not course.startswith("- "):
            listed = set()
            lines.append(line)
            continue
        if course not in listed:
            lines.append(line)
        listed.add(course)
    return "\n".join(lines)


SECTION_CHOICES = os.path.join("data", "ucb", "section_choices.json")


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
        with_replacements(result, choices.get(stem), catalog)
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
