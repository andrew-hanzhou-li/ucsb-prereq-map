"""
fetch_past_grades.py: download past grade counts into data/grades/raw/
(gitignored). build_past_grades.py reads them.

    python3 pipeline/fetch_past_grades.py            (both campuses)
    python3 pipeline/fetch_past_grades.py --campus uci

Sources (both public; see docs/PLAN-all-uc.md, "Past grades"):
  ucsb  The Daily Nexus "grades-data" repository on GitHub: courseGrades.csv,
        grade counts per course and instructor from Public Records Act
        requests to the Registrar. Its README says: "All data is free to reuse."
  uci   Anteater API (anteaterapi.com, a free student-run API from ICS
        Student Council): /v2/rest/grades/raw, one call per year and quarter.
        Its limit is 1000 calls an hour; this makes about 80, one a second.
"""

import argparse
import json
import os
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "grades", "raw")

NEXUS_CSV = "https://raw.githubusercontent.com/dailynexusdata/grades-data/main/courseGrades.csv"
ANTEATER = "https://anteaterapi.com/v2/rest/grades/raw"
UCI_QUARTERS = ["Winter", "Spring", "Summer1", "Summer10wk", "Summer2", "Fall"]
UCI_FIRST_YEAR = 2014   # the API's data starts in Fall 2014


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "stepwise-degree-planner"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def fetch_ucsb():
    path = os.path.join(RAW, "ucsb_courseGrades.csv")
    with open(path, "wb") as f:
        f.write(get(NEXUS_CSV))
    print("ucsb:", path)


def fetch_uci():
    folder = os.path.join(RAW, "uci")
    os.makedirs(folder, exist_ok=True)
    this_year = time.gmtime().tm_year
    for year in range(UCI_FIRST_YEAR, this_year + 1):
        for quarter in UCI_QUARTERS:
            query = urllib.parse.urlencode({"year": year, "quarter": quarter})
            data = json.loads(get(ANTEATER + "?" + query))
            rows = data.get("data") or []
            with open(os.path.join(folder, "%d_%s.json" % (year, quarter)), "w") as f:
                json.dump(data, f)
            print("uci: %d %s: %d sections" % (year, quarter, len(rows)))
            time.sleep(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--campus", choices=["ucsb", "uci"])
    args = parser.parse_args()
    os.makedirs(RAW, exist_ok=True)
    if args.campus in (None, "ucsb"):
        fetch_ucsb()
    if args.campus in (None, "uci"):
        fetch_uci()


if __name__ == "__main__":
    main()
