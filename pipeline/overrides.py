"""
overrides.py: hand corrections to prerequisites, for the campuses' build_prereqs.py.

    data/overrides.json        UCSB's
    data/ucr/overrides.json    Riverside's

Each names the course, the catalog text it was written for (`for_text`), the right
answer in the notation of notation.py (`requires`), and why.
"""

import json

from notation import from_notation


def read_overrides(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["overrides"]


def apply_override(entry, overrides):
    """Put the correction for this course into its entry. Returns "used", "stale"
    (the catalog's text has changed since the correction was written: an old answer
    doesn't fit new words, so check it by hand) or None (there is none)."""
    override = overrides.get(entry["code"])
    if not override:
        return None
    if override["for_text"] != entry["prereq_text"]:
        return "stale"
    entry.update(requires=from_notation(override["requires"]), source="override", ambiguous=False, unparsed=[])
    return "used"
