"""
build_majors.py (UC Davis): one file per bachelor's degree and minor.

    python pipeline/campuses/ucd/build_majors.py

Reads   data/ucd/raw/programs/*.html          (from fetch.py)
        data/ucd/raw_courses.json             (from extract.py)
        data/ucd/majors_translated.json       hand translations of text rows (optional)
        data/ucd/section_choices.json         hand corrections, by program (optional)
Writes  data/ucd/programs/<name>.json         e.g. computer-science-bs.json
        data/ucd/programs/index.json
        data/ucd/majors_prose.json            text rows still to translate

Davis's catalog (CourseLeaf) shows a program's requirements as tables of
rows, on the page's "Requirements" tab:

    Preparatory Subject Matter              a section ("areaheader")
      Mathematics                           a group in it ("areasubheader")
        MAT 021A   Calculus      4          a course: required
        Choose one:              3-4        a choice over the indented rows below it
          MAT 022A
          or MAT 067                        "or": another way to take the row above
        BIO 001 & 001L                      courses taken together
        OR                                  the rows before and after are alternatives
        Choose 8 units:                     at least 8 units of the rows below it
        Passing the Upper Division ...      words: kept as text, to translate
        ... Subtotal / Total Units          left out

A page with emphases (or tracks, options, specializations) has one table per
emphasis under its own heading; those become one section, "Emphasis (choose
one)", with a labeled group for each.

Only the major's own requirements are read: the university and college
requirements are on other pages. Individual majors have no fixed
requirements and are left out.
"""

import html
import json
import os
import re
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

import build_majors as shared   # noqa: E402  (pipeline/build_majors.py: file names, summaries)

RAW_DIR = os.path.join("data", "ucd", "raw", "programs")
PAGES = os.path.join("data", "ucd", "raw", "pages.json")
COURSES = os.path.join("data", "ucd", "raw_courses.json")
TRANSLATED = os.path.join("data", "ucd", "majors_translated.json")
SECTION_CHOICES = os.path.join("data", "ucd", "section_choices.json")
PROSE_OUT = os.path.join("data", "ucd", "majors_prose.json")
OUTPUT_DIR = os.path.join("data", "ucd", "programs")
CATALOG_YEAR = "2026-27"

DEGREE_SHORT = {"Bachelor of Arts": "AB", "Bachelor of Science": "BS", "Minor": "Minor"}
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
CODE = re.compile(r"\b([A-Z]{2,4}) (\d{3}[A-Z]{0,3})\b")


# ---------------------------------------------------------------------------
# 1. The page: headings, paragraphs and table rows, in order
# ---------------------------------------------------------------------------

def plain_text(fragment):
    text = re.sub(r"<br\s*/?>", " ", fragment or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def requirements_tab(page):
    """The HTML of the page's Requirements tab ("" if it has none)."""
    start = page.find('id="requirementstextcontainer"')
    if start < 0:
        return ""
    end = page.find('<div id="', start + 30)
    return page[start:end if end > 0 else len(page)]


def page_parts(tab):
    """The tab as a list of parts, in order:
    ("heading", level, text), ("paragraph", text), ("row", row)."""
    parts = []
    pattern = r'<h([2-6])[^>]*>(.*?)</h\1>|<table class="sc_courselist".*?</table>|<p\b[^>]*>(.*?)</p>'
    for match in re.finditer(pattern, tab, re.S):
        if match.group(1):
            parts.append(("heading", int(match.group(1)), plain_text(match.group(2))))
        elif match.group(3) is not None:
            text = plain_text(match.group(3))
            if text:
                parts.append(("paragraph", text))
        else:
            parts.append(("table",))
            for row in table_rows(match.group(0)):
                parts.append(("row", row))
    return parts


def table_rows(table):
    """Each visible row: {"kind", "indent", "code", "text", "units"}.
    kind: "header", "subheader", "or", "comment", "course", "total"."""
    rows = []
    for classes, cells_html in re.findall(r'<tr class="([^"]*)"[^>]*>(.*?)</tr>', table, re.S):
        if "hidden" in classes.split():
            continue
        indent = "blockindent" in cells_html
        cells = [plain_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", cells_html, re.S)]
        if not cells:
            continue
        first = cells[0]
        units = cells[-1] if len(cells) > 1 and re.match(r"^[\d.\-– ]+$", cells[-1]) else ""
        comment = "courselistcomment" in cells_html
        if "listsum" in classes or re.search(r"(?i)\bsubtotal$|^total units$", first):
            kind = "total"
        elif "areaheader" in classes:
            kind = "header"
        elif "areasubheader" in classes:
            kind = "subheader"
        elif "orclass" in classes:
            kind = "or"
        elif comment or not CODE.search(first) and not re.match(r"^[A-Z]{2,4}(?:/[A-Z]{2,4})* \d{3}", first):
            kind = "comment"
        else:
            kind = "course"
        rows.append({"kind": kind, "indent": indent, "text": first,
                     "title": cells[1] if len(cells) > 1 and cells[1] != units else "", "units": units})
    return rows


# ---------------------------------------------------------------------------
# 2. One row -> a requirement node
# ---------------------------------------------------------------------------

def course_node(code, catalog, title=""):
    """A course; a code the catalog no longer has is replaced by the course
    that took its place, if one did (GEL 108 -> EPS 108)."""
    if code not in catalog:
        code = successor(code, title, catalog) or code
    return {"type": "course", "code": code, "status": "active" if code in catalog else "inactive"}


def successor(code, title, catalog):
    """The current course that replaced a retired code: the one course with
    the same number and the same title as the program lists, or else the one
    course with the same number whose notes name the old code ("Not open for
    credit to students who have taken GEL 108"). Subjects were renamed
    (GEL -> EPS, LDA -> LED, WMS -> GSW) and split (HIN -> HND, URD)."""
    number = code.split(" ", 1)[1]
    same_number = [c for c in catalog if c.split(" ", 1)[1] == number]
    # (Titles carry the catalog's notes: "The Earth (Discontinued for fall 2026) **".)
    title = re.sub(r"\([^()]*discontinued[^()]*\)|\*+", " ", title or "", flags=re.I)
    wanted = re.sub(r"\W+", " ", title).strip().lower()
    by_title = [c for c in same_number if wanted and re.sub(r"\W+", " ", catalog[c]["title"]).strip().lower() == wanted]
    if len(by_title) == 1:
        return by_title[0]
    named = [c for c in same_number if re.search(r"\b" + re.escape(code) + r"\b",
                                                  catalog[c]["comments"] + " " + catalog[c]["description"])]
    if len(named) == 1:
        return named[0]
    return None


def courses_of_cell(text, catalog, title=""):
    """A course cell -> a node:
        "MAT 021A"                     one course
        "MAT/BIS 027A"                 one course, cross-listed (the first subject's code)
        "BIO 001 & 001L"               both
        "MAT 021A& MAT 021B& MAT 021C" all three
    Returns None if the cell holds no course."""
    text = re.sub(r"^or\s+", "", text.strip())
    codes, subject = [], None
    for piece in re.split(r"\s*&\s*", text):
        piece = piece.strip()
        match = re.match(r"^([A-Z]{2,4}(?:/[A-Z]{2,4})*) (\d{3}[A-Z]{0,3})\b", piece)
        if match:
            # ("GEL/ESP/EPS 150A": cross-listed; the first subject the catalog still has.)
            subjects = match.group(1).split("/")
            current = [s for s in subjects if s + " " + match.group(2) in catalog]
            subject = (current or subjects)[0]
            codes.append(subject + " " + match.group(2))
            continue
        number = re.match(r"^(\d{3}[A-Z]{0,3})\b", piece)
        if number and subject:
            codes.append(subject + " " + number.group(1))
    if not codes:
        return None
    if len(codes) == 1:
        return course_node(codes[0], catalog, title)
    titles = re.split(r"\s+and\s+", title) if len(re.split(r"\s+and\s+", title)) == len(codes) else [""] * len(codes)
    return {"type": "all", "items": [course_node(c, catalog, t) for c, t in zip(codes, titles)]}


def without_footnote(text):
    """"Choose a series: 1" -> "Choose a series:" (the catalog's footnote marks)."""
    return re.sub(r"(:)\s*\d+(?:\s*,\s*\d+)*$", r"\1", text.strip())


def count_of(word):
    word = word.lower()
    return NUMBER_WORDS.get(word) or (int(word) if word.isdigit() else None)


COUNT_WORD = r"(a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d+)"


def choice_of(text):
    """A "Choose ..." (or "Select", "Complete", "Take") row -> {"type":
    "choose", "count"} or {"type": "units", "units"}, with "series": True for
    a choice of series, "each": True for "one in each of the following", and
    "notes" for the row's other words. None if the row isn't a choice the
    converter can count (it names courses itself, says "each area", "a
    maximum", "one category", ...): those wait for a hand translation."""
    text = without_footnote(text)
    # ("Lower Division Composition/Writing; choose one; a grade of C- or better": the choice part.)
    found = re.search(r"(?i)(?:^|;\s*)(?:choose|select|complete|take)\b\s*(.*)$", text)
    if not found or CODE.search(text):
        return None
    rest = found.group(1).strip().rstrip(":.").strip()
    if re.match(r"(?i)^all\b", rest):
        return {"type": "all"}
    each = re.match(r"(?i)^" + COUNT_WORD + r"\s+(?:[\w-]+\s+){0,3}?(?:in|from)\s+each\s+"
                    r"(?:of\s+the\s+following|area|category|group)\b", rest)
    if each:
        return {"type": "choose", "count": count_of(each.group(1)), "each": True}
    # ("Choose one course from five of the following group options": five
    # of the groups below, one course from each.)
    from_groups = re.match(r"(?i)^" + COUNT_WORD + r"\s+courses?\s+from\s+(?:each\s+of\s+)?" + COUNT_WORD +
                           r"\s+of\s+the\s+following\s+(?:group|area|categor)", rest)
    if from_groups:
        return {"type": "choose", "count": count_of(from_groups.group(2)),
                "per_group": count_of(from_groups.group(1)), "notes": text}
    if re.search(r"(?i)\beach\b|\bmaximum\b|\bone\s+(?:category|area|group|field)\b|\bno\s+more\s+than\b|"
                 r"\bhours?\b|\bto\s+complete\b|\bnot\s+(?:used|otherwise)\b", rest):
        return None
    rest = re.sub(r"(?i)^(?:at\s+least|a\s+minimum\s+of|a\s+total\s+of|any|an?\s+additional|additional)\s+", "", rest)
    number = re.match(r"(?i)^" + COUNT_WORD + r"(?:\s*(?:-|to|or)\s*\d+)?(?:\s+or\s+more)?\b\s*(.*)$", rest)
    if not number:
        return None
    count, after = count_of(number.group(1)), number.group(2).strip(" ,;")
    if not count:
        return None
    total = re.search(r"(?i)\b(?:total(?:ing)?\s+(?:of\s+)?(?:at\s+least\s+)?|a\s+minimum\s+of\s+)(\d+)(?:\s*-\s*\d+)?\s*units?\b", after)
    if re.match(r"(?i)^(?:additional\s+|upper[\s-]+division\s+|lower[\s-]+division\s+)*units?\b", after):
        choice = {"type": "units", "units": count}
    elif total and re.search(r"(?i)\bor\s+more\b|\bany\s+combination\b", text):
        # ("Choose one or more below in any combination for a total of 3 units": units.)
        choice = {"type": "units", "units": int(total.group(1))}
    elif re.search(r"(?i)\bseries\b", after) and count == 1:
        choice = {"type": "choose", "count": 1, "series": True}
    else:
        choice = {"type": "choose", "count": count}
        if total:
            choice["min_units"] = int(total.group(1))
    if re.search(r"[A-Za-z]{3}", re.sub(r"(?i)\b(?:of\s+)?(?:the\s+)?(?:following|below|courses?|units?|from|list|series)\b", "", after)):
        choice["notes"] = text
    return choice


LABEL = re.compile(r"^(?![a-z])(?:[^.;]{1,70}?)(?::)?$")


def is_label(text):
    """A short line naming the rows below it ("Statistics", "(a)", "Area 4:
    Interdisciplinary", "Approved Laboratory Courses:"): not a rule."""
    return bool(LABEL.match(text)) and len(text.split()) <= 8 and not CODE.search(text)


def is_advice(text):
    return bool(re.match(r"(?i)^(?:recommended|suggested|highly\s+recommended|strongly\s+recommended)\b|.*\bnot\s+required\b", text))


def series_of(items):
    """Single courses in a choice of series, grouped into their series:
    MAT 017A, MAT 017B, MAT 017C, MAT 019A, ... -> (MAT 017A & B & C), (MAT 019A & ...).
    Items already grouped ("CHE 002A & CHE 002B") stay as they are."""
    grouped, by_base = [], {}
    for item in items:
        if item["type"] != "course":
            grouped.append(item)
            continue
        base = re.sub(r"[A-Z]+$", "", item["code"])
        if base in by_base:
            by_base[base]["items"].append(item)
        else:
            group = {"type": "all", "items": [item]}
            by_base[base] = group
            grouped.append(group)
    return [g["items"][0] if g["type"] == "all" and len(g["items"]) == 1 else g for g in grouped]


# ---------------------------------------------------------------------------
# 3. Rows -> sections
# ---------------------------------------------------------------------------

class Block:
    """A list of items being built: a group (rows under a subheader) or a
    choice (rows under a "Choose" row). "OR" rows split it into segments."""

    def __init__(self, label=None, choice=None, indent=False, until_comment=False):
        self.label = label
        self.choice = choice            # None for a group: every item is needed
        self.indent = indent
        self.until_comment = until_comment   # (a labeled list: ends at the next comment row)
        self.source = None                   # the "Choose ..." row's words
        self.segments = [[]]
        self.notes = []

    def add(self, item):
        self.segments[-1].append(item)

    def alternative_to_last(self, item):
        """"or X": X is another way to take the item just added."""
        segment = self.segments[-1]
        if not segment:
            segment.append(item)
            return
        last = segment[-1]
        if last["type"] == "choose" and last.get("from_or"):
            last["items"].append(item)
        else:
            segment[-1] = {"type": "choose", "count": 1, "items": [last, item], "from_or": True}

    def new_segment(self):
        if self.segments[-1]:
            self.segments.append([])

    def items(self):
        return [i for s in self.segments for i in s]

    def node(self):
        """The finished node, or None if the block is empty."""
        segments = [s for s in self.segments if s]
        if not segments:
            return None
        if self.choice:
            items = [i for s in segments for i in s]
            if self.choice.get("series"):
                items = series_of(items)
            node = {k: v for k, v in self.choice.items() if k not in ("series", "each", "per_group")}
            node["items"] = items
            if self.notes:
                node["notes"] = " ".join([node.get("notes", "")] + self.notes).strip()
                self.notes = []
        elif len(segments) > 1:
            # Rows split by "OR" outside a choice: one segment or another.
            node = {"type": "choose", "count": 1,
                    "items": [s[0] if len(s) == 1 else {"type": "all", "items": s} for s in segments]}
        else:
            node = {"type": "all", "items": segments[0]}
        if self.label:
            node["label"] = self.label
        if self.notes:
            node["notes"] = " ".join(self.notes)
        return node


def cleaned(node):
    """Drop the converter's own marks; an "all" of one item is the item."""
    if node is None:
        return None
    node.pop("from_or", None)
    if "items" in node:
        node["items"] = [c for c in (cleaned(i) for i in node["items"]) if c is not None]
        if not node["items"]:
            return None
        if node["type"] == "all" and len(node["items"]) == 1 and not node.get("label"):
            return node["items"][0]
    return node


def group_of(text):
    """A subheader -> a group. One that says its own choice ("Numerical
    Methods Requirement; choose one:") is that choice, under the words
    before it."""
    choice = choice_of(text)
    if choice is None or choice.get("each") or choice.get("per_group") or choice["type"] == "all":
        return Block(label=text)
    label = re.split(r"(?i)\s*;\s*(?:choose|select|complete|take)\b", text)[0].strip(" :;")
    choice = dict(choice)
    if choice.get("notes") == without_footnote(text):
        # (Keep the rest of the words, "a grade of C- or better is required", as notes.)
        rest = re.split(r"(?i)\s*;\s*(?:choose|select|complete|take)\b[^;]*;?\s*", text, maxsplit=1)
        choice["notes"] = rest[1].strip(" :") if len(rest) > 1 and rest[1].strip(" :") else None
        if not choice["notes"]:
            choice.pop("notes")
    return Block(label=label or text, choice=choice)


def sections_of(rows, catalog, prose, where):
    """The rows of one table -> [{"name", "requirement"}]."""
    sections = []
    # ("parent": a choice whose options are the indented groups below it,
    # "outer": the group that choice is in.)
    state = {"section": None, "groups": [], "group": None, "choice": None, "each": None,
             "each_indented": False, "each_from": None, "parent": None, "outer": None}

    def add_text(block, words):
        """Words: a text node, kept for a hand translation (by its words and where it is)."""
        node = {"type": "text", "text": words,
                "text_id": "%s | %s | %s" % (where, state["section"] or "", words)}
        prose.append(node)
        block.add(node)

    def close_choice():
        choice = state["choice"]
        state["choice"] = None
        if choice is not None:
            node = choice.node()
            if node is not None:
                target().add(node)
            elif choice.source:
                # ("Choose a minimum of seven courses, ..." with no rows under it: words.)
                add_text(target(), choice.source)

    def target():
        if state["group"] is None:
            state["group"] = Block()
        return state["group"]

    def close_group():
        close_choice()
        group = state["group"]
        state["group"] = None
        if group is not None:
            node = group.node()
            if node is not None:
                if state["each"] and group.label and group is not state["each_from"]:
                    # ("Choose one in each of the following five areas": this group is one of them.)
                    node = {"type": "choose", "count": state["each"], "label": group.label,
                            "items": node["items"] if node["type"] == "all" else [node]}
                parent = state["parent"]
                if parent is not None:
                    # (One of the indented groups a choice is made from.)
                    per_group = parent.choice.get("per_group")
                    if per_group and node["type"] == "all":
                        node["type"], node["count"] = "choose", per_group
                    parent.add(node)
                else:
                    state["groups"].append(node)

    def close_parent():
        """The end of a choice made of indented groups: the choice goes into
        the group it was in."""
        parent = state["parent"]
        if parent is None:
            return
        close_group()
        state["parent"] = None
        state["group"] = state["outer"]
        state["outer"] = None
        node = parent.node()
        if node is not None:
            target().add(node)

    def close_section():
        close_parent()
        close_group()
        groups = [g for g in (cleaned(g) for g in state["groups"]) if g is not None]
        state["groups"] = []
        state["each"] = None
        if groups:
            requirement = groups[0] if len(groups) == 1 and not groups[0].get("label") else {"type": "all", "items": groups}
            sections.append({"name": state["section"] or "Requirements", "requirement": requirement})

    for row in rows:
        kind, text = row["kind"], row["text"]
        if kind == "total":
            continue
        if kind == "header":
            close_section()
            state["section"] = text
            continue
        if state["parent"] is not None and not row["indent"]:
            close_parent()
        if kind == "subheader":
            open_choice = state["choice"]
            if row["indent"] and state["parent"] is None and open_choice is not None and \
                    open_choice.choice and not open_choice.until_comment and \
                    all(i["type"] == "text" for i in open_choice.items()):
                # ("Choose a series:" over indented groups: each group is one option.)
                state["choice"] = None
                state["parent"] = open_choice
                state["outer"] = state["group"]
                state["group"] = None
            else:
                close_group()
            if row["indent"] and state["each"]:
                state["each_indented"] = True
            elif not row["indent"] and state["each_indented"]:
                # (The indented areas of "one in each of the following" have ended.)
                state["each"], state["each_indented"] = None, False
            state["group"] = group_of(text)
            continue
        # A row not indented ends a choice made of indented rows (a labeled
        # list ends at the next comment instead).
        open_block = state["choice"]
        if open_block is not None and kind != "or":
            if open_block.until_comment and kind == "comment":
                close_choice()
            elif not open_block.until_comment and not row["indent"]:
                close_choice()
        block = state["choice"] if state["choice"] is not None else target()
        if kind == "or":
            node = courses_of_cell(text, catalog, row["title"])
            if node:
                block.alternative_to_last(node)
            continue
        if kind == "course":
            node = courses_of_cell(text, catalog, row["title"])
            if node:
                block.add(node)
            continue
        # Comments.
        plain = without_footnote(text)
        if re.match(r"(?i)^or$", plain):
            block.new_segment()
            continue
        if re.match(r"(?i)^(?:and|&)$", plain):
            continue
        choice = choice_of(plain)
        if choice:
            close_choice()
            if choice.get("each"):
                # (It applies to the groups after this row, not the one it is in.)
                state["each"], state["each_from"] = choice["count"], state["group"]
                continue
            state["choice"] = Block(choice=choice, indent=row["indent"])
            state["choice"].source = plain
            continue
        if is_advice(plain):
            # ("Recommended, not required:" the rows below are advice.)
            close_choice()
            state["choice"] = Block(label=plain.rstrip(":"), choice={"type": "all", "optional": True},
                                    indent=row["indent"], until_comment=True)
            continue
        if is_label(plain):
            if state["choice"] is not None:
                block.notes.append(plain)     # (a heading inside a choice: its items stay in the choice)
            else:
                close_choice()
                state["choice"] = Block(label=plain.rstrip(":"), choice={"type": "all"},
                                        indent=row["indent"], until_comment=True)
            continue
        add_text(block, plain)
    close_section()
    return sections


# ---------------------------------------------------------------------------
# 4. Pages with emphases
# ---------------------------------------------------------------------------

OPTION_WORDS = re.compile(r"(?i)\b(?:emphasis|emphases|track|option|specialization|concentration|plan\s+\d+|"
                          r"plan\s+[ivx]+|area\s+of\s+study|field\s+of\s+concentration)\b")
SKIPPED_HEADINGS = re.compile(r"(?i)^(?:recommended|suggested|completing\s+more|exceptions|major\s+gpa)\b")


def option_sections(parts, catalog, prose, where):
    """The page's parts -> sections. Tables under headings that name an
    emphasis (or track, option, ...) become one choice of emphases."""
    blocks, heading, rows = [], None, None
    for part in parts:
        if part[0] == "heading":
            heading = part[2]
        elif part[0] == "table":
            rows = []
            blocks.append((heading, rows))
        elif part[0] == "row" and rows is not None:
            rows.append(part[1])
    sections, options = [], []
    for heading, rows in blocks:
        if heading and SKIPPED_HEADINGS.match(heading):
            continue
        made = sections_of(rows, catalog, prose, where + (" | " + heading if heading else ""))
        if heading and OPTION_WORDS.search(heading):
            options.append((heading, made))
        else:
            sections.extend(made)
    if len(options) == 1:
        # (One heading alone isn't a choice: its sections are the program's.)
        sections.extend(options[0][1])
    elif options:
        groups = []
        for heading, made in options:
            items = [dict(s["requirement"], label=s["requirement"].get("label") or s["name"]) for s in made]
            groups.append({"type": "all", "label": heading, "items": items})
        word = OPTION_WORDS.search(options[0][0]).group(0).title()
        word = {"Emphases": "Emphasis", "Field Of Concentration": "Concentration",
                "Area Of Study": "Area of Study"}.get(word, re.sub(r"\s+(?:\d+|[IVX]+)$", "", word))
        sections.append({"name": "%s (choose one)" % word, "requirement": {"type": "choose", "count": 1, "items": groups}})
    return sections


# ---------------------------------------------------------------------------
# 5. Hand translations and corrections
# ---------------------------------------------------------------------------

def number_of(code):
    found = re.search(r"\d+", code.split(" ", 1)[1])
    return int(found.group(0)) if found else -1


def resolved(node, catalog):
    """A hand translation made ready: each course gets its status, and the
    shorthand items become the courses they stand for:
        {"type": "any", "subject": "PSC", "level": "upper", "except": ["PSC 197T"]}
        {"type": "range", "subject": "MAT", "from": 111, "to": 185}
    (Graduate courses, 200 and up, are never in these lists.)"""
    kind = node.get("type")
    kept = {k: node[k] for k in ("label", "notes", "optional") if node.get(k)}
    if kind == "course":
        # (A hand-written course keeps its label, notes and "optional".)
        return dict(course_node(node["code"], catalog), **kept)
    if kind in ("any", "range"):
        if kind == "any":
            low, high = {"lower": (1, 99), "upper": (100, 199)}.get(node.get("level"), (1, 199))
        else:
            low, high = node.get("from", 0), node.get("to", -1)
        skip = set(node.get("except") or [])
        codes = sorted((c for c, info in catalog.items() if info["subject"] == node.get("subject")
                        and low <= number_of(c) <= high and c not in skip), key=shared.sort_key)
        return dict({"type": "choose", "count": 1, "expanded_from": kind,
                     "items": [course_node(c, catalog) for c in codes]}, **kept)
    out = {k: v for k, v in node.items() if k != "items"}
    if "items" in node:
        items = []
        for item in node["items"]:
            made = resolved(item, catalog)
            # (A course list inside a choice joins that choice.)
            if made.get("expanded_from") and kind in ("choose", "units"):
                items.extend(made["items"])
            else:
                made.pop("expanded_from", None)
                items.append(made)
        out["items"] = items
    out.pop("expanded_from", None)
    return out


def with_translations(node, catalog, hand, misses):
    """Text nodes -> their hand translation (by text_id); the rest stay text.
    A translation can also say the words are a note ("note": kept in the
    parent's notes) or a heading the rows already show ("drop")."""
    if node.get("type") == "text":
        made = hand.get(node.get("text_id"))
        if made:
            if made["node"].get("type") in ("note", "drop"):
                return dict(made["node"], text=node["text"])
            out = resolved(made["node"], catalog)
            if made["node"].get("type") != "text":
                out.setdefault("notes", node["text"])
            return out
        misses.append({"text_id": node.get("text_id"), "text": node["text"]})
        return node
    if "items" in node:
        items, notes = [], []
        for item in (with_translations(i, catalog, hand, misses) for i in node["items"]):
            if item.get("type") == "note":
                notes.append(item["text"])
            elif "items" in item and not item["items"]:
                # (A group left with only notes: its notes move up a level.)
                if item.get("notes"):
                    notes.append(item["notes"])
            elif item.get("type") != "drop":
                items.append(item)
        node["items"] = items
        if notes:
            node["notes"] = " ".join(([node["notes"]] if node.get("notes") else []) + notes)
    return node


def without_text_only_choices(node):
    """A choice whose only options are rules in words ("Choose three upper
    division courses outside of Statistics" over "A list of pre-approved
    courses can be found at ...") can't be counted: it becomes words too."""
    for i, item in enumerate(node.get("items") or []):
        without_text_only_choices(item)
        if item.get("type") in ("choose", "units") and item["items"] and \
                all(c.get("type") == "text" for c in item["items"]):
            words = " ".join([item.get("notes") or ""] + [c["text"] for c in item["items"]]).strip()
            node["items"][i] = {k: v for k, v in {"type": "text", "text": words, "label": item.get("label")}.items() if v}


def without_text_ids(node):
    node.pop("text_id", None)
    for item in node.get("items") or []:
        without_text_ids(item)


# ---------------------------------------------------------------------------
# 6. Programs
# ---------------------------------------------------------------------------

def program_name(page):
    title = re.search(r"<title>(?:General Catalog - )?(.*?)</title>", page, re.S)
    words = plain_text(title.group(1)) if title else ""
    name, _, degree = words.rpartition(", ")
    return name, degree


def department_of(page):
    crumbs = re.findall(r'<li><a href="/departments-programs-degrees/[^/"]+/">(.*?)</a>', page)
    return plain_text(crumbs[-1]) if crumbs else "Other programs"


def narrative_of(parts):
    """The tab's paragraphs (notes the planner shows with the program)."""
    return [p[1] for p in parts if p[0] == "paragraph"][:8]


def labelled_node(node, label):
    """The first node under `node` (itself included) whose label starts with
    `label`; else the first whose label is the start of `label` up to a ";"
    or ":" (a fix written for "Numerical Methods Requirement; choose one:"
    finds the group now labeled "Numerical Methods Requirement")."""
    return _labelled(node, label.strip().lower(), False) or _labelled(node, label.strip().lower(), True)


def _labelled(node, wanted, shorter):
    have = (node.get("label") or "").strip().lower()
    if have and (wanted.startswith(have) and re.match(r"^\s*[;:]", wanted[len(have):] + ";") if shorter
                 else have.startswith(wanted)):
        return node
    for item in node.get("items") or []:
        found = _labelled(item, wanted, shorter)
        if found is not None:
            return found
    return None


def with_replacements(result, spec, catalog):
    """Davis's own hand fixes (data/ucd/section_choices.json, "replace"): a
    section, or a labeled group in it, replaced by a node written by hand
    from the catalog page; "remove" takes a section out (each with "why")."""
    if not spec:
        return
    names = [s["name"] for s in result["sections"]]
    for fix in spec.get("replace") or []:
        section = next((s for s in result["sections"] if s["name"] == fix["section"]), None)
        if section is None and fix.get("new"):
            section = {"name": fix["section"], "requirement": {"type": "all", "items": []}}
            result["sections"].insert(fix.get("position", len(result["sections"])), section)
        if section is None:
            print("WARNING: %s: section %r not found (have %s)" % (result["name"], fix["section"], names))
            continue
        made = resolved(fix["node"], catalog)
        if fix.get("label"):
            node = labelled_node(section["requirement"], fix["label"])
            if node is None and section["requirement"].get("type") == "all":
                # (A group the converter lost: the fix adds it to the section.)
                section["requirement"]["items"].append(dict(made, label=made.get("label") or fix["label"]))
                result.setdefault("overrides_applied", []).append(fix.get("why", ""))
                continue
            if node is None:
                print("WARNING: %s: %r not found in %r" % (result["name"], fix["label"], fix["section"]))
                continue
            label = node.get("label")
            node.clear()
            node.update(made)
            node.setdefault("label", label)
        else:
            section["requirement"] = made
        result.setdefault("overrides_applied", []).append(fix.get("why", ""))
    for name in spec.get("remove") or []:
        if name not in names:
            print("WARNING: %s: section %r not found" % (result["name"], name))
        result["sections"] = [s for s in result["sections"] if s["name"] != name]


def berkeley_corrections():
    """Berkeley's with_section_choices (the same correction format: replace a
    section, edit a labeled group, ...). Loaded by its path: every campus has
    a build_majors module."""
    import importlib.util
    path = os.path.join(PIPELINE, "campuses", "ucb", "build_majors.py")
    spec = importlib.util.spec_from_file_location("ucb_build_majors", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.with_section_choices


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
    choices = {}
    if os.path.exists(SECTION_CHOICES):
        with open(SECTION_CHOICES, encoding="utf-8") as f:
            choices = json.load(f)["programs"]
    with_section_choices = berkeley_corrections()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for old in os.listdir(OUTPUT_DIR):
        if old.endswith(".json"):
            os.remove(os.path.join(OUTPUT_DIR, old))

    index, prose, misses, skipped = [], [], [], []
    for name in sorted(os.listdir(RAW_DIR)):
        stem = name[:-len(".html")]
        with open(os.path.join(RAW_DIR, name), encoding="utf-8") as f:
            page = f.read()
        title, degree = program_name(page)
        if degree not in DEGREE_SHORT:
            skipped.append("%s (%s)" % (stem, degree))
            continue
        parts = page_parts(requirements_tab(page))
        display = "%s - %s" % (title, DEGREE_SHORT[degree])
        sections = option_sections(parts, catalog, prose, display)
        if not sections:
            skipped.append("%s (no requirements)" % stem)
            continue
        kind = "minor" if degree == "Minor" else "major"
        result = {
            "id": stem, "name": display, "type": DEGREE_SHORT[degree], "kind": kind,
            "departments": [department_of(page)], "catalog_year": CATALOG_YEAR,
            "source": urls.get(stem, "") + "#requirementstext",
            "narrative": narrative_of(parts), "sections": sections,
        }
        file_stem = shared.file_name(display)[:-5]
        kept = []
        for section in result["sections"]:
            requirement = with_translations(section["requirement"], catalog, hand, misses)
            # (A section that was only a note goes to the program's notes; one that was
            # only a heading the other sections already show goes.)
            if requirement.get("type") == "note":
                result["narrative"].append(requirement["text"])
            elif requirement.get("type") != "drop":
                kept.append(dict(section, requirement=requirement))
        result["sections"] = kept
        with_replacements(result, choices.get(file_stem), catalog)
        with_section_choices(result, choices.get(file_stem), catalog)
        kept = []
        for section in result["sections"]:
            requirement = section["requirement"]
            if "items" in requirement and not requirement["items"]:
                # (A section left with only notes: they go to the program's notes.)
                if requirement.get("notes"):
                    result["narrative"].append(requirement["notes"])
                continue
            without_text_only_choices({"items": [requirement]})
            without_text_ids(requirement)
            kept.append(section)
        result["sections"] = kept
        result["courses"] = shared.course_summary(result)
        statuses = [c["status"] for c in result["courses"]]
        entry = {
            "id": stem, "name": display, "kind": kind, "department": result["departments"][0],
            "file": file_stem + ".json", "source": result["source"], "structured": True,
            "courses": len(statuses), "inactive": statuses.count("inactive"), "unresolved": 0,
        }
        index.append(entry)
        with open(os.path.join(OUTPUT_DIR, entry["file"]), "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1, ensure_ascii=False)

    with open(PROSE_OUT, "w", encoding="utf-8") as f:
        json.dump(misses, f, indent=1, ensure_ascii=False)
    index.sort(key=lambda e: e["name"])
    with open(os.path.join(OUTPUT_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"catalog_year": CATALOG_YEAR, "majors": index}, f, indent=1, ensure_ascii=False)
    for kind in ("major", "minor"):
        print("%ss written: %d" % (kind.capitalize(), sum(1 for e in index if e["kind"] == kind)))
    print("Courses referenced: %d; inactive %d" % (sum(e["courses"] for e in index), sum(e["inactive"] for e in index)))
    print("Text rows: %d, %d not yet translated (%s)" % (len(prose), len(misses), PROSE_OUT))
    print("Left out: %s" % skipped)


if __name__ == "__main__":
    main()
