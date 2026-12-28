"""
build_prereqs.py (UC Riverside): read every course's prerequisite text into a tree.

    python pipeline/campuses/ucr/build_prereqs.py

Reads   data/ucr/raw_courses.json   (from extract.py)
        data/ucr/overrides.json     (hand corrections for text the parser gets wrong)
Writes  data/ucr/prereqs.json       the same shape as UCSB's data/prereqs.json

The reader is the one written for UC Santa Cruz (pipeline/campuses/ucsc),
which came from UC Davis's, with Riverside's wording turned into the same
marks first:

    "MATH 005C with a grade of C- or better or MATH 09HC with a grade of C- or better;
     MATH 110 with a grade of C- or better, may be taken concurrently; or equivalent;
     or consent of instructor"

    ";" and "and"            requirements that are all needed
    "or"                     a choice; "and" binds tighter ("A or B and C" = A | (B & C))
    ","                      "and", more loosely than "or" (a list ending ", or" is a choice)
    "; or X"                 another way to meet everything before it
    "X, may be taken concurrently", "concurrent enrollment in X"
                             X may (or must) be taken in the same quarter
    "X with a grade of C- or better", "X, Y with grades of C- or better"
                             the lowest grade that counts
    "restricted to class level standing of junior, or senior"
                             class standing (one condition)
    "restricted to major(s) ..."
                             a group of students
    "... recommended"        advice, not a requirement (left out)
"""

import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

from overrides import apply_override, read_overrides   # noqa: E402  (pipeline/overrides.py, found through PIPELINE)
from parser import Parser   # noqa: E402

INPUT = os.path.join("data", "ucr", "raw_courses.json")
OVERRIDES = os.path.join("data", "ucr", "overrides.json")
OUTPUT = os.path.join("data", "ucr", "prereqs.json")

# Riverside writes subjects only as codes ("CS 010A"), never as names.
SUBJECT_NAMES = {}

# Riverside's own ways of writing conditions, tried before the shared ones.
YEAR = r"(?:freshm[ae]n|sophomores?|juniors?|seniors?|credential\s+only|masters?|graduate|doctoral|first-year)"
LIST_JOIN = r"(?:\s*,\s*(?:and\s+|or\s+)?|\s+or\s+|\s+and\s+)"
RIVERSIDE_RULES = [
    # "restricted to class level standing of junior, or senior": one condition.
    ("standing", r"(?i:\b(?:restricted\s+to\s+)?class\s+level\s+standing\s+of\s+%s(?:%s%s)*)" % (YEAR, LIST_JOIN, YEAR)),
    # "sophomore, junior, or senior standing", "junior status", "senior standing in Philosophy or ...".
    ("standing", r"(?i:\b(?:(?:freshman|sophomore|junior|senior)%s)*(?:freshman|sophomore|junior|senior|upper[\s-]+division|lower[\s-]+division)\s+(?:class\s+)?(?:standing|status)"
                 r"(?:\s+in\s+(?:(?!\s+or\s+(?:the\s+)?(?:consent|permission)|\s+and\s+(?:the\s+)?(?:consent|permission))[^;.,])*)?)" % LIST_JOIN),
    # "restricted to major(s) Anthropology, Art History, History/Law and Society".
    ("restriction", r"(?i:\b(?:restricted|limited)\s+to\s+(?:major|minor|college|program|level)(?:\(s\)|s)?\b[^;.]*)"),
    ("restriction", r"(?i:\b(?:admission|admitted)\s+(?:in)?to\s+[^;.]*)"),
    ("restriction", r"(?i:\bmembership\s+in\s+[^;.]*)"),
    ("restriction", r"(?i:\bwith\s+an?\s+emphasis\s+in\s+[^;.]*)"),
    # "lower-division English course (other than composition)": a kind of course.
    ("other", r"(?i:\b(?:an?\s+|one\s+|any\s+)?(?:lower|upper)[\s-]+division\s+[A-Z][\w ]*?courses?\b(?:\s*\([^)]*\))?)"),
    # "a score on the Math Advisory Exam sufficient for placement into MATH 005A or MATH 022 or higher".
    ("exam", r"(?i:\b(?:a\s+)?score\s+on\s+the\s+[\w ]*?(?:exam(?:ination)?|test)\b(?:\s+sufficient\s+for\s+placement(?:\s+into\s+[^;.]*)?)?)"),
    # "senior standing with major concentration in statistics": the major is a restriction.
    ("restriction", r"(?i:\b(?:with\s+)?(?:a\s+)?major\s+concentration\s+in\s+[\w ]*?(?=\s+and\s+|\s*[;.,]|$))"),
    ("restriction", r"(?i:\b(?:enrollment\s+(?:is\s+)?)?(?:restricted|limited)\s+to\s+freshm[ae]n\s+or\s+[^;.]*)"),
    ("consent", r"(?i:\bpermission\s+established\s+by\s+[^;.]*)"),
    ("consent", r"(?i:\b(?:by\s+)?(?:the\s+)?(?:permission|consent|approval)\s+of\s+(?:the\s+)?[\w ,/-]*?(?:instructor|department|chair|director|faculty|advisor|committee|program|dean|coordinator)s?\b"
                r"(?:\s+(?:and|or)\s+(?:the\s+)?[\w /-]*?(?:instructor|department|chair|director|faculty|advisor|committee|program|dean|coordinator)s?\b)?"
                r"(?:\s+of\s+(?:the\s+)?(?-i:[A-Z][\w,&/ -]*?(?=\s*[;.]|\s*$|\s+or\s+|\s+and\s+[a-z])))?)"),
    ("exam", r"(?i:\bplacement\s+by\s+exam\b)"),
    ("exam", r"(?i:\b(?:a\s+)?(?:passing|satisfactory|minimum|qualifying)\s+(?:score|grade)\s+[^;.]*?(?:exam(?:ination)?|test)\b)"),
    ("exam", r"(?i:\b(?:satisfaction\s+of\s+|completion\s+of\s+)?(?:the\s+)?(?:UC\s+)?Entry\s+Level\s+Writing\s+Requirement\b)"),
    ("other", r"(?i:\b\d+\s+(?:additional\s+)?(?:upper|lower)[\s-]+division\s+units\b[^;.,]*)"),
    ("other", r"(?i:\b(?:(?:at\s+least\s+)?(?:an?|one|two|three|four|five)|any)\s+(?:other\s+|additional\s+|previous\s+)?(?:lower|upper)[\s-]+division\s+[\w ]*?courses?\s+in\s+[\w ]+)"),
    ("other", r"(?i:\b(?:or\s+)?(?:the\s+)?equivalents?\b)"),
]
# Santa Cruz's ways of writing conditions (much is shared), after Riverside's.
YEARS = (r"(?:(?:freshm[ae]n|first-year|frosh|sophomores?|juniors?|seniors?|graduate|upper-division)(?:\s+students)?"
         r"(?:\s+in\s+[a-z][\w ]*?)?)")
EXTRA_RULES = RIVERSIDE_RULES + [
    # "satisfaction of the Entry Level Writing and Composition requirements": one exam condition.
    ("exam", r"(?i:\b(?:(?:satisfaction\s+of|satisfying|completion\s+of|having\s+satisfied|satisfied)\s+(?:the\s+)?)?"
             r"(?:Entry[\s-]+Level(?:\s+Writing)?|ELWR)(?:\s+Requirement)?"
             r"(?:(?:\s*,\s*|\s+and\s+)(?:the\s+)?(?:GE\s+)?(?:Composition|C1(?:\s*,\s*C2)?|C2))?(?:\s+\(C\))?"
             r"(?:\s+r?equirements?\b|\s+is\s+required\b)?)"),
    ("exam", r"(?i:\b(?:course\s+selection\s+via\s+)?Directed\s+Self[\s-]+Placement(?:\s+score\s+of\s+\d+)?)"),
    ("exam", r"(?i:\bAWPE\b[^;.]*)"),
    ("exam", r"(?i:\b(?:an?\s+|the\s+)?test[\s-]?out\s+exam\b)"),
    ("exam", r"(?i:\b(?:a\s+)?(?:minimum\s+)?score\s+(?:of\s+(?:at\s+least\s+)?\d+\s+)?on\s+the\s+[^;.,]*?(?:exam(?:ination)?|test)\b(?:\s*\([A-Z]+\))?(?:\s+of\s+at\s+least\s+\d+)?)"),
    ("exam", r"(?i:\b(?:satisfaction\s+of|satisfying|completion\s+of|having\s+satisfied|satisfied)\s+(?:the\s+)?"
             r"(?:Composition|C1|C2|C\b)[^;.]*?requirements?\b)"),
    ("exam", r"(?i:\b(?:a\s+)?(?:math(?:ematics)?\s+placement|MP)(?:\s+(?:exam(?:ination)?|test))?(?:\s*\(MPE?\))?"
             r"(?:\s+(?:score|exam(?:ination)?|test)\b[^;.,]*)?)"),
    ("exam", r"(?i:\b(?:by\s+)?placement\s+(?:by\s+)?(?:assessment|exam(?:ination)?|test)\b)"),
    ("exam", r"(?i:\b(?:an?\s+)?AP\s+[\w ]*?exam(?:ination)?\s+score\s+of\s+(?:at\s+least\s+)?\d+)"),
    ("other", r"(?i:\b(?:two|three|four|five)\s+courses\s+from\s+the\s+list\b)"),
    ("exam", r"(?i:\b(?:a\s+)?(?:score|grade)\s+of\s+\d\s+or\s+(?:higher|better)\s+on\s+the\s+[^;.,]*?exam(?:ination)?)"),
    # "Enrollment is restricted to juniors and seniors": class standing.
    ("standing", r"(?i:\b(?:enrollment\s+(?:is\s+)?)?(?:restricted|limited|open)\s+(?:only\s+)?to\s+%s(?:(?:\s*,\s*(?:and\s+|or\s+)?|\s+and\s+|\s+or\s+)%s)*(?=\s*[.;]|\s*$|\s+or\s+(?:by\s+)?(?:the\s+)?(?:permission|consent)))" % (YEARS, YEARS)),
    # "Enrollment is restricted to senior psychology majors": a group of students.
    ("restriction", r"(?i:\b(?:enrollment\s+(?:is\s+)?)?(?:restricted|limited)\s+to\s+(?:(?!\s+or\s+(?:by\s+)?(?:the\s+)?(?:permission|consent|instructor))[^.;])*)"),
    ("restriction", r"(?i:\bopen\s+only\s+to\b[^.;]*)"),
    ("consent", r"(?i:\b(?:students\s+)?submit\s+(?:a\s+)?petition\s+to\s+(?:the\s+)?(?:course-)?sponsoring\s+agency)"),
    ("consent", r"(?i:\b(?:by\s+)?(?:permission|consent|approval)\s+of\s+(?:the\s+)?(?:course\s+)?(?:instructor|department|program|faculty(?:\s+sponsor)?|sponsoring\s+agency|director)s?"
                r"(?:\s+(?:and|or)\s+(?:the\s+)?(?:instructor|department|program|director))?)"),
    ("consent", r"(?i:\binstructor\s+(?:approval|permission|consent)\b)"),
    ("consent", r"(?i:\bstudents\s+(?:who|with)\b[^;.]*?\b(?:contact|email|ask)\s+(?:the\s+)?instructor\s+for\s+(?:permission|approval)\b)"),
    ("other", r"(?i:\b(?:by\s+)?(?:an?\s+)?(?:audition|interview|portfolio\s+review|application)(?:\s+only)?\b)"),
    ("exam", r"(?i:\b(?:a\s+)?qualifying\s+exam(?:ination)?\b)"),
    ("consent", r"(?i:\b(?:by\s+)?permission\b(?!\s+(?:of|from)\b))"),
    ("other", r"(?i:\b(?:or\s+)?(?:the\s+)?equivalent(?:\s+(?:language\s+)?(?:proficiency|reading\s+ability|experience|course(?:work)?))?\b)"),
    # "two upper-division history courses", "a previous course in ocean sciences": a kind of course.
    ("other", r"(?i:\b(?:(?:at\s+least\s+)?(?:an?|one|two|three|four|five)|any)\s+(?:other\s+|additional\s+|previous\s+)?(?:lower|upper)[\s-]+division\s+[\w ]*?courses?\b)"),
    ("other", r"(?i:\b(?:an?|one)\s+(?:previous\s+|prior\s+)?course\s+in\s+[\w ]+)"),
    ("other", r"(?i:\b(?:one|two|three|four)\s+(?:years?|quarters?)\s+of\s+[^;.,]*)"),
    ("standing", r"(?i:\b(?:upper|lower)[\s-]+division\s+standing\b)"),
]

NOT_SUBJECTS = {"AP", "IB", "GE", "UC", "UCR", "SAT", "ACT", "WPP", "GPA", "AND", "OR", "MP", "DC", "ELWR", "PR", "PE", "SR", "TA", "CR"}

C = r"[A-Z]{2,5} \d{1,3}[A-Z]{0,3}"


def subject_codes(courses):
    """Santa Cruz's subject codes: those of its courses, plus any written in
    capitals right before a number in a prerequisite (an older subject a
    prerequisite can still name, such as CMPS or CMPE)."""
    codes = {c["subject"] for c in courses}
    for course in courses:
        for word in re.findall(r"\b([A-Z]{2,5}) \d{1,3}[A-Z]{0,3}\b", course["prereq_text"]):
            if word not in NOT_SUBJECTS:
                codes.add(word)
    return codes


SUBJECTS = set()


def make_parser(courses):
    SUBJECTS.update(subject_codes(courses))
    return Parser(subject_codes(courses), SUBJECT_NAMES, EXTRA_RULES, brackets=True)


COURSE = re.compile(r"^([A-Z]{2,5}) (\d{1,3}[A-Z]{0,3})((?:\s*\[(?:grade:[A-D][+-]?|conc)\])*)$")
CODE = re.compile(r"\b" + C + r"\b")
# A run of course codes joined by commas, "or" and "and": "CSE 100 or CSE 100L".
CODE_RUN = C + r"(?:(?:\s*,\s*(?:or\s+|and\s+)?|\s+or\s+|\s+and\s+)" + C + r")*"
GRADE = r"[A-D][+-]?"


def mark_each(run, mark):
    """Every course code in `run` with `mark` after it; a run of several
    codes in brackets, so it stays one requirement."""
    marked = re.sub(r"\b(" + C + r")\b", lambda m: m.group(1) + " " + mark, run)
    return "(" + marked + ")" if len(CODE.findall(run)) > 1 else marked


def is_plain_list(before):
    """Is the part before ", or permission ..." a list of single choices
    ("CHIN 1, placement by assessment")? Then the permission is one more
    choice in it, not another way to meet everything before it."""
    part = re.split(r";", before)[-1]
    return "," in part and not re.search(r"(?i)\band\b|\bor\b", part)


def riverside_words(text):
    """Riverside's ways of writing grades, concurrency and placement, in the
    words the Santa Cruz rules below read."""
    text = re.sub(r"[\u201c\u201d\"]", "", text)                      # "C-" in quotes
    text = text.replace("\u2019", "'")
    # Slips in the catalog's text: "C-”or better", "with a g grade of", "a grade of S C- or better",
    # a stray letter from the page ("or m CHEM 02LC"), "requires concurrent enrollment in".
    text = re.sub(r"\b([A-D][+-]?)or\s+(better|higher)\b", r"\1 or \2", text)
    text = re.sub(r"(?i)\bwith\s+a\s+g\s+grade\b", "with a grade", text)
    text = re.sub(r"\bgrade\s+of\s+S\s+(?=[A-D][+-]?\s+or\s+better)", "grade of ", text)
    text = re.sub(r"\b(or|and)\s+[A-Za-z]\s+(?=[A-Z]{2,5} \d)", r"\1 ", text)
    text = re.sub(r"(?i)\brequires\s+(?=concurrent\s+enrollment\b)", "", text)
    # "WRIT 001 with a grade of S or better": a pass; the course is enough.
    text = re.sub(r"(?i)\s*,?\s*with\s+a\s+grade\s+of\s+S\s+or\s+better\b", "", text)
    # "PSYC 001, PSYC 002, PSYC 011 all with grades of C- or better",
    # "CS 100, CS 111, and CS 170 with grades of C- or better": each course needs the grade.
    text = re.sub(r"(" + CODE_RUN + r")\s*,?\s*(?:all\s+|each\s+)?with\s+(?:minimum\s+)?grades\s+of\s+(" + GRADE + r")\s+or\s+(?:better|higher)\b",
                  lambda m: re.sub(r"\b(" + C + r")\b", lambda c: c.group(1) + " with a grade of " + m.group(2) + " or better", m.group(1)), text)
    # "a grade of C- or better in (one of) the following courses or consent of instructor: A, B, C".
    def following(m):
        grade, one, consent, run = m.group(1), m.group(2), m.group(3), m.group(4)
        codes = re.findall(C, run)
        joined = (" or " if one else " and ").join(c + " with a grade of " + grade + " or better" for c in codes)
        return "(" + joined + ")" + ("; or consent of instructor" if consent else "")
    text = re.sub(r"(?i:\ba\s+(?:minimum\s+)?grade\s+of\s+)(" + GRADE + r")(?i:\s+or\s+(?:better|higher)\s+in\s+)(?i:(one\s+of\s+)?the\s+following(?:\s+courses?)?)"
                  r"(?i:(\s+or\s+(?:the\s+)?consent\s+of\s+(?:the\s+)?instructor))?\s*:\s*(" + CODE_RUN + ")", following, text)
    # "BIOL 010/GEO 003 with a grade of C- or better": the twins, either one.
    text = re.sub(r"\b(" + C + r")\s*/\s*(" + C + r")\b", r"\1 or \2", text)
    # "one of the following (courses) (with a grade of C- or better): A or B with B- or better, C with a C- or better":
    # a choice among the list's items, each with its own grade or the shared one.
    def one_of(m):
        grade, items = m.group(1), m.group(2)
        pieces = [p for p in re.split(r"\s*,\s*(?:or\s+)?|\s+or\s+(?=[A-Z]{2,5} \d)", items) if p.strip()]
        # ("..., PHYS 041B with a C- or better, or consent of instructor": the last choice is consent.)
        consent = len(pieces) > 1 and re.fullmatch(r"(?i)(?:the\s+)?consent\s+of\s+(?:the\s+)?instructor\.?", pieces[-1].strip())
        if consent:
            pieces = pieces[:-1]
        if not all(re.match(C + r"\b", p.strip()) for p in pieces):
            return m.group(0)
        if grade:
            pieces = [p if re.search(r"(?i)\bbetter\b", p) else p + " with a grade of " + grade + " or better" for p in pieces]
        return "(" + " or ".join(pieces) + ")" + ("; or consent of instructor" if consent else "")
    text = re.sub(r"(?i:\bone\s+of\s+the\s+following(?:\s+courses)?)(?i:\s+with\s+a\s+grade\s+of\s+(" + GRADE + r")\s+or\s+better)?\s*[:;]\s*([^;]+)",
                  one_of, text)
    text = re.sub(r"\b(" + C + r")\s+with\s+(" + GRADE + r")\s+or\s+better\b", r"\1 with a grade of \2 or better", text)
    # "BCH 110A or BCH 110HA with a grade of C- or better": the grade is for either course.
    shared = re.compile(r"\b(" + C + r")\s+or\s+(" + C + r")(\s*,?\s*with\s+(?:a\s+)?(?:(?:minimum\s+)?grade\s+of\s+)?" + GRADE + r"\s+or\s+(?:better|higher)\b)")
    while True:
        new = shared.sub(r"\1\3 or \2\3", text)
        if new == text:
            break
        text = new
    # "MATH 110 with a grade of C- or better, may be taken concurrently": the course note, not a new item.
    text = re.sub(r"(?i)\s*,\s*(?=(?:may|can|must)\s+be\s+taken\s+concurrently\b)", " ", text)
    # "CHEM 008C, CHEM 08LC or CHEM 08HC, CHEM 08HLC": a lecture with its lab, or another
    # lecture with its lab (not "(008C) and (08LC or 08HC) and (08HLC)").
    marks = r"(?:\s+with\s+a\s+grade\s+of\s+" + GRADE + r"\s+or\s+better)?(?:\s+\(?(?:may|can)\s+be\s+taken\s+concurrently\)?)?"
    lab = r"[A-Z]{2,5} \d{1,3}[A-Z]{0,2}L[A-Z]{0,2}"
    pair = r"(" + C + marks + r")\s*,\s*(?:and\s+)?(" + lab + marks + r")"
    chain = re.compile(r"\b" + pair + r"(?:\s+or\s+" + pair + r")+\b")

    def pairs(m):
        found = re.findall(pair, m.group(0))
        return "(" + " or ".join("(%s and %s)" % (a, b) for a, b in found) + ")"
    text = chain.sub(pairs, text)
    # "CHEM 01LB or CHEM 1HLB or CHEM 002B, CHEM 02LB": after a run of labs,
    # a lecture with its own lab is one more choice (not "(... or 002B) and 02LB").
    def lab_of(lecture, lab_code):
        subject, number = lecture.split(" ")
        lab_subject, lab_number = lab_code.split(" ")
        found = re.match(r"^0*(\d+)([A-Z]*)$", number)
        return bool(found) and subject == lab_subject and \
            re.sub(r"^0+", "", lab_number) == found.group(1) + "L" + found.group(2)

    def last_pair(m):
        if not lab_of(re.match(C, m.group(2)).group(0), re.match(C, m.group(3)).group(0)):
            return m.group(0)
        return "%s or (%s and %s)" % (m.group(1), m.group(2), m.group(3))
    text = re.sub(r"\b(" + lab + marks + r")\s+or\s+" + pair, last_pair, text)
    # "SPN 101A, SPN 101B or SPN 109A, SPN 109B": one two-quarter sequence or another.
    two = r"(" + C + marks + r")\s*,\s*(" + C + marks + r")"

    def sequences(m):
        found = re.findall(two, m.group(0))
        for a, b in found:
            first, second = re.match(C, a).group(0), re.match(C, b).group(0)
            if first[:-1] != second[:-1] or not first[-1].isalpha() or ord(second[-1]) != ord(first[-1]) + 1:
                return m.group(0)
        return "(" + " or ".join("(%s and %s)" % (a, b) for a, b in found) + ")"
    text = re.sub(r"\b" + two + r"(?:\s+or\s+" + two + r")+\b", sequences, text)
    text = re.sub(r"(?i)\bsufficient\s+for\s+placement\s+into\s+" + CODE_RUN + r"(?:\s+or\s+higher)?", "sufficient for placement", text)
    # "placement into WRIT 003 by the University Writing Program's Writing Placement Process (WPP)".
    text = re.sub(r"(?i)\bplacement\s+into\s+" + CODE_RUN + r"\s+(?:by|through|via|on)\s+[^;.]*", "placement by exam", text)
    text = re.sub(r"(?i)\s*,?\s*as\s+determined\s+by\s+(?:the\s+)?[\w ]*?(?:department|program|faculty|instructor)\b", "", text)
    # "2 of the following: BUS 106, ECON 134, BUS 132": any two of them.
    def two_of(m):
        codes = re.findall(C, m.group(1))
        pairs = ["(%s and %s)" % (a, b) for i, a in enumerate(codes) for b in codes[i + 1:]]
        return "(" + " or ".join(pairs) + ")"
    text = re.sub(r"(?i:\b(?:2|two)\s+(?:courses\s+)?(?:of|from)\s+the\s+following(?:\s+courses)?\s*:\s*)(" + CODE_RUN + ")",
                  lambda m: two_of(m) if 3 <= len(re.findall(C, m.group(1))) <= 5 else m.group(0), text)
    # "the consent of instructor" -> "consent of instructor"; "Or the consent" after ";".
    text = re.sub(r"(?i);\s*Or\b", "; or", text)
    return text


def tidy(text, code=None):
    """Riverside's (and Santa Cruz's) course notes as markers that can't be mistaken for "or":
    "MATH 19A with a grade of C or better" -> "MATH 19A [grade:C]",
    "previous or concurrent enrollment in CSE 100" -> "CSE 100 [conc]"."""
    text = text.replace("{", "(").replace("}", ")")
    text = re.sub(r"\b(\w+)\s+\1\b", r"\1", text)                    # "via via".replace("\u2013", "-").replace("\u2014", "-")
    # "PHYS 5A and 5C", "MATH 21 or 24", "PHYS 5A, 5B, and 5C": a bare number takes the subject before it.
    bare = re.compile(r"\b([A-Z]{2,5}) (\d{1,3}[A-Z]{0,3})((?:\s*,\s*|\s+)(?:and\s+|or\s+)?)(\d{1,3}[A-Z]{0,3})\b(?!\s*(?:credits?|units?|courses?|years?|or\s+(?:higher|better)))")
    while True:
        new = bare.sub(r"\1 \2\3\1 \4", text)
        if new == text:
            break
        text = new
    # "restricted to declared Biology B.S.; Neuroscience B.S. majors": one list, not separate requirements.
    text = re.sub(r"\b([BM])\.\s?([SA])\.", r"\1\2", text)          # "B.S." -> "BS": not a sentence end
    # (Riverside ends a restriction at ";": "restricted to major(s) Black Study; or consent of instructor".
    # Brackets in a list of majors aren't groups.)
    text = re.sub(r"(?i)\b(?:restricted|limited)\s+to\s+major\(s\)", "restricted to majors", text)
    text = re.sub(r"(?i)\b(?:restricted|limited)\s+to\b[^.;]*", lambda m: re.sub(r"[()]", "", m.group(0)), text)
    text = riverside_words(text)
    # "score of 200 or higher": not a second choice.
    # "MATH 3 or higher": the course itself.
    text = re.sub(r"(\b" + C + r")\s+or\s+higher\b(?![\s-]+level)", r"\1", text)
    text = re.sub(r"(?i)\b(of|score)\s+(\d+)\s+or\s+(?:higher|better|above)\b", r"\1 at least \2", text)
    # (The catalog sometimes repeats the whole line: "... Prerequisite(s): PSYC 100; ...".)
    text = re.split(r"\s*Prerequisite\(s\):", text)[0]
    text = re.sub(r"(?i)\b(?:the\s+)?successful\s+completion\s+of\s+(?=[A-Z]{2,5} \d)", "", text)
    text = re.sub(r"\bUCSC's\s+", "", text)
    text = re.sub(r"(?i)\s*\(for\s+[^()]*?majors\)", "", text)
    text = re.sub(r"\b(" + C + r")\s+test[\s-]?out(?:\s+exam)?\b", "a test-out exam", text, flags=re.I)
    text = re.sub(r"(?i)\bplacement\s+into\s+" + CODE_RUN + r"\s+(?:via|by)\s+(?:assessment|exam\w*)", "placement by assessment", text)
    text = re.sub(r"\b(\w+)\s+\1\b", r"\1", text)                    # "via via"
    text = re.sub(r"(?i)\s*\((?:strongly\s+|highly\s+)?(?:preferred|recommended|suggested)\)", "", text)
    text = re.sub(r"(?i)\bat\s+least\s+one\s+(?:quarter|course)\s+of\s+(?=[A-Z]{2,5} \d)", "", text)
    # "MATH 3 or higher level Mathematics course ( MATH 4, MATH 11A)": the course, or one of those.
    text = re.sub(r"(\b" + C + r")\s+or\s+higher[\s-]+level\s+[\w ]*?course\s*\(\s*([^()]*?)\s*\)", r"\1, or \2", text)
    # "two additional courses in the FILM 150 series or FILM 170 series": a count we can't draw.
    text = re.sub(r"(?i)\b(two|three|four|five)\s+(?:additional\s+)?courses\s+(?:in|from)\s+the\s+[^.;]*series\b",
                  lambda m: m.group(1) + " courses from the list", text)
    # "plus one of the following series: A and B; or C and D": one choice.
    text = re.sub(r"(?i)(?:,\s*|\s+)?(?:plus\s+|and\s+)?one\s+of\s+the\s+following(?:\s+series|\s+sequences|\s+options)?\s*:\s*([^.]+)",
                  lambda m: " (" + re.sub(r"\s*;\s*or\s+|\s*;\s*", " or ", m.group(1)) + ")", text)
    # "STAT 7 /L": the course and its lab.
    text = re.sub(r"\b(" + C + r")\s*/\s*L\b", r"(\1 and \1L)", text)
    # "AM 11A /ECON 11A": one or the other.
    text = re.sub(r"\b(" + C + r")\s*/\s*(" + C + r")\b", r"\1 or \2", text)
    # "Art 80T": a subject written in small letters.
    text = re.sub(r"\b([A-Z][a-z]{1,4}) (\d{1,3}[A-Z]{0,3})\b",
                  lambda m: (m.group(1).upper() if m.group(1).upper() in SUBJECTS else m.group(1)) + " " + m.group(2), text)
    # "concurrent enrollment in 100L": a bare number is the course's own subject.
    if code:
        own = code.split(" ")[0]
        text = re.sub(r"(?i)(\bconcurrent\s+enrollment\s+in\s+)(\d{1,3}[A-Z]{0,3})\b", lambda m: m.group(1) + own + " " + m.group(2), text)
    # "one from: A, B, or C": a choice; "three courses from: A, B, ...": a count we can't draw.
    text = re.sub(r"(?i:\b(?:one|1)\s+(?:course\s+)?(?:from|of)(?:\s+the\s+following(?:\s+courses)?)?\s*:?\s*)(" + CODE_RUN + ")",
                  lambda m: "(" + re.sub(r"\s*,\s*(?:or\s+)?|\s+or\s+", " or ", m.group(1)) + ")", text)
    text = re.sub(r"(?i:\b(?:plus\s+)?(two|three|four|five)\s+(?:(?:[\w/-]+\s+){0,4}?(?:courses|studios|classes)\s+)?(?:from|of)(?:\s+the\s+following(?:\s+courses)?)?\s*:?\s*)" + CODE_RUN,
                  lambda m: m.group(1) + " courses from the list", text)
    text = re.sub(r"(?i),?\s+plus\s+", ", and ", text)
    # "either A or B": brackets, so "and" doesn't split it.
    text = re.sub(r"(?i:\beither\s+)(" + CODE_RUN + ")", r"(\1)", text)
    # Concurrency, before grades (a run of codes is easier to find without them).
    conc_lead = (r"(?i:\b(?:(?:the\s+)?(?:previous|prior)\s+or\s+(?:concurrent|current)|concurrent\s+or\s+(?:previous|prior)|"
                 r"completion\s+of\s+or\s+(?:concurrent\s+)?)\s*enrollment\s+in\s+)")
    text = re.sub(conc_lead + "(" + CODE_RUN + ")", lambda m: mark_each(m.group(1), "[conc]"), text)
    text = re.sub(r"(?i:\bconcurrent\s+enrollment\s+in\s+)(" + CODE_RUN + r")(?i:\s+is\s+(?:also\s+)?required|\s+required)?",
                  lambda m: mark_each(m.group(1), "[conc]"), text)
    text = re.sub(r"(?i:\b(?:must\s+be\s+)?taken\s+concurrently\s+with\s+)(" + CODE_RUN + ")",
                  lambda m: mark_each(m.group(1), "[conc]"), text)
    text = re.sub(r"\s*\(\s*(?:may|can|must)\s+be\s+taken\s+concurrently\s*\)", " [conc]", text, flags=re.I)
    text = re.sub(r"\s+(?:may|can)\s+be\s+taken\s+concurrently\b", " [conc]", text, flags=re.I)
    # Grades: "MATH 19A with a grade of C or better", "a grade of C or better in MATH 19A", "MATH 19A (C or better)".
    text = re.sub(r"(?i:\b(?:a\s+)?(?:minimum\s+)?grade\s+of\s+)(" + GRADE + r")(?i:\s+or\s+(?:better|higher|above))?(?i:\s+in\s+)(" + CODE_RUN + ")",
                  lambda m: mark_each(m.group(2), "[grade:%s]" % m.group(1)), text)
    # (A ")" goes with the mark only when the mark opened one: "MATH 19A (C or better)";
    # not the ")" of a group: "(CHEM 008C with a grade of C- or better and CHEM 08LC with ...)".)
    text = re.sub(r"(\b" + C + r"(?:\s*\[conc\])?)\s*,?\s*(\(\s*)?(?:with\s+)?(?:a\s+)?(?:(?:minimum\s+)?grade\s+of\s+)?(" + GRADE + r")\s+or\s+(?:better|higher)\b(?(2)\s*\))",
                  r"\1 [grade:\3]", text)
    text = re.sub(r"(\[conc\])\s*(\[grade:" + GRADE + r"\])", r"\2 \1", text)
    # "or equivalent of AM 10": the equivalent is a condition, not the course again.
    text = re.sub(r"\b(?:the\s+)?equivalent\s+of\s+" + CODE_RUN, "the equivalent", text)
    # ", or permission of instructor": another way to meet everything before it.
    text = re.sub(r"(?i),\s*or\s+(?=(?:by\s+)?(?:the\s+)?(?:permission|consent|approval)\s+of\b|instructor\s+(?:approval|permission)\b)",
                  lambda m: m.group(0) if is_plain_list(text[:m.start()]) else "; or ", text)
    text = re.sub(r"(?i);\s*others\s+(?:may\s+enroll\s+)?(?:by|with)\s+(?=permission|consent)", "; or by ", text)
    text = re.sub(r"(?i);\s*(?=students\s+(?:who|with)\b[^;.]*?\b(?:contact|email|ask)\s+(?:the\s+)?instructor)", "; or ", text)
    text = re.sub(r"\](?=[A-Za-z(])", "] ", text)                  # "[grade:C-]or CS 010B": keep the space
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
        # ";" joins requirements. "; or X" makes X another way to meet everything
        # before it, when X is the last part or isn't a course ("; or permission of
        # instructor"); a course choice in the middle ("PHYS 5A and PHYS 5L; or
        # PHYS 6A and PHYS 6L; and AM 10") is another way to meet the part before it.
        needed = []
        parts = [p for p in split_outside(text, r"\s*;\s*") if p]
        for position, part in enumerate(parts):
            alternative = re.match(r"(?i)^or\s+", part)
            node = self.read_part(part[alternative.end():] if alternative else part)
            if not alternative or not needed:
                needed.append(node)
            elif position < len(parts) - 1 and CODE.search(part):
                needed[-1] = combine("or", [needed[-1], node])
            else:
                needed = [combine("or", [combine("and", needed), node])]
        return combine("and", needed)

    def read_part(self, text):
        text = without_outer_brackets(text)
        if not text:
            return None
        if split_outside(text, r"\s*;\s*")[1:]:
            return self.read(text)
        # "BIOE 20C or BIOE 21C, and CHEM 3C, or CHEM 4B": ", and" joins groups,
        # each of which can be a choice written with ", or".
        options = split_outside(text, r"\s*,\s*or\s+")
        if len(options) > 1 and CODE.search(text) and all(re.search(r"\sand\s|,", o) for o in options):
            return combine("or", [self.read_part(o) for o in options])
        groups = split_outside(text, r"\s*,\s*and\s+")
        if len(groups) > 1 and all(CODE.search(g) for g in groups):  # (each group has a course)
            return combine("and", [self.read_part(g) for g in groups])
        # Words with no course in them ("upper division standing in Theatre
        # Dance, Art Studio or Design") are one condition: don't split them.
        if not CODE.search(text):
            if self.is_one_condition(text):
                return self.read_leaf(text)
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
            if (all(self.is_course_like(p) or self.is_one_condition(p) or re.match(r"(?i)(?:the\s+)?equivalent\b", p) for p in pieces)
                    and any(self.is_course_like(p) for p in pieces)):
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


ADVICE = r"\b(?:is\s+|are\s+)?(?:strongly\s+|highly\s+)?(?:recommended|preferred|suggested|encouraged|helpful|useful|preferable|preference|priority|a\s+plus|a\s+bonus|familiarity|familiar\s+with|expected\s+to\s+have)\b"


def without_recommendations(text):
    """Parts (or the end of one, after a comma) that are only a
    recommendation aren't requirements."""
    kept = []
    # (A sentence is a part too: "Consent of instructor. Sophomore standing preferred".)
    parts = [sentence for part in split_outside(text, r"\s*;\s*")
             for sentence in split_outside(part, r"\.\s+(?=[A-Z])")]
    for part in parts:
        if CREDIT.match(part) or NOT_A_RULE.match(part):
            continue            # (about credit, or a pointer: "See the UCSC Exam Equivalency Chart ...")
        if EXCEPTION.match(part):
            continue            # (opens a restriction that isn't there: "other students email instructor for permission")
        if DESCRIPTION.match(part) or re.match(r"(?i)may\s+be\s+taken\s+in\s+sequence\s+with\b", part):
            continue            # (the course description, or a note on order: "may be taken in sequence with RLST 153")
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


# A sentence about credit, not about who may enroll: "Students may not receive credit for MATH 3 after ...".
CREDIT = re.compile(r"(?i)^(?:students\s+(?:may\s+not|cannot|can\s+not|are\s+not\s+allowed|who\s+have\b(?![^.;]*\b(?:may|can)\s+(?:contact|email|ask)))|"
                    r"(?:no\s+)?credit\s+(?:is\s+)?(?:not\s+)?(?:given|granted|allowed)|not\s+open\s+to\s+students\s+who\s+have|"
                    r"may\s+not\s+be\s+(?:taken|repeated)|(?:this\s+)?course\s+(?:may|can)not\s+be)")
# The course description, run on after a ";": "...; Examines politics in African countries".
DESCRIPTION = re.compile(r"^(?:Examines|Explores|Introduces|Covers|Surveys|Studies|Focuses|Provides|Analyzes|Investigates|Considers|Emphasizes|Topics\s+include)\b")
# Words that point somewhere instead of stating a requirement.
NOT_A_RULE = re.compile(r"(?i)^(?:see\s|interested\s+students|inquire\s|please\s|for\s+more\s+information|more\s+information|questions\s|students\s+who\s+are\s+not\b|"
                        r"(?:the\s+)?prerequisites?(?:\s+courses?)?\s+(?:may\s+be\s+|are\s+|is\s+)?waived)")
# A sentence that opens a restriction to others: "Other majors may enroll by permission of the instructor."
EXCEPTION = re.compile(r"(?i)^(?:(?:all\s+)?other|non-[\w-]+|others)\b[^.]*\b(?:permission|consent|approval)\b|"
                       r"^[\w\s,&-]*?\b(?:majors|minors|students|juniors|seniors|sophomores)\s+(?:may|can)\s+(?:enroll|request|contact|email|ask)\b[^.]*\b(?:permission|consent|approval)\b")
EXCEPTIONS_SENTENCE = re.compile(r"(?i)^exceptions?\s+(?:require|by|with|may\s+be\s+granted)\b[^.]*\b(?:permission|consent|approval)\b")
CONSENT = {"type": "condition", "kind": "consent", "text": "permission of instructor"}


def with_restrictions_opened(node):
    """The tree with each restriction R turned into "R or permission"; also
    whether there was one."""
    if node is None:
        return None, False
    if node["type"] == "condition" and node["kind"] == "restriction":
        return {"type": "or", "items": [node, CONSENT]}, True
    if node["type"] in ("and", "or"):
        found = False
        items = []
        for item in node["items"]:
            new, here = with_restrictions_opened(item)
            items.append(new)
            found = found or here
        return dict(node, items=items), found
    return node, False


def parse(parser, prereq_text, code=None):
    """The answer for one course: {"requires", "unparsed", "ambiguous"}.
    Each sentence is read on its own, and the sentences are all needed."""
    text = tidy(prereq_text or "", code)
    reader = Reader(parser)
    requires = None
    for sentence in split_outside(text, r"\.\s+(?=[A-Z(])"):
        sentence = sentence.strip(" .")
        if not sentence or CREDIT.match(sentence):
            continue
        if EXCEPTION.match(sentence):
            requires, _ = with_restrictions_opened(requires)
            continue
        if EXCEPTIONS_SENTENCE.match(sentence):
            requires = combine("or", [requires, CONSENT]) if requires else None
            continue
        sentence = without_recommendations(sentence)
        if sentence:
            requires = combine("and", [requires, reader.read(sentence)])
    requires = without_course(requires, code)
    return {"requires": requires, "unparsed": reader.unparsed, "ambiguous": reader.ambiguous}


def with_topics_courses(node, topics):
    """A segment of a topics course ("PHIL 030E", run under "PHIL 030 (E-Z)")
    written as the topics course: the catalog lists only that one."""
    if node is None:
        return None
    if node["type"] == "course":
        if node["code"][:-1] in topics and node["code"] not in topics:
            return dict(node, code=node["code"][:-1])
        return node
    if node["type"] in ("and", "or"):
        return combine(node["type"], [with_topics_courses(i, topics) for i in node["items"]])
    return node


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(INPUT, encoding="utf-8") as f:
        courses = json.load(f)["courses"]
    parser = make_parser(courses)
    topics = {c["code"] for c in courses if c.get("topics")}
    overrides, stale = read_overrides(OVERRIDES), []
    results = []
    for course in courses:
        parsed = parse(parser, course["prereq_text"], course["code"])
        requires = parsed["requires"]
        for twin in course.get("cross_listed") or []:
            requires = without_course(requires, twin)
        requires = without_course(with_topics_courses(requires, topics), course["code"])
        results.append({
            "code": course["code"],
            "prereq_text": course["prereq_text"],
            "requires": requires,
            "source": "parser",
            "ambiguous": parsed["ambiguous"],
            "unparsed": parsed["unparsed"],
        })
        if apply_override(results[-1], overrides) == "stale":
            stale.append(course["code"])
    if stale:
        print("STALE overrides (catalog text changed, re-check): " + ", ".join(stale))
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"courses": results}, f, indent=1, ensure_ascii=False)
    print("Wrote %s: %d courses, %d with requisites, %d with leftover words, %d ambiguous" % (
        OUTPUT, len(results), sum(1 for r in results if r["requires"]),
        sum(1 for r in results if r["unparsed"]), sum(1 for r in results if r["ambiguous"])))


if __name__ == "__main__":
    main()
