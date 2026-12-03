"""
fetch_programs.py (UC Berkeley): download every program in the Undergraduate
Catalog, with its requirements.

    python pipeline/campuses/ucb/fetch_programs.py

Berkeley's catalog runs on Coursedog, like UCSB's, so this is UCSB's
pipeline/fetch_programs.py with Berkeley's school, catalog and site (the
same values as fetch.py).

Writes  data/ucb/raw/programs.json
"""

import os
import sys

PIPELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, PIPELINE)

import fetch_programs as shared   # noqa: E402  (pipeline/fetch_programs.py)

import importlib.util             # noqa: E402

# (This folder's fetch.py, for the catalog's ids; "import fetch" would find UCSB's.)
_spec = importlib.util.spec_from_file_location("ucb_fetch", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fetch.py"))
ucb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ucb)

shared.SCHOOL = ucb.SCHOOL
shared.CATALOG_ID = ucb.CATALOG_ID
shared.EFFECTIVE_DATE = ucb.EFFECTIVE_DATE
shared.OUTPUT_FILE = os.path.join("data", "ucb", "raw", "programs.json")
shared.API = "https://app.coursedog.com/api/v1/cm/" + ucb.SCHOOL
shared.HEADERS = dict(shared.HEADERS, Origin=ucb.SITE, Referer=ucb.SITE + "/",
                      **{"User-Agent": "prereq-planner (student project)"})



# Berkeley's program names repeat across degree levels ("Computer Science"
# is a BA and a PhD), so the degree fields are kept as well.
_shared_simplify = shared.simplify


def simplify(program):
    kept = _shared_simplify(program)
    fields = program.get("customFields") or {}
    kept.update({
        "degree": program.get("degreeDesignation") or program.get("catalogDescription") or "",
        "classification": program.get("nscClassification") or "",
        "level": program.get("level") or "",
        "career": fields.get("3iK2Q") or "",            # "Undergraduate" or "Graduate"
        "degree_label": fields.get("W1Fvq") or "",      # "Undergraduate BA"
        "code": program.get("code") or "",
        "long_name": program.get("longName") or "",
    })
    return kept


def get_programs():
    """UCSB's request, with Berkeley's degree fields among the columns."""
    programs, skip = [], 0
    while True:
        columns = ["name", "catalogDisplayName", "programGroupId", "id", "type", "departments", "requisites",
                   "effectiveStartDate", "status", "customFields", "degreeDesignation", "catalogDescription",
                   "nscClassification", "level", "code", "longName"]
        url = (shared.API + "/programs/search/%24filters?catalogId=" + shared.CATALOG_ID
               + "&skip=%d&limit=400&sortBy=name" % skip
               + "&effectiveDatesRange=%s%%2C%s" % (shared.EFFECTIVE_DATE, shared.EFFECTIVE_DATE)
               + "&columns=" + "%2C".join(columns))
        page = shared.request(url, {"condition": "AND", "filters": []})
        programs.extend(page["data"])
        print("  programs: %d of %d" % (len(programs), page["listLength"]))
        skip += 400
        if skip >= page["listLength"]:
            return programs


shared.simplify = simplify
shared.get_programs = get_programs


if __name__ == "__main__":
    shared.main()
