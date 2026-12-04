"""
fetch_terms.py (UC Irvine): the terms each course ran in, from Anteater API.

    python pipeline/campuses/uci/fetch_terms.py

Reads   data/uci/raw_courses.json             the subjects (extract.py)
Writes  data/uci/raw/terms/<subject>.json     {code: [terms]} per subject

The catalogue doesn't say when a course is offered. Anteater API
(anteaterapi.com, a free student-run API) serves UC Irvine's course data with
the list of terms each course was scheduled in, taken from the Registrar's
Schedule of Classes (WebSoc): "2025 Fall", "2026 Winter", "2026 Summer10wk".
extract.py turns the recent terms into "offered" quarters.

One request per page of 100 courses, half a second apart; a subject already
saved is skipped (delete its file to fetch it again).
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request

COURSES = os.path.join("data", "uci", "raw_courses.json")
OUT_DIR = os.path.join("data", "uci", "raw", "terms")
API = "https://anteaterapi.com/v2/rest/courses"
PAGE = 100
DELAY = 0.5


def page_of(subject, skip):
    query = urllib.parse.urlencode({"department": subject, "take": PAGE, "skip": skip})
    request = urllib.request.Request(API + "?" + query, headers={"User-Agent": "stepwise-degree-planner"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response).get("data") or []
        except OSError as error:
            print("  retry %s (%s)" % (subject, error))
            time.sleep(5 * (attempt + 1))
    raise SystemExit("Could not fetch %s" % subject)


def main():
    sys.stdout.reconfigure(errors="replace")
    with open(COURSES, encoding="utf-8") as f:
        subjects = sorted({c["subject"] for c in json.load(f)["courses"]})
    os.makedirs(OUT_DIR, exist_ok=True)
    for subject in subjects:
        path = os.path.join(OUT_DIR, subject.replace("/", "_").replace(" ", "_") + ".json")
        if os.path.exists(path):
            continue
        terms, skip = {}, 0
        while True:
            rows = page_of(subject, skip)
            time.sleep(DELAY)
            for row in rows:
                terms["%s %s" % (row["department"], row["courseNumber"])] = row.get("terms") or []
            if len(rows) < PAGE:
                break
            skip += PAGE
        with open(path, "w", encoding="utf-8") as f:
            json.dump(terms, f, indent=0, ensure_ascii=False)
        print("%s: %d courses" % (subject, len(terms)))


if __name__ == "__main__":
    main()
