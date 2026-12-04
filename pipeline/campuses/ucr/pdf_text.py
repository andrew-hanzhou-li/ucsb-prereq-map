"""
pdf_text.py (UC Riverside): the catalog PDF's text, one column after another.

    python pipeline/campuses/ucr/pdf_text.py

Reads   data/ucr/raw/catalog.pdf
Writes  data/ucr/raw/columns.txt    each page as "=== page N" and then its
                                    columns' text, left to right

Why: the catalog is set in two or three columns, and pdftotext's own
reading order sometimes jumps at a page end (the rest of CHN 118 came after
CHN 115 and the next page's number). Here each page is cut at its gutters,
the strips between columns where (almost) no word sits, and each column is
read top to bottom.
"""

import os
import sys

import pdfplumber

PDF = os.path.join("data", "ucr", "raw", "catalog.pdf")
OUTPUT = os.path.join("data", "ucr", "raw", "columns.txt")
MARGIN = 30          # gutters are looked for inside the page, not at its edges
GUTTER_WIDTH = 6     # a gap at least this wide between columns
SPANNING_SHARE = 0.03  # a gutter may be crossed by a few words (a wide heading)
# Most pages are three columns cut near these x positions. A page whose
# text starts unevenly (a text box pasted into the third column, set a
# little to the left; a list indented in the first) may show no clean
# gutter there, or a false one inside a column; it is still cut here when
# few words cross these lines.
STANDARD_EDGES = (206, 392)
STANDARD_SLACK = 12  # the gutter may sit this far either side
SECTIONS_FROM = 111  # the colleges' and departments' sections; before them, tables and front matter


def column_edges(page, words):
    """The x positions where the page splits into columns."""
    width = int(page.width)
    cover = [0] * (width + 1)
    for word in words:
        for x in range(max(0, int(word["x0"])), min(width, int(word["x1"])) + 1):
            cover[x] += 1
    allowed = max(1, int(len(words) * SPANNING_SHARE))
    left = min((int(w["x0"]) for w in words), default=0)
    right = max((int(w["x1"]) for w in words), default=width)
    edges, start = [], None
    for x in range(max(left, MARGIN), min(right, width - MARGIN)):
        empty = cover[x] <= allowed
        if empty and start is None:
            start = x
        elif not empty and start is not None:
            if x - start >= GUTTER_WIDTH:
                edges.append((start + x) / 2)
            start = None
    # A column has to hold real text: a "gutter" next to a sliver isn't one.
    kept = []
    bounds = [0] + edges + [page.width]
    for i, edge in enumerate(edges):
        before = [w for w in words if bounds[i] <= w["x0"] < edge]
        after = [w for w in words if edge <= w["x0"] < bounds[i + 2]]
        if len(before) >= 40 and len(after) >= 40:
            kept.append(edge)
    return kept


def crossing(words, x):
    """How many words run across the line at x."""
    return sum(1 for w in words if w["x0"] < x < w["x1"])


def standard_edges(page, words):
    """The usual three-column cut, placed in the emptiest spot near each
    standard edge; None when the page isn't set that way."""
    allowed = max(1, int(len(words) * SPANNING_SHARE))
    edges = []
    for standard in STANDARD_EDGES:
        best = min(range(standard - STANDARD_SLACK, standard + STANDARD_SLACK + 1), key=lambda x: crossing(words, x))
        if crossing(words, best) > allowed:
            return None
        edges.append(best)
    bounds = [0] + edges + [page.width]
    for a, b in zip(bounds, bounds[1:]):
        if sum(1 for w in words if a <= w["x0"] < b) < 40:
            return None
    return edges


def main():
    # (old_catalogs.py runs this on an earlier year's PDF: pdf_text.py <pdf> <output> <first section page>.)
    source, output, sections_from = (sys.argv[1], sys.argv[2], int(sys.argv[3])) if len(sys.argv) > 3 else (PDF, OUTPUT, SECTIONS_FROM)
    pdf = pdfplumber.open(source)
    with open(output, "w", encoding="utf-8") as out:
        for number, page in enumerate(pdf.pages, start=1):
            words = page.extract_words(return_chars=True)
            edges = (number >= sections_from and standard_edges(page, words)) or column_edges(page, words)
            x0, top, x1, bottom = page.bbox
            bounds = [x0] + edges + [x1]
            out.write("=== page %d (%d columns)\n" % (number, len(bounds) - 1))
            for a, b in zip(bounds, bounds[1:]):
                # Whole words go to the column they start in: a line that runs a
                # little into the gutter keeps its last word ("least", not "lea").
                mine = {(c["x0"], c["top"]) for w in words if a <= w["x0"] < b for c in w["chars"]}
                column = page.filter(lambda o, mine=mine, a=a, b=b: o.get("object_type") != "char" or (o["x0"], o["top"]) in mine
                                     or (not o["text"].strip() and a <= o["x0"] < b))
                text = column.extract_text() or ""
                out.write(text.rstrip() + "\n\n")
            if number % 50 == 0:
                print("  page", number, file=sys.stderr)
    print("Wrote", output)


if __name__ == "__main__":
    main()
