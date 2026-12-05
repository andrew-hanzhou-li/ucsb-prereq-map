"""
fetch_terms.py (UC Merced): which courses ran in each recent semester.

    python pipeline/campuses/ucm/fetch_terms.py

Reads   https://reg-prod.ec.ucmerced.edu/StudentRegistrationSsb/ssb/...
                                    the class schedule (Banner 9)
Writes  data/ucm/raw/schedule/<202630>.json
                                    {"term", "name", "sections", "courses": {"CSE 030": "Data Structures", ...}}

The catalog (catalog.ucmerced.edu) answers a cloud machine with a firewall
challenge, so its pages were saved on Andrew's computer
(data/ucm/raw/catalog_clean.json). The class schedule is a separate server
that answers, and gives the semesters each course ran in. This is the
Riverside reader (pipeline/campuses/ucr/fetch.py) pointed at Merced: one page
of 500 sections at a time, with a pause between requests. A term already
saved isn't fetched again; delete its file to fetch it anew.
"""

import http.cookiejar
import json
import os
import time
import urllib.parse
import urllib.request

BANNER = "https://reg-prod.ec.ucmerced.edu/StudentRegistrationSsb/ssb"
RAW_DIR = os.path.join("data", "ucm", "raw", "schedule")
USER_AGENT = "prereq-planner (student project)"
PAUSE_SECONDS = 0.5
PAGE_SIZE = 500
# Fall 2024 to Spring 2027, with the summers (Merced: 10 Spring, 20 Summer, 30 Fall).
TERMS = ["202430", "202510", "202520", "202530", "202610", "202620", "202630", "202710"]


def banner_opener():
    """A URL opener that keeps Banner's session cookie (the chosen term
    lives in the session)."""
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [("User-Agent", USER_AGENT)]
    return opener


def banner_get(opener, path, data=None, attempts=4):
    for attempt in range(1, attempts + 1):
        try:
            with opener.open(BANNER + path, data=data, timeout=120) as response:
                return response.read().decode("utf-8", errors="replace")
        except OSError as error:
            if attempt == attempts:
                raise
            print("  retrying %s (%s)" % (path, error))
            time.sleep(5 * attempt)


def fetch_term(term, names):
    """Every course with a section in the term: {code: title}."""
    path = os.path.join(RAW_DIR, term + ".json")
    if os.path.exists(path):
        return
    opener = banner_opener()
    banner_get(opener, "/term/search?mode=search", data=urllib.parse.urlencode({"term": term}).encode())
    courses = {}
    offset = 0
    total = None
    while total is None or offset < total:
        query = urllib.parse.urlencode({"txt_term": term, "pageOffset": offset, "pageMaxSize": PAGE_SIZE,
                                        "sortColumn": "subjectDescription", "sortDirection": "asc"})
        page = json.loads(banner_get(opener, "/searchResults/searchResults?" + query))
        total = page.get("totalCount") or 0
        for section in page.get("data") or []:
            code = "%s %s" % (section["subject"].strip(), section["courseNumber"].strip())
            courses.setdefault(code, (section.get("courseTitle") or "").strip())
        offset += PAGE_SIZE
        time.sleep(PAUSE_SECONDS)
    with open(path, "w") as out:
        json.dump({"term": term, "name": names.get(term, term), "sections": total,
                   "courses": dict(sorted(courses.items()))}, out, indent=1)
    print("  %s %s: %d sections, %d courses" % (term, names.get(term, ""), total, len(courses)))


def main():
    os.makedirs(RAW_DIR, exist_ok=True)
    opener = banner_opener()
    terms = json.loads(banner_get(opener, "/classSearch/getTerms?searchTerm=&offset=1&max=30"))
    names = {t["code"]: t["description"].replace(" (View Only)", "") for t in terms}
    for term in TERMS:
        fetch_term(term, names)


if __name__ == "__main__":
    main()
