"""
live_check.py: check the live site after a publish.

    python tests/live_check.py                       (https://stepwise.duckdns.org/)
    python tests/live_check.py https://example.org/  (another address)

The "Publish site" workflow runs this after each deploy. It:
  1. waits until every script that site/index.html loads is the same live
     as here (GitHub Pages can take a minute or two to serve a new deploy),
     at most 10 minutes;
  2. opens the first example major of every ready campus and checks that the
     map draws and that the page shows no script error.
It fails (exit code 1) if either step fails, so a broken deploy shows up as a
red run, not as a report from a user.
"""

import hashlib
import re
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

LIVE = "https://stepwise.duckdns.org/"
WAIT_SECONDS = 600


def fetch(url):
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "stepwise-live-check"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def local_scripts():
    """The scripts site/index.html loads, by name."""
    with open("site/index.html", encoding="utf-8") as f:
        return re.findall(r'<script src="([\w-]+\.js)"></script>', f.read())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def wait_for_new_version(base):
    """Wait until every live script matches this checkout's copy."""
    wanted = {}
    for name in local_scripts():
        with open("site/" + name, "rb") as f:
            wanted[name] = sha(f.read())
    deadline = time.time() + WAIT_SECONDS
    while True:
        old = []
        for name in wanted:
            try:
                # A query string gets past caches that still hold the old file.
                if sha(fetch(base + name + "?check=" + str(int(time.time())))) != wanted[name]:
                    old.append(name)
            except Exception as error:      # a network error: try again
                old.append(name)
                print("  fetch of %s failed: %s" % (name, error))
        if not old:
            return True
        if time.time() > deadline:
            print("  still old: " + ", ".join(old))
            return False
        print("  live %s not the new one yet; waiting 30 s" % ", ".join(old))
        time.sleep(30)


def wait_until(page, js, seconds=30):
    """Wait until `js` is true. (Not wait_for_function: the site's Content-Security-Policy
    stops it, and this check should see the site as a visitor's browser does.)"""
    end = time.time() + seconds
    while not page.evaluate(js):
        if time.time() > end:
            raise TimeoutError("%d s passed: %s" % (seconds, js))
        page.wait_for_timeout(100)


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else LIVE
    if not base.endswith("/"):
        base += "/"
    failures = []

    print("Waiting for the new version at " + base)
    if not wait_for_new_version(base):
        print("FAIL: the live scripts are still not this commit's after %d s" % WAIT_SECONDS)
        return 1

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base + "?check=" + str(int(time.time())) + "#campus")
        wait_until(page, "typeof CAMPUSES !== 'undefined' && typeof CAMPUS_DETAILS !== 'undefined'")
        campuses = page.evaluate("""() => CAMPUSES.filter(c => isReady(c.id))
            .map(c => [c.id, (CAMPUS_DETAILS[c.id].examples || [])[0]])""")
        for campus, example in campuses:
            if not example:
                continue
            stem = example[0]
            errors.clear()
            try:
                # (By way of an empty page: from one campus to the next the site
                # reloads itself, and until then the last campus's map is still there.)
                page.goto("about:blank")
                page.goto(base + "#" + campus + "/" + stem)
                wait_until(page, "document.querySelectorAll('.box').length > 0")
                boxes = page.evaluate("document.querySelectorAll('.box').length")
                if errors:
                    failures.append("%s %s: script error: %s" % (campus, stem, errors[0]))
                else:
                    print("ok   %-5s %-45s %d courses on the map" % (campus, stem, boxes))
            except Exception as error:
                failures.append("%s %s: the map did not draw (%s)" % (campus, stem, str(error).splitlines()[0]))
        browser.close()

    for line in failures:
        print("FAIL " + line)
    print("%d campuses checked, %d failed" % (len(campuses), len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
