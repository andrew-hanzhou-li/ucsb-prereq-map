"""
check_translations.py (UC Riverside): check a translation file before it is merged.

    python pipeline/campuses/ucr/check_translations.py data/ucr/majors_translated/<file>.json [...]

A translation file holds {"programs": [...]} in the format data/ucr/TRANSLATE.md
describes. Errors (the file can't be used as it is) and warnings (worth a
second look: a code the catalog doesn't list) are printed; the exit status
is 1 when there is an error.
"""

import json
import os
import re
import sys

COURSES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "data", "ucr", "raw_courses.json")
CODE = re.compile(r"^[A-Z]{2,5} \d{1,3}[A-Z]{0,3}$")
TYPES = {"BA", "BS", "BA/BS", "Minor"}
NODE_KEYS = {"type", "items", "count", "units", "text", "code", "label", "notes", "limits", "min_units",
             "optional", "may_share", "subject", "level", "from", "to", "except"}


def number_of(code):
    found = re.search(r"\d+", code.split(" ", 1)[1])
    return int(found.group(0)) if found else -1


class Checker:
    def __init__(self, catalog):
        self.catalog = catalog
        self.topics = {c for c, info in catalog.items() if info.get("topics")}
        self.errors, self.warnings = [], []

    def code(self, code, where):
        if not isinstance(code, str) or not CODE.match(code):
            self.errors.append("%s: %r is not a course code like \"CS 010A\"" % (where, code))
            return
        if number_of(code) >= 200:
            self.errors.append("%s: %s is a graduate course; leave it out" % (where, code))
        elif code not in self.catalog:
            if code[:-1] in self.topics:
                self.warnings.append("%s: %s is a segment of the topics course %s; write %s" % (where, code, code[:-1], code[:-1]))
            else:
                unpadded = re.match(r"^([A-Z]{2,5}) (\d{1,2})([A-Z]{0,3})$", code)
                hint = ""
                if unpadded:
                    padded = "%s %03d%s" % (unpadded.group(1), int(unpadded.group(2)), unpadded.group(3))
                    if padded in self.catalog:
                        hint = " (the catalog writes %s)" % padded
                self.warnings.append("%s: %s is not in the catalog's course list%s" % (where, code, hint))

    def node(self, node, where):
        if isinstance(node, str):
            self.code(node, where)
            return 1
        if not isinstance(node, dict):
            self.errors.append("%s: a node must be a code string or an object, not %r" % (where, node))
            return 1
        extra = set(node) - NODE_KEYS
        if extra:
            self.errors.append("%s: unknown keys %s" % (where, sorted(extra)))
        kind = node.get("type")
        if kind == "course":
            self.code(node.get("code"), where)
            return 1
        if kind == "text":
            if not (node.get("text") or "").strip():
                self.errors.append("%s: a text node needs its words" % where)
            return 1
        if kind == "any":
            if node.get("level") not in ("lower", "upper", None) or not node.get("subject"):
                self.errors.append("%s: \"any\" needs a subject and level lower/upper" % where)
            self.subject(node.get("subject"), where)
            return None
        if kind == "range":
            if not isinstance(node.get("from"), int) or not isinstance(node.get("to"), int) or node["from"] > node["to"]:
                self.errors.append("%s: \"range\" needs whole numbers from <= to" % where)
            self.subject(node.get("subject"), where)
            return None
        if kind not in ("all", "choose", "units"):
            self.errors.append("%s: unknown node type %r" % (where, kind))
            return 1
        items = node.get("items")
        if not isinstance(items, list) or not items:
            self.errors.append("%s: %s needs a non-empty items list" % (where, kind))
            return 1
        size = 0
        for i, item in enumerate(items):
            got = self.node(item, "%s > %s[%d]" % (where, kind, i))
            size = None if got is None or size is None else size + 1
        if kind == "choose":
            count = node.get("count")
            if not isinstance(count, int) or count < 1:
                self.errors.append("%s: choose needs a whole-number count of at least 1" % where)
            elif size is not None and count > size:
                self.errors.append("%s: choose %d of only %d items" % (where, count, size))
            elif size is not None and count == size:
                self.warnings.append("%s: choose %d of %d items is the same as all" % (where, count, size))
        if kind == "units" and not (isinstance(node.get("units"), (int, float)) and node["units"] > 0):
            self.errors.append("%s: units needs a number of units" % where)
        for limit in node.get("limits") or []:
            if not isinstance(limit, dict) or not (("most" in limit) ^ ("least" in limit)) or not limit.get("codes"):
                self.errors.append("%s: a limit is {\"most\" or \"least\": N, \"codes\": [...], \"units\"?: N}" % where)
                continue
            for code in limit["codes"]:
                self.code(code, where + " (limit)")
        return 1

    def subject(self, subject, where):
        if subject and not any(info["subject"] == subject for info in self.catalog.values()):
            self.errors.append("%s: no courses have the subject %r" % (where, subject))

    def program(self, program, ids):
        name = program.get("name") or "?"
        for key in ("id", "name", "type", "kind", "departments", "sections"):
            if key not in program:
                self.errors.append("%s: missing %r" % (name, key))
        if program.get("id") in ids:
            self.errors.append("%s: id %r is used twice" % (name, program.get("id")))
        ids.add(program.get("id"))
        if program.get("id") and not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", program["id"]):
            self.errors.append("%s: id should be lowercase words joined by \"-\"" % name)
        if program.get("type") not in TYPES:
            self.errors.append("%s: type must be one of %s" % (name, sorted(TYPES)))
        if (program.get("type") == "Minor") != (program.get("kind") == "minor"):
            self.errors.append("%s: kind and type disagree" % name)
        if not isinstance(program.get("pages"), list) or not all(isinstance(p, int) for p in program.get("pages") or []):
            self.errors.append("%s: pages must be a list of page numbers" % name)
        if not isinstance(program.get("narrative", []), list):
            self.errors.append("%s: narrative must be a list of strings" % name)
        sections = program.get("sections") or []
        if not sections:
            self.errors.append("%s: no sections" % name)
        for section in sections:
            if not isinstance(section, dict) or not section.get("name") or "requirement" not in section:
                self.errors.append("%s: a section is {\"name\", \"requirement\"}" % name)
                continue
            self.node(section["requirement"], "%s / %s" % (name, section["name"]))


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(COURSES, encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}
    failed = False
    for path in sys.argv[1:]:
        checker = Checker(catalog)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as error:
            print("%s: can't read it: %s" % (path, error))
            failed = True
            continue
        programs = data.get("programs") if isinstance(data, dict) else None
        if not isinstance(programs, list) or not programs:
            print("%s: expected {\"programs\": [...]}" % path)
            failed = True
            continue
        ids = set()
        for program in programs:
            checker.program(program, ids)
        for line in checker.errors:
            print("ERROR:", line)
        for line in checker.warnings:
            print("warning:", line)
        print("%s: %d programs (%d majors, %d minors), %d errors, %d warnings" % (
            path, len(programs), sum(1 for p in programs if p.get("kind") == "major"),
            sum(1 for p in programs if p.get("kind") == "minor"), len(checker.errors), len(checker.warnings)))
        failed = failed or bool(checker.errors)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
