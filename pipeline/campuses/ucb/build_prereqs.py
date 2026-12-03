"""
build_prereqs.py (UC Berkeley): every course's requisites as a tree.

    python pipeline/campuses/ucb/build_prereqs.py

Reads   data/ucb/raw/courses.json   (from fetch.py: the catalog's own requisite rules)
        data/ucb/raw_courses.json   (from extract.py: the undergraduate courses)
Writes  data/ucb/prereqs.json       the same shape as UCSB's data/prereqs.json

Where the requisites come from
------------------------------
Berkeley's catalog (Coursedog, like UCSB's) stores each requisite as rules:

    {"condition": "completedAnyOf", "name": "COMPSCI 61A, COMPSCI 88, or ENGIN 7.",
     "value": {"condition": "courses", "values": [{"logic": "or", "value": ["1044241", ...]}]}}

"completedAllOf" / "completedAnyOf" name courses by an internal id (the
course's courseGroupId): those are read as they are, no parsing. The rule's
"name" is the same requirement in words; it adds what the ids can't say:
"(may be taken concurrently)" and "or consent of instructor".

"freeformText" rules are English only ("Econ 100B or 101B; and Econ 140 or
141", "Consent of instructor."). They're read by the parser shared with UCSB
and UCSD (pipeline/parser.py), with Berkeley's subject codes, the nicknames
its catalog uses ("Chem", "MCB", "IEOR"), and its course numbers, which can
start with a letter (C100 cross-listed, H195 honors, N1A summer, R1A reading
and composition, W61B online).

A rule whose ids name a course that's no longer in the catalog is read from
its words instead.
"""

import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

from parser import Parser, make_course, make_condition, combine   # noqa: E402

RAW = os.path.join("data", "ucb", "raw", "courses.json")
COURSES = os.path.join("data", "ucb", "raw_courses.json")
OUTPUT = os.path.join("data", "ucb", "prereqs.json")

# Other ways Berkeley's catalog writes a subject before a course number.
# Matching ignores upper and lower case.
SUBJECT_NAMES = {
    "Mathematics": "MATH", "Math": "MATH", "Maths": "MATH",
    "Economics": "ECON", "Econ": "ECON", "Ec": "ECON",
    "Chemistry": "CHEM", "Chem": "CHEM", "CHM": "CHEM",
    "Statistics": "STAT", "Stat": "STAT", "Stats": "STAT",
    "Computer Science": "COMPSCI", "CS": "COMPSCI", "CompSci": "COMPSCI", "Comp Sci": "COMPSCI",
    "Integrative Biology": "INTEGBI", "IB": "INTEGBI",
    "Molecular and Cell Biology": "MCELLBI", "Molecular & Cell Biology": "MCELLBI", "Cell Biology": "MCELLBI",
    "MCB": "MCELLBI",
    "Bioengineering": "BIOENG", "BioE": "BIOENG",
    "Biology": "BIOLOGY", "Bio": "BIOLOGY",
    "Linguistics": "LINGUIS", "Sociology": "SOCIOL", "Anthropology": "ANTHRO",
    "Information": "INFO", "Information Science": "INFO",
    "Data Science": "DATA", "Data": "DATA",
    "Astronomy": "ASTRON", "Astro": "ASTRON",
    "Electrical Engineering": "ELENG", "EE": "ELENG", "EECS": "EECS",
    "Mechanical Engineering": "MECENG", "ME": "MECENG",
    "Civil Engineering": "CIVENG", "CE": "CIVENG",
    "Chemical Engineering": "CHMENG", "Chem Eng": "CHMENG",
    "Industrial Engineering": "INDENG", "IEOR": "INDENG",
    "Materials Science": "MATSCI", "MSE": "MATSCI",
    "Nuclear Engineering": "NUCENG", "Engineering": "ENGIN",
    "Cognitive Science": "COGSCI", "Psychology": "PSYCH", "Psych": "PSYCH",
    "Public Health": "PBHLTH", "PH": "PBHLTH",
    "Political Science": "POLSCI", "PS": "POLSCI", "Political Economy": "POLECON",
    "Physics": "PHYSICS", "Phys": "PHYSICS",
    "Environmental Design": "ENVDES", "Environmental Economics": "ENVECON", "EnvEcon": "ENVECON",
    "Media Studies": "MEDIAST", "Education": "EDUC", "Rhetoric": "RHETOR",
    "Scandinavian": "SCANDIN", "Near Eastern Studies": "NESTUD", "Jewish Studies": "JEWISH",
    "Architecture": "ARCH", "Landscape Architecture": "LDARCH", "Legal Studies": "LEGALST",
    "Plant Biology": "PLANTBI", "Music": "MUSIC", "MUS": "MUSIC",
    "Philosophy": "PHILOS", "History": "HISTORY", "English": "ENGLISH", "Geography": "GEOG",
    "Undergraduate Interdisciplinary Studies": "UGIS", "Business Administration": "UGBA",
    "Neuroscience": "NEU", "Earth and Planetary Science": "EPS", "Geology": "EPS",
    "Nutritional Science": "NUSCTX", "Nutrition": "NUSCTX",
    "College Writing": "COLWRIT", "Ethnic Studies": "ETHSTD", "Art Practice": "ART",
    "Theater": "THEATER", "Film": "FILM", "Classics": "CLASSIC", "Comparative Literature": "COMLIT",
    "Spanish": "SPANISH", "French": "FRENCH", "German": "GERMAN", "Italian": "ITALIAN",
    "Japanese": "JAPAN", "Chinese": "CHINESE", "Korean": "KOREAN", "Latin": "LATIN", "Greek": "GREEK",
    "Hebrew": "HEBREW", "Arabic": "ARABIC", "Persian": "PERSIAN", "Turkish": "TURKISH",
    "Environmental Science, Policy, and Management": "ESPM", "Energy and Resources": "ENERES",
    "Natural Resources": "NATRES", "City Planning": "CYPLAN", "Public Policy": "PUBPOL",
    "Gender and Women's Studies": "GWS", "African American Studies": "AFRICAM",
    "Asian American Studies": "ASAMST", "Chicano Studies": "CHICANO", "Native American Studies": "NATAMST",
    "Global Studies": "GLOBAL", "Letters and Science": "LS", "Social Welfare": "SOCWEL",
    "History of Art": "HISTART", "Art History": "HISTART",
}

# Berkeley's own condition phrasings, tried before the shared ones.
EXTRA_RULES = [
    ("consent", r"(?i:\b(?:consent|permission|approval)\s+of\s+(?:the\s+)?(?:instructor|department|director|faculty\s+sponsor|"
                r"faculty\s+(?:member|advisor|adviser)|major\s+advis[eo]r|program\s+director)(?:\s+(?:and|or)\s+(?:the\s+)?"
                r"(?:instructor|department|director|advis[eo]r))?(?:\s+(?:is\s+)?required)?)"),
    ("consent", r"(?i:\b(?:instructor|departmental|department)\s+(?:consent|permission|approval)(?:\s+(?:is\s+)?required)?)"),
    ("standing", r"(?i:\b(?:upper|lower)[\s-]+division\s+standing\b)"),
    ("standing", r"(?i:\b(?:(?:freshman|first[\s-]year|sophomore|junior|senior|graduate)(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+))*"
                 r"(?:freshman|first[\s-]year|sophomore|junior|senior|graduate)\s+standing\b)"),
    ("standing", r"(?i:\bcompletion\s+of\s+(?:at\s+least\s+)?\d+\s+(?:semester\s+)?units(?:\s+of\s+(?:undergraduate\s+)?(?:study|coursework))?)"),
    ("exam", r"(?i:\b(?:entry\s+level\s+writing|analytical\s+writing\s+placement\s+exam(?:ination)?)(?:\s+requirement)?)"),
    ("exam", r"(?i:\b(?:a\s+)?placement\s+(?:exam|test)(?:ination)?\b[^;.]*?)(?=[;.]|$)"),
    ("restriction", r"(?i:\b(?:open|restricted|limited)\s+(?:only\s+)?to\s+[^;.]*)"),
    ("restriction", r"(?i:\b(?:declared\s+)?[\w ]{0,40}?majors?\s+only\b)"),
    ("other", r"(?i:\breading\s+and\s+composition\s+requirement\b[^;.]*)"),
]

# Words that make a sentence advice, not a requirement: "recommended",
# "helpful but not required", "familiarity with", "at the level of".
ADVICE = re.compile(r"(?i)\b(?:recommended|recommend|helpful|preferred|suggested|encouraged|familiarity|"
                    r"at\s+the\s+level\s+of|not\s+required|is\s+not\s+a\s+prerequisite|background\s+in|"
                    r"knowledge\s+of|experience\s+(?:with|in|coding)|exposure\s+to|useful|desirable|advised|"
                    r"no\s+previous|assumed)\b")


class BerkeleyParser(Parser):
    """The shared parser, with course numbers that can start with letters
    (C100, H195A, N1A, R1A, W61B)."""

    def __init__(self, subject_codes):
        super().__init__(subject_codes, SUBJECT_NAMES, EXTRA_RULES, brackets=True)
        codes = sorted(subject_codes, key=len, reverse=True)
        subjects = "|".join(re.escape(code) for code in codes)
        self.course_pattern = re.compile(
            r"(?<![A-Za-z§])(?:(?P<subject>" + subjects + r")\s*)?"
            r"(?P<w>(?!))?(?P<number>(?:[CHNRW]|[CHNRW][CHNRW])?\d+[A-Z]*(?:-[A-Z0-9]+)*)(?![A-Za-z0-9])")

    def expand_number(self, subject, w_prefix, number):
        found = re.match(r"([CHNRW]{0,2})(\d.*)", number)
        if not found or not found.group(1):
            return super().expand_number(subject, w_prefix, number)
        letters, rest = found.group(1), found.group(2)
        courses = super().expand_number(subject, None, rest)
        if courses is None:
            return None
        for course in courses:
            subj, num = course["code"].rsplit(" ", 1)
            course["code"] = subj + " " + letters + num
        return courses


def slashed_subjects(text):
    """"Data/Stat C100" -> "DATA C100 or STAT C100" (a cross-listed course
    written once with every subject); "Chem 12A/B" -> "Chem 12A or 12B"
    is left to the parser's own "/"."""
    def split(match):
        names, number = match.group(1).split("/"), match.group(2)
        return " or ".join(n.strip() + " " + number for n in names)
    return re.sub(r"\b((?:[A-Za-z]{2,}\s?/\s?)+[A-Za-z]{2,})\s+([CHNRW]?\d+[A-Z]*)\b", split, text)


def requirement_sentences(text):
    """The sentences that state a requirement (advice left out)."""
    sentences = re.split(r"(?<=[.;])\s+|\n+", text or "")
    kept = [s.strip() for s in sentences if s.strip() and not ADVICE.search(s)]
    return " ".join(kept)


def mark_concurrent(node, codes):
    """Mark the courses in `codes` (all of them if None) as "may be taken concurrently"."""
    if node is None:
        return
    if node["type"] == "course":
        if codes is None or node["code"] in codes:
            node["concurrent"] = True
        return
    for item in node.get("items", []):
        mark_concurrent(item, codes)


def concurrent_in_words(name):
    """Course numbers the rule's words mark "(may be taken concurrently)"."""
    numbers = set()
    for found in re.finditer(r"([CHNRW]?\d+[A-Z]*)\s*\((?:which\s+)?(?:may|can)\s+be\s+taken\s+concurrently\)", name or "", re.I):
        numbers.add(found.group(1))
    return numbers


def or_consent(name):
    return bool(re.search(r"(?i)\bor\s+(?:the\s+)?(?:consent|permission|approval)\s+of\s+(?:the\s+)?"
                          r"(?:instructor|department)|\bor\s+instructor\s+(?:consent|permission)", name or ""))


def main():
    with open(RAW, encoding="utf-8") as f:
        records = json.load(f)["courses"]
    with open(COURSES, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    by_id = {}
    for record in records:
        code = re.sub(r"\s+", " ", ((record.get("customFields") or {}).get("catalogCourseCode") or "").strip())
        if code:
            by_id[str(record.get("courseGroupId"))] = code
    record_of = {re.sub(r"\s+", " ", ((r.get("customFields") or {}).get("catalogCourseCode") or "").strip()): r
                 for r in records if r.get("career") == "Undergraduate"}
    subject_codes = {c["subject"] for c in courses} | {code.rsplit(" ", 1)[0] for code in by_id.values()}
    parser = BerkeleyParser(subject_codes)

    out, counts = [], {"structured": 0, "parser": 0, "mixed": 0, "none": 0}
    for course in courses:
        record = record_of.get(course["code"]) or {}
        fields = record.get("customFields") or {}
        # Courses the catalog flags "may be taken concurrently", by id.
        concurrent_ids = {str(p.get("preRequisiteCourse")) for p in fields.get("prerequisites") or []
                          if p.get("concurrentPrerequisit")}
        concurrent_codes = {by_id[i] for i in concurrent_ids if i in by_id}
        parts, sources, unparsed, ambiguous = [], set(), [], False
        for block in (record.get("requisites") or {}).get("requisitesSimple") or []:
            if block.get("type") not in ("Prerequisite", "Corequisite"):
                continue
            for rule in block.get("rules") or []:
                node = None
                name = rule.get("name") or ""
                if rule.get("condition") in ("completedAllOf", "completedAnyOf"):
                    groups = (rule.get("value") or {}).get("values") or []
                    ids = [i for g in groups for i in g.get("value") or []]
                    if ids and all(str(i) in by_id for i in ids):
                        group_nodes = []
                        for group in groups:
                            items = [make_course(by_id[str(i)]) for i in group.get("value") or []]
                            group_nodes.append(combine("or" if group.get("logic") == "or" else "and", items))
                        node = combine("or" if rule["condition"] == "completedAnyOf" else "and", group_nodes)
                        sources.add("structured")
                        numbers = concurrent_in_words(name)
                        if numbers:
                            mark_concurrent(node, {c for c in (by_id[str(i)] for i in ids) if c.rsplit(" ", 1)[1] in numbers})
                        if or_consent(name):
                            node = combine("or", [node, make_condition("consent", "consent of instructor")])
                    elif re.search(r"\d", name):
                        text = name                  # a retired course's id: read the words
                    else:
                        text = ""
                    if node is None and text:
                        result = parser.parse(slashed_subjects(text))
                        node, sources = result["requires"], sources | {"parser"}
                        unparsed += result["unparsed"]
                        ambiguous = ambiguous or result["ambiguous"]
                elif rule.get("condition") == "freeformText" and isinstance(rule.get("value"), str):
                    text = requirement_sentences(re.sub(r"<[^>]+>", " ", rule["value"]))
                    if text:
                        result = parser.parse(slashed_subjects(text))
                        node = result["requires"]
                        # ("ESPM 109A, … 109E must be taken at the same time": together, not before.)
                        if node is not None and re.search(r"(?i)\b(?:taken|enrolled\s+in)\s+(?:at\s+the\s+same\s+time|"
                                                          r"concurrently|together|simultaneously)\b", text):
                            mark_concurrent(node, None)
                        sources.add("parser")
                        unparsed += result["unparsed"]
                        ambiguous = ambiguous or result["ambiguous"]
                if node is not None:
                    if block.get("type") == "Corequisite":
                        mark_concurrent(node, None)
                    parts.append(node)
        requires = combine("and", parts) if parts else None
        if requires is not None and concurrent_codes:
            mark_concurrent(requires, concurrent_codes)
        # (A course can't require itself.)
        requires = without_course(requires, course["code"])
        source = "mixed" if len(sources) > 1 else (next(iter(sources)) if sources else "none")
        counts[source if requires is not None else "none"] += 1
        out.append({"code": course["code"], "prereq_text": course["prereq_text"], "requires": requires,
                    "source": source, "ambiguous": ambiguous, "unparsed": unparsed})
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"courses": out}, f, indent=1, ensure_ascii=False)
    print("Wrote %s: %d courses; read from rules %d, from words %d, both %d; no requisite %d; "
          "leftover words in %d, ambiguous %d"
          % (OUTPUT, len(out), counts["structured"], counts["parser"], counts["mixed"], counts["none"],
             sum(1 for c in out if c["unparsed"]), sum(1 for c in out if c["ambiguous"])))


def without_course(node, code):
    if node is None:
        return None
    if node["type"] == "course":
        return None if node["code"] == code else node
    if node["type"] in ("and", "or"):
        items = [i for i in (without_course(x, code) for x in node["items"]) if i is not None]
        return combine(node["type"], items) if items else None
    return node


if __name__ == "__main__":
    main()
