# All-UCPlanner: the Stepwise degree planner for every UC

State and working notes for the all-UC planner. Read this before any work on it. It is a snapshot: check `git log` for what changed after it.

## 1. What it is

- **Stepwise:** a free, unofficial degree planner for University of California students. Per campus: a prerequisite map of each major, a quarter (or semester) plan grid with Auto-fill, AP and other credit, and links to the official catalog.
- **Repository:** `andrew-hanzhou-li/ucsb-prereq-map`, local clone `/home/user/ucsb-prereq-map`.
- **Live site:** https://stepwise.duckdns.org (ucsbplanner.duckdns.org redirects to it). Caddy proxies it to GitHub Pages. The "Publish site" workflow publishes `site/` on each push to `main`; the "Tests" workflow runs the test suites.
- **Owner:** Andrew. He decides design, hosting and scope. Large standing requests from him:
  - "finish <campus> to the same standard as everything else";
  - "run the tests a few times";
  - "when all tests definitively pass, merge to main".

## 2. Campus status (2026-12-05)

| Campus | Status | Requisite score (frozen final set) | Programs | Auto-fill sweep (majors complete) |
|---|---|---|---|---|
| UCSB | live | UCSB's own labels | 134 majors | 123/134 (11 short, known) |
| UCSD | live | met the 95% bar | 180 majors + department maps | 172/180 |
| UCLA | live | 289/300 (96.3%) | 145 majors | 140/145 |
| Berkeley | live, semesters | final4 94/100 | 123 majors + 123 minors | 123/123 |
| Davis | live 2026-12-04 (main `1b24190`) | final 92/100 exact, 95/100 course logic | 117 majors + 119 minors | 111/117 (6 short only by retired required courses) |
| Santa Cruz | live 2026-12-04 (main `4544c36`) | final 91/100 exact, 93/100 course logic | 98 majors + 43 minors | 98/98 |
| Riverside | live 2026-12-04 | final 89/100 exact (frozen) | 164 majors + 77 minors | 143/162 on 2026-12-04 (19 short only by retired or Summer-only required courses); the two majors added 2026-12-24 complete |
| Irvine | live 2026-12-04 (branch `uci`) | final 95/100 exact (frozen) | 148 majors + 82 minors | 148/148 (1 late: Computer Engineering's Fall-only chain) |
| Merced | live 2026-12-05 | final 100/100 exact (frozen) | 146 majors + 35 minors | 140/146 (6 short only by codes the catalog lacks; 1 late) |

Open work:
- **UI review 2026-12-08:** A1-A17 and B1-B9 done; section 8m. The `campuses` and `about` tests failed at random until 2026-12-23: they read the page before another campus had finished reloading. `open_page()` in `tests/test_site.py` now waits for it.
- **Review list 2026-12-05:** done and not done, with reasons: `docs/PLAN-all-uc.md`, "Changes from the review list".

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
  - the map: `app.js` (loading), `map-marks.js`, `map-layout.js`, `map-routes.js`, `map-lines.js`, `map-panel.js`;
  - the plan: `planner.js` (terms, course facts, prerequisites in time), `plan-requirements.js` (`progress()`, `allocateCourses()`), `req-notes.js` (the catalog's words under a requirement, section 8t), `plan-check.js` (those words together once a plan is full, section 8u), `plan-grid.js`, `plan-autofill.js` (`autoFill()`, `pickCourses()`), `plan-share.js`;
  - code that runs while the page loads may only use names from its own file or files loaded before it (`index.html` order).
- `pipeline/convert/`: converter code that two or more campuses share (`edits.py`, `rows.py`, `prose.py`, `shorthand.py`). No campus converter loads another's. After a change to any converter, run `python3 pipeline/check_converters.py --only <campus>`: it fails if another campus's files change.
- `docs/PLAN-all-uc.md`: the plan, decisions and a section per campus, with scores and known limits.

### Program file format (all campuses)

`{id, name, type, kind, departments, catalog_year, source, narrative, sections: [{name, requirement}], courses}`.

Node types:
- `course {code, status}`;
- `all {items}`;
- `choose {count, items}`;
- `units {units, items}`;
- `text {text}` (shown, not counted).

Any node may have `label`, `description`, `notes`, `optional`, `may_share`; a section may have `notes`. The site shows `description` and `notes` to students (section 8t), so write them for students. `choose` and `units` nodes may also have `limits: [{most|least, codes, units?}]`, `min_units` (units in all), `each_units` (a minimum for each course), and `open` (the department keeps the list: elective slots fill it). A `choose` with a count larger than its list means courses taken again ("six quarters of lessons"). The planner counts each course toward one group only, unless a group has `may_share`. A list still short takes a course from a list that has another one to use, or from a track the student isn't following (`countProgram()`, `plan-requirements.js`).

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
python3 tests/test_graph.py; python3 tests/test_parser.py; python3 tests/test_pipeline.py; python3 tests/test_ucsd.py; python3 tests/test_ucd.py; python3 tests/test_ucsc.py; python3 tests/test_ucr.py; python3 tests/test_uci.py; python3 tests/test_ucm.py; python3 tests/test_ucla.py; python3 tests/test_ucb.py
# Site suite (Playwright; server on port 8765)
python3 -m http.server 8765 -d site &
python3 tests/test_site.py 8765          # about 1850 checks as of 2026-12-05, about 3 minutes
python3 tests/test_site.py 8765 map ap    # only some parts: majors map phone campuses readers themes ap substitutes about explore transfer ge notes yourself safety review grades records plans chat polish look network single
TEST_BROWSER=webkit python3 tests/test_site.py 8765 map    # the same in WebKit (Safari's engine) or firefox; first: python3 -m playwright install firefox webkit
# Converters: which campuses does a change touch? (needs data/<c>/raw)
python3 pipeline/check_converters.py --only ucd
# Davis rebuild
python3 pipeline/campuses/ucd/build_prereqs.py
python3 pipeline/campuses/ucd/build_majors.py
python3 pipeline/build_graph.py --campus ucd
python3 pipeline/measure.py --campus ucd --quiet
# Santa Cruz rebuild (--unfixed writes data/ucsc/raw/unfixed/, which check_fixes.py reads)
python3 pipeline/campuses/ucsc/build_prereqs.py
python3 pipeline/campuses/ucsc/build_majors.py && python3 pipeline/campuses/ucsc/build_majors.py --unfixed
python3 pipeline/campuses/ucsc/check_fixes.py data/ucsc/section_choices.json
python3 pipeline/build_graph.py --campus ucsc
# Riverside rebuild (PDF text first only when the PDF changes)
python3 pipeline/campuses/ucr/pdf_text.py && python3 pipeline/campuses/ucr/extract.py && python3 pipeline/campuses/ucr/program_text.py
python3 pipeline/campuses/ucr/build_prereqs.py
python3 pipeline/campuses/ucr/build_majors.py && python3 pipeline/campuses/ucr/build_majors.py --unfixed
python3 pipeline/campuses/ucr/check_fixes.py data/ucr/section_choices.json
python3 pipeline/build_graph.py --campus ucr
# Irvine rebuild (raw pages from Andrew's computer: fetch.py on branch local-fetch; terms from Anteater API)
python3 pipeline/campuses/uci/fetch_terms.py && python3 pipeline/campuses/uci/extract.py && python3 pipeline/campuses/uci/program_text.py
python3 pipeline/campuses/uci/build_prereqs.py && python3 pipeline/measure.py --campus uci --quiet
python3 pipeline/campuses/uci/build_majors.py && python3 pipeline/campuses/uci/build_majors.py --unfixed
python3 pipeline/campuses/uci/check_fixes.py data/uci/section_choices.json
python3 pipeline/build_graph.py --campus uci
# Merced rebuild (catalog_clean.json from Andrew's computer; schedule from Banner)
python3 pipeline/campuses/ucm/fetch_terms.py && python3 pipeline/campuses/ucm/extract.py && python3 pipeline/campuses/ucm/program_text.py
python3 pipeline/campuses/ucm/build_prereqs.py && python3 pipeline/measure.py --campus ucm --quiet
python3 pipeline/campuses/ucm/build_majors.py && python3 pipeline/campuses/ucm/build_majors.py --unfixed
python3 pipeline/campuses/ucm/check_fixes.py data/ucm/section_choices.json
python3 pipeline/build_graph.py --campus ucm
```

- **Playwright:** pass `executable_path="/opt/pw-browsers/chromium"` to `launch()` (the pre-installed browser). If `launch()` asks for a headless shell version that isn't there, link it: `ln -s /opt/pw-browsers/chromium_headless_shell-<have> /opt/pw-browsers/chromium_headless_shell-<wanted>`.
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
- **Hand fixes** (`data/ucd/section_choices.json`, 175 programs):
  - `replace`: `{section, label?, node, why, new?, position?}`. A label matches by prefix, or by the part before ";"/":". A label that is not found in an "all" section adds the node.
  - `remove`: drops every section of that name. `replace` runs before `remove`.
  - Berkeley-style `edits` also work (their keys: section 8x).
  - `units`: the units the page prints beside a rule written by hand (section 8z).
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

## 8a. UC Santa Cruz: details (finished 2026-12-04)

- **Source:** SmartCatalog catalog.ucsc.edu (`pipeline/campuses/ucsc/fetch.py`, `extract.py`). Codes are not zero-padded ("CSE 101"). Most courses are 5 credits. 509 courses list quarters; `offered` must use full names ("Fall", not "F": codes broke Auto-fill).
- **Requisites:** `build_prereqs.py` is the Davis reader plus Santa Cruz rules, read per sentence. Labels: `tests/ucsc_labels.json`. Frozen final set 91/100 exact, 93/100 logic (the honest number).
- **Converter** (`build_majors.py`):
  - Program pages: h2 blocks (one file per concentration); h3/h4 sections; h5/h6 groups or choice headings. Table rows code | title | credits; "Either these courses / or these courses" option rows; p/li rows of words.
  - Heading counts ("Two of the following", "from N of the"), "One course in/from each of the following" = all, "Or ..." headings join the item before into a choice, a choice of N over one option is tidied.
  - Translated choices drop following sibling lists whose codes they name (`without_lists_named_twice`).
  - DC and comprehensive sections and groups get `may_share` (after the hand fixes), unless the fix entry has `not_shared`.
  - Rows of words: `data/ucsc/majors_translated.json` (1216 entries, checked by `check_translations.py`, guide `data/ucsc/TRANSLATE.md`).
- **Hand fixes:** `data/ucsc/section_choices.json` (100 programs), the Davis `replace`/`remove` format plus Berkeley `edits` and `not_shared`. Write fixes against `data/ucsc/raw/unfixed/<stem>.json` (`build_majors.py --unfixed`).
- **Audits:**

  | Round | Programs | Requirements correct | Misleading problems |
  |---|---|---|---|
  | First | all 141 | 1305/1477 (88%) | 170 |
  | Second | all 141 | 1554/1586 (98.0%) | 17 |
  | Third | 19 changed | 215/223 | 6 |
  | Fourth | 6 changed | 73/73 | 0 |

- **Small courses and labs** (2026-12-24): `data/ucsc/whole_courses.json` lists the electives where the page asks for courses of 5 credits or more, or counts a lecture and its lab as one course (69 programs, 109 entries, each with the page's sentences). `whole_courses.py` applies it after the hand fixes; the build stops when a sentence is no longer on the page, so read the page again and correct the entry.
- **Known limits:** listed in `docs/PLAN-all-uc.md` (text rules with no list, repeatable courses counted once, a few inexpressible rules, Biology B.A. physics choice unclear on the page). Sweep: 98/98 complete; 2 flagged (Marine Biology OCEA 101 wants MATH 16B/19B beside the chosen calculus; Robotics PHYS 133).
- **Site tests added:** quarters and footer; CSE 101 requisite; SOCY 105A-B in the core and the DC (sharing); Psychology "one in each subfield"; labs alone are no electives; Auto-fill puts SOCY 3A in Fall.

## 8b. Planner changes made during Santa Cruz (all campuses)

- **Term cap per campus:** `CAMPUS_DETAILS.<c>.termCap` (`defaultTermCap()`); 19 at Santa Cruz, 16 elsewhere.
- **Concurrent pairs:** `concurrentPartners()` places lectures and labs that require each other as concurrent (PHYS 5B and 5M) in the same term.
- **"One of" tie-break:** in the agreement round, after `score`, an option wins if it serves every requisite of the other chosen courses that the current option serves, and more (Chemistry's MATH 19 over MATH 11); never an honors option over a regular one (UCSD MATH 31AH-CH).
- **Tried and reverted:** making a retired course in a requisite's "one of" stop counting as met. It showed real gaps, but most came from other campuses' requisite misreadings (UCSD "CHEM 43A, 143A, 43AM or 143AM" read as "and"). Fix those per campus first.
- **Check:** final sweeps (`sweep_s12_*`) have no new short, flagged or late majors on any campus; flagged went down at UCSB (8 to 7), Berkeley (12 to 9) and Davis (15 to 8).

## 8c. UC Riverside: details (finished 2026-12-04)

- **Source:** the 2026-27 General Catalog PDF (`data/ucr/raw/catalog.pdf`, 654 pages; the edition of 2026-12-22, `UCR_Catalog_2026-2027_Updated_V2.pdf`) and the Banner schedule Fall 2024 to Fall 2026 (`data/ucr/raw/schedule/`, quarters offered). Codes are zero-padded ("CS 010A", "MATH 09HA", "CHEM 1HLA"). Each course links to its PDF page (`#page=N`).
- **New edition of the PDF:** the registrar gives it a new name and takes the old one away, and page numbers move. Then: change the address in `fetch.py`, `extract.py`, `build_majors.py` and `site/campus.js` (`tests/test_ucr.py` checks that they agree); run `pdf_text.py`, `extract.py` (it keeps the quarters when the schedule isn't saved) and `program_text.py`; compare the department texts with the ones in git; correct `pages` in the translations.
- **PDF text:** `pdf_text.py` cuts columns; from page 111 on, the standard gutters x=206 and x=392 when few words cross them. `extract.py`: 3828 courses. `program_text.py`: one text per department (`data/ucr/program_text/`); programs without a "Subject abbreviation" line are listed in its `WITHOUT_SUBJECT`.
- **Requisites:** `build_prereqs.py` (Davis-style reader plus Riverside rules: lecture-and-lab pairs, two-quarter sequence pairs, "one of the following: ..., or consent", "2 of the following"). Frozen final 89/100 exact.
- **Programs:** prose, so all were translated by Sonnet agents (`data/ucr/majors_translated/bNN.json`; re-translations `rN.json` win by name), guide `data/ucr/TRANSLATE.md`, check `check_translations.py`. `build_majors.py` maps codes to the catalog's (topics segments, extra zeros, "TFDP 198" to TFDP 198I, cross-list aliases), writes unit caps as `{"most": N, "units": true}`, joins cross-listed twins in a choice list (only true twin groups), flattens a "one of" in a "one of".
- **Hand fixes:** `data/ucr/section_choices.json` (68 programs): Davis `replace`/`remove`, Berkeley `edits`, `shared` (section names whose requirement gets `may_share`), and `lettered` (course numbers that stand for all their lettered courses, section 8x). Write fixes against `data/ucr/raw/unfixed/`.
- **Audits:**

  | Round | Programs | Requirements correct | Misleading problems |
  |---|---|---|---|
  | First | all | 1970/1996 (98.7%) | 17 |
  | Second | all 232 | 1861/1899 (98.0%) | 31 |
  | Third | 66 changed | 612/619 | 5 |
  | Fourth | 10 changed | 87/90 | 1 |
  | Fifth | 3 changed | 22/22 | 0 |

- **Known limits:** retired required courses with no successor (SOC 003, TFDP 020, CS 009P, MATH 008B, BUS 124A/B, CPLT 141, ...); Summer-only courses (GEO 102B, GSST 001 per the schedule) placed only with summers; text rules with no list. Judgement fixes: Biomedical CHEM 112A-C also takes CHEM 008A-C with labs, STAT 100A also takes STAT 010.
- **Site tests added:** quarters and footer; PDF page links; CS 111 requisite; CHEM honors lecture-lab pair; Auto-fill completes Computer Science B.S.; Environmental Sciences electives (twins, paired one-ofs); the Medical and Health Humanities streams; Applied Math Chemistry option (shared sections).

## 8d. Planner changes made during Riverside (all campuses)

- The plan panel's catalog link uses the course's own `url` (`courseInfo().url`).
- An "at least" limit doesn't plan a course whose "one of" item a twin already meets.
- A list whose items include a pair of "one of"s ("both BCH 110A/110HA and BCH 110B/110HB") counts as a list to fill (`oneOfCourses()`).
- **Check:** sweeps `sweep_s14_*` are unchanged from `sweep_s13_*` on the six other campuses.

## 8e. UC Irvine: details (finished 2026-12-04)

- **Source:** the 2026-27 General Catalogue (CourseLeaf, catalogue.uci.edu). It refuses cloud requests, so Andrew ran `pipeline/campuses/uci/fetch.py` on his computer (branch `local-fetch`), and the raw pages were unpacked into `data/uci/raw/` (gitignored). Quarters offered: the Schedule of Classes via Anteater API (`fetch_terms.py`, Fall 2024 on; 2,882 of 3,379 courses). Codes are the catalogue's ("I&C SCI 46", "CHEM M2A"), not zero-padded. Course links go to the catalogue's search page.
- **Requisites:** `build_prereqs.py`. Frozen final 95/100 exact (the honest number). Later fixes: a corequisite that repeats an option of a prerequisite's "one of" (all courses) marks that option concurrent (CHEM 51A "Corequisite: CHEM 1LD"); a "one of" named as both prerequisite and corequisite is one concurrent "one of" (CHEM M2LB).
- **Programs:** page outlines (`program_text.py`) translated by Sonnet agents (`data/uci/majors_translated/bNN.json`, guide `data/uci/TRANSLATE.md`, check `check_translations.py`). `build_majors.py` loads the Davis, Santa Cruz and Riverside converters by path; adds two-subject row codes ("HUMAN/EDUC 52") as a choice and lettered ranges (`"prefix": "D"`), spliced into their list.
- **Hand fixes:** `data/uci/section_choices.json` (64 programs), Davis `replace`/`remove`, Berkeley `edits`, Riverside `shared`; written against `data/uci/raw/unfixed/`.
- **Audits:**

  | Round | Programs | Requirements correct | Misleading problems |
  |---|---|---|---|
  | First | all 230 | 2396/2444 (98.0%) | 36 |
  | Second | all 230 | 2630/2652 (99.2%) | 19 |
  | Third | 22 changed | 211/212 | 1 |
  | Fourth | 1 changed | by hand against the page | 0 |

- **Known limits:** repeatable topics courses counted once (Greek, Latin, German); some rules in notes (Global Cultures, Environmental Engineering, Religious Studies); GREEK 120, AFAM 163, ART HIS 140/156, PHYSICS 20 named on pages but not in the catalogue; Computer Engineering B.S. needs a fifth Fall without AP Calculus or summer (EECS 12-20-22-22L-40-114-118 chain).
- **Site tests added:** quarters and footer; catalogue search links; COMPSCI 161 requisite; CSE (I&C SCI 31 not H32, PHYSICS 7D with 7LD, 4 years); Cognitive Sciences complete; MSE 189A planned. The "campus not ready" checks now use Merced.

## 8f. Planner changes made during Irvine (all campuses)

- A list item that is a choice of series ("PHYSICS 3A-3C or 7C-7E") is filled like a list; H-numbered courses count as honors (`isHonors()`).
- `prerequisiteOrder()` places the longest chain first (`chainAfter()`, over the whole map), leaving out mutual corequisite pairs.
- An "at least" limit plans first the courses that fit earliest.
- `pullLateCourses()`: a course past the regular years moves back when a course in an earlier quarter of its season can move later; its prerequisites are pulled back first, up to four deep. Elective slots past the regular years move into them, and empty years go. Nothing moves into a quarter up to the last graded course (`firstOpenIndex()`).
- `metAt()`: an option of a "one of" that is planned or done counts over a retired option beside it (narrower than the reverted 8b change).
- Auto-fill's missing-prerequisite step adds a required course's outright prerequisites even when they were skipped options of a list (DANCE 163 for DANCE 164).
- **Check:** sweeps `sweep_s20_*` against `sweep_s17_*`: no new short, flagged or late major on any campus; late down at UCLA (2 to 1), Berkeley (3 to 1), Davis (1 to 0), Riverside (11 to 9); flagged down at UCSD (9 to 8), UCLA (6 to 4).

## 8g. UC Merced: details (finished 2026-12-05)

- **Source:** the 2026-27 General Catalog (Acalog, behind an AWS firewall; not worked around). Andrew saved it on his computer: `data/ucm/raw/catalog_clean.json` (gitignored; courses keyed by coid with `full_text`, programs as Markdown). Semesters: Banner schedule Spring 2024 to Fall 2027 (`fetch_terms.py`, term codes end 10 Spring, 20 Summer, 30 Fall); 968 of 1800 undergraduate courses. Codes are zero-padded ("CSE 030", "MATH 023H").
- **Requisites:** `extract.py` joins the "Requisites and Restrictions" lines into `prereq_text`, each with its label. `build_prereqs.py` reads per line: concurrent-option and corequisite lines mark every course concurrent; class levels `@standing`; majors `@restriction`; permission Yes `@consent`; later sentences read alone. Labels `tests/ucm_labels.json`; frozen final 100/100 exact (tuning 93 then 100, heldout 100).
- **Programs:** page outlines (`program_text.py`) translated by Sonnet agents (`data/ucm/majors_translated/b01-b17.json`, guide `data/ucm/TRANSLATE.md`, check `check_translations.py`). `build_majors.py` and `check_fixes.py` are Irvine's with Merced paths. 146 majors (one file per emphasis) and 35 minors.
- **Hand fixes:** `data/ucm/section_choices.json` (21 programs), written against `data/ucm/raw/unfixed/`. Berkeley courses in the NSED minor with credential are in notes (NSED 180, NSED 150 planned).
- **Audits:**

  | Round | Programs | Requirements correct | Misleading problems |
  |---|---|---|---|
  | First | all 181 | 2369/2389 (99.2%) | 17 |
  | Second | all 181 | 2534/2541 (99.7%) | 4 |
  | Third | 5 changed | 40/40 | 0 |

- **Known limits:** codes the pages name but the catalog lacks (AE 001/136/190, BCME 125/150/155, MIST 182, COMM 060/125/152/171/172, CSE 186/187, HIS 123, ...): Aerospace Engineering, Biochemical and Biomolecular Engineering and the four MIST emphases are short. Chemistry B.S. (Biological Chemistry) is late (BIO 102 after the CHEM 100-111 chain). New courses with no semester in 2024-27 (CHE 150) go in any semester.
- **Site:** semesters, `termCap: 18` (Merced's first-semester maximum, Bobcat Advising Center), course links to the catalog. Tests: semesters and footer; catalog link for CSE 030; CSE 100 with concurrent CSE 031 and MATH 024; Auto-fill completes CSE B.S. in 4 years; EE B.S. fits in 4 years without the CHE 150 chain. The "campus not ready" checks serve `campus.js` with Merced as "later" (a route), because opening another campus reloads the page.

## 8h. Planner changes made during Merced (all campuses)

- Auto-fill's missing-prerequisite step:
  - an option that can be met (`plannable()`, so cross-listed twins inside it count) means the "one of" is met (ENGR 193's EE option with EE 122 / ME 141);
  - it keeps the first option unless that brings a course with no recent term; then it takes the cheapest option without one (`addsUnscheduled()`, `addedCost()`; ENGR 194's CHE 150).
- Tried and dropped: always the cheapest option (Riverside WRIT 009 invitation-only, late plans; skipped options looked free, new flags).
- **Check:** sweeps `sweep_s25_*` against `sweep_s20_*`: no new short, flagged or late major on any campus.

## 8i. Transcript readers and campus themes (2026-12-05)

- **Transcript readers:** all nine campuses have one now. Layouts, sources and confidence: `docs/PLAN-all-uc.md`, "Transcript readers". Code: `site/transcript.js` (`STOP_LINES`, `readLayoutCourse`, `catalogCode`, `htmlText`, `twoColumns`); config: `CAMPUS_DETAILS.<c>.transcript` (`format`, `columns: "auto"`). Samples: `tests/transcript_samples.py` (made up). Riverside, Irvine and Santa Cruz layouts are inferred, not seen: ask Andrew for a redacted real transcript before trusting them.
- **Campus themes** (on main 2026-12-05, Andrew approved; details in `docs/PLAN-all-uc.md`, "Campus themes"): each campus's blue masthead, gold rule and highlight, the team name in the masthead, the campus cheer when Auto-fill plans everything, a campus-colored tab icon and browser bar. No logos or mascot art (unofficial site). Andrew 2026-12-05: themes apply when a campus is opened; no color chips on the campus list ("redundant"); headings only for fonts; "find other things to capitalize on; mascots, etc."

- **Masthead links** (Andrew, 2026-12-05): "Stepwise" goes to the front page (`#campus`; in the one-file copy, UCSB's home). "change" opens a list of the campuses under it (`fillCampusMenu()`, `setCampusMenu()` in `campus.js`); a click goes straight to that campus.

## 8j. Retired courses and the About box (2026-12-05, on main)

- **Retired and missing courses** (Andrew approved: "yeah, add the retired stuff please"): Riverside's earlier catalogs (`pipeline/campuses/ucr/old_catalogs.py`, `data/ucr/old_courses.json`) give retired fields in `build_graph.py`; a retired course links to the last catalog that listed it (`catalogLinkFor()` in `campus.js`). A required course not in the current catalog gets a "place held" chip (`cannotTakeNow()`, `isSubstitute()`, `planSubstitutes()`); "I took this course" counts it. Short majors in the sweep went from 55 to 11.
- **About box per campus:** `CAMPUS_DETAILS.<c>.about` (seven real course codes for the key: a calculus pair, intro psychology, an option, an intro programming or writing pair, a retired course; null hides the "not offered now" row; Andrew chose this mix), `abbr` (Berkeley, UC Davis), `unitWord` ("credits" at Santa Cruz). `fillAboutKey()` in `app.js`. Picked courses were checked against the data (needed is in unlocked's requisites, next needs taken or only alternatives to it, the not-offered one is inactive).

## 8k. Explore features F1-F8 (2026-12-05, on main)

Andrew approved ideas 1-8 ("do 1-8 first, then check back in"). Code: `site/explore.js` (loaded last), sections in the summary panel of the map and the plan (`exploreHtml(view)`, `fillExplore()`).
- **F4 units to graduate:** `CAMPUS_DETAILS.<c>.degree` (`units`, `upper`, `upperNote`): 180 quarter units (UCSB, UCSD, UCLA 60 upper), Berkeley 120/36 (L&S), Merced 120; upper-division minimum null where it depends on the college. Courses 100-199 count as upper division.
- **F2 next term:** `nextTermCourses()`: prerequisites done or planned before that term (`metAt`), offered that season; skips options of a met "one of" (`optionsNotNeeded()`) and outside prerequisites the plan doesn't take.
- **F3 keep on schedule:** `scheduleRisks()`: a course in the coming year whose one-term delay moves the plan's last term (`delayEffect()`). UCI Computer Engineering shows none: its Fall-only chain starts in year 2.
- **F5:** with one program, "Add a minor or second major" focuses the program box; with two, "Shared by your programs".
- **F1 close to / F6 switch:** `site/data/<c>/requirements.json` (short requirement trees, `pipeline/build_reqindex.py`; `build_graph.py` runs it at its end). `remaining()` mirrors `fewest()` in Python. Pre- majors and the programs on screen are left out.
- **F7 other UCs:** `site/data/campuses.json` (fewest courses, lower/upper, units per program). Search on the campus screen; folded "At other UCs" in the panel. `nameParts()` reads every campus's name style; `sameWord()` matches psychology/psychological.
- **F8 offline app:** `manifest.webmanifest`, `icon-*.png` (from favicon.svg), `sw.js` (network first, keeps a copy; registered in campus.js, not in the one-file copy, which also drops the manifest link). Site tests pass `service_workers="block"` except the offline check.
- **Tests:** site part `explore` (26 checks), `test_graph.py` checks the index files are current. Site suite 1787 checks.
- **Data bug seen:** UCR PSYC 112 units read as 117 (PDF); `build_reqindex.py` caps units at 12.

## 8l. Transfer view and general education (2026-12-05, branch `transfer`)

Andrew approved the community college tab and "implement all features" (GE, item 9; transfer credit, item 10). Details and sources: `docs/PLAN-all-uc.md`, "Explore features, UI cleanup, transfer and GE".
- **ASSIST:** its terms forbid using its data without permission; no API. The site only links to assist.org. Reading a student's own agreement PDF needs Andrew's yes.
- **Transfer view:** `site/transfer.js` (tab "Transfer", hash `#<c>/transfer/<program>`). `plan.college` adds two college years (years 1-2) before a transfer plan's UC years; `planStartYear()`, `atCollege()`, `offeredInSlot()` in `planner.js`. Share links keep the college (`k`).
- **GE:** `site/ge.js` (loaded after transfer.js), `pipeline/build_ge.py`, rules `data/ge/<c>_rules.json` (systems -> groups (`exclusive`) -> areas (`count` or `units`, `tags`, `early`, `note`)). UCSB, Santa Cruz, Irvine, Davis have it; Merced lacks rule counts; four campuses lack course data. GE slots are elective slots with keys `ge.<area>+...`; `courseInfo()` falls back to ge.json facts. `build_graph.py` keeps ge.json (`KEEP_IN_DATA`); the one-file copy embeds `ge` and `colleges`.
- **Tests:** site parts `transfer` and `ge`; `test_graph.py` checks ge.json is current.

## 8m. UI review changes (2026-12-08, on main)

Andrew approved all of A1-A17 and B1-B9 from the UI review. Details, measurements and test notes: `docs/PLAN-all-uc.md`, "UI review changes".
- **Focus and announcements:** `announce()`, `keepFocus()`, `closeOnBackdrop()`, `syncSheet()` in `map-panel.js`; `focusNewView()` in `app.js`. One live line (`#announce`); do not add `aria-live` elsewhere.
- **Plan:** requirements fold behind "Requirements" from 801 to 1439px (`syncReqs()`, `foldReqsAfterFill()` in `plan-grid.js`); Undo (`undoPlan()`, `sayWithUndo()` in `plan-share.js`, history in `student.js`); Move to (`moveToHtml()`); "needs" chips; one "assumed" note; short share links (`packPlanShort()`, `unpackSharedPlan()`).
- **Type:** fonts are served from `site/fonts/`; `build_single.py` embeds them. No Google request.
- **Tests:** site part `review`; `show_requirements(page)` opens the folded requirements before a test clicks inside them.

## 8n. Past grades (2026-12-12)

Andrew approved per course and per instructor past grades at UCSB and Irvine (course panel and pick lists). Sources, limits and refresh: `docs/PLAN-all-uc.md`, "Past grades".
- `pipeline/fetch_past_grades.py` (raw in `data/grades/raw/`, gitignored), `pipeline/build_past_grades.py` -> `site/data/<c>/past-grades.json` (`KEEP_IN_DATA`). Last five academic years, 10 or more letter grades.
- `site/past-grades.js` (after ge.js), `CAMPUS_DETAILS.<c>.pastGrades`; `pastGradesHtml()` in the map and plan course panels; `addPastGradesToPickLists()` from `setPanel()`.
- Other campuses: Berkeleytime needs its team's yes; others need Public Records Act requests (Andrew's call).

## 8o. Claude chat on the site (2026-12-17, branch `claude-chat`)

Andrew asked for a chat box on the site that reaches Claude directly, with voice, that only he can use. He chose the GitHub route ("Build A") over a server. Details and setup: `docs/claude-chat.md`.
- `site/claude-chat.js` and `site/claude-chat.css`, loaded by `wantsClaudeChat()` in `campus.js` only on a set-up browser or with `?claude`; not in the one-file copy. `window.stepwiseErrors` keeps the last 10 script errors for the page state.
- Messages are issues and comments starting `@claude`, with a folded "Page state" block. `.github/workflows/claude.yml` (claude-code-action v1, `CLAUDE_CODE_OAUTH_TOKEN` secret, `GITHUB_TOKEN`, commits as andrew-hanzhou-li) answers only Andrew's account, and only on issues and pull requests he opened.
- The GitHub token is checked to be Andrew's, then locked with his password (PBKDF2 and AES-GCM); voice is the browser's SpeechRecognition.
- Tests: site part `chat` (GitHub faked with `page.route`).

## 8p. Small movements and access (2026-12-17, on main 2026-12-23)

Andrew approved ten micro-interactions from a video, a WCAG 2.2 AA pass and quality-of-life changes, first on a branch. On main since 2026-12-23. Summary, placements and how to review: `docs/ui-polish.md`.
- `site/motion.js` and `site/motion.css` (inlined by `build_single.py`): switches, hold to confirm (Forget this device), the view pill, the loading skeleton, the transcript Read button as a progress bar, menus growing from their button, search boxes, the drag tilt. Transform and opacity only; off with `prefers-reduced-motion`; pointer ones off on touch screens.
- `site/saved.js`: the heart (saved programs, `stepwise-saved-<campus>`), "Saved:" on the front page. `site/access.js`: skip link, "/" to search. `map-marks.js`: Undo after "Clear all marks".
- Touch areas: 44px on coarse pointers (`style.css`, end). In the phone header the areas are drawn by `::before`, so the header doesn't grow (the SE layout checks).
- Audit: axe-core 4.14 found no WCAG 2.2 AA violations on the branch; reflow at 320px and 200% zoom is clean.
- Tests: site part `polish`.

## 8q. The look (2026-12-23, on main)

Andrew said the site still looked AI-made and asked for the cause first. He approved six changes ("Build them"), saw them, and published them ("Put it online"). The rules that came out of it are in `docs/design-brief.md`.
- **Map:** `site/map-routes.js` places each course below the ones it needs (`placeSteps()`) and always draws gray lines (`drawQuietLines()`), without the ones a longer chain implies (`linesWithoutShortcuts()`).
- **Words:** one line of instructions on the map, shorter text on the other screens; the rest is in About.
- **Type:** four sizes and one typeface. The six campus heading fonts are removed.
- **Boxes and controls:** no boxes around courses, one style for each kind of control, `--corner` for all of them.
- **Names:** `slotShortTitle()` in `planner.js` ("Elective"); `slotTitle()` is still the full name.
- **Motion:** the main button no longer leans toward the pointer.
- **Tests:** site part `look`.

## 8r. Slow and broken connections (2026-12-23)

Andrew asked for one big sweep instead of fixing random test failures two at a time. Every part of the site suite ran with slow files, with data arriving at random times and on a slowed processor, and a script clicked around at random on all nine campuses.
- **Address:** a course chosen on the old map while a program loads no longer puts the old program back in the address (`onItsWay` in `app.js`).
- **Loading rows:** a program opened within half a second of another one shows its gray rows (`startSkeleton()` in `motion.js`).
- **Files that didn't load** are asked for again the next time they're needed: the course list, the AP chart (`loadCreditTable()`), GE rules, past grades, the comparison with other UCs, the requirement lists and the college names. Before, each stayed missing until a reload.
- **Tests:** `open_page(page, address)` waits until the page shows that campus, view and program. Use it to open a page in a test. Site part `network` covers dropped files; `polish` covers the first two.

## 8s. Firefox and Safari (2026-12-23)

The site suite and the random-click script ran in Firefox and in WebKit, the engine Safari uses. GitHub now runs the site suite in all three browsers on every push to `main` and every pull request; `TEST_BROWSER` picks one (section 6). Found and fixed:
- **Map, in every browser:** the line "Further up: ..." covered a course near the map's edge while it was pointed at, and took its click. It now moves past the course if there's room (`keepOffFocus()` in `map-lines.js`). In the strip above a small phone's sheet there may be none, and it can still cover the course there.
- **Enter** in "Compare with" and in the college box did nothing in Safari, which keeps Enter for its suggestion list (`enterSends()` in `search.js`).
- **Search box:** a click selects its text in Safari too, so typing replaces it.
- **Hold button** (Forget, in the Claude chat): Safari dropped quick clicks, because the words change under the press. The words can't be pressed now.
- **Share link:** copying starts during the click (`copyWhenReady()` in `plan-share.js`). Safari allows it only then. Not confirmed on a real Safari.
- **Older Safari (before 16.4)** stops a whole file at a "not after" pattern, `(?<!`. Don't use one in `site/`; part `review` checks.
- **Looks, in Safari:** hint text was too pale, "Show:" had a line of its own, and a department could start lower than its neighbors.

What the tests do differently in a browser, and nothing else:
- **WebKit:** where Tab passes over links (Safari's default setting), a script gives focus to the first thing on the page that can take it, which has to be the skip link. The "ResizeObserver loop" notice isn't counted as an error. A second page stays open in the offline check, because a private window forgets its kept pages when the last one closes. The loop over every major opens at most 35 programs in 10 seconds: Safari stops a page that changes its address more than 100 times in 10 seconds (a reader can't get near it: arrow keys don't change the address, only choosing a course does).
- **Firefox:** "no connection" is a server that stops answering, because Playwright's offline switch also stops the kept pages.
- **Both:** Chromium prints the sample PDFs. So it has to be installed too.

## 8t. The catalog's words under a requirement (2026-12-23)

The data keeps rules that no node type can hold ("Econ 10A must be taken at UCSB") as `description` and `notes`. Until now the site never showed them. `site/req-notes.js` does. (Some notes are remarks written for Stepwise, on how the plan reads an unclear rule.)
- **Plan view:** under the requirement, list or course (`noteHtml()`, called in `requirementHtml()`). A note over 300 characters shows its start and "more"; what's open is kept in `openNotes` while the page is open. A folded list keeps its own note in view; a note on a course in it shows when the list is opened. A printed plan has it all, up to the cut below.
- **Beside the map:** a fold under each section in "Requirements" (`sectionNotesHtml()`, called in `showMajorSummary()`), with the text requirements too. Lists with the same note share it, with their names (the first three of more than four). A note for the whole section has no name.
- **Left out:** a first line that only repeats the heading ("Select two courses from:" over "Choose 2 of these"), courses the list has already, and words a text requirement shows already. Of 6,198 requirements with notes, 5,586 show one.
- **Over 2,000 characters** (33 notes, most of them whole pages of Berkeley's catalog): cut, with a link to that program's page in the catalog (print adds the address).
- **Not checked:** the plan doesn't read the rules in them. The About box and "How the plan works" say so. A full plan lists them (section 8u).
- **Print, fixed with this:** a printed plan had no list names or course codes in its requirements, because the print style hid every button there. A list that's folded on the screen still prints folded, as its name, its number of courses and its note.

## 8u. "Check these yourself" (2026-12-24)

A plan with every course could still miss a rule that's only in words. So once every requirement that counts is planned or done (an elective slot counts), `site/plan-check.js` puts a section at the top of the requirements with everything the plan can't check.
- **What's in it** (`notesToCheck()`): the notes and text requirements of each section (section 8t), then the program's own notes (`narrative`), which the Plan view showed nowhere before. Some are remarks on how the page was read ("the text prints CHEM 1LA"), and the section says so. With Auto-fill's plan, half of the finished programs have 4 or fewer, 171 of 1,767 have more than 10, and the longest list has 25.
- **What's not** (`usedInPlan()`): optional parts, options of a "one of these" that the plan doesn't use and courses of a unit list that aren't counted (they stay in while the list has an elective slot, which can become any of them, unless they're only a name), the bare heading "General Guidelines" (83 Berkeley programs), and the lines "The catalog also lists ..." and exam scores. An option in words ("or pass the exam") is left out too, unless it limits something (must, only, cannot, maximum, no more). When in doubt a note stays in: one too many costs a line, one too few could cost a term.
- **A fold of its own** (`checkHtml()`), not one of the areas: only one area is open at a time, and a student may want to compare the list with a requirement.
- **Auto-fill** says how many there are, after "Every requirement is planned", with a button that goes to them (`sayFinished()`, `showCheck()`). When the plan changes, that end of the message changes or goes with it (`refreshFinished()`). Scroll with `scrollReqsTo()`: `scrollIntoView()` moves the page's frame too.
- **Programs with nothing to count** (13: all their requirements are in words, or the catalog gives none): Auto-fill said "Every requirement is planned" over an empty plan. Now it says that the plan can't count them, also when such a program is planned beside another (`onlyInWords()`). Alone, it has no section, because its requirements are the same text.
- **A list without a number of units** says so under its name. It said "null units from these". (There was one, Berkeley Public Health's "Electives". Since section 8x it has its 6 units, so no program shows this now.)

## 8v. "Needed first" counts what the plan needs (2026-12-24)

- "Needed first, from other departments" listed what every option needs, also after the plan had picked another one. Economics at UCSB takes ECON 5 or PSTAT 120A: with ECON 5 planned, MATH 4A (for PSTAT 120A) stayed at 0/1. That was so in 277 of 1,767 finished plans.
- `outsideCourses()` now leaves out what an unused option needs (`optionsNotUsed()`: a choice or list that has all it needs doesn't need its other courses). Where a prerequisite is itself a "one of", an option that's planned already counts, unless it was failed. Two kinds of the courses that every option needs stay listed all the same: one that's in the plan, and one that a planned course's "needs" note names. The Physics minor's elective PHYS 129L needs PHYS 29 (`stillLacked()`).
- Not solved, and older: a course that a planned course needs, but that no required course or option needs, isn't listed there. Its "needs" note still names it.
- A failed course doesn't count there any more, and courses that are only planned are no longer called "done" in the count's words.
- Five finished plans keep an open course, and that's right. Four are UCSD's Environmental Systems majors: they require POLI 160AA, which needs POLI 10, and UCSD teaches that only in summer. The fifth is Davis Civil Engineering: Auto-fill picks ECI 140CN, whose prerequisites need ECI 040.
- The map, Auto-fill and the Transfer view still use every option (`chooseShown()` without `notUsed`).

## 8w. What a stranger can't do (2026-12-24)

Only a push to `main` changes the site. The owner's chat box (`docs/claude-chat.md`) is a way there, because it holds a GitHub token and Claude acts on what it sends. So:
- **Plan links and saved plans** (`cleanPlan()`): a course code has at most 30 plain characters (`isCourseCode()`), and an elective slot's key and program are short names. Before, a "code" could hold hidden words, and the chat box sent them as the selected course.
- **The address** can hold a stranger's words when a link names a program that doesn't exist. The chat box and problem reports use `knownHash()`, which has only the campus, programs and course that the site knows. "@claude" in an issue calls Claude, so words there matter.
- **The page's policy** (Content-Security-Policy, in `index.html`): the page runs only the site's own scripts and pdf.js, so text that got in as code wouldn't run or read the token. A new script, font or outside address must be added there, or the browser blocks it. `build_single.py` takes it out of the one-file copy (`ucsb-prereq-map.html`), whose scripts are inside the page, so that copy doesn't have this protection, online either.
- **Playwright's `wait_for_function` doesn't work under the policy**, and its setting that turns a policy off does nothing in WebKit. `tests/test_site.py` has its own `wait_for_function()` in that place, so every part runs with the policy on, as visitors have it. `tests/live_check.py` has `wait_until()`.
- **Share links and "Copy a link to this course"** leave out what's behind a "?" in the address. The preview picture of a shared link comes from stepwise.duckdns.org (it was the old name).
- **What's left:** a plan that somebody shared can still have words in its course titles and college name. They reach Claude only packed, in the "Plan link" line, and only when "Attach my plan" is ticked. `claude.yml` tells Claude to use them as data.
- **The workflow** (`claude.yml`) uses one exact commit of the Claude action and one version of Playwright.
- **Not in the code:** a rule on `main` (step 4 in `docs/claude-chat.md`), and the server in front of GitHub Pages (Caddy) with its DuckDNS name. Whoever has either of those can replace the whole site.

## 8x. The heaviest audit findings (2026-12-24)

An outside audit compared 1,781 programs with their catalog pages. Its 93 heaviest findings are corrected here, with 39 other programs (the same mistake, one found beside it, or a clearer note). Most were rules the catalog keeps only in words ("six quarters", "to bring the total to 71 units", "from the department's list"), so a list was empty, asked for one course, or let a student finish too early.
- **UCSB, in the converter** (`pipeline/build_majors.py`): a course "for 6 quarters" is six of it (`quarters_asked()`); "electives to bring the total to 71" asks for what the rest of the section leaves (`total_asked()`, `fill_totals`); a list whose tests no course can pass together ("FEMST 120 and FEMST 121") is read as "any of" (`impossible_set()`); "8 units from a list of approved courses" becomes an `open` list.
- **New keys of `edits`** (`pipeline/convert/edits.py`), for every campus with a `section_choices.json`:
  - `new`: a group the record leaves out, by its name, with `position` if it isn't the last;
  - `times`: `{"course": "CT 1", "times": 3}`, a required course to take three times, in every track that requires it;
  - `add_from`: the courses of other groups of the section ("one more from the list above");
  - `open`: the department keeps the list.
- **A count larger than the list** stays as it was written (`without_repeats()` and `with_twins_joined()` in `convert/prose.py` made it as small as the list). `check_fixes.py` still reports such a list, as "choose 6 of only 4 items": check that it's meant.
- **Riverside's `lettered`:** the catalog writes "ANTH 115E-Z" and "LWSO 175 (E-Z)" for all lettered courses of a number, and each is a course of its own in the course list.
- **UCLA** has a `section_choices.json` now, read at the end of `build_majors.py`, in the same format.
- **A second reading** by checkers who hadn't written the fixes compared 107 changed programs with the catalog. What they found is corrected too: the M.E.T. programs at Berkeley need two sections of UGBA 196, Irvine's six quarters of lessons are in one area, and a course that Davis lists under several codes counts under each in Plant Biology A.B.
- **Numbers that differ for transfer students** (Irvine's and Santa Cruz's music majors): the plan counts the number for students who start as frosh, and the note gives the other.
- **The electives of the UCSB music majors** ("to bring the total to 71 units") can be more than a student needs: the number is what is left after the smallest units of every other course, and a quarter of lessons has 3 or 4 units. The note says so. A second list ("or 71 units in all") can't count repeated lessons, because each repeat belongs to one list.
- **Santa Cruz's Jazz minor** has its lower-division theory course in one group with the jazz ensembles: two quarters of MUSC 3 take the place of the course and of two ensemble quarters.
- **Shown in words, not counted:**
  - UCLA Biology's two laboratory courses: the catalog doesn't say which courses are laboratory courses.
  - Riverside's applied mathematics options in biology, chemistry and environmental sciences: the catalog doesn't say if the core's MATH 135A-B or 149A-B also count in the option's list. The plan counts them as before, and a note tells the student.
- **Auto-fill leaves four UCSB music majors short** (double bass, percussion, trombone, tuba): their lessons (MUS 126A, 129, 128B, 128D) aren't in the course list, so it plans the first quarter only.

## 8y. The next audit findings, and places in a total (2026-12-25)

The audit's 139 serious findings of the next weight, each read again on the catalog page: 116 are corrected and counted, 6 are now said in words, 16 were solved already, and one (Berkeley Bioengineering and Materials Science) was no mistake. 128 programs changed, some of them for the same mistake or for one found beside it.
- **UCSB, topics series:** a note line "- MUS 101AA-ZZ" names every lettered MUS 101, which the catalog's list leaves out. `lettered_topics()` adds the current ones to the list, unless the list is "complete all of" and no hand fix makes a choice of it. The Architecture & Urban History minor leaves ARTHI 186 out (`exclude`): the catalog counts only "approved" ones and doesn't say which.
- **New key of `edits`:** `apart`, `{"units": 20, "label": ...}`: the rule's courses may count elsewhere too, except for that many units (UCLA: "20 units applied toward the minor must be in addition to units applied toward the major").
- **Santa Cruz's `not_shared`** can name `sections`: only those sections lose the `may_share` that DC and exit courses get. The History of Art and Visual Culture majors need it: 13 courses *including* the exit seminar. It can also name `groups` (with `"sections": []`): DC or exit groups inside a section that lose it while the others keep it (Computer Engineering B.S.'s DC group beside its capstone).
- **A total over several lists** ("18 units in all", "43 upper-division units") is a `may_share` list in units beside them. Every course of those lists must be in it, or a student's course is missing from the total.
- **Places in a total** (`listsInTotals()` in `site/plan-requirements.js`): an elective slot kept in a list is also a place in a total that counts all of that list's courses. Auto-fill kept a second one, so it planned 40 units for Davis's Biological Sciences minor of 18 (now 20). It doesn't count for the other option of a "one of these", for a list that also has a rule in words, or in two totals that aren't shared.
- **The map** (`placeSteps` in `site/map-routes.js`) threw an error when a step had no free row left (Riverside Mathematics, chemistry option, at some window widths).
- **In words, not counted:** Riverside's POSC 182 topics (E, F and G are one course in the list), the 32 EEMB units of UCSB's Ecology and Evolution B.A. when the student takes the way with 9 units of electives, and graduate courses at Riverside and Santa Cruz, which their course lists don't have.
- **A judgement:** UCSB's Earth Science B.S. in Geology asks for one physics series. The catalog's record stores PHYS 6 *and* one of two other series, under the name "Physics Course Options"; the other Earth Science emphases ask for one.
- **A second reading** by checkers who hadn't written the fixes compared all changed programs with the catalog. What they found is corrected too, among it five courses of 1 unit at most in Davis's engineering electives, discussion sections in Biological Sciences, and the major's own courses in Riverside's Administrative Studies lists.

## 8z. One course with several codes, and Davis's units (2026-12-27)

Three rules the audit found in many programs at once.
- **One course, several codes.** Berkeley's COMPSCI C100, DATA C100 and STAT C100 are one course. The site knew only online versions, so a course counted once per code, and a list refused it under a code it didn't name (Davis's HDE 117 taken as ENT 117).
  - `pipeline/same_courses.py` finds the codes in three ways: `cross_listed` in the catalogs; their words ("Same course as History 168A", "ANTH 113 and CH ST 109 are the same course", "(Cross-listed with SIO 164.)"); and one title, number of units and description printed by two to six departments (Berkeley's DATA C104, HISTORY C184D and STS C104D, which its catalog doesn't link). Two descriptions are one if they begin alike (the first 200 characters, but for a word or two) and at least 78% of all their words are the same: the least alike of the real pairs read by hand have 80%, while Santa Cruz's BIOL 100 and CHEM 103, two courses called "Biochemistry" that only begin alike, have 71%.
  - Two codes stay apart when their units differ, or their titles and descriptions do (Merced's catalog links Teaching Science with Teaching Mathematics). Under different titles they are one course only if the words of each name the other by its full code, or both catalog entries link each other and their descriptions begin alike, or one has none (San Diego's ETHN 172 "Afro-American Prose" and LTEN 183 "African American Prose"). Without words in the catalog, also: titles every department has ("Special Topics"), the parts of a series (10A, 10B), and a lower-division, an upper-division and a graduate version.
  - The first version read only the first two words above and missed 92 groups at Berkeley alone. A check that tries only the pairs already joined can't see that: `test_other_codes_read_by_hand` (tests/test_graph.py) names pairs read from the catalogs.
  - `build_graph.py` writes them into each course's `same_as`. Courses that are only in a pool have no node: theirs are in the graph's own `same_as`.
  - A requisite that writes a course with other zeros than the catalog (Riverside's "CHEM 01HLA" for CHEM 1HLA, Davis's "MAT 27A") names the catalog's course (`with_catalog_zeros()`). Before, the map had a second box for it, marked "retired".
  - `codesOf(code)` in `site/map-marks.js` gives all codes of a course, with its online version. **Use it for every question about a course a student has** (done, planned, failed, counted, its units); `taken.has(code)` and `plan.placed[code]` alone see one code. `courseInfo(code)` gives the facts of the other code when the map doesn't have this one.
  - **Limits.** "At most two ECON courses" is about the code the student has: with ENVECON C102 it isn't an ECON course, with ECON C102 it is, though they are one course. The same department's other code doesn't escape: COGSCI C131 falls under a limit that names only COGSCI 131. So a list that names both counts the course at the student's own code (`asTaken()` in `site/plan-requirements.js`), and at another one only if it doesn't name that. "At least three EPS courses" takes a course listed together with EPS under any of its codes (`isOfLimit()`); that's a judgement, the catalogs don't say it.
  - `plannedAs(code)` gives the code a course is planned under. Unit totals, "You can take next", the Transfer view and the messages use it.
  - San Diego's department maps list a course under each of its codes, as an "all" list; the count takes it once (`progressWith()`).
  - Programs that aren't on screen ("You're close to", "Compare with"): `requirements.json` has one code for each course that has several, in `same`. An option whose courses all count already isn't free there any more, and "2 units of SAS 192" is one course.
  - The row says which code it is ("taken as ENT 117"), and the course's panel names the others.
  - **One course written as two required rules** can't be met any more, since it counts once. Two programs' requirements had that: Berkeley's Structural Engineering minor ("CIVENG C30 or W30" and "MECENG C85 or W85") and Davis's Environmental Science and Management (a hand fix that had added LED 150 beside ABT 150). Don't add a course's other code to a list by hand; it isn't needed.
- **Davis's old codes.** `data/ucd/other_codes.json`, written by the converter, has the codes its pages give one course ("GEL/ESP/EPS 150A") and old codes with the course that took their place (GEL 108 is EPS 108). A list that named both had the course twice; `without_doubles()` in `convert/rows.py` keeps one.
- **Davis's units.** The pages print the units beside a choice ("Select any five upper division courses: 20"), and the converter read them but didn't use them: AAS 198 taken for one unit finished a requirement. `with_printed_units()` in Davis's `build_majors.py` now makes them the choice's `min_units`, where its courses could come to fewer; "MAT 192 (must take 3 units)" is 3 units of MAT 192.
  - A course the page *names* with fewer units is enough by itself. In "any upper division course" only a course of 3 units or more is.
  - Rules written by hand have their units in `section_choices.json`, key `units`: `{section, with, count?, units, only?, enough?, exact?, why}`. `with` is a course in the rule; `only` means the units are for that course and not for the whole choice; `enough` lists smaller courses that the page names, so each is enough by itself (NAS 050, one unit, under "Choose one: 4"); `exact` means no smaller course is enough ("one 4-unit course").
  - Auto-fill plans a variable-unit course for the units its rule still misses (`giveMissingUnits()` in `site/plan-autofill.js`).
  - A variable-unit course marked as taken outside the plan counts its fewest units. In a list that asks for units its row says so, with a button to set them (`unitsNotSetHtml()`).
  - Left as they are, because the page prints no units or asks for one: Biotechnology's internship and Civil Engineering's career competency.
- **Courses that can be repeated.** UCLA's ENGL M191D is also GENDER M191D, "may be repeated for credit with topic change". A student who has it under two codes has two courses.
  - `repeats()` in `same_courses.py` reads the catalog's words. Berkeley says it only in a field, so its courses are in `data/ucb/repeatable.json` (any campus can have that file). The graph marks them: `repeats` on a node, and a `repeats` list for courses without one.
  - `timesHeld(code)` (`site/map-marks.js`) is how many times such a course counts. A list that names only one of the codes still counts it once, because it has one row for it.
  - Davis, Santa Cruz and Merced keep it in fields of course pages we haven't saved, so there a course with several codes counts once.
- **A second attempt under another code.** `heldAs()` and `plannedAs()` prefer the attempt that didn't fail, the GPA leaves out a grade that a later one replaces (`repeatedLater()` in `site/grades.js`), and dragging a course's other code into the plan moves the course that is there. An old plan or link can hold two codes of a course: the later one is marked "same as" (`plannedTwice()`).
- **Only one of two courses earns credit.** San Diego: "Students may not receive credit for both CSE 151A and COGS 188". They are two courses, so they aren't joined.
  - All nine campuses have a table. The others say it as "Not open for credit to students who have completed ..." (UCSB, Davis, UCLA), "Credit is awarded for only one of ..." (Riverside), "Cannot also be taken" (Merced), "Overlaps with" (Irvine) or in a field of the course's page (Berkeley, read as `not_after`).
  - "This course and A, B or C" is the course against each of them, not A against B. And a program that asks for two of a rule's courses itself doesn't get the rule (`asked_together`).
  - The rules are in `data/<campus>/no_double_credit.json`, with the catalog's words: `one_of` (the one taken first; without quarters, whichever counts first), `not_after` (BILD 10 earns nothing after BILD 1, but both count the other way round) and `partial` (only 2 units after the other one: shown in the course's panel, not counted). `programs` limits a rule to the degrees whose page says it.
  - `one_credit()` in `build_graph.py` gives a program the rules it can meet. `withoutCredit()` in `site/student.js` applies them; Auto-fill doesn't plan such a course.
  - A course marked as taken has no quarter, so for `not_after` nobody can say which came first, and both count.
  - **Exams** (`examOnly()`). Of "only one of these earns credit", an exam gives way: with PHYS 2A from AP Physics C, a student who takes Riverside's PHYS 40A gets its credit, and 2A stops counting. The campuses' exam charts say so ("may still take BILD 1, 2 and 3 for credit"). But "no credit after ECON 20A" holds after an exam too, because the exam came first: Irvine's ECON 1 then earns nothing.
  - A rule in the graph can have two marks. `major_only`: the second course counts for the degree's units, not for the major (UCSB's "major credit for one course", and every rule with `programs`). `outside`: some of its courses are only prerequisites on the map; Auto-fill reads it, the count doesn't.
- **Auto-fill and credit** (`site/plan-autofill.js`). It plans no course that earns no credit beside the others (all 1,604 programs, 2026-12-28).
  - `creditClashes()` counts, for each option of a "one of", the courses that earn nothing beside what the plan needs anyway. The option with the fewest wins, also when a required course's own prerequisite would lose its credit (Riverside's Statistics takes MATH 9B, because STAT 155 needs 9C, which earns nothing after 5C).
  - A course that a program requires by name is certain, also when another program's "one of" names it: Irvine's Chemistry B.S. requires MATH 2A and CHEM M2LA, so a biology major beside it takes those series.
  - `stuckIn()`: then, beside a series the student has begun, the option whose courses' prerequisites that series brings. With AP Calculus BC, UCLA Biology goes on with MATH 32A, so it takes PHYSICS 1A-C (PHYSICS 5A needs LIFESCI 30A-B or MATH 3A-C). A course the student has through an exam brings no prerequisites of its own.
    Words in an "or" leave a prerequisite open only when the student can count on them (`anotherWay()`): a placement test, class standing, or UCSB's "3B can be taken simultaneously" before ECON 5. Consent, "equivalent" and exam scores don't.
  - A course the student has decides between series. With Riverside's CHEM 002A-C taken, the plan goes on with their labs and not with the honors series (`pickOneSets()`), and an exam's course takes nothing from a series (`clashesBeside()`).
    An option the student has finished comes before all others (UCSB's Physics minor with PHYS 7L, 6AL and 6CL), and one course doesn't start an honors option (San Diego's "MATH 31CH and 180A" with 180A alone).
  - A credit rule has no way round it: Auto-fill doesn't take Davis's CHE 2AH-2BH because CHE 2B earns nothing after CHE 4B, and `pickCourses()` takes no course whose prerequisite would earn nothing (San Diego's MATH 100C after 103A-B). What asks for such a prerequisite stays flagged. (Open: say in words that the course the student has gives the same credit, as with San Diego's MATH 31AH where MATH 109 asks for MATH 18.)
  - `fillAgain()`: Auto-fill keeps its earlier picks. When the filled plan still has a gap (`planGaps()`: a requirement, a prerequisite, a course without credit), it fills once more without them, and the plan with fewer gaps stays. The message names what went out. What the student added, moved or graded always stays. So a second program added later gets the series it needs.
  - `withPrerequisites()` plans the prerequisites that the chosen courses ask for, and of a "one of" only one option, honors courses last. Before, it planned every option's courses: 835 units too many in 173 programs.
  - A prerequisite that would cost a course of the major its credit isn't planned, nor one that earns nothing after a course the student has. The course that asks for it stays flagged.
- **Courses that took another's place.** Davis's BIS 2A-2B-2C are now BIO 2, 1 and 3 (the biology department's page): `data/ucd/replaced_courses.json`. A requisite that names the old course takes the new one too, and Auto-fill plans the new one (`replaced_by` on the node).
- **Requisites corrected by hand.** `pipeline/overrides.py` reads a campus's `overrides.json`: the catalog's text it was written for, and the rule. If the text changes, the correction is left out and the build says so. UCSB had this; Riverside has it for nine Business courses ("BUS 106/ECON 134 and BUS 132 or BUS 133").
- **Known limits of these rules** (from the outside reviews of 2026-12-28):
  - A list that names one code of a repeatable course counts it once, also after two topics under two codes (Riverside's Media and Cultural Studies minor, Irvine's International Studies "two of INTL ST 183A").
  - "Concurrently" is read as "after", so two such courses in one quarter both count. In one quarter, or both only marked as taken, two courses of a `one_of` rule also both add their units.
  - A rule for some programs reaches the other program when two are open together.
  - `not_after` is left out where the first course isn't on the program's map at all.
  - A variable-unit course added by hand to an `each_units` list doesn't count until its units are set, and nothing says why.
  - "You're close to" and "Compare with" don't know these rules. Davis, Santa Cruz and Merced keep "may be repeated" on pages that aren't saved.
- **Units for each course.** `each_units: 4` on a list is UCLA's "three electives (minimum 4 units each)". A course with fewer units doesn't count there. One of 1 to 4 units counts when the student sets 4; Auto-fill plans it for 4, and only if the list has nothing else.

- **Shared limits** (`programLimits()` and `fitsShared()` in `site/plan-requirements.js`). "No more than 8 units of 195, 198 and 199 may be applied toward the major" is one limit for several lists. `limits` on the program itself, or on an `all` node, holds for all the lists inside it together; a course counts once in it, however many lists it's in. In a list counted in units, what's left of a unit limit counts. A list's own `limits` stay for that list alone. Only `most` works on a program or an `all`. The panel shows each with how much of it is used. A list in an optional section doesn't use it up.
- **Units of courses in long lists.** A course of a list too long for the map has no node, so the graph has its units in `pool_units` when they aren't 4 (UCLA's ENGL 188SC has 2).
- **One track.** Of whole tracks ("complete one of the following tracks"), Auto-fill plans only the chosen one, also when it ends a course short.

## 8za. Riverside: rules from the catalog check (2026-12-28)

Rules added while fixing Riverside's audit rows (branch `site/ucr`). Hand fixes stay in `data/ucr/section_choices.json`, written against `data/ucr/raw/unfixed/`; `check_fixes.py` must not gain problems except codes the catalog names but its course list lacks.
- **Units are not a course number** (`head_of()` in `pipeline/campuses/ucr/extract.py`). A course entry is "CODE Title N Lecture ...". When the number read as units ends a course code ("ECON 060 Engineering ECON 060 Engineering Economics 4 Lecture"), the catalog printed the code twice: the title follows the second code. On a line of a program's list it is the next course, not an entry. Before, ECON 060 had "60" units. `test_units_are_not_course_numbers` (tests/test_ucr.py).
- **Versions of one course** (`versions_of()` and `with_versions_joined()` in Riverside's `build_majors.py`). A course and its summer, writing or honors version (ANTH 127 and 127S, ENGL 102 and 102W, RLST 013 and 013H) give credit once. Two codes are versions when they have one subject, the numbers differ by one S, W or H, title and units are the same, and each entry says "Credit is awarded for (only) one of" with the other ("... the following sequences" doesn't count). In a choice of several courses the pair becomes one nested "one of"; in a list counted in units it gets the limit `{"most": 1, "codes": [...]}`. A choice of one is left alone. This is separate from section 8z's `same_as` (one course under several codes): versions are two courses, and a student can take both, but only one counts.
- **`narrative`** (a key of a program in `section_choices.json`, with `why_narrative`): sentences for the whole program that the translation left out ("Juries are mandatory for ... the Performance Track"). `build_majors.py` adds them to the program's `narrative`, once each.
- **Two lists with one cap.** A rule over two lists ("for 2.d) and 2.e) combined, not more than two courses may be taken from the same department", the nine Law and Society majors) is one choice of both lists with `least` limits for each list's share and `most` limits per department (edits `remove_item`, then `new`). History is HISA and HISE together.
- **Courses only in words are counted when the total says so.** Anthropology's "at least 6 courses (24 units)" in a concentration includes two courses in two subdisciplines (four, one in each, for the four field approach). They are a units list of any upper-division ANTH course; the subdiscipline rule stays in the notes.

## 8zb. UCLA catalog corrections (2026-12-28, branch `site/ucla`)

The 80 open UCLA rows of the outside audit, each read again with the catalog's words: 42 fixed and 18 shown as notes; the 20 per-course unit rows followed after the `each_units` merge (17 fixed, 3 notes). Also fixed: two rows that a catalog check opened later (Dance's Group 2 is at most 10 units; Geophysics' area groups are only suggestions), and two older points (Latin American Studies' languages, the Conservation Biology minor's field quarter). `tests/test_ucla.py` is new and runs in CI.
- **New key of `edits`** (`pipeline/convert/edits.py`, every campus): `add_limits`, a list of limits added beside the ones the list already has. `limits` replaces them. Spanish and Portuguese needs both: "at least two in Spanish" and "at most three 197 or 199".
- **`drop`** also takes the dropped codes out of the limits under the edited rule, and removes a limit that has no codes left.
- **New key of `edits`:** `in_lists`, a rule for every list under the edited rule (or the whole section): `{"each_units": 4}` goes on each list that has a course of fewer units; `{"add_limits": [...]}` goes on each list that has a course of the limit, with only that list's codes. The 20 UCLA unit rows use it (from `research/ucla_unit_rules.json`): "each course at least 4 units" is `each_units`, "no more than 8 units of 195 and 199" a units limit plus the sentence on the major. Where the page lets two 2-unit courses count as one, the rule is only a note; where that needs a department exception, the lists get `each_units: 4`.
- **UCLA converter** (`pipeline/campuses/ucla/build_majors.py`):
  - a rule's line becomes its notes if it says more than the bare rule (`says_more()`: over 40 characters after the first clause, without "(or ...)" asides). This changed the notes of 53 programs;
  - an "all" that holds only one list gives that list its notes;
  - "N units from one of the following groups" is one of the groups, each with N units (Computer Engineering);
  - "X and Y must be taken together" makes the pair one option of each list that has both (`taken_together()`). A pair is not joined into the lists beside it;
  - a substitution group inside a choice stays optional, so `with_substitutes()` makes the substitute an option of its course. Before, the substitute counted as one more course of the choice (Engineering Geology's three of EPS SCI 1, 51, 61, M71). This applies only to "may be substituted" sentences.
- **Judgements:** Jewish Studies' "two 197 or 199 courses" includes HEBREW 197 and 199, because its electives take the whole Hebrew subject area. Latin American Studies counts each language sequence by its last course, and an elective slot can stand for another language.

## 8zc. Irvine: the biology school's requirements (2026-12-28)

The ten majors of the School of Biological Sciences say "All students must meet the School Requirements", and that list stands on the school's page, which isn't saved in `data/uci/raw`. So Auto-fill planned none of it and said that every requirement was planned. Each major now has a "School Requirements" section (`data/uci/section_choices.json`), read from the catalogue page on 2026-12-28: core biology, chemistry with its laboratories, mathematics, one of four statistics or mathematics courses, and one of two physics series with its laboratories. Biology/Education leaves out the three courses that its own outline excludes. The page prints honors chemistry as CHEM H2A; our course data still has it as M2A.

## 9. Earlier campuses: short notes

- **UCSB:** the original site, moved under `/ucsb/`. It has its own labels and 1,563+ site checks, and is the source of the one-file copy.
- **UCSD:** catalog plus department maps, offerings and an AP chart. Prose majors were translated twice and reconciled.
- **UCLA:** CourseLoop JSON. Majors have limits ("only one of PSYCH 127A-C"), substitutions, unit rules and series weights (JAPAN 100S counts as 3). There were full audits plus verification passes. Known gaps: Psychobiology M117A-C, CS BS count beside its units, Environmental Science A&O SCI 186.
- **Berkeley:** Coursedog. Renumbered courses are accepted in requisites (`data/ucb/renumbered_courses.json`). Cross-listed twins come from the catalog's equivalent-course groups, and `same_courses.py` finds the ones it doesn't link. Hand fixes use `inside`/`remove_item` edits. "Choose N of N" counts as required in Auto-fill.

## 10. Scratch tools (session-only; lost when the container goes)

These are in the session scratchpad:
- `mine/ucd_outline.py` (outline and page rows); `ucsc_tools/packets.py <out_dir> <prefix> <size> [stem ...]` (Santa Cruz audit packets);
- `mine/merge_fixes.py` (merge audit outputs into `section_choices.json`; an entry replaces a program's whole entry);
- `mine/rebatch.py`;
- `ucd_audit/AUDIT.md` and `REAUDIT.md`, `ucsc_audit2/AUDIT.md` and `REAUDIT.md` (the audit guides). Tell audit agents to write only their output file: one overwrote a scratch script once;
- `ucr_tools/packets.py`, `ucr_tools/merge_round.py` (per-program merge of audit outputs), `ucr_tools/dbg.py <stem>` (one major's Auto-fill shortfall), `ucr_audit*/REAUDIT.md`;
- `sweep_flag.py <out> <campus>` (Auto-fill sweep, server on port 8766) and `sweep_sum.py` (compare two sweeps).

Rewrite them from these notes if they are gone. `docs/PLAN-all-uc.md` and this file are the durable record.
