"""
check_translations.py (UC Berkeley): codes a hand-translated rule's own
words name that its node doesn't have.

    python pipeline/campuses/ucb/check_translations.py [--all]

Reads   data/ucb/majors_translated.json   hand translations, by rule id
        data/ucb/programs/*.json          (build_majors.py: each translated
                                          node keeps the rule's words as notes)
        data/ucb/raw_courses.json         the current course list

A translation should keep every course its rule names, also a retired one
(not in the current course list): a student who took it before still has it.
It shows as inactive and Auto-fill doesn't plan it. Codes named in an
exclusion ("not X", "excluding X", "X does not count") must stay out: this
check can't tell those apart, so it prints the words before each code, and
`KNOWN` lists the codes left out on purpose, with the reason.

Without --all, only retired codes are listed (a current course left out may
be one the rule excludes, and is checked by hand). Exit status 1 if a retired
code is missing and not in `KNOWN`.
"""

import glob
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TRANSLATED = os.path.join("data", "ucb", "majors_translated.json")
PROGRAMS = os.path.join("data", "ucb", "programs")
COURSES = os.path.join("data", "ucb", "raw_courses.json")

# (rule id, code): why the translation leaves the code out.
KNOWN = {
    ("vcaoZzpCpQB9JpXLQAwZ", "ESPM 164GIS"): "a title run into the code (ESPM 164, in the list)",
    ("vcaoZzpCpQB9JpXLQAwZ", "ESPM C176CLIMATE"): "a title run into the code (ESPM C176, in the list)",
    ("JnX5c39JDMLM3V9TXq2A", "ARCH C171"): "\"LD ARCH C171\" is LDARCH C171, in the list",
    ("KqO2rTR6", "NUCENG 196"): "named in a cap on research units, not as a course of the list",
    ("N0viNGW4JEpmxUtYBRqV", "MATH 1A"): "section_choices.json puts MATH 51, its 2025 number, in its place",
    ("N0viNGW4JEpmxUtYBRqV", "MATH 1B"): "section_choices.json puts MATH 52, its 2025 number, in its place",
    ("DVbcpZ5Fku82aJTcyo40", "MATH 1A"): "section_choices.json adds MATH 51, its 2025 number",
    ("DVbcpZ5Fku82aJTcyo40", "MATH 1B"): "section_choices.json adds MATH 52, its 2025 number",
    ("RkcDAajO", "DATA 184"): "\"C182/Data C182, 184, 186\": the numbers after it are COMPSCI's",
    ("RkcDAajO", "DATA 186"): "\"C182/Data C182, 184, 186\": the numbers after it are COMPSCI's",
    ("RkcDAajO", "DATA W186"): "\"C182/Data C182, 184, 186\": the numbers after it are COMPSCI's",
    ("RkcDAajO", "DATA 189"): "\"C182/Data C182, 184, 186\": the numbers after it are COMPSCI's",
}

# (Letters after the digits end before a title run into the code: "MATH
# 16BAnalytic Geometry" is MATH 16B.)
NUMBER = r"[A-Z]{0,2}\d+(?:[A-Z]*?(?=[A-Z][a-z]|[^A-Za-z]|$))"
# (One line at a time: a title above a number on the next line isn't a name.
# "Computer Science: C149, 152" names COMPSCI courses.)
LIST = re.compile(r"(?P<subject>[A-Z][A-Za-z&]*(?:,?[ \t]+(?:and[ \t]+|&[ \t]+|of[ \t]+)?[A-Z][A-Za-z&]*){0,4}):?[ \t]+"
                  r"(?P<numbers>" + NUMBER + r"(?:[ \t]*(?:,[ \t]*(?:and[ \t]+|or[ \t]+)?|[ \t]+and[ \t]+|[ \t]+or[ \t]+|/|\+)[ \t]*" + NUMBER + r")*)")


def subject_words():
    spec = importlib.util.spec_from_file_location("ucb_prereqs", os.path.join(HERE, "build_prereqs.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    words = {k.lower(): v for k, v in module.SUBJECT_NAMES.items()}
    # (Department names the program pages use that requisites don't.)
    words.update({"materials science and engineering": "MATSCI", "plant and microbial biology": "PLANTBI",
                  "industrial engineering and operations research": "INDENG", "bioengineering": "BIOENG",
                  "environmental science, policy and management": "ESPM"})
    return words


def named_codes(text, subjects, words):
    """Every course code the words name, in order, with the words just before
    it: "Integrative Biology 31, 41" and "MCELLBI C61, C62" alike. Graduate
    courses (200 and up) are left out, as in the lists."""
    found = []
    # ("182 (or L182, W182)": other codes of the list.)
    text = re.sub(r"\s*\(or\s+([^)]*)\)", r", \1", text.replace("\u2013", "-"))
    # (The old catalog's "ENE,RES W100" is ENERES W100.)
    text = text.replace("ENE,RES ", "ENERES ")
    # ("103*": a mark for a footnote.)
    text = re.sub(r"(\d[A-Z]*)\*+", r"\1", text)
    # ("the Physics 7 series" names a series, not a course PHYSICS 7.)
    text = re.sub(r"\b[A-Z]{0,2}\d+[A-Z]*\s+series\b", "series", text)
    # (Other words in brackets are a note: "MCELLBI C100A (It is strongly
    # preferred ...), 100B, 102" goes on after it.)
    text = re.sub(r"[ \t]*\([^)\n]*\)", "", text)
    for match in LIST.finditer(text):
        parts = match.group("subject").split()
        # (A code, "INTEGBI 31", is the last word; a name, "Integrative
        # Biology 31", must be all the capitalized words before the number:
        # "Civil Engineering 101" isn't ENGIN 101.)
        name = re.sub(r"\s+", " ", match.group("subject"))
        if parts[-1] in subjects:
            subject = parts[-1]
        elif name.lower() in words:
            subject = words[name.lower()]
        elif name in subjects:
            subject = name
        else:
            continue
        before = text[max(0, match.start() - 40):match.start()].replace("\n", " ")
        after = text[match.end():match.end() + 3]
        numbers = re.findall(NUMBER, match.group("numbers"))
        if re.match(r"\s*-\s*[A-Z]{0,2}\d", after):
            # ("Any EECS 100-H191 course": a range, whose first number is no
            # course by itself; the lists keep the range's current courses.)
            numbers = numbers[:-1]
        for number in numbers:
            if int(re.search(r"\d+", number).group(0)) >= 200:
                continue
            found.append((subject + " " + number, before))
    return found


EXCLUSION = re.compile(r"(?i)\b(?:not|except|excluding|exclusions?|excluded|cannot|can't|no\s+credit)\b")


def excluded_codes(text, subjects, words):
    """Codes the words name in an exclusion: on a line with "not",
    "excluding", "cannot" and the like ("- ELENG or COMPSCI 195, H196 ... will
    not be accepted"), or under a heading line with such a word, up to the
    next heading ("Exclusions - technical electives cannot include:" and
    the lines after it). A line that only says a course is "not required" is
    left out too: when in doubt, a code stays out of the list."""
    out, under = set(), False
    for line in text.split("\n"):
        heading = line.rstrip().endswith(":")
        if heading:
            under = bool(EXCLUSION.search(line))
        # (Words in brackets are about the codes in them: "MCELLBI C100A (...
        # no credit for Bioengineering 103 after ...), 100B, 102" excludes
        # BIOENG 103, not MCELLBI 102.)
        bare = re.sub(r"\([^)]*\)", " ", line)
        if under:
            out |= {code for code, _ in named_codes(line, subjects, words)}
        # (Sentence by sentence: "Public Health: C102, 112 ... Not 141, 142"
        # keeps C102 and 112.)
        for sentence in re.split(r"(?<=\.)\s+(?=[A-Z])", bare):
            # ("may not use both CIV ENG 106 and EPS C180": either counts, not both.)
            if EXCLUSION.search(sentence) and not re.search(r"(?i)\bnot\s+(?:\w+\s+)?both\b", sentence):
                out |= {code for code, _ in named_codes(sentence, subjects, words)}
        for inside in re.findall(r"\([^)]*\)", line):
            if EXCLUSION.search(inside):
                out |= {code for code, _ in named_codes(inside[1:-1], subjects, words)}
    return out


def codes_of(node):
    if node.get("type") == "course":
        return [node.get("code")]
    out = []
    for item in node.get("items") or []:
        out += codes_of(item)
    return out


def translated_nodes(hand):
    """(program file, node) for each node made from a hand translation."""
    for path in sorted(glob.glob(os.path.join(PROGRAMS, "*.json"))):
        if path.endswith("index.json"):
            continue
        with open(path, encoding="utf-8") as f:
            program = json.load(f)

        def walk(node):
            if node.get("catalog_rule_id") in hand and node.get("type") != "text":
                yield node
            for item in node.get("items") or []:
                yield from walk(item)
        for section in program["sections"]:
            for node in walk(section["requirement"]):
                yield os.path.basename(path)[:-5], node


def missing(everything=False):
    with open(TRANSLATED, encoding="utf-8") as f:
        hand = json.load(f)
    with open(COURSES, encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    subjects = {c["subject"] for c in catalog.values()}
    words = subject_words()
    rows = []
    for stem, node in translated_nodes(hand):
        rule = node["catalog_rule_id"]
        have = set(codes_of(node))
        # (The rule's own words: build_majors.py keeps them as the node's notes.)
        text = node.get("notes") or ""
        seen = excluded_codes(text, subjects, words)
        for code, before in named_codes(text, subjects, words):
            if code in have or code in seen:
                continue
            seen.add(code)
            retired = code not in catalog
            if retired or everything:
                rows.append({"program": stem, "rule": rule, "code": code, "retired": retired, "before": before,
                             "known": KNOWN.get((rule, code))})
    return rows


def main():
    rows = missing("--all" in sys.argv)
    bad = 0
    for row in rows:
        mark = "retired" if row["retired"] else "current"
        if row["known"]:
            mark += ", left out: " + row["known"]
        elif row["retired"]:
            bad += 1
        print("%-50s %s %-14s (%s)  ...%s" % (row["program"], row["rule"], row["code"], mark, row["before"]))
    print("%d retired codes named by a rule's words but not in its node" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
