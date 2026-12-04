"""
fetch.py (UC Santa Cruz): download the General Catalog's course and program pages.

    python pipeline/campuses/ucsc/fetch.py [courses|programs|all]

Reads   https://catalog.ucsc.edu/en/current/general-catalog/courses
                                    the list of subjects; each subject page
                                    holds every course of the subject
        https://catalog.ucsc.edu/en/current/general-catalog/academic-programs/bachelors-degrees
        https://catalog.ucsc.edu/en/current/general-catalog/academic-programs/undergraduate-minors
                                    the lists of majors and minors; each
                                    program page holds its requirements
Writes  data/ucsc/raw/courses/<cse-computer-science-and-engineering>.html
        data/ucsc/raw/programs/<computer-science-and-engineering__computer-science-bs>.html
        data/ucsc/raw/pages.json    the pages found

UC Santa Cruz's catalog runs on SmartCatalog (robots.txt allows these pages).
About 90 subject pages and 120 program pages.

A page already saved isn't downloaded again, so the script can be stopped
and started; delete data/ucsc/raw to fetch a new catalog year. Four requests
run at a time with a pause in each, to stay gentle on the server.
"""

import concurrent.futures
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

SITE = "https://catalog.ucsc.edu"
CATALOG = "/en/current/general-catalog"
RAW_DIR = os.path.join("data", "ucsc", "raw")
WORKERS = 4
PAUSE_SECONDS = 0.25
USER_AGENT = "prereq-planner (student project)"
SUBJECT_LINK = re.compile(r'href="(%s/courses/([a-z0-9]+-[a-z0-9-]+))"' % CATALOG)
# A major or minor's page sits under its department and ends in its degree:
# ".../academic-units/baskin-engineering/computer-science-and-engineering/computer-science-bs".
PROGRAM_LINK = re.compile(r'href="(%s/academic-units/[^"]*/([^/"]+)/([^/"]+))"' % CATALOG)


def download(url, attempts=4):
    """The response's text. Tries again after a growing wait if the server
    or the network fails; gives up (raises) after `attempts` tries."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == attempts:
                raise
            print("  retrying %s (%s)" % (url, error))
            time.sleep(3 * attempt)


def find_pages():
    """The subject and program pages the catalog's lists link to, as {name: url}."""
    courses, programs = {}, {}
    for path, name in SUBJECT_LINK.findall(download(SITE + CATALOG + "/courses")):
        courses[name] = SITE + path
    for listing in ("bachelors-degrees", "undergraduate-minors"):
        page = download(SITE + CATALOG + "/academic-programs/" + listing)
        for path, department, program in PROGRAM_LINK.findall(page):
            programs[department + "__" + program] = SITE + path
    return {"courses": courses, "programs": programs}


def save(kind, name, url):
    """Download one page unless it is saved already. Returns an error, or None."""
    path = os.path.join(RAW_DIR, kind, name + ".html")
    if os.path.exists(path):
        return None
    try:
        text = download(url)
    except Exception as error:      # (one bad page shouldn't stop the rest)
        return "%s: %s" % (url, error)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    time.sleep(PAUSE_SECONDS)
    return None


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what not in ("courses", "programs", "all"):
        sys.exit(__doc__)
    pages = find_pages()
    os.makedirs(RAW_DIR, exist_ok=True)
    with open(os.path.join(RAW_DIR, "pages.json"), "w", encoding="utf-8") as f:
        json.dump(pages, f, indent=1, sort_keys=True)
    kinds = ["courses", "programs"] if what == "all" else [what]
    for kind in kinds:
        os.makedirs(os.path.join(RAW_DIR, kind), exist_ok=True)
        jobs = sorted(pages[kind].items())
        print("%s: %d pages" % (kind, len(jobs)))
        with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
            errors = [e for e in pool.map(lambda job: save(kind, *job), jobs) if e]
        for error in errors:
            print("  failed: " + error)
        print("%s: done, %d failed" % (kind, len(errors)))


if __name__ == "__main__":
    main()
