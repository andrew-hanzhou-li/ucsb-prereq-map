"""
build_majors.py (UC Santa Cruz): one file per bachelor's degree and minor.

    python pipeline/campuses/ucsc/build_majors.py [--unfixed]

Reads   data/ucsc/raw/programs/*.html          (from fetch.py)
        data/ucsc/raw_courses.json             (from extract.py)
        data/ucsc/majors_translated.json       hand translations of text rows (optional)
        data/ucsc/section_choices.json         hand corrections, by program (optional)
        data/ucsc/whole_courses.json           lists where small courses and labs don't count alone
        data/ucsc/prereqs.json                 which lectures ask for their lab (from build_prereqs.py)
Writes  data/ucsc/programs/<name>.json         e.g. computer-science-b-s.json
        data/ucsc/programs/index.json
        data/ucsc/majors_prose.json            text rows still to translate

Santa Cruz's catalog (SmartCatalog) shows a program's requirements as
headings, tables of courses and paragraphs, after the "Information and
Policies" part of the page:

    Requirements and Planners                 (h2) the requirements start
      Course Requirements                     (h3) a heading over all of them
        Lower-Division Courses                (h4) a section
          Computer Science and Engineering    (h5) a group in it
            All of the following              (h6) a choice: every course below
              CSE 12 | Computer Systems ... | 7
            Plus one of the following         (h6) one of the courses below
          Mathematics
            "Plus one of the following options:"   a paragraph saying the choice
              | Either these courses |        the rows below it are one option
              MATH 19A, MATH 19B
              | or these courses |            ... and these another
        Electives                             (h4) paragraphs and lists of words:
                                              kept as text, to translate

A page with several concentrations (or a general and an intensive major) has
one h2 block for each, each with all of its requirements; each block becomes
its own program file ("Psychology B.A. (Intensive Psychology Major)").

Only the major's own requirements are read: general education and college
requirements are on other pages.
"""

import html
import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

import build_majors as shared   # noqa: E402  (pipeline/build_majors.py: file names, summaries)
from convert import edits, rows   # noqa: E402  (pipeline/convert/: code shared by several campuses)
from convert.prose import without_single_option_choices   # noqa: E402  (pipeline/convert/)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from whole_courses import with_whole_courses   # noqa: E402  (beside this file)

RAW_DIR = os.path.join("data", "ucsc", "raw", "programs")
PAGES = os.path.join("data", "ucsc", "raw", "pages.json")
COURSES = os.path.join("data", "ucsc", "raw_courses.json")
TRANSLATED = os.path.join("data", "ucsc", "majors_translated.json")
SECTION_CHOICES = os.path.join("data", "ucsc", "section_choices.json")
WHOLE_COURSES = os.path.join("data", "ucsc", "whole_courses.json")
PREREQS = os.path.join("data", "ucsc", "prereqs.json")
PROSE_OUT = os.path.join("data", "ucsc", "majors_prose.json")
OUTPUT_DIR = os.path.join("data", "ucsc", "programs")
# (--unfixed: the files without the hand fixes, for check_fixes.py, which
# checks a fix against the file it applies to.)
UNFIXED_DIR = os.path.join("data", "ucsc", "raw", "unfixed")
CATALOG_YEAR = "2026-27"


CODE = r"[A-Z]{2,5} \d{1,3}[A-Z]{0,2}"
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "either": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
DEGREES = {"B.S.": "BS", "B.A.": "BA", "B.M.": "BM", "B.F.A.": "BFA", "Minor": "Minor"}
# Headings that only wrap the requirements, not a section of them.
WRAPPERS = {"course requirements", "requirements", "major requirements", "minor requirements",
            "requirements and planners", "program requirements"}
# Sections that aren't requirements.
NOT_SECTIONS = re.compile(r"(?i)\b(?:planners?|recommendations?|recommended|research\s+pathways|sample|"
                          r"getting\s+started|how\s+to\s+declare|appeal|letter\s+grade\s+policy|double\s+major)\b")
SHARED_SECTIONS = re.compile(r"(?i)disciplinary\s+communication|\bDC\b|comprehensive|senior\s+exit|exit\s+requirement")
# Paragraphs that are remarks, not requirements: they go to the group's notes.
NOTE = re.compile(r"(?i)\b(?:minimum\s+grade|grade\s+of|GPA|letter\s+grade|recommend\w*|encourag\w*|consult|"
                  r"advis(?:e|or|er|ing)|see\s+the|please|transfer\s+(?:course\w*|students?)|may\s+also\s+be\s+satisfied|"
                  r"in\s+order\s+to\s+declare|planners?|website|petition|substitut\w*|test[\s-]?out|exam\s+credit|"
                  r"AP\s+(?:credit|score)|placement)\b")
# Remarks even when they name courses: the DC sentence every major repeats,
# notes, substitutions, articulation tables, preferences, when a course is taken.
ALWAYS_NOTE = re.compile(r"(?i)^note:|students\s+of\s+every\s+major\s+must\s+satisfy|"
                         r"will\s+satisfy\s+this\s+requirement\s+as\s+(?:it\s+is|they\s+are)\s+inclusive|"
                         r"\bC-ID\b|->|\b(?:is|are)\s+(?:strongly\s+)?preferred\b|substitute|"
                         r"no\s+honors\s+version|must\s+be\s+completed\s+in\s+the\s+summer|"
                         r"\brequires\s+(?:completion|concurrent\s+enrollment)\b")


def plain_text(fragment):
    text = re.sub(r"<br\s*/?>", " ", fragment or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r" ([,;.:)])", r"\1", text).replace("( ", "(")


# ---------------------------------------------------------------------------
# 1. The page as blocks of rows
# ---------------------------------------------------------------------------

def program_title(page):
    """("Computer Science B.S.", "BS")."""
    title = plain_text((re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) or [None, ""])[1])
    for words, short in DEGREES.items():
        if title.endswith(words):
            return title, short
    for words, short in DEGREES.items():
        if re.search(r"(?<![\w.])" + re.escape(words) + r"(?![\w])", title):
            return title, short
    return title, ""


def page_blocks(page):
    """[(block name, part of the page)] for each h2 after "Information and
    Policies"; blocks with no course table (policies) are left out."""
    heads = [(m.start(), plain_text(m.group(1))) for m in re.finditer(r"<h2[^>]*>(.*?)</h2>", page, re.S)]
    blocks = []
    for i, (start, name) in enumerate(heads):
        if name == "Information and Policies":
            continue
        end = heads[i + 1][0] if i + 1 < len(heads) else len(page)
        part = page[start:end]
        # (The planners and anything after them are not requirements.)
        planners = re.search(r"<h[23][^>]*>\s*(?:<[^>]+>\s*)*(?:Planners|Sample\s+Planners?)\b", part[5:])
        if planners:
            part = part[:planners.start() + 5]
        if "<td" in part or re.search(r"<h[3-5][^>]*>\s*(?:<[^>]+>\s*)*(?:Course\s+)?Requirements", part) \
                or re.fullmatch(r"(?:Course\s+)?Requirements", name):
            blocks.append((name, part))
    return blocks


def rows_of(part):
    """The block's rows, in order: headings, course rows, option rows
    ("Either these courses"), separators ("OR"), paragraphs and list items."""
    rows = []
    pattern = r"<(h[3-6])[^>]*>(.*?)</\1>|<tr[^>]*>(.*?)</tr>|<p[^>]*>(.*?)</p>|<li[^>]*>(.*?)</li>"
    for m in re.finditer(pattern, part, re.S):
        if m.group(1):
            text = plain_text(m.group(2))
            if text:
                rows.append({"kind": "heading", "level": int(m.group(1)[1]), "text": text})
        elif m.group(3) is not None:
            cells = [plain_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", m.group(3), re.S)]
            if not cells:
                continue
            first, title = cells[0], (cells[1] if len(cells) > 1 else "")
            units = cells[2] if len(cells) > 2 else ""
            codes = re.findall(CODE, first)
            if codes and re.fullmatch(r"(?:%s)(?:\s*/\s*(?:%s))*\s*\^?" % (CODE, CODE), first):
                rows.append({"kind": "course", "codes": codes, "title": title, "units": units})
            elif not first and re.match(r"(?i)^(?:either|or)\b|^(?:one|either\s+one)\s+of\s+these", title):
                rows.append({"kind": "option", "text": title})
            elif not first and title in ("OR", "AND"):
                rows.append({"kind": "separator", "text": title})
            elif first or title:
                rows.append({"kind": "text", "text": (first + " " + title).strip(), "tag": "tr"})
        elif m.group(4) is not None:
            text = plain_text(m.group(4))
            # (A paragraph that holds list items is read through them.)
            if text and "<li" not in m.group(4):
                rows.append({"kind": "text", "text": text, "tag": "p"})
        else:
            inner = m.group(5)
            if re.search(r"<li", inner):
                inner = re.split(r"<ul|<ol", inner)[0]
            text = plain_text(inner)
            if text:
                rows.append({"kind": "text", "text": text, "tag": "li"})
    return rows


# ---------------------------------------------------------------------------
# 2. Words that say a choice
# ---------------------------------------------------------------------------

def count_of(word):
    word = word.lower()
    return int(word) if word.isdigit() else NUMBER_WORDS.get(word)


def choice_of(text):
    """The choice a heading or paragraph states, or None:
        "All of the following courses:", "Take the following course:"   -> {"type": "all"}
        "Plus one of the following options:", "Either of the following" -> {"type": "choose", "count": 1}
        "Two of the following", "Choose three courses from the list"    -> {"type": "choose", "count": N}
        "10 credits from the following"                                 -> {"type": "units", "units": 10}"""
    text = text.strip().rstrip(":. ")
    # ("One course in each of the following subfields": one from each, so every group below.)
    if re.match(r"(?i)^(?:plus\s+)?(?:one|a)\s+course\s+(?:in|from)\s+each\s+of\s+the\s+following\b", text):
        return {"type": "all"}
    words = r"(?:plus\s+|and\s+|also\s+)?(?:choose|select|complete|take|students\s+must\s+(?:take|complete))?\s*"
    if re.match(r"(?i)^" + words + r"(?:all\s+(?:of\s+)?|each\s+of\s+)?the\s+following\b", text) or \
            re.match(r"(?i)^" + words + r"all\s+of\s+the\s+following\b", text):
        return {"type": "all"}
    found = re.match(r"(?i)^" + words + r"(?:any\s+)?(?:at\s+least\s+)?(\d+|a|an|one|either|two|three|four|five|six|seven|eight|nine|ten)"
                     r"(?:\s+additional)?(?:\s+[\w-]+){0,3}?\s+(?:credits?|units?)\s+(?:of|from)\b", text)
    if found and count_of(found.group(1)):
        return {"type": "units", "units": count_of(found.group(1))}
    found = re.match(r"(?i)^" + words + r"(?:any\s+)?(?:at\s+least\s+)?(a|an|one|either|two|three|four|five|six|seven|eight|nine|ten|\d+)"
                     r"(?:\s+(?:additional|more|other|[\w-]+)){0,3}?(?:\s+(?:courses?|options?|sequences?|series|tracks?|classes|pairs?))?"
                     r"\s+(?:of|from)\s+(?:the\s+following|these|this\s+list|the\s+list)\b", text)
    if found and count_of(found.group(1)):
        return {"type": "choose", "count": count_of(found.group(1))}
    if re.match(r"(?i)^" + words + r"either\s+of\s+the\s+following\b", text):
        return {"type": "choose", "count": 1}
    return None


LIST_BELOW = r"(?:the\s+following|the\s+list(?:\s+below)?|those\s+listed\s+below|this\s+list|the\s+options\s+below)"


def choice_in_sentence(text):
    """The choice a longer paragraph states about the list after it, or None:
    "... is satisfied by completing an additional course from the following
    options." -> choose 1; "Four courses must be completed from the list
    below." -> choose 4; "... take all of the following" -> all."""
    if not re.search(r"(?i)\b" + LIST_BELOW, text):
        return None
    if re.search(r"(?i)\b(?:all|each)\s+of\s+the\s+following\b", text):
        return {"type": "all"}
    found = re.search(r"(?i)\b(\d+)\s+credits\s+(?:\w+\s+){0,3}?(?:from|of)\s+(?:one\s+of\s+)?" + LIST_BELOW, text)
    if found:
        return {"type": "units", "units": int(found.group(1))}
    found = re.search(r"(?i)\b(one|two|three|four|five|six|seven|eight|nine|ten|\d+|an?)\s+(?:additional\s+|more\s+)?"
                      r"(?:[\w-]+\s+){0,3}?(?:courses?|options?|classes|capstone\s+courses?)?\s*"
                      r"(?:(?:must|may|can)\s+be\s+(?:completed|taken|chosen|selected)\s+)?(?:from|of)\s+(?:one\s+of\s+)?" + LIST_BELOW, text)
    if found and count_of(found.group(1)):
        return {"type": "choose", "count": count_of(found.group(1))}
    return None


def is_phrase_only(text):
    """Is the heading only a choice phrase ("Plus one of the following courses:"),
    with no name of its own?"""
    rest = re.sub(r"(?i)^.*?\bthe\s+following(?:\s+(?:courses?|options?|course\s+series|series|sequences?))?\s*:?\s*", "", text, count=1)
    return choice_of(text) is not None and not rest.strip()


# ---------------------------------------------------------------------------
# 3. Rows -> groups
# ---------------------------------------------------------------------------

class Group:
    """A heading (or a paragraph that says a choice) and what's under it."""

    def __init__(self, level, label=None, choice=None, notes=None):
        self.level = level
        self.label = label
        self.choice = choice
        self.items = []          # courses, groups, text, and "OR" marks
        self.options = None      # [[node, ...], ...] for "Either these courses / or these courses"
        self.option_kinds = []
        self.notes = [notes] if notes else []
        self.count_hint = None   # "(2 Courses)" in the heading

    def add(self, node):
        if self.options is not None:
            self.options[-1].append(node)
        else:
            self.items.append(node)


TWINS = {}


def twins_of(catalog):
    """Cross-listed codes the catalog shows only under the other department's
    number ("LGST 140E" is ENVS 140): {twin: catalog code}."""
    twins = {}
    for code, course in catalog.items():
        for twin in course.get("cross_listed") or []:
            if twin not in catalog:
                twins.setdefault(twin, code)
    return twins


def is_graduate(code):
    return rows.number_of(code) >= 200


def course_choice(codes, catalog, title=""):
    """A table row: one course, or "ENVS 130B /LGST 130B" (one of the two).
    Graduate courses (200 and up) can't be planned here: left out (None when
    the row has nothing else)."""
    nodes = []
    for code in codes:
        code = TWINS.get(code, code)
        if is_graduate(code):
            continue
        node = rows.course_node(code, catalog, title)
        if node not in nodes:
            nodes.append(node)
    if not nodes:
        return None
    return nodes[0] if len(nodes) == 1 else {"type": "choose", "count": 1, "items": nodes}


def heading_group(row):
    text = row["text"]
    choice = choice_of(text)
    label = None if is_phrase_only(text) else text
    if choice is None:
        # ("One additional course from THREE of the subfields listed below", "One upper-division
        # course outside of psychology:", "Two electives:") a count of courses over the rows below.
        found = re.search(r"(?i)\bfrom\s+(\w+)\s+of\s+the\b", text) or \
            re.match(r"(?i)^(?:plus\s+)?(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+(?:additional\s+|more\s+)?"
                     r"(?:[\w-]+\s+){0,4}?(?:courses?|classes|electives?)\b", text)
        # ("One course in each of the following subfields" is one from each: every group below.)
        if re.search(r"(?i)\b(?:in|from)\s+each\b", text):
            choice = {"type": "all"}
        elif found and count_of(found.group(1)):
            choice = {"type": "choose", "count": count_of(found.group(1))}
    group = Group(row["level"], label, choice)
    hint = re.search(r"\((\w+)\s+(?:upper-division\s+|lower-division\s+)?(?:courses?|classes)\b", text, re.I)
    if hint and count_of(hint.group(1)):
        group.count_hint = count_of(hint.group(1))
    return group


def groups_of(rows, catalog, where, prose):
    """The rows of one section as a tree of Groups (the section's own group
    at the top)."""
    top = Group(0)
    stack = [top]
    phrase = None           # a group a paragraph opened ("One of the following:")
    for position, row in enumerate(rows):
        following = rows[position + 1] if position + 1 < len(rows) else {"kind": "end"}
        kind = row["kind"]
        if kind == "heading":
            while len(stack) > 1 and stack[-1].level >= row["level"]:
                stack.pop()
            group = heading_group(row)
            stack[-1].add(group)
            stack.append(group)
            phrase = None
            continue
        here = phrase or stack[-1]
        if kind == "course":
            made = course_choice(row["codes"], catalog, row["title"])
            if made:
                here.add(made)
        elif kind == "option":
            if here.options is None or re.match(r"(?i)^either\b", row["text"]):
                if here.options:
                    # (A second "Either ..." starts another choice in the same group.)
                    here.items.append(("options", here.options, here.option_kinds))
                here.options, here.option_kinds = [[]], []
            elif here.options[-1]:
                here.options.append([])
            if not here.options[-1] or len(here.option_kinds) < len(here.options):
                here.option_kinds.append("one" if re.search(r"(?i)one\s+of\s+these", row["text"]) else "all")
        elif kind == "separator":
            if row["text"] == "OR":
                here.add("OR")
        else:
            text = row["text"]
            choice = choice_of(text) if len(text) < 160 else None
            if choice and (is_phrase_only(text) or text.rstrip().endswith(":")):
                group = Group(99, None, choice)
                stack[-1].add(group)
                phrase = group
            elif choice_in_sentence(text) and following["kind"] in ("course", "option"):
                # ("... completing an additional course from the following options." and a table.)
                group = Group(99, None, choice_in_sentence(text), notes=text)
                stack[-1].add(group)
                phrase = group
            elif choice_in_sentence(text) and following["kind"] == "heading" and stack[-1].choice is None \
                    and not stack[-1].items:
                # ("Four courses must be completed from the list below." over a heading and its lists.)
                stack[-1].choice = choice_in_sentence(text)
                stack[-1].notes.append(text)
            elif (NOTE.search(text) and not re.search(CODE, text)) or ALWAYS_NOTE.search(text):
                here.notes.append(text)
            else:
                text_id = "%s | %s | %s" % (where[0], where[1], text)
                prose.append({"text_id": text_id, "text": text})
                here.add({"type": "text", "text": text, "text_id": text_id})
    return top


def node_of(group):
    """A Group as a requirement node."""
    items = []
    pending_or = False
    for item in group.items:
        if isinstance(item, tuple):
            made = options_node(item[1], item[2])
        elif isinstance(item, Group):
            made = node_of(item)
        elif item == "OR":
            pending_or = True
            continue
        else:
            made = item
        if made is None:
            continue
        if pending_or and items:
            # ("A" / OR / "B": either one.)
            before = items.pop()
            if before.get("type") == "choose" and before.get("count") == 1 and before.get("_or"):
                before["items"].append(made)
                made = before
            else:
                made = {"type": "choose", "count": 1, "items": [before, made], "_or": True}
        pending_or = False
        items.append(made)
    if group.options:
        made = options_node(group.options, group.option_kinds)
        if made:
            items.append(made)
    for item in items:
        item.pop("_or", None)
    choice = group.choice
    if choice is None and group.count_hint and items and all(i.get("type") == "course" for i in davis_courses(items)):
        choice = {"type": "choose", "count": group.count_hint}
        items = davis_courses(items)
    if choice is None:
        choice = {"type": "all"}
    if not items and not group.notes:
        return None
    if choice["type"] == "all" and len(items) == 1 and not group.label and not group.notes:
        return items[0]
    items = flattened(items, choice)
    if choice["type"] in ("choose", "units") and len(items) == 1 and items[0].get("type") == "all" and items[0].get("items"):
        # (A choice over one list: the choice is over the list's items.)
        inner = items[0]
        items = inner["items"]
        if inner.get("label") and not group.label:
            group.label = inner["label"]
        if inner.get("notes"):
            group.notes.append(inner["notes"])
    node = dict(choice, items=items)
    if choice["type"] == "choose" and choice["count"] >= len(items) and items and \
            all(i.get("type") == "course" for i in items):
        node = {"type": "all", "items": items}
    if group.label:
        node["label"] = group.label
    if group.notes:
        node["notes"] = " ".join(group.notes)
    return node


def flattened(items, choice):
    """Wrappers with no name of their own are taken apart: an unnamed "all"
    inside an "all" gives its items to it; a choice of one with one item is
    that item."""
    out = []
    for item in items:
        while item.get("type") == "choose" and item.get("count") == 1 and len(item.get("items") or []) == 1 \
                and not item.get("label") and not item.get("notes"):
            item = item["items"][0]
        if choice["type"] == "all" and item.get("type") == "all" and not item.get("label") and not item.get("notes"):
            out.extend(item["items"])
        else:
            out.append(item)
    return out


def codes_in(node):
    if node.get("type") == "course":
        return {node["code"]}
    return set().union(*[codes_in(i) for i in node.get("items") or []]) if node.get("items") else set()


def without_lists_named_twice(node):
    """A sentence translated into a choice ("Four of these:", "Complete two
    courses from the following list") names the courses of the rows right
    after it, which the converter also read as required. Those rows (courses,
    or groups of them, every course of which the choice names) go: they are
    the choice's own list."""
    items = node.get("items")
    if not items:
        return node
    kept = []
    choice = None
    for item in items:
        if item.pop("_translated", False) and item.get("type") in ("choose", "units"):
            choice = codes_in(item)
            kept.append(item)
            continue
        codes = codes_in(item)
        if choice and codes and codes <= choice and not item.get("_translated"):
            continue
        choice = None
        kept.append(item)
    node["items"] = kept
    for item in kept:
        without_lists_named_twice(item)
    return node


def davis_courses(items):
    """The courses in a list of nodes, flattened (for "(2 Courses)" headings
    over lists split by region)."""
    out = []
    for item in items:
        if item.get("type") == "course":
            if item not in out:
                out.append(item)
        elif "items" in item:
            for c in davis_courses(item["items"]):
                if c not in out:
                    out.append(c)
        else:
            out.append(item)
    return out


def options_node(options, kinds):
    """ "Either these courses ... or this course ...": one option of several."""
    made = []
    for i, option in enumerate(options):
        option = [node_of(o) if isinstance(o, Group) else o for o in option if o != "OR"]
        option = [o for o in option if o is not None]
        if not option:
            continue
        if kinds[i:i + 1] == ["one"]:
            made.append(option[0] if len(option) == 1 else {"type": "choose", "count": 1, "items": option})
        else:
            made.append(option[0] if len(option) == 1 else {"type": "all", "items": option})
    if not made:
        return None
    return made[0] if len(made) == 1 else {"type": "choose", "count": 1, "items": made}


# ---------------------------------------------------------------------------
# 4. Blocks -> sections
# ---------------------------------------------------------------------------

def with_shared_groups(node, apart=()):
    """The same for a DC or comprehensive group inside a section
    ("Disciplinary Communication (DC) Requirement" under Electrical
    Engineering's "Course Requirements"), but not for the groups labeled as
    in `apart` (a hand fix's not_shared "groups")."""
    if node.get("label") in apart:
        return
    if SHARED_SECTIONS.search(node.get("label") or "") and node.get("type") != "course":
        node["may_share"] = True
    for item in node.get("items") or []:
        with_shared_groups(item, apart)


def with_or_headings(node):
    """A group headed "Or ..." ("Either six courses in the regular track" /
    "Or three courses in the Spanish for Heritage Speakers track", "Or a
    thesis") is another way to meet the item before it: the two (or more)
    become a choice of one."""
    if not node or not node.get("items"):
        return node
    items, joined = [], set()
    for item in node["items"]:
        item = with_or_headings(item)
        if re.match(r"Or\b", item.get("label") or "") and items:
            if id(items[-1]) in joined:
                items[-1]["items"].append(item)
            else:
                items[-1] = {"type": "choose", "count": 1, "items": [items[-1], item]}
                joined.add(id(items[-1]))
        else:
            items.append(item)
    node["items"] = items
    return node


def sections_of(rows, catalog, display, prose):
    """A block's sections: the highest headings under the wrappers."""
    rows = [r for r in rows if not (r["kind"] == "heading" and r["text"].lower().rstrip(":") in WRAPPERS)]
    levels = [r["level"] for r in rows if r["kind"] == "heading" and not is_phrase_only(r["text"])]
    top_level = min(levels) if levels else None
    sections, narrative = [], []
    current_name, current_rows = None, []

    def close():
        if current_name is None:
            # (Rows before the first section: courses make a section; words are the narrative.)
            if any(r["kind"] in ("course", "option") for r in current_rows) or \
                    any(r["kind"] == "heading" for r in current_rows):
                finish("Requirements", current_rows)
            else:
                narrative.extend(r["text"] for r in current_rows if r["kind"] == "text")
        else:
            finish(current_name, current_rows)

    def finish(name, part):
        if NOT_SECTIONS.search(name):
            narrative.extend(r["text"] for r in part if r["kind"] == "text")
            return
        top = groups_of(part, catalog, (display, name), prose)
        node = with_or_headings(node_of(top))
        if node is None:
            return
        if node.get("type") not in ("all", "choose", "units") or node.get("label"):
            node = {"type": "all", "items": [node]}
        sections.append({"name": name, "requirement": node})

    for row in rows:
        if row["kind"] == "heading" and row["level"] == top_level and not is_phrase_only(row["text"]):
            close()
            current_name, current_rows = row["text"], []
        else:
            current_rows.append(row)
    close()
    # (Two sections with one name: the second gets a number.)
    seen = {}
    for section in sections:
        seen[section["name"]] = seen.get(section["name"], 0) + 1
        if seen[section["name"]] > 1:
            section["name"] = "%s (%d)" % (section["name"], seen[section["name"]])
    return sections, narrative


# ---------------------------------------------------------------------------
# 5. Programs
# ---------------------------------------------------------------------------

def main():
    sys.stdout.reconfigure(errors="replace")
    with open(COURSES, encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    with open(PAGES, encoding="utf-8") as f:
        urls = json.load(f)["programs"]
    hand = {}
    if os.path.exists(TRANSLATED):
        with open(TRANSLATED, encoding="utf-8") as f:
            hand = json.load(f)
        # (Marks the choices made from sentences, for without_lists_named_twice.)
        for entry in hand.values():
            if entry["node"].get("type") in ("choose", "units"):
                entry["node"]["_translated"] = True
    unfixed = "--unfixed" in sys.argv
    output_dir = UNFIXED_DIR if unfixed else OUTPUT_DIR
    choices = {}
    if os.path.exists(SECTION_CHOICES) and not unfixed:
        with open(SECTION_CHOICES, encoding="utf-8") as f:
            choices = json.load(f)["programs"]
    with_section_choices = edits.with_section_choices
    with open(WHOLE_COURSES, encoding="utf-8") as f:
        whole = {} if unfixed else json.load(f)["programs"]
    with open(PREREQS, encoding="utf-8") as f:
        prereqs = json.load(f)
    requires = {c["code"]: c.get("requires") for c in prereqs["courses"]}
    TWINS.update(twins_of(catalog))

    os.makedirs(output_dir, exist_ok=True)
    for old in os.listdir(output_dir):
        if old.endswith(".json"):
            os.remove(os.path.join(output_dir, old))

    index, prose, misses, skipped = [], [], [], []
    for name in sorted(os.listdir(RAW_DIR)):
        stem = name[:-len(".html")]
        with open(os.path.join(RAW_DIR, name), encoding="utf-8") as f:
            page = f.read()
        title, degree = program_title(page)
        if not degree:
            skipped.append("%s (%s)" % (stem, title))
            continue
        blocks = page_blocks(page)
        if not blocks:
            skipped.append("%s (no requirements)" % stem)
            continue
        kind = "minor" if degree == "Minor" else "major"
        department = stem.split("__")[0].replace("-", " ").title()
        for block_name, part in blocks:
            several = len(blocks) > 1
            display = "%s (%s)" % (title, block_name) if several else title
            program_id = stem + ("__" + shared.file_name(block_name)[:-5] if several else "")
            sections, narrative = sections_of(rows_of(part), catalog, display, prose)
            result = {
                "id": program_id, "name": display, "type": degree, "kind": kind,
                "departments": [department], "catalog_year": CATALOG_YEAR,
                "source": urls.get(stem, ""), "narrative": narrative, "sections": sections,
            }
            file_stem = shared.file_name(display)[:-5]
            kept = []
            for section in result["sections"]:
                requirement = without_lists_named_twice(
                    rows.with_translations(section["requirement"], catalog, hand, misses))
                if requirement.get("type") == "note":
                    result["narrative"].append(requirement["text"])
                elif requirement.get("type") != "drop":
                    kept.append(dict(section, requirement=requirement))
            result["sections"] = kept
            rows.with_replacements(result, choices.get(file_stem), catalog)
            with_section_choices(result, choices.get(file_stem), catalog)
            # (The campus-wide Disciplinary Communication and senior comprehensive
            # requirements are met by courses that also count in the major:
            # CSE 115A is a DC course and an upper-division elective.)
            # (Unless the page says the DC course counts for nothing else, as
            # Games B.A.'s does: a hand fix's "not_shared" then turns this off,
            # in the "sections" it names or, if it names none, in the whole program.
            # "groups" names DC or comprehensive groups inside a section that don't
            # share, where the section's other such groups do: Computer Engineering's
            # DC group, beside its capstone group.)
            not_shared = (choices.get(file_stem) or {}).get("not_shared")
            apart = set((not_shared or {}).get("groups") or [])
            for section in result["sections"]:
                if not_shared and section["name"] in not_shared.get("sections", [section["name"]]):
                    continue
                if SHARED_SECTIONS.search(section["name"]):
                    section["requirement"]["may_share"] = True
                with_shared_groups(section["requirement"], apart)
            kept = []
            for section in result["sections"]:
                requirement = section["requirement"]
                if "items" in requirement and not requirement["items"]:
                    if requirement.get("notes"):
                        result["narrative"].append(requirement["notes"])
                    continue
                rows.without_text_only_choices({"items": [requirement]})
                requirement = without_single_option_choices(requirement)
                section["requirement"] = requirement
                rows.without_text_ids(requirement)
                kept.append(section)
            result["sections"] = kept
            if not result["sections"]:
                skipped.append("%s (no sections)" % display)
                continue
            page_words = " ".join(row["text"] for row in rows_of(part) if "text" in row)
            with_whole_courses(result, whole.pop(file_stem, None), page_words, catalog, requires)
            result["courses"] = shared.course_summary(result)
            statuses = [c["status"] for c in result["courses"]]
            entry = {
                "id": program_id, "name": display, "kind": kind, "department": department,
                "file": file_stem + ".json", "source": result["source"], "structured": True,
                "courses": len(statuses), "inactive": statuses.count("inactive"), "unresolved": 0,
            }
            index.append(entry)
            with open(os.path.join(output_dir, entry["file"]), "w", encoding="utf-8") as f:
                json.dump(result, f, indent=1, ensure_ascii=False)

    if whole:
        raise ValueError("%s names programs that aren't on the pages: %s" % (WHOLE_COURSES, sorted(whole)))
    if not unfixed:
        with open(PROSE_OUT, "w", encoding="utf-8") as f:
            json.dump(misses, f, indent=1, ensure_ascii=False)
    index.sort(key=lambda e: e["name"])
    with open(os.path.join(output_dir, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"catalog_year": CATALOG_YEAR, "majors": index}, f, indent=1, ensure_ascii=False)
    for kind in ("major", "minor"):
        print("%ss written: %d" % (kind.capitalize(), sum(1 for e in index if e["kind"] == kind)))
    print("Courses referenced: %d; inactive %d" % (sum(e["courses"] for e in index), sum(e["inactive"] for e in index)))
    print("Text rows: %d, %d not yet translated (%s)" % (len(prose), len(misses), PROSE_OUT))
    print("Left out: %s" % skipped)


if __name__ == "__main__":
    main()
