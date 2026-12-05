"""
convert/shorthand.py: expand shorthand items in a requirement ("any upper-division
ECE course", course ranges, tagged lists) into the courses they stand for, and
give every course a status (first written for UCSD; UCLA uses it too).

Shared by several campus converters. A change here changes every campus
that uses it: run python3 pipeline/check_converters.py after any change.
"""

import json
import re

# Old code -> new code. Only UCSD's converter fills it (in its main()); it
# stays empty for every other campus.
RENUMBERED_TO = {}
NODE_TYPES = {"course", "all", "choose", "units", "text", "tagged", "any", "range"}


def number_of(code):
    match = re.search(r"(\d+)[A-Z]*$", code)
    return int(match.group(1)) if match else None


def catalog_form(code, catalog):
    """The catalog's spelling of a code: "MAE 2" is listed as "MAE 02"."""
    if code in catalog:
        return code
    match = re.match(r"(.+?) 0*(\d+)([A-Z]*)$", code)
    if match:
        for c in catalog:
            other = re.match(r"(.+?) 0*(\d+)([A-Z]*)$", c)
            if other and other.groups() == (match.group(1), match.group(2), match.group(3)):
                return c
    return code


def expand(node, catalog, problems, where, required=frozenset()):
    """The node with shorthand items replaced by the courses they stand for,
    and every course given a status. Problems go into `problems`.
    A shorthand list ("any upper-division ECE course") leaves out the
    courses the major already requires, which can't count twice."""
    kind = node.get("type")
    if kind not in NODE_TYPES:
        problems.append("%s: unknown node type %r" % (where, kind))
        return {"type": "text", "text": json.dumps(node)}
    if kind == "course":
        code = catalog_form(re.sub(r"\s+", " ", node.get("code", "").strip()), catalog)
        if code not in catalog and code in RENUMBERED_TO:
            return {"type": "course", "code": RENUMBERED_TO[code], "status": "active", "was": code}
        if code not in catalog:
            problems.append("%s: %s isn't in the catalog" % (where, code))
        return {"type": "course", "code": code, "status": "active" if code in catalog else "inactive"}
    if kind == "text":
        # (optional: shown, not counted, like an honors program.)
        return dict({"type": "text", "text": node.get("text", "")}, **({"optional": True} if node.get("optional") else {}))
    if kind in ("tagged", "any", "range"):
        subject = node.get("subject", "")
        if kind == "tagged":
            codes = [c for c, info in catalog.items() if info["subject"] == subject and node.get("tag") in info.get("tags", [])]
        elif kind == "any":
            # (No level: any undergraduate course of the subject.)
            low, high = {"lower": (1, 99), "upper": (100, 199)}.get(node.get("level"), (0, 199))
            skip = set(node.get("except", []))
            codes = [c for c, info in catalog.items()
                     if info["subject"] == subject and low <= (number_of(c) or -1) <= high and c not in skip]
        else:
            skip = set(node.get("except", []))
            codes = [c for c, info in catalog.items()
                     if info["subject"] == subject and node.get("from", 0) <= (number_of(c) or -1) <= node.get("to", -1)
                     and c not in skip]
        codes = [c for c in codes if c not in required]
        if not codes:
            problems.append("%s: %s matches no course" % (where, json.dumps(node)))
        return {"type": "choose", "count": 1, "items": [{"type": "course", "code": c, "status": "active"}
                                                       for c in sorted(codes, key=lambda c: (number_of(c), c))],
                "label": describe(node), "expanded_from": kind}
    items = [expand(item, catalog, problems, where, required) for item in node.get("items", [])]
    # A shorthand list inside a choose/units joins that list directly.
    flat = []
    for item in items:
        if item.get("expanded_from") and kind in ("choose", "units"):
            flat.extend(item["items"])
        else:
            flat.append(item)
    out = {"type": kind, "items": flat}
    if kind == "choose":
        out["count"] = int(node.get("count", 1))
        if out["count"] > len(flat):
            problems.append("%s: choose %d from only %d items" % (where, out["count"], len(flat)))
    if kind == "units":
        out["units"] = node.get("units", 0)
    for key in ("label", "notes", "may_share", "optional", "limits", "open"):
        if node.get(key):
            out[key] = node[key]
    if not flat:
        problems.append("%s: an empty %s" % (where, kind))
    return out


def describe(node):
    if node["type"] == "tagged":
        return "%s courses tagged %s" % (node.get("subject"), node.get("tag"))
    if node["type"] == "any":
        level = node.get("level")
        return "any %s%s course" % (level + "-division " if level else "", node.get("subject"))
    return "%s %s–%s" % (node.get("subject"), node.get("from"), node.get("to"))
