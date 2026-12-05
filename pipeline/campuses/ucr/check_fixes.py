"""
check_fixes.py (UC Riverside): checks hand fixes (the "fixes" of an audit
output, or data/ucr/section_choices.json) before they are merged.

    python pipeline/campuses/ucr/check_fixes.py <file.json>

For each program (its file as build_majors.py --unfixed writes it, when
that has been run; otherwise the file in data/ucr/programs): its file exists; each "replace" names a section the file
has (unless "new": true) and, with a label, a group found by that label (a
label not found in an "all" section would ADD the node: reported, so that a
mistyped label doesn't double a group); each node passes the checks of
check_translations.py (a code the catalog lacks is reported too); each "remove" names a section the file has; every
fix says why. Prints the problems; the exit code is 1 when there are any.
"""

import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    sys.stdout.reconfigure(errors="replace")
    checks = load("ucr_check_translations", os.path.join(HERE, "check_translations.py"))
    sys.path.insert(0, os.path.join(HERE, "..", ".."))     # pipeline/, for the convert package
    from convert import rows                           # labelled_node: how a fix finds its group
    with open(os.path.join(ROOT, "data", "ucr", "raw_courses.json"), encoding="utf-8") as f:
        catalog = {c["code"]: c for c in json.load(f)["courses"]}

    def problems_of(where, node):
        checker = checks.Checker(catalog)
        checker.node(node, where)
        return checker.errors + [w for w in checker.warnings if "same as all" not in w]
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)
    fixes = data.get("fixes") or data.get("programs") or {}
    problems = []
    for stem, spec in fixes.items():
        # (The file without the hand fixes, when build_majors.py --unfixed made it:
        # a fix applies to that, not to the file a fix already changed.)
        path = os.path.join(ROOT, "data", "ucr", "raw", "unfixed", stem + ".json")
        if not os.path.exists(path):
            path = os.path.join(ROOT, "data", "ucr", "programs", stem + ".json")
        if not os.path.exists(path):
            problems.append("%s: no such program file" % stem)
            continue
        with open(path, encoding="utf-8") as f:
            program = json.load(f)
        sections = {s["name"]: s for s in program["sections"]}
        for k, fix in enumerate(spec.get("replace") or []):
            where = "%s replace %d" % (stem, k)
            if not fix.get("why"):
                problems.append("%s: no why" % where)
            if "node" not in fix:
                problems.append("%s: no node" % where)
                continue
            problems += problems_of(where, fix["node"])
            section = sections.get(fix.get("section"))
            if section is None:
                if not fix.get("new"):
                    problems.append("%s: section %r not in the file (have %s)" % (where, fix.get("section"), list(sections)))
                continue
            if fix.get("label") and rows.labelled_node(section["requirement"], fix["label"]) is None:
                problems.append("%s: no group labelled %r in %r: the node would be ADDED to the section; "
                                "use the label exactly as the outline shows it, or leave the label out "
                                "to replace the whole section" % (where, fix["label"], fix["section"]))
        for name in spec.get("remove") or []:
            if name not in sections:
                problems.append("%s: remove %r: no such section" % (stem, name))
        for k, edit in enumerate(spec.get("edits") or []):
            if edit.get("section") not in sections:
                problems.append("%s edit %d: section %r not in the file" % (stem, k, edit.get("section")))
            if not edit.get("why"):
                problems.append("%s edit %d: no why" % (stem, k))
            for node in edit.get("add") or []:
                problems += problems_of("%s edit %d" % (stem, k), node)
    for problem in problems:
        print(problem)
    print("%d programs with fixes, %d problems" % (len(fixes), len(problems)))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
