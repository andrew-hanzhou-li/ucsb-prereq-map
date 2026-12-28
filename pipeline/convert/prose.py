"""
convert/prose.py: Codes read from prose translations: aliases, ranges, cross-listed twins,
unit caps and tidying (first written for Riverside and Santa Cruz).

Shared by several campus converters. A change here changes every campus
that uses it: run python3 pipeline/check_converters.py after any change.
"""

import json
import re


def aliases_of(catalog):
    """{code: listed code} for codes the catalog names only as the
    cross-listing of another course ("CLA 121" is listed as CPAC 121,
    "Cross-listed with CLA 121 ...")."""
    found = {}
    for code, info in catalog.items():
        for twin in info.get("cross_listed") or []:
            if twin not in catalog:
                found.setdefault(twin, code)
    return found


def catalog_code(code, catalog, topics, aliases):
    """The catalog's code for a code as a program's text prints it: a
    topics segment ("ENGR 001I") is its topics course, a printed form with
    one zero too many ("MATH 009HA", "PHYS 002LA") is the catalog's
    "MATH 09HA", a cross-listing is its listed twin."""
    if code in catalog:
        return code
    if code[:-1] in topics:
        return code[:-1]
    subject, number = code.split(" ", 1)
    # "MATH 009HA" for MATH 09HA; "CHEM 01HLB" and "CHEM 001HLC" for CHEM 1HLB, 1HLC.
    for zeros in (1, 2):
        if number.startswith("0" * zeros) and re.match(r"^\d+[A-Z]+$", number) and \
                "%s %s" % (subject, number[zeros:]) in catalog:
            return "%s %s" % (subject, number[zeros:])
    # "TFDP 198" for the internship TFDP 198I, when the catalog has no
    # other course of that number with a letter.
    lettered = [c for c in catalog if re.fullmatch(re.escape(code) + r"[A-Z]", c)]
    if len(lettered) == 1 and lettered[0].endswith("I"):
        return lettered[0]
    return aliases.get(code, code)


def expanded(node, catalog, topics, aliases):
    """Plain-string courses as course nodes, with the catalog's codes."""
    if isinstance(node, str):
        node = {"type": "course", "code": node}
    if node.get("type") == "course":
        return dict(node, code=catalog_code(node["code"], catalog, topics, aliases))
    out = dict(node)
    if "items" in node:
        out["items"] = [expanded(i, catalog, topics, aliases) for i in node["items"]]
    if "except" in node:
        out["except"] = [catalog_code(c, catalog, topics, aliases) for c in node["except"]]
    if out.get("limits"):
        out["limits"] = [planner_limit(limit, catalog, topics, aliases) for limit in out["limits"]]
    return out


def planner_limit(limit, catalog, topics, aliases):
    """A limit as the planner reads it. The translations write a unit cap as
    {"most": 1, "codes": [...], "units": 4} ("CS 179 (E-Z) (4 units
    maximum)"); the planner reads {"most": 4, "units": true, "codes": [...]}:
    when "units" is set, the count is in units."""
    limit = dict(limit, codes=[catalog_code(c, catalog, topics, aliases) for c in limit["codes"]])
    units = limit.get("units")
    if units is not None and type(units) is not bool:
        limit["most" if "most" in limit else "least"] = units
        limit["units"] = True
    return limit


def written_out(fixes, catalog, topics, aliases):
    """A program's hand fixes with their nodes written out as the
    translations are (plain-string courses as course nodes)."""
    if not fixes:
        return fixes
    fixes = json.loads(json.dumps(fixes))
    for fix in fixes.get("replace") or []:
        fix["node"] = expanded(fix["node"], catalog, topics, aliases)
    for edit in fixes.get("edits") or []:
        if edit.get("add"):
            edit["add"] = [expanded(n, catalog, topics, aliases) for n in edit["add"]]
    return fixes


def without_repeats(node):
    """A choice that names the same course twice (a topics course reached
    through two segments: "ENGR 001I or ENGR 001M") names it once."""
    if "items" not in node:
        return node
    before = len(node["items"])
    items, seen = [], set()
    for item in (without_repeats(i) for i in node["items"]):
        key = item.get("code") if item.get("type") == "course" else None
        if key and key in seen and node.get("type") in ("choose", "units"):
            continue
        seen.add(key)
        items.append(item)
    node["items"] = items
    # (A number that was larger than the list from the start means courses to
    # repeat, "six quarters of LATIN 100-104", and stays.)
    if node.get("type") == "choose" and len(items) < node.get("count", 1) <= before:
        node["count"] = len(items)
    if node.get("type") == "choose" and len(items) == 1 and node.get("count") == 1:
        kept = {k: node[k] for k in ("label", "notes", "optional", "may_share") if node.get(k)}
        return dict(items[0], **kept)
    return node


def with_shared_sections(result, fixes):
    """A fix's "shared" names sections whose courses may also count
    elsewhere: Mathematics's "Natural Sciences requirement" is met by the
    same CHEM 001A-C an option requires."""
    for name in (fixes or {}).get("shared") or []:
        section = next((s for s in result["sections"] if s["name"] == name), None)
        if section is None:
            print("WARNING: %s: section %r not found" % (result["name"], name))
            continue
        section["requirement"]["may_share"] = True


def with_twins_joined(node, catalog):
    """In a list to choose from, a course and its cross-listed twins
    ("ENSC 103" and "ENTX 103", listed one after the other) are one choice:
    the planner would otherwise count them as two courses."""
    if "items" not in node:
        return node
    node["items"] = [with_twins_joined(i, catalog) for i in node["items"]]
    if node.get("type") not in ("choose", "units"):
        return node
    if node.get("type") == "choose" and node.get("count") == 1:
        # A "one of" inside a "one of" ("BIOL 102 or BIOL 121/MCBL 121") is one list.
        flat = []
        for item in node["items"]:
            nested = item.get("type") == "choose" and item.get("count") == 1 and \
                not any(item.get(k) for k in ("label", "notes", "optional", "limits", "min_units", "each_units"))
            flat += item["items"] if nested else [item]
        node["items"] = flat
        return node     # (twins in a "one of" are already one choice)

    def codes_of(item):
        if item.get("type") == "course":
            return [item["code"]]
        if item.get("type") == "choose" and item.get("count") == 1 and \
                all(i.get("type") == "course" for i in item["items"]) and not item.get("label"):
            # (Only a group of twins: "HIST 130A or HIST 130B" is two courses,
            # and RLST 135A and RLST 135B, their twins, don't join it.)
            codes = [i["code"] for i in item["items"]]
            if all(b in ((catalog.get(a) or {}).get("cross_listed") or []) for a in codes for b in codes if a != b):
                return codes
        return None

    groups = []     # [codes, items] or [None, [item]]
    for item in node["items"]:
        codes = codes_of(item)
        twins = set()
        for code in codes or []:
            twins |= set((catalog.get(code) or {}).get("cross_listed") or [])
        group = next((g for g in groups if g[0] and twins & set(g[0])), None)
        if group and codes:
            group[0] += codes
            group[1] += item["items"] if item.get("type") == "choose" else [item]
        else:
            groups.append([codes, item["items"][:] if codes and item.get("type") == "choose" else [item]])
    items = []
    for codes, members in groups:
        if len(members) == 1:
            items.append(members[0])
        elif codes and len(codes) > 1:
            items.append({"type": "choose", "count": 1, "items": members})
        else:
            items += members
    if node.get("type") == "choose" and len(items) < node.get("count", 1) <= len(node["items"]):
        node["count"] = len(items)
    node["items"] = items
    return node


def without_single_option_choices(node):
    """A choice of N over a single option can't be met when N > 1; it comes
    from a sentence translated inside a choice ("CHOOSE 3 of" one group of
    "two LALS courses and one politics course"). The choice becomes:
      - the group itself, when the option is an "all" group;
      - a choice of N over the option's own items, when the option is a
        choice of one ("CHOOSE 5 of" one "CHOOSE 1 of" 40 HAVC courses)."""
    for i, item in enumerate(node.get("items") or []):
        node["items"][i] = without_single_option_choices(item)
    if node.get("type") != "choose":
        return node
    options = [i for i in node["items"] if i.get("type") != "text"]
    if len(options) != 1 or node.get("count", 1) <= 1:
        return node
    only = options[0]
    kept = {k: node[k] for k in ("label", "notes", "optional", "may_share") if node.get(k)}
    if only.get("type") == "all":
        return dict(only, **kept)
    if only.get("type") == "choose" and only.get("count") == 1 and len(only.get("items") or []) >= node["count"]:
        merged = dict(only, **kept)
        merged["count"] = node["count"]
        for key in ("limits", "min_units", "each_units"):
            if node.get(key):
                merged[key] = node[key]
        return merged
    return node
