"""
build_prereqs.py (UC Merced): read every course's requisite lines into a tree.

    python pipeline/campuses/ucm/build_prereqs.py

Reads   data/ucm/raw_courses.json   (from extract.py)
Writes  data/ucm/prereqs.json       the same shape as UCSB's data/prereqs.json

Merced's requisites come from its course system, one labeled line per kind
(extract.py joins them with ". "):

    Prerequisite Courses: CSE 015 and (MATH 023 or MATH 023H or equivalent exam)
    Prerequisite Courses with Concurrent Option: CSE 031     (before or in the same semester)
    Corequisite Courses: BIO 105                             (in the same semester)
    Open only to the following class level(s): Junior, Senior          class standing
    Open only to following major/minor(s): Anthropology (Undergraduate)  a restriction
    Instructor Permission Required: Yes                                   consent

Every line is needed. Inside a line "and" / "or" / brackets give the logic;
"with B- or better" is a grade; ", which may be taken concurrently" marks the
course before it; "equivalent exam" is an exam condition. A few phrases name
no course ("any lower-division HIST course", "one course in the GASP 076
series", "Two of the following courses: ..."): each is one condition of kind
"other", read before the logic so its commas and "or"s don't split it.
"""

import json
import os
import re
import sys

INPUT = os.path.join("data", "ucm", "raw_courses.json")
OUTPUT = os.path.join("data", "ucm", "prereqs.json")

LABELS = [
    ("concurrent", "Prerequisite Courses with Concurrent Option"),
    ("prereq", "Prerequisite Courses"),
    ("coreq", "Corequisite Courses"),
    ("levels", "Open only to the following class level(s)"),
    ("majors", "Open only to following major/minor(s)"),
    ("consent", "Instructor Permission Required"),
]

# Phrases that name no single course, each one "other" condition. Tried in
# order, on the line before its logic is read; "[^()]*?" keeps a phrase
# inside its own brackets.
OTHER_PHRASES = [
    r"(?i)\btwo\s+of\s+the\s+following\s+courses\s*:.*$",
    r"(?i)\bany\s+combination\s+of\s+two\s+lower[\s-]+division\s+[A-Z]+\s+courses\b",
    r"(?i)\bany\s+[A-Z]+\s+seminar\s+numbered\s+between\s+[A-Z]+\s+\d+\s*-\s*\d+",
    r"(?i)\b(?:any|at\s+least\s+one|one)\s+(?:other\s+)?(?:(?:lower|upper)[\s-]+division\s+)?"
    r"(?:[A-Z]{2,5}(?:,\s*(?:or\s+)?[A-Z]{2,5})*(?:\s+or\s+[A-Z]{2,5})?\s+)?"
    r"(?:course|seminar|fieldwork)s?\b(?!\s+in\s+the)",
    r"(?i)\bone\s+cou?r?se\s+in\s+the\s+[A-Z]{2,5}\s+\d{3}[A-Z]?(?:\s+series)?",
    r"(?i)\bthree\s+years\s+of\s+high\s+school[^()]*?(?=\s+or\s+|\s+and\s+|$)",
    r"(?i)\bequivalent\s+courses\b",
]

STANDING = r"(?i)\b(?:freshman|sophomore|junior|senior|graduate|junior/senior)\s+standing\b(?:\s+in\s+(?:the\s+)?[A-Za-z]+(?:\s+or\s+[A-Z][a-z]+)?)?"
CONSENT = r"(?i)\b(?:consent|permission)\s+of\s+(?:the\s+)?instructor\b"
EXAM = r"(?i)\bequivalent\s+exam\b|\bminimum\s+score\s+of\s+\d+\s+on\s+the\s+[\w ]*?placement\s+exam\b|\bplacement\s+exam\b"


def split_outside(text, separator):
    """`text` split at `separator` (a regular expression) where it is
    outside brackets."""
    parts, depth, start, i = [], 0, 0, 0
    pattern = re.compile(separator)
    while i < len(text):
        char = text[i]
        if char in "([":
            depth += 1
        elif char in ")]":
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


def marked(node):
    """Every course in the tree marked "may be taken in the same semester"."""
    if node is None:
        return None
    if node["type"] == "course":
        return dict(node, concurrent=True)
    if node["type"] in ("and", "or"):
        return dict(node, items=[marked(i) for i in node["items"]])
    return node


def condition(kind, text):
    return {"type": "condition", "kind": kind, "text": text}


def make_parser(courses):
    """What the reader needs: the subject codes (to mend "CSE100", "CE020",
    "CHEM 2L" into catalog codes)."""
    return {"subjects": sorted({c["subject"] for c in courses}, key=len, reverse=True)}


def catalog_code(subject, digits, suffix):
    return "%s %s%s" % (subject, digits.zfill(3), suffix)


def tidy(text, parser):
    """Words that are notes on a course become markers: "with B- or better"
    -> "[grade:B-]", ", which may be taken concurrently" -> "[conc]". Codes
    written short or without a space are mended. "AND"/"OR" are lowered,
    and ", or" / ", and" lose their commas."""
    subjects = "|".join(re.escape(s) for s in parser["subjects"])
    text = re.sub(r"(?<![A-Za-z])(%s) ?(\d{1,3})([A-Z]{0,2})(?![\w-])" % subjects,
                  lambda m: catalog_code(m.group(1), m.group(2), m.group(3)), text)
    # (A code glued together from a subject no longer in the catalog: "CE020".)
    text = re.sub(r"(?<![A-Za-z])([A-Z]{2,5})(\d{3}[A-Z]?)(?![\w-])", r"\1 \2", text)
    text = re.sub(r"(\d[A-Z]?)(or|and)\b", r"\1 \2", text)
    text = re.sub(r"\b(or|and)(\s+\1)+\b", r"\1", text)          # "CHEM 002 or or CHEM 002H"
    text = re.sub(r"\s*\((?:[^()\d]*\s)?course\)", "", text)       # "UGIC 303 (UC Berkeley course)"
    # A line missing its last closing brackets (BIOE 140) gets them at the end.
    text += ")" * max(0, text.count("(") - text.count(")"))
    text = re.sub(r"\bAND\b", "and", text)
    text = re.sub(r"\bOR\b", "or", text)
    text = re.sub(r"\s+with\s+(?:a\s+)?(?:grade\s+of\s+)?([A-D][+-]?)\s+or\s+better\b", r" [grade:\1]", text)
    text = re.sub(r",?\s*which\s+may\s+be\s+taken\s+concurrently\b", " [conc]", text, flags=re.I)
    text = re.sub(r"\s*\(who\s+may\s+require[^()]*\)", "", text, flags=re.I)
    text = re.sub(r",\s*(and|or)\s+", r" \1 ", text)
    return re.sub(r"\s+", " ", text).strip(" .")


class Reader:
    def __init__(self, parser):
        self.parser = parser
        self.ambiguous = False
        self.unparsed = []
        self.others = []

    def protect(self, text):
        """Each phrase that names no course becomes "[other:N]"."""
        for pattern in OTHER_PHRASES:
            def keep(match):
                self.others.append(match.group(0).strip())
                return "[other:%d]" % (len(self.others) - 1)
            text = re.sub(pattern, keep, text)
        return text

    def read_line(self, text):
        return self.read(self.protect(tidy(text, self.parser)))

    def read(self, text):
        text = without_outer_brackets(text)
        if not text:
            return None
        choices = split_outside(text, r"\s+or\s+")
        together = split_outside(text, r"\s+and\s+")
        if len(choices) > 1 and len(together) > 1:
            # Mixed with no brackets. When each "or" only adds "equivalent exam",
            # the exam goes with the item next to it: "A or equivalent exam and
            # (B or ...)" (BIOE 045), "(A or B) and any lower-division BIO course
            # or equivalent exam" (ESS 141). Otherwise "and" binds tighter.
            self.ambiguous = True
            if all(re.match(r"(?i)equivalent\s+exam\b", c) for c in choices[1:]) or \
                    re.search(r"\bor\s+equivalent\s+exam\s+and\b", text, flags=re.I):
                return combine("and", [self.read(t) for t in together])
            return combine("or", [self.read(c) for c in choices])
        if len(choices) > 1:
            return combine("or", [self.read(c) for c in choices])
        if len(together) > 1:
            return combine("and", [self.read(t) for t in together])
        pieces = split_outside(text, r",\s*")
        if len(pieces) > 1 and all(pieces):
            return combine("and", [self.read(p) for p in pieces])
        return self.read_leaf(text)

    def read_leaf(self, text):
        text = text.strip(" .,")
        match = re.match(r"^([A-Z]{2,5} \d{3}[A-Z]{0,2})((?:\s*\[(?:grade:[A-D][+-]?|conc)\])*)$", text)
        if match:
            notes = match.group(2) or ""
            grade = re.search(r"grade:([A-D][+-]?)", notes)
            return {"type": "course", "code": match.group(1), "concurrent": "[conc]" in notes,
                    "min_grade": grade.group(1) if grade else None}
        group = re.match(r"^(\(.*\))\s*\[conc\]$", text)
        if group:
            return marked(self.read(group.group(1)))
        other = re.match(r"^\[other:(\d+)\]$", text)
        if other:
            return condition("other", self.others[int(other.group(1))])
        if re.search(EXAM, text):
            return condition("exam", text)
        if re.search(CONSENT, text):
            return condition("consent", text)
        if re.search(STANDING, text):
            # ("Junior/Senior standing" is junior standing or higher, for the planner's first year.)
            return condition("standing", re.sub(r"(?i)\bjunior/senior\s+standing", "junior standing or higher", text))
        if re.search(r"(?i)\bequivalent\b", text):
            return condition("other", text)
        self.unparsed.append(text)
        return condition("other", text)


def standing_words(levels):
    """The class levels as words the planner reads for a first year
    (site/planner.js standingYear()): "Junior, Senior" -> "junior standing
    or higher". With Freshman in the list there is no lowest year to keep."""
    order = ["Freshman", "Sophomore", "Junior", "Senior"]
    named = [l for l in order if re.search(r"\b%s\b" % l, levels)]
    if not named or "Freshman" in named:
        years = {"Freshman": "first-year", "Sophomore": "second-year", "Junior": "third-year", "Senior": "fourth-year"}
        return "open only to %s students" % ", ".join(years[l] for l in named) if named else "open only to " + levels
    if named == ["Senior"]:
        return "senior standing"
    return "%s standing or higher" % named[0].lower()


def lines_of(text):
    """{kind: text} for the labeled lines; words outside any label under "other"."""
    names = "|".join(re.escape(name) for _, name in LABELS)
    pieces = re.split(r"(?:^|\.\s+)(%s):\s*" % names, text)
    found = {}
    if pieces[0].strip(" ."):
        found["other"] = pieces[0].strip(" .")
    for name, body in zip(pieces[1::2], pieces[2::2]):
        kind = next(k for k, n in LABELS if n == name)
        found[kind] = body.strip(" .")
    return found


def merged_concurrent(node):
    """In an "and", X and X* together are X*: a course named in both
    prerequisite lines may be taken before or in the same semester."""
    if node is None or node["type"] not in ("and", "or"):
        return node
    items = [merged_concurrent(i) for i in node["items"]]
    if node["type"] == "and":
        both = {i["code"] for i in items if i["type"] == "course" and i.get("concurrent")}
        items = [i for i in items if not (i["type"] == "course" and not i.get("concurrent") and i["code"] in both)]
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


# Sentences after the labeled lines (extract.py keeps them at the end, or
# they follow a line's own text). Each is advice (left out), another way in,
# a restriction, consent, a course line with no label, or some other
# condition. Tried in this order.
ADVICE_SENTENCE = (r"(?i)recommended|preferred|\bshould\b|\bequivalent\s+to\b|may\s+be\s+repeated|priority|"
                   r"if\s+space\s+is\s+available|intended\s+to\s+be\s+taken|cohort\s+model|emphasis$|NACE|"
                   r"fill\s+out|not\s+available\s+for\s+academic\s+credit|sections\s+will\s+be|"
                   r"must\s+be\s+taken\s+each\s+semester|may\s+be\s+required")
ANOTHER_WAY = r"(?i)\b(?:have\s+not\s+(?:completed|taken)|non-majors)\b.*\b(?:permission|consent)\b"
RESTRICTION_SENTENCE = (r"(?i)students\s+only|acceptance\s+into|^open\s+(?:only\s+)?to\b|restricted\s+to|not\s+open\s+to|"
                        r"must\s+(?:be|have\s+been)\s+(?:accepted|enrolled|offered)|^for\s+.*\bmajors\b|"
                        r"intended\s+for\s+students|may\s+not\s+take\s+this\s+course")
CONSENT_SENTENCE = r"(?i)\bconsent\b|\bpermission\b|\baudition\b"


def sentence_node(reader, sentence, result):
    """`result` with one trailing sentence added (see above)."""
    if re.search(ADVICE_SENTENCE, sentence):
        return result
    if re.search(ANOTHER_WAY, sentence):
        other = condition("consent", sentence)
        if re.search(STANDING, sentence):
            other = combine("and", [condition("standing", sentence), other])
        return combine("or", [result, other]) if result is not None else other
    if re.search(RESTRICTION_SENTENCE, sentence):
        return combine("and", [result, condition("restriction", sentence)])
    if re.search(CONSENT_SENTENCE, sentence):
        return combine("and", [result, condition("consent", sentence)])
    if re.match(r"^[A-Z]{2,5} ?\d", sentence):
        return combine("and", [result, reader.read_line(sentence)])
    return combine("and", [result, condition("other", sentence)])


def parse(parser, prereq_text, code=None):
    """The answer for one course: {"requires", "unparsed", "ambiguous"}."""
    reader = Reader(parser)
    lines = lines_of(prereq_text or "")
    extra = []
    for kind in list(lines):
        sentences = split_outside(lines[kind], r"\.\s+(?=[A-Z])")
        if kind == "other":
            extra += sentences
            del lines[kind]
        else:
            lines[kind] = sentences[0]
            extra += sentences[1:]
    result = None
    if lines.get("prereq"):
        result = combine("and", [result, reader.read_line(lines["prereq"])])
    for kind in ("concurrent", "coreq"):
        if lines.get(kind):
            result = combine("and", [result, marked(reader.read_line(lines[kind]))])
    if lines.get("levels"):
        result = combine("and", [result, condition("standing", standing_words(lines["levels"]))])
    if lines.get("majors"):
        result = combine("and", [result, condition("restriction", "Open only to: " + lines["majors"])])
    if lines.get("consent", "").lower().startswith("yes"):
        result = combine("and", [result, condition("consent", "Instructor permission required")])
    for sentence in extra:
        result = sentence_node(reader, sentence.strip(" ."), result)
    return {"requires": merged_concurrent(without_course(result, code)), "unparsed": reader.unparsed,
            "ambiguous": reader.ambiguous}


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(INPUT, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    parser = make_parser(courses)
    results = []
    for course in courses:
        text = course.get("prereq_text") or ""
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
