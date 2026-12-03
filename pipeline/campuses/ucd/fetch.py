"""
fetch.py (UC Davis): download the General Catalog's course and program pages.

    python pipeline/campuses/ucd/fetch.py [courses|programs|all]

Reads   https://catalog.ucdavis.edu/sitemap.xml                    the list of pages
        https://catalog.ucdavis.edu/courses-subject-code/ecs/      one page per subject,
                                                                   every course in it
        https://catalog.ucdavis.edu/departments-programs-degrees/computer-science/computer-science-bs/
                                                                   one page per major or minor
Writes  data/ucd/raw/courses/<ecs>.html                            the pages, as downloaded
        data/ucd/raw/programs/<computer-science__computer-science-bs>.html
        data/ucd/raw/pages.json                                    the pages found

UC Davis's catalog runs on CourseLeaf (robots.txt allows these pages). A
subject page holds every course of the subject, each with its
"Prerequisite(s):" line; a program page holds the requirements as tables of
courses. About 230 subject pages and 190 program pages.

A page already saved isn't downloaded again, so the script can be stopped
and started; delete data/ucd/raw to fetch a new catalog year. Four requests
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

SITE = "https://catalog.ucdavis.edu"
RAW_DIR = os.path.join("data", "ucd", "raw")
WORKERS = 4
PAUSE_SECONDS = 0.25
USER_AGENT = "prereq-planner (student project)"
# A major or minor's page ends in its degree: ".../computer-science-bs/".
PROGRAM_PAGE = re.compile(r"/departments-programs-degrees/([^/]+)/([^/]+-(?:ab|bs|ba|bfa|bsn|minor))/$")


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
    """The subject and program pages the sitemap lists, as {name: url}."""
    sitemap = download(SITE + "/sitemap.xml")
    urls = re.findall(r"<loc>(.*?)</loc>", sitemap)
    courses, programs = {}, {}
    for url in urls:
        subject = re.search(r"/courses-subject-code/([^/]+)/$", url)
        if subject:
            courses[subject.group(1)] = url
        program = PROGRAM_PAGE.search(url)
        if program:
            programs[program.group(1) + "__" + program.group(2)] = url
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
