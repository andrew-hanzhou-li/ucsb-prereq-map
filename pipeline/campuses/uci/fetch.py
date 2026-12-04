"""
fetch.py (UC Irvine): download the General Catalogue's course and program pages.

    python pipeline/campuses/uci/fetch.py [courses|programs|all]

Reads   https://catalogue.uci.edu/allcourses/              the list of subjects
        https://catalogue.uci.edu/allcourses/compsci/      one page per subject,
                                                           every course in it
        https://catalogue.uci.edu/undergraduatedegrees/    the list of
                                                           undergraduate majors
                                                           and minors
        https://catalogue.uci.edu/sitemap.xml              for the pages the two
                                                           lists leave out
        https://catalogue.uci.edu/.../statistics_minor/    one page per major or
                                                           minor; its
                                                           "Requirements" tab
                                                           is in the same page
Writes  data/uci/raw/index/<allcourses>.html               the list pages and
                                                           the sitemap (.html
                                                           name, XML inside)
        data/uci/raw/courses/<compsci>.html                the pages, as
        data/uci/raw/programs/<statistics_minor>.html      downloaded
        data/uci/raw/pages.json                            every URL fetched,
                                                           with its file,
                                                           HTTP status and time

UC Irvine's catalogue runs on CourseLeaf, like UC Davis. The script reads
robots.txt first and skips any page it disallows (in Dec 2026 it allowed
all of these). A subject page holds every course as a div.courseblock; a
program page holds the requirements as table.sc_courselist rows. About 150
subject pages and 170 program pages (the degree list repeats each link).

A page already saved isn't downloaded again, so the script can be stopped
and started; delete data/uci/raw to fetch a new catalogue year. Two
requests run at a time, each worker waits 0.5 s between its requests. On
HTTP 429 or 5xx it waits 30 s and tries again, at most 3 times; then the
whole run stops, so we never hammer a server that is struggling.
"""

import concurrent.futures
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser

SITE = "https://catalogue.uci.edu"
RAW_DIR = os.path.join("data", "uci", "raw")
WORKERS = 2
PAUSE_SECONDS = 0.5
BUSY_WAIT_SECONDS = 30
BUSY_RETRIES = 3
USER_AGENT = "stepwise-planner (student project)"
SUBJECT_LINK = re.compile(r'href="/allcourses/([a-z0-9_]+)/"')
# A major or minor ends in its degree: ".../statistics_minor/", ".../art_ba/".
PROGRAM_LINK = re.compile(r'href="(/[a-z0-9_/]+?_(?:ba|bs|bfa|bmus|minor))/?"')

log_lock = threading.Lock()
log = []          # one entry per request, written to pages.json
missing_before = set()   # URLs an earlier run found missing (404): not asked again
stop = threading.Event()
robots = urllib.robotparser.RobotFileParser()


class ServerBusy(Exception):
    """The server kept answering 429 or 5xx; we stop the run."""


def download(url):
    """The page's text. Waits and retries on 429 or 5xx (rule: at most 3
    retries, 30 s apart); raises ServerBusy if it still fails."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(BUSY_RETRIES + 1):
        status = None
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                status = response.status
                text = response.read().decode("utf-8", errors="replace")
            return status, text
        except urllib.error.HTTPError as error:
            status = error.code
            if status != 429 and status < 500:
                return status, None      # 404 and the like: not worth a retry
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            status = str(error)
        finally:
            record(url, status)
        if attempt < BUSY_RETRIES:
            print("  %s answered %s; waiting %d s" % (url, status, BUSY_WAIT_SECONDS))
            time.sleep(BUSY_WAIT_SECONDS)
    raise ServerBusy("%s still answered %s after %d retries" % (url, status, BUSY_RETRIES))


def record(url, status, file=None):
    """Add one request to the log that becomes pages.json."""
    with log_lock:
        log.append({"url": url, "status": status, "file": file,
                    "time": time.strftime("%Y-%m-%dT%H:%M:%S")})


def name_file(url, path):
    """Note in the log which file the last request to `url` was saved as."""
    with log_lock:
        for entry in reversed(log):
            if entry["url"] == url:
                entry["file"] = path.replace(os.sep, "/")
                return


def save(kind, name, url):
    """Download one page unless it is saved already. Returns an error, or None."""
    path = os.path.join(RAW_DIR, kind, name + ".html")
    if os.path.exists(path):
        return None
    if url in missing_before:
        return "%s: HTTP 404 (in an earlier run)" % url
    if not robots.can_fetch(USER_AGENT, url):
        return "%s: robots.txt disallows it" % url
    if stop.is_set():
        return "%s: skipped, the run was stopped" % url
    try:
        status, text = download(url)
    except ServerBusy as error:
        stop.set()
        return str(error)
    time.sleep(PAUSE_SECONDS)
    if text is None:
        return "%s: HTTP %s" % (url, status)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    name_file(url, path)
    return None


def read_index(name, url):
    """A list page's text: from the saved copy if there is one."""
    os.makedirs(os.path.join(RAW_DIR, "index"), exist_ok=True)
    error = save("index", name, url)
    if error:
        sys.exit("Could not read the list page " + error)
    with open(os.path.join(RAW_DIR, "index", name + ".html"), encoding="utf-8") as f:
        return f.read()


def main_text(page):
    """The page's own content, without the menus around it."""
    start = page.find('id="textcontainer"')
    end = page.find("</main", start)
    return page[start:end] if start >= 0 else page


def add_program(programs, path):
    """Add one program page to {name: url}, named by the last part of its path."""
    url = SITE + path + "/"
    if url in programs.values():
        return
    parts = path.strip("/").split("/")
    name = parts[-1]
    if name in programs:
        name = parts[-2] + "__" + parts[-1]   # (two programs with one name)
    programs[name] = url


def read_robots():
    """Read robots.txt, so save() skips the pages it disallows. Stops the
    run if robots.txt can't be read, or if it asks for a crawl delay longer
    than our pause (then this script would be too fast for the site)."""
    status, text = download(SITE + "/robots.txt")
    if text is None:
        sys.exit("Could not read robots.txt (HTTP %s)" % status)
    robots.parse(text.splitlines())
    delay = robots.crawl_delay(USER_AGENT)
    if delay and delay > PAUSE_SECONDS * WORKERS:
        sys.exit("robots.txt asks for %s s between requests; this script is faster" % delay)


def find_pages():
    """The subject and program pages, as {name: url}: the ones the two list
    pages link to, plus the ones only the sitemap names. (In Dec 2026 the
    sitemap had 30 subjects missing from /allcourses/, and the degree list
    linked to old addresses for two minors.)"""
    courses, programs = {}, {}
    for subject in SUBJECT_LINK.findall(main_text(read_index("allcourses", SITE + "/allcourses/"))):
        courses[subject] = SITE + "/allcourses/" + subject + "/"
    degrees = read_index("undergraduatedegrees", SITE + "/undergraduatedegrees/")
    for path in PROGRAM_LINK.findall(main_text(degrees)):
        add_program(programs, path)
    sitemap = read_index("sitemap", SITE + "/sitemap.xml")
    for url in re.findall(r"<loc>https://catalogue\.uci\.edu/*(/[^<]*)</loc>", sitemap):
        subject = re.fullmatch(r"/allcourses/([a-z0-9_]+)/", url)
        if subject:
            courses.setdefault(subject.group(1), SITE + url)
        program = PROGRAM_LINK.fullmatch('href="%s"' % url)
        if program and not url.startswith("/allcourses/"):
            add_program(programs, program.group(1))
    return {"courses": courses, "programs": programs}


def read_old_log():
    """The requests of earlier runs, from pages.json; notes the 404s."""
    path = os.path.join(RAW_DIR, "pages.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        old = json.load(f)
    missing_before.update(entry["url"] for entry in old if entry["status"] == 404)
    return old


def write_log(old):
    """Write pages.json: the earlier runs' requests, then this run's."""
    with open(os.path.join(RAW_DIR, "pages.json"), "w", encoding="utf-8") as f:
        json.dump(old + log, f, indent=1)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what not in ("courses", "programs", "all"):
        sys.exit(__doc__)
    os.makedirs(RAW_DIR, exist_ok=True)
    old = read_old_log()
    try:
        read_robots()
        pages = find_pages()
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
    finally:
        write_log(old)
    if stop.is_set():
        sys.exit("Stopped: the server kept answering 429 or 5xx.")


if __name__ == "__main__":
    main()
