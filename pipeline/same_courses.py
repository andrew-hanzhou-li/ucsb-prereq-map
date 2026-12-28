"""
same_courses.py: the other codes of a course, for the site's `same_as`.

Departments list a course together: Berkeley's COMPSCI C100, DATA C100 and
STAT C100 are one course. The site counts it once, and under any of its codes.

The catalogs say it in three ways:
  - `cross_listed` in raw_courses.json names the other codes (most campuses).
  - In words: "Same course as History 168B", "(Same as Statistics M148.)",
    "ANTH 113 and CH ST 109 are the same course", "(Cross-listed with SIO 164.)".
    The department's name isn't its code, so the other course is the one with
    that number and the same title. (San Diego writes the code itself. When each names
    the other, their titles may differ: "Afro-American Prose", "African American
    Prose".)
  - Not at all: two departments print one title, one number of units and one
    description (Berkeley's DATA C104, HISTORY C184D and STS C104D): alike at the
    start, but for a word or two, and with at least 78% of all words the same.

Two codes are left apart when the catalog's own facts disagree: other units, or
another title and another description (Santa Cruz's ANTH 140 and CRES 140 name
each other, and are two courses).
"""

import difflib
import itertools
import re

# "Same course as History 168B", "Cross-listed with SIO 164"; "History 25 and
# Japanese 25 are the same course": the numbers are after or before the words.
SAID_THE_SAME = re.compile(r"(?i)\b(?:same (?:course )?as|cross-?listed (?:with|as))\b([^.;)]*)")
SAID_AFTER = re.compile(r"\b(?:are|is) (?:the same courses?|cross-?listed)\b")
# "May be repeated for credit with topic change", "Course is repeatable to 12 units",
# "May be taken for credit three times" (San Diego), "May be taken unlimited times" (Irvine).
REPEATS = re.compile(r"(?i)\b(?:may|can) be repeated\b|\brepeatable\b|\brepeated for (?:additional )?credit\b|"
                     r"\bmay (?:also )?be taken (?:for (?:repeat )?credit )?(?:for )?(?:up to |a total of |a maximum of )?"
                     r"(?:(?:[2-9]|\d\d+|two|three|four|five|six|seven|eight|nine|ten|twelve|unlimited)\s+times|twice|more than once)\b")
# "May not be repeated", "No seminars with the same suffix may be repeated."
REPEATS_NOT = re.compile(r"(?i)\bnot (?:normally )?(?:be repeated|repeatable)\b|\bcannot (?:normally )?be repeated\b|\bno seminars?\b")
NUMBER = re.compile(r"\b[A-Z]{0,2}\d+[A-Z]*\b")

# Titles that many departments use for their own courses.
GENERIC = re.compile(r"\b(?:special|independent|directed|individual|honors|internships?|seminars?|research|field ?(?:study|work|studies)|"
                     r"tutorial|thesis|topics|supervised|group|reading|practicum|teaching|colloquium|workshops?|undergraduate|projects?|"
                     r"contracts?|variable|selected|examinations?|apprenticeship|connect|university life|year experience|student facilitated)\b")


def title_of(course):
    return re.sub(r"\W+", " ", (course.get("title") or "").lower()).strip()


PART = re.compile(r"(?:[ivx]+|\d+)$")
SMALL_WORDS = {"a", "an", "and", "in", "of", "the", "to", "for", "on", "s"}


def alike(one, other, extra=0):
    """The same words, but for a spelling or an ending ("Theatre", "Theater").
    One other word can make another course: Merced's "Introduction to Teaching
    Science" and "... Mathematics" name each other in the catalog. `extra`:
    how many words one of them may have more."""
    if not one or not other:
        return False
    title = not extra
    a, b = ([w for w in text.split() if w not in SMALL_WORDS] for text in (one, other))
    for kind, a1, a2, b1, b2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if kind in ("insert", "delete") and extra >= (a2 - a1) + (b2 - b1):
            extra -= (a2 - a1) + (b2 - b1)
        elif kind != "equal":
            c, d = "".join(a[a1:a2]), "".join(b[b1:b2])
            # (In a title another beginning is another word: organic and inorganic,
            # micro and macro. So is another number: Modern Art II and III. A
            # description can have a slip: "andactual".)
            if title and c != d and (c[:2] != d[:2] or PART.match(c) or PART.match(d)):
                return False
            if difflib.SequenceMatcher(None, c, d).ratio() < 0.7:
                return False
    return True


def text_of(course):
    return re.sub(r"\W+", " ", (course.get("description") or "").lower()).strip()


def repeats(course):
    """Can a student take this course more than once for credit?"""
    text = "%s. %s" % (course.get("comments") or "", course.get("description") or "")
    return bool(course.get("repeats")) or any(REPEATS.search(s) and not REPEATS_NOT.search(s) for s in re.split(r"[.;]", text))


def one_text(one, other):
    """Do two descriptions say the same from start to end? Santa Cruz's BIOL 100 and
    CHEM 103, both "Biochemistry", begin alike and are two courses: 71% of their
    words are the same. The least alike of the real pairs have 80%."""
    return difflib.SequenceMatcher(None, text_of(one).split(), text_of(other).split(), autojunk=False).ratio() >= 0.78


def words_about(course):
    """The parts of a catalog text that say with which courses this one is listed."""
    text = "%s. %s" % (course.get("comments") or "", course.get("description") or "")
    said = [(sentence, SAID_AFTER.search(sentence)) for sentence in re.split(r"[.;()]", text)]
    return SAID_THE_SAME.findall(text) + [sentence[:found.start()] for sentence, found in said if found]


def named_in_full(catalog):
    """[(code, other code)]: a course names another by its code, "(Cross-listed with
    LTEN 183.)". If each names the other, their titles may differ ("Afro-American
    Prose", "African American Prose"); the units may not."""
    named = {code: {c for words in words_about(course) for c in re.findall(r"\b[A-Z]{2,5} \d+[A-Z]*\b", words) if c in catalog and c != code}
             for code, course in catalog.items()}
    return [(code, other) for code, others in named.items() for other in sorted(others)
            if catalog[code].get("units") == catalog[other].get("units") and
            (code in named[other] or alike(title_of(catalog[code]), title_of(catalog[other])))]


def named_in_words(catalog):
    """[(code, other code)] from "Same course as History 168B". Two of one department
    ("Physics 3L is the same course as Physics 7L") have each other's number in the words."""
    numbered, named = {}, {}
    for code, course in catalog.items():
        numbered.setdefault(course["number"], []).append(code)
        named[code] = {number for words in words_about(course) for number in NUMBER.findall(words)}
    pairs = []
    for code, course in catalog.items():
        for number in named[code] - {course["number"]}:
            pairs += [(code, other) for other in numbered.get(number, [])
                      if catalog[other]["subject"] == course["subject"] and course["number"] in named[code] | named[other] and
                      alike(title_of(course), title_of(catalog[other]))]
    for code, course in catalog.items():
        for number in named[code]:
            others = [other for other in numbered.get(number, [])
                      if catalog[other]["subject"] != course["subject"] and alike(title_of(course), title_of(catalog[other]))]
            # (Every department has a "Directed Reading" 596: of several, the
            # ones that name this course's number too, or print a longer title and
            # the same description: "Group Studies: Controls, Dynamical Systems ...".)
            if len(others) > 1:
                others = [other for other in others if course["number"] in named[other] or
                          (len(title_of(course).split()) > 4 and title_of(course) == title_of(catalog[other]) and
                           text_of(course) and text_of(course) == text_of(catalog[other]))]
            pairs += [(code, other) for other in others]
    return pairs


def printed_alike(catalog):
    """The courses printed the same to the letter, and those with a word or two of
    difference. (Both: a second version of a course in its own department can
    spoil the wider group, Berkeley's AFRICAM 141 beside C156.) A course that has
    a twin to the letter gets no other one in that department: GRAD 280 is
    WRIT 280AA, so it isn't WRIT 280 too."""
    exact, wider = printed_the_same(catalog, 0), printed_the_same(catalog, 3)
    twins = {(a, catalog[b]["subject"]): b for pair in exact for a, b in (pair, pair[::-1])}
    fits = lambda a, b: twins.get((a, catalog[b]["subject"]), b) == b or (b, a) in exact or (a, b) in exact
    return exact + [(a, b) for a, b in wider if fits(a, b) and fits(b, a)]


def printed_the_same(catalog, extra):
    """[(code, other code)]: a few departments print one title, one
    number of units and one description. Not for the titles every department
    has ("Special Topics"). `extra`: how many words the start of one description may
    have more; the whole texts are compared by one_text()."""
    ending = lambda code: re.search(r"[A-Z]*$", catalog[code]["number"]).group()
    digits = lambda code: re.sub(r"\D", "", catalog[code]["number"])
    # (Santa Barbara's online PSTATW 120A: the site pairs it with PSTAT 120A, map-marks.js onlineBase.)
    subject = lambda code: re.sub(r" *W$", "", catalog[code]["subject"])
    titled = {}
    for code, course in catalog.items():
        text = text_of(course)
        # (Nor, unless the texts are the same to the letter, for one that can be
        # repeated: two UCLA departments' "Collaborative Learning Theory" practicum.)
        if len(text) >= (80 if extra else 50) and not GENERIC.search(title_of(course)) and not (extra and repeats(course)):
            # (A lower-division course isn't its upper-division twin, nor that its graduate one.)
            level = min(int(digits(code) or 0) // 100, 2)
            # (The start of the text, up to a word or two: "Topics include design", "Topics: design".)
            texts = titled.setdefault((title_of(course), str(course.get("units")), level), [])
            start = text[:200].rsplit(" ", 1)[0]
            same = next((codes for known, codes in texts if known == start or (extra and alike(known, start, extra=extra))), None)
            if same is None:
                texts.append((start, [code]))
            else:
                same.append(code)
    groups = []
    for codes in [codes for texts in titled.values() for known, codes in texts]:
        endings = {}
        for code in codes:
            endings.setdefault(subject(code), set()).add(ending(code))
        if all(len(e) == 1 for e in endings.values()):
            groups.append(codes)
        else:       # (A series shares its description: 10A goes with the other 10A.)
            groups += [[c for c in codes if ending(c) == e] for e in sorted({ending(c) for c in codes})]
    pairs = []
    for codes in groups:
        numbers = {}
        for code in codes:
            numbers.setdefault(subject(code), set()).add(digits(code))
        if 2 <= len(numbers) <= 6 and all(len(n) == 1 for n in numbers.values()):
            pairs += [(a, b) for a, b in itertools.combinations(codes, 2) if one_text(catalog[a], catalog[b])]
    return pairs


def agree(catalog, a, b):
    """Do the catalog's facts allow that two codes are one course?"""
    if a not in catalog or b not in catalog:
        return True     # (An old code: nothing to compare.)
    one, other = catalog[a], catalog[b]
    if one.get("units") and other.get("units") and one["units"] != other["units"]:
        return False
    if alike(title_of(one), title_of(other)):
        return True
    both_ways = b in (one.get("cross_listed") or []) and a in (other.get("cross_listed") or [])
    texts = [re.sub(r"\W+", " ", (course.get("description") or "").lower())[:200].rsplit(" ", 1)[0] for course in (one, other)]
    return both_ways and (not all(texts) or alike(*texts, extra=3))


def same_courses(catalog, more=()):
    """{code: [its other codes]}. `more`: pairs a campus found elsewhere (Davis's
    old codes, from its program pages)."""
    pairs = [(code, other) for code, course in catalog.items() for other in course.get("cross_listed") or []]
    # (A code the catalog doesn't list itself belongs to one course only:
    # Riverside's SEHE 170 is named by four topics courses with other titles.)
    namers = {}
    for code, other in pairs:
        if other not in catalog:
            namers.setdefault(other, set()).add(title_of(catalog[code]))
    pairs = [(code, other) for code, other in pairs if len(namers.get(other, ())) < 2]
    pairs = [pair for pair in pairs + named_in_words(catalog) + printed_alike(catalog) if pair[0] != pair[1] and agree(catalog, *pair)]
    group = {}
    units = lambda codes: {catalog[code]["units"] for code in codes if catalog.get(code, {}).get("units")}
    for a, b in pairs + named_in_full(catalog) + [tuple(pair) for pair in more]:
        joined = group.get(a, {a}) | group.get(b, {b})
        if len(units(joined)) > 1:
            continue        # (A chain of pairs mustn't join courses with other units.)
        for code in joined:
            group[code] = joined
    return {code: sorted(codes - {code}) for code, codes in group.items()}
