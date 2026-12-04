"""
program_text.py (UC Irvine): each program page as a plain outline to translate.

    python pipeline/campuses/uci/program_text.py

Reads   data/uci/raw/programs/*.html      (from fetch.py)
        data/uci/raw/pages.json           each page's address
Writes  data/uci/program_text/<stem>.txt  one outline per program

A program page has tabs. The requirements are in the "Requirements" tab
(some pages add tabs such as "Specializations" or "Emphases"); the overview,
admission, sample program, careers, honors and related-programs tabs are left
out, except the first part of the overview, for context. The outline keeps
the page's order:

    ## Major Requirements                       a heading
    Students must complete ...                  a paragraph
    - item                                      a list item
    [list]                                      a course list (table) begins
    ### Lower-division                          a heading row in the list
    > A. Select one of the following series:    a comment row
      I&C SCI 31 - I&C SCI 32 - I&C SCI 33 | Introduction to Programming ...   a course row
      (two spaces per level of indent)
    or MATH 3A | Introduction to Linear Algebra  an "or" row
    [footnotes] 1. ...                          the list's footnotes

Codes are the catalogue's, from each link's title ("I&C SCI 31"); a number
written without a link ("COMPSCI 103 -189") stays as the page writes it.
"""

import html
import json
import os
import re
import sys

RAW_DIR = os.path.join("data", "uci", "raw", "programs")
PAGES = os.path.join("data", "uci", "raw", "pages.json")
OUT_DIR = os.path.join("data", "uci", "program_text")
SKIPPED_TABS = {"textcontainer", "overviewtextcontainer", "admissiontextcontainer", "sampleprogramtextcontainer",
                "relatedprogramstextcontainer", "careeropportunitiestextcontainer", "honorsprogramtextcontainer",
                "honorstextcontainer", "studyabroadtextcontainer", "advisingtextcontainer",
                "spanishonlyhousingtextcontainer", "practicumtextcontainer"}
OVERVIEW_CHARACTERS = 1500


def plain(fragment):
    """Text without tags; each course link becomes its full code (the link's title)."""
    fragment = re.sub(r'<a [^>]*title="([^"]+)"[^>]*>.*?</a>', lambda m: " " + m.group(1) + " ", fragment, flags=re.S)
    fragment = re.sub(r"<br\s*/?>", " ", fragment)
    text = html.unescape(re.sub(r"<[^>]+>", " ", fragment)).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([.,;:)])", r"\1", text).replace("( ", "(")


def tab(page, name):
    """The inner HTML of one tab (`<div id="name">`), up to the next tab."""
    start = page.find('<div id="%s"' % name)
    if start < 0:
        return ""
    following = [m.start() for m in re.finditer(r'<div id="[a-z]*textcontainer"', page) if m.start() > start]
    end = min(following) if following else page.find("</main>", start)
    return page[start:end if end > 0 else len(page)]


def indent_of(row):
    margin = re.search(r"margin-left:\s*(\d+)px", row)
    return int(margin.group(1)) // 20 if margin else 0


def course_list(table):
    lines = ["[list]"]
    for row in re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S):
        classes = (re.search(r'<tr class="([^"]*)"', row) or [None, ""])[1].split()
        if "plangridyear" in classes or "plangridterm" in classes:
            continue
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if not cells:
            continue
        pad = "  " * indent_of(row)
        if "areaheader" in classes or "areasubheader" in classes:
            lines.append("### " + plain(cells[0]))
        elif "courselistcomment" in row and "codecol" not in row:
            text = plain(cells[0])
            lines.append(pad + ("or" if text.lower() == "or" else "> " + text))
        else:
            code = plain(cells[0])
            code = re.sub(r"\s*-\s*", " - ", code)
            rest = [plain(c) for c in cells[1:] if plain(c)]
            prefix = "or " if "orclass" in classes and not code.lower().startswith("or ") else ""
            lines.append(pad + prefix + " | ".join([code] + rest))
    footnotes = re.search(r'<div class="sc_footnotes">(.*?)</div>\s*</div>', table + "", re.S)
    if footnotes:
        lines.append("[footnotes] " + plain(footnotes.group(1)))
    lines.append("[end of list]")
    return lines


def outline(fragment):
    """The tab's headings, paragraphs, list items and course lists, in order."""
    lines = []
    pattern = re.compile(r'(<table class="sc_courselist".*?</table>(?:\s*<div class="sc_footnotes">.*?</div>\s*</div>)?)'
                         r'|<table\b.*?</table>'
                         r'|<(h[1-6])\b[^>]*>(.*?)</\2>'
                         r'|<(p|li)\b[^>]*>(.*?)</\4>', re.S)
    for match in pattern.finditer(fragment):
        if match.group(1):
            lines.extend(course_list(match.group(1)))
        elif match.group(2):
            text = plain(match.group(3))
            if text:
                lines.append("#" * max(2, int(match.group(2)[1]) - 2) + " " + text)
        elif match.group(4):
            text = plain(match.group(5))
            if text:
                lines.append(("- " if match.group(4) == "li" else "") + text)
    return lines


def main():
    sys.stdout.reconfigure(errors="replace")
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(PAGES, encoding="utf-8") as f:
        urls = {os.path.basename(p["file"]): p["url"] for p in json.load(f) if p.get("file")}
    written = 0
    for name in sorted(os.listdir(RAW_DIR)):
        with open(os.path.join(RAW_DIR, name), encoding="utf-8") as f:
            page = f.read()
        title = plain((re.search(r'<h1 class="page-title">(.*?)</h1>', page, re.S) or [None, name])[1])
        tabs = [t for t in re.findall(r'<div id="([a-z]*textcontainer)"', page) if t not in SKIPPED_TABS]
        lines = ["# " + title, "URL: " + urls.get(name, "")]
        overview = " ".join(l for l in outline(tab(page, "textcontainer")) if not l.startswith("#"))
        if overview:
            lines.append("OVERVIEW (context only): " + overview[:OVERVIEW_CHARACTERS] + (" ..." if len(overview) > OVERVIEW_CHARACTERS else ""))
        if not tabs:            # (one page has everything in its first tab)
            tabs = ["textcontainer"]
        for name_ in tabs:
            lines.append("")
            lines.append("== TAB: %s ==" % name_.replace("textcontainer", ""))
            lines.extend(outline(tab(page, name_)))
        with open(os.path.join(OUT_DIR, name.replace(".html", ".txt")), "w", encoding="utf-8") as out:
            out.write("\n".join(lines) + "\n")
        written += 1
    print("Wrote %d outlines to %s" % (written, OUT_DIR))


if __name__ == "__main__":
    main()
