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


def main():
    pdf = pdfplumber.open(PDF)
    with open(OUTPUT, "w", encoding="utf-8") as out:
        for number, page in enumerate(pdf.pages, start=1):
            words = page.extract_words(return_chars=True)
            edges = column_edges(page, words)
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
    print("Wrote", OUTPUT)


if __name__ == "__main__":
    main()
