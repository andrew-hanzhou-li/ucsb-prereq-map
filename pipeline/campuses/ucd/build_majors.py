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
        data/ucd/other_codes.json             the other codes the pages give a course, and old ones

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
from convert import edits, rows as shared_rows   # noqa: E402  (pipeline/convert/: code shared by several campuses)
from convert.rows import REPLACED, course_node, with_replacements, with_translations, without_doubles, without_text_ids, without_text_only_choices   # noqa: E402  (pipeline/convert/)

RAW_DIR = os.path.join("data", "ucd", "raw", "programs")
PAGES = os.path.join("data", "ucd", "raw", "pages.json")
COURSES = os.path.join("data", "ucd", "raw_courses.json")
TRANSLATED = os.path.join("data", "ucd", "majors_translated.json")
SECTION_CHOICES = os.path.join("data", "ucd", "section_choices.json")
PROSE_OUT = os.path.join("data", "ucd", "majors_prose.json")
OTHER_CODES = os.path.join("data", "ucd", "other_codes.json")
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
    pattern = r'<h([2-6])[^>]*>(.*?)</h\1>|<table class="sc_courselist".*?</table>|<p\b[^>]*>(.*?)</p>|<[uo]l\b[^>]*>(.*?)</[uo]l>'
    for match in re.finditer(pattern, tab, re.S):
        if match.group(1):
            parts.append(("heading", int(match.group(1)), plain_text(match.group(2))))
        elif match.group(3) is not None:
            text = plain_text(match.group(3))
            if text:
                parts.append(("paragraph", text))
        elif match.group(4) is not None:
            # (A bulleted list, "Successful completion of the minor requires the
            # following:" then "No more than one course can be counted towards
            # both the student's major and the minor": one paragraph with the
            # sentence it follows.)
            items = [plain_text(i).rstrip(" .;") for i in re.findall(r"<li\b[^>]*>(.*?)</li>", match.group(4), re.S)]
            text = "; ".join(i for i in items if i)
            if not text:
                continue
            if parts and parts[-1][0] == "paragraph" and parts[-1][1].endswith(":"):
                parts[-1] = ("paragraph", parts[-1][1] + " " + text + ".")
            else:
                parts.append(("paragraph", text + "."))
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
            if current:
                REPLACED.update((s + " " + match.group(2), codes[-1]) for s in subjects if s != subject)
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

    def add_text(block, words, units=""):
        """Words: a text node, kept for a hand translation (by its words and where it is)."""
        node = {"type": "text", "text": words,
                "text_id": "%s | %s | %s" % (where, state["section"] or "", words)}
        if units:
            node["printed"] = units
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
            if state["group"].choice and row["units"]:
                state["group"].choice["printed"] = row["units"]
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
        if kind in ("or", "course"):
            node = courses_of_cell(text, catalog, row["title"])
            if node and row["units"]:
                node["printed"] = row["units"]
            if node and kind == "or":
                block.alternative_to_last(node)
            elif node:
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
            if row["units"]:
                choice["printed"] = row["units"]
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
        add_text(block, plain, row["units"])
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
# 5. Units
# ---------------------------------------------------------------------------

def units_range(text):
    """"4" -> (4, 4), "1-5" -> (1, 5); None without a number."""
    found = re.match(r"^\s*(\d+(?:\.\d+)?)(?:\s*[-–]\s*(\d+(?:\.\d+)?))?\s*$", str(text or ""))
    if not found:
        return None
    low, high = float(found.group(1)), float(found.group(2) or found.group(1))
    return (int(low) if low == int(low) else low, int(high) if high == int(high) else high)


def with_printed_units(node, catalog):
    """The page prints the units beside a row ("Select any five upper division
    courses: 20", "MAT 192 Internship: 3"), and an internship or a special
    study can be taken for one unit. So where the row's courses could come to
    fewer units than printed:
      - a choice gets the printed units as its unit minimum ("min_units");
      - a required course is that many units of it.
    A course the page itself names with fewer units is enough: "Choose one: 4"
    over a list with a 3-unit course asks for 3. In "any upper division course"
    ("printed_for": "any") that holds for a whole course only, not for a
    seminar of one or two units; and in "any six: 22-24" the page has already
    counted the smaller ones. "exact": the page says "one 4-unit course"."""
    if "items" in node:
        node["items"] = [with_printed_units(i, catalog) for i in node["items"]]
    printed_for = node.pop("printed_for", "named")
    named = printed_for == "named"
    printed = units_range(node.pop("printed", ""))
    if not printed or not printed[0]:
        return node
    wanted = printed[0]

    def least(item):
        """(The fewest units an option can have, the fewest the page means.)"""
        if item.get("type") == "course":
            units = units_range((catalog.get(item["code"]) or {}).get("units"))
            return (units[0], units[1]) if units else None
        parts = [least(i) for i in item.get("items") or []]
        if not parts or None in parts:
            return None
        if item["type"] == "all":
            return (sum(p[0] for p in parts), sum(p[1] for p in parts))
        if item["type"] == "choose":
            count = item.get("count", 1)
            return (sum(sorted(p[0] for p in parts)[:count]), sum(sorted(p[1] for p in parts)[:count]))
        return None

    if node["type"] == "course":
        units = units_range((catalog.get(node["code"]) or {}).get("units"))
        if units and units[0] < wanted <= units[1]:
            kept = {k: node.pop(k) for k in ("label", "notes", "optional") if k in node}
            return dict({"type": "units", "units": wanted, "items": [node]}, **kept)
        return node
    if node["type"] == "choose" and not node.get("min_units"):
        # (Only where the options are courses, or a few together: in "choose one
        # of these four programs of study: 20" the options have their own rules.)
        plain = all(i.get("type") == "course" or all(c.get("type") == "course" for c in i.get("items") or [])
                    for i in node["items"])
        fewest = [f for f in (least(i) for i in node["items"]) if f]
        count = node.get("count", 1)
        if plain and len(fewest) >= count:
            whole = sorted(f[1] for f in fewest if named or f[1] >= 3)
            asked = wanted
            if printed_for != "exact" and (named or printed[0] == printed[1]) and len(whole) >= count:
                asked = min(wanted, sum(whole[:count]))
            if sum(sorted(f[0] for f in fewest)[:count]) < asked:
                node["min_units"] = asked
    return node


def with_units_by_hand(result, spec):
    """The printed units of rules written by hand (section_choices.json,
    "units"): {"section", "with": a course directly in the rule, "count" (when
    the course is in several), "units", "why"}; "only": the units are for that
    course, not for the whole choice ("CHE 199, for a minimum 3 units");
    "enough": smaller courses of a "one of" that the page names, so each is
    enough by itself (NAS 050, one unit, under "Choose one: 4"); "exact": no
    smaller course is enough ("one 4-unit course")."""
    for fix in (spec or {}).get("units") or []:
        found = []

        def look(node):
            items = node.get("items") or []
            if node["type"] == "choose" and node.get("count") == fix.get("count", node.get("count")) and \
                    any(i.get("code") == fix["with"] for i in items):
                found.extend([i for i in items if i.get("code") == fix["with"]] if fix.get("only") else [node])
            elif node["type"] != "choose":
                found.extend(i for i in items if i.get("code") == fix["with"] and "count" not in fix)
            for item in items:
                look(item)

        for section in result["sections"]:
            if section["name"] == fix["section"]:
                look({"type": "all", "items": [section["requirement"]]})
        if not found:
            print("WARNING: %s: no rule with %s in %r" % (result["name"], fix["with"], fix["section"]))
        for node in found:
            if fix.get("enough"):
                small = [i for i in node["items"] if i.get("code") in fix["enough"]]
                words = [i for i in node["items"] if i["type"] == "text"]
                rest = {"type": "choose", "count": 1, "items": [i for i in node["items"] if i not in small + words]}
                node["items"] = [rest] + small + words
                node = rest
            node.update(printed=str(fix["units"]), printed_for="exact" if fix.get("exact") else "any")
        if found and fix.get("why"):
            result.setdefault("overrides_applied", []).append(fix["why"])


# ---------------------------------------------------------------------------
# 6. Hand translations and corrections
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 7. Programs
# ---------------------------------------------------------------------------

def with_one_of_limits(node):
    """In a list counted in units every course counts ("Choose 9 or more
    units"), so a row "Choose one: PLS 120 or STA 100" inside it would count
    both: a limit keeps it to one (to N for "choose N"). Only where the row's
    options are single courses."""
    for item in node.get("items") or []:
        with_one_of_limits(item)
    if node.get("type") != "units":
        return node
    for item in node["items"]:
        if item.get("type") == "choose" and all(i.get("type") == "course" for i in item["items"]):
            codes = [i["code"] for i in item["items"]]
            limit = {"most": item.get("count", 1), "codes": codes}
            # (One course under two codes, "GEL 192 or EPS 192", counts once already.)
            courses = {one_course(c) for c in codes}
            if len(courses) > limit["most"] and limit not in node.get("limits", []):
                node.setdefault("limits", []).append(limit)
    return node


def page_replacements(narrative, catalog):
    """The page's own sentences "PLS/PLB 102 & PLB/EVE 108 are replaced by
    PLS/EVE/PLB 127": {old code: the current course}."""
    found = {}
    for text in narrative:
        for match in re.finditer(r"([A-Z][A-Z/0-9 ,&]+?)\s+(?:are |is )?replaced by\s+([A-Z]{2,4}(?:/[A-Z]{2,4})*)\s+(\d{3}[A-Z]*)", text):
            current = [c for c in (s + " " + match.group(3) for s in match.group(2).split("/")) if c in catalog]
            if not current:
                continue
            for subjects, number in re.findall(r"([A-Z]{2,4}(?:/[A-Z]{2,4})*)\s+(\d{3}[A-Z]*)", match.group(1)):
                for subject in subjects.split("/"):
                    found[subject + " " + number] = current[0]
    return found


def with_page_replacements(node, replaced):
    """Where a list offers a course the page says was replaced, it offers the
    course that replaced it too (the old one stays, not offered now)."""
    for item in node.get("items") or []:
        with_page_replacements(item, replaced)
    if node.get("type") not in ("choose", "units"):
        return node
    have = {i.get("code") for i in node["items"]}
    for i, item in reversed(list(enumerate(node["items"]))):
        current = replaced.get(item.get("code"))
        if current and current not in have:
            node["items"].insert(i + 1, {"type": "course", "code": current, "status": "active"})
            have.add(current)
    return node


TOPIC_ONLY = re.compile(r"topics? only|^topic:|^when (?:course covers|topic is)", re.I)


def topic_conditions(parts):
    """The page's words on which offerings of a course count, in its row's
    title: "ECN 190 Topics in Economics (selected topics only)", "MUS 198
    (Topic: Mariachi Ensemble only)": {code: the words}."""
    found = {}
    for part in parts:
        if part[0] != "row" or part[1]["kind"] not in ("course", "or"):
            continue
        row = part[1]
        for words in re.findall(r"\(([^()]*)\)", (row.get("title") or "") + " " + row["text"]):
            words = words.strip().rstrip(".")
            if not TOPIC_ONLY.search(words):
                continue
            for subjects, number in re.findall(r"\b([A-Z]{2,4}(?:/[A-Z]{2,4})*) (\d{3}[A-Z]*)\b", row["text"]):
                for subject in subjects.split("/"):
                    found[subject + " " + number] = words[0].upper() + words[1:]
    return found


def with_topic_notes(node, conditions):
    """A list offering such a course says so in its notes ("ECN 190: selected
    topics only."): the site counts any offering."""
    for item in node.get("items") or []:
        with_topic_notes(item, conditions)
    if node.get("type") not in ("choose", "units"):
        return node
    for item in node["items"]:
        words = conditions.get(item.get("code"))
        sentence = "%s: %s." % (item.get("code"), words)
        if words and sentence.lower() not in (node.get("notes") or "").lower():
            node["notes"] = ((node.get("notes") or "") + " " + sentence).strip()
    return node


def one_course(code):
    """A name for the course a code is: the same for an old code and the one
    that took its place, and for the codes of one row ("GEL/ESP/EPS 150A")."""
    seen, todo = {code}, [code]
    while todo:
        here = todo.pop()
        for a, b in REPLACED:
            for other in ((b,) if a == here else (a,) if b == here else ()):
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
    return min(seen)


def with_page_codes(node):
    """A retired code stays as the page writes it where the page also names the
    course that took its place in the same list: "MMG 102 or MIC 102" is MMG
    102, or MIC 102 (inactive), not MMG 102 twice. A student who took MIC 102
    counts it there; the two are one course (other_codes.json), so it counts
    once. A retired code by itself still becomes the current course, which
    can be planned. Takes out the "page_code" marks of course_node()."""
    if node.get("type") in ("choose", "units"):
        courses = list(courses_under(node))
        codes = [c["code"] for c in courses]
        for course in courses:
            if course.get("page_code") and codes.count(course["code"]) > 1:
                codes.remove(course["code"])
                course["code"], course["status"] = course["page_code"], "inactive"
    node.pop("page_code", None)
    for item in node.get("items") or []:
        with_page_codes(item)
    return node


def courses_under(node):
    for item in node.get("items") or []:
        if item.get("type") == "course":
            yield item
        yield from courses_under(item)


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




def main():
    sys.stdout.reconfigure(errors="replace")
    shared_rows.MARK_PAGE_CODES = True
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
    with_section_choices = edits.with_section_choices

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
        with_units_by_hand(result, choices.get(file_stem))
        replaced = page_replacements(result["narrative"], catalog)
        conditions = topic_conditions(parts)
        kept = []
        for section in result["sections"]:
            requirement = with_topic_notes(with_page_replacements(section["requirement"], replaced), conditions)
            if "items" in requirement and not requirement["items"]:
                # (A section left with only notes: they go to the program's notes.)
                if requirement.get("notes"):
                    result["narrative"].append(requirement["notes"])
                continue
            requirement = section["requirement"] = with_printed_units(with_one_of_limits(without_doubles(with_page_codes(requirement))), catalog)
            without_text_only_choices({"items": [requirement]})
            without_text_ids(requirement)
            kept.append(section)
        result["sections"] = kept
        result["narrative"] = list(dict.fromkeys(result["narrative"]))      # (a footnote under several tables: once)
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
    with open(OTHER_CODES, "w", encoding="utf-8") as f:
        json.dump({"about": "Codes that the program pages give one course ('GEL/ESP/EPS 150A'), and old codes with the course that "
                            "took their place. Written by build_majors.py; the site counts a course under any of them (same_courses.py).",
                   "pairs": sorted(REPLACED)}, f, indent=1, ensure_ascii=False)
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
