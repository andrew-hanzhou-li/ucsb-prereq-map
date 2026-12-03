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

from parser import Parser, make_course, make_condition, combine, set_grade   # noqa: E402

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
    "History of Art": "HISTART", "Art History": "HISTART", "TNTEGBI": "INTEGBI",
    "Elementary Modern Greek": "MDGRK", "Modern Greek": "MDGRK",
    "BIO ENG": "BIOENG", "MEC ENG": "MECENG", "CIV ENG": "CIVENG", "NUC ENG": "NUCENG", "EL ENG": "ELENG",
    "CHM ENG": "CHMENG", "CHEM ENG": "CHMENG", "IND ENG": "INDENG", "MAT SCI": "MATSCI", "COMP SCI": "COMPSCI",
    "ENV ECON": "ENVECON", "PB HLTH": "PBHLTH", "POL SCI": "POLSCI", "INTEG BIO": "INTEGBI", "MOL CELL BIO": "MCELLBI",
}

# Berkeley's own condition phrasings, tried before the shared ones.
EXTRA_RULES = [
    ("consent", r"(?i:\b(?:consent|permission|approval)\s+of\s+(?:the\s+)?(?:instructor|department|director|faculty\s+sponsor|"
                r"faculty\s+(?:member|advisor|adviser)|major\s+advis[eo]r|program\s+director)(?:\s+(?:and|or)\s+(?:the\s+)?"
                r"(?:instructor|department|director|advis[eo]r))?(?:\s+(?:is\s+)?required)?)"),
    ("consent", r"(?i:\b(?:instructor|departmental|department)\s+(?:consent|permission|approval)(?:\s+(?:is\s+)?required)?)"),
    ("consent", r"(?i:\binstructor[\u2019']s\s+(?:consent|permission|approval))"),
    ("standing", r"(?i:\b(?:upper|lower)[\s-]+division(?:\s+or\s+graduate)?\s+(?:standing|status)(?:\s+in\s+[a-z ]+?(?=\s*(?:,|;|\.|$|\s+or\s+(?:the\s+)?(?:consent|permission))))?)"),
    ("standing", r"(?i:^\s*\d+\s+(?:semester\s+)?units\b)"),
    ("standing", r"(?i:\b(?:(?:freshman|first[\s-]year|sophomore|junior|senior|graduate)(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+))*"
                 r"(?:freshman|first[\s-]year|sophomore|junior|senior|graduate)\s+(?:standing|status)\b)"),
    ("standing", r"(?i:\bcompletion\s+of\s+(?:at\s+least\s+)?\d+\s+(?:semester\s+)?units(?:\s+of\s+(?:undergraduate\s+)?(?:study|coursework))?)"),
    ("exam", r"(?i:\b(?:entry\s+level\s+writing|analytical\s+writing\s+placement\s+exam(?:ination)?)(?:\s+requirement)?)"),
    ("exam", r"(?i:\b(?:a\s+)?placement\s+(?:exam|test)(?:ination)?\b[^;.,]*?)(?=[;.,]|$)"),
    ("restriction", r"(?i:\b(?:open\s+only|restricted|limited)\s+(?:only\s+)?to\s+[^;.]*)"),
    ("restriction", r"(?i:\b(?:senior\s+)?honors\s+standing(?:\s+in\s+[^,;.]*)?)"),
    ("restriction", r"(?i:\b(?:[\w-]+\s+)?students\s+are\s+not\s+permitted\s+to\s+enroll[^;.]*)"),
    ("restriction", r"(?i:\bstudents\s+must\s+be\s+(?:in|enrolled\s+in|admitted\s+to|accepted\s+(?:in|into))\b[^;.]*)"),
    ("restriction", r"(?i:\benrollment\s+requires\s+admission\s+(?:in|into|to)\b[^;.]*)"),
    ("restriction", r"(?i:\b(?:students\s+must\s+be\s+)?declared\s+(?:in\s+)?(?:[\w&]+\s+){0,6}?majors?\b(?:\s+with\b)?)"),
    ("restriction", r"(?i:\bstudents\s+who\s+have\s+(?:passed|completed|taken)\s+[^;.]*?\s+may\s+not\s+enroll[^;.]*)"),
    ("restriction", r"(?i:\bparticipating\s+in\s+(?:the\s+)?[^,;.]*?program\b)"),
    ("standing", r"(?i:\b(?:students\s+must\s+have\s+|have\s+)?completed\s+(?:at\s+least\s+)?\d+\s+(?:semester\s+)?units(?:\s+of\s+(?:undergraduate\s+)?(?:study|coursework))?)"),
    ("standing", r"(?i:\badvanced\s+undergraduate(?:\s+standing)?)"),
    ("restriction", r"(?i:\b(?:declared\s+)?[\w ]{0,40}?majors?\s+only\b)"),
    ("other", r"(?i:\breading\s+and\s+composition\s+requirement\b(?:\s+up\s+to\s+and\s+including\s+[A-Z0-9]+)?)"),
    ("restriction", r"(?i:\b(?:freshmen|first-years?|sophomores|juniors|seniors)(?:\s*,?\s*(?:and|or)\s+(?:freshmen|sophomores|juniors|seniors))*\s+only\b)"),
    ("consent", r"(?i:\b(?:department\s+chair|instructor|advis[eo]r|faculty\s+sponsor)\s+must\s+approve[^;.]*)"),
    ("consent", r"(?i:\b(?:at\s+(?:the\s+)?)?discretion\s+of\s+(?:the\s+)?(?:instructor|department))"),
]

# Words that make a sentence advice, not a requirement: "recommended",
# "helpful but not required", "familiarity with", "at the level of".
ADVICE = re.compile(r"(?i)\b(?:recommended|recommend|helpful|preferred|suggested|encouraged|"
                    r"not\s+required|is\s+not\s+(?:a\s+)?prerequisite|useful|desirable|advised|"
                    r"no\s+previous|assumed|priority|preferably|should\s+take|primarily\s+for|suitable\s+(?:also\s+)?for)\b")
# Weaker advice: "familiarity with", "background in", "knowledge of" are advice
# unless the sentence also asks for something ("… and consent of instructor").
WEAK_ADVICE = re.compile(r"(?i)\b(?:familiarity|at\s+the\s+level\s+of|background\s+in|knowledge\s+of|"
                         r"experience\s+(?:with|in|coding)|exposure\s+to|understanding\s+of)\b")
ASKS = re.compile(r"(?i)\b(?:consent|permission|approval|required|must|standing)\b")


class BerkeleyParser(Parser):
    """The shared parser, with course numbers that can start with letters
    (C100, H195A, N1A, R1A, W61B)."""

    def __init__(self, subject_codes):
        super().__init__(subject_codes, SUBJECT_NAMES, EXTRA_RULES, brackets=True)
        codes = sorted(subject_codes, key=len, reverse=True)
        subjects = "|".join(re.escape(code) for code in codes)
        # (Subject names before letter-first numbers too: "EnvEcon C1".)
        choices = sorted([(c, re.escape(c)) for c in subject_codes] + [(n, "(?i:" + re.escape(n) + ")") for n in SUBJECT_NAMES],
                         key=lambda pair: len(pair[0]), reverse=True)
        self.subject_pattern = re.compile(r"(?<![A-Za-z])(" + "|".join(p for _, p in choices) + r")\s*(?=(?:[CHNRW]{1,2})?\d)")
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


def tidy(text):
    """Berkeley's shorthands, written out for the parser."""
    # "Physics 5A, 5B, 5C or 7A, 7B, 7C": one series or the other.
    text = re.sub(r"\b([CHNRW]?\d+[A-Z]*(?:,\s*[CHNRW]?\d+[A-Z]*)+)\s+or\s+([CHNRW]?\d+[A-Z]*(?:,\s*[CHNRW]?\d+[A-Z]*)+)\b",
                  lambda m: "(" + " and ".join(re.split(r",\s*", m.group(1))) + ") or (" + " and ".join(re.split(r",\s*", m.group(2))) + ")",
                  text)
    # "MEC ENG C85 / CIV ENG C30": "/" with spaces between courses is "or"
    text = re.sub(r"([CHNRW]?\d+[A-Z]*)\s+/\s+(?=[A-Za-z])", r"\1 or ", text)
    text = re.sub(r"(?i)\(\s*concurrent\s+enrollment\s+(?:is\s+)?ok(?:ay)?\s*\)", "(may be taken concurrently)", text)
    # "Physics 5B & 5BL or 7B": the "&" binds first.
    text = re.sub(r"\b((?:[A-Za-z]+\s+)?[CHNRW]?\d+[A-Z]*)\s*&\s*([CHNRW]?\d+[A-Z]*)\b", r"(\1 and \2)", text)
    text = re.sub(r"\s+&\s+", " and ", text)
    # "RUSSIAN 1, 2, 3 and 4": all of them (a list closed by "and")
    text = re.sub(r"\b([CHNRW]?\d+[A-Z]*)((?:,\s*[CHNRW]?\d+[A-Z]*)+),?\s+and\s+([CHNRW]?\d+[A-Z]*)\b",
                  lambda m: " and ".join([m.group(1)] + re.findall(r"[CHNRW]?\d+[A-Z]*", m.group(2)) + [m.group(3)]), text)
    # "ECON 101a": the letter is a capital.
    text = re.sub(r"\b(\d+)([a-z])\b", lambda m: m.group(1) + m.group(2).upper(), text)
    # "C182 or 189 should be taken as a co-requisite"; "concurrently enrolled or have completed X"
    text = re.sub(r"(?i)\s+should\s+be\s+taken\s+(?:as\s+an?\s+)?co-?requisites?\b", " (may be taken concurrently)", text)
    text = re.sub(r"(?i)\b(?:students\s+)?(?:must\s+)?(?:be\s+)?(?:concurrently\s+enrolled\s+(?:in\s+)?or\s+have\s+completed|"
                  r"(?:previous\s+or\s+)?concurrent\s+enrollment\s+in|(?:and\s+)?concurrently\s+taking)\s+([^;.]+)", r"\1 (may be taken concurrently)", text)
    text = re.sub(r"(?i)\s+must\s+be\s+taken\s+concurrently\b", " (may be taken concurrently)", text)
    text = re.sub(r"(?i)\((must)\s+be\s+taken\s+concurrently\)", "(may be taken concurrently)", text)
    # "Prerequisite for Spanish Majors and Minors taking course: Spanish 25": a heading.
    text = re.sub(r"(?i)^\s*prerequisites?\s+for\s+[^:]*:\s*", "", text)
    # "Econ 140/141" = 140 or 141; "Chem 12A/B" = 12A and 12B (a sequence)
    text = re.sub(r"\b(\d+)([A-Z])/([A-Z])\b", lambda m: m.group(1) + m.group(2) + " and " + m.group(1) + m.group(3), text)
    # (but "BIOLOGY 1A/1AL" or "1A/1B", one number, is a course and its lab, or a sequence: both)
    text = re.sub(r"\b([CHNRW]?\d+[A-Z]*)/([CHNRW]?\d+[A-Z]*)\b",
                  lambda m: m.group(1) + (" and " if re.match(r"\d+", m.group(2)) and re.match(r"[CHNRW]?(\d+)", m.group(1)).group(1)
                                          == re.match(r"(\d+)", m.group(2)).group(1) else " or ") + m.group(2), text)
    # "or equivalent programming background", "or equivalent knowledge": "or equivalent"
    text = re.sub(r"(?i)\bor\s+equivalent\s+(?:[a-z]+\s+){0,3}?(?:background|knowledge|experience|preparation|coursework|course)\b",
                  "or equivalent", text)
    # "programming experience equivalent to that gained in 9C, 9F, or 9G": an equivalent, not those courses
    text = re.sub(r"(?i)\b(?:[a-z]+\s+)?experience\s+equivalent\s+to\s+that\s+gained\s+in\s+[^.;]*", "equivalent experience", text)
    return text


def own_subject(text, code):
    """"110 (may be taken concurrently)" for CHEM C110L, "100A-100B or 101A-101B"
    for ECON 131: numbers with no subject at the start are the course's own."""
    if code and re.match(r"\s*[CHNRW]?\d+[A-Z]*\b(?!\s*(?:\.\d|units|semesters?|GPA|%|years?|or\s+more\s+units))", text, re.I):
        return code.rsplit(" ", 1)[0] + " " + text.strip()
    return text


def slashed_subjects(text):
    """"Data/Stat C100" -> "DATA C100 or STAT C100" (a cross-listed course
    written once with every subject); "Chem 12A/B" -> "Chem 12A or 12B"
    is left to the parser's own "/"."""
    def split(match):
        names, number = match.group(1).split("/"), match.group(2)
        return " or ".join(n.strip() + " " + number for n in names)
    return tidy(re.sub(r"\b((?:[A-Za-z]{2,}\s?/\s?)+[A-Za-z]{2,})\s+([CHNRW]?\d+[A-Z]*)\b", split, text))


def requirement_sentences(text):
    """The sentences that state a requirement (advice left out)."""
    sentences = re.split(r"(?<=[.;])\s+|\n+", text or "")
    # (A weaker one is dropped only when it names no course: "MATH 54; ELENG 64; and a
    # basic working knowledge of RLC circuits" still needs MATH 54.)
    kept = [s.strip() for s in sentences if s.strip() and not ADVICE.search(s)
            and not (WEAK_ADVICE.search(s) and not ASKS.search(s) and not re.search(r"\d", s)
                     and not re.match(r"(?i)and\s", s.strip()))]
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


def all_codes(node):
    if node is None:
        return []
    if node["type"] == "course":
        return [node["code"]]
    return [c for i in node.get("items", []) for c in all_codes(i)]


def concurrent_scope(node, text, parser=None, code=None):
    """Courses that may be taken at the same time, by the sentence that says
    so ("ESPM 109A, … 109E must be taken at the same time", "PHYSICS 89 or
    MATH 54 (may be taken concurrently)", "(106 and 109 may be taken
    concurrently)"): the courses that sentence names are marked. Not "(may
    not be taken concurrently)"."""
    if node is None:
        return
    together = re.compile(r"(?i)\b(?:(?:taken|enrolled\s+in)\s+(?:at\s+the\s+same\s+time|together|simultaneously)|"
                          r"co-?requisites?|concurrent(?:ly)?)\b")
    present = set(all_codes(node))
    for sentence in re.split(r"(?<=[.;])\s+|;\s*", text):
        if not together.search(sentence) or re.search(r"(?i)\bnot\s+be\s+taken\s+concurrently", sentence):
            continue
        inside = re.search(r"\(([^()]*?)\s+(?:may|can|must)\s+be\s+taken\s+concurrently\)", sentence)
        if inside and re.search(r"\d", inside.group(1)):
            numbers = set(re.findall(r"[CHNRW]?\d+[A-Z]*", inside.group(1)))
            mark_concurrent(node, {c for c in present if c.rsplit(" ", 1)[1] in numbers})
            continue
        named = set()
        if parser is not None:
            named = set(all_codes(parser.parse(own_subject(slashed_subjects(sentence), code))["requires"]))
        named |= set(re.findall(r"\b[A-Z][A-Z&]+\s+[CHNRW]?\d+[A-Z]*\b", sentence.upper()))
        mark_concurrent(node, {c for c in present if c in named})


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
    catalog = set(by_id.values())
    parser = BerkeleyParser(subject_codes)

    out, counts = [], {"structured": 0, "words": 0, "parser": 0, "mixed": 0, "none": 0}
    for course in courses:
        record = record_of.get(course["code"]) or {}
        fields = record.get("customFields") or {}
        # Courses the catalog flags "may be taken concurrently", by id.
        concurrent_ids = {str(p.get("preRequisiteCourse")) for p in fields.get("prerequisites") or []
                          if p.get("concurrentPrerequisit")}
        concurrent_codes = {by_id[i] for i in concurrent_ids if i in by_id}
        parts, sources, unparsed, ambiguous = [], set(), [], False
        all_rules = [r for b in (record.get("requisites") or {}).get("requisitesSimple") or []
                     if b.get("type") in ("Prerequisite", "Corequisite") for r in b.get("rules") or []]
        catalog_sentence = re.sub(r"<[^>]+>", " ", fields.get("prerequisiteTextForCms") or "").strip()
        for block in (record.get("requisites") or {}).get("requisitesSimple") or []:
            if block.get("type") not in ("Prerequisite", "Corequisite"):
                continue
            for rule in block.get("rules") or []:
                node = None
                name = rule.get("name") or ""
                if rule.get("condition") in ("completedAllOf", "completedAnyOf"):
                    groups = (rule.get("value") or {}).get("values") or []
                    ids = [str(i) for g in groups for i in g.get("value") or []]
                    known = [by_id[i] for i in ids if i in by_id]
                    stored = None
                    if known:
                        group_nodes = []
                        for group in groups:
                            items = [make_course(by_id[str(i)]) for i in group.get("value") or [] if str(i) in by_id]
                            group_nodes.append(combine("or" if group.get("logic") == "or" else "and", items))
                        stored = combine("or" if rule["condition"] == "completedAnyOf" else "and", group_nodes)
                    if re.fullmatch(r"(?i)\s*recommended\b.*", name or "") and not re.search(r"(?i)\brequired\b", name or ""):
                        continue                           # a rule the catalog names "Recommended"
                    words = name if re.search(r"\d", name) and not re.fullmatch(r"(?i)\s*requirement\s*\d*\s*", name) else ""
                    # A rule stored with no words ("Requirement"), alone in the course's
                    # requisites: the course's catalog sentence says it ("100A-100B or
                    # 101A-101B", "… or consent of instructor").
                    if not words and len(all_rules) == 1 and re.search(r"\d", catalog_sentence):
                        words = catalog_sentence
                    if words:
                        # The rule's words say more than its ids (grades, "or equivalent",
                        # "and consent of instructor", "may be taken concurrently"): they're
                        # read first, and kept when they name the courses the catalog links.
                        text = requirement_sentences(words)
                        if not text or not re.search(r"\d", text):
                            continue                       # "CIVENG 167 recommended.", "142 and 150A recommended. May be taken concurrently."
                        result = parser.parse(own_subject(slashed_subjects(text), course["code"]))
                        read = result["requires"]
                        read_codes = set(all_codes(read))
                        # (When the words name the same courses as the rule but mix "and" and
                        # "or" with no punctuation, the rule's own grouping is the safer reading.)
                        same = read_codes == set(known)
                        if read is not None and read_codes and ((same and not result["ambiguous"]) or
                                                                (not same and not result["unparsed"] and all(c in catalog for c in read_codes))):
                            node, sources = read, sources | {"words"}
                            ambiguous = ambiguous or result["ambiguous"]
                            concurrent_scope(node, text, parser, course["code"])
                        elif stored is not None:
                            node, sources = stored, sources | {"structured"}
                            if or_consent(words):
                                node = combine("or", [node, make_condition("consent", "consent of instructor")])
                            elif re.search(r"(?i)\b(?:consent|permission|approval)\s+of\s+(?:the\s+)?(?:instructor|department)", words):
                                node = combine("and", [node, make_condition("consent", "consent of instructor")])
                            if re.search(r"(?i)\bor\s+(?:the\s+)?equivalents?\b", words):
                                node = combine("or", [node, make_condition("other", "or equivalent")])
                            numbers = concurrent_in_words(words)
                            if numbers:
                                mark_concurrent(node, {c for c in known if c.rsplit(" ", 1)[1] in numbers})
                            concurrent_scope(node, text, parser, course["code"])
                            grade = re.search(r"(?i)\b(?:minimum\s+grades?\s+of|grades?\s+of)\s+([A-D][+-]?)", words)
                            if grade:
                                set_grade(node, grade.group(1).upper())
                        else:
                            node, sources = read, sources | {"words"}
                            unparsed += result["unparsed"]
                    elif stored is not None:
                        node, sources = stored, sources | {"structured"}
                elif rule.get("condition") == "freeformText" and isinstance(rule.get("value"), str):
                    text = requirement_sentences(re.sub(r"<[^>]+>", " ", rule["value"]))
                    if text:
                        result = parser.parse(own_subject(slashed_subjects(text), course["code"]))
                        node = result["requires"]
                        concurrent_scope(node, text, parser, course["code"])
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
    print("Wrote %s: %d courses; from rule ids %d, from rule words %d, from free text %d, mixed %d; no requisite %d; "
          "leftover words in %d, ambiguous %d"
          % (OUTPUT, len(out), counts["structured"], counts["words"], counts["parser"], counts["mixed"], counts["none"],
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
