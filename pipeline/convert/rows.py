"""
convert/rows.py: Course nodes, retired codes and their successors, the replace/remove hand
fixes and translated rows of words (first written for Davis).

Shared by several campus converters. A change here changes every campus
that uses it: run python3 pipeline/check_converters.py after any change.
"""

import re

import build_majors as shared   # pipeline/build_majors.py: file names, summaries


# {(old code, current code)}: what course_node() replaced, for the site: a
# student who took GEL 108 has EPS 108 (same_courses.py).
REPLACED = set()

# True: a replaced code keeps the page's own code in "page_code", so that the
# converter can show it where the page names both ("MMG 102 or MIC 102").
# Davis turns it on (and takes the marks out again); other campuses don't.
MARK_PAGE_CODES = False


def course_node(code, catalog, title=""):
    """A course; a code the catalog no longer has is replaced by the course
    that took its place, if one did (GEL 108 -> EPS 108)."""
    page_code = code
    if code not in catalog:
        current = successor(code, title, catalog)
        if current:
            REPLACED.add((code, current))
            code = current
    node = {"type": "course", "code": code, "status": "active" if code in catalog else "inactive"}
    if MARK_PAGE_CODES and code != page_code:
        node["page_code"] = page_code
    return node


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


def without_doubles(node):
    """In a list to choose from, each course once: "GEL 108 or EPS 108" is EPS
    108 twice when the old code is replaced. (Not where the list would get
    shorter than its count.)"""
    if "items" not in node:
        return node
    node["items"] = [without_doubles(i) for i in node["items"]]
    if node.get("type") not in ("choose", "units"):
        return node
    seen, items = set(), []
    for item in node["items"]:
        if item.get("type") == "course" and item["code"] in seen:
            continue
        seen.add(item.get("code"))
        items.append(item)
    if node["type"] == "units" or len(items) >= node.get("count", 1):
        node["items"] = items
    if node["type"] == "choose" and node.get("count") == 1 and len(node["items"]) == 1 and set(node) == {"type", "count", "items"}:
        return node["items"][0]
    return node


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
                if node.get("printed"):
                    # (The units beside the words: Davis. "any": the words name
                    # a range of courses, not the courses themselves.)
                    out["printed"] = node["printed"]
                    out["printed_for"] = "any" if any(i.get("type") == "any" for i in made["node"].get("items") or []) else "named"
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
    courses can be found at ...") can't be counted: it becomes words too.
    (An "open" list stays: the planner fills it with elective slots.)"""
    for i, item in enumerate(node.get("items") or []):
        without_text_only_choices(item)
        if item.get("type") in ("choose", "units") and item["items"] and not item.get("open") and \
                all(c.get("type") == "text" for c in item["items"]):
            words = " ".join([item.get("notes") or ""] + [c["text"] for c in item["items"]]).strip()
            node["items"][i] = {k: v for k, v in {"type": "text", "text": words, "label": item.get("label")}.items() if v}


def without_text_ids(node):
    node.pop("text_id", None)
    for item in node.get("items") or []:
        without_text_ids(item)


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
