"""
fetch_ge_ucsb.py: the general education areas of every UCSB course.

The UCSB catalog (Coursedog, the same API as fetch.py) stores them in two
custom fields:
    generalSubjectAreas   "A1" "A2" "B" "C" "D" "E" "F" "G" (and "H" in old lists)
    specialSubjectAreas   "WRT" writing, "ETH" ethnicity, "EUR" European
                          traditions, "NWC" world cultures, "QNT" quantitative
                          relationships, "AMH" American history and institutions

    python3 pipeline/fetch_ge_ucsb.py

Writes data/ge/ucsb_courses.json: {"fetched_at", "courses": {"ANTH 2": ["D", "NWC"], ...}}.
About 9 requests, one second apart. build_ge.py turns it into site/data/ucsb/ge.json.
"""

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch   # noqa: E402  (the catalog id, date and filter)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT = os.path.join(ROOT, "data", "ge", "ucsb_courses.json")
COLUMNS = ["code", "subjectCode", "courseNumber",
           "customFields.generalSubjectAreas", "customFields.specialSubjectAreas"]


def page(skip):
    url = (f"https://app.coursedog.com/api/v1/cm/{fetch.SCHOOL}/courses/search/%24filters"
           f"?catalogId={fetch.CATALOG_ID}&skip={skip}&limit={fetch.PAGE_SIZE}&orderBy=code"
           f"&formatDependents=false&effectiveDatesRange={fetch.EFFECTIVE_DATE}%2C{fetch.EFFECTIVE_DATE}"
           f"&ignoreEffectiveDating=false&ignoreTotalCount=false&columns={'%2C'.join(COLUMNS)}")
    request = urllib.request.Request(url, data=json.dumps(fetch.FILTERS).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "Origin": "https://catalog.ucsb.edu",
        "Referer": "https://catalog.ucsb.edu/", "User-Agent": "ucsb-prereq-planner (student project)"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def main():
    courses, skip, total = {}, 0, None
    while total is None or skip < total:
        data = page(skip)
        total = data.get("listLength", 0)
        for raw in data.get("data", []):
            code = f"{(raw.get('subjectCode') or '').strip()} {(raw.get('courseNumber') or '').strip()}"
            custom = raw.get("customFields") or {}
            areas = [a for a in (custom.get("generalSubjectAreas") or []) if a]
            special = [a for a in (custom.get("specialSubjectAreas") or []) if a]
            if areas or special:
                courses[code] = sorted(set(areas)) + sorted(set(special))
        skip += fetch.PAGE_SIZE
        time.sleep(1)
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "w") as f:
        json.dump({"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "courses": dict(sorted(courses.items()))}, f, indent=0)
    print("%d of %d courses have a GE area" % (len(courses), total))


if __name__ == "__main__":
    main()
