"""
fetch.py (UC Riverside): download the General Catalog and the class schedule.

    python pipeline/campuses/ucr/fetch.py [catalog|schedule|all]

Reads   https://documents.ucr.edu/registrar/UCR_Catalog_2026-2027_Updated_V2.pdf
                                    the 2026-27 General Catalog, a 654-page
                                    PDF; courses, requisites and every
                                    major's requirements are in it
        https://registrationssb.ucr.edu/StudentRegistrationSsb/ssb/...
                                    the class schedule (Banner 9): which
                                    courses ran in each recent term
Writes  data/ucr/raw/catalog.pdf
        data/ucr/raw/catalog.txt    the PDF's text in reading order
                                    (pdftotext, from poppler-utils)
        data/ucr/raw/schedule/<202640>.json
                                    {"term", "name", "courses": {"CS 010A": "Computer Science I", ...}}

Riverside publishes its catalog only as a PDF. Its columns come out in the
right order with pdftotext's default (not -layout) mode.

The registrar puts a corrected edition under a new name and takes the old one
away (the site's links then lead nowhere): look for the current link on
registrar.ucr.edu/registering/catalog and change CATALOG_URL here, in extract.py,
in build_majors.py and in site/campus.js. The page numbers can move too.

A file already saved isn't downloaded again; delete it to fetch it anew.
The schedule is read one page of 500 sections at a time, with a pause
between requests, to stay gentle on the server.
"""

import http.cookiejar
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

CATALOG_URL = "https://documents.ucr.edu/registrar/UCR_Catalog_2026-2027_Updated_V2.pdf"
BANNER = "https://registrationssb.ucr.edu/StudentRegistrationSsb/ssb"
RAW_DIR = os.path.join("data", "ucr", "raw")
USER_AGENT = "prereq-planner (student project)"
PAUSE_SECONDS = 0.5
PAGE_SIZE = 500
# The terms to read: two recent years, so "offered" reflects the courses
# that actually run (Fall 2024 to Spring 2026, plus summers).
TERMS = ["202440", "202510", "202520", "202530", "202540", "202610", "202620", "202630", "202640"]


def fetch_catalog():
    """The PDF and its text."""
    pdf = os.path.join(RAW_DIR, "catalog.pdf")
    if not os.path.exists(pdf):
        print("Downloading the catalog PDF (about 40 MB)")
        request = urllib.request.Request(CATALOG_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=600) as response, open(pdf, "wb") as out:
            out.write(response.read())
    text = os.path.join(RAW_DIR, "catalog.txt")
    if not os.path.exists(text):
        subprocess.run(["pdftotext", pdf, text], check=True)
    print("Catalog:", pdf, text)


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
    path = os.path.join(RAW_DIR, "schedule", term + ".json")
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


def fetch_schedule():
    os.makedirs(os.path.join(RAW_DIR, "schedule"), exist_ok=True)
    opener = banner_opener()
    terms = json.loads(banner_get(opener, "/classSearch/getTerms?searchTerm=&offset=1&max=30"))
    names = {t["code"]: t["description"].replace(" (View Only)", "") for t in terms}
    for term in TERMS:
        fetch_term(term, names)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    os.makedirs(RAW_DIR, exist_ok=True)
    if what in ("catalog", "all"):
        fetch_catalog()
    if what in ("schedule", "all"):
        fetch_schedule()


if __name__ == "__main__":
    main()
