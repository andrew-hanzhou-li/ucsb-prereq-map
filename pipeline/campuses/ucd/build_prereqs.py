"""
build_prereqs.py (UC Davis): read every course's prerequisite text into a tree.

    python pipeline/campuses/ucd/build_prereqs.py

Reads   data/ucd/raw_courses.json   (from extract.py)
        data/ucd/replaced_courses.json   (old courses, and the one that took each one's place)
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
REPLACED = os.path.join("data", "ucd", "replaced_courses.json")
OUTPUT = os.path.join("data", "ucd", "prereqs.json")

# Other ways the catalog writes a subject before a course number.
SUBJECT_NAMES = {}

# Davis's own ways of writing conditions, tried before the shared ones.
EXTRA_RULES = [
    ("consent", r"(?i:\b(?:approval\s+of\s+(?:the\s+)?project|project\s+approval)(?:\s+prior\s+to\s+(?:the\s+)?period\s+of\s+internship)?)"),
    # "Open only to majors of senior standing who qualify for Honors Program": one condition.
    ("restriction", r"(?i:\bopen\s+only\s+to\b[^;]*)"),
    # "Lower division standing in Exercise Biology or related biological science":
    # the "or" is part of the subject, not a second condition.
    ("standing", r"(?i:\b(?:upper|lower)[\s-]+division\s+standing\s+in\s+[^;.]*?(?=\s+and\s+(?:consent|permission)\b|\s*[;.]|\s*$))"),
    ("standing", r"(?i:\bcompletion\s+of\s+\d+\s+units(?!\s+(?:of|in)\b)(?:\s+with\s+a\s+(?:minimum\s+)?GPA\s+of\s+[\d.]+(?:\s+or\s+(?:better|higher))?)?)"),
    ("exam", r"(?i:\b(?:satisfaction|completion)\s+of\s+(?:the\s+)?entry[\s-]+level\s+writing\s+requirement(?:\s*\(\s*ELWR\s*\))?)"),
    ("exam", r"(?i:\b(?:satisfying\s+)?(?:the\s+)?(?:[A-Z]\w+\s+)?placement\s+(?:exam(?:ination)?|test|requirement)\b)"),
    ("exam", r"(?i:\b(?:an?\s+)?[\w ]{0,20}?diagnostic\s+exam(?:ination)?\b[^;]*)"),
    ("restriction", r"(?i:\b(?:seniors?|juniors?)\s+(?:standing\s+)?(?:who\s+)?qualify(?:ing)?\s+for\s+(?:the\s+)?honors(?:\s+program)?)"),
    ("other", r"(?i:\b(?:satisfaction|completion)\s+of\s+(?:the\s+)?upper[\s-]+division\s+(?:writing|composition)\s+requirement)"),
    ("other", r"(?i:\b\d+\s+units\s+of\s+(?:upper|lower)[\s-]+division\s+[\w ]+)"),
    # "A lower division Classics (CLA) course": a kind of course, not a code.
    ("other", r"(?i:\b(?:an?|one|two|three)\s+(?:lower|upper)[\s-]+division\s+[\w ]*?(?:\([A-Z]{2,4}\)\s+)?courses?\b)"),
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
    # "( ECS 034 or 036C )": a bare number takes the subject before it.
    text = re.sub(r"\b([A-Z]{2,4}) (\d{3}[A-Z]{0,3}) or (\d{3}[A-Z]{0,3})\b", r"\1 \2 or \1 \3", text)
    text = re.sub(r"\s*\(\s*can\s+be\s+(?:taken\s+)?concurrent(?:ly)?\s*\)", " [conc]", text, flags=re.I)
    # "completion or concurrent enrollment in MCB 121" -> "MCB 121 [conc]".
    text = re.sub(r"(?i)\bcompletion\s+(?:of\s+)?or\s+concurrent\s+enrollment\s+in\s+([A-Z]{2,4} \d{3}[A-Z]{0,3})", r"\1 [conc]", text)
    text = re.sub(r"\s*\(\s*(?:required|taken)\s+concurrently\s*\)", " [conc]", text, flags=re.I)
    text = re.sub(r"\s+(?:is\s+|must\s+be\s+)?(?:required\s+concurrently|taken\s+concurrently|concurrent\s+enrollment\s+required)\b", " [conc]", text, flags=re.I)
    text = re.sub(r"(\b[A-Z]{2,4} \d{3}[A-Z]{0,3})\s+([A-D][+-]?)\s+or\s+better\b", r"\1 [grade:\2]", text)
    # (A grade written after the concurrency note: "PHY 009A [conc] C- or better".)
    text = re.sub(r"(\[conc\])\s+([A-D][+-]?)\s+or\s+better\b", r"[grade:\2] \1", text)
    # "or equivalent of STA 013": the equivalent is a condition, not the course again.
    text = re.sub(r"\b(?:the\s+)?equivalent\s+of\s+[A-Z]{2,4} \d{3}[A-Z]{0,3}(?:\s*,\s*(?:or\s+)?[A-Z]{2,4} \d{3}[A-Z]{0,3})*",
                  "the equivalent", text)
    # "... . Recommended: CDM 173, CDM 175": a sentence of advice at the end.
    text = re.split(r"\.\s+(?=(?:Recommended|Suggested|Strongly recommended)\b)", text)[0]
    text = re.sub(r"\s+", " ", text)
    return closed_brackets(text.strip(" ."))


def closed_brackets(text):
    """A bracket the catalog forgot to close is closed before the next ";"
    (where no ")" further on could close it): "( A or B; C" -> "( A or B); C".
    A ")" with nothing to close is left out."""
    out, depth = [], 0
    for i, char in enumerate(text):
        if char == ";" and depth > text[i:].count(")"):
            missing = depth - text[i:].count(")")
            out.append(")" * missing)
            depth -= missing
        if char == "(":
            depth += 1
        elif char == ")":
            if depth == 0:
                continue        # (a ")" with nothing to close: "( A or B ))")
            depth -= 1
        out.append(char)
    return "".join(out)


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
            # ("EXB 099 (can be concurrent); ... EXB 099 required concurrently": once is enough.)
            if piece not in flat:
                flat.append(piece)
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
            # (Except "consent of instructor, or equivalent language proficiency".)
            # "Completion of ELWR, upper division standing, or consent of instructor":
            # a choice, when each piece is one condition on its own.
            if split_outside(text, r",\s*or\s+")[1:]:
                pieces = [p for p in split_outside(text, r",\s*or\s+|,\s*") if p]
                if all(self.is_one_condition(p) for p in pieces):
                    return combine("or", [self.read_leaf(p) for p in pieces])
            alternatives = split_outside(text, r",\s*or\s+(?=(?:the\s+)?(?:equivalent|consent|permission)\b)")
            if len(alternatives) > 1:
                return combine("or", [self.read_part(a) for a in alternatives])
            return self.read_leaf(text)
        # "A, B, or C": a list of choices.
        if split_outside(text, r",\s*or\s+")[1:]:
            pieces = [p for p in split_outside(text, r",\s*or\s+|,\s*|\s+or\s+") if p]
            if all(self.is_course_like(p) for p in pieces):
                return combine("or", [self.read_part(p) for p in pieces])
        # "MAT 022A or MAT 027A or BIS 027A , MAT 108": a comma joins with "and",
        # more loosely than "or" does: (MAT 022A | MAT 027A | BIS 027A) & MAT 108.
        together = split_outside(text, r"\s*,\s*(?:and\s+)?")
        # (Not when a piece starts with "or": "HIN 022, or consent of instructor" is a choice.)
        if (len(together) > 1 and all(together) and not any(re.match(r"(?i)or\s", t) for t in together)
                and all(CODE.search(t) or not re.search(r"\sor\s", t) for t in together)):
            if any(split_outside(t, r"\s+or\s+")[1:] for t in together):
                self.ambiguous = True   # (the catalog sometimes means "A or (B, C)")
            return combine("and", [self.read_part(t) for t in together])
        choices = split_outside(text, r"\s+or\s+")
        if len(choices) > 1 and all(choices):
            if any(len(split_outside(c, r"\s*,\s*|\s+and\s+")) > 1 for c in choices):
                self.ambiguous = True
            return combine("or", [self.read_part(c) for c in choices])
        together = split_outside(text, r"\s*,\s*|\s+and\s+")
        if len(together) > 1 and all(together) and all(self.is_course_like(t) for t in together):
            return combine("and", [self.read_part(t) for t in together])
        return self.read_leaf(text)

    def is_one_condition(self, text):
        """Do these words read as one known condition (consent, standing, an
        exam, a restriction), with nothing left over? Loose words such as
        "Art Studio" read as "other", so they don't count."""
        parsed = self.parser.parse(text)
        requires = parsed["requires"]
        return (not parsed["unparsed"] and requires is not None
                and requires["type"] == "condition" and requires.get("kind") != "other")

    def is_course_like(self, text):
        """One course, or a bracketed group with courses in it."""
        text = text.strip()
        return bool(COURSE.match(without_outer_brackets(text))) or (text.startswith("(") and bool(CODE.search(text)))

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


ADVICE = r"\b(?:is\s+|are\s+)?(?:strongly\s+|highly\s+)?(?:recommended|preferred|suggested|encouraged|helpful|useful)\b"


def without_recommendations(text):
    """Parts (or the end of one, after a comma) that are only a
    recommendation aren't requirements."""
    kept = []
    # (A sentence is a part too: "Consent of instructor. Sophomore standing preferred".)
    parts = [sentence for part in split_outside(text, r"\s*;\s*")
             for sentence in split_outside(part, r"\.\s+(?=[A-Z])")]
    for part in parts:
        if re.match(r"(?i)more\s+information\b", part):
            continue            # (a pointer to a web page, not a requirement)
        if not re.search(ADVICE, part, flags=re.I):
            kept.append(part)
            continue
        # "( PSC 001 or PSC 001Y ), PSC 041 recommended": only the last piece
        # (after a comma outside brackets) is advice; the rest is kept.
        pieces = split_outside(part, r"\s*,\s*")
        advice = pieces[-1]
        before = ", ".join(pieces[:-1])
        # "SOC 001, SOC 002, or SOC 003 recommended": the whole list is advice.
        # So is "PHY 009A, PHY 009B or PHY 007A, PHY 007B recommended" (an "or" outside brackets).
        whole_list = re.match(r"(?i)(?:or|and)\s", advice) or split_outside(before, r"\s+or\s+")[1:]
        if before and not whole_list and not re.search(ADVICE, before, flags=re.I):
            kept.append(before)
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


def courses_in(node):
    if not node or node["type"] == "condition":
        return set()
    return {node["code"]} if node["type"] == "course" else set().union(*map(courses_in, node["items"]))


def with_replacements(node, replaced, rather=None):
    """A prerequisite that names a replaced course is met by the new one too:
    "BIS 002A" -> "BIO 002 or BIS 002A". The new one comes first, also where the
    catalog names both, because the first is the one Auto-fill plans; `rather` has
    the courses that go before it ("BIS 002A or BIS 010": BIS 010 is one course,
    BIO 002 needs BIO 001 and its lab too)."""
    if not node or node["type"] == "condition":
        return node
    if node["type"] == "course":
        new = replaced.get(node["code"])
        return {"type": "or", "items": [dict(node, code=new), node]} if new else node
    if node["type"] == "and":
        return dict(node, items=[with_replacements(item, replaced, rather) for item in node["items"]])

    def beside_new(item):       # does another option have the new courses for all its old ones?
        new = {replaced[code] for code in courses_in(item) if code in replaced}
        return bool(new) and any(new <= courses_in(other) for other in node["items"] if other is not item)

    old = [item for item in node["items"] if beside_new(item)]
    items = []
    for item in node["items"]:
        if not any(item is o for o in old):
            changed = with_replacements(item, replaced, rather)
            items += changed["items"] if changed is not item and item["type"] == "course" else [changed]
    first = {(rather or {}).get(item.get("code")) for item in old + items}
    return dict(node, items=sorted(items + old, key=lambda item: item["type"] != "course" or item["code"] not in first))


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(INPUT, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    with open(REPLACED, encoding="utf-8") as f:
        replacements = json.load(f)
    parser = make_parser(courses)
    results = []
    for course in courses:
        parsed = parse(parser, course["prereq_text"], course["code"])
        requires = parsed["requires"]
        for twin in course.get("cross_listed") or []:
            requires = without_course(requires, twin)
        requires = without_course(with_replacements(requires, replacements["replaced"], replacements["rather"]), course["code"])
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
