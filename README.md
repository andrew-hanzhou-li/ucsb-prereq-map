# Stepwise

**Plan your degree term by term, in the order your courses unlock.**

![The UCSB Computer Engineering (B.S.) map, with CMPSC 16 selected: what it needs in red, what it unlocks in blue](docs/screenshot.png)

Stepwise is a free, unofficial degree planner for all nine undergraduate University of California campuses. You pick your campus and your major or minor, and Stepwise shows a prerequisite map of every course in it. The Plan view lays those courses out quarter by quarter (semester by semester at Berkeley and Merced). Auto-fill places each course after its prerequisites and in a term when it's usually offered, and the plan tracks every requirement. AP and college credit count toward prerequisites.

**Live at https://stepwise.duckdns.org**

![The campus list: Berkeley, Davis, Irvine, Los Angeles, Merced, Riverside, San Diego, Santa Barbara and Santa Cruz](docs/screenshot-campuses.png)

## What it covers

The site has 1,790 majors and minors (`site/data/campuses.json`). An emphasis or concentration with its own requirements counts as its own program. Every campus publishes its catalog in a different format, so each campus has its own fetcher and its own converter.

| Campus | Terms | Programs | Catalog source | Prerequisite reader: labeled courses read exactly right |
|---|---|---|---|---|
| Berkeley | Semesters | 123 majors, 123 minors | Coursedog catalog | 94 of 100 |
| Davis | Quarters | 117 majors, 119 minors | CourseLeaf catalog pages | 92 of 100 |
| Irvine | Quarters | 148 majors, 82 minors | CourseLeaf catalogue pages; terms from Anteater API | 95 of 100 |
| Los Angeles | Quarters | 145 majors | CourseLoop JSON; terms from the Schedule of Classes | 289 of 300 |
| Merced | Semesters | 146 majors, 35 minors | Acalog catalog; terms from the Banner class schedule | 100 of 100 |
| Riverside | Quarters | 164 majors, 77 minors | The 654-page catalog PDF; terms from the Banner class schedule | 89 of 100 |
| San Diego | Quarters | 180 majors, plus department maps | Catalog HTML pages; terms from the Schedule of Classes | 97 of 100 |
| Santa Barbara | Quarters | 134 majors, 56 minors | Coursedog API | 135 of 150 |
| Santa Cruz | Quarters | 98 majors, 43 minors | SmartCatalog pages | 91 of 100 |

All nine catalogs are the 2026-27 editions. For eight campuses, the score comes from a set of test courses that was labeled after the reader was frozen and then scored only once. Scores on the sets used to tune a reader are higher, but they say little about how it handles new text. UCLA's 289 of 300 counts all of its labeled courses, including the sets it was tuned on, so it's a less strict number than the others. The test labels, the program translations and the audits were made with AI help. `docs/PLAN-all-uc.md` describes the method and the misses for each campus.

## Features

- **Map:** courses sit in numbered steps, so a course's prerequisites are always in an earlier step. Point at a course to see what it needs in red and what it unlocks in blue. Every course links to its entry in the official catalog.
- **Plan:** a term grid with Auto-fill, Undo and Move to. A course whose prerequisites aren't done before its term gets a "needs" note. Rules that the catalog gives only in words show under their requirement, for you to read: the plan doesn't check them. Once every course is planned, they're together in one list, "Check these yourself". A plan can combine a major with a minor or a second major.
- **Credit:** each campus's AP chart, plus college credit and courses you've already taken. An exam that can stand for one of several courses counts as one.
- **Transcripts:** a reader for each campus's student portal (GOLD, TritonLink, MyUCLA, CalCentral and the others). It reads the transcript in your browser and shows every row for you to check before anything is applied.
- **Transfer view:** two community college years before the UC years, the program's lower-division courses, and links to ASSIST.
- **General education:** GE rules and progress at Santa Barbara, Santa Cruz, Irvine and Davis.
- **Past grades:** average GPA and letter grades for each course and instructor at Santa Barbara and Irvine, from public grade data.
- **Explore:** units left to graduate, what you can take next term, the courses that would push back graduation if you delayed them, programs you're close to finishing, and the same major at the other UCs.
- **Grades and GPA:** a GPA calculator that also gives the grades you'd need to reach a goal GPA. Community college grades are left out, because they aren't part of a UC GPA. A course you failed stays in its term, and its requirement stays open.
- **Sharing and offline use:** a plan fits in a short share link. The site installs as an app and works offline, and UCSB also has a one-file copy.
- **Saved programs:** the heart beside a program's name saves it, and the front page lists your saved programs.
- **Access:** keyboard and screen reader support throughout, a skip link, <kbd>/</kbd> to jump to search, 44px touch areas on phones, and no motion when your device asks for less.
- **Campus themes:** each campus gets its own colors and team name. There are no logos, since the site is unofficial.

## Privacy

There's no backend and no account. Your plan is saved in your browser and in the share link, after the `#`, which browsers don't send to the server. Transcripts are read on your own device and never uploaded, and grades are left out of share links.

## How it works

1. **Fetch:** each campus has a script in `pipeline/campuses/<campus>/` that downloads its catalog politely, the way the catalog's own site loads it. The downloads go in raw folders that git ignores. Irvine's and Merced's catalogs refuse cloud requests, so their pages were saved from a home connection.
2. **Read prerequisites:** each campus's `build_prereqs.py` turns the catalog's prerequisite wording into an AND/OR tree that keeps minimum grades and courses you can take at the same time. `pipeline/measure.py --campus <c>` scores it against that campus's labeled courses in `tests/`.
3. **Convert programs:** each campus's `build_majors.py` turns its major and minor pages into one requirements file per program, built from five node types (course, all of, choose N, units and text). Requirements that a catalog writes only as sentences were translated into those types, at most campuses following a written guide (`data/<campus>/TRANSLATE.md`). Programs were then checked against their catalog pages and the problems fixed. At Davis, Santa Cruz, Riverside, Irvine and Merced, every program was checked, and the checks repeated until no misleading problem was left. Six campuses keep those fixes in `data/<campus>/section_choices.json`, so they survive a rebuild.
4. **Share converter code:** code that more than one campus's converter uses lives in `pipeline/convert/`. After a converter change, `pipeline/check_converters.py --only <campus>` reruns every converter on a copy and fails if any other campus's files changed.
5. **Build:** `pipeline/build_graph.py --campus <c>` joins the programs and the prerequisite trees into one ready-to-draw graph per program in `site/data/<c>/`. It also writes the indexes that the Explore features read: `requirements.json` for each campus and `campuses.json` for all of them. `build_credit.py`, `build_ge.py` and `build_past_grades.py` write the AP charts, the GE data and the past grades.
6. **Publish:** the site is the static files in `site/`. On every push to `main`, the "Publish site" workflow deploys it to GitHub Pages, and `tests/live_check.py` then opens a major on each campus of the live site to check that the map draws. A Caddy server proxies stepwise.duckdns.org to GitHub Pages.

## Tech

The data pipeline is Python, using only the standard library. The site is plain JavaScript with no framework and no build step, plus pdf.js for reading transcripts. The browser tests use Playwright, and GitHub Actions runs all the test suites on each push to `main`.

## Run it locally

Run these from the repo root in PowerShell. The built data is already in the repo, so you can serve the site right away:

```
py -m http.server 8000 --directory site
```

Then open http://localhost:8000.

The Python tests (`test_graph.py` needs UTF-8 mode on Windows):

```
$env:PYTHONUTF8 = "1"
py tests/test_graph.py
py tests/test_parser.py
py tests/test_pipeline.py
py tests/test_ucsd.py
py tests/test_ucd.py
py tests/test_ucsc.py
py tests/test_ucr.py
py tests/test_uci.py
py tests/test_ucm.py
```

The browser tests need Playwright (`py -m pip install playwright`, then `py -m playwright install chromium`). Serve the site on port 8765, then run `py tests/test_site.py 8765` in a second terminal. To run only some parts, name them, as in `py tests/test_site.py 8765 map ap`. GitHub runs them in Firefox and in WebKit (Safari's engine) too; the top of `tests/test_site.py` says how to do that yourself. `All-UCPlanner.md` lists the parts.

To rebuild UCSB's data (its catalog downloads are already in `data/`):

```
py pipeline/build_prereqs.py
py pipeline/build_majors.py
py pipeline/build_graph.py
py pipeline/build_credit.py
py pipeline/build_single.py
```

`build_single.py` makes `site/ucsb-prereq-map.html`, a copy of the UCSB site in one file that opens offline.

The other campuses' catalog downloads aren't in the repo, so a rebuild of one of them starts with its fetch script. `All-UCPlanner.md` gives the steps for each campus under "Commands".

## Folders

| Folder | What's in it |
|---|---|
| `pipeline/` | Shared scripts (the graph builder, AP credit, GE, past grades, the one-file copy) and UCSB's own fetcher and parser |
| `pipeline/campuses/<campus>/` | Each other campus's fetcher, prerequisite reader and program converter |
| `pipeline/convert/` | Converter code that several campuses share |
| `data/` | UCSB's catalog downloads, parsed prerequisites, hand corrections and program files |
| `data/<campus>/` | The same for each other campus, with its translation guide and hand fixes where it has them; `data/ge/` holds the GE rules |
| `tests/` | Data checks, the labeled courses for each campus's prerequisite reader (`*_labels.json`), reader tests (`test_parser.py` for UCSB, `test_<campus>.py` for six others), the browser tests and the live-site check |
| `site/` | The website: `index.html`, one script per job, and the built data in `site/data/<campus>/` |
| `docs/` | The all-UC plan with notes for each campus, the design brief and the screenshots |

## Docs

- [DESIGN.md](DESIGN.md): how it's built and why, with UCSB as the worked example.
- [docs/design-brief.md](docs/design-brief.md): how it looks, and why.
- [docs/PLAN-all-uc.md](docs/PLAN-all-uc.md): how the site grew from UCSB to every UC, with each campus's sources, scores, audits and known limits.
- [All-UCPlanner.md](All-UCPlanner.md): the project record, with campus status, the code layout and the commands.
- [docs/ui-polish.md](docs/ui-polish.md): the small movements, the accessibility pass and the quality-of-life changes of December 2026, and how to review them.
- [docs/claude-chat.md](docs/claude-chat.md): the chat box, for Andrew only, that sends his requests and the page he's on to Claude through a GitHub workflow.

Stepwise is an unofficial student project. Requirements change, so confirm your plan with a department advisor.
