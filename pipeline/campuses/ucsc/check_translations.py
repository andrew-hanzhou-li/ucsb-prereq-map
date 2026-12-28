"""
check_translations.py (UC Santa Cruz): checks a file of hand translations of
text rows (see data/ucsc/TRANSLATE.md) before it is merged.

    python pipeline/campuses/ucsc/check_translations.py <file.json> [batch.json]

Each entry must be {"node": {...}} with known node types, course codes that
are in the catalog, known subjects, and counts the items can meet. With a
batch file, it also checks that every text row of the batch has an entry.
Prints the problems; the exit code is 1 when there are any.
"""

import json
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")
TYPES = ("course", "all", "choose", "units", "text", "note", "drop", "any", "range")


def problems_of(entries, catalog, subjects):
    problems = []

    def check(node, where):
        kind = node.get("type")
        if kind not in TYPES:
            problems.append("%s: unknown type %r" % (where, kind))
            return
        if kind == "course":
            code = node.get("code", "")
            if code not in catalog:
                problems.append("%s: %r is not a Santa Cruz course code" % (where, code))
        if kind in ("any", "range"):
            if node.get("subject") not in subjects:
                problems.append("%s: unknown subject %r" % (where, node.get("subject")))
            for code in node.get("except") or []:
                if code not in catalog:
                    problems.append("%s: except %r is not a course code" % (where, code))
            if kind == "range" and not (isinstance(node.get("from"), int) and isinstance(node.get("to"), int)):
                problems.append("%s: a range needs whole numbers from/to" % where)
        if kind == "drop" and not node.get("why"):
            problems.append("%s: a drop needs a why" % where)
        if kind == "text" and not node.get("text"):
            problems.append("%s: a text node needs its text" % where)
        if kind in ("all", "choose", "units"):
            items = node.get("items") or []
            # (An "open" list may name fewer courses than it asks for, or none: the
            # department keeps the list, and the plan holds places for them.)
            if not items and not node.get("open"):
                problems.append("%s: no items" % where)
            if kind == "choose":
                count = node.get("count")
                countable = [i for i in items if i.get("type") != "text"]
                if not isinstance(count, int) or count < 1:
                    problems.append("%s: bad count %r" % (where, count))
                elif count > len(countable) and not node.get("open") and not any(i.get("type") in ("any", "range") for i in items):
                    problems.append("%s: count %d but only %d items to count" % (where, count, len(countable)))
            if kind == "units" and not isinstance(node.get("units"), (int, float)):
                problems.append("%s: bad units %r" % (where, node.get("units")))
            for k, item in enumerate(items):
                if item.get("type") in ("note", "drop"):
                    problems.append("%s.%d: note/drop only at the top of an entry" % (where, k))
                check(item, "%s.%d" % (where, k))

    for text_id, entry in entries.items():
        node = entry.get("node") if isinstance(entry, dict) else None
        if not isinstance(node, dict):
            problems.append("%s: no node" % text_id[-80:])
            continue
        check(node, text_id[-80:])
    return problems


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(os.path.join(ROOT, "data", "ucsc", "raw_courses.json"), encoding="utf-8") as f:
        catalog = {c["code"] for c in json.load(f)["courses"]}
    subjects = {code.split(" ")[0] for code in catalog}
    with open(sys.argv[1], encoding="utf-8") as f:
        entries = json.load(f)
    problems = problems_of(entries, catalog, subjects)
    if len(sys.argv) > 2:
        with open(sys.argv[2], encoding="utf-8") as f:
            wanted = [t["text_id"] for p in json.load(f) for t in p["text_rows"]]
        problems += ["missing: %s" % t[-80:] for t in wanted if t not in entries]
        problems += ["not in the batch: %s" % t[-80:] for t in entries if t not in set(wanted)]
    for problem in problems:
        print(problem)
    print("%d entries, %d problems" % (len(entries), len(problems)))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
