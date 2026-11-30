"""
fetch.py (UC Berkeley): download the Undergraduate Catalog's courses.

    python pipeline/campuses/ucb/fetch.py

Reads   https://app.coursedog.com/api/v1/cm/ucberkeley_peoplesoft/courses/search/$filters
        (the same requests undergraduate.catalog.berkeley.edu makes for its
        course pages; Berkeley's catalog runs on Coursedog, like UCSB's)
Writes  data/ucb/raw/courses.json      every active course, as downloaded

To find the values below for a new catalog year: open
undergraduate.catalog.berkeley.edu/courses with the browser's developer
tools (Network tab) and look at the request to app.coursedog.com; copy its
catalogId and effectiveDatesRange.
"""

import json
import os
import time
import urllib.parse
import urllib.request

SCHOOL = "ucberkeley_peoplesoft"
CATALOG_ID = "hMSTjIplK6VX5nnJn7ZE"            # 2026-27 Undergraduate Catalog
EFFECTIVE_DATE = "2027-05-24"                  # a date inside that catalog year
SITE = "https://undergraduate.catalog.berkeley.edu"
PAGE_SIZE = 1000
OUTPUT = os.path.join("data", "ucb", "raw", "courses.json")
COLUMNS = ["code", "longName", "subjectCode", "courseNumber", "career", "credits", "requisites", "description",
           "customFields", "crossListedCourses", "departments", "status", "courseGroupId"]

# The catalog site's own filter: active, approved courses it prints (not Law,
# not other campuses, not UCEAP).
FILTERS = {"condition": "AND", "filters": [{"id": "QAg3zukO", "condition": "and", "filters": [
    {"id": "status-course", "condition": "field", "name": "status", "inputType": "select", "group": "course",
     "type": "is", "value": "Active", "customField": False},
    {"id": "departments-course", "condition": "field", "name": "departments", "inputType": "select", "group": "course",
     "type": "doesNotContain", "value": ["LAW"], "customField": False},
    {"id": "departments-course", "condition": "field", "name": "departments", "inputType": "select", "group": "course",
     "type": "doesNotContain", "value": ["NONUCB"], "customField": False},
    {"id": "departments-course", "condition": "field", "name": "departments", "inputType": "select", "group": "course",
     "type": "doesNotContain", "value": ["UCEAP"], "customField": False},
    {"id": "catalogPrint-course", "condition": "field", "name": "catalogPrint", "inputType": "boolean", "group": "course",
     "type": "is", "value": True, "customField": False},
    {"id": "courseApproved-course", "condition": "field", "name": "courseApproved", "inputType": "select",
     "group": "course", "type": "is", "value": "Approved", "customField": False},
]}]}


def page(skip):
    url = ("https://app.coursedog.com/api/v1/cm/%s/courses/search/%%24filters?catalogId=%s&skip=%d&limit=%d"
           "&orderBy=code&formatDependents=false&effectiveDatesRange=%s%%2C%s&ignoreEffectiveDating=false"
           "&ignoreTotalCount=false&columns=%s") % (SCHOOL, CATALOG_ID, skip, PAGE_SIZE, EFFECTIVE_DATE, EFFECTIVE_DATE,
                                                     urllib.parse.quote(",".join(COLUMNS)))
    request = urllib.request.Request(url, data=json.dumps(FILTERS).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "Origin": SITE, "Referer": SITE + "/",
        "User-Agent": "prereq-planner (student project)"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def main():
    courses, skip = [], 0
    while True:
        got = page(skip)
        courses.extend(got["data"])
        print("%d of %d" % (len(courses), got["listLength"]))
        skip += PAGE_SIZE
        if skip >= got["listLength"] or not got["data"]:
            break
        time.sleep(1)
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump({"catalog_id": CATALOG_ID, "courses": courses}, f, ensure_ascii=False)
    print("Wrote %s: %d courses" % (OUTPUT, len(courses)))


if __name__ == "__main__":
    main()
