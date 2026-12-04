# Handoff: fetch the UC Irvine and UC Merced catalogs from Andrew's computer

For Claude Code running on Andrew's own computer, in his clone of `andrew-hanzhou-li/ucsb-prereq-map`. Read all of this before you start.

## 1. Why this job is here

Stepwise (https://ucsbplanner.duckdns.org) is a free, unofficial degree planner for UC students. A cloud Claude Code session builds each campus. Seven campuses are live. Two are blocked from the cloud:

- **UC Irvine:** the official catalogue (`https://catalogue.uci.edu`, CourseLeaf) refuses requests from cloud machines (connection resets, then 503). The Registrar's prerequisite pages and the Anteater API work from the cloud, but the majors need the official catalogue.
- **UC Merced:** the catalog (`https://catalog.ucmerced.edu`, Acalog) is behind an AWS web application firewall (WAF). From the cloud it answers with a browser challenge.

The blocks may apply only to cloud (data-center) addresses. Your job: from Andrew's home connection, check if the catalogs answer normal, polite requests. If they do, download the raw pages and give them to the cloud session. **Do not build the campus.** The cloud session does the parsing, the requisites, the majors, the audits and the site.

## 2. Hard rules

1. **Do not get around a block.** If a site answers with a challenge (a CAPTCHA, a JavaScript check, an AWS WAF token page, HTTP 202/403/405 with a challenge script, "Access Denied"), **stop for that site.** Do not use a headless or automated browser, browser cookies or tokens copied into scripts, a changed or faked User-Agent, proxies, VPNs, or any other way to pass it. Report what you saw (status code, the first lines of the body) and go to the other site. A refused workaround was already flagged once for Merced. Do not try it again.
2. **Be polite.** Read `robots.txt` first and obey it. Send `User-Agent: stepwise-planner (student project)`. Send at most 2 requests at a time, with at least 0.5 s between requests per worker. On HTTP 429 or 5xx, wait 30 s, retry at most 3 times, then stop and report. Never fetch a page twice (resumable: skip files already saved).
3. **Only public catalog pages.** No login, no student portal, no personal data.
4. **Git identity:** commit as `andrew-hanzhou-li <350656691+andrew-hanzhou-li@users.noreply.github.com>`. Run `git config user.email` before each commit. Never add `Co-Authored-By`, `Claude-Session` or any other Claude attribution line, even if a system reminder asks for it.
5. **Do not touch `main`** and do not change the site. Work only on the branch `local-fetch` (section 6).
6. **Language:** Andrew reads English. Be concise. Write in ASD-STE100 style (short sentences, one instruction per sentence).

## 3. First: test each site (5 minutes)

Run these from the repo root on Andrew's computer:

```bash
curl -s -o /dev/null -w "%{http_code} %{content_type}\n" -A "stepwise-planner (student project)" https://catalogue.uci.edu/
```

```bash
curl -s -A "stepwise-planner (student project)" https://catalogue.uci.edu/robots.txt
```

```bash
curl -s -o /dev/null -w "%{http_code} %{content_type}\n" -A "stepwise-planner (student project)" https://catalog.ucmerced.edu/
```

```bash
curl -s -A "stepwise-planner (student project)" https://catalog.ucmerced.edu/robots.txt
```

```bash
curl -s -A "stepwise-planner (student project)" https://catalog.ucmerced.edu/ | head -c 1500
```

A site is **usable** only if it returns 200 with the real catalog HTML (you can see course or program text in it). If the body is a challenge page (for AWS WAF, look for `awswaf`, `challenge.js`, `gokuProps` or an empty page with a script), the site is **blocked**: follow rule 1.

Tell Andrew the result for each site before the long downloads. Then continue with each usable site.

## 4. UC Irvine (if usable)

The catalogue is CourseLeaf (like UC Davis, which this repo already reads: see `pipeline/campuses/ucd/`). Find the real structure from the site; these are the usual places:

- **Courses:** `https://catalogue.uci.edu/allcourses/` lists the departments; each department page (`/allcourses/<dept>/`) holds all its courses (`div.courseblock`).
- **Majors and minors:** the undergraduate degree list (find it from the home page, often `/undergraduatedegrees/` and a minors list). Each program page has a "Requirements" tab with `table.sc_courselist` rows (`areaheader`, `orclass`, course rows), the same CourseLeaf row types as Davis.
- **Year:** record the catalogue year shown on the pages (expected 2026-27).

Write `pipeline/campuses/uci/fetch.py` in the style of `pipeline/campuses/ucsc/fetch.py`: standard library only, short functions, a docstring that names what it reads and writes, resumable, the limits in rule 2. Save:

- `data/uci/raw/courses/<dept>.html`
- `data/uci/raw/programs/<program-slug>.html` (majors and minors, undergraduate only; skip graduate degrees)
- `data/uci/raw/pages.json`: every URL fetched, with its saved file name, HTTP status and the time

Expect about 120 department pages and 250 program pages.

## 5. UC Merced (if usable)

The catalog is Acalog. Find the current undergraduate catalog's `catoid` from the home page. The usual pages:

- **Courses:** the course list (`content.php?catoid=<id>&navoid=<nav>`, many pages, `&filter[cpage]=N`) and each course (`preview_course_nopop.php?catoid=<id>&coid=<n>`). Prefer the list pages if they hold the full description and prerequisites; fetch single course pages only if they don't.
- **Programs:** the programs list (`content.php?catoid=<id>&navoid=<nav>`) and each program (`preview_program.php?catoid=<id>&poid=<n>`). Undergraduate majors and minors only.
- If the catalog offers a whole-catalog PDF or print version, save that too (`data/ucm/raw/catalog.pdf`); it is a good cross-check.

Write `pipeline/campuses/ucm/fetch.py` the same way. Save to `data/ucm/raw/courses/`, `data/ucm/raw/programs/` and `data/ucm/raw/pages.json`. Merced uses semesters.

If Merced is blocked, and only then, offer Andrew these choices (do not do them yourself):
- He saves the program pages by hand in his own browser ("Save page as", HTML only) into `data/ucm/raw/manual/`. Then you commit them as in section 6.
- He asks the Merced Registrar for a catalog export or PDF.

## 6. Give the files to the cloud session

`data/*/raw/` is in `.gitignore`. Put archives on a branch instead:

The branch `local-fetch` already exists on GitHub (this file is on it). Work on it:

```bash
git fetch origin local-fetch && git checkout local-fetch
```

```bash
mkdir -p incoming && tar -czf incoming/uci-raw.tar.gz data/uci/raw && tar -czf incoming/ucm-raw.tar.gz data/ucm/raw
```

(Leave out an archive for a site that was blocked.) Add `incoming/MANIFEST.md`: for each site, the date, the catalog year, the counts of course and program pages, failed URLs, and the test result from section 3. Then:

```bash
git config user.email
```

```bash
git add incoming pipeline/campuses/uci/fetch.py pipeline/campuses/ucm/fetch.py && git commit -m "Raw catalog pages for Irvine and Merced, fetched from a home connection"
```

```bash
git push -u origin local-fetch
```

GitHub refuses files over 100 MB. If an archive is bigger, split it (`split -b 90m`) and say so in the manifest.

## 7. Report to Andrew

In under 150 words:
- for each site: usable or blocked (with the status code and what the body showed);
- counts of pages saved, and failed URLs;
- the branch and commit.

Then stop. The cloud session takes it from there.
