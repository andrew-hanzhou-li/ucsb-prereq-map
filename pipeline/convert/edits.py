"""
convert/edits.py: Hand fixes in the "edits" format (first written for Berkeley): replace a
section, edit a labeled group inside it, choose within a group.

Shared by several campus converters. A change here changes every campus
that uses it: run python3 pipeline/check_converters.py after any change.
"""

import copy
import re

import build_majors as shared   # pipeline/build_majors.py: file names, summaries

KEPT_KEYS = ("label", "notes", "may_share", "optional", "limits", "open", "min_units", "each_units", "weight")


def digits_of(code):
    """"COMPSCI C100" -> 100, "MATH H54" -> 54 (the number, for ranges)."""
    found = re.search(r"\d+", code.rsplit(" ", 1)[-1])
    return int(found.group(0)) if found else -1


def resolved(node, catalog):
    """A hand translation (data/ucb/majors_translated.json) made ready for the
    planner: each course gets its status, and the shorthand items ("range",
    "any") become the courses they stand for. Graduate courses (200 and up)
    can't be planned here, so they're left out of lists."""
    kind = node.get("type")
    if kind == "course":
        code = re.sub(r"\s+", " ", (node.get("code") or "").strip())
        out = {"type": "course", "code": code, "status": "active" if code in catalog else "inactive"}
        if node.get("weight"):
            out["weight"] = node["weight"]
        return out
    if kind == "text":
        return {k: v for k, v in node.items() if k in ("type", "text", "optional", "label", "notes")}
    if kind in ("range", "any"):
        if kind == "any":
            low, high = {"lower": (1, 99), "upper": (100, 199)}.get(node.get("level"), (1, 199))
        else:
            low, high = node.get("from", 0), node.get("to", -1)
        skip = set(node.get("except") or [])
        codes = [c for c, info in catalog.items() if info["subject"] == node.get("subject")
                 and low <= digits_of(c) <= high and digits_of(c) < 200 and c not in skip]
        codes.sort(key=shared.sort_key)
        return {"type": "choose", "count": 1, "expanded_from": kind,
                "items": [{"type": "course", "code": c, "status": "active"} for c in codes]}
    items = []
    for item in node.get("items") or []:
        made = resolved(item, catalog)
        # (A course list inside a choice joins that choice; a graduate course is dropped.)
        if made.get("expanded_from") and kind in ("choose", "units"):
            items.extend(made["items"])
        elif made.get("type") == "course" and digits_of(made["code"]) >= 200:
            continue
        else:
            made.pop("expanded_from", None)
            items.append(made)
    out = {"type": kind, "items": items}
    if kind == "choose":
        out["count"] = node.get("count", 1)
    if kind == "units":
        out["units"] = node.get("units", 0)
    for key in KEPT_KEYS:
        if node.get(key):
            out[key] = node[key]
    out.pop("expanded_from", None)
    return out


def plain_name(name):
    return re.sub(r"\s+", " ", name or "").strip()


def labelled(label, wanted):
    """True if a node's label is the one a hand fix names (the fix may give
    only the label's start: "Physics B: Option 1")."""
    have, wanted = plain_name(label).lower(), plain_name(wanted).lower()
    return bool(wanted) and (have == wanted or have.startswith(wanted))


def find_labelled(node, wanted):
    """The first node under `node` (itself included) with that label."""
    if labelled(node.get("label"), wanted):
        return node
    for item in node.get("items") or []:
        found = find_labelled(item, wanted)
        if found is not None:
            return found
    return None


def course_codes(node):
    return [n["code"] for n in shared.walk(node) if n["type"] == "course" and n.get("code")]


def with_choices_within(result, section, within, catalog):
    """Rules side by side in one section that are alternatives ("Physics:
    Option 1" / "Option 2", five geographic regions): one "choose N" of them.
    An option may be several rules together (Option 2 = Math A + Math B +
    Statistics)."""
    top = section["requirement"]
    if top.get("type") != "all":
        top = section["requirement"] = {"type": "all", "items": [top]}
    options, used = [], []
    for option in within.get("options") or [{"label": None, "items": [l]} for l in within["items"]]:
        parts = []
        for wanted in option["items"]:
            part = next((i for i in top["items"] if labelled(i.get("label"), wanted) and not any(i is u for u in used)), None)
            if part is None:
                print("WARNING: %s: rule %r not found in %r" % (result["name"], wanted, section["name"]))
                return
            parts.append(part)
            used.append(part)
        if len(parts) == 1 and not option.get("label"):
            options.append(parts[0])
        else:
            options.append({"type": "all", "items": parts, "label": option.get("label") or parts[0].get("label")})
    if "units" in within:
        # ("Any 12 units from the clusters, in any combination": the courses
        # of every option, one list.)
        codes = []
        for option in options:
            codes += [c for c in course_codes(option) if c not in codes]
        made = {"type": "units", "units": within["units"], "items": [resolved({"type": "course", "code": c}, catalog) for c in codes]}
    else:
        made = {"type": "choose", "count": within.get("count", 1), "items": options}
    made["label"] = within.get("label") or "Choose one"
    if within.get("notes"):
        made["notes"] = within["notes"]
    first = min(next(n for n, i in enumerate(top["items"]) if i is u) for u in used)
    top["items"] = [i for i in top["items"] if not any(i is u for u in used)]
    top["items"].insert(first, made)


def find_courses(node, code):
    """Every place that asks for a course by name (in an "all of" group, once
    in each track); if there's none, the first list that offers it."""
    required, offered = [], []

    def look(n):
        for item in n.get("items") or []:
            if item.get("code") == code:
                (required if n["type"] == "all" else offered).append(item)
            look(item)
    look({"type": "all", "items": [node]})
    return required or offered[:1]


def with_edit(result, section, edit, catalog):
    """One hand fix to one rule, found by its label: a catalog "complete all"
    over a pick-list becomes "choose N", a count that is really units
    becomes units, a range the catalog names only in words is added, and so
    on (each fix names its reason)."""
    if edit.get("new"):
        # (A rule the record has only in words, "all students take one more
        # elective": a new group of the section, filled by the keys below.)
        top = section["requirement"]
        if top.get("type") != "all":
            top = section["requirement"] = {"type": "all", "items": [top]}
        node = {"type": "choose", "count": 1, "items": [], "label": edit["new"]}
        top["items"].insert(edit.get("position", len(top["items"])), node)
    elif edit.get("times"):
        # ("LIT JRN 101BW three times, on various topics": one course to
        # take N times is "N of" a list with only that course.)
        places = find_courses(section["requirement"], edit["course"])
        for node in places:
            once = dict(node)
            node.clear()
            node.update(type="choose", count=edit["times"], items=[once])
            for key in ("label", "notes", "optional"):
                if once.get(key):
                    node[key] = once.pop(key)
        node = places[0] if places else None
        edit = dict(edit, label=edit["course"])
    elif "item" in edit:
        # (A rule with no label: the section's Nth rule, counting from 0.)
        items = section["requirement"].get("items") or []
        node = items[edit["item"]] if edit["item"] < len(items) else None
    else:
        node = section["requirement"]
        if edit.get("inside"):
            # (A label used in several places, "Core" in each track: look
            # only under the named rule.)
            node = find_labelled(node, edit["inside"])
        if node is not None and edit.get("label"):
            node = find_labelled(node, edit["label"])
    if node is None:
        print("WARNING: %s: rule %r not found in %r" % (result["name"], edit.get("label", edit.get("item")), section["name"]))
        return
    if edit.get("text"):
        # (A rule whose list the catalog record lost: its words, uncounted.)
        for key in ("items", "count", "units", "limits", "min_units", "each_units"):
            node.pop(key, None)
        node.update(type="text", text=edit["text"])
        return
    if node.get("type") == "text" and ("count" in edit or "units" in edit or edit.get("all")):
        # (A rule the catalog gives only in words, now counted: its words
        # stay as the rule's notes.)
        words = node.pop("text", "").replace(" (The list is on the program page.)", "")
        # (Notes the rule had beside its words, a list "- EAPITAL 132-118", stay.)
        # (Only the lines not already in the words.)
        more = [line for line in (node.get("notes") or "").split("\n") if line.strip() and line.strip() not in words]
        node["notes"] = "\n".join([words] + more).strip()
        node["items"] = []
    if "count" in edit:
        node.pop("units", None)
        node.update(type="choose", count=edit["count"])
    if "units" in edit:
        node.pop("count", None)
        node.update(type="units", units=edit["units"])
    if edit.get("all"):
        node.pop("count", None)
        node.pop("units", None)
        node["type"] = "all"
    if edit.get("drop"):
        drop = set(edit["drop"])
        shared.remove_courses({"sections": [{"requirement": node}]}, drop)
        # (A limit of the list names only courses still in it: "at least 8 units
        # of EC ENGR courses" without the EC ENGR 100 the catalog rules out.)
        for part in shared.walk(node):
            if part.get("limits"):
                part["limits"] = [dict(limit, codes=[c for c in limit["codes"] if c not in drop]) for limit in part["limits"]]
                part["limits"] = [limit for limit in part["limits"] if limit["codes"]]
                if not part["limits"]:
                    del part["limits"]

        def without_empty(n):
            if n.get("items") is not None:
                n["items"] = [i for i in n["items"] if not (i["type"] in ("all", "choose", "units") and not without_empty(i))]
            return n.get("items") if n["type"] != "course" and n["type"] != "text" else True
        without_empty(node)
    if edit.get("add"):
        have = set(course_codes(node))
        made = resolved({"type": "choose", "count": 1, "items": edit["add"]}, catalog)
        node["items"] = node.get("items", []) + [i for i in made["items"] if i.get("code") not in have]
    if edit.get("add_from"):
        # ("An additional course from the Electives list above": the courses
        # of other groups of the section, a cross-listed pair still one item.)
        have = set(course_codes(node))
        for wanted in edit["add_from"]:
            source = find_labelled(section["requirement"], wanted)
            if source is None:
                print("WARNING: %s: list %r not found in %r" % (result["name"], wanted, section["name"]))
                continue
            for item in source["items"]:
                if item["type"] != "text" and not set(course_codes(item)) <= have:
                    node["items"].append(copy.deepcopy(item))
                    have.update(course_codes(item))
    if "remove_item" in edit:
        # (An item the catalog lists twice in one rule: once is enough, or
        # the rule could never be finished.)
        del node["items"][edit["remove_item"]]
    if edit.get("split"):
        # (One catalog rule over two sequences, "PHYSICS 5A-5C or 7A-7C":
        # one of the groups of courses.)
        groups = []
        for codes in edit["split"]:
            items = [i for i in node["items"] if set(course_codes(i)) & set(codes)]
            groups.append(items[0] if len(items) == 1 else {"type": "all", "items": items})
        node.pop("units", None)
        node.update(type="choose", count=1, items=groups)
    if edit.get("pair"):
        # (Cross-listed twins the catalog lists as two required items.)
        twins = [i for i in node["items"] if set(course_codes(i)) <= set(edit["pair"])]
        rest = [i for i in node["items"] if not any(i is t for t in twins)]
        node["items"] = rest + [{"type": "choose", "count": 1, "items": twins}]
    for key in ("limits", "min_units", "each_units"):
        if key in edit:
            node[key] = edit[key]
    if edit.get("add_limits"):
        # (A limit beside the ones the list has: "up to three Spanish 197 or 199
        # courses" beside "two of which must be in Spanish".)
        node["limits"] = node.get("limits", []) + edit["add_limits"]
    if edit.get("in_lists"):
        # (A rule for every list of the rule or section: "each course applied toward
        # the major must be at least 4 units" is `each_units` on each list that has a
        # course of fewer units; "no more than 8 units of 195 and 199 may be applied
        # toward the major" is a limit on each list that has one of those courses.)
        def fewest_units(code):
            found = re.findall(r"\d+(?:\.\d+)?", str((catalog or {}).get(code, {}).get("units") or ""))
            return float(found[0]) if found else None
        wanted = edit["in_lists"]
        for part in shared.walk(node):
            if part.get("type") not in ("choose", "units") or part.get("optional"):
                continue
            mine = [i["code"] for i in part["items"] if i.get("type") == "course" and i.get("code")]
            if not mine:
                continue
            if "each_units" in wanted and any((fewest_units(c) or wanted["each_units"]) < wanted["each_units"] for c in mine):
                part["each_units"] = wanted["each_units"]
            for limit in wanted.get("add_limits") or []:
                # (Each list's limit names the courses it has.)
                here = dict(limit, codes=[c for c in limit["codes"] if c in course_codes(part)])
                if set(here["codes"]) & set(mine) and here not in part.get("limits", []):
                    part["limits"] = part.get("limits", []) + [here]
    for key in ("optional", "may_share", "open"):
        if edit.get(key):
            node[key] = True
    if edit.get("notes"):
        # ("notes" replaces the rule's notes, where the catalog's own words are a
        # lead-in, "Select one course from:", that a "note" would run into.)
        node["notes"] = edit["notes"]
    if edit.get("note"):
        node["notes"] = ((node.get("notes") or "") + " " + edit["note"]).strip()
    if edit.get("apart"):
        # ("A minimum of 20 units applied toward the minor requirements must be
        # in addition to units applied toward major requirements": the rule's
        # courses may count for the major too, except for that many units.)
        rule = dict(node, may_share=True)
        label = rule.pop("label")
        own = dict(edit["apart"], type="units", items=[resolved({"type": "course", "code": c}, catalog) for c in course_codes(rule)])
        node.clear()
        node.update(type="all", label=label, items=[dict(rule, label=label + ": courses"), own])
    if node.get("type") == "choose" and node["count"] > len(node.get("items", [])) and not edit.get("times") and not node.get("open"):
        print("WARNING: %s: %r asks for %d of %d" % (result["name"], node.get("label"), node["count"], len(node["items"])))


def with_section_choices(result, spec, catalog=None):
    """Hand fixes from data/ucb/section_choices.json, each checked against
    the catalog page: sections the catalog lists one after another but that
    are alternatives (a concentration, an emphasis, a track) become one
    section, "choose one" of them; rules side by side that are alternatives
    become one choice ("within"); single rules get their count fixed
    ("edits")."""
    if not spec:
        return
    by_name = {}
    for section in result["sections"]:
        by_name.setdefault(plain_name(section["name"]), section)
    # (Fixes name the catalog's sections; a fix to a section merged below
    # names the merged one, and waits for it.)
    later = {"within": [], "edits": []}

    def fix_rules(by_name, kind, fixes, last):
        for fix in fixes:
            section = by_name.get(plain_name(fix["section"]))
            if section is None:
                if last:
                    print("WARNING: %s: section %r not found" % (result["name"], fix["section"]))
                else:
                    later[kind].append(fix)
                continue
            if kind == "within":
                with_choices_within(result, section, fix, catalog)
            else:
                with_edit(result, section, fix, catalog)
                if fix.get("why"):
                    result.setdefault("overrides_applied", []).append(fix["why"])

    fix_rules(by_name, "within", spec.get("within") or [], False)
    fix_rules(by_name, "edits", spec.get("edits") or [], False)
    for choice in spec.get("sections") or []:
        options = choice["options"]
        if options == "all":
            options = [{"label": plain_name(s["name"]), "sections": [s["name"]]} for s in result["sections"]]
        used, items = [], []
        for option in options:
            parts = [by_name.get(plain_name(n)) for n in option["sections"]]
            if any(p is None for p in parts):
                print("WARNING: %s: section choice %r not found; catalog changed?" % (result["name"], option["label"]))
                continue
            used += parts
            requirement = parts[0]["requirement"] if len(parts) == 1 else {"type": "all", "items": [p["requirement"] for p in parts]}
            items.append(dict(requirement, label=option["label"]) if requirement["type"] != "course" else
                         {"type": "all", "items": [requirement], "label": option["label"]})
        if not items:
            continue
        first = min(result["sections"].index(p) for p in used)
        merged = {"name": choice["label"], "requirement": {"type": "choose", "count": 1, "items": items}}
        result["sections"] = [s for s in result["sections"] if not any(s is p for p in used)]
        result["sections"].insert(min(first, len(result["sections"])), merged)
    merged_names = {plain_name(s["name"]): s for s in result["sections"]}
    fix_rules(merged_names, "within", later["within"], True)
    fix_rules(merged_names, "edits", later["edits"], True)
    for inside in spec.get("inside") or []:
        section = by_name.get(plain_name(inside["section"]))
        if section is None or section["requirement"]["type"] != "all":
            print("WARNING: %s: section %r not found or not a list" % (result["name"], inside["section"]))
            continue
        requirement = section["requirement"]
        # (Its words, "All students must choose a cluster", stay shown.)
        notes = [i for i in requirement["items"] if i["type"] == "text"]
        options = [i for i in requirement["items"] if i["type"] != "text"]
        section["requirement"] = dict(requirement, type="choose", count=inside["count"], items=options)
        if notes:
            section["requirement"] = {"type": "all", "items": [dict(n, optional=True) for n in notes] + [section["requirement"]]}
    for inside in spec.get("inside_options") or []:
        section = by_name.get(plain_name(inside["section"]))
        if section is None:
            print("WARNING: %s: section %r not found" % (result["name"], inside["section"]))
            continue
        items = section["requirement"]["items"]
        options = []
        for option in inside["options"]:
            groups = [next((i for i in items if plain_name(i.get("label")) == plain_name(g)), None) for g in option["groups"]]
            if any(g is None for g in groups):
                print("WARNING: %s: option %r not found" % (result["name"], option["label"]))
                continue
            options.append({"type": "all", "items": groups, "label": option["label"]})
        if options:
            section["requirement"] = {"type": "choose", "count": 1, "items": options}
    for name in spec.get("optional") or []:
        section = by_name.get(plain_name(name))
        if section is None:
            print("WARNING: %s: optional section %r not found" % (result["name"], name))
            continue
        section["optional"] = True
        section["requirement"] = dict(section["requirement"], optional=True)
