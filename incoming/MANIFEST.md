# Incoming raw catalog pages

Fetched on Dec 4, 2026 from Andrew's home connection, by `HANDOFF-local-fetch-irvine-merced.md`.
All requests used `User-Agent: stepwise-planner (student project)` and obeyed robots.txt.

## UC Irvine: usable, fetched

- **Test (section 3):** `https://catalogue.uci.edu/` answered `200 text/html; charset=UTF-8` with the real catalogue. No challenge.
- **robots.txt:** no crawl-delay. It allows `/allcourses/`, the program pages and `/sitemap.xml`.
- **Catalogue year:** 2026-27 ("2026-27 Edition" on every page).
- **Archive:** `incoming/uci-raw.tar.gz` (13.9 MB, holds `data/uci/raw/`, 49 MB unpacked). No split needed.
- **Script:** `pipeline/campuses/uci/fetch.py` (2 workers, 0.5 s pause per worker, 30 s wait on 429/5xx).
- **Time:** 2026-12-04 02:14 to 02:19 (local time, PST). Times in `pages.json` are local too.

| What | Count | Where |
|---|---|---|
| Subject (course) pages | 153 | `data/uci/raw/courses/<subject>.html` |
| Courses on them (`div.courseblock`) | 5,961 | |
| Program pages (undergraduate majors and minors) | 165 | `data/uci/raw/programs/<slug>.html` |
| List pages | 3 | `data/uci/raw/index/` (`allcourses`, `undergraduatedegrees`, `sitemap`; the sitemap is XML in a `.html` file) |
| Requests | 325 (322 HTTP 200, 3 HTTP 404) | `data/uci/raw/pages.json` |

Each URL was requested once. No 429 or 5xx answers. The last request is `robots.txt`: the script now reads it first and skips any page it disallows. It was added after the pages were fetched, and the re-run downloaded nothing new.

**Sources of the page lists.**
- Subjects: the 123 subjects on `/allcourses/`, plus 30 that only `sitemap.xml` names. Those 30 pages have no courses on them (old subjects and School of Medicine codes, such as `anesth`, `hindi`, `womn_st`). Five subjects on `/allcourses/` also have no courses: `cbems`, `linguis`, `mgmt_hc`, `pp_d`, `pub_pol`. So 35 of the 153 subject pages are empty.
- Programs: every `_ba`, `_bs`, `_bfa`, `_bmus` and `_minor` link on `/undergraduatedegrees/`, plus two minors that only the sitemap names. Graduate degrees are left out.
- Program file names are the last part of the URL (for example `statistics_minor`). The full URL is in `pages.json`.

**Failed URLs (HTTP 404).** The degree list links to these, but the pages do not exist. This is a fault in the catalogue, not in the fetch:
- `https://catalogue.uci.edu/interdisciplinarystudies/globalmiddleeaststudies_ba/` (no Global Middle East Studies page in the sitemap either)
- `https://catalogue.uci.edu/interdisciplinarystudies/globalmiddleeaststudies_minor/` (same)
- `https://catalogue.uci.edu/interdisciplinarystudies/nativeamericanstudies_minor/` (the sitemap has it as `nativeamericanandindigenousstudies_minor`, which was fetched)

**Note for parsing.** One program page has no `table.sc_courselist`: `informationandcomputerscience_bs.html`. This is correct: Information and Computer Science, B.S. is a self-designed major (the student proposes a plan, and the ICS Associate Dean approves it). It has no fixed course list. Leave it out of the audits, or show it as "self-designed".

**Git.** `data/uci/raw/` and `data/ucm/raw/` are now in `.gitignore` on this branch. Extract the archive; do not commit the pages.

## UC Merced: blocked, not fetched

- **Test (section 3):** `https://catalog.ucmerced.edu/` answered `200 text/html; charset=UTF-8` with the real Acalog home page. The current catalog is `catoid=26` ("2026-2027 Catalog"). Programs are `navoid=3780`, course descriptions are `navoid=3778`.
- **robots.txt:** `crawl-delay: 120` for all user agents. It disallows `/portfolio.php`, `/ajax/` and `/search_advanced.php`.
- **First catalog page:** `https://catalog.ucmerced.edu/content.php?catoid=26&navoid=3778` answered **HTTP 202 with an empty body (0 bytes)**. This is the AWS WAF challenge pattern. The home page passes; the content pages do not.
- By rule 1 of the handoff, the fetch stopped there. No script was written and no archive was made. Merced got 5 requests in all: the home page 3 times (the two section 3 tests, then once to read the catalog ID), robots.txt once, and the course list once.

**Choices for Andrew (not done):**
1. Save the program pages (and the course list pages) by hand in your own browser ("Save page as", HTML only) into `data/ucm/raw/manual/`. Then a local session commits them to this branch.
2. Ask the UC Merced Registrar for a catalog export or PDF.
