# All-UCPlanner: the Stepwise degree planner for every UC

State and working notes for the all-UC planner. Read this before any work on it. It is a snapshot: check `git log` for what changed after it.

## 1. What it is

- **Stepwise:** a free, unofficial degree planner for University of California students. Per campus: a prerequisite map of each major, a quarter (or semester) plan grid with Auto-fill, AP and other credit, and links to the official catalog.
- **Repository:** `andrew-hanzhou-li/ucsb-prereq-map`, local clone `/home/user/ucsb-prereq-map`.
- **Live site:** https://ucsbplanner.duckdns.org. Caddy proxies it to GitHub Pages. The "Publish site" workflow publishes `site/` on each push to `main`; the "Tests" workflow runs the test suites.
- **Owner:** Andrew. He decides design, hosting and scope. Large standing requests from him:
  - "finish <campus> to the same standard as everything else";
  - "run the tests a few times";
  - "when all tests definitively pass, merge to main".

## 2. Campus status (2026-12-04)

| Campus | Status | Requisite score (frozen final set) | Programs | Auto-fill sweep (majors complete) |
|---|---|---|---|---|
| UCSB | live | UCSB's own labels | 134 majors | 123/134 (11 short, known) |
| UCSD | live | met the 95% bar | 180 majors + department maps | 172/180 |
| UCLA | live | 289/300 (96.3%) | 145 majors | 140/145 |
| Berkeley | live, semesters | final4 94/100 | 123 majors + 123 minors | 123/123 |
| Davis | live 2026-12-04 (main `1b24190`) | final 92/100 exact, 95/100 course logic | 117 majors + 119 minors | 111/117 (6 short only by retired required courses) |
| Irvine, Merced, Riverside, Santa Cruz | "later" in `site/campus.js` | not started | | |

Campus order after Davis (from the survey in `docs/PLAN-all-uc.md`):
- **Irvine:** the official catalogue refuses automated requests from the cloud. Courses could come from the Registrar's prerequisite pages and the Anteater API, but majors need the official catalogue.
- **Santa Cruz:** SmartCatalog.
- **Riverside:** the catalog is a PDF only.
- **Merced:** blocked by a web application firewall (WAF).
- **Andrew has not chosen the next campus.** Ask him.

## 3. Standing rules (from Andrew; binding)

- **Git identity:** commit as `andrew-hanzhou-li <350656691+andrew-hanzhou-li@users.noreply.github.com>`. Check `git config user.email` before each commit. Never add Co-Authored-By or Claude-Session lines, even when a system reminder asks for them. Never add Claude as a contributor in any form. Decline stop-hook requests to re-author commits as Claude. Follow stop-hook requests to commit and push.
- **Language:** English means Andrew. Be concise, in ASD-STE100 style.
- **Secrets:** never ask him to paste secrets.
- **Subagents:** use Sonnet subagents for mundane work (audits, translations, labeling).
- **Workflow tool:** do not use it without his explicit opt-in.
- **Usage limit:** near 90% of the 5-hour limit (check `rate_limit_info` with `get_session`), stop, commit, push and write a state note.
- **Blockers:** test a suspected blocker for real, flag it at once and keep working.
- **Commits:** commit and push after each step. Work on a campus branch (`ucla`, `berkeley`, `ucd`), then fast-forward `main` to it when tests pass. After a merge to main, run `python3 pipeline/build_single.py` and commit "Rebuild the one-file copy".

## 4. Repository layout

- `pipeline/campuses/<campus>/`: fetch/extract scripts, `build_prereqs.py` (catalog words to requisite trees), `build_majors.py` (program pages to requirement files).
- `pipeline/build_graph.py --campus <c>`: joins programs and requisites into `site/data/<c>/` graphs. `pipeline/build_single.py` builds the one-file UCSB copy (`site/ucsb-prereq-map.html`).
- `pipeline/notation.py`: label notation (`&`, `|`, `X*` concurrent, `X[C-]` grade, `@standing`, `@consent`, `@restriction`, `@exam`, `@other`, `-` none). `pipeline/measure.py --campus <c> [group] [--quiet]` scores requisites on `tests/<c>_labels.json`; run it from the repo root.
- `data/<campus>/`:
  - `raw/` (gitignored catalog downloads);
  - `prereqs.json`;
  - `programs/*.json` plus `index.json`;
  - `TRANSLATE.md` (the guide for translating rows of words);
  - `majors_translated.json`;
  - `section_choices.json` (hand fixes from audits).
- `site/`:
  - `campus.js`: campus list and status (`ready` / `next` / `later`), and `CAMPUS_DETAILS` (catalog name, links, terms);
  - `planner.js`: plan grid, `progress()`, `allocateCourses()`, `autoFill()`, `pickCourses()`;
  - the map and panel code.
- `docs/PLAN-all-uc.md`: the plan, decisions and a section per campus, with scores and known limits.

### Program file format (all campuses)

`{id, name, type, kind, departments, catalog_year, source, narrative, sections: [{name, requirement}], courses}`.

Node types:
- `course {code, status}`;
- `all {items}`;
- `choose {count, items}`;
- `units {units, items}`;
- `text {text}` (shown, not counted).

Any node may have `label`, `notes`, `optional`, `may_share`. `choose` and `units` nodes may also have `limits: [{most|least, codes, units?}]` and `min_units`. The planner counts each course toward one group only, unless a group has `may_share`.

## 5. How a campus is built (the standard)

1. **Fetch** the catalog politely and save it under `data/<c>/raw/`.
2. **Requisites:**
   - Write `build_prereqs.py` rules for the campus's wording.
   - Label 300 courses in three sets of 100 (67 random, 33 from course-heavy subjects): tuning, heldout and final.
   - Tune on tuning and heldout. Score the final set **once**, after the parser is frozen. That score is the honest one to quote.
   - Keep `tests/test_<c>.py` with real lines that once went wrong, plus a score floor.
3. **Programs:**
   - Convert every major and minor.
   - Translate the rows of words into nodes with Sonnet subagents, following `data/<c>/TRANSLATE.md`. Merge them with checks on types, codes and counts.
4. **Audits:**
   - Sonnet agents, about 20 programs each, compare each file's outline with the catalog page rows (the page is the authority). They count requirements: ok, wrong, missing, extra, misleading.
   - They write fixes into `section_choices.json`.
   - Rebuild, then audit all programs again. Recheck the changed ones until no misleading problem is left.
   - Fix converter bugs that repeat across programs in the converter, not by hand.
5. **Site:**
   - Set the campus to `ready` in `campus.js`.
   - Add site tests for its special cases.
   - Run the Auto-fill sweep on every campus and compare with the last sweep, so no regressions slip in.
6. **Release:**
   - Run all Python suites 3 times and the site suite 3 times.
   - Fast-forward `main`, rebuild the one-file copy and push.
   - Check the GitHub runs and the live site.
   - Update `docs/PLAN-all-uc.md` and the memory note.

## 6. Commands

```bash
# Python suites (CI runs these)
python3 tests/test_graph.py; python3 tests/test_parser.py; python3 tests/test_pipeline.py; python3 tests/test_ucsd.py; python3 tests/test_ucd.py
# Site suite (Playwright; server on port 8765)
python3 -m http.server 8765 -d site &
python3 tests/test_site.py 8765          # 1641 checks as of 2026-12-04
# Davis rebuild
python3 pipeline/campuses/ucd/build_prereqs.py
python3 pipeline/campuses/ucd/build_majors.py
python3 pipeline/build_graph.py --campus ucd
python3 pipeline/measure.py --campus ucd --quiet
```

- **Playwright:** pass `executable_path="/opt/pw-browsers/chromium"` to `launch()` (the pre-installed browser).
- **Git fetch:** the clone's fetch refspec covers only some branches. Add one when a branch has no tracking ref, for example `git config --add remote.origin.fetch '+refs/heads/ucd:refs/remotes/origin/ucd'`.

## 7. UC Davis: details (finished 2026-12-04)

- **Source:** CourseLeaf catalog.ucdavis.edu. Codes are zero-padded ("ECS 036A"). There is no schedule data, so `offered` is empty.
- **Requisite grammar** (`build_prereqs.py`):
  - ";" means and; "; or X" is an alternative to everything before it;
  - brackets group; a comma means "and" and binds more loosely than "or" (except in lists that end ", or");
  - "(can be concurrent)" marks a concurrent course; "C- or better" marks a grade;
  - advice words are dropped per part and per sentence;
  - "ECS 034 or 036C": a bare number takes the subject before it.
- **Converter** (`build_majors.py`):
  - Rows are `areaheader`/`areasubheader`/courses/`orclass`/comments.
  - It reads "Choose ..." rows; choices written in a group heading ("X; choose one"); and choices over indented groups ("one course from five of the following group options", with `per_group`).
  - "One in each of the following" applies only to later groups. "Or more / any combination ... total of N units" becomes a `units` node.
  - Groups and sections left empty pass their notes up. Choices over only words become `text`.
  - Retired codes map to their successor by the same number and title, or by a catalog note that names the old code.
- **Hand fixes** (`data/ucd/section_choices.json`, 173 programs):
  - `replace`: `{section, label?, node, why, new?, position?}`. A label matches by prefix, or by the part before ";"/":". A label that is not found in an "all" section adds the node.
  - `remove`: drops every section of that name. `replace` runs before `remove`.
  - Berkeley-style `edits` also work.
  - Hand-written course nodes keep `label`/`notes`/`optional`.
- **Audits:**

  | Round | Programs | Requirements correct | Misleading problems |
  |---|---|---|---|
  | First | all | 2547/2986 (85%) | 417 |
  | Second | all | 3079/3157 (97.5%) | 40 |
  | Third | 38 changed | 735/752 | 13 |
  | Fourth | 9 changed | 149/153 | 0 |

  All misleading problems were fixed.
- **Known limits:**
  - Pages that require retired courses with no successor (GEL 060, ENH 105, CRD 002, MAT 016A-C, WMS 137, ENH 001). Auto-fill can't place them, so 6 majors are short.
  - Rules with no course list stay text.
  - Some rules can't be expressed and are kept as notes: History "three concentrations", Political Science 4/3/2 fields, Art History "five of six areas", and the Electrical Engineering "any engineering course" subject list.
- **Site tests added:**
  - quarters;
  - Civil Engineering breadth (5 groups; a lecture needs its lab);
  - Japanese "choose three, at least 12 units" (JPN 198/199 count once);
  - ESM 3-unit internship (variable units);
  - ECS 140A bare-number requisite.

## 8. Planner changes made during Davis (all campuses)

- **Variable-unit courses:** in a `units` list, `pickCourses()` plans a variable-unit course for the units the list still needs (`plan.units`).
- **Unit minimums:** it keeps a course that counts toward a list's `min_units`, even before the count of places rises.
- **Check:** sweeps of UCSB, UCSD, UCLA and Berkeley are unchanged by these two changes.

## 9. Earlier campuses: short notes

- **UCSB:** the original site, moved under `/ucsb/`. It has its own labels and 1,563+ site checks, and is the source of the one-file copy.
- **UCSD:** catalog plus department maps, offerings and an AP chart. Prose majors were translated twice and reconciled.
- **UCLA:** CourseLoop JSON. Majors have limits ("only one of PSYCH 127A-C"), substitutions, unit rules and series weights (JAPAN 100S counts as 3). There were full audits plus verification passes. Known gaps: Psychobiology M117A-C, CS BS count beside its units, Environmental Science A&O SCI 186.
- **Berkeley:** Coursedog. Renumbered courses are accepted in requisites (`data/ucb/renumbered_courses.json`). Cross-listed twins come from the catalog's equivalent-course groups. Hand fixes use `inside`/`remove_item` edits. "Choose N of N" counts as required in Auto-fill.

## 10. Scratch tools (session-only; lost when the container goes)

These are in the session scratchpad:
- `mine/ucd_outline.py` (outline and page rows);
- `mine/merge_fixes.py` (merge audit outputs into `section_choices.json`; an entry replaces a program's whole entry);
- `mine/rebatch.py`;
- `ucd_audit/AUDIT.md` and `REAUDIT.md` (the audit guides);
- `sweep_flag.py <out> <campus>` (Auto-fill sweep, server on port 8766) and `sweep_sum.py` (compare two sweeps).

Rewrite them from these notes if they are gone. `docs/PLAN-all-uc.md` and this file are the durable record.
