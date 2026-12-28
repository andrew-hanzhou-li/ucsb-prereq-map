"""
build_majors.py (UCLA): turn the catalog's major records into program files.

    python pipeline/campuses/ucla/build_majors.py

Reads   data/ucla/raw/majors/*.json          (from fetch.py)
        data/ucla/raw/courses/*.json         subject ids, for the catalog's ranges
        data/ucla/raw_courses.json           the course list (from extract.py)
        data/ucla/majors_translated.json     hand translations of prose rules,
                                             by rule id (see below)
Writes  data/ucla/programs/<major>.json      one per undergraduate major
        data/ucla/programs/index.json
        data/ucla/majors_prose.json          the prose rules still to translate

A UCLA major is a tree of rule groups. Each group has a line saying what to
do and, usually, what to do it with:
    "Select one course from:"                     [COM SCI M51A, EC ENGR M16]
    "Complete 17 courses as follows:"             13 courses and two choices
    "Complete 12 units minimum from:"             [CHEM 153A, CHEM 156, …]
    "Select three courses from French 100 through 169:"
                                                  a range the catalog stores as
                                                  a search (subject, numbers)
The line decides the rule:
    "Select / Complete N … from"     -> choose N  ("N units … from" -> N units)
    "Complete … as follows / the following / all", or no line  -> all of them
The count in "Complete 17 courses as follows" includes courses inside the
choices below it, so it's not checked against the list.

Some groups are prose only ("Select two life science courses from the life
sciences course list", "seven elective courses from Computer Science 100
through CM187 except M148"). Those are written into majors_prose.json and,
once translated by hand into the same node format UCSD's majors use
(course / all / choose / units / text, plus the shorthand items "range" and
"any"), kept in majors_translated.json under the rule's catalog id, so a new
download keeps them. A prose rule without a translation stays as text.
"""

import base64
import glob
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
from convert import edits, rows  # noqa: E402  (pipeline/convert/: hand fixes, as the other campuses)
from convert.shorthand import expand  # noqa: E402  (pipeline/convert/: the same node format and shorthand as UCSD)

RAW_MAJORS = os.path.join("data", "ucla", "raw", "majors")
RAW_COURSES = os.path.join("data", "ucla", "raw", "courses")
COURSES = os.path.join("data", "ucla", "raw_courses.json")
SECTION_CHOICES = os.path.join("data", "ucla", "section_choices.json")      # hand fixes, by file name
TRANSLATED = os.path.join("data", "ucla", "majors_translated.json")
PROSE_OUT = os.path.join("data", "ucla", "majors_prose.json")
PROGRAMS_DIR = os.path.join("data", "ucla", "programs")
SITE = "https://catalog.registrar.ucla.edu"
CATALOG_YEAR = "2026-27"
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15}
COUNT = r"(\d+|" + "|".join(NUMBER_WORDS) + r")"
CHOOSE_RULE = re.compile(r"^(?:(?:Select(?:ed)?|Complete|Choose|Take)\s+)?(?:at least\s+|a minimum of\s+|any\s+|a total of\s+|an additional\s+)?" + COUNT +
                         r"\b(?P<what>[^:.]*?)\b(?:from|of the following)\b", re.IGNORECASE)
# "two courses from each of the following principles", "one course from each of three of the four areas"
EACH_RULE = re.compile(r"\bfrom (?:each of\s+(?:(?P<areas>\d+|" + "|".join(NUMBER_WORDS) + r")\s+of\b)?|"
                       r"(?P<some>\d+|" + "|".join(NUMBER_WORDS) + r")\s+of the following\s+(?:\w+\s+)?"
                       r"(?:areas|groups|categories|lists|tracks)\b)", re.IGNORECASE)
# A rule group the catalog offers but doesn't require: honors, specializations,
# field quarters, substitutions ("Chemistry 20AH may be substituted for 20A"),
# petitions and recommendations.
OPTIONAL_TITLE = re.compile(r"honors|departmental scholar|specialization$|optional|substitut|petition|"
                            r"biology quarter|recommended", re.IGNORECASE)
OPTIONAL_LINE = re.compile(r"\bmay also be selected\b|\bmay also be required\b|\bmay participate\b|\bmay be substituted\b|\bmay substitute\b|\bby petition\b|\boptional\b|"
                           r"\bhonors (?:students|program)\b|\bfor honors\b|"
                           r"\bmay not be applied toward the major\b", re.IGNORECASE)
# (A line that says what to complete is a requirement, whatever else it says:
# "Select four courses (… may be substituted for some)".)
IMPERATIVE = re.compile(r"^(?:Complete|Select|Choose|Take|Students must)\b", re.IGNORECASE)
# "Mathematics 33B is highly recommended" (but not "Complete four courses. It is
# strongly recommended that they be taken early").
RECOMMENDED_LINE = re.compile(r"^(?!(?:Complete|Select|Choose|Take)\b).*\brecommended\b", re.IGNORECASE)
UNITS_RULE = re.compile(r"^(?:Select|Complete|Take)\s+(?:at least\s+|a minimum of\s+|a total of\s+|up to\s+)?(\d+(?:\.\d+)?|" + "|".join(NUMBER_WORDS) +
                        r")\s+(?:additional\s+|[a-z]+\s+)?units?\b", re.IGNORECASE)
COUNT_ONLY = re.compile(r"^(?:Select|Complete|Choose|Take)\s+(?:at least\s+|a minimum of\s+|any\s+|a total of\s+)?" + COUNT +
                        r"\s+(?!units?\b)(?:[\w-]+\s+){0,4}?(?:courses?|sequences?|series|options?|concentrations?)\b", re.IGNORECASE)
# "Select eight courses total, four in one area of concentration and two in …"
TOTAL_RULE = re.compile(r"^(?:Select|Complete)\s+" + COUNT + r"\s+courses\s+total\b", re.IGNORECASE)
ONE_OF_ANYWHERE = re.compile(r"\b(?:(?:complete|select|choose|take)\s+|from\s+)one of the following\b|"
                             r"\b(?:by|may)\s+(?:selecting|taking|completing|select|take|complete)\s+one\b", re.IGNORECASE)
# "Complete a minimum of five courses from the following tracks": one track.
TRACKS = re.compile(r"\b(?:from|for) the following (?:tracks|concentrations|pathways)\b", re.IGNORECASE)
# "It is preferred that the three additional upper-division courses … are selected from:"
PREFERRED = re.compile(r"\b" + COUNT + r"\s+(?:additional\s+)?(?:[\w-]+\s+){0,2}courses\b[^:]*\bselected from\b", re.IGNORECASE)
# A rule given only as a range: "Select from Mathematics 106 through 199."
RANGE_TEXT = re.compile(r"^(?:Select|Choose)\s+(?:courses\s+)?from\s+([A-Za-z ,&]+?)\s+[A-Z]{0,2}(\d+)[A-Z]*\s+(?:through|to)\s+[A-Z]{0,2}(\d+)[A-Z]*\.?$", re.IGNORECASE)
# "Select three technical breadth courses (12 units) from an approved list …":
# the list isn't in the catalog, but the count is: an open list the planner
# fills with elective slots.
OPEN_COUNT = re.compile(r"^(?:Select|Complete)\s+(?:a minimum of\s+)?(?:any\s+)?(\d+|" + "|".join(NUMBER_WORDS) +
                        r")\s+(?:(?:additional|upper-division|lower-division|elective|related|technical|breadth|study|"
                        r"theory|life|science|policy/solutions|or|quantitative|courses?\s+in|[a-z-]+)\s+){0,6}?"
                        r"(courses?|electives?|units)\b", re.IGNORECASE)
ONE_SEQUENCE = re.compile(r"^(?:Select|Complete)\s+one\b[^:.]*\bsequence\b|\bin one\b(?:\s+[\w-]+){0,3}\s+language\b", re.IGNORECASE)
UPPER_RULE = re.compile(r"^(?:Complete|Select)\s+" + COUNT + r"\s+(?:additional\s+)?upper-division\s+([A-Za-z ,&]+?)\s+courses\b", re.IGNORECASE)
SOME_UNITS = re.compile(r"\band\s+(\d+(?:\.\d+)?)\s+units\s+from\s+([^:]*)", re.IGNORECASE)
UNITS_OF = re.compile(r"^Complete\b[^:]*?\(?(\d+(?:\.\d+)?)\s+units\)?\s+of\b", re.IGNORECASE)
ONE_MUST = re.compile(r"^(?:At least )?one of the\b[^.]*\bmust\b", re.IGNORECASE)
# "Select 30 of the total 40 units from the following", "Ten of the total 40 units may be selected"
PART_UNITS = re.compile(r"^(?:Select\s+)?(\d+|" + "|".join(NUMBER_WORDS) + r")\s+of the total\s+\d+\s+units\b", re.IGNORECASE)
# "Additional art history electives selected from courses 100 through 185 (20 units minimum)"
UNITS_MINIMUM = re.compile(r"\((\d+)\s+units\s+minimum\)", re.IGNORECASE)
FIELD_SPLIT = re.compile(COUNT + r"\s+courses?\s+in\s+the\s+([^.]*?)\s+field\s+and\s+" + COUNT +
                         r"\s+in\s+each\s+of\s+the\s+other\b", re.IGNORECASE)
SOME_FROM = re.compile(r"\b" + COUNT + r"\s+(?:additional\s+)?courses?\s+(?:selected\s+)?from\s+the\s+following\b", re.IGNORECASE)
IN_ALL = re.compile(r"^At least\s+(\d+|" + "|".join(NUMBER_WORDS) + r")\s+upper-division\s+([A-Za-z ,&]+?)\s+courses?,?\s+including\b",
                    re.IGNORECASE)
ONLY_ONE = re.compile(r"^Only one (?:course|of these courses) may (?:apply|be applied)\.?$", re.IGNORECASE)
SPLIT_RULE = re.compile(r"^Select\b[^:]*?\b" + COUNT + r"\s+courses?\b[^:]*?\band\s+" + COUNT + r"\s+courses?\b", re.IGNORECASE)
ALL_RULE = re.compile(r"^(?:Complete|Take)\b[^:]*\b(?:as follows|the following|all)\b", re.IGNORECASE)


def says_more(line):
    """A "complete all" line with a rule of its own after it: "Complete the
    following course. All capstone projects ... take the form of an electronic
    portfolio", "Complete the following two departmental breadth courses (if one
    or both of these courses are taken as part of the technical breadth
    requirement, students must select a replacement ...)". Its words are kept."""
    first = re.match(r"[^.:(]*", line).group(0)
    rest = line[len(first):].lstrip(".: ")
    return len(re.sub(r"\s*\((?:or|and|see|e\.g\.)[^()]*\)", "", rest)) > 40


def plain(markup):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup or "")).strip()


def count_of(word):
    word = word.lower()
    return NUMBER_WORDS.get(word) or int(word)


def subject_ids():
    """The catalog's id for each subject -> its code (from the course records)."""
    ids = {}
    for path in glob.glob(os.path.join(RAW_COURSES, "*.json")):
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        for area in record.get("educational_area_display") or []:
            if area.get("cl_id") and area.get("code"):
                ids[area["cl_id"]] = area["code"].strip()
    return ids


def search_terms(entry):
    """A stored search's conditions: ([(field, value)] it must match, [(field, value)] it must not).
    field is the last part of the name ("codeNumber"); a range gives ("codeNumber", (low, high))."""
    query = urllib.parse.parse_qs(urllib.parse.urlparse(entry.get("encodedURL", "")).query).get("appliedFilters", [""])[0]
    try:
        search = json.loads(base64.b64decode(query + "=" * (-len(query) % 4)).decode("utf-8"))
        bool_query = search["search"]["es"]["query"]["bool"]
    except (ValueError, UnicodeDecodeError, KeyError, TypeError):
        return None

    def terms(clauses):
        found = []
        for clause in clauses or []:
            if "query_string" in clause:
                field = clause["query_string"]["fields"][0].rsplit(".", 1)[-1]
                found.append((field, clause["query_string"]["query"]))
            elif "range" in clause:
                field, bounds = next(iter(clause["range"].items()))
                found.append((field.rsplit(".", 1)[-1], (bounds.get("gte"), bounds.get("lte"))))
        return found
    return terms(bool_query.get("must")), terms(bool_query.get("must_not"))


def code_parts(code):
    """"HIST M187A" -> ("M", 187, "A")."""
    match = re.search(r" ([A-Z]*)(\d+)([A-Z]*)$", code)
    return (match.group(1), int(match.group(2)), match.group(3)) if match else ("", -1, "")


# The catalog's ids for "lower division" and "upper division" in its searches.
STUDY_LEVELS = {"466c6712db690110c0dc93a6f49619dd": (1, 99), "bdf7731adb690110c0dc93a6f49619ed": (100, 199)}


def dynamic_ranges(entry, ids, catalog, names=None):
    """dynamic_range for each subject of a search over several ("Greek 100
    through 133 and Latin 100 through 133"): a list of range items, or None."""
    found = search_terms(entry)
    if not found:
        return None
    areas = next((v for f, v in found[0] if f == "educationalArea"), "")
    items = []
    for area in [a.strip() for a in areas.split(" OR ") if a.strip()]:
        one = dict(entry, _area=area)
        item = dynamic_range(one, ids, catalog, names)
        if item:
            items.append(item)
    return items or None


def dynamic_range(entry, ids, catalog, names=None):
    """A stored search ("French 100 through 169", "Economics 105 to 199"
    without the labs, "Lower-Division History Courses (except History 19,
    89, 99)") -> a range item over the subject's numbers, with the courses
    the search leaves out in "except"; or None."""
    found = search_terms(entry)
    if not found:
        return None
    must, must_not = found
    subject = ids.get(entry["_area"]) if entry.get("_area") else \
        next((ids[v] for f, v in must if f == "educationalArea" and v in ids), None)
    if not subject:
        return None
    # (A range whose ends aren't numbers, "119A through 119Y", is over the letters after the number.)
    numbers = next((v for f, v in must if f == "codeNumber" and isinstance(v, tuple)
                    and all(x is None or str(x).isdigit() for x in v)), None)
    letter_range = next((v for f, v in must if f == "codeNumber" and isinstance(v, tuple)
                         and not all(x is None or str(x).isdigit() for x in v)), None)
    digits = lambda v, default: int(v) if v and str(v).isdigit() else default
    exact = next((v for f, v in must if f == "codeNumber" and not isinstance(v, tuple) and str(v).isdigit()), None)
    if numbers:
        low, high = digits(numbers[0], 0), digits(numbers[1], 199)
    elif exact:                                                        # "History 97A through 97O"
        low = high = int(exact)
    else:
        words = (entry.get("description") or "").lower()
        low, high = (1, 99) if "lower-division" in words else (100, 199) if "upper-division" in words else (0, 199)
    level = next((STUDY_LEVELS[v] for f, v in must if f == "studyLevelRef" and v in STUDY_LEVELS), None)
    if level:
        low, high = max(low, level[0]), min(high, level[1])
    suffixes = {v for f, v in must if f == "codeSuffix" and not isinstance(v, tuple)}
    letters = next((v for f, v in must if f == "codeSuffix" and isinstance(v, tuple)), None) or letter_range   # "60A through 60Z"
    skip_codes = {re.sub(r"\s+", " ", v).strip() for f, v in must_not if f == "code"}
    # (Some searches name the subject in words: "Arabic 102A".)
    for name, code in (names or {}).items():
        skip_codes |= {code + c[len(name):] for c in list(skip_codes) if c.startswith(name + " ")}
    skip_numbers = {v for f, v in must_not if f == "codeNumber" and not isinstance(v, tuple)}
    skip_suffixes = {v for f, v in must_not if f == "codeSuffix"}
    skip_prefixes = {v for f, v in must_not if f == "codePrefix"}
    # ("Economics 106E through 199B": letters on the ends leave out 106A-106D and 199C on.)
    ends = re.search(r"\b[A-Z]{0,2}(\d+)([A-Z]*)\s+(?:through|to)\s+[A-Z]{0,2}(\d+)([A-Z]*)\b", entry.get("description") or "")
    first_letter = ends.group(2) if ends and int(ends.group(1)) == low else ""
    last_letter = ends.group(4) if ends and int(ends.group(3)) == high else ""
    left_out = []
    for code, info in catalog.items():
        if info["subject"] != subject:
            continue
        prefix, number, suffix = code_parts(code)
        if not low <= number <= high:
            continue
        if (number == low and first_letter and (suffix or "") < first_letter) or \
                (number == high and last_letter and (suffix or "") > last_letter):
            left_out.append(code)
            continue
        if (code in skip_codes or str(number) in skip_numbers or (suffix and suffix in skip_suffixes) or
                (prefix and prefix in skip_prefixes) or (suffixes and suffix not in suffixes) or
                (letters and not (letters[0] or "A") <= (suffix or "") <= (letters[1] or "Z"))):
            left_out.append(code)
    item = {"type": "range", "subject": subject, "from": low, "to": high}
    if left_out:
        item["except"] = sorted(left_out)
    return item


class Converter:
    def __init__(self, ids, translated, catalog):
        self.ids = ids
        self.catalog = catalog
        with open(os.path.join("data", "ucla", "subjects.json"), encoding="utf-8") as f:
            self.subject_names = json.load(f)
        self.translated = translated
        self.prose = []          # rules with no list, for translating

    def subject_texts(self, node):
        """Text items like "Upper-division courses in classical civilization"
        anywhere in a node become every upper-division course of that subject."""
        if node.get("type") == "text":
            named = SUBJECT_TEXT.match((node.get("text") or "").strip())
            if named and self.subject_code(named.group(1)):
                return {"type": "any", "subject": self.subject_code(named.group(1)), "level": "upper"}
            return node
        if node.get("items"):
            return dict(node, items=[self.subject_texts(i) for i in node["items"]])
        return node

    def text_range(self, text):
        """"Select from Mathematics 106 through 199." -> a range item, or None."""
        text = text.strip()
        # ("Select from Statistics C151 through 199 (except 182, 186, 189)")
        left_out = re.search(r"\s*\(except ([^)]*)\)\.?$", text)
        if left_out:
            text = text[:left_out.start()]
        found = RANGE_TEXT.match(text)
        if not found or not self.subject_code(found.group(1)):
            return None
        subject = self.subject_code(found.group(1))
        item = {"type": "range", "subject": subject, "from": int(found.group(2)), "to": int(found.group(3))}
        skip = []
        if left_out:
            skip = [subject + " " + n for n in re.findall(r"\b[A-Z]{0,2}\d+[A-Z]*\b", left_out.group(1))]
        # ("Program in Computing 10B through 97": 10A is left out.)
        ends = re.search(r"\b[A-Z]{0,2}\d+([A-Z]*)\s+(?:through|to)\s+[A-Z]{0,2}\d+([A-Z]*)", text)
        for code, info in self.catalog.items():
            if info["subject"] != subject:
                continue
            _, number, suffix = code_parts(code)
            if (number == item["from"] and ends.group(1) and (suffix or "") < ends.group(1)) or \
                    (number == item["to"] and ends.group(2) and (suffix or "") > ends.group(2)):
                skip.append(code)
        if skip:
            item["except"] = sorted(set(skip))
        return item

    def subject_code(self, words):
        """"Latin" -> "LATIN" (a subject's name, any case), or None."""
        words = words.strip().lower()
        # (Other names the catalog writes for a subject.)
        other = {"classical civilization": "CLASSIC", "chemistry": "CHEM", "astronomy": "ASTR",
                 "electrical engineering": "EC ENGR", "mechanical engineering": "MECH&AE"}
        if words in other and other[words] in self.subject_names:
            return other[words]
        for code, name in self.subject_names.items():
            if name.lower() == words:
                return code
        return None

    def group(self, container, major):
        """One rule group -> a node (UCSD's format, shorthand allowed)."""
        rule_id = container.get("cl_id")
        if rule_id in self.translated:
            node = self.translated[rule_id]["node"]
            if node["type"] == "text" and (ranged := self.text_range(node.get("text", ""))):
                return dict(ranged, label=node.get("label") or (container.get("title") or "").strip())
            if node["type"] == "text" and (named := SUBJECT_TEXT.match(node.get("text", "").strip())) and \
                    self.subject_code(named.group(1)):
                return {"type": "any", "subject": self.subject_code(named.group(1)), "level": "upper"}
            if node["type"] == "text" and not node.get("optional") and (opened := open_list(node.get("text", ""))):
                return dict(opened, label=node.get("label") or (container.get("title") or "").strip())
            return node
        line = plain(container.get("description"))
        title = (container.get("title") or "").strip()
        parts = []
        for item in sorted((container.get("relationship") or []) + (container.get("container") or []) +
                           (container.get("dynamic_relationship") or []), key=lambda x: int(x.get("order") or 0)):
            if item.get("academic_item_code"):
                parts.append({"type": "course", "code": re.sub(r"\s+", " ", item["academic_item_code"]).strip()})
            elif item.get("encodedURL"):
                found = dynamic_ranges(item, self.ids, self.catalog, {n: c for c, n in self.subject_names.items()})
                parts.extend(found or [{"type": "text", "text": item.get("description") or "a course list"}])
            elif "description" in item and ("container" in item or "relationship" in item):
                node = self.group(item, major)
                if node:
                    node = dict(node)
                    node["_plain"] = not plain(item.get("description"))     # a list with no rule of its own
                    node["_line"] = plain(item.get("description"))
                    parts.append(node)
        parts = one_of_kind(parts, line)
        parts = with_preceding(parts)
        parts = repeated(parts, line)
        parts = applied_together(parts, line)
        parts = taken_together(parts, line)
        node = None
        units = UNITS_RULE.match(line)
        choose = CHOOSE_RULE.match(line)
        if not parts and not line and re.match(r"(?:Select|Complete)\b", title):
            # (Some rules are written only in the title: "Select from Statistics
            # C151 through 199 (except Statistics 182, 186, or 189).")
            line = title
        if not parts:
            if line:
                self.prose.append({"major": major, "rule_id": rule_id, "title": title, "text": line})
                node = self.text_range(line) or open_list(line) or {"type": "text", "text": line}
        elif units and re.search(r"\bfrom one of the following (?:groups|options|lists)\b", line, re.IGNORECASE) and len(parts) > 1 \
                and all(p["type"] in ("all", "choose", "units") for p in parts):
            # "Complete eight units from one of the following groups": Systems Design
            # (EC ENGR 180DA, 180DW) or Robotic Systems (183DA, 183DB), not a mix.
            amount = float(count_of(units.group(1)) if not re.match(r"[\d.]+$", units.group(1)) else units.group(1))
            amount = int(amount) if amount.is_integer() else amount
            node = {"type": "choose", "count": 1,
                    "items": [{"type": "units", "units": amount, "items": p["items"], "label": p.get("label")} for p in parts]}
        elif units and re.search(r"\bfrom\b|\bof the following\b", line, re.IGNORECASE):
            node = {"type": "units", "units": float(count_of(units.group(1)) if not re.match(r"[\d.]+$", units.group(1)) else units.group(1)),
                    "items": lists_joined(parts)}
        elif (fields := FIELD_SPLIT.search(line)) and len(parts) > 1 and all(p["type"] != "course" for p in parts):
            # "Select two courses in the sociocultural anthropology field and one in
            # each of the other three fields"
            named = set(re.findall(r"[a-z]+", fields.group(2).lower())) - {"the", "and", "field"}
            # (The field named is the part whose name shares the most words with it.)
            overlap = [len(named & set(re.findall(r"[a-z]+", (p.get("label") or "").lower()))) for p in parts]
            best = overlap.index(max(overlap))

            def field_count(part):
                return count_of(fields.group(1)) if parts.index(part) == best else count_of(fields.group(3))
            node = {"type": "all", "items": [{"type": "choose", "count": field_count(p),
                                              "items": [dict(c) for c in courses_in(p)] if field_count(p) > 1 else lists_joined(unwrapped(p)),
                                              **({"label": p["label"]} if p.get("label") else {})} for p in parts]}
        elif re.search(r",\s*and\s+" + COUNT + r"\s+(?:[\w-]+\s+){0,2}courses?\b", line) and \
                all(p["type"] not in ("course", "range", "any") for p in parts):
            # "Complete one course from EHS 100 or 120, and five elective courses …":
            # each part has its own count; all of them.
            node = {"type": "all", "items": parts}
        elif ONE_MUST.match(line) and parts:
            # "One of the 16 courses for the preparation and major must be in history
            # before 1700 CE": one of these, which also counts where it's listed.
            node = {"type": "choose", "count": 1, "items": lists_joined(parts), "may_share": True}
        elif (total := TOTAL_RULE.match(line)) and count_of(total.group(1)) <= len(lists_joined(parts)):
            # (before "from each of": "eight courses total, four in one area and two from each of the others")
            node = {"type": "choose", "count": count_of(total.group(1)), "items": lists_joined(parts)}
        elif len(re.findall(r"\bone\s+(?:series|course|sequence)\b", line)) >= 2 and \
                len(parts) == len(re.findall(r"\bone\s+(?:series|course|sequence)\b", line)):
            # "Select one series in elementary Greek, and one course in intermediate Greek":
            # one from each of the parts.
            node = {"type": "all", "items": parts}
        elif (re.search(r"\S\s+or\s+\S", title) and len(parts) == 2 and all(p["type"] not in ("course", "text") for p in parts)
              and not COUNT_ONLY.match(line) and not CHOOSE_RULE.match(line) and not ALL_RULE.match(line)):
            # "Instrumental or Vocal Studio" over Instrumentalists and Vocalists: one of them.
            node = {"type": "choose", "count": 1, "items": parts}
        elif (TRACKS.search(line) or (not line and re.search(r"\b(?:tracks|plans|options|concentrations|pathways)$", title, re.IGNORECASE))) \
                and len(parts) > 1 and all(p["type"] != "course" and (not p.get("_plain") or not line) for p in parts):
            node = {"type": "choose", "count": 1, "items": parts}
        elif (preferred := PREFERRED.search(line)) and count_of(preferred.group(1)) < len(parts):
            # (Courses selected from lists: any course of them, not whole lists.)
            node = {"type": "choose", "count": count_of(preferred.group(1)), "items": lists_joined(parts)}
        elif (alternatives := line_alternatives(parts, line)):
            # "Select Bioengineering 177A and 177B (8 units) or Bioengineering 177C (12 units)."
            node = {"type": "choose", "count": 1, "items": alternatives}
        elif ONE_OF_ANYWHERE.search(line) and len(parts) > 1:
            # "… Students must complete one of the following four capstone options."
            node = {"type": "choose", "count": 1, "items": parts}
        elif ONE_SEQUENCE.search(line) and all(p["type"] == "course" for p in parts) and len({subject_of(p) for p in parts}) > 1:
            # "Select one intermediate sequence in one Asian language": the listed
            # courses, one sequence per language.
            by_subject = {}
            for part in parts:
                by_subject.setdefault(subject_of(part), []).append(part)
            def one_language(subject, courses):
                # A sequence's courses share a number (CZCH 101A, 101B, 101C): all of
                # them. Different numbers in one language (CHIN 6, or the intensive
                # CHIN 10) are ways to finish it: one of them.
                numbers = {code_parts(c["code"])[1] for c in courses}
                if len(numbers) <= 1:
                    return {"type": "all", "label": subject, "items": courses}
                ways = {}
                for c in courses:
                    ways.setdefault(code_parts(c["code"])[1], []).append(c)
                options = [w[0] if len(w) == 1 else {"type": "all", "items": w} for w in ways.values()]
                return {"type": "choose", "count": 1, "label": subject, "items": options}
            node = {"type": "choose", "count": 1,
                    "items": [one_language(subject, courses) for subject, courses in by_subject.items()]}
            if re.search(r"\bexamples?\b", line):
                # ("… such as the following examples": each listed course ends one sequence.)
                node["items"] = parts
        elif choose and re.search(r"\bfrom either\b", line) and not EACH_RULE.search(line):
            # "Select five language courses from either modern Chinese or from premodern Chinese"
            node = {"type": "choose", "count": count_of(choose.group(1)),
                    "items": [dict(c) for c in courses_in({"type": "all", "items": parts})]}
        elif choose and EACH_RULE.search(line) and all(p["type"] != "course" for p in parts):
            # Each list gives N; "from each of three of the four" asks for three lists.
            # ("Select four … courses, one from each of the following four periods":
            # four in all, one from each.)
            per = re.search(COUNT + r"\s+(?:courses?\s+)?(?:from|in)\s+(?:each\b|" + COUNT + r"\s+of\b)", line, re.IGNORECASE)
            areas_named = EACH_RULE.search(line).group("areas") or EACH_RULE.search(line).group("some")
            if per:
                each_count = count_of(per.group(1))
            elif areas_named and count_of(choose.group(1)) % count_of(areas_named) == 0:
                # ("Select two two-term sequences from two of the following categories": one each.)
                each_count = count_of(choose.group(1)) // count_of(areas_named)
            else:
                each_count = count_of(choose.group(1))
            sequences = re.search(r"\b(?:sequences?|series)\b", choose.group("what"), re.IGNORECASE)
            each = [{"type": "choose", "count": each_count, "items": unwrapped(p) if sequences else lists_joined(unwrapped(p)),
                     **({"label": p["label"]} if p.get("label") else {})} for p in parts]
            # ("one course from three of the following four areas": three areas, one course each)
            areas = EACH_RULE.search(line).group("areas") or EACH_RULE.search(line).group("some")
            node = {"type": "choose", "count": count_of(areas), "items": each} if areas else {"type": "all", "items": each}
        elif choose and not re.search(r",\s*and\s+" + COUNT + r"\b", line) and (re.search(r"\b(?:courses?|electives?)\b", choose.group("what"), re.IGNORECASE) or
                         not re.search(r"\bunits?\b", choose.group("what"), re.IGNORECASE)):
            # "Select one course from either group": the groups' courses are
            # one list (a group of courses isn't a single option). A list of
            # series ("Select one of the following series") stays as options.
            node = {"type": "choose", "count": count_of(choose.group(1)), "items": parts}
            # (Unless the parts have rules of their own that share the count out.)
            # ("Select one group of courses from:" chooses a group, not a course.)
            if (re.search(r"\b(?:courses?|electives?|seminars?)\b", choose.group("what"), re.IGNORECASE) and counted_across(node)["type"] == "choose"
                    and not re.search(r"\b(?:groups?|series|sets?|sequences?|pairs?)\b", choose.group("what"), re.IGNORECASE)):
                # ("Select two courses from" the 1, 2 and 4 series: courses, from any of them.)
                node["items"] = lists_joined(parts, keep_series=False)
        elif ((counted := COUNT_ONLY.match(line)) and len(or_pairs(parts, line)) < len(parts)
              and count_of(counted.group(1)) == sum(1 for p in or_pairs(parts, line) if p["type"] in ("course", "choose"))):
            # "Complete four courses. Select either Mathematics 131B or 132." over five listed.
            node = {"type": "all", "items": or_pairs(parts, line)}
        elif ((counted := COUNT_ONLY.match(line)) and not ALL_RULE.match(line)
              and count_of(counted.group(1)) < sum(50 if p["type"] in ("range", "any") else 1 for p in lists_joined(parts))
              # (not "Complete 13 required courses, 12 units of technical breadth, …")
              and not re.search(r"\brequired\b", counted.group(0)) and not line[counted.end():].startswith(",")):
            # "Select three courses:" / "Complete seven elective courses" over a longer list
            node = {"type": "choose", "count": count_of(counted.group(1)), "items": lists_joined(parts)}
        elif (upper := UPPER_RULE.match(line)) and self.subject_code(upper.group(2)) and \
                count_of(upper.group(1)) > sum(1 for p in parts if p["type"] == "course") and \
                not any(p["type"] in ("all", "choose", "units") and not p.get("optional") for p in parts):
            # "Complete seven upper-division Latin courses, including course 110":
            # the courses named, and the rest from any upper-division Latin course.
            named = [p for p in parts if p["type"] == "course"]
            subject = self.subject_code(upper.group(2))
            rest = {"type": "choose", "count": count_of(upper.group(1)) - len(named), "label": "Other upper-division courses",
                    "items": [{"type": "any", "subject": subject, "level": "upper", "except": [p["code"] for p in named]}]}
            node = {"type": "all", "items": named + [rest] + [p for p in parts if p["type"] != "course"]}
        elif (some := SOME_UNITS.search(line)) and all(p["type"] == "course" for p in parts) and \
                len(numbered(parts, some.group(2))) >= 2:
            # "Complete the following six required courses and 4 units from
            # Theater 50A, 50B, 50C, or 50D": the six, and 4 units of the four.
            pool = numbered(parts, some.group(2))
            node = {"type": "all", "items": [p for p in parts if p not in pool] +
                    [{"type": "units", "units": whole(float(some.group(1))), "items": pool}]}
        elif (years := UNITS_OF.search(line)) and all(p["type"] == "course" for p in parts) and len(parts) > 1 \
                and not COUNT_ONLY.match(line):
            # "Complete two years (12 units) of performance organizations": 12 units of the listed ones.
            node = {"type": "units", "units": whole(float(years.group(1))), "items": parts}
        elif (share := PART_UNITS.match(line)) and parts:
            node = {"type": "units", "units": count_of(share.group(1)), "items": lists_joined(parts)}
        elif ONLY_ONE.match(line):
            node = {"type": "choose", "count": 1, "items": parts}
        elif (split := SPLIT_RULE.match(line)) and all(p["type"] == "all" for p in parts):
            # "Select a concentration of four courses in one area listed and two
            # courses in a second area": six courses from the areas (the spread is in the notes).
            node = {"type": "choose", "count": count_of(split.group(1)) + count_of(split.group(2)),
                    "items": lists_joined(parts)}
        elif (len(parts) >= 2 and all(p["type"] not in ("course", "text") for p in parts)
              and re.search(r"\bor\b", line) and not re.search(r"\band/or\b", line)
              # (an "or" between the ways, not one inside a part: "Education 100 and at least
              # one additional course from 101 through 119 or 179A" is one part's own "or")
              and len(re.findall(r"\bor\b", line)) > sum(len(re.findall(r"\bor\b", p.get("label") or "")) for p in parts)
              # (not "Complete the four requirements—…, and minor or concentration, as follows")
              and not ALL_RULE.match(line) and not re.search(r"\brequirements\b", line)
              and (all(p.get("_plain") for p in parts) or re.match(r"(?:Select|Complete)\s+(?![\d]|" + "|".join(NUMBER_WORDS) + r")", line))):
            # "Students may take Labor Studies 10 and two lower-division courses from
            # the following list or Labor Studies M1A, M1B, M1CW": two ways, one taken.
            node = {"type": "choose", "count": 1, "items": parts}
            # ("Select one … course", "One seminar from course 180 through 184, or M191A
            # through M191E", "Select from English 160A through 165C, 166B through 168, or
            # …": one course, from any of the lists.)
            if re.search(r"\bone\b[^:.]*\b(?:course|seminar)\b", line, re.I) or re.match(r"(?:Select|Choose)\s+(?:courses?\s+)?from\b", line):
                # ("Select Asian 30 or one civilization, religions, or culture course": one course.)
                node["items"] = lists_joined(parts, keep_series=False)
        elif (minimum := UNITS_MINIMUM.search(line)) and not ALL_RULE.match(line) and len(parts) > 1 \
                and re.match(r"(?:Additional|Select|Electives?)\b", line, re.IGNORECASE):
            node = {"type": "units", "units": int(minimum.group(1)), "items": lists_joined(parts)}
        elif (some_from := SOME_FROM.search(line)) and count_of(some_from.group(1)) < len(lists_joined(parts)):
            # "For the Atmospheric and Oceanic Sciences minor, one course selected from
            # the following is also required"
            node = {"type": "choose", "count": count_of(some_from.group(1)), "items": lists_joined(parts)}
        else:
            node = {"type": "all", "items": or_pairs(parts, line)}
        if node is not None and node["type"] == "choose":
            node = counted_across(node)
            node = one_may_come_from(node, parts)
        if node is not None and node["type"] == "all" and (total := IN_ALL.match(line)) and self.subject_code(total.group(2)):
            # "At least 10 upper-division history courses, including:" the parts
            # below, and 10 in all: a count over every upper-division course in the
            # subject that also counts the courses the parts take (may_share).
            node["items"] = node["items"] + [{
                "type": "choose", "count": count_of(total.group(1)), "may_share": True,
                "label": "%s upper-division %s courses in all" % (total.group(1), total.group(2)),
                "items": [{"type": "any", "subject": self.subject_code(total.group(2)), "level": "upper"}]}]
        petition = [c["code"] for p in parts if p.get("optional") and re.search(r"\bonly (?:by|be) petition\b", p.get("notes") or p.get("_line") or "", re.I)
                    for c in courses_in(p) if c["type"] == "course"]
        if petition and node is not None:
            # "Greek 197 and 199 may be applied only by petition": not counted
            # from the ranges beside it (the petition group shows them).
            def leave_out(item):
                if item["type"] in ("range", "any"):
                    mine = [c for c in petition if c.rsplit(" ", 1)[0] == item["subject"]]
                    if mine:
                        item["except"] = sorted(set(item.get("except", [])) | set(mine))
                for sub in item.get("items", []) if not item.get("optional") else []:
                    leave_out(sub)
            leave_out(node)
        for part in parts:
            part.pop("_plain", None)
            part.pop("_line", None)
        if node is not None and node["type"] in ("all", "choose", "units"):
            # Optional groups count only where the major requires them as a whole:
            # inside a choice, "the honors series" is one of the ways to meet it.
            # (Not a substitution, "Earth, Planetary, and Space Sciences 1 may be
            # substituted with ...": with_substitutes() makes it an option of the
            # course it replaces, so the two don't count as two of the three.)
            for part in node["items"]:
                own = (part.get("_line") or part.get("notes") or "").strip()
                if node["type"] != "all" and part.get("optional") and \
                        not (SUBSTITUTE_FOR.match(own) or SUBSTITUTE_WITH.match(own) or SUBSTITUTE_SERIES.search(own)):
                    del part["optional"]
        if node is not None and node["type"] != "text" and (OPTIONAL_TITLE.search(title) or
                                                       (not IMPERATIVE.match(line) and OPTIONAL_LINE.search(line)) or
                                                       RECOMMENDED_LINE.search(line)):
            node["optional"] = True
        if node is None:
            return None
        if node["type"] != "text" and title:
            node["label"] = title
        if node["type"] != "text" and line and (not ALL_RULE.match(line) or says_more(line) or (
                # ("Complete a total of 10 courses … Five courses must be from labor studies":
                # a list with a limit keeps the rule that states it.)
                node["type"] in ("choose", "units")
                and any(rule.search(re.sub(r"\s*\([^()]*\)", "", line)) for _, rule, _ in LIMIT_RULES))):
            node["notes"] = line
        if node["type"] in ("choose", "units"):
            # A list joined into this one keeps its own limits: "Management: No more
            # than two management courses may be applied" under the Economics electives.
            kept = [p.get("notes") for p in parts if p["type"] == "all" and p not in node["items"] and p.get("notes")
                    and any(rule.search(p["notes"]) for _, rule, _ in LIMIT_RULES)]
            if kept:
                node["notes"] = " ".join([node.get("notes") or ""] + kept).strip()
        if node["type"] == "units" and float(node["units"]).is_integer():
            node["units"] = int(node["units"])
        return node


SUBJECT_NAMES = set()     # "Mathematics", "Economics", … (filled in main)
CATALOG = {}              # code -> course record (filled in main)
SUBJECT_CODES = {}        # code -> name
TWINS = {}     # cross-listed course -> the codes it's also listed as (filled in main)


def twins_as_one(items):
    """C&EE M20 and MECH&AE M20 are one course listed by two departments:
    both in an "all" become a "one of" them."""
    out = []
    for item in items:
        twin = next((o for o in out if o["type"] == "course" and item["type"] == "course"
                     and item.get("code") in TWINS.get(o.get("code"), ())), None)
        if twin is not None:
            out[out.index(twin)] = {"type": "choose", "count": 1, "items": [twin, item]}
        else:
            out.append(item)
    return out


# Limits a list's rule carries in words, which the planner counts by:
#   "Only one course from Psychology 155A or 155B may be applied"   at most 1 of them
#   "no more than two courses from …"                                at most 2
#   "with at least one course in astronomy", "one of which must be 115B, 131B, …"
#                                                                    at least 1 of them
LIMIT_RULES = [
    ("most", re.compile(r"\bonly one (?:course )?(?:from|of) (?P<what>[^.;:]+?) (?:may|can) (?:be applied|apply|count)", re.I), 1),
    ("most", re.compile(r"\bno more than (?P<n>\w+) (?:courses? )?(?:may be (?:selected|applied|taken) )?(?:from|of|in) (?P<what>[^.;:]+)", re.I), None),
    ("most", re.compile(r"\b(?:no more than|a maximum of) (?P<n>\w+) (?P<what>[a-z][\w ]*?) courses? may be (?:applied|counted|taken)", re.I), None),
    # "Credit for both Chemical Engineering 102A and Mechanical and Aerospace Engineering 105A is not allowed."
    ("most", re.compile(r"\bcredit for both (?P<what>[^.;:]+?) is not allowed", re.I), 1),
    # "Management 130A is not open for credit to students with credit for Economics 106F."
    ("most", re.compile(r"(?P<what>\b[A-Z][A-Za-z&]*(?: [A-Za-z&]+)* [A-Z]{0,2}\d+[A-Z]* is not open for credit to students with credit for [A-Z][A-Za-z&]*(?: [A-Za-z&]+)* [A-Z]{0,2}\d+[A-Z]*)"), 1),
    ("least", re.compile(r"\bat least (?P<n>one|two|three|four|\d+) (?:(?:additional |upper-division )*courser?s? )?(?:must be )?(?:in|from) (?P<what>[^.;:]+)", re.I), None),
    ("least", re.compile(r"\b(?P<n>one|two|three|four) of which must be (?:in |from )?(?:the )?(?P<what>(?:(?!\s+and\s+\w+\s+of\s+which)[^.;:])+)", re.I), None),
    # "Five courses (20 units) must be from labor studies."
    ("least", re.compile(r"\b(?P<n>one|two|three|four|five|six|\d+) courses? must be (?:in|from) (?P<what>[^.;:]+)", re.I), None),
]


def named_courses(words, codes, own_subject=None):
    """The courses among `codes` that the words name: "Psychology 155A or 155B",
    "Computer Science 180 or Mathematics 182", "Greek 100 through 133",
    "astronomy" (a whole subject)."""
    names = sorted(((n.lower(), c) for c, n in SUBJECT_CODES.items()), key=lambda x: -len(x[0]))
    found, subject = set(), own_subject
    text = words.lower()
    at = 0
    while at < len(text):
        # (A whole word: "Physiological Sciences" names "Physiological Science", with its "s".)
        name = next(((n, c) for n, c in names if text.startswith(n, at) and (at == 0 or not text[at - 1].isalpha())
                     and not re.match(r"[a-rt-z]|s[a-z]", text[at + len(n):at + len(n) + 2])), None)
        if name:
            subject = name[1]
            at += len(name[0])
            if text[at:at + 1] == "s":
                at += 1
            # A subject named with no numbers after it means all its courses ("in astronomy").
            if not re.match(r"\s+(?:[cm]{0,2}\d)", text[at:]):
                found |= {c for c in codes if c.rsplit(" ", 1)[0] == subject}
            continue
        span = re.match(r"([a-z]{0,2}\d+[a-z]*)(?:\s+through\s+([a-z]{0,2}\d+[a-z]*))?", text[at:])
        if span and (at == 0 or not text[at - 1].isalnum()):
            if subject:
                low, high = span.group(1).upper(), (span.group(2) or span.group(1)).upper()
                if span.group(2):
                    lo, hi = int(re.sub(r"\D", "", re.match(r"[A-Z]*\d+", low).group(0))), int(re.sub(r"\D", "", re.match(r"[A-Z]*\d+", high).group(0)))
                    found |= {c for c in codes if c.rsplit(" ", 1)[0] == subject and lo <= code_parts(c)[1] <= hi}
                else:
                    found |= {c for c in codes if c == subject + " " + low}
            at += len(span.group(0))
            continue
        at += 1
    return sorted(found)


def course_item(code):
    """A course node made after the lists were expanded (with its status, as expand gives)."""
    return {"type": "course", "code": code, "status": "active" if code in CATALOG else "inactive"}


SUBSTITUTE_FOR = re.compile(r"^(?:Any course from )?(?P<subs>.+?) may be substituted for (?P<targets>.+?)(?:,? respectively)?\.?$", re.I)
SUBSTITUTE_WITH = re.compile(r"^(?P<targets>.+?) may be substituted with (?P<subs>[^.:]+)", re.I)
SUBSTITUTE_SERIES = re.compile(r"\bmay substitute courses from the (?P<subs>.+?) for the (?P<targets>.+?)\.", re.I)


def with_substitutes(requirement):
    """"Chemistry 20AH or 20BH may be substituted for 20A or 20B respectively",
    "Greek 16 may be substituted for Greek 1, 2, 3", "Psychology 115 may be
    substituted with Psychology M117A, M117B, M117C": the course it replaces
    becomes "the course or its substitute", so a student who takes the
    substitute is done. (The substitution group itself goes.)"""
    def courses(node):
        if node.get("type") == "course":
            return [node] if node.get("code") else []
        if node.get("optional"):
            return []
        return [c for i in node.get("items", []) for c in courses(i)]

    def find_targets(words, candidates, hint):
        """The courses the words name, among the section's courses."""
        codes = sorted({c["code"] for c in candidates})
        for subject in [hint] + sorted({c.rsplit(" ", 1)[0] for c in codes}):
            found = named_courses(words, codes, subject)
            if found:
                return found
        return []

    def substitution(node):
        notes = (node.get("notes") or "").strip()
        # (Every course in the group, nested substitution groups too.)
        def every(n):
            return [n["code"]] if n.get("type") == "course" and n.get("code") else [c for i in n.get("items", []) for c in every(i)]
        subs = list(dict.fromkeys(every(node)))
        if not subs:
            return None
        series = SUBSTITUTE_SERIES.search(notes)
        if series:
            # "the Physics 1 honors series for the Physics 1 series": 1AH for 1A, …
            return [([c[:-1]], [c]) for c in subs if c.endswith("H")], "pairs"
        found = SUBSTITUTE_FOR.match(notes) or SUBSTITUTE_WITH.match(notes)
        if not found:
            return None
        one_of = bool(re.search(r"\ba course from\b|\bany course\b|\bor\b", found.group("subs"), re.I))
        return (found.group("targets"), subs, "respectively" in notes.lower(), one_of), "words"

    def replace(node, targets, option):
        """Each target course in the tree -> "target or option"; targets that
        sit together in one list are replaced together."""
        if node.get("type") not in ("all", "choose", "units") or node.get("optional"):
            return node
        items = node["items"]
        here = [i for i, item in enumerate(items) if item.get("type") == "course" and item.get("code") in targets]
        if here and len(here) == len(targets):
            first = here[0]
            original = items[first] if len(targets) == 1 else \
                {"type": "all", "label": ", ".join(targets), "items": [items[i] for i in here]}
            choice = {"type": "choose", "count": 1, "label": " or ".join([original.get("label") or original.get("code"), option.get("label") or option.get("code")]),
                      "items": [original, option]}
            items = [choice if i == first else item for i, item in enumerate(items) if i == first or i not in here]
            return dict(node, items=items)
        return dict(node, items=[replace(item, targets, option) for item in items])

    def scoped(root, mark, targets, option):
        """Replace the targets only under the nearest list around the group
        that has them: a substitution for one minor's EPS SCI 1 isn't one
        for another minor's."""
        def path_to(node, trail):
            if node.get("_substitution") == mark:
                return trail
            for item in node.get("items", []):
                found = path_to(item, trail + [node])
                if found is not None:
                    return found
            return None
        trail = path_to(root, []) or [root]
        for ancestor in reversed(trail):
            if {c["code"] for c in courses(ancestor)} >= set(targets):
                fixed = replace(ancestor, targets, option)
                return swap(root, ancestor, fixed)
        return root

    def swap(node, old, new):
        if node is old:
            return new
        if node.get("type") not in ("all", "choose", "units"):
            return node
        return dict(node, items=[swap(i, old, new) for i in node["items"]])

    def drop(node, mark):
        if node.get("type") not in ("all", "choose", "units"):
            return node
        return dict(node, items=[drop(i, mark) for i in node["items"] if i.get("_substitution") != mark])

    def walk(node, out):
        if node.get("type") not in ("all", "choose", "units"):
            return
        if node.get("optional") and re.search(r"substitut", (node.get("notes") or "") + " " + (node.get("label") or ""), re.I):
            out.append(node)
            return
        for item in node["items"]:
            walk(item, out)

    groups = []
    walk(requirement, groups)
    # (Marked, as the tree is copied while it's rewritten.)
    for number, group in enumerate(groups):
        group["_substitution"] = number + 1
    for group in groups:
        read = substitution(group)
        if not read:
            continue
        candidates = courses(requirement)
        have = {c["code"] for c in candidates}
        done = False
        if read[1] == "pairs":
            pairs = [(t, s) for t, s in read[0] if t[0] in have]
            for target, sub in pairs:
                requirement = scoped(requirement, group["_substitution"], target, course_item(sub[0]))
            done = bool(pairs)
        else:
            words, subs, respectively, one_of = read[0]
            targets = find_targets(words, candidates, subs[0].rsplit(" ", 1)[0])
            if respectively and len(targets) == len(subs):
                for target, sub in zip(sorted(targets), sorted(subs)):
                    requirement = scoped(requirement, group["_substitution"], [target], course_item(sub))
                done = True
            elif targets:
                if one_of and len(subs) > 1:
                    option = {"type": "choose", "count": 1, "label": "Substitute: one of " + ", ".join(subs[:3]) + (" …" if len(subs) > 3 else ""),
                              "items": [course_item(c) for c in subs]}
                elif len(subs) == 1:
                    option = course_item(subs[0])
                else:
                    option = {"type": "all", "label": ", ".join(subs), "items": [course_item(c) for c in subs]}
                before = json.dumps(requirement)
                requirement = scoped(requirement, group["_substitution"], targets, option)
                done = json.dumps(requirement) != before
        if done:
            requirement = drop(requirement, group["_substitution"])

    def unmark(node):
        node.pop("_substitution", None)
        for item in node.get("items", []):
            unmark(item)
    unmark(requirement)
    return requirement


def without_number(node, number, inside=False):
    """Elective lists without the courses numbered so: "The 198 course may
    not be counted as an elective" (Public Health 198, any 198 of the school)."""
    if node.get("type") not in ("all", "choose", "units") or node.get("optional"):
        return node
    inside = inside or bool(re.search(r"\belectives?\b", node.get("label") or "", re.I))
    items = [i for i in node["items"] if not (inside and i.get("type") == "course"
                                             and re.fullmatch(r"[A-Z]{0,2}" + number + r"[A-Z]*", (i.get("code") or " ").rsplit(" ", 1)[-1]))]
    return dict(node, items=[without_number(i, number, inside) for i in items])


def without_siblings(node, number, letter, requirement):
    """Lists for the named requirement ("upper-division classical civilization")
    without the other courses of the pair: 198A, when only 198B may be applied."""
    if node.get("type") not in ("all", "choose", "units") or node.get("optional"):
        return node
    named = requirement.lower() in ((node.get("label") or "") + " " + (node.get("notes") or "")).lower()
    items = []
    for item in node["items"]:
        code = item.get("code") or ""
        if named and item["type"] == "course" and re.fullmatch(r"[A-Z&]+(?: [A-Z&]+)* " + number + r"[A-Z]", code) \
                and not code.endswith(number + letter):
            continue
        items.append(without_siblings(item, number, letter, requirement))
    return dict(node, items=items)


def max_units(code):
    info = CATALOG.get(code) or {}
    return max((float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(info.get("units") or ""))), default=4)


def min_units(code):
    info = CATALOG.get(code) or {}
    return min((float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(info.get("units") or ""))), default=4)


def unit_limits(node, codes, own):
    """Limits counted in units: "up to 8 units of Computer Science 188",
    "Only 4 units of Ecology and Evolutionary Biology 124A may be applied",
    "at least 8 units must be upper-division EC ENGR"."""
    notes = node.get("notes") or ""
    found = []
    for cap in re.finditer(r"\b(?:up to|only|a maximum of|maximum of|no more than) (\d+) units of (?P<what>[^.;:]+?)"
                           r"(?=\s+(?:may|are|can|is)\b|[.;:)]|$)", notes, re.I):
        named = named_courses(cap.group("what"), codes, own)
        # (The first cap only: a second, "for students completing 177C instead", is another path's.)
        if named and not any(f["codes"] == named for f in found):
            found.append({"most": int(cap.group(1)), "codes": named, "units": True})
    for least in re.finditer(r"\bat least (\d+) units must be (?:from |in )?(?P<what>[^.;:]+)", notes, re.I):
        what = least.group("what")
        # (A subject written as its code: "upper-division EC ENGR".)
        subjects = [code for code in SUBJECT_CODES if re.search(r"(?<![A-Z&])" + re.escape(code) + r"(?![A-Z&])", what)]
        named = sorted(c for c in codes if c.rsplit(" ", 1)[0] in subjects) if subjects else named_courses(what, codes, own)
        if re.match(r"upper[- ]division\b", what, re.I):
            named = [c for c in named if (CATALOG.get(c) or {}).get("level") == "upper"]
        if named and len(named) < len(codes):
            found.append({"least": int(least.group(1)), "codes": named, "units": True})
    return found


def unit_minimum(node):
    """"Select six courses (minimum 24 units)": the list's units in all, kept
    only where the list has courses too small to make it by count alone."""
    if node.get("type") != "choose" or node.get("count", 1) < 2:
        return None
    notes = node.get("notes") or ""
    total = None
    numbers = r"\d+|" + "|".join(NUMBER_WORDS)
    for stated in re.finditer(r"\b(" + numbers + r") (?:[\w-]+ ){0,4}courses? \((?:minimum (?:of )?)?(\d+) units(?: minimum)?\)", notes, re.I):
        word = stated.group(1).lower()
        if count_of(word) == node["count"]:
            total = int(stated.group(2))
            break
    if total is None:
        bare = re.search(r"\bminimum (?:of )?(\d+) units\b(?! each)", notes, re.I)
        if bare and int(bare.group(1)) >= 2 * node["count"]:
            total = int(bare.group(1))
    if not total:
        return None
    # (A course that can be taken for fewer units counts: SOC GEN 199 is 2 to 4.)
    small = [i for i in node["items"] if i["type"] == "course" and min_units(i["code"]) < total / node["count"]]
    return total if small else None


def series_weights(node):
    """"Courses 100A, 100B, and 100C, or course 100S" in a count of courses:
    100S stands for the three (counts as 3), and only one of the two ways counts."""
    if node.get("type") != "choose" or node.get("count", 1) < 2:
        return node
    for found in re.finditer(r"\b(\d+)([A-Z]), (\d+)([A-Z]), and (\d+)([A-Z]),? or (?:course )?(\d+)([A-Z]+)\b", node.get("notes") or ""):
        numbers = {found.group(1), found.group(3), found.group(5), found.group(7)}
        if len(numbers) != 1:
            continue
        number = found.group(1)
        series = [number + found.group(2), number + found.group(4), number + found.group(6)]
        single = number + found.group(8)
        by_number = {i["code"].rsplit(" ", 1)[-1]: i for i in node["items"] if i["type"] == "course"}
        if not all(n in by_number for n in series):
            continue
        subject = by_number[series[0]]["code"].rsplit(" ", 1)[0]
        if single not in by_number and subject + " " + single in CATALOG:
            # (The rule names it though the list leaves it out: Korean 101I.)
            node["items"] = node["items"] + [course_item(subject + " " + single)]
            by_number[single] = node["items"][-1]
        if single not in by_number:
            continue
        by_number[single]["weight"] = 3
        codes = [by_number[n]["code"] for n in series + [single]]
        node.setdefault("limits", []).append({"most": 3, "codes": codes})
    return node


def with_limits(node):
    """The node with "limits" read from its notes, on lists the planner counts."""
    if node is None or node["type"] not in ("all", "choose", "units"):
        return node
    node = dict(node, items=[with_limits(i) for i in node["items"]])
    # (Pairs joined first: two 2-unit courses taken together pass a 4-unit floor.)
    together = re.search(r"\b([A-Z]{0,2}\d+[A-Z]*)\s+and\s+([A-Z]{0,2}\d+[A-Z]*)\s+may be (?:applied|taken) together as (?:a single|one) course",
                         node.get("notes") or "")
    if together and node["type"] in ("choose", "units"):
        node["items"] = applied_together(node["items"], together.group(0))
    # "Linguistics 100 through 199, minimum 4 graded units": the list keeps only
    # courses that can be taken for 4 units, and (if graded) not those graded
    # only pass/no pass (LING 110G is 2 units, S/U; LING 195 is P/NP).
    minimum = re.search(r"\bminimum (?:of )?(\d+) (graded )?units\b", node.get("notes") or "", re.I) or \
        re.search(r"\bminimum (?:\w+ )?(\d+)-unit ()courses\b", node.get("notes") or "", re.I)
    # (Only a minimum for each course: "minimum 4 units each", or over one
    # course. "Select six courses (minimum 24 units)" is a total, not a floor.)
    per_course = minimum and (re.search(r"\bminimum (?:of )?\d+ (?:graded )?units each\b|\btaken for a minimum\b|\d-unit courses\b",
                                        node.get("notes") or "", re.I)
                              or (node["type"] == "choose" and node.get("count", 1) == 1))
    if per_course and node["type"] in ("choose", "units"):
        floor = int(minimum.group(1))

        def counts(item):
            if item["type"] != "course" or item.get("code") not in CATALOG:
                return True
            info = CATALOG[item["code"]]
            most = max((float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(info.get("units") or ""))), default=floor)
            if most < floor:
                return False
            if minimum.group(2) and re.search(r"\b(?:P/NP|S/U) grading\.", info.get("description") or ""):
                return False
            return True
        kept = [i for i in node["items"] if counts(i)]
        if any(i["type"] == "course" for i in kept) or not any(i["type"] == "course" for i in node["items"]):
            node["items"] = kept
    if node["type"] in ("choose", "units") and node.get("notes"):
        codes = {c.get("code") for c in courses_in(node) if c.get("code")}
        # (Numbers with no subject, "from 197, 198A, or 199", are in the list's own subject.)
        subjects = [c.rsplit(" ", 1)[0] for c in codes]
        own = max(set(subjects), key=subjects.count) if subjects else None
        notes = re.sub(r"\s*\([^()]*\)", "", node["notes"])
        # ("Japanese CM123 or CM 127": a number with a space after its letters.)
        notes = re.sub(r"\b(C|M|CM)\s+(\d)", r"\1\2", notes)
        limits = []
        for kind, rule, fixed in LIMIT_RULES:
            for found in rule.finditer(notes):
                count = fixed or count_of(found.group("n")) if (fixed or found.group("n").lower() in NUMBER_WORDS or found.group("n").isdigit()) else None
                if not count or re.search(r"\bunits?\b", found.group(0), re.I):
                    continue
                if re.match(r"upper[- ]division\b(?!\s+[a-z]+\s+courses)", found.group("what"), re.I):
                    # "two of which must be upper-division": the list's upper-division courses.
                    named = sorted(c for c in codes if CATALOG.get(c, {}).get("level") == "upper")
                else:
                    named = named_courses(found.group("what"), codes, own)
                # (An "at least" as large as the list's own count, "one additional course
                # from 101 through 119" on a list of one, just restates the list.)
                if kind == "least" and node["type"] == "choose" and count >= node["count"]:
                    continue
                # (Not one that can't be met: "at least four … including Greek 110 or Latin 110"
                # names two courses for a count of four.)
                if kind == "least" and count > len(named):
                    continue
                if named and len(named) < len(codes):
                    limits.append({kind: count, "codes": named})
        per_department = re.search(r"\bno more than (\w+) courses? (?:may be )?(?:from|in) any one (?:department|subject)", node["notes"], re.I)
        if per_department and (per_department.group(1).lower() in NUMBER_WORDS or per_department.group(1).isdigit()):
            # "No more than two courses may be from any one department": a cap per subject.
            cap = count_of(per_department.group(1))
            by_subject = {}
            for c in sorted(codes):
                by_subject.setdefault(c.rsplit(" ", 1)[0], []).append(c)
            for subject_codes in by_subject.values():
                if len(subject_codes) > cap:
                    limits.append({"most": cap, "codes": subject_codes})
        limits += unit_limits(node, codes, own)
        tutorial = re.search(r"\b(?:no more than|only|at most) (one|two) (?:upper-division )?tutorials?\b", node["notes"], re.I)
        if tutorial:
            tutors = sorted(c for c in codes if re.fullmatch(r"[A-Z]{0,2}19[5-9][A-Z]*", c.rsplit(" ", 1)[-1]))
            if 1 < len(tutors) < len(codes):
                limits.append({"most": count_of(tutorial.group(1)), "codes": tutors})
        if limits:
            merged = []
            for limit in (node.get("limits") or []) + limits:
                if limit not in merged:
                    merged.append(limit)
            node["limits"] = merged
    if node["type"] == "choose":
        total = unit_minimum(node)
        if total:
            node["min_units"] = total
        node = series_weights(node)
    return node


def pruned(node):
    """The node without lists that match no course (Philosophy's "graduate
    courses 201-219": graduate courses aren't in the undergraduate list), so
    a requirement isn't left that nothing can meet. None if nothing is left."""
    if node["type"] not in ("all", "choose", "units"):
        return node
    items = [kept for kept in (pruned(i) for i in node["items"]) if kept is not None]
    if not items:
        return None
    if node["type"] == "all":
        items = twins_as_one(items)
        # (Biochemistry lists "Chemistry 30 Series" as required and again as an
        # option of "Chemistry 14 or 20 Series"; the option is the required list
        # itself, so it isn't an option.)
        required = [frozenset(c.get("code") for c in courses_in(i)) for i in items if i["type"] == "all"]
        cleaned = []
        for item in items:
            if item["type"] == "choose" and len(item["items"]) > 2:
                kept = [o for o in item["items"]
                        if not (o["type"] == "all" and frozenset(c.get("code") for c in courses_in(o)) in required)]
                if len(kept) < len(item["items"]) and kept:
                    item = dict(item, items=kept)
            cleaned.append(item)
        items = cleaned
    if node["type"] == "choose" and node["count"] > 1:
        # "Select two courses from" a Mathematics range and an Economics range:
        # each range is a long list to pick from, not one option.
        flat = []
        for item in items:
            # (A list named for a subject, "Mathematics", or made from a range; not an
            # area such as "(b) Imperial, Transnational, and Postcolonial Studies".)
            # ("Hebrew or Jewish Studies Elective": subjects joined by "or" is one too; not
            # an area such as "Archaeology and Art".)
            names = re.split(r"\s+or\s+", re.sub(r"\s+(?:electives?|courses?)$", "", (item.get("label") or "").strip(), flags=re.I))
            subject_list = (item.get("expanded_from") or (item.get("label") or "").strip() in SUBJECT_NAMES
                            or (len(names) > 1 and all(n.lower() in {x.lower() for x in SUBJECT_NAMES} for n in names))
                            or re.fullmatch(r"[A-Z&]+(?: [A-Z&]+)* \d+–\d+", (item.get("label") or "").strip())
                            # ("Computer Science 111 through CM186": a range by its title)
                            or re.fullmatch(r"[A-Za-z ,&]+ [A-Z]{0,2}\d+[A-Z]* (?:through|to) [A-Z]{0,2}\d+[A-Z]*",
                                            (item.get("label") or "").strip()))
            if (item["type"] == "choose" and item["count"] == 1 and subject_list and not item.get("optional")
                    and all(i["type"] == "course" for i in item["items"])):
                flat.extend(item["items"])
            else:
                flat.append(item)
        items = flat
    if node["type"] == "all" and len(items) == 1 and not node.get("optional") and items[0]["type"] != "course":
        # (A list holding one list: the inner one, under the outer one's name.)
        inner = dict(items[0])
        if node.get("label") and not inner.get("label"):
            inner["label"] = node["label"]
        # (The outer one's words stay: "Students must complete two quarters of
        # Ethnomusicology 186. Additionally, ... 5 to 10 pages of writing" says
        # more than the inner "taken two times".)
        if node.get("notes") and (not inner.get("notes") or re.fullmatch(r"taken \w+ times", inner["notes"])):
            inner["notes"] = node["notes"]
        return inner
    return dict(node, items=items)


def one_concentration(sections):
    """Chemistry BS lists "Chemistry Concentration" and "Physical Chemistry
    Concentration" as two sections; a student completes one. Two or more
    sections named "... Concentration" (or Option, Track) become one section,
    "Concentration", that's a "one of"."""
    named = re.compile(r"\b(?:concentration|option|track|plan)$", re.IGNORECASE)
    picks = [s for s in sections if named.search(s["name"]) and not s.get("optional")]
    # One concentration that is a whole program of its own (its own Preparation
    # and Major, like Chemistry/Materials Science's Organic Materials
    # Concentration) is the other way through: the major's own Preparation and
    # Major, or the concentration.
    if len(picks) == 1:
        inner = [(i.get("label") or "") for i in picks[0]["requirement"].get("items", [])]
        standard = [s for s in sections if s["name"] in ("Preparation for the Major", "The Major")]
        if any("Preparation" in l for l in inner) and any("Major" in l for l in inner) and len(standard) == 2:
            choice = {"type": "choose", "count": 1, "label": "One way through the major", "items": [
                {"type": "all", "label": "The major's own program",
                 "items": [dict(s["requirement"], label=s["name"]) for s in standard]},
                dict(picks[0]["requirement"], label=picks[0]["name"])]}
            rest = [s for s in sections if s not in picks and s not in standard]
            return [{"name": "Program", "requirement": choice}] + rest
    if len(picks) < 2:
        return sections
    choice = {"type": "choose", "count": 1, "label": "One concentration",
              "items": [dict(s["requirement"], label=s["name"]) for s in picks]}
    section = {"name": "Concentration", "requirement": choice}
    if all(re.search(r"\bplan$", s["name"], re.IGNORECASE) for s in picks):
        # (Named plans beside the major's own general plan, as in Mathematics/
        # Applied Science, are ways a student may choose, not something extra.)
        choice["label"] = "One plan (or the general plan)"
        choice["optional"] = True
        section = {"name": "Plans", "requirement": choice, "optional": True}
    at = sections.index(picks[0])
    rest = [s for s in sections if s not in picks]
    return rest[:at] + [section] + rest[at:]


def whole(number):
    """12.0 -> 12; 2.5 stays."""
    return int(number) if float(number).is_integer() else number


def line_alternatives(parts, line):
    """"Select course 191, or two courses from 198A and 198B, or 199A and 199B":
    the listed courses as options (each a course or an "all"), if the line's
    "or" splits them cleanly (every course in exactly one option); else None."""
    if len(parts) < 2 or any(p["type"] != "course" for p in parts) or not re.search(r"\bor\b", line):
        return None
    words = re.sub(r"\([^)]*\)", "", line.split(":")[0])
    chunks = re.split(r",?\s+or\s+", words)
    # ("Mathematics 31A or 31AL and Mathematics 31B" is a pair and a course:
    # or_pairs. Here the "or" must be the loosest: after a comma, or after an "and".)
    if len(chunks) < 2 or not (re.search(r",\s+or\b", words) or re.search(r"\band\b", chunks[0])):
        return None
    by_number = {p["code"].rsplit(" ", 1)[-1]: p for p in parts}
    options, used = [], set()
    for chunk in chunks:
        found = [by_number[n] for n in re.findall(r"\b([A-Z]{0,2}\d+[A-Z]*)\b", chunk) if n in by_number]
        if not found or any(p["code"] in used for p in found):
            return None
        used.update(p["code"] for p in found)
        options.append(found[0] if len(found) == 1 else {"type": "all", "items": found})
    return options if len(used) == len(parts) else None


def numbered(parts, words):
    """The courses in `parts` whose numbers the words name ("Theater 50A, 50B, or 50D")."""
    numbers = set(re.findall(r"\b([A-Z]{0,2}\d+[A-Z]*)\b", words))
    return [p for p in parts if p["type"] == "course" and p["code"].rsplit(" ", 1)[-1] in numbers]


def subject_of(course):
    return course["code"].rsplit(" ", 1)[0]


def courses_needed(node):
    """About how many courses a node asks for (units at 4 a course)."""
    if node["type"] in ("course", "range", "any"):
        return 1
    if node["type"] == "text" or node.get("optional") or "items" not in node:
        return 0
    if node["type"] == "choose":
        return node["count"]
    if node["type"] == "units":
        return max(1, round(node["units"] / 4))
    return sum(courses_needed(i) for i in node["items"])


def courses_in(node):
    """Every course (or course range) inside a node."""
    if node["type"] in ("course", "range", "any"):
        return [node]
    return [c for i in node.get("items", []) for c in courses_in(i)]


def counted_across(node):
    """"Complete nine courses from the following tracks and one capstone",
    "Select seven courses" over "three from group 1" and "three from group 2":
    the count is spread over parts that each have a rule of their own. A
    "choose" counts whole parts, so that could never be met. If the parts
    ask for the count between them, all of them are needed; if they ask for
    fewer, all of them plus the rest from any of their courses."""
    parts = [p for p in node["items"] if p["type"] != "text"]
    # (Lists with no rule of their own are one list, not parts with counts: see lists_joined.)
    if (not parts or any(p["type"] in ("course", "range", "any") or p.get("_plain") for p in parts)
            or node["count"] <= len(parts)):
        return node
    asked = sum(courses_needed(p) for p in parts)
    if asked >= node["count"]:
        return {k: v for k, v in dict(node, type="all").items() if k != "count"}
    extra = {"type": "choose", "count": node["count"] - asked, "label": "Additional courses",
             "items": [dict(c) for c in courses_in({"type": "all", "items": parts})]}
    out = {k: v for k, v in dict(node, type="all").items() if k != "count"}
    out["items"] = node["items"] + [extra]
    return out


def one_of_kind(parts, line):
    """A student completes one minor, one plan: "For the Conservation Biology
    minor, … is also required", "Plan I—Research Immersion" and "Plan II—
    Advanced Independent Research". Two or more such parts become one "one of"."""
    def kind(part):
        label = (part.get("label") or "").strip()
        own = part.get("_line") or ""
        if re.search(r"\bminor$", label, re.IGNORECASE) or re.match(r"(?:For|Required for) the [^,]* minor\b", own, re.IGNORECASE) \
                or re.match(r"Required for the .* minor", label, re.IGNORECASE):
            return "minor"
        if re.match(r"(?:Plan|Option|Pathway)\s+(?:[IVX]+|\d+|[A-Z])\b", label) or \
                (not line and re.search(r"\b(?:track|plan|option|concentration)$", label, re.IGNORECASE)):
            return "plan"
        return None
    for which in ("minor", "plan"):
        picked = [p for p in parts if p["type"] != "course" and not p.get("optional") and kind(p) == which]
        if len(picked) < 2 or (which == "plan" and len(picked) != len([p for p in parts if p["type"] != "text"])):
            continue
        choice = {"type": "choose", "count": 1, "label": "One " + which, "items": picked}
        at = parts.index(picked[0])
        parts = [p for p in parts if p not in picked]
        parts.insert(at, choice)
    return parts


# (Looser: "Complete one additional upper-division chemistry, electrical
# engineering, or physics laboratory course.")
OPEN_LOOSE = re.compile(r"^(?:Select|Complete)\s+(?:a minimum of\s+|any\s+)?(\d+|" + "|".join(NUMBER_WORDS) +
                        r")\b[^.:;]{0,120}?\b(courses?|electives?)\b", re.IGNORECASE)
# "Upper-division courses in classical civilization": every upper-division course of that subject.
SUBJECT_TEXT = re.compile(r"^Upper-division courses in ([a-z ,&]+?)\.?$", re.IGNORECASE)


def open_list(text):
    """"Select three technical breadth courses (12 units) from an approved list"
    -> a "choose 3" with no courses listed ("open"): the planner fills it with
    elective slots. None for a rule with no count, or a language level."""
    found = OPEN_COUNT.match(text.strip()) or OPEN_LOOSE.match(text.strip())
    if not found or re.search(r"\blevel\b|\bproficien|\bequivalent to\b|\bquarter\b", text, re.IGNORECASE):
        return None
    count = count_of(found.group(1))
    if found.group(2).lower() == "units":
        count = max(1, round(count / 4))
    return {"type": "choose", "count": count, "open": True, "items": [{"type": "text", "text": text.strip()}]}


def one_may_come_from(node, parts):
    """"Select three courses from the following … " with a sub-list "One of the
    three courses may be selected from:": the sub-list's courses join the list,
    at most one of them counting."""
    if node["type"] != "choose":
        return node
    items, limits = [], list(node.get("limits") or [])
    for part in node["items"]:
        own = part.get("_line") or ""
        found = re.match(r"(One|Two)\s+of the\s+\w+\s+courses\s+may\s+be\s+(?:selected|taken|chosen)\s+from", own, re.I)
        least = re.match(r"(?:Select|Complete)\s+at least\s+(\w+)\s+of the following", own, re.I)
        if found and part["type"] in ("choose", "all"):
            courses = [dict(c) for c in courses_in(part)]
            items.extend(courses)
            limits.append({"most": count_of(found.group(1)), "codes": [c["code"] for c in courses if c.get("code")]})
        elif least and part["type"] == "choose" and least.group(1).lower() in NUMBER_WORDS:
            # "Select five courses …, of which at least two" with the sub-list
            # "Select at least two of the following": one list, at least two from it.
            courses = [dict(c) for c in courses_in(part)]
            items.extend(courses)
            limits.append({"least": count_of(least.group(1)), "codes": [c["code"] for c in courses if c.get("code")]})
        else:
            items.append(part)
    if len(items) == len(node["items"]) and not limits:
        return node
    out = dict(node, items=items)
    if limits:
        out["limits"] = limits
    return out


def with_preceding(parts):
    """"Complete 10 additional units from the preceding two course lists or from
    the following": the lists before it count too."""
    out = []
    for at, part in enumerate(parts):
        own = part.get("_line") or ""
        groups = re.search(r"\bfrom either group (\d) or group (\d)\b", own, re.I)
        if groups and part["type"] == "choose":
            # "Select one additional course from either group 1 or group 2": the
            # courses of the lists called "… Group 1" and "… Group 2".
            wanted = re.compile(r"\bgroup\s*(?:%s|%s)\b" % (groups.group(1), groups.group(2)), re.I)
            found = []

            def gather(node):
                if wanted.search(node.get("label") or ""):
                    found.extend(c for c in courses_in(node) if c["type"] == "course")
                    return
                for child in node.get("items") or []:
                    gather(child)
            for other in parts:
                if other is not part:
                    gather(other)
            if found:
                seen, items = set(), []
                for c in found:
                    if c.get("code") not in seen:
                        seen.add(c.get("code"))
                        items.append(dict(c))
                part = {k: v for k, v in part.items() if k != "open"}
                part["items"] = items
        named = re.search(r"\bfrom the ([a-z][a-z ]+?) list\b", own)
        if named and part["type"] in ("units", "choose") and "preceding" not in named.group(1) and "following" not in named.group(1):
            # "Select one additional course from the focus electives list or from
            # the following list": the list called "Focus Electives" counts too.
            words = named.group(1).lower()
            source = [q for q in parts[:at] if words in (q.get("label") or "").lower()]
            if source:
                have = {c.get("code") for c in courses_in(part)}
                extra = [dict(c) for q in source for c in courses_in(q) if c["type"] == "course" and c.get("code") not in have]
                part = dict(part, items=part["items"] + extra)
        # (The names in the sentence that says "from", and a name, not a subject
        # before a number: "from Earth, Planetary, and Space Sciences 101 through 188".)
        after_from = re.search(r"\bfrom\b((?:[^.]|\.(?=\d))*)", own, re.I)
        after_from = after_from.group(1).lower() if after_from else ""
        # ("… from the following list or the required course list": the list called "Required …")
        required_list = re.search(r"\bthe required (?:course )?list\b", after_from)
        by_name = [q for q in parts[:at] if required_list and q["type"] in ("units", "choose", "all")
                   and (q.get("label") or "").lower().startswith("required")]
        by_name += [q for q in parts[:at] if len(q.get("label") or "") >= 8 and q["type"] in ("units", "choose", "all") and q not in by_name
                   and re.search(r"\b" + re.escape(re.sub(r"\s+courses?$", "", q["label"].lower())) + r"s?(?=\s*(?:[,;:]|\bor\b|\band\b|\blists?\b|\bgroups?\b|\bcourses?\b(?!\s*[a-z]{0,2}\d)|\bcategor|\bsubject area\b|$))", after_from)]
        if by_name and part["type"] in ("units", "choose"):
            # "Complete two upper-division elective courses selected from Digital
            # Humanities Core, Humanities Core, …": the lists of those names count too.
            have = {json.dumps(c, sort_keys=True) for c in courses_in(part)}
            extra = []
            for q in by_name:
                for c in courses_in(q):
                    if json.dumps(c, sort_keys=True) not in have:
                        have.add(json.dumps(c, sort_keys=True))
                        extra.append(dict(c))
            part = dict(part, items=part["items"] + extra)
        if part["type"] in ("units", "choose") and re.search(r"\bpreceding\b(?:\s+\w+){0,2}\s+lists?\b", own) \
                and not re.search(r"\bexcept\b[^.;]*\bpreceding\b", own):
            named = {json.dumps(c, sort_keys=True) for c in courses_in(part)}
            earlier = []
            for q in parts[:at]:
                for c in courses_in(q) if q["type"] in ("units", "choose") else []:
                    if json.dumps(c, sort_keys=True) not in named:
                        named.add(json.dumps(c, sort_keys=True))
                        earlier.append(dict(c))
            part = dict(part, items=part["items"] + earlier)
        out.append(part)
    return out


def applied_together(parts, line):
    """"Atmospheric and Oceanic Sciences M192A and 192B may be applied together
    as a single course": the two become one option ("all" of both)."""
    found = re.search(r"\b([A-Z]{0,2}\d+[A-Z]*)\s+and\s+([A-Z]{0,2}\d+[A-Z]*)\s+may be (?:applied|taken) together as (?:a single|one) course",
                      line)
    if not found:
        return parts
    by_number = {p["code"].rsplit(" ", 1)[-1]: p for p in parts if p["type"] == "course"}
    a, b = by_number.get(found.group(1)), by_number.get(found.group(2))
    if a is None or b is None:
        return parts
    out = [p for p in parts if p is not b]
    out[out.index(a)] = {"type": "all", "items": [a, b], "label": a["code"] + " and " + b["code"].rsplit(" ", 1)[-1]}
    return out


def taken_together(parts, line):
    """"Microbiology, Immunology, and Molecular Genetics 100L and 101 must be
    taken together to satisfy requirement", "Disability Studies M172 and
    M172XP, or Nursing M172 and M172XP, must be taken together to satisfy one
    course": each pair is one option ("all" of both), in whichever list of the
    group holds both."""
    found = re.search(r"([^.]*?),?\s+must be taken together\b", line)
    if not found:
        return parts

    def codes_under(items):
        return {n["code"] for item in items for n in courses_in(item) if n.get("code")}
    have = codes_under(parts)
    pairs = [set(named_courses(clause, have)) for clause in re.split(r",?\s+or\s+", found.group(1))]
    pairs = [pair for pair in pairs if len(pair) > 1]

    def regroup(items):
        items = [dict(i, items=regroup(i["items"])) if i.get("items") is not None else i for i in items]
        for pair in pairs:
            members = [i for i in items if i["type"] == "course" and i.get("code") in pair]
            if len(members) != len(pair):
                continue
            first = items.index(members[0])
            items = [i for i in items if not any(i is m for m in members)]
            items.insert(first, {"type": "all", "items": members, "_together": True,
                                 "label": " and ".join([members[0]["code"]] + [m["code"].rsplit(" ", 1)[-1] for m in members[1:]])})
        return items
    return regroup(parts)


def repeated(parts, line):
    """"Complete Music Industry 1 three times and the following six courses":
    that course three times (a "choose 3" of the one course, filled by repeats)."""
    found = re.search(r"\b([A-Z]{0,2}\d+[A-Z]*)\s+(two|three|four|five|six)\s+times\b", line)
    twice = re.search(r"\b([A-Z]{0,2}\d+[A-Z]*)\s+(twice)\b", line)
    if twice and not found:
        # "Complete Spanish M165XP once and M172XP twice"
        found = re.match(r"(\S+) (\S+)", twice.group(1) + " two")
    quarters = re.search(r"\b(two|three|four)\s+(?:quarters|terms)\s+of\s+(?:[A-Z][a-z]+\s+)*([A-Z]{0,2}\d+[A-Z]*)\b", line)
    if quarters:
        # "Complete two quarters of Disability Studies 195CE" (the same: the course twice)
        found = re.match(r"(.*)", quarters.group(2) + " " + quarters.group(1))
        found = re.match(r"(\S+) (\S+)", found.group(1))
    if not found:
        return parts
    out = []
    for part in parts:
        if part["type"] == "course" and part["code"].rsplit(" ", 1)[-1] == found.group(1):
            part = {"type": "choose", "count": count_of(found.group(2)), "items": [part],
                    "notes": "taken " + found.group(2) + " times"}
        out.append(part)
    return out


def lists_joined(parts, keep_series=True):
    """For "N courses from" these lists: the courses of every plain list
    (an "all" that isn't a series), as one list. "Economics 104/104L" or
    "Physics 1 series" stay whole: one of them is one choice."""
    joined = []
    for part in parts:
        series = keep_series and re.search(r"series|sequence|/", part.get("label") or "", re.IGNORECASE)
        if part["type"] == "all" and not series and not part.get("_together") and (not part.get("optional") or part.get("_plain")):
            joined.extend(lists_joined(part["items"], keep_series))
        else:
            joined.append(part)
    return joined


def unwrapped(node):
    """A plain "all" list's items (for joining into a list above it); else the node itself."""
    return list(node["items"]) if node["type"] == "all" else [node]


def or_pairs(parts, line):
    """"Complete Mathematics 31A or 31AL and Mathematics 31B" lists all three
    courses; the line says 31A and 31AL are one choice. Courses the line joins
    with "or" become a "one of"."""
    pairs = re.findall(r"\b([A-Z]{0,2}\d+[A-Z]*)\s+or\s+(?:(?:[A-Z][a-z]+|and)\s+)*([A-Z]{0,2}\d+[A-Z]*)\b", line)
    by_number = {}
    for part in parts:
        if part["type"] == "course":
            by_number.setdefault(part["code"].rsplit(" ", 1)[-1], part)
    out = list(parts)
    for left, right in pairs:
        a, b = by_number.get(left), by_number.get(right)
        if a is None and b is not None:
            # (And "31 or 31AL": the left one is 31A, the one with that number and one more letter.)
            near = [p for n, p in by_number.items() if n != right and re.fullmatch(re.escape(left) + r"[A-Z]", n)]
            near = [p for p in near if right.startswith(p["code"].rsplit(" ", 1)[-1])] or near
            a = near[0] if len(near) == 1 else None
        if b is None and a is not None:
            # (The catalog's "31A or 31L" means 31AL: the number of the left one, the right one's letter.)
            near = [p for n, p in by_number.items() if n != left and n.startswith(re.match(r"[A-Z]*\d+", left).group(0))
                    and n.endswith(re.sub(r"^[A-Z]*\d+", "", right) or "#")]
            b = near[0] if len(near) == 1 else None
        if a is None or b is None or a is b or a not in out or b not in out:
            continue
        at = out.index(a)
        out.remove(b)
        out[at] = {"type": "choose", "count": 1, "items": [a, b]}
    return out


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def main():
    with open(COURSES, encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    translated = {}
    if os.path.exists(TRANSLATED):
        with open(TRANSLATED, encoding="utf-8") as f:
            translated = json.load(f)
    # (UCLA marks a multiple-listed course with M: C&EE M20 and MECH&AE M20 are
    # one course when the number and title match.)
    listed = {}
    for code, info in catalog.items():
        number = code.rsplit(" ", 1)[-1]
        if re.match(r"C?M\d", number):
            listed.setdefault((number, info.get("title", "")), set()).add(code)
    for codes in listed.values():
        for code in codes:
            TWINS[code] = codes - {code}
    for code, info in catalog.items():
        TWINS.setdefault(code, set()).update(info.get("cross_listed") or [])
    CATALOG.update(catalog)
    with open(os.path.join("data", "ucla", "subjects.json"), encoding="utf-8") as f:
        SUBJECT_CODES.update(json.load(f))
        SUBJECT_NAMES.update(SUBJECT_CODES.values())
    with open(SECTION_CHOICES, encoding="utf-8") as f:
        choices = json.load(f)["programs"]
    converter = Converter(subject_ids(), translated, catalog)
    os.makedirs(PROGRAMS_DIR, exist_ok=True)
    for old in glob.glob(os.path.join(PROGRAMS_DIR, "*.json")):
        os.remove(old)
    listing, problems = [], []
    for path in sorted(glob.glob(os.path.join(RAW_MAJORS, "*.json"))):
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        if "Undergraduate" not in json.dumps(record.get("degree_level")):
            continue
        # "Computer Science BS" -> "Computer Science - BS", the form the site
        # shows as "Computer Science (B.S.)" (as UCSB's and UCSD's names).
        name = re.sub(r"\s+(BA|BS|BFA|BM|BMus|BArch)$", r" - \1", record["title"].strip())
        department = (record.get("academic_org") or {}).get("value", "") if isinstance(record.get("academic_org"), dict) else ""
        sections = []
        # "Only course 198B may be applied toward the upper-division classical
        # civilization requirement" (of the honors pair 198A-198B): 198A isn't counted.
        whole_text = plain(json.dumps(record.get("curriculumStructure") or {}))
        only = re.search(r"Only course (\d+)([A-Z]) may be applied toward the ([\w -]+?) requirement", whole_text)
        # "The 198 course may not be counted as an elective course toward the major."
        not_elective = re.search(r"\bThe (\d+) course may not be counted as an elective\b", whole_text)
        for top in (record.get("curriculumStructure") or {}).get("container") or []:
            node = converter.group(top, name)
            if node is None:
                continue
            here = []
            node = converter.subject_texts(node)
            requirement = with_limits(pruned(expand(node, catalog, here, name + " / " + (top.get("title") or ""))))
            if requirement is not None:
                requirement = with_substitutes(requirement)
            if not_elective and requirement is not None:
                requirement = without_number(requirement, not_elective.group(1))
            if only and requirement is not None:
                requirement = without_siblings(requirement, only.group(1), only.group(2), only.group(3))
            problems.extend(here)
            if requirement is None:
                continue
            section = {"name": (top.get("title") or "Requirements").strip(), "requirement": requirement}
            parts = requirement.get("items") if requirement["type"] == "all" else None
            if requirement.get("optional") or (parts and all(p.get("optional") for p in parts)):
                section["optional"] = True
            sections.append(section)
        sections = one_concentration(sections)
        # (Optional sections, such as an honors program, after the required ones.)
        sections.sort(key=lambda section: bool(section.get("optional")))
        page = os.path.basename(path)[:-5]
        program = {"id": "UCLA-" + page, "name": name, "kind": "major", "type": "Bachelor's Degree",
                   "catalog_year": CATALOG_YEAR, "source": SITE + "/major/2026/" + page,
                   "sections": sections, "narrative": []}
        rows.with_replacements(program, choices.get(slug(name)), catalog)
        edits.with_section_choices(program, choices.get(slug(name)), catalog)
        sections = program["sections"]
        target = slug(name) + ".json"
        with open(os.path.join(PROGRAMS_DIR, target), "w", encoding="utf-8") as f:
            json.dump(program, f, indent=1, ensure_ascii=False)
        codes = set(re.findall(r'"code": "([^"]+)"', json.dumps(sections)))
        listing.append({"id": program["id"], "name": name, "kind": "major", "department": department,
                        "file": target, "source": program["source"], "structured": True, "courses": len(codes),
                        "inactive": sum(1 for p in problems if "isn't in the catalog" in p and p.startswith(name)),
                        "unresolved": 0})
    with open(os.path.join(PROGRAMS_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"majors": listing}, f, indent=1, ensure_ascii=False)
    with open(PROSE_OUT, "w", encoding="utf-8") as f:
        json.dump(converter.prose, f, indent=1, ensure_ascii=False)
    print("Wrote %d majors to %s; %d prose rules not yet translated (%s)"
          % (len(listing), PROGRAMS_DIR, len(converter.prose), PROSE_OUT))
    print("%d codes not in the course list" % sum(1 for p in problems if "isn't in the catalog" in p))


if __name__ == "__main__":
    main()
