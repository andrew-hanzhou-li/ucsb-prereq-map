"""
build_prereqs.py (UC Davis): read every course's prerequisite text into a tree.

    python pipeline/campuses/ucd/build_prereqs.py

Reads   data/ucd/raw_courses.json   (from extract.py)
Writes  data/ucd/prereqs.json       the same shape as UCSB's data/prereqs.json

The parser is shared with the other campuses (pipeline/parser.py). Davis
writes its prerequisites in a regular way, which this file turns into the
shape the shared parser reads:

    "( CHE 002B or CHE 002BH ); BIS 002A ; PHY 007A (can be concurrent); or consent of instructor"

    ";"                      separates requirements that are all needed
    "; or X"                 X is another way to meet everything before it
    "( ... , ... )"          a group; a comma inside it joins with "and"
    "(can be concurrent)"    the course may be taken in the same quarter
    "C- or better"           the lowest grade that counts
    "... recommended"        advice, not a requirement (left out)
"""

import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

from parser import Parser   # noqa: E402  (pipeline/parser.py, found through PIPELINE)

INPUT = os.path.join("data", "ucd", "raw_courses.json")
OUTPUT = os.path.join("data", "ucd", "prereqs.json")

# Other ways the catalog writes a subject before a course number.
SUBJECT_NAMES = {}

# Davis's own ways of writing conditions, tried before the shared ones.
EXTRA_RULES = [
    ("consent", r"(?i:\b(?:consent|permission)\s+of\s+(?:the\s+)?(?:instructor|department|program|sponsoring\s+faculty|faculty\s+sponsor)"
                r"(?:\s+(?:and|or)\s+(?:the\s+)?(?:instructor|department|program|director))?)"),
    ("exam", r"(?i:\b(?:must\s+)?(?:satisfy|satisfaction\s+of|passing|completion\s+of)\s+(?:the\s+)?[\w ]{0,40}?placement\s+(?:exam(?:ination)?|requirement|test))"),
    ("other", r"(?i:\b(?:or\s+)?(?:the\s+)?equivalent(?:\s+language)?(?:\s+proficiency)?\b)"),
]

NOT_SUBJECTS = {"AP", "IB", "GE", "UC", "UCD", "GPA", "AND", "OR"}


def subject_codes(courses):
    """Davis's subject codes: those of its courses, plus any written in
    capitals right before a three-digit number in a prerequisite (an older
    subject a prerequisite can still name)."""
    codes = {c["subject"] for c in courses}
    for course in courses:
        for word in re.findall(r"\b([A-Z]{2,4}) \d{3}", course["prereq_text"]):
            if word not in NOT_SUBJECTS:
                codes.add(word)
    return codes


def make_parser(courses):
    return Parser(subject_codes(courses), SUBJECT_NAMES, EXTRA_RULES, brackets=True)


COURSE = re.compile(r"^([A-Z]{2,4}) (\d{3}[A-Z]{0,3})((?:\s*\[(?:grade:[A-D][+-]?|conc)\])*)$")
CODE = re.compile(r"\b[A-Z]{2,4} \d{3}[A-Z]{0,3}\b")


def tidy(text):
    """Davis's course notes as markers that can't be mistaken for "or":
    "CHE 002B C- or better" -> "CHE 002B [grade:C-]", "(can be concurrent)" -> "[conc]"."""
    text = text.replace("{", "(").replace("}", ")")
    text = re.sub(r"\s*\(\s*can\s+be\s+(?:taken\s+)?concurrent(?:ly)?\s*\)", " [conc]", text, flags=re.I)
    text = re.sub(r"\s+(?:is\s+|must\s+be\s+)?(?:required\s+concurrently|taken\s+concurrently)\b", " [conc]", text, flags=re.I)
    text = re.sub(r"(\b[A-Z]{2,4} \d{3}[A-Z]{0,3})\s+([A-D][+-]?)\s+or\s+better\b", r"\1 [grade:\2]", text)
    # (A grade written after the concurrency note: "PHY 009A [conc] C- or better".)
    text = re.sub(r"(\[conc\])\s+([A-D][+-]?)\s+or\s+better\b", r"[grade:\2] \1", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .")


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
        flat.extend(item["items"] if item["type"] == kind else [item])
    if not flat:
        return None
    return flat[0] if len(flat) == 1 else {"type": kind, "items": flat}


class Reader:
    """Reads one prerequisite line. Courses and the brackets, semicolons,
    "or" and commas between them are read here; any other words go to the
    shared parser, which knows conditions ("consent of instructor",
    "upper division standing") and free-text course mentions."""

    def __init__(self, parser):
        self.parser = parser
        self.ambiguous = False
        self.unparsed = []

    def read(self, text):
        # ";" joins requirements; "; or X" makes X another way to meet all before it.
        result = None
        for part in split_outside(text, r"\s*;\s*"):
            if not part:
                continue
            alternative = re.match(r"(?i)^or\s+", part)
            node = self.read_part(part[alternative.end():] if alternative else part)
            if result is None:
                result = node
            elif alternative:
                result = combine("or", [result, node])
            else:
                result = combine("and", [result, node])
        return result

    def read_part(self, text):
        text = without_outer_brackets(text)
        if not text:
            return None
        # Words with no course in them ("upper division standing in Theatre
        # Dance, Art Studio or Design") are one condition: don't split them.
        if not CODE.search(text):
            return self.read_leaf(text)
        # "A, B, or C": a list of choices.
        if split_outside(text, r",\s*or\s+")[1:]:
            pieces = [p for p in split_outside(text, r",\s*or\s+|,\s*|\s+or\s+") if p]
            if all(self.is_course_like(p) for p in pieces):
                return combine("or", [self.read_part(p) for p in pieces])
        choices = split_outside(text, r"\s+or\s+")
        if len(choices) > 1 and all(choices):
            if any(len(split_outside(c, r"\s*,\s*|\s+and\s+")) > 1 for c in choices):
                self.ambiguous = True
            return combine("or", [self.read_part(c) for c in choices])
        together = split_outside(text, r"\s*,\s*|\s+and\s+")
        if len(together) > 1 and all(together) and all(self.is_course_like(t) for t in together):
            return combine("and", [self.read_part(t) for t in together])
        return self.read_leaf(text)

    def is_course_like(self, text):
        text = without_outer_brackets(text)
        return bool(COURSE.match(text)) or (text.startswith("(") and bool(CODE.search(text)))

    def read_leaf(self, text):
        match = COURSE.match(text.strip())
        if match:
            notes = match.group(3) or ""
            grade = re.search(r"grade:([A-D][+-]?)", notes)
            return {"type": "course", "code": match.group(1) + " " + match.group(2),
                    "concurrent": "[conc]" in notes, "min_grade": grade.group(1) if grade else None}
        # Words: the shared parser reads them (put the course notes back in words first).
        words = re.sub(r"\s*\[grade:([A-D][+-]?)\]", r" with a grade of \1 or better", text)
        words = words.replace("[conc]", "(may be taken concurrently)")
        parsed = self.parser.parse(words)
        self.unparsed += parsed["unparsed"]
        self.ambiguous = self.ambiguous or parsed["ambiguous"]
        return parsed["requires"]


def without_recommendations(text):
    """Parts (or the end of one, after a comma) that are only a
    recommendation aren't requirements."""
    kept = []
    for part in split_outside(text, r"\s*;\s*"):
        if re.search(r"\b(?:is\s+|are\s+)?(?:strongly\s+|highly\s+)?recommended\b", part, flags=re.I):
            before = re.split(r",\s*[^,]*\brecommended\b.*$", part, flags=re.I)[0]
            if before != part and before.strip():
                kept.append(before.strip())
            continue
        kept.append(part)
    return "; ".join(kept)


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
    """The answer for one course: {"requires", "unparsed", "ambiguous"}."""
    text = without_recommendations(tidy(prereq_text or ""))
    if not text:
        return {"requires": None, "unparsed": [], "ambiguous": False}
    reader = Reader(parser)
    requires = without_course(reader.read(text), code)
    return {"requires": requires, "unparsed": reader.unparsed, "ambiguous": reader.ambiguous}


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(INPUT, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    parser = make_parser(courses)
    results = []
    for course in courses:
        parsed = parse(parser, course["prereq_text"], course["code"])
        requires = parsed["requires"]
        for twin in course.get("cross_listed") or []:
            requires = without_course(requires, twin)
        results.append({
            "code": course["code"],
            "prereq_text": course["prereq_text"],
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
