"""
whole_courses.py (UC Santa Cruz): small courses and labs in the lists of electives.

Many programs ask for "four electives of 5 credits or more" and say that "lecture/lab
combinations count as one course". The catalog's tables still list a lecture (CSE 161,
5 credits) and its lab (CSE 161L, 2 credits) in two rows, and a range ("CSE 100-189") takes
in every small course. Read row by row, four 2-credit labs finished the Computer Science
electives. build_majors.py calls with_whole_courses() to put that right.

data/ucsc/whole_courses.json says which lists have such a rule. By program, each entry has:

    section   the section's name
    list      the list's label, or the label above it (left out: every list in the section)
    credits   smallest number of credits that counts alone (left out: any)
    labs      what a lecture with a small lab in the same list needs:
                "always"     the lab too ("the lab must be passed to count")
                "required"   the lab too, if the lecture's own prerequisites ask for it
                "never"      nothing: only the lecture counts
    pairs     other courses that count as one course together
    words     the catalog's sentences behind the entry. The build stops if one is no longer on
              the page: then read the page again and correct the entry.
"""

import re

# Labs whose lecture has another letter than the lab's number shows (the lab: its lectures).
LECTURES = {
    "EART 110M": ["EART 110B"], "EART 110N": ["EART 110C"],
    "ENVS 104A": ["ENVS 104L"],     # (here the lecture is the small one: 2 credits, the lab 5)
    "ENVS 106M": ["ENVS 106A"], "ENVS 115L": ["ENVS 115A", "ENVS 115B", "ENVS 115C"],
    "ENVS 130L": ["ENVS 130A"], "LALS 100L": ["LALS 100A"],
}
# What a list tells the student when its own notes don't say it yet.
LAB_NOTES = {
    "always": "Lecture/lab combinations count as one course; if a lecture has a lab, the lab must be passed too.",
    "required": "Lecture/lab combinations count as one course; the lab is needed only when the lecture requires it.",
    "never": "Lecture/lab combinations count as one course; only the lecture is needed.",
}
WHOLE = 5       # credits of a normal course; a lab with 5 credits is a course of its own


def credits_of(code, catalog):
    """The most credits a course can be taken for (5 when the catalog doesn't say)."""
    numbers = re.findall(r"\d+(?:\.\d+)?", str(catalog.get(code, {}).get("units") or ""))
    return float(numbers[-1]) if numbers else WHOLE


def lectures_of(lab, codes, catalog):
    """The lectures in `codes` that this small course is the lab of."""
    if credits_of(lab, catalog) >= WHOLE:
        return []
    named = LECTURES.get(lab) or ([lab[:-1]] if re.search(r"\d[A-Z]?L$", lab) else [])
    return [code for code in named if code in codes]


def takes_together(code, other, catalog, requires):
    """Do the prerequisites of `code` ask for `other` in the same quarter?"""
    # (The reader misses one wording: "Students must concurrently enroll in ECE 135L".)
    if re.search(r"must concurrently enroll in %s\b" % other, catalog[code].get("prereq_text") or ""):
        return True

    def visit(node):
        if not isinstance(node, dict):
            return False
        if node.get("type") == "course":
            return node.get("code") == other and bool(node.get("concurrent"))
        return any(visit(item) for item in node.get("items") or [])
    return visit(requires.get(code))


def whole_list(node, rule, catalog, requires):
    """The list with each option worth one course. Changes `node`."""
    single = {item["code"]: item for item in node["items"] if item.get("type") == "course"}
    partner, gone = {}, set()
    if rule.get("labs"):
        for lab in single:
            lectures = lectures_of(lab, single, catalog)
            if not lectures:
                continue
            gone.add(lab)
            # (A lab of several lectures, ENVS 115L, goes with the first: a plan has it once.)
            first = lectures[0]
            if rule["labs"] == "always" or (rule["labs"] == "required" and takes_together(first, lab, catalog, requires)):
                partner[first] = lab
    pairs = [list(pair) for pair in rule.get("pairs") or [] if all(code in single for code in pair)]
    gone.update(code for pair in pairs for code in pair)
    small = rule.get("credits") or 0
    items = []
    for item in node["items"]:
        code = item.get("code") if item.get("type") == "course" else None
        for pair in [p for p in pairs if code == p[0]]:
            items.append({"type": "all", "items": [single[c] for c in pair]})
        if code in partner:
            both = sorted([item, single[partner[code]]], key=lambda course: course["code"])
            items.append({"type": "all", "items": both})
        elif code is None or (code not in gone and credits_of(code, catalog) >= small):
            items.append(item)
    # (Some lists had the pair already, beside the two courses.)
    kept = {}
    for item in items:
        kept.setdefault((item.get("type"), tuple(codes_in(item)) or item.get("text")), item)
    node["items"] = list(kept.values())
    left = set(codes_in(node))
    for limit in node.get("limits") or []:
        limit["codes"] = [code for code in limit["codes"] if code in left]
    if len(node["items"]) < node["count"]:
        raise ValueError("fewer options than the list asks for: %s %s" % (node.get("label"), codes_in(node)))


def codes_in(node):
    if node.get("type") == "course":
        return [node["code"]]
    return [code for item in node.get("items") or [] for code in codes_in(item)]


def plain(words):
    """Words without the differences that don't matter: spaces, the marks around codes, case."""
    return re.sub(r"[^a-z0-9]+", " ", words.lower()).strip()


def unsaid_notes(rule, shown):
    """The rule in short sentences, without what the list already `shown` says."""
    notes = []
    if rule.get("credits") and not re.search(r"credit(s or more| courses?)|or more credits|-credit", shown):
        notes.append("Courses must be %d credits or more." % rule["credits"])
    if rule.get("labs") and not re.search(r"combinations|combos|lab must|associated lab", shown, re.IGNORECASE):
        notes.append(LAB_NOTES[rule["labs"]])
    return notes


def with_whole_courses(program, rules, page_words, catalog, requires):
    """Apply a program's entries. `page_words`: all the words of its requirements."""
    page_words = plain(page_words)
    for rule in rules or []:
        for words in rule["words"]:
            if plain(words) not in page_words:
                raise ValueError("%s: no longer on the page: %s" % (program["name"], words))
        found = []

        # `named`: the labeled node around this one, where a student reads the rule.
        def visit(node, label, shown, named):
            if node.get("label") or not named:
                label, named = node.get("label") or label, node
            shown = shown + " " + " ".join(node.get(key) or "" for key in ("label", "description", "notes"))
            if node.get("type") == "choose" and (not rule.get("list") or label == rule["list"]):
                before = codes_in(node)
                whole_list(node, rule, catalog, requires)
                if len(codes_in(node)) < len(before) or rule.get("labs") or rule.get("pairs"):
                    found.append(node)
                if codes_in(node) != before:
                    for sentence in unsaid_notes(rule, shown + " " + (named.get("notes") or "")):
                        named["notes"] = ((named.get("notes") or "") + " " + sentence).strip()
            for item in node.get("items") or []:
                visit(item, label, shown, named)

        for section in program["sections"]:
            if section["name"] == rule["section"]:
                visit(section["requirement"], None, section.get("notes") or "", None)
        if not found:
            raise ValueError("%s: no list for the entry %s / %s" % (program["name"], rule["section"], rule.get("list")))
