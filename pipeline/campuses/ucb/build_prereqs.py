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
    "Chemical and Biomolecular Engineering": "CHMENG", "Japan": "JAPAN",
    "Portuguese": "PORTUG", "Undergraduate Business Administration": "UGBA", "Environmental Economics and Policy": "ENVECON",
    "Environmental Science Policy and Management": "ESPM", "Filipino": "FILIPN", "South Asian": "SASIAN",
    "Southeast Asian": "SEASIAN", "Civil and Environmental Engineering": "CIVENG", "Cog Sci": "COGSCI",
    "Egyptian": "EGYPT", "Physical Education": "PHYSED", "Armenian": "ARMENI", "Cuneiform": "CUNEIF",
    "Earth and Planetary Sciences": "EPS", "Film and Media": "FILM", "Hungarian": "HUNGARI", "Icelandic": "ICELAND",
    "Italian Studies": "ITALIAN", "Mongolian": "MONGOLN", "Nutritional Science and Toxicology": "NUSCTX",
    "Sanskrit": "SANSKR", "Norwegian": "NORWEGN", "Vietnamese": "VIETNMS", "Media Studies": "MEDIAST",
    "Mat Sci": "MATSCI", "Hindi": "HINDI", "Urdu": "URDU", "Tamil": "TAMIL", "Punjabi": "PUNJABI", "Bengali": "BANGLA",
    "Swedish": "SWEDISH", "Danish": "DANISH", "Finnish": "FINNISH", "Polish": "POLISH", "Czech": "CZECH",
    "Ukrainian": "UKRAINI", "Bulgarian": "BULGARI", "Yiddish": "YIDDISH", "Tibetan": "TIBETAN", "Thai": "THAI",
    "Indonesian": "INDONES", "Khmer": "KHMER", "Tagalog": "TAGALG", "Catalan": "CATALAN", "Dutch": "DUTCH",
    "Russian": "RUSSIAN", "Slavic": "SLAVIC", "Religious Studies": "RELIGST", "American Studies": "AMERSTD",
    "Peace and Conflict Studies": "PACS", "Dramatic Art": "THEATER", "Theater, Dance, and Performance Studies": "THEATER",
    "Elementary Modern Greek": "MDGRK", "International and Area Studies": "IAS", "Modern Greek": "MDGRK",
    "BIO ENG": "BIOENG", "MEC ENG": "MECENG", "CIV ENG": "CIVENG", "NUC ENG": "NUCENG", "EL ENG": "ELENG",
    "CHM ENG": "CHMENG", "CHEM ENG": "CHMENG", "IND ENG": "INDENG", "MAT SCI": "MATSCI", "COMP SCI": "COMPSCI",
    "ENV ECON": "ENVECON", "PB HLTH": "PBHLTH", "POL SCI": "POLSCI", "INTEG BIO": "INTEGBI", "MOL CELL BIO": "MCELLBI",
}

# Berkeley's own condition phrasings, tried before the shared ones.
EXTRA_RULES = [
    # "must be taken at the same time as a study abroad program": the program, not the courses.
    ("other", r"(?i:\bstudy\s+abroad\s+program\b)"),
    # "2 semesters lower division Physics": coursework in a subject, not class standing.
    ("other", r"(?i:\b(?:one|two|three|four|\d+)\s+semesters?\s+(?:of\s+)?(?:lower|upper)[\s-]+division\s+[A-Za-z]+(?:\s+[A-Za-z]+)?)"),
    # "Gender and women's studies major." (the whole sentence): for the major's students.
    ("restriction", r"(?i:(?:^|(?<=[.;]\s))[A-Z][\w' ,&-]{2,60}?\s+majors?(?:\s+(?:or|and)\s+minors?)?\s*(?=\.?\s*$|[.;]))"),
    ("consent", r"(?i:\b(?:consent|permission|approval)\s+of\s+(?:the\s+)?(?:instructor|department|director|faculty\s+sponsor|"
                r"faculty\s+(?:member|advisor|adviser)|major\s+advis[eo]r|program\s+director)(?:\s+(?:and|or)\s+(?:the\s+)?"
                r"(?:instructor|department|director|(?:major\s+)?advis[eo]r))?(?:\s+(?:is\s+)?required)?)"),
    ("consent", r"(?i:\b(?:instructor|departmental|department)\s+(?:consent|permission|approval)(?:\s+(?:is\s+)?required)?)"),
    ("consent", r"(?i:\binstructor[\u2019']s\s+(?:consent|permission|approval))"),
    ("standing", r"(?i:\b(?:upper|lower)[\s-]+division(?:\s+or\s+graduate)?\s+(?:standing|status)(?:\s+in\s+[a-z ]+?(?=\s*(?:,|;|\.|$|\s+or\s+(?:the\s+)?(?:consent|permission))))?)"),
    ("standing", r"(?i:^\s*\d+\s+(?:semester\s+)?units\b)"),
    ("standing", r"(?i:\b(?:(?:freshman|first[\s-]year|sophomore|junior|senior|graduate)(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+))*"
                 r"(?:freshman|first[\s-]year|sophomore|junior|senior|graduate)\s+(?:standing|status)\b)"),
    ("standing", r"(?i:\bcompletion\s+of\s+(?:at\s+least\s+)?\d+\s+(?:semester\s+)?units(?:\s+of\s+(?:undergraduate\s+)?(?:study|coursework))?)"),
    # (The Entry Level Writing Requirement is met by an exam or a course: a requirement, not an exam.)
    ("other", r"(?i:\b(?:satisfaction\s+of\s+(?:the\s+)?)?(?:UC\s+)?entry\s+level\s+writing(?:\s+requirement)?)"),
    ("exam", r"(?i:\b(?:UC\s+)?analytical\s+writing\s+placement\s+exam(?:ination)?)"),
    ("exam", r"(?i:\b(?:a\s+)?placement\s+(?:exam|test|assessment)(?:ination)?\b[^;.,]*?)(?=[;.,]|\s+(?:and|or)\s+(?:§|(?:the\s+)?(?:consent|permission|approval|instructor))|$)"),
    ("exam", r"(?i:\bplacement\s+evaluation(?:\s+result)?(?:\s+equivalent\s+to\s+[A-Z]?\d+[A-Z]*)?)"),
    ("exam", r"(?i:\b(?:GCE\s+)?A-Level\s+[A-Za-z ]+?\s+with\s+(?:a\s+)?min(?:imum)?\.?\s+grade\s+of\s+[A-E][+-]?)"),
    ("restriction", r"(?i:\b(?:open\s+only|restricted|limited)\s+(?:only\s+)?to\s+[^;.]*)"),
    ("restriction", r"(?i:\b(?:senior\s+)?honors\s+(?:standing|status)(?:\s+in\s+[^,;.]*)?)"),
    ("other", r"(?i:\bcompletion\s+of\s+(?:the\s+)?[\w ]{0,30}?prerequisites\s+for\s+the\s+major)"),
    ("standing", r"(?i:\b\d+\s+(?:semester\s+)?units\s+completed\b)"),
    ("exam", r"(?i:\bdepartmental\s+placement\b(?:\s+(?:exam|test|assessment))?)"),
    ("restriction", r"(?i:\b(?:senior\s+)?honors\s+candidates?(?:\s+only)?\b)"),
    ("restriction", r"(?i:\bfor\s+students\s+majoring\s+in\b[^;.]*)"),
    ("restriction", r"(?i:(?:^|(?<=[.;]\s))[A-Z][\w' &-]{2,40}?\s+majors?(?=\s+or\s+(?:§|(?:the\s+)?(?:consent|permission))))"),
    ("other", r"(?i:\b(?:(?:with\s+)?(?:a\s+)?(?:minimum\s+)?(?:overall\s+|cumulative\s+|major\s+)?(?:GPA\s+of\s+(?:at\s+least\s+)?\d\.\d+|\d\.\d+\s+(?:overall\s+|cumulative\s+|major\s+)?GPA))(?:\s+or\s+(?:higher|better|above))?)"),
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
                    r"no\s+previous|assumed|priority|preferably|should\s+take|primarily\s+for|suitable\s+(?:also\s+)?for|"
                    r"(?:has|have)\s+no\s+pre-?requisites?|pairs\s+well|ideally|should\s+be\s+comfortable|preferentially|"
                    r"students\s+may\s+take\s+more\s+than|should\s+have\s+(?:taken|completed)|need\s+not\s+be\s+taken|"
                    r"open\s+to\s+both|generally\s+expected|designed\s+for|exceptions?|should\s+enroll|"
                    r"(?:are|is)\s+no\s+(?:specific\s+)?pre-?requisites?)\b")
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
        self.subject_pattern = re.compile(r"(?<![A-Za-z])(" + "|".join(p for _, p in choices) + r")\s*(?=(?:[CHNRSW]{1,2})?\d)")
        self.course_pattern = re.compile(
            r"(?<![A-Za-z§])(?:(?P<subject>" + subjects + r")\s*)?"
            r"(?P<w>(?!))?(?P<number>(?:[CHNRSW]|[CHNRSW][CHNRSW])?\d+[A-Z]*(?:-[A-Z0-9]+)*)(?![A-Za-z0-9])")

    def expand_number(self, subject, w_prefix, number):
        found = re.match(r"([CHNRSW]{0,2})(\d.*)", number)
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
    # "MATH 54, 56, 110, ELENG 66, PHYSICS 89 or equivalent linear algebra":
    # courses of several subjects, each a way to learn one thing, so one of them.
    def one_of(match):
        if len(set(re.findall(r"\b([A-Z]{2,}(?: [A-Z]{2,})?) (?=[CHNRSW]?\d)", match.group(1)))) < 2:
            return match.group(0)
        return match.group(1).replace(", ", " or ") + " or equivalent " + match.group(2)
    text = re.sub(r"((?:[A-Z][A-Z ]+ )?[CHNRSW]?\d+[A-Z]*(?:, (?:[A-Z][A-Z ]+ )?[CHNRSW]?\d+[A-Z]*)+),? or equivalent ((?:background in )?[a-z]+(?: [a-z]+)*)",
                  one_of, text)
    # "ENGIN 26 (optional);": a course the student may skip.
    text = re.sub(r"(?i)[^;.]*\(optional\)\s*;\s*", "", text)
    # "Also, this is a Data Science connector course and may only be …": what the course is, not a requirement.
    text = re.sub(r"(?i)\b(?:also,\s*)?this\s+is\s+an?\s+[\w ]{1,40}?\s+course\s+and\s+", "", text)
    # "Declared music majors who are concurrently enrolled in MUS 144 or 145": two requirements.
    text = re.sub(r"(?i)\s+who\s+are\s+concurrently\s+enrolled\s+in\s+([^;.]+)", r"; \1 (may be taken concurrently)", text)
    # "ESPM 109A, … 109E must be taken at the same time as a study abroad program": the program.
    text = re.sub(r"(?i)[^.;]*\btaken\s+at\s+the\s+same\s+time\s+as\s+(a\s+study\s+abroad\s+program)", r"\1", text)
    # "(formerly HINURD 2A)", "(previously 1B or N1B)", "(e.g., Math 91 … can replace Math 54)": old numbers and examples.
    text = re.sub(r"(?i)\s*\((?:formerly|previously|e\.g\.|i\.e\.|such\s+as)\b[^()]*\)", "", text)
    # "IB 193 (Practical Pedagogy: Becoming an Effective Instructor in Biology)": a title.
    text = re.sub(r"\s*\((?:[A-Z][\w'&-]*[:,]?\s+(?:(?:of|and|the|in|for|to|a|an|on|with)\s+)*){1,}[A-Z][\w'&-]*\)", "", text)
    # "Introduction to electric power and renewable energy (ELENG 108)": the course, not its title.
    text = re.sub(r"^\s*[A-Z][a-z][\w ,&:-]{5,80}?\s*\(((?:[A-Z]{2,}\s?)+[CHNRSW]?\d+[A-Z]*)\)\s*\.?\s*$", r"\1", text)
    # "with a C- or better, or Pass": a pass in a Pass/No Pass course counts too; it isn't another requirement.
    text = re.sub(r"(?i),?\s+or\s+(?:a\s+)?pass(?:ed)?(?:\s+\(P\))?(?:\s+or\s+higher)?\b", "", text)
    # "successful completion of H195A": the course.
    text = re.sub(r"(?i)\b(?:successful\s+)?completion\s+of\s+(?=[CHNRSW]?\d)", "", text)
    # "(students with major GPA of 3.50 or better …)": who the restriction means.
    text = re.sub(r"(?i)\s*\(\s*(?:i\.e\.,?\s*)?students\s+with\s+[^()]*\)", "", text)
    # "You must have taken Data C8 or be concurrently enrolled in Data C8 to take this course":
    # the course, which may be taken at the same time.
    text = re.sub(r"(?i)\b(?:you\s+|students\s+)?must\s+have\s+(?:taken|completed|passed)\s+(.+?)\s+or\s+be\s+concurrently\s+enrolled\s+in\s+\1\b",
                  r"\1 (may be taken concurrently)", text)
    text = re.sub(r"(?i)\b(?:you\s+|students\s+)?must\s+(?:have\s+(?:taken|completed|passed)|complete|pass)\s+(?=[A-Z]|[CHNRSW]?\d)", "", text)
    # "… in order to enroll in H195B", "… to take this course": which course, not a requirement.
    text = re.sub(r"(?i)(?<!permitted)(?<!allowed)(?<!eligible)(?<!able)\s+(?:in\s+order\s+)?to\s+(?:take|enroll\s+in)\s+(?:this\s+(?:course|class)|(?:[A-Z]{2,}\s+)?[CHNRSW]?\d+[A-Z]*)\b", "", text)
    # "or co-enrollment in CHEM 1A": that course, at the same time.
    text = re.sub(r"(?i)\bco-?enrollment\s+in\s+((?:[A-Z]{2,}\s+)?[CHNRSW]?\d+[A-Z]*)", r"\1 (may be taken concurrently)", text)
    # "E7": Engineering 7.
    text = re.sub(r"\bE(\d{1,3}[A-Z]?)\b", r"ENGIN \1", text)
    # "Physics 7A, 7B, 7C or consent of instructor": a series (one number, its
    # letters in turn) is taken whole; the "or" is for the consent.
    text = re.sub(r"\b(\d+)([A-Z])((?:,\s*\1[A-Z])+),?(?=\s+or\s+(?:the\s+)?(?:consent|permission|approval|instructor))",
                  lambda m: " and ".join(m.group(1) + x for x in [m.group(2)] + re.findall(r"[A-Z]", m.group(3))), text)
    # "Computer Science C8/Statistics C8": one course or the other.
    text = re.sub(r"\b([CHNRSW]?\d+[A-Z]*)/(?=[A-Za-z][A-Za-z ]+?\s[CHNRSW]?\d)", r"\1 or ", text)
    # "Physics 7ABC": the series 7A, 7B and 7C.
    text = re.sub(r"\b(\d+)([A-Z])([A-Z])([A-Z])\b",
                  lambda m: ", ".join(m.group(1) + x for x in m.groups()[1:])
                  if ord(m.group(3)) == ord(m.group(2)) + 1 and ord(m.group(4)) == ord(m.group(3)) + 1 else m.group(0), text)
    # "Math 1A -1B": a range, with a stray space.
    text = re.sub(r"\b(\d+[A-Z]+)\s+-\s*(\d+[A-Z]+)\b", r"\1-\2", text)
    # "Physics 5A, 5B/5BL or Physics 7A/B": one series (a course and its lab
    # together) or the other.
    def series(side):
        out = []
        for part in re.split(r",\s*", side):
            first, *rest = part.split("/")
            number = re.match(r"[CHNRSW]?\d+", first).group(0)
            out += [first] + [r if re.match(r"[CHNRSW]?\d", r) else number + r for r in rest]
        return " and ".join(out)
    one = r"[CHNRSW]?\d+[A-Z]*(?:/(?:[CHNRSW]?\d+)?[A-Z]+)*"
    text = re.sub(r"\b([A-Z][a-z]+)\s+(" + one + r"(?:,\s*" + one + r")+)\s+or\s+(?:\1\s+)?(" + one + r"(?:,\s*" + one + r")*)\b",
                  lambda m: "((%s %s) or (%s %s))" % (m.group(1), series(m.group(2)), m.group(1), series(m.group(3)))
                  if "/" in m.group(0) else m.group(0), text)
    # "Physics 5A, 5B, 5C or 7A, 7B, 7C": one series or the other.
    # (A subject just before goes inside: "Physics 5A, 5B, 5C or 7A, 7B, 7C and 110A".)
    text = re.sub(r"(?:\b([A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]*){0,2})\s+)?\b([CHNRSW]?\d+[A-Z]*(?:,\s*[CHNRSW]?\d+[A-Z]*)+)\s+or\s+([CHNRSW]?\d+[A-Z]*(?:,\s*[CHNRSW]?\d+[A-Z]*)+)\b",
                  lambda m: "((" + (m.group(1) + " " if m.group(1) else "") + " and ".join(re.split(r",\s*", m.group(2)))
                  + ") or (" + (m.group(1) + " " if m.group(1) else "") + " and ".join(re.split(r",\s*", m.group(3))) + "))",
                  text)
    # "FRENCH 102; 146; or consent of instructor": a list written with semicolons.
    item = r"(?:[A-Za-z]+\s+)?[CHNRSW]?\d+[A-Z]*"
    text = re.sub(r"\b(" + item + r"(?:;\s*" + item + r")+);\s*or\s+", lambda m: m.group(1).replace(";", ",") + ", or ", text)
    # "This course is meant to be taken concurrently with X", "may only be taken
    # concurrently with or after completing X": X, which may be taken at the same time.
    text = re.sub(r"(?i)\b(?:this\s+course\s+is\s+meant\s+to\s+be\s+|(?:this\s+course\s+)?(?:must|may|should|can)\s+(?:only\s+|initially\s+|also\s+)?be\s+)?"
                  r"taken\s+concurrently\s+with\s+(?:or\s+after\s+(?:completing|having\s+taken)\s+)?([^;.]+)",
                  r"\1 (may be taken concurrently)", text)
    # "MEC ENG C85 / CIV ENG C30": "/" with spaces between courses is "or"
    text = re.sub(r"([CHNRSW]?\d+[A-Z]*)\s+/\s+(?=[A-Za-z])", r"\1 or ", text)
    text = re.sub(r"(?i)\(\s*concurrent\s+enrollment\s+(?:is\s+)?ok(?:ay)?\s*\)", "(may be taken concurrently)", text)
    # "Physics 5B & 5BL or 7B": the "&" binds first.
    text = re.sub(r"\b((?:[A-Za-z]+\s+)?[CHNRSW]?\d+[A-Z]*)\s*&\s*([CHNRSW]?\d+[A-Z]*)\b", r"(\1 and \2)", text)
    text = re.sub(r"\s+&\s+", " and ", text)
    # "RUSSIAN 1, 2, 3 and 4": all of them (a list closed by "and")
    text = re.sub(r"\b([CHNRSW]?\d+[A-Z]*)((?:,\s*[CHNRSW]?\d+[A-Z]*)+),?\s+and\s+([CHNRSW]?\d+[A-Z]*)\b",
                  lambda m: " and ".join([m.group(1)] + re.findall(r"[CHNRSW]?\d+[A-Z]*", m.group(2)) + [m.group(3)]), text)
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
    # "Prerequisite for Persian 1B, or consent of instructor" (on PERSIAN 1A):
    # the course it leads to, not one it needs.
    text = re.sub(r"(?i)^\s*prerequisites?\s+(?:for|to)\s+[A-Z][A-Za-z ]*?\d+[A-Z]*\s*,?\s*", "", text)
    # "Econ 140/141" = 140 or 141; "Chem 12A/B" = 12A and 12B (a sequence)
    text = re.sub(r"\b(\d+)([A-Z])/([A-Z])\b", lambda m: m.group(1) + m.group(2) + " and " + m.group(1) + m.group(3), text)
    # (A pair inside a list of choices stays one choice: "MATH 1A, MATH 16A,
    # MATH 10A/10B, MATH 51 or consent" is MATH 10A and 10B together, or one
    # of the others.)
    def pair_in_list(match):
        items = [i.strip() for i in match.group(0).split(",")]
        items = [re.sub(r"^((?:[A-Z][A-Z]+ )?[CHNRSW]?(\d+)[A-Z]+)/([CHNRSW]?\2[A-Z]+)$", r"(\1 and \3)", i) for i in items]
        return " or ".join(items)
    text = re.sub(r"(?:(?:[A-Z][A-Z]+ )?[CHNRSW]?\d+[A-Z]*(?:/[CHNRSW]?\d+[A-Z]*)?, )+(?:[A-Z][A-Z]+ )?[CHNRSW]?\d+[A-Z]*(?= or\b)",
                  lambda m: pair_in_list(m) if re.search(r"\d[A-Z]+/[CHNRSW]?\d", m.group(0)) else m.group(0), text)
    # (but "BIOLOGY 1A/1AL" or "1A/1B", one number, is a course and its lab, or a sequence: both)
    text = re.sub(r"\b([CHNRSW]?\d+[A-Z]*)/([CHNRSW]?\d+[A-Z]*)\b",
                  lambda m: m.group(1) + (" and " if re.match(r"\d+", m.group(2)) and re.match(r"[CHNRSW]?(\d+)", m.group(1)).group(1)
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
    if not code:
        return text
    def fix(sentence):
        if re.match(r"\s*[CHNRSW]?\d+[A-Z]*\b(?!\s*(?:\.\d|units|semesters?|GPA|%|years?|or\s+more\s+units))", sentence, re.I):
            return code.rsplit(" ", 1)[0] + " " + sentence.strip()
        return sentence
    # (Each sentence: "Upper-division standing. C112 or consent of instructor".)
    return " ".join(fix(part) for part in re.split(r"(?<=[.;])\s+", text.strip()))


def slashed_subjects(text):
    """"Data/Stat C100" -> "DATA C100 or STAT C100" (a cross-listed course
    written once with every subject); "Chem 12A/B" -> "Chem 12A or 12B"
    is left to the parser's own "/"."""
    def split(match):
        names, number = match.group(1).split("/"), match.group(2)
        return " or ".join(n.strip() + " " + number for n in names)
    return tidy(re.sub(r"\b((?:[A-Za-z]{2,}\s?/\s?)+[A-Za-z]{2,})\s+([CHNRSW]?\d+[A-Z]*)\b", split, text))


def requirement_sentences(text):
    """The sentences that state a requirement (advice left out)."""
    sentences = re.split(r"(?<=[.;])\s+|\n+", text or "")
    # (A weaker one is dropped only when it names no course: "MATH 54; ELENG 64; and a
    # basic working knowledge of RLC circuits" still needs MATH 54.)
    # (A sentence for graduate students, "Graduate students wishing to enroll must …", isn't for undergraduates.)
    sentences = [s for s in sentences if not re.match(r"(?i)\s*graduate\s+students\b", s)]
    # (Nor "None." or "Open to all undergraduates …".)
    sentences = [s for s in sentences if not re.match(r"(?i)\s*(?:none\.?\s*$|open\s+to\s+all\b)", s)]
    # (Nor "ARABIC 1A is a prerequisite to ARABIC 1B": that's the next course's requirement.)
    sentences = [s for s in sentences if not re.search(r"(?i)\bis\s+a\s+pre-?requisite\s+(?:to|for)\b", s)]
    # (A sentence that opens with background words is advice, even with courses in it:
    # "Familiarity with linear algebra at the level of ELENG 64 or Math 54.")
    sentences = [s for s in sentences if not re.match(r"(?i)\s*(?:some\s+|basic\s+|prior\s+)?(?:familiarity|background|experience|exposure|knowledge|understanding)\b", s)]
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
    for found in re.finditer(r"([CHNRSW]?\d+[A-Z]*)\s*\((?:which\s+)?(?:may|can)\s+be\s+taken\s+concurrently\)", name or "", re.I):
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
            numbers = set(re.findall(r"[CHNRSW]?\d+[A-Z]*", inside.group(1)))
            mark_concurrent(node, {c for c in present if c.rsplit(" ", 1)[1] in numbers})
            continue
        named = set()
        if parser is not None:
            named = set(all_codes(parser.parse(own_subject(slashed_subjects(sentence), code))["requires"]))
        named |= set(re.findall(r"\b[A-Z][A-Z&]+\s+[CHNRSW]?\d+[A-Z]*\b", sentence.upper()))
        mark_concurrent(node, {c for c in present if c in named})


READING_COMPOSITION = re.compile(r"(?i)\bpreviously\s+passed\s+an?\s+(?:articulated\s+)?R_?[0-9]?A\s+course\b")


def rule_codes(rule, by_id):
    groups = ((rule.get("value") or {}).get("values") or []) if isinstance(rule.get("value"), dict) else []
    return [by_id[str(i)] for g in groups for i in g.get("value") or [] if str(i) in by_id]


def whole_sentence(rules, sentence, by_id, catalog, parser, code):
    """Several rules stored with no words ("all of: MATH 151", "one of: MATH
    54, MATH 113") are the catalog's one sentence ("151; 54, 113, or
    equivalent"), which also says "or equivalent", grades and consent: the
    sentence is read whole, and used when it names the same courses."""
    if len(rules) < 2 or not re.search(r"\d", sentence or ""):
        return None
    for rule in rules:
        name = rule.get("name") or ""
        if rule.get("condition") not in ("completedAllOf", "completedAnyOf"):
            return None
        if re.search(r"\d", name) and not re.fullmatch(r"(?i)\s*requirement\s*\d*\s*", name):
            return None
    known = {c for r in rules for c in rule_codes(r, by_id)}
    text = requirement_sentences(sentence)
    if not known or not text:
        return None
    result = parser.parse(own_subject(slashed_subjects(text), code))
    read = result["requires"]
    if read is None or result["ambiguous"] or result["unparsed"] or set(all_codes(read)) != known:
        return None
    concurrent_scope(read, text, parser, code)
    return read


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
        whole = whole_sentence(all_rules, catalog_sentence, by_id, catalog, parser, course["code"])
        if whole is not None:
            parts, sources = [whole], {"words"}
        elif not all_rules and catalog_sentence:
            # (No rules stored, only the catalog's sentence: "Successful completion of
            # Music 53B and 70 or consent of instructor".)
            text = requirement_sentences(catalog_sentence)
            if text:
                result = parser.parse(own_subject(slashed_subjects(text), course["code"]))
                if result["requires"] is not None:
                    concurrent_scope(result["requires"], text, parser, course["code"])
                    parts, sources = [result["requires"]], {"parser"}
                    unparsed += result["unparsed"]
                    ambiguous = ambiguous or result["ambiguous"]
        for block in (record.get("requisites") or {}).get("requisitesSimple") or []:
            if block.get("type") not in ("Prerequisite", "Corequisite") or whole is not None:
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
                    sentence_words = False
                    retired = any(i not in by_id for i in ids)
                    words = name if re.search(r"\d", name) and not re.fullmatch(r"(?i)\s*requirement\s*\d*\s*", name) else ""
                    # A rule stored with no words ("Requirement"), alone in the course's
                    # requisites: the course's catalog sentence says it ("100A-100B or
                    # 101A-101B", "… or consent of instructor").
                    if not words and len(all_rules) == 1 and re.search(r"\d", catalog_sentence):
                        words = catalog_sentence
                        sentence_words = True
                    # (The rule's notes finish its words: "ARABIC 1A" + "Minimum grade of
                    # C- or with the consent of the instructor.")
                    notes = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", rule.get("notes") or "")).strip()
                    separate_notes = notes if notes and not re.match(r"(?i)\s*(?:with|minimum|min\.?|or|and|grade)\b", notes) else ""
                    if notes and words and not sentence_words and re.match(r"(?i)\s*(?:with|minimum|min\.?|or|and|grade)\b", notes):
                        words = words.rstrip(". ") + " " + notes[0].lower() + notes[1:]
                    if words:
                        # The rule's words say more than its ids (grades, "or equivalent",
                        # "and consent of instructor", "may be taken concurrently"): they're
                        # read first, and kept when they name the courses the catalog links.
                        text = requirement_sentences(words)
                        if not text or not re.search(r"\d", text):
                            continue                       # "CIVENG 167 recommended.", "142 and 150A recommended. May be taken concurrently."
                        result = parser.parse(own_subject(slashed_subjects(text), course["code"]))
                        read = result["requires"]
                        if sentence_words and retired:
                            # (The rule links "a retired course"; the catalog's sentence still
                            # names it: left out, as the rule leaves it.)
                            read = only_courses(read, set(known))
                        read_codes = set(all_codes(read))
                        # (A rule stored as "all of" these courses, read from words as a choice
                        # between them, "Chemistry 1A-1B, Physics 8A or consent of instructor":
                        # the rule's grouping is the safer one.)
                        if rule["condition"] == "completedAllOf" and stored is not None and not has_or(stored) \
                                and courses_as_choices(read):
                            read_codes = set()
                        # (And a rule stored as "one of" these courses, read as all of them: "1, Biology 1B".)
                        if rule["condition"] == "completedAnyOf" and len(known) > 1 and read is not None and not has_or(read):
                            read_codes = set()
                        # (When the words name the same courses as the rule but mix "and" and
                        # "or" with no punctuation, the rule's own grouping is the safer reading.)
                        same = read_codes == set(known)
                        # (Words may name a course the catalog no longer lists, "STAT 101 or 134":
                        # kept, as long as every course the rule links is read too.)
                        extra_ok = all(c in catalog for c in read_codes) or (
                            set(known) <= read_codes and not result["ambiguous"]
                            and all(c.rsplit(" ", 1)[0] in subject_codes for c in read_codes))
                        if read is not None and read_codes and ((same and not result["ambiguous"]) or
                                                                (not same and not result["unparsed"] and extra_ok)):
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
                        # (A rule with no words of its own may still have notes: "Or equivalent.")
                        if or_consent(notes) or re.match(r"(?i)\s*or\s+(?:with\s+)?(?:the\s+)?(?:consent|permission)", notes):
                            node = combine("or", [node, make_condition("consent", "consent of instructor")])
                        if re.search(r"(?i)\bor\s+(?:the\s+)?equivalents?\b", notes):
                            node = combine("or", [node, make_condition("other", "or equivalent")])
                        grade = re.search(r"(?i)\bminimum\s+grades?\s+of\s+([A-D][+-]?)", notes)
                        if grade:
                            set_grade(node, grade.group(1).upper())
                elif rule.get("condition") == "freeformText" and isinstance(rule.get("value"), str):
                    text = requirement_sentences(re.sub(r"<[^>]+>", " ", rule["value"]))
                    if READING_COMPOSITION.search(text or ""):
                        # The Reading and Composition "B" courses: an "A" course passed,
                        # or an AP/IB score; each line is one way.
                        node = combine("or", [make_condition("other", "a Reading and Composition A course"),
                                              make_condition("exam", "an AP, IB or A-Level score")])
                        sources.add("parser")
                    elif text:
                        result = parser.parse(own_subject(slashed_subjects(text), course["code"]))
                        node = result["requires"]
                        concurrent_scope(node, text, parser, course["code"])
                        sources.add("parser")
                        unparsed += result["unparsed"]
                        ambiguous = ambiguous or result["ambiguous"]
                if node is not None and rule.get("condition") in ("completedAllOf", "completedAnyOf") and separate_notes:
                    # (A note of its own: "INTEGBI 132 may be taken concurrently.", "For students
                    # majoring in chemistry …": its marks and conditions apply to the rule.)
                    concurrent_scope(node, separate_notes, parser, course["code"])
                    noted = parser.parse(requirement_sentences(separate_notes))["requires"] if requirement_sentences(separate_notes) else None
                    if noted is not None and not all_codes(noted) and conditions_only(noted, ("restriction", "consent", "standing")):
                        node = combine("and", [node, noted])
                if node is not None:
                    if block.get("type") == "Corequisite":
                        mark_concurrent(node, None)
                    parts.append(node)
        requires = combine("and", parts) if parts else None
        if requires is not None and concurrent_codes:
            mark_concurrent(requires, concurrent_codes)
        # (A course can't require itself.)
        requires = without_course(requires, course["code"])
        for twin in course.get("cross_listed") or []:
            requires = without_course(requires, twin)      # (nor its own cross-listing: DATA C140 / STAT C140)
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


def only_courses(node, keep):
    """The node with every course not in `keep` taken out."""
    if node is None:
        return None
    if node["type"] == "course":
        return node if node["code"] in keep else None
    if node["type"] in ("and", "or"):
        items = [i for i in (only_courses(x, keep) for x in node["items"]) if i is not None]
        return combine(node["type"], items) if items else None
    return node


def conditions_only(node, kinds):
    if node["type"] == "condition":
        return node.get("kind") in kinds
    if node["type"] in ("and", "or"):
        return all(conditions_only(i, kinds) for i in node["items"])
    return False


def has_or(node):
    return node is not None and node["type"] in ("and", "or") and (node["type"] == "or" or any(has_or(i) for i in node["items"]))


def courses_as_choices(node):
    """True when an "or" has two or more courses (or course groups), and a condition, as its choices."""
    if node is None or node["type"] not in ("and", "or"):
        return False
    # (Only where the same "or" also holds a condition: "1A-1B, Physics 8A or consent of
    # instructor" reads as a choice only because of the comma list.)
    if node["type"] == "or" and sum(1 for i in node["items"] if i["type"] in ("course", "and")) >= 2 \
            and any(i["type"] == "condition" and i.get("kind") == "consent" for i in node["items"]):
        return True
    return any(courses_as_choices(i) for i in node["items"])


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
