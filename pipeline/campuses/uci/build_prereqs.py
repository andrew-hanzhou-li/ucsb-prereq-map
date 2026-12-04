"""
build_prereqs.py (UC Irvine): read every course's prerequisite text into a tree.

    python pipeline/campuses/uci/build_prereqs.py

Reads   data/uci/raw_courses.json   (from extract.py)
Writes  data/uci/prereqs.json       the same shape as UCSB's data/prereqs.json

Irvine's prerequisites come from the Registrar's system, so most are written
in one regular way, with brackets wherever "and" and "or" mix:

    "I&C SCI 6D with a minimum grade of C and (MATH 3A with a minimum grade
     of C or I&C SCI 6N with a minimum grade of C) and (MATH 2B with a minimum
     grade of C or AP Calculus BC with a minimum score of 4)"

    "and" / "or" / brackets      the logic ("or" binds tighter if unbracketed)
    "with a minimum grade of C"  the lowest grade that counts, for the course before it
    "(may be taken concurrently)" the course may be taken in the same quarter
    "AP ... with a minimum score of 4", placement     an exam condition
    ". Placement into X is also accepted"            another way to meet everything before it
    ". Recommended: ..."                             advice, left out

A "Corequisite:" line (extract.py keeps it apart) is read the same way, and
each course in it must be taken in the same quarter. The words that aren't
courses go to the shared parser (pipeline/parser.py), which knows conditions
("consent of instructor", "upper-division standing").
"""

import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

from parser import Parser   # noqa: E402  (pipeline/parser.py, found through PIPELINE)

INPUT = os.path.join("data", "uci", "raw_courses.json")
OUTPUT = os.path.join("data", "uci", "prereqs.json")

# Irvine's own ways of writing conditions, tried before the shared ones.
EXTRA_RULES = [
    ("exam", r"(?i:\b(?:AP|SAT|ACT|IB)\b[^.;]*?\bwith\s+a\s+minimum\s+score\s+of\s+\d+)"),
    ("exam", r"(?i:\b[A-Z][\w ]*?\bwith\s+a\s+minimum\s+score\s+of\s+\d+)"),
    ("exam", r"(?i:\bplacement\s+(?:into|via|by)\b[^.;]*)"),
    ("exam", r"(?i:\b(?:a\s+)?score\s+of\s+\d+\s+or\s+higher\s+on\s+the\b[^.;]*)"),
    ("exam", r"(?i:\b(?:satisfaction|satisfactory\s+completion)\s+of\s+the\s+UC\s+entry\s+level\s+writing\s+requirement)"),
    ("exam", r"(?i:\b(?:audition|interview)(?:\s+required)?\b)"),
    ("other", r"(?i:\b(?:satisfaction|satisfactory\s+completion)\s+of\s+the\s+(?:lower|upper)[\s-]+division\s+writing\s+requirement)"),
    ("restriction", r"(?i:\b(?:acceptance|admission)\s+(?:to|into|in)\b[^.;]*)"),
    ("restriction", r"(?i:\b[\w ,&-]+?\s+(?:majors?|students|minors?)\s+only\b)"),
    ("restriction", r"(?i:\b[\w ,&-]+?\s+honors\s+only\b)"),
    ("consent", r"(?i:\b(?:consent|permission|approval)\s+of\s+(?:the\s+)?(?:instructor|department|faculty\s+advisor|program|advisor)\b)"),
    ("consent", r"(?i:\b(?:[\w ]+\s+)?(?:advisor|instructor|department|faculty)\s+approval(?:\s+required)?)"),
    ("other", r"(?i:\b(?:or\s+)?(?:the\s+)?equivalent\b)"),
]

NOT_SUBJECTS = {"AP", "IB", "GE", "UC", "SAT", "ACT", "GPA", "AND", "OR", "IP"}


def subject_codes(courses):
    """Irvine's subject codes ("I&C SCI", "BIO SCI", "CHC/LAT"): those of the
    undergraduate courses, those extract.py saw anywhere (graduate courses,
    links), and any one-word code in capitals right before a course number in
    a prerequisite (an older subject a prerequisite can still name: PSCI)."""
    codes = {c["subject"] for c in courses} | set(SUBJECTS)
    for course in courses:
        for word in re.findall(r"(?<![\w&/])([A-Z]{3,8}) \d{1,3}[A-Z]*\b", course.get("prereq_text", "") + " " + course.get("coreq_text", "")):
            codes.add(word)
    return codes - NOT_SUBJECTS


SUBJECTS = []       # extract.py's "subjects" list, read in make_parser()


def make_parser(courses):
    if os.path.exists(INPUT):
        with open(INPUT, encoding="utf-8") as f:
            SUBJECTS[:] = json.load(f).get("subjects", [])
    parser = Parser(subject_codes(courses), {}, EXTRA_RULES, brackets=True)
    parser.uci_subjects = sorted(subject_codes(courses), key=len, reverse=True)
    return parser


def subject_pattern(parser):
    """Any Irvine subject, as a regular expression (longest first: "BIO SCI" before "BIO")."""
    return "(?:%s)" % "|".join(re.escape(s) for s in parser.uci_subjects)


def code_pattern(parser):
    if not hasattr(parser, "uci_code"):
        parser.uci_code = re.compile(r"(?<![\w&/])%s [A-Z]{0,2}\d+[A-Z]*\b" % subject_pattern(parser))
    return parser.uci_code


ADVICE = r"\b(?:recommended|strongly\s+recommended|suggested|preferred|encouraged|advisory)\b"


def split_outside(text, separator):
    """`text` split at `separator` (a regular expression) where it is
    outside brackets."""
    parts, depth, start, i = [], 0, 0, 0
    pattern = re.compile(separator)
    while i < len(text):
        char = text[i]
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        elif depth == 0:
            match = pattern.match(text, i)
            if match and match.end() > i:
                parts.append(text[start:i])
                start = i = match.end()
                continue
        i += 1
    parts.append(text[start:])
    return [p.strip() for p in parts]


def without_outer_brackets(text):
    """"(A or B)" -> "A or B", only when the brackets hold the whole text."""
    text = text.strip()
    while text.startswith("(") and text.endswith(")"):
        depth = 0
        for i, char in enumerate(text):
            depth += char == "("
            depth -= char == ")"
            if depth == 0 and i < len(text) - 1:
                return text
        text = text[1:-1].strip()
    return text


def combine(kind, items):
    """An "and" or "or" of the items, flattened; one item stands alone."""
    flat = []
    for item in items:
        if item is None:
            continue
        for piece in (item["items"] if item["type"] == kind else [item]):
            if piece not in flat:
                flat.append(piece)
    if not flat:
        return None
    return flat[0] if len(flat) == 1 else {"type": kind, "items": flat}


def marked(node, concurrent):
    """Every course in the tree marked "may be taken concurrently"."""
    if node is None or not concurrent:
        return node
    if node["type"] == "course":
        return dict(node, concurrent=True)
    if node["type"] in ("and", "or"):
        return dict(node, items=[marked(i, True) for i in node["items"]])
    return node


def tidy(text, subject):
    """Course notes as markers that can't be mistaken for words:
    "(may be taken concurrently)" -> "[conc]", "with a minimum grade of C-" -> "[grade:C-]".
    A bare number takes the subject before it: "ENGLISH 100 and 102A" ->
    "ENGLISH 100 and ENGLISH 102A"."""
    bare = re.compile(r"(?P<first>(?P<subject>%s) [A-Z]{0,2}\d+[A-Z]*)(?P<join>\s+(?:and|or)\s+|,\s*(?:(?:and|or)\s+)?)(?P<number>[A-Z]?\d+[A-Z]*)\b"
                      % subject)
    while True:
        changed = bare.sub(lambda m: m.group("first") + m.group("join") + m.group("subject") + " " + m.group("number"), text)
        if changed == text:
            break
        text = changed
    text = re.sub(r"\s*\(\s*may\s+be\s+taken\s+concurrently[^()]*\)", " [conc]", text, flags=re.I)
    text = re.sub(r"\s+with\s+a\s+minimum\s+grade\s+of\s+([A-D][+-]?)(?![\w+-])", r" [grade:\1]", text)
    text = re.sub(r"\s+with\s+a\s+minimum\s+grade\s+of\s+(?:P|S|Pass)\b", "", text)
    # "French Language and Culture with a minimum score of 3": one exam's name, not two requirements.
    text = re.sub(r"\b([A-Z][a-z]+) and ([A-Z][a-z]+)(?=\s+(?:Exam\s+)?with\s+a\s+minimum\s+score)", r"\1 & \2", text)
    # "A and B and C with an average grade of B or better": the average is a condition of its own.
    text = re.sub(r"(?i)\s+with\s+an\s+average\s+grade\s+of\s+([A-D][+-]?)\s+or\s+better", r" and an average grade of at least \1", text)
    return re.sub(r"\s+", " ", text).strip()


def sentences(text):
    """The text's sentences (a period, then a capital, outside brackets)."""
    return [s.strip(" .") for s in split_outside(text, r"\.\s+(?=[A-Z(])") if s.strip(" .")]


class Reader:
    def __init__(self, parser):
        self.parser = parser
        self.code = code_pattern(parser)
        self.ambiguous = False
        self.unparsed = []

    def read(self, text, inside=False):
        """`inside`: the text was in brackets (see below)."""
        bracketed = text.strip().startswith("(") and without_outer_brackets(text) != text.strip()
        inside = inside or bracketed
        text = without_outer_brackets(text)
        if not text:
            return None
        # "Three courses selected from A, B, C", "Two quarters of A": a count, not the courses themselves.
        if re.match(r"(?i)(?:one|two|three|four|five|six|\d+)\s+(?:(?:upper|lower)[\s-]+division\s+)?(?:courses?|quarters?)\s+(?:selected\s+)?(?:from|of)\b", text):
            return {"type": "condition", "kind": "other", "text": text}
        # "Placement into KOREAN 1A or KOREAN 1B": one exam condition, whatever it names.
        if re.match(r"(?i)placement\s+(?:into|via|by)\b", text):
            return {"type": "condition", "kind": "exam", "text": text}
        if not self.code.search(text):
            return self.read_words(text)
        # "and" and "or" mixed with no brackets: at the top of a line "or" binds
        # tighter at Irvine ("ECON 100A or ECON 105A and (ECON 15A or ...)" =
        # (ECON 100A | ECON 105A) & (ECON 15A | ...)); inside brackets "and" does
        # ("(STATS 67 or (STATS 7 or AP ...) and STATS 120A)" = STATS 67 | ((STATS 7 | AP) & STATS 120A)).
        together = split_outside(text, r"\s+and\s+")
        choices = split_outside(text, r"\s+or\s+")
        mixed = len(together) > 1 and len(choices) > 1
        if mixed:
            self.ambiguous = True       # (the site says it's a best guess, with the catalogue's words)
        if inside and len(choices) > 1 and all(choices):
            return combine("or", [self.read(c, inside) for c in choices])
        if len(together) > 1 and all(together):
            return combine("and", [self.read(t, inside) for t in together])
        if len(choices) > 1 and all(choices):
            return combine("or", [self.read(c, inside) for c in choices])
        # "A, B, and C" / "A, B, or C": a list.
        pieces = split_outside(text, r",\s*(?:(and|or)\s+)?")
        if len(pieces) > 1 and all(pieces):
            kind = "or" if re.search(r",\s*or\s", text) else "and"
            return combine(kind, [self.read(p, inside) for p in pieces])
        return self.read_leaf(text)

    def read_leaf(self, text):
        match = re.match(r"^(%s)((?:\s*\[(?:grade:[A-D][+-]?|conc)\])*)$" % self.code.pattern, text.strip())
        if match:
            notes = match.group(2) or ""
            grade = re.search(r"grade:([A-D][+-]?)", notes)
            return {"type": "course", "code": match.group(1), "concurrent": "[conc]" in notes,
                    "min_grade": grade.group(1) if grade else None}
        # A bracket group with a note after it: "(A or B) [conc]".
        group = re.match(r"^(\(.*\))\s*((?:\[(?:grade:[A-D][+-]?|conc)\]\s*)+)$", text.strip())
        if group:
            return marked(self.read(group.group(1)), "[conc]" in group.group(2))
        return self.read_words(text)

    def read_words(self, text):
        words = re.sub(r"\s*\[grade:([A-D][+-]?)\]", r" with a grade of \1 or better", text)
        words = words.replace("[conc]", "(may be taken concurrently)")
        parsed = self.parser.parse(words)
        self.unparsed += parsed["unparsed"]
        self.ambiguous = self.ambiguous or parsed["ambiguous"]
        return parsed["requires"]


def merged_concurrent(node):
    """In an "and", X and X* together are X*: a course named as a prerequisite
    and again as a corequisite may be taken before or in the same quarter.
    So is a corequisite that is one option of a "one of" in the prerequisite:
    CHEM 51A needs "(CHEM 1LD or CHEM H2LB or CHEM M2LB)", corequisite CHEM
    1LD, which is that option taken in the same quarter, not a second
    course (a student on the CHEM M2 series doesn't take CHEM 1LD)."""
    if node is None or node["type"] not in ("and", "or"):
        return node
    items = [merged_concurrent(i) for i in node["items"]]
    if node["type"] == "and":
        both = {i["code"] for i in items if i["type"] == "course" and i.get("concurrent")}
        items = [i for i in items if not (i["type"] == "course" and not i.get("concurrent") and i["code"] in both)]
        # (The same "one of" as prerequisite and corequisite, CHEM M2LB's "CHEM
        # 1B or H2B or M2B", is one "one of" that may be taken in the same quarter.)
        def course_set(i, concurrent):
            if i["type"] != "or" or not all(c["type"] == "course" and bool(c.get("concurrent")) == concurrent for c in i["items"]):
                return None
            return frozenset(c["code"] for c in i["items"])
        either = {course_set(i, True) for i in items} - {None}
        items = [i for i in items if course_set(i, False) not in either or course_set(i, False) is None]
        # (Only a "one of" of courses: "GERMAN 2C or an exam score; corequisite
        # GERMAN 2C" keeps the corequisite, as the labels read it.)
        options = {c["code"] for i in items if i["type"] == "or" and all(c["type"] == "course" for c in i["items"])
                   for c in i["items"]}
        taken_with = {i["code"] for i in items if i["type"] == "course" and i.get("concurrent") and i["code"] in options}
        if taken_with:
            items = [i for i in items if not (i["type"] == "course" and i["code"] in taken_with)]
            items = [dict(i, items=[dict(c, concurrent=True) if c["code"] in taken_with else c for c in i["items"]])
                     if i["type"] == "or" and all(c["type"] == "course" for c in i["items"]) else i for i in items]
    return items[0] if len(items) == 1 else dict(node, items=items)


def without_course(node, code):
    """The tree with `code` taken out: a course can't require itself."""
    if node is None:
        return None
    if node["type"] == "course":
        return None if node["code"] == code else node
    if node["type"] in ("and", "or"):
        items = [i for i in (without_course(i, code) for i in node["items"]) if i is not None]
        if not items:
            return None
        return items[0] if len(items) == 1 else dict(node, items=items)
    return node


def parse(parser, prereq_text, code=None):
    """The answer for one course: {"requires", "unparsed", "ambiguous"}.
    `prereq_text` may end in ". Corequisite: ..." (see full_text())."""
    text, _, coreq = (prereq_text or "").partition("Corequisite:")
    reader = Reader(parser)
    result = None
    for sentence in sentences(tidy(text, subject_pattern(parser))):
        if re.match(r"(?i)recommended\s*:", sentence):
            break               # (what follows "Recommended:" spells out the advice: PHYSICS 7C, MATH 1B)
        if re.search(ADVICE, sentence, flags=re.I) or re.match(r"(?i)prerequisites\s+vary\b", sentence):
            continue
        if re.match(r"(?i)in\s+progress\b|(?:a\s+)?grade\s+of\s+IP\b", sentence):
            continue            # (an IP grade counts: the course is still the requirement)
        if re.match(r"(?i)if\s", sentence) or re.search(r"(?i)\bmust\s+be\s+taken\s+in\s+the\s+same\s+academic\s+year$", sentence):
            continue            # (an explanation, or a note on scheduling, not a requirement)
        if re.search(r"(?i)\bis\s+also\s+accepted$", sentence):
            # "Placement into X is also accepted": another way to meet everything before it.
            other = reader.read_words(re.sub(r"(?i)\s+is\s+also\s+accepted$", "", sentence))
            if (re.search(r"(?i)\bplacement\b|\bexam(?:ination)?\b|\bscore\b", sentence)
                    and (other is None or other.get("type") != "condition" or other.get("kind") == "other")):
                other = {"type": "condition", "kind": "exam", "text": sentence}
            result = combine("or", [result, other]) if result is not None else other
            continue
        result = combine("and", [result, reader.read(sentence)])
    if coreq.strip():
        result = combine("and", [result, marked(reader.read(tidy(coreq, subject_pattern(parser)).strip(" .")), True)])
    return {"requires": merged_concurrent(without_course(result, code)), "unparsed": reader.unparsed,
            "ambiguous": reader.ambiguous}


def full_text(course):
    """The prerequisite line, with the corequisite line added the way the labels have it."""
    text = course.get("prereq_text") or ""
    if course.get("coreq_text"):
        text = (text + ". " if text else "") + "Corequisite: " + course["coreq_text"]
    return text


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(INPUT, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    parser = make_parser(courses)
    results = []
    for course in courses:
        text = full_text(course)
        parsed = parse(parser, text, course["code"])
        requires = parsed["requires"]
        for twin in course.get("cross_listed") or []:
            requires = without_course(requires, twin)
        results.append({
            "code": course["code"],
            "prereq_text": text,
            "requires": requires,
            "source": "parser",
            "ambiguous": parsed["ambiguous"],
            "unparsed": parsed["unparsed"],
        })
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"courses": results}, f, indent=1, ensure_ascii=False)
    print("Wrote %s: %d courses, %d with requisites, %d with leftover words, %d ambiguous" % (
        OUTPUT, len(results), sum(1 for r in results if r["requires"]),
        sum(1 for r in results if r["unparsed"]), sum(1 for r in results if r["ambiguous"])))


if __name__ == "__main__":
    main()
