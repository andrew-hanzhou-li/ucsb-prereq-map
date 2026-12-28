# Plan: the prerequisite map for every UC

Status: built, and this plan is now history. By 2026-12-05 all nine campuses were live at https://stepwise.duckdns.org. The first line of the original plan read "Status: plan only. Nothing is built until Andrew answers the open questions at the end." The plan below is kept as it was written. The sections from "Decisions (Andrew, 2026-11-27)" on record what was decided and built, campus by campus.

Some parts of the plan were built differently or not at all. The static course pages and sitemap of phase 4 weren't built. UCSB's scripts stayed at the top of `pipeline/` instead of moving into `pipeline/common/`, and shared converter code went into `pipeline/convert/`. The transfer view links to ASSIST and doesn't read its data (see "Explore features, UI cleanup, transfer and GE"). For the current state, read the code, the [README](../README.md) and `All-UCPlanner.md`.

## Goal

Turn the UCSB prerequisite map into one site for all nine undergraduate UC campuses. Like UCPath, you **choose your university first**, then everything after it (majors, courses, plan, credit) belongs to that campus.

For each campus, a student can:
- **see every major's prerequisite chain** as a map;
- **build a quarter-by-quarter plan** (semesters at Berkeley and Merced) with AP and transfer credit;
- **share the plan as a link**;
- **find any course's page** from a web search.

## Who it's for, and what already exists

- **Current UC students** choosing classes and planning a major. Official tools (GOLD, Schedule of Classes, degree audits) show requirements, but not the chain of prerequisites as a map or plan.
- **Transfer students** come later (phase 6). ASSIST and UC TAP are the official tools, and TransferPlanner and Plan My Transfer already exist, so we don't start there.
- **Other student tools** are mostly one campus each, and mostly grades or schedules (e.g. Berkeleytime). I found nothing UC-wide with prerequisite maps per major. That gap is ours.

## What stays the same (from the current site)

- **No backend, no accounts, no logins.** Plans live in the browser and in the share link.
- **Unofficial and honest:** every course links to its official catalog entry.
- **Plain Python pipeline + plain JavaScript site.** No framework.
- **Everything works offline**, once loaded.

## What the campus research showed

Every UC runs a different catalog system, so each campus needs its own fetcher and its own prerequisite parser.

| Campus | Catalog | Plan |
|---|---|---|
| UCSB | Coursedog API | Already done |
| UCSD | Plain HTML pages | Next: easiest to parse |
| UCLA | Custom site (Next.js) | Next: largest audience; read its page data |
| UC Merced | Acalog (Modern Campus) | One adapter; Acalog is common |
| UCSC | Custom catalog | Its own adapter |
| UC Berkeley, UC Riverside | The catalog address redirects to a registrar page; course data lives elsewhere | Research first |
| UC Irvine, UC Davis | Didn't answer from the cloud machine | Check from a home connection |

Majors (degree requirements) are much harder than courses: most catalogs write them as prose. So each new campus ships in two steps:
1. **Courses and prerequisites:** every course's chain, a map per department, course pages.
2. **Majors:** a map and plan per major, only where requirements can be read reliably. Otherwise a major page links to the catalog, and the student adds its courses by hand.

## Design: UCPath-style flow

```
┌───────────────────────────────────────────────────────────┐
│  [name]                                  About   Help     │   <- plain bar, no tagline
├───────────────────────────────────────────────────────────┤
│  Choose your university                                   │
│                                                           │
│  Berkeley     Davis       Irvine      Los Angeles         │   <- plain list, campus names
│  Merced       Riverside   San Diego   Santa Barbara       │      in UC's own order; campuses
│  Santa Cruz                                               │      not ready yet are greyed,
│                                                           │      with "coming" beside them
│  [ remember my choice ]                                   │
└───────────────────────────────────────────────────────────┘
               │
               ▼
┌───────────────────────────────────────────────────────────┐
│  [name] / UC Santa Barbara ▾          Credit  About       │   <- campus is always visible
│  Major or minor: [ Computer Science B.S.        ▾ ]       │      and switchable, like
│  Map | Plan                                               │      UCPath's institution context
├───────────────────────────────────────────────────────────┤
│  (the map or the plan, as today)                          │
└───────────────────────────────────────────────────────────┘
```

**Addresses carry the campus:** `/#/ucsb/computer-science-bs/plan`. Old UCSB links keep working, because they redirect to `/ucsb/`.

**Plans and credit are saved per campus.** Switching campus never mixes or loses data.

## Design: not looking machine-made

The current masthead ("The Prerequisite Map", a tagline, "· unofficial") is one of the patterns these checklists flag. The redesign follows a merged checklist from Anthropic's frontend-design skill (Apache-2.0), unslop-ui-skill (MIT), avoid-ai-design (MIT) and anti-slop (MIT). For this site, the rules that matter most:

1. **The product's own artifact leads,** not a marketing hero: the first screen is the campus list, and then the map or plan.
2. **A real name as a plain wordmark.** No "The X Map", no tagline, no middot strings.
3. **Type:** one or two deliberate faces. Not Inter, Roboto, Geist or the Space Grotesk / Instrument Serif set. Numbers in plans and tables use tabular figures.
4. **Color:** a few named colors chosen for this product, with one accent used sparingly. No gradients, glass or purple; not cream and terracotta. Body text near-black. Light by default.
5. **Components:**
   - cards only for real separate objects, never nested;
   - a mix of square and rounded corners;
   - borders instead of identical soft shadows.
6. **Copy:**
   - sentence case;
   - buttons name the action ("Add to plan", "Share this plan");
   - no puffery or em-dash labels;
   - empty screens say what to do next.
7. **Motion:** only in answer to a click. No fade-ins, and reduced motion is respected.
8. **Process:**
   - write a one-page design brief (colors, type, layout) first;
   - mock up 3 clearly different directions as screenshots for Andrew to pick from;
   - check the chosen one with the "silhouette test" (could this be anyone's site?) and the checklist;
   - add an automatic scan in CI.
9. **No UC logos, seals or campus marks** (trademarks). Plain campus names only, and "unofficial" said once, in About.

## Architecture

```
pipeline/
  common/        schema, the prerequisite tree format, graph building (moved from today's scripts)
  campuses/
    ucsb/        fetch.py + parse rules (today's code, moved)
    ucsd/        fetch.py + parse rules
    ...
  build_site.py  builds site/data/<campus>/... for every campus that's ready
site/
  index.html     the campus list, then the app
  data/<campus>/ courses, prerequisite trees, programs, credit tables
  <campus>/course/<code>.html   one static page per course, for search engines
  sitemap.xml
```

- **One shared course format,** so the map, planner and credit code don't care which campus the data came from. Only the fetcher and the prerequisite-sentence rules differ per campus.
- **Term system per campus:** quarters everywhere except Berkeley and Merced (semesters). The planner grid reads this from the campus's settings.
- **AP credit tables per campus:** each UC publishes its own.

## Quality bar (a campus ships only when it passes)

1. **Parser accuracy:** at least 95% of a hand-checked sample of 300 courses parse into the right prerequisite tree. The sample is in the repo, as UCSB's `test_labels.json` is today.
2. **Data checks:** like today's `test_graph.py` (30,000+ checks), run per campus.
3. **Browser checks for the campus flow:**
   - pick a campus;
   - switch campus without losing plans;
   - old links redirect;
   - share links;
   - phone width.
4. **The UCSB checks keep passing** (1,563 today), so nothing gets worse for existing users.
5. **Review rounds after each phase:** correctness, dead code, security, design checklist, and an independent review.

## Phases

| Phase | What | Done when |
|---|---|---|
| 0 | Design brief, 3 directions, Andrew picks one | Picked direction written down |
| 1 | Campus-first shell; UCSB moved under `/ucsb/` with the new design | All UCSB checks pass; old links redirect |
| 2 | UCSD: courses and prerequisites, then majors | Quality bar met |
| 3 | UCLA: same | Quality bar met |
| 4 | Static course pages + sitemap for every ready campus | Pages validate, sitemap submitted |
| 5 | Remaining campuses, in the order their data proves readable | Quality bar per campus |
| 6 | Transfer view: which community college courses count (ASSIST) | Only after checking ASSIST's terms |

## Risks

- **Catalog terms of use:** each catalog is read the way its own site loads it, politely (cached, a few requests), and attributed. Check each campus's terms before shipping it.
- **Catalogs change yearly:** the pipeline runs each year, and checks fail loudly if a format changes.
- **Accuracy:** wrong prerequisites hurt students. That's why there's a quality bar per campus, links to the official catalog everywhere, and "unofficial" in About.
- **Scope:** nine campuses is a lot. Phases ship one campus at a time; a campus that isn't ready shows "coming", never a half-working map.

## Decisions (Andrew, 2026-11-27)

1. **Repository:** grow `ucsb-prereq-map`, on a branch (`all-uc`). Rename later if wanted.
2. **Name:** decided later. The mock-ups use a placeholder, and Andrew picks when he sees them.
3. **Campus order:** UCSB, then UCSD, then UCLA.
4. **Majors on new campuses:** courses and prerequisite maps first; majors later.
5. **Design:** direction C, "Timetable" (Andrew asked for my recommendation). See `docs/design-brief.md`.
6. **Catalog text:** publish titles and descriptions for every campus, as for UCSB today. Andrew accepted the risk under UCSD's terms (a takedown request is possible; if one comes, fall back to codes and links only).

## UCSD research (2026-11-27)

- **Data:** no API or feed. 85 static department pages (`catalog.ucsd.edu/courses/<DEPT>.html`), about 86 requests per run. Each course is a `p.course-name` + `p.course-descriptions` pair; prerequisites follow the text "Prerequisites:". Quarters offered are never stated.
- **Parser differences from UCSB:** "or" binds tighter than "and" by default; bare numbers carry the subject forward ("ECON 1 or 100B"); ranges ("CHEM 6A-B-C"); enrollment comments run on after the prerequisites; new phrasings (corequisites, "none.", "two courses out of", placement exams, "with a grade of C– or better").
- **Majors:** prose and lists, several majors per page, tag-based electives. Harder than UCSB.
- **Blocker for Andrew:** ucsd.edu's terms forbid copying or republishing site material without explicit permission (one personal copy excepted). ucsd.edu's robots.txt disallows `/catalog/` on its main host; catalog.ucsd.edu has no robots.txt. Before UCSD ships, decide: ask UCSD for permission, or publish only prerequisite structure (codes and links, no titles or descriptions). The same check applies to UCLA.

## Phase 1 work plan

Decisions I made (simplest option that fits the plan):

- **Addresses:** `#ucsb/economics-ba/ECON+10A` (map) and `#ucsb/plan/economics-ba/<packed plan>` (plan). An address with no campus in front is an old UCSB link: it opens as UCSB and the address is rewritten in place (no extra Back step).
- **Campus screen:** shows for `#campus`, and for an empty address when no campus is remembered. With a remembered campus, an empty address opens that campus's home page.
- **Changing campus** reloads the page, so no data from one campus can leak into another.
- **Data:** `site/data/ucsb/` (was `site/data/`). The campus list is a constant in `site/campus.js` (no extra request).
- **Storage:** keys `prereq.ucsb.taken`, `prereq.ucsb.credit`, `prereq.ucsb.plan`, and `prereq.campus`. On first load, values under the old `ucsb-prereq-map.*` keys are copied over (and left in place, so going back to an old version loses nothing).
- **Single-file copy:** UCSB only. No campus screen and no "change" link.
- **Pipeline:** only the output folder changes now (`site/data/ucsb/`). Splitting the code into `common/` and `campuses/ucsb/` waits for Phase 2, when a second campus shows which parts are really shared.
- **Name:** "Prereq" is a placeholder in one place. This branch must not reach `main` until Andrew picks the name.

Steps, each ending with all checks passing (`test_graph.py`, `test_site.py`, single file):
1. Campus-aware data paths, addresses, storage and old-link handling.
2. The campus screen (direction C).
3. Restyle the whole site to direction C (`docs/design-brief.md`).
4. Browser checks for the new flow: pick, switch, old links, per-campus storage, phone width.
5. Review rounds: correctness, dead code, security, design checklist, then an independent review.

## Phase 2 work plan: UC San Diego, courses first

UCSD has no majors at first (Andrew's call: courses first). So its "programs" are **departments**: one map per department, with every course in it in prerequisite order, plus the courses from other departments they need. The planner works the same way (add courses by hand); "Auto-fill" is off for departments, since a department isn't a list of requirements.

Steps, each checked before the next:
1. **Fetch** (`pipeline/campuses/ucsd/fetch.py`): the course index and every department page, saved to `data/ucsd/raw/`. One request a second, a plain user agent, and a page already saved isn't fetched again.
2. **Extract** (`pipeline/campuses/ucsd/extract.py`): each course's code, title, units, level, description and prerequisite text, into `data/ucsd/raw_courses.json`. Cross-listed courses appear on several pages: kept once, under each code. Enrollment comments after the prerequisites ("restricted to…", "students may not receive credit…") are split off as notes.
3. **Label first:** 300 courses chosen at random (fixed seed, spread over departments), with the correct prerequisite tree typed by hand into `tests/ucsd_labels.json`, *before* tuning the parser, so the score is honest.
4. **Parse** with the shared parser (`pipeline/parser.py`), given UCSD's subject codes and a few UCSD rules (en-dash grades "C–", "MATH 20 C", ranges "CHEM 6A-B-C", "Corequisite(s):", "none."). Score on the labels; ship only at 95% or better. Courses the parser can't read with confidence keep the catalog's own words on screen, as at UCSB.
5. **Build** `site/data/ucsd/`: one graph per department, the course index, and an empty credit table (UCSD's AP chart comes later).
6. **Site:** "departments" wording where UCSB says "majors and minors"; mark UCSD "Ready" in `campus.js`.
7. **Checks:** data checks per campus (`test_graph.py` loops over campuses), browser checks for a UCSD department map and plan, then the review rounds.

The pipeline split into `pipeline/common/` and `pipeline/campuses/<id>/` happens in step 4, once it's clear which parts both campuses use.

### UCSD parser scores (2026-11-27)

| Group | Courses | Exactly right | Note |
|---|---|---|---|
| final (first honest score) | 100 | 84 | parser frozen in c35e32e; misses then used |
| final2 (second honest score) | 100 | 85 (82% random, 91% major) | parser frozen in 6e241c7; labels kept exactly as written |
| final3 (third honest score) | 100 | 91 (91% random, 91% major) | double-labeled (labelers agreed on all 100); parser frozen in fb24dd6 |
| final4 (fourth honest score) | 100 | 90 (88% random, 94% major) | double-labeled (agreed on all 100); parser frozen in c954c01 |
| final5 (fifth honest score) | 100 | 94 (94% random, 94% major) | double-labeled (agreed on all 100); parser frozen in 9c12166 |
| final6 (sixth honest score) | 100 | **97** (96% random, 100% major); 93/96 without 4 courses seen in sweeps | double-labeled (agreed on all 100); parser frozen in dcd6420 |
| UCSB, for comparison | 150 | 89% random, 96% major | its own "final" group |

The 95% bar is met: the latest honest score is 97% (96.9% without the four courses seen earlier). Marking UCSD "Ready" is Andrew's call. Most remaining misses are long-tail phrasings ("PHYS 2A/2AR-B-C-D", "POLI 5(D)", "previous course") and two readings where labelers differ (whether "or consent of instructor" covers only its own sentence).

## UCSD completion plan: offerings, AP credit, majors (2026-11-27)

"Ready" means changing UCSD's status in `site/campus.js` from "next" to "ready", so it can be picked on the campus screen without `?preview`. Andrew's rule: it's ready when a review pass finds nothing left to really improve. **Marked ready on 2026-11-28** after that pass (Auto-fill completes 169 of 180 majors; the 10 left each require a course the 2026–27 catalog doesn't list; every map opens without errors). Nothing is public until `all-uc` is merged to `main`.

### 1. When each course is offered
- **Source:** UCSD's Schedule of Classes (act.ucsd.edu, robots.txt allows it). The catalog states quarters for only 76 courses.
- **Method:** `pipeline/campuses/ucsd/fetch_offerings.py` searches one subject at a time for each of the last two academic years' quarters (FA24–SP26) plus summer 2025, with a 1-second pause, a plain user agent, and saved pages so it can resume. `extract_offerings.py` records each course's quarters; a course is "offered" in a quarter it ran in either year.
- **Checks:** counts per term look plausible; spot-check 10 well-known courses (CSE 8A, MATH 20A …) by hand; the planner's "assumed" marker disappears for courses with data.

### 2. AP credit chart
- **Source:** the catalog's PDF, `_files/advanced-placement-credit-chart-2026.pdf`. Only the second column ("UC San Diego course exemptions, for use on major") matters for prerequisites; college GE columns are left out.
- **Method:** pdftotext gives the column text; it's typed into `data/ucsd/ap_credit.json` in UCSB's format (exam, scores, units, equivalent courses), as UCSB's was. `build_credit.py --campus ucsd` checks every code against the catalog and writes `site/data/ucsd/credit.json`.
- **Checks:** every equivalent is a real course; a second pass compares each exam row with the PDF text; browser check that the Credit box shows UCSD's chart.

### 3. Majors
- **Source:** the catalog's undergraduate program pages (`curric/<DEPT>-ug.html`), about 70 pages, several majors each, written as prose and lists.
- **Method:** per major, translate the requirements into UCSB's requirement format (all / choose N / units / course / text), and keep the catalog's prose as notes. Each major is translated twice, independently, from the page text; differences are settled from the text. Every code must exist in the catalog; anything that can't be expressed stays as a text item, never dropped.
- **Checks:** program file validation (codes, counts possible); data checks on the built graphs; a sample of majors compared by hand against the catalog page; browser checks for a UCSD major map and plan (with Auto-fill).
- **Site:** UCSD lists majors (and keeps department maps for browsing courses).

Order: offerings fetch runs in the background (slow but simple) while the AP chart is typed, then majors.

**Done (2026-11-27):** AP chart (40 exams); offerings from the Schedule of Classes (3,128 of 4,655 courses have quarters); 180 majors, each translated twice and the 90 that differed reconciled from the page text (see data/ucsd/majors/README.md, which lists the questions a person should check). The map now treats "placement exam, or MATH 4C" as a course you can start with, so calculus is in the first step. What's left before "Ready": Andrew's call.

## UCLA plan (2026-11-28)

Sources (surveyed and fetched 2026-11-28; robots.txt allows the catalog):
- **Catalog:** CourseLoop, with an open JSON endpoint on the catalog's own site (`/api/content/academic-item-content?siteId=ucla-prod-pres&path=/course/2026/COMSCI31&siteYear=current`). The sitemap lists every course and major page. `pipeline/campuses/ucla/fetch.py` saves each record (gitignored raw folder).
- **Prerequisites:** prose inside each course description ("Enforced requisite: course 31", "Requisites: Mathematics 31B, 32A"): "course 31" means the same subject, other subjects are spelled out ("Mathematics"), mapped to codes from the Schedule of Classes' subject list.
- **Majors:** 145 undergraduate majors, each a tree of rule groups with a verb line ("Select one course from", "Complete 12 courses") and a course list. 2,587 groups; 320 are prose only ("seven courses from Computer Science 100 through CM187 except …").
- **When offered:** Schedule of Classes (`sa.ucla.edu/ro/Public/SOC/Results?t=25F&sBy=subject&subj=COM+SCI`), past terms answer too; HTML only.
- **AP credit:** one HTML table set per school (The College, Engineering, Arts and Architecture, Nursing, Theater Film and Television); they differ.

Steps:
1. Fetch courses and majors. *(running)*
2. Extract undergraduate courses (`course_level` lower/upper division); requisite text out of the description.
3. Prerequisite parser rules for UCLA's wording; measure on a labeled sample (same method as UCSD: tuning set, then held-out sets double-labeled; bar 95%).
4. Majors: convert the rule groups directly; translate the 320 prose groups (two passes, compared, reconciled, as for UCSD); audit a random sample.
5. When offered: Schedule of Classes for the last two years.
6. AP chart: The College's table as the default; where Engineering's differs, its majors use Engineering's.
7. Site: campus details, transcript (UCLA's MyUCLA "Academic History" if a sample exists), checks; Auto-fill sweep; review pass until nothing is left to improve; then ready.

## Next campuses: survey (2026-11-28)

Fetched from here unless marked otherwise.
- **UC Irvine:** official catalogue (CourseLeaf) reset connections from here. The student-run Anteater API (anteaterapi.com) serves prerequisite text and trees, structured major trees (some dated 2023-24), terms offered back to 2006, and an AP table. Risk: third-party; cross-check against the official catalogue.
- **UC Berkeley:** Coursedog, like UCSB, with structured requisites and major rules; listing every course needs the same headers UCSB's fetcher sends (untested); schedule (classes.berkeley.edu) blocked from here and disallows /search/ in robots.txt; AP fragmented; semesters.
- **UC Santa Cruz:** SmartCatalog (HTML, with a JSON page tree of the whole catalog); majors as "All of the following / one of the following" tables; class search back to 2004 (HTML form); AP tables on degreeprogress.ucsc.edu.
- **UC Riverside:** catalog and majors only as a 653-page PDF; Banner 9 JSON schedule with structured prerequisites.
- **UC Davis:** nothing reachable from here (connection resets, 403).
- **UC Merced:** Acalog behind a WAF challenge; Banner 9 schedule.

UCLA ready (2026-11-30, on branch `ucla`): requisites 289/300 labeled courses right (96.3%); majors: every major audited once on files it hadn't been tuned to (about 90%), fixes made, then three random re-audits of 12 majors: 95.0%, 91.5%, and 97.1% on 12 majors outside the two before (2.4% misleading). Lists now carry limits ("only one of PSYCH 127A-C", "at least one astronomy course"). Auto-fill completes 135 of 145 majors.

Order after UCLA: Irvine (if the Anteater data checks out against the official catalogue), then Berkeley, then Santa Cruz.

Irvine check (2026-11-28): the official catalogue (catalogue.uci.edu) still refuses automated requests (503), but the Registrar's prerequisite pages (www.reg.uci.edu/cob/prrqcgi, `?dept=CBE&action=view_all`) answer, with each course's enforced prerequisites as structured AND/OR text with minimum grades. A sample of 8 Anteater courses: the 5 listed by the Registrar match exactly; 3 aren't listed there (no enforced prerequisite, or an older department code). Anteater's major records are for 2026-27. But Anteater's major requirement trees are old: of 12 sampled, 9 are from the 2022-23 catalogue, 1 from 2023-24 and 2 from 2025-26 (its list of majors says 2026-27, its records don't). So for Irvine only step 1 (courses and prerequisites, from the Registrar and Anteater) can be built from here; majors wait until the official catalogue can be read (from a home connection, or if its block lifts). Berkeley moves ahead of Irvine for the full framework.

## UC Berkeley (2026-12-03)

Sources: the Coursedog catalog (the same system as UCSB), saved in `data/ucb/raw/`. Course requisites come as structured rules (course ids) or as words; major and minor rules come as structured lists, with some rules only in words.

- **Prerequisites:** `pipeline/campuses/ucb/build_prereqs.py` reads the rules, then the words. Scored on `tests/ucb_labels.json` (labeled sets of 100: 67 random, 33 from course-heavy subjects). The last fresh set, labeled after the parser was frozen, scored 94/100 exactly right (final4). Courses renumbered since the requisite was written (MATH 1A is now MATH 51) accept the new number too (`data/ucb/renumbered_courses.json`). Cross-listed twins with different numbers (CIVENG C30 = MECENG C85) are linked through the catalog's equivalent-course groups, and a requisite naming one accepts the other.
- **Majors and minors:** 123 majors and 123 minors, converted by `pipeline/campuses/ucb/build_majors.py`. Prose rules were translated by hand-checked passes (`data/ucb/TRANSLATE.md`). Every program was audited against its catalog record; misleading problems are fixed in `data/ucb/section_choices.json` (alternatives merged into "choose one", counts and units corrected, ranges the catalog gives only in words, duplicates removed). The fixed programs were audited a second and a third time.
- **Known limits:** rules the catalog gives only in words with no course list stay as text (they are shown, not counted); a few rules can't be expressed by the planner (for example "one elective from the area you didn't choose"), and carry a note instead. Each is listed in the audit notes.
- **Planner:** semesters (Fall, Spring, Summer). Auto-fill sweep: every major fills completely.

## UC Davis (2026-12-04)

Sources: the CourseLeaf General Catalog (catalog.ucdavis.edu), saved in `data/ucd/raw/`. Course requisites come only as words; program requirements come as tables of rows (sections, groups, courses, "or" rows, "Choose ..." rows, and rows of words). Davis publishes no schedule data, so the planner doesn't know which quarters a course is offered.

- **Prerequisites:** `pipeline/campuses/ucd/build_prereqs.py` reads the words (";" is "and", "; or X" is an alternative to all before it, a comma binds more loosely than "or", advice such as "recommended" is left out). Scored on `tests/ucd_labels.json` (three labeled sets of 100: 67 random, 33 from course-heavy subjects). The final set, scored once after the parser was frozen, came out 92/100 exactly right and 95/100 with the right course logic; that is the number to quote.
- **Majors and minors:** 117 majors and 119 minors, converted by `pipeline/campuses/ucd/build_majors.py`. The converter reads "Choose ..." rows, choices written in a group's heading ("Numerical Methods Requirement; choose one"), and choices over indented groups ("one course from five of the following group options"). Rows of words were translated by hand-checked passes (`data/ucd/TRANSLATE.md`). Retired course codes map to the course that replaced them when the catalog says which (GEL -> EPS).
- **Audits:** every program was audited against its catalog page. First audit: 2547 of 2986 requirements right (85%), 417 misleading problems, all fixed in `data/ucd/section_choices.json` (a section or labeled group replaced by a node written from the page, or a section removed; each with the page's words as the reason). Second audit of all programs: 3079 of 3157 right (97.5%), 40 misleading, all fixed. Third check of the 38 changed programs: 13 misleading, fixed. Fourth check of the 9 changed again: none misleading.
- **Known limits:** some catalog pages still require courses the catalog has retired with no replacement (GEL 060, ENH 105, CRD 002, MAT 016A-C, WMS 137); the planner shows them as not in the current catalog, and Auto-fill can't place them. Rules with no course list ("approved electives", "with advisor approval") stay as text. A few rules can't be expressed ("at least one course in three different concentrations") and carry a note.
- **Planner:** quarters. Auto-fill sweep: 111 of 117 majors fill completely; the other 6 are short only by a retired required course. Auto-fill now plans a variable-unit course for the units a list still needs, and keeps a course that counts toward a list's unit minimum (all campuses; their sweeps are unchanged).

## UC Santa Cruz (2026-12-04)

Sources: the SmartCatalog General Catalog (catalog.ucsc.edu), saved in `data/ucsc/raw/` (87 subject pages, 118 program pages). Course pages give requisites as words and the quarters a course is usually offered (509 of 4306 courses). Program pages are headings, tables of course rows, "Either these courses / or these courses" option rows, and paragraphs.

- **Merced first:** Merced's catalog is behind an AWS web application firewall that answers automated requests with a browser challenge. It was not worked around; Santa Cruz came next.
- **Prerequisites:** `pipeline/campuses/ucsc/build_prereqs.py` (the Davis reader plus Santa Cruz rules, read sentence by sentence). Scored on `tests/ucsc_labels.json` (three labeled sets of 100). The final set, scored once with the reader frozen: 91/100 exactly right, 93/100 with the right course logic. `tests/test_ucsc.py` keeps real lines that went wrong, plus a score floor.
- **Majors and minors:** 98 majors and 43 minors (one file per concentration), converted by `pipeline/campuses/ucsc/build_majors.py`. It reads choice headings ("Plus one of the following", "One course in each of the following", counts in headings), option rows, "Either .../Or ..." headings as one choice, and paragraphs that set a choice over the rows below. The 1216 rows of words were translated by Sonnet passes following `data/ucsc/TRANSLATE.md`, checked by `check_translations.py`. Campus-wide Disciplinary Communication (DC) and comprehensive (senior exit) requirements share courses with the major (`may_share`), unless a hand fix says `not_shared` (Games B.A.: "This course may not satisfy another requirement").
- **Audits:** all 141 programs against their pages. First audit: 1305 of 1477 requirements right (88%), 170 misleading problems, fixed in `data/ucsc/section_choices.json` (88 programs). Second audit of all programs: 1554 of 1586 right (98.0%), 17 misleading, fixed. Third check of the 19 changed programs: 6 misleading, fixed. Fourth check of the 6 changed again: none misleading. `build_majors.py --unfixed` writes the files without hand fixes to `data/ucsc/raw/unfixed/`, and `check_fixes.py` checks fixes against them.
- **Small courses and labs (2026-12-24):** an outside audit found that a 2-credit lab counted as a whole elective: four labs finished the Computer Science B.S. electives. The converter reads a table or a range row by row, while the page says "courses of 5 credits or more" or "lecture/lab combinations count as one course". Now `data/ucsc/whole_courses.json` holds one entry per list with such a rule (69 programs), with the page's own sentences, and `whole_courses.py` leaves out the small courses and joins a lecture and its lab. Whether the lab is needed follows the page: always, only when the lecture requires it, or never. Before, 130 lists in 68 programs counted small courses alone. Lists without such a rule on the page (Art, Music, chemistry laboratories, comprehensive requirements) are unchanged. In Plant Sciences, Auto-fill now takes ENVS 162 for the physiology course instead of BIOE 135 with its lab: it prefers the option with fewer courses.
- **Known limits:** rules with no course list on the page ("approved electives", lists on another page, History's per-region counts) stay as text. Repeatable courses count once (CRSN 55 "twice", music ensembles, CT 1 three quarters). Some rules can't be expressed and carry notes: Politics B.A.'s "two from one subfield, one from each of two others", HAVC's regions not studied in lower division, PHIL 100D counting for two areas. Comprehensive and DC courses that the page says can't also be electives are counted now (2026-12-28): `not_shared` takes the sharing off that section in the Earth Sciences B.S. concentrations, Earth Sciences/Anthropology, Spanish Studies B.A. and Western Music (comprehensive), and in the Computer Science B.A. and B.S. and the Computer Engineering B.S. (DC: CSE 195 is the DC course or an elective, not both; in Computer Engineering only the DC group, since its capstone group may share CSE 123A-B, so the capstone half of the CSE 195 rule is in words). Biology B.A.'s physics choice is unclear on the page (PHYS 1A+1B together, or any one); the file takes any one. In the Computer Science electives MATH 148 counts without MATH 148L, which the page's table doesn't list (MATH 148 requires it, so a plan shows it as missing). CSE 156L is joined to CSE 156 only in the Computer Science programs, where the page asks for the lab whenever there is one.
- **Planner:** quarters; 19 units per quarter (5-unit courses plus labs). Changes for all campuses: lectures and labs that require each other as concurrent (PHYS 5B and 5M) are placed in the same quarter; a "one of" choice takes the option that the other chosen courses' requisites name, when it serves all they need and more (Chemistry's MATH 19 series over MATH 11), but never an honors option over a regular one. (Tried and reverted: making a retired course in a requisite's "one of" stop counting as met. It showed real gaps, but on other campuses most came from requisite misreadings that the leniency hides, such as UCSD's "CHEM 43A, 143A, 43AM or 143AM" read as "and"; that is work for those campuses.)

## UC Riverside (2026-12-04)

Sources: the 2026-27 General Catalog, a 654-page PDF (`data/ucr/raw/catalog.pdf`), and the Banner schedule for Fall 2024 to Fall 2026 (`data/ucr/raw/schedule/`), which gives the quarters each course ran in. Irvine was skipped first (its official catalogue refuses automated requests from the cloud), and Merced stays blocked by its firewall.

- **Text out of the PDF:** `pipeline/campuses/ucr/pdf_text.py` cuts each page into columns. From page 111 on, the three-column pages are cut at the standard gutters (x = 206 and 392) when few words cross them; other pages use the gutters found from the words. This fixed pages where columns ran together (Black Study, page 173). `extract.py` reads 3828 undergraduate courses; each course links to its page of the PDF (`#page=N`).
- **New edition and nine more programs (2026-12-24):** the registrar replaced the PDF on 2026-12-22 under a new name, so the catalog link of every program and course was dead. The new edition was read again: the 3,815 courses and all department texts are word for word the same, most page numbers after 239 are one higher, and 13 Classics courses (CLA 100 to 190) are new. Nine programs had been missed because their sections have no "Subject abbreviation" line: Classical Studies B.A. and Minor, Languages B.A., and the minors in Arabic, Korean, Chicano Bilingual-Bicultural Studies, Marxist Studies, Medical and Health Humanities Studies, and Western American Studies (`majors_translated/b14.json`).
- **Prerequisites:** `build_prereqs.py`, scored on `tests/ucr_labels.json` (three labeled sets of 100). The final set, scored once with the reader frozen: 89/100 exactly right (misreadings found later were fixed: lecture-and-lab pairs after a run of labs, two-quarter sequences "SPN 101A, SPN 101B or SPN 109A, SPN 109B", "One of the following: ..., or consent"). `tests/test_ucr.py` keeps real lines that went wrong, plus a score floor.
- **Majors and minors:** the catalog writes them as numbered prose, so every program was translated by Sonnet passes from the department text (`program_text.py` writes `data/ucr/program_text/<department>.txt`) following `data/ucr/TRANSLATE.md`, checked by `check_translations.py`. Re-translations (`rN.json`) replace the first translations (`bN.json`) of departments whose text was cut out again. 164 majors and 77 minors (one file per concentration or option). `build_majors.py`:
  - writes codes as the catalog lists them: a topics segment is its topics course ("ENGR 001I" is ENGR 001), an extra zero is dropped ("MATH 009HA" is MATH 09HA), a bare internship number is the only lettered course of it ("TFDP 198" is TFDP 198I), a cross-listing is its listed twin;
  - writes a unit cap as the planner reads it (`{"most": 4, "units": true}`);
  - joins cross-listed twins in a choice list into one "one of" (ENSC 103 / ENTX 103), and flattens a "one of" inside a "one of";
  - applies the hand fixes in `data/ucr/section_choices.json`: the Davis `replace`/`remove` format, Berkeley `edits`, and `shared` (sections whose courses may also count elsewhere: Mathematics's Natural Sciences sequence and Applied Mathematics core).
- **Audits:** Sonnet audits of each file against the department text (the authority). First audit of all programs: 1970 of 1996 requirements right (98.7%), 17 misleading problems. Second audit of all 232 programs (after the re-translations): 1861 of 1899 right (98.0%), 31 misleading, all fixed. Third check of the 66 changed programs: 612 of 619 right, 5 misleading, fixed. Fourth check of the 10 changed again: 87 of 90 right, 1 misleading (the twin rule had joined HIST 130A/B with RLST 135A/B; the rule now joins only a group of twins), fixed. Fifth check of the 3 changed: 22 of 22 right, none misleading.
- **Known limits:** required courses that the catalog's course list no longer has, with no clear successor (SOC 003 in all Sociology majors, TFDP 020 in all Theatre tracks, CS 009P, MATH 008B, BUS 124A/B, CPLT 141, and others); Auto-fill can't place them. Summer-only courses (GEO 102B Summer Field Geology, GSST 001 as the schedule shows it) are placed only when summers are planned. Rules with no course list stay text. Some rules are notes only (Black Study "streams"; the subdisciplines of the anthropology concentrations, which are counted as upper-division ANTH units). Judgement fixes: Biomedical Sciences's "CHEM 112A-C or equivalent" also takes the current CHEM 008A-C with labs, and "STAT 100A or equivalent" takes STAT 010 (same title); Art History ART 183 is AHS 183. The Chicano Bilingual-Bicultural Studies minor requires ETST 142, which has no entry in the course list, so the planner marks it as not in the catalog.
- **Planner:** quarters, 16 units. Changes for all campuses: the plan panel links a course to its own catalog page (`courseInfo().url`); an "at least" limit doesn't plan a course whose "one of" item a twin already meets; a list whose items include a pair of "one of"s ("both BCH 110A/110HA and BCH 110B/110HB") is filled like any list. Sweep: 143 of 162 majors complete; the 19 short are short only by retired required courses (17) or Summer-only courses (Geology, Sustainability Studies). 41 flagged, mostly a requisite outside the major (MATH 005A before MATH 007A, a calculus course before BIOL 005C). The other six campuses' sweeps are unchanged by these planner changes.

## UC Irvine (2026-12-04)

Sources: the 2026-27 General Catalogue (catalogue.uci.edu, CourseLeaf). It refuses automated requests from the cloud, so Andrew fetched the pages on his own computer with `pipeline/campuses/uci/fetch.py` (branch `local-fetch`; it reads robots.txt first), and the raw pages were unpacked into `data/uci/raw/` (gitignored). The catalogue lists no terms: the quarters each course ran in, Fall 2024 on, come from the Registrar's Schedule of Classes through the student-run Anteater API (`fetch_terms.py`, `data/uci/raw/terms/`). 2,882 of 3,379 courses have quarters.

- **Courses:** `extract.py` reads 3,379 undergraduate courses from the subject pages. Codes keep the catalogue's spelling ("I&C SCI 46", "CHC/LAT 115C", "CHEM M2A"), not zero-padded. "Concurrent: X" (a course that meets with a graduate twin) is not a corequisite.
- **Prerequisites:** `build_prereqs.py` reads the Registrar's bracketed wording with grades, AP scores, "(may be taken concurrently)", "Placement ... is also accepted", and corequisites. Scored on `tests/uci_labels.json`: the final set, scored once with the reader frozen, 95/100 exactly right (the honest number). Misreadings found later were fixed. One of them: a corequisite that repeats an option of a prerequisite's "one of" is that option taken in the same quarter, not a second course. CHEM 51A's "Corequisite: CHEM 1LD" had put the whole CHEM 1 series into plans on the CHEM M2 series. And a "one of" named as both prerequisite and corequisite (CHEM M2LB) is one "one of" that may be concurrent. `tests/test_uci.py` keeps real lines that went wrong, plus a score floor.
- **Majors and minors:** the program pages have course tables, but their counts and rules are prose comment rows. So every page became an outline (`program_text.py`, `data/uci/program_text/`) and was translated by Sonnet passes following `data/uci/TRANSLATE.md`, checked by `check_translations.py`. 148 majors and 82 minors, one file per specialization, emphasis or concentration. `build_majors.py` reuses the Davis, Santa Cruz and Riverside helpers, and also:
  - splits a two-subject row code that the catalogue lacks ("HUMAN/EDUC 52") into a choice of the two courses;
  - reads lettered ranges ("BIO SCI D103-D190", `"prefix": "D"`) as the D courses only, and splices them into the list they are in;
  - links each program to its page.
- **Hand fixes:** `data/uci/section_choices.json` (64 programs): Davis `replace`/`remove`, Berkeley `edits`, Riverside `shared`. Written against `data/uci/raw/unfixed/` (`build_majors.py --unfixed`), checked by `check_fixes.py`.
- **Audits** (Sonnet agents, each file against its page outline, the page the authority):

  | Round | Programs | Requirements correct | Misleading problems |
  |---|---|---|---|
  | First | all 230 | 2396/2444 (98.0%) | 36 |
  | Second | all 230 | 2630/2652 (99.2%) | 19 |
  | Third | 22 changed | 211/212 | 1 (Accounting minor group C) |
  | Fourth | 1 changed | checked by hand against the page | 0 |

- **Known limits:** a repeatable topics course is counted once (Greek, Latin and German programs that require a topics course several times can't show complete). Some rules are kept in notes (the Global Cultures emphasis split, the Environmental Engineering group split, Religious Studies categories). The pages name a few courses the catalogue doesn't list: GREEK 120, AFAM 163, ART HIS 140/156, PHYSICS 20. Computer Engineering B.S. needs a fifth Fall without AP Calculus or a summer: MATH 2A, then EECS 12, 20, 22, 22L, 40, 114 and 118, with EECS 20, 40 and 118 in Fall only.
- **Planner:** quarters, 16 units, the catalogue's search page for course links. Changes for all campuses:
  - a list item that is a choice of series ("PHYSICS 3A-3C or 7C-7E") is filled like any list;
  - H-numbered honors courses (I&C SCI H32) count as honors;
  - courses are placed longest chain first (the courses that wait on them, over the whole map), leaving out mutual corequisite pairs;
  - an "at least" limit plans first the courses that fit earliest;
  - a course pushed past the regular years moves back when a course in an earlier quarter of its season can move later, pulling its prerequisites back first, up to four deep (Riverside's CS 168, Irvine's CHEM 145A);
  - an option of a "one of" that the student planned or did counts over a retired option beside it;
  - a required course brings its outright prerequisites even when they were options of a list that Auto-fill chose another course for (Irvine's DANCE 163 before DANCE 164).
  Sweep (`sweep_s20_*`): all 148 Irvine majors complete; 1 late (Computer Engineering, above); 1 flagged (Dance B.F.A. Performance: DANCE 156A wants DANCE 155C, in a technique choice the page leaves unclear). Against the sweeps before these changes (`sweep_s17_*`), no campus has a new short, flagged or late major. Late plans went down at UCLA (2 to 1), Berkeley (3 to 1), Davis (1 to 0) and Riverside (11 to 9). Flagged went down at UCSD (9 to 8) and UCLA (6 to 4).

## UC Merced (2026-12-05)

Sources: the 2026-27 General Catalog (catalog.ucmerced.edu, Acalog). It is behind an AWS web application firewall that answers automated requests with a browser challenge; it was not worked around. Andrew saved the catalog on his own computer, and the file was put in `data/ucm/raw/catalog_clean.json` (gitignored): every course page's text and every program page as Markdown. The semesters each course ran in come from the Banner class schedule, Spring 2024 to Fall 2027 (`fetch_terms.py`, `data/ucm/raw/schedule/`, 8 terms). 968 of 1,800 undergraduate courses have semesters.

- **Courses:** `extract.py` reads 1,800 undergraduate courses (581 graduate courses left out). Codes are the catalog's, zero-padded ("CSE 030", "MATH 023H", "CHEM 008HL"). Each course page ends in a "Requisites and Restrictions" block, one labeled line per kind (prerequisites; prerequisites with concurrent option; corequisites; class levels; majors; instructor permission). The lines that limit who may enroll are joined into `prereq_text`, each with its label; the "cannot be taken for credit after" and "similar content" lines go to `overlaps` and comments. Cross listings are joined both ways.
- **Prerequisites:** `build_prereqs.py` reads the block per labeled line: every course in a "concurrent option" or corequisite line may be taken in the same semester; class levels are `@standing`; majors are `@restriction`; "Instructor Permission Required: Yes" is `@consent`. Sentences after a line are read on their own (advice dropped; "have not completed ... with permission" is another way in). It mends the catalog's typing slips (CE020, "071or", "or or", a missing bracket). Scored on `tests/ucm_labels.json` (300 courses, two labelers each, disagreements settled): tuning 93/100 at first, then 100; heldout 100/100 at first run; the final set, scored once with the reader frozen, 100/100 exactly right (the honest number). `tests/test_ucm.py` keeps real lines that went wrong, plus a score floor.
- **Majors and minors:** the program pages are prose with course rows, so every page became an outline (`program_text.py`, `data/ucm/program_text/`) and was translated by Sonnet passes following `data/ucm/TRANSLATE.md`, checked by `check_translations.py`. 146 majors and 35 minors, one file per emphasis. `build_majors.py` is Irvine's, with Merced's paths.
- **Hand fixes:** `data/ucm/section_choices.json` (21 programs): Davis `replace`/`remove`, Berkeley `edits`, Riverside `shared`. Written against `data/ucm/raw/unfixed/`, checked by `check_fixes.py`. The UC Berkeley courses in the Natural Sciences Education minor with credential (HIST 138T/180T/187T, UGIS 188/189) are named in notes; the Merced option (NSED 180, NSED 150) is the one planned.
- **Audits** (Sonnet agents, each file against its page outline, the page the authority):

  | Round | Programs | Requirements correct | Misleading problems |
  |---|---|---|---|
  | First | all 181 | 2369/2389 (99.2%) | 17 |
  | Second | all 181 | 2534/2541 (99.7%) | 4 |
  | Third | 5 changed | 40/40 | 0 |

- **Known limits:** the pages name courses the catalog doesn't list: AE 001/136/190, BCME 125/150/155, MIST 182, COMM 060/125/152/171/172, CSE 186/187, COGS 125, POLI 108, HIS 123 (for HIST 123), ENVE 152/155/160/164, ECON 156, PH 108, MGMT 170, SPAN 110/174, GASP 114A. Auto-fill can't place them, so Aerospace Engineering, Biochemical and Biomolecular Engineering and the four Management of Innovation, Sustainability and Technology emphases are short. Some rules stay in notes or text (Psychology "Advanced Psychology", Neuroscience Pre-Med's choice of emphasis, STE "three courses from one STEM program"). Physics' "five math courses" lists four. Courses with no semester in 2024-27 (new Chemical Engineering courses such as CHE 150) are placed in any semester.
- **Planner:** semesters, 18 units (Merced's first-semester maximum, from its advising pages; its engineering majors need 17-18-unit semesters to finish in four years), the catalog's course pages for links. Changes for all campuses, in Auto-fill's missing-prerequisite step:
  - a "one of" option counts as met when it can be met (`plannable()`): a cross-listed twin inside an option is a "one of" too. ENGR 193's "EE 102, EE 105 and EE 122" option had looked unmet because EE 122 is cross-listed with ME 141;
  - Auto-fill keeps a "one of"'s first option, unless that option brings a course with no term in the recent schedule (a new course). Then it takes the option, of those that don't, that adds the fewest courses with their prerequisites (`addsUnscheduled()`, `addedCost()`). Merced's ENGR 194 lists CHE 150 first; it had brought the whole Chemical Engineering chain to Electrical Engineering plans. A wider rule (always the cheapest option) was tried and dropped: it made Riverside plans late (WRIT 009, an invitation-only course) and left new flags where a skipped option looked free.
  Sweep (`sweep_s25_*`): Merced 140 of 146 majors complete (6 short only by codes the catalog lacks), 5 flagged, 1 late (Chemistry B.S. Biological Chemistry: BIO 102 after the CHEM 100-111 chain). Against `sweep_s20_*`, no campus has a new short, flagged or late major.

## Transcript readers for the other six campuses (2026-12-05)

UCSB (GOLD), UC San Diego (TritonLink) and UCLA (MyUCLA) had readers. The six other campuses now have one each (`site/transcript.js`, `STOP_LINES` and `readLayoutCourse`; `CAMPUS_DETAILS.<c>.transcript` in `campus.js`). Everything still happens in the browser, and every row is shown for checking before it's used.

| Campus | Document the student opens | Layout `format` | Where the layout comes from | Confidence |
|---|---|---|---|---|
| Berkeley | CalCentral > My Academics > Academic Summary (Berkeley issues no unofficial transcript) | `berkeley` | Berkeley's own sample PDF (fake student) | high |
| Davis | MyUCDavis unofficial transcript | `davis` | a real official transcript (two columns, fixed width); the online copy is said to match | medium-low |
| Irvine | StudentAccess > Unofficial Transcript (an HTML page; save it, or print to PDF) | `irvine` | the open-source PeterPortal importer's code, no real capture | low-medium |
| Riverside | R'Web > Student Academic Summary > Unofficial Transcript | `banner` | no sample found; UCR runs Ellucian Banner, so Merced's Banner layout with quarters | low |
| Santa Cruz | MyUCSC > Transcript: View Unofficial (PDF or HTML) | `peoplesoft` | a student planner's parser (PeopleSoft SSR_TSPRT_H), no real capture | medium (HTML), low (PDF) |
| Merced | UC Merced Connect > MyStudentRecord > Academic Transcript | `banner` | a real 2020 Banner 8 transcript (graduate); undergraduate and transfer rows unverified | high (2020 layout) |

- **Shared rules:** term headings with the year first ("2024 Fall Quarter") or with "Semester"; numbers that start with letters ("DATA C8") in these layouts; codes matched to the catalog's spelling ("MATH 9B" is "MATH 009B" at Riverside, `catalogCode()`); subjects from `course-index.json` (no AP chart at these campuses); a saved web page (.html) is read as text with its table rows as lines (`htmlText()`, DOMParser, nothing in it runs); a PDF page is read in two columns when its lines have text on both sides of the middle and almost none across it (`twoColumns()`, Davis).
- **Grades:** "—" (Berkeley) and a missing grade mean In Progress; "P*" (Davis, chosen Pass/No Pass) is P; W is listed and left unticked; a later attempt replaces an earlier one ("repeated: W replaced by In Progress"). Banner's "Transfer Credit Accepted" rows become credit for the campus course they name.
- **Not itemised, so not read:** AP and transfer totals at Berkeley, Davis, Irvine and Santa Cruz (they list only units). Students add those in Credit.
- **Tests:** made-up transcripts in each layout (`tests/transcript_samples.py`), a Merced transcript applied to a semester plan, a two-column Davis PDF and an Irvine page saved as HTML (`check_transcript_readers` in `tests/test_site.py`).
- **To make them sure:** one redacted real transcript per campus, above all Riverside, Irvine and Santa Cruz (and today's Merced Banner 9 page).

## Campus themes (2026-12-05)

Andrew asked for each campus in its own colors, from what the campus itself endorses. He chose: the theme applies when a campus is opened; the campus list stays plain (color chips there were "redundant"); campus fonts for headings only; and "other things to capitalize on; mascots, etc." Code: `CAMPUS_THEMES` and `applyCampusTheme()` in `site/campus.js`, the `:root[data-campus]` rules in `site/style.css`. Preview without it: `?theme=off`.

**Changed 2026-12-23 (DECIDED: Andrew published it, "Put it online"):** the campus heading fonts are gone and every campus uses Libre Franklin. Seven type styles on one site were one of the causes of the machine-made look he asked to fix, and three of the six were stand-ins. The "Heading font" column below is kept as the record.

| Campus | Blue (masthead) | Gold (rule, highlight, team name) | Heading font | Team, cheer | Source |
|---|---|---|---|---|---|
| Berkeley | Berkeley Blue #002676 | California Gold #FDB515 | Inter | Golden Bears, "Go Bears!" | brand.berkeley.edu |
| Davis | Aggie Blue #022851 | Aggie Gold #FFBF00 | none (Proxima Nova isn't free) | Aggies, "Go Ags!" | communicationsguide.ucdavis.edu (quoted; the page refused fetches) |
| Irvine | UCI Blue #255799 | UCI Gold #FECC07 | Montserrat | Anteaters, "Zot! Zot! Zot!" | brand.uci.edu |
| UCLA | UCLA Blue #2774AE | UCLA Gold #FFD100 | none named | Bruins (in white: gold text on this blue is 3.4:1), "Go Bruins!" | designsystem.brand.ucla.edu |
| Merced | Boomer Blue #002856 | Bobcat Gold #DAA900 | none named | Golden Bobcats, "Go Bobcats!" | uc-merced.foleon.com brand guide |
| Riverside | UCR Blue #003DA5 | UCR Gold #FFB81C | Oswald (stand-in for Rift) | Highlanders, "Go Highlanders!" | brand.ucr.edu |
| San Diego | Navy #182B49 | Yellow #FFCD00 | Source Sans 3 (stand-in for Brix) | Tritons, "Go Tritons!" | brand.ucsd.edu |
| Santa Barbara | Navy #003660 | Gold #FEBC11 | Nunito Sans (stand-in for Avenir) | Gauchos, "Olé!" | brand.ucsb.edu |
| Santa Cruz | Primary Blue #003C6C | Primary Yellow #FDC700 | Roboto | Banana Slugs, "Go Slugs!" | communications.ucsc.edu |

- What takes the theme: the masthead (blue, white text, team name), the gold rule under the header, the "This quarter" highlight, headings, the tab icon and the phone browser bar. The map keeps its working red and blue; the rest of the page is unchanged.
- The cheer ends Auto-fill's message only when every requirement that isn't optional is planned (`everyRequirementPlanned()`).
- No logos, seals, wordmarks or mascot art: the site is unofficial.
- Tests: `check_themes` in `tests/test_site.py`.

## Changes from the review list (2026-12-05)

Andrew answered a list of 19 suggested changes. Done:

- **Accessibility (1-4):** hidden headings for the map and the plan; the course search is a proper combobox (`aria-controls`, `aria-expanded`, `aria-activedescendant`); the plan grid's corner cell has a hidden "Year" label; the masthead "change" link is white on blue. axe finds no problem on the map, the plan or the open search.
- **AP charts (8):** all nine campuses (`data/<c>/ap_credit.json`, from each campus's page on the UC Admissions AP chart; `pipeline/build_credit.py --campus <c>`). Rows that share a score are merged, because `apRow()` takes the first row with the score.
- **Footer (11):** "Built from the 2026-27 <catalog>, data of <date>" (`majors.json` now holds `catalog_year` and `built`).
- **Report a problem (12):** a link under each requirement section and the program summary opens a filled-in GitHub issue.
- **Print (13):** "Print or save as PDF" in the plan; the print view shows the grid, then the requirements on a new page.
- **Site tests in parts (16):** `python3 tests/test_site.py 8765 [part ...]`; parts majors, map, phone, campuses, readers, themes, ap, substitutes, about, single. The whole suite takes about 2 minutes, so CI keeps one job (a matrix would install Playwright once per part).
- **Scripts in files by section (15):** app.js is now app.js, map-marks.js, map-layout.js, map-lines.js, map-panel.js; planner.js is now planner.js, plan-requirements.js, plan-grid.js, plan-autofill.js, plan-share.js. Joined in order they are the old files (only `loadTaken()`/`saveTaken()` moved to app.js, because `taken` is read while app.js loads). Rule: code that runs while the page loads may only use names from its own file or earlier files.
- **Shared converter code (17):** `pipeline/convert/` (edits.py, rows.py, prose.py, shorthand.py). No campus converter loads another campus's converter now. `python3 pipeline/check_converters.py [--only <campus> ...]` runs every converter on a copy and lists the campuses whose files change (20 s); with `--only` it fails when another campus changes. It ignores line ends (the UCSB files were committed from Windows). Proof: all nine campuses rebuild byte for byte after the move; a test change in Davis's own file changed only Davis; a test change in rows.py reached Davis, Santa Cruz, Riverside, Irvine and Merced and `--only ucd` failed.
- **Publish retry and live check (18, 19):** the deploy step tries twice; then `tests/live_check.py` waits until every live script matches the commit and opens one major per campus.
- **Retired and missing courses (7; Andrew: "yeah, add the retired stuff please"):** Riverside's earlier catalogs (`pipeline/campuses/ucr/old_catalogs.py`, `data/ucr/old_courses.json`) tell which retired codes a past catalog listed; `build_graph.py` writes the retired fields, and the panel links such a course to the last catalog that listed it (`catalogLinkFor()`). A required course the current catalog doesn't list gets a "place held" chip: Auto-fill holds a term for it (`cannotTakeNow()`, `isSubstitute()`, `planSubstitutes()`), and "I took this course" counts it. Sweep: short majors 55 to 11 over all campuses; site test part `substitutes`.
- **About box per campus (Andrew, 2026-12-05):** the key names real courses of the campus (`CAMPUS_DETAILS.<c>.about`: a calculus pair, intro psychology from another department, an option, an intro programming or writing pair, not offered now; Andrew: "a good mix"), the text says quarters or semesters, Santa Cruz says credits, and Berkeley and Davis are named "Berkeley" and "UC Davis" (`abbr`). The catalog name and link were already per campus. Site test part `about`.

Not done, with the reason:

- **One course file per campus (5):** measured first. A median major file is 11-20 KB gzipped; one course file per campus is 220-750 KB gzipped. A user who opens one or two majors would download 20-50 times more. Only a user who opens 30 or more majors would gain. Dropped (Andrew, 2026-12-05: "ok drop 5").
- **Longer cache (6):** GitHub Pages always sends max-age=600. Longer caching needs header rules in Andrew's Caddy (his server, his decision).
- **Davis terms (10):** the Registrar's class search has every term but refuses cloud requests (Cloudflare 403). It needs a fetch from Andrew's computer, as for Irvine: `docs/HANDOFF-local-fetch-davis-terms.md`, branch `local-fetch-ucd`.
- **Rename the repository (14):** the GitHub Pages address changes with the name, so Caddy must change at the same time. Andrew will say when.

## Explore features, UI cleanup, transfer and GE (2026-12-05)

Andrew approved features 1-8 and later items 9 (GE) and 10 (transfer credit), plus the community college tab and five UI cleanups.

- **F1-F8 on main** (`a7f15fc`): close to a minor, next term, keep on schedule, units to graduate, two programs, compare a switch, the same major at other UCs, offline app. Details: `All-UCPlanner.md` 8k. Python suites 3x and site suite 3x (1787/1787) passed before the merge.
- **ASSIST (item 10) is blocked as first planned.** Its Terms of Use (resource.assist.org/Development/Terms) say "Use of ASSIST data without permission is prohibited", and it has no public API; data goes only to college staff on request (help@assist.org). So the site does not download or republish agreements. The community college tab works from the student's own entries and links to ASSIST. Reading a student's own agreement PDF in the browser needs Andrew's yes.
- **UI cleanup (5 proposals, on main `4097103`):** Auto-fill as the main button and a More menu; folded panel sections with counts; one-line credit; check marks for progress; a narrower table in the panel.
- **Transfer view (community college tab, branch `transfer`):** `site/transfer.js`. The student picks a California community college (`site/data/community_colleges.json`, 118 names); the plan then has two college years before the UC years (`plan.college`, `planStartYear()`, `atCollege()`, `offeredInSlot()`), and Auto-fill puts only lower-division courses there. The page lists the program's lower-division courses with "I took it" (college credit) and "plan at college", and the UC transfer facts (60 semester / 90 quarter units, the seven-course pattern, GPA 2.4 / 2.8, Cal-GETC, TAG campuses). It links to ASSIST and never reads it.
- **GE (item 9, branch `transfer`):** `site/ge.js`, data `site/data/<campus>/ge.json` from `pipeline/build_ge.py` (rules `data/ge/<campus>_rules.json`; course areas: UCSB `fetch_ge_ucsb.py` from the catalog API, Davis `pipeline/campuses/ucd/ge_tags.py` from the saved catalog pages, Santa Cruz/Irvine/Merced from `tags` in raw_courses.json).
  - A "General education" fold beside the plan grid: rules picked by major name or degree (changeable, `plan.ge`), each area's progress from courses done and planned (major courses count), a course list for each area.
  - Auto-fill adds GE slots (`plan.electives` with keys `ge.<area>+<area>`) in the room the major leaves; no year is added. A slot holds at most one area per "exclusive" group, so an area of another group rides on it (UCSB "Area E + writing", Davis "SS + DD"). First-year writing (`"early": true`) goes first. No GE slots for transfer students (Cal-GETC). Turn off per plan.
  - Rules and their sources:
    - UCSB: catalog and L&S pages; L&S B.A. (A1, A2, B 1, C 3, D 3, E 3, F 2, G 2; WRT 6 with Area A counted, EUR, NWC, QNT, ETH 1), B.S. (D 2, E 2, F 1, G 1, no EUR), B.F.A./B.M. (no F), Engineering (A1, A2, D 2, E 2, F 1, G 1; WRT 4, ETH 1, EUR or NWC 1; AI B.S. included, department CMPSC).
    - Santa Cruz: the 2026-27 catalog GE page: CC, ER, IM, MF, SI, SR, TA, PE (E/H/T), PR (C/E/S), C, one each.
    - Irvine: the catalogue refused automated reading (not worked around); counts from the registrar's glossary and a School of the Arts GE sheet (Ia 2, Ib 1, II-IV 3 each, V 3 with Va and Vb, VI, VII, VIII 1). Check against the catalogue page.
    - Davis: the catalog GE page refused; the L&S self-check form (2022): topical breadth 52 units (AH, SE, SS 12 each plus 16 more), core literacies in units (WE 6, OL or WE 3, VL, ACGH, DD, WC, QL, SL 3 each). English composition (8 units) has no course tag.
    - Merced: course tags are there, but every GE rules page refused (403) and the counts aren't known. Needs the GE page from Andrew's computer.
    - Berkeley, UCLA, UCSD, Riverside: no GE data in the course files yet.
  - Also fixed: the Auto-fill button passed its click event as `quiet`, so its message never showed.
  - Sweeps (`sweep_s26_*` against `sweep_s25_*`): UCSB no new short or flagged; Dance B.A. now complete but late, the same on main (the retired-course change completed it).

## UI review changes (2026-12-08)

A review of the site against public design guidance (WCAG 2.2, GOV.UK and USWDS patterns, Nielsen Norman Group studies). Andrew: "yeah do all 17, all of b as well. go." Where the review gave options, the review's pick was used. Blue stays as it is (Andrew's call).

Accessibility and small fixes (A1-A17):
- **A1 focus kept on redraw:** `keepFocus(box, draw, toHeading)` puts focus back on the same control (same tag and `data-*`, then a matching value, then the same index, then the heading). Used by the panel, plan grid, requirements, map and transfer view.
- **A2 one live line:** `#announce` (`announce()` in `map-panel.js`) replaces the `aria-live` on the panel and the plan message. Two small live lines stay: `#taken-status` and `#across-results`.
- **A3 status messages:** `#notice` is `role="alert"`; the transcript status is `role="status"`.
- **A4 underline contrast:** text box underlines use `--muted`.
- **A5 UCLA label:** white on the UCLA blue.
- **A6 search:** "Did you mean X? (Enter)" when nothing matches, and Enter takes it; the box keeps focus after a pick except on phones.
- **A7 focus after a view change:** the hashchange handler moves focus to the new view's heading when focus was lost (`focusNewView()` in `app.js`); the map and plan headings have ids and `tabindex=-1`.
- **A8 names and states:** dialogs named by their headings (`aria-labelledby`); `aria-current="page"` on the view link and the view in the tab title ("Plan: X · Stepwise"); the phone sheet handle has `aria-expanded` and `aria-controls`, and the folded sheet is `inert` (`syncSheet()`); the masthead nav is "Site".
- **A9 transcript labels:** the review table controls have `aria-label`s.
- **A10 dialog backdrop:** a click outside closes only when both press and release are outside (`closeOnBackdrop()`), so a drag out of a text box no longer closes them.
- **A11 reduced motion:** scrolls are instant when the system asks for less motion (`scrollBehavior()`).
- **A12 text size:** body text 16px; inputs at least 16px on touch screens (no zoom on focus in iPhone Safari).
- **A13 plurals:** "1 unit".
- **A14 CSV name:** `ucsb-economics-ba-plan.csv` (campus and program stems) instead of one fixed name; the header says "Semester" at semester campuses.
- **A15 empty plan:** "Nothing planned yet. Press Auto-fill the rest, or add courses from the requirements list."
- **A16 map keys:** one tab stop for the map; arrow keys, Home and End move between courses (`setKeyboardBox()`, `boxInNextRow()` in `map-lines.js`); hint text under the map.
- **A17 leftovers:** the 404 page says Stepwise; white theme color; dead CSS (`.tagline`, `.credit-lines`) and a stale comment removed; the taken-courses count shows on phones in the map view, and in the plan and transfer views the campus picker is under Options.
Larger changes (B1-B9):
- **B1 plan width on laptops:** from 801 to 1439px the requirements fold behind a "Requirements" button; they fold after Auto-fill unless the student opened them. Grid width at 1024px went from 304px to 674px (it fits now); at 1366px from 646px to 1016px. At 1440px and wider both show as before.
- **B2 plan on phones:** one scroll area; the grid first, then the requirements; "Requirements" scrolls to them. The grid now starts at 214px on a 375px screen (the old test limit is 222px; it was 225px, a failure on main before this change).
- **B3 Undo:** Remove, Clear and Auto-fill can be undone (a button in the message, and Ctrl/Cmd+Z outside text boxes). History of 50 plans in `student.js` (`planHistory`). Clear no longer asks first.
- **B4 Move to:** a term list on each placed course moves it to any term of the plan.
- **B5 "needs":** a chip whose prerequisites are not met before its term says "needs X and N more"; the summary lists each such course as a button.
- **B6 "?" once:** when more than half of the placed courses are assumed, one note says so, instead of a "?" on each chip.
- **B7 short share links:** new links are "z" plus deflate-compressed data (a full plan went from 1,151 to 407 characters). Old links still open.
- **B8 self-hosted type:** Libre Franklin (and, until 2026-12-23, the campus heading faces) is in `site/fonts/` (latin only, OFL); `build_single.py` embeds Libre Franklin in the one-file copy (the campus heading faces were already left out there, as on main). The site makes no request to Google. `sw.js` cache is `stepwise-v2`.
- **B9 brief cleanup:** no shadows or rounded corners left; weights only 400, 600, 800; no middots or arrows in buttons and labels; the panel handle says "show"/"hide". Kept: the small fold triangles on folded sections (a common sign for a fold), and "·" in tab titles.

Tests:
- New site part `review` (about 56 checks) for the items above.
- `show_requirements(page)` in `test_site.py`: after Auto-fill at 1400px the requirements fold (B1), so tests that click inside them open them first. The tests check the same things as before.
- The CSV name check expects the new name (A13).
- Fixed flake (Andrew: "yeah fix it", 2026-12-08): the `campuses` part could stop with "CAMPUS is not defined". Picking another campus reloads the page, and a poll of `wait_for_function` could run on the new page before `campus.js` loaded, so the check threw instead of returning false (on main too). The check now starts with `typeof CAMPUS !== 'undefined' &&`; it tests the same thing.
- On Windows, `test_graph.py` needs `PYTHONUTF8=1` (it opens files without an encoding). CI on Linux is not affected.

Not checked: a real screen reader, iPhone Safari.

## Past grades (2026-12-12)

Andrew approved items 1 and 2 at UCSB and Irvine, "per instructor and per course".

- **Sources** (both free to reuse; checked 2026-12-12):
  - UCSB: the Daily Nexus `dailynexusdata/grades-data` repository, `courseGrades.csv` (Fall 2009 to Summer 2026, from Public Records Act requests to the Registrar; README: "All data is free to reuse"). Classes under 5 students are not in it.
  - Irvine: Anteater API `/v2/rest/grades/raw` per year and quarter (ICS Student Council; public; limit 1000 calls an hour). Counts A-F only, so the section's own average (with + and -) is used.
  - Not used: Berkeleytime (Registrar data, reuse terms unclear: ask its team), Bruinwalk (student-reported; scraping not allowed), RateMyProfessors (terms forbid scraping). The other campuses have no public source: a Public Records Act request to each Registrar is the way.
- **Build:** `pipeline/fetch_past_grades.py` (into `data/grades/raw/`, gitignored), `pipeline/build_past_grades.py` -> `site/data/<c>/past-grades.json` (about 400 KB each; UCSB 4321 courses, Irvine 2512). Last five academic years; courses and instructors with fewer than 10 letter grades are left out; only current catalog codes (UCSB 91% of undergraduate codes match; the rest are retired or topics codes). A class with two instructors counts for each.
- **Site:** `site/past-grades.js`, `CAMPUS_DETAILS.<c>.pastGrades`. Course panel (map and plan): average GPA, a letter-grade bar with a text legend, a folded table of instructors (most recent first: last term taught, grades, average). Pick lists (choose slots, GE slots and areas): "avg GPA" per course and a sort by it (`addPastGradesToPickLists()`, called from `setPanel()`). No "easy"/"hard" words. The one-file copy embeds UCSB's (`pastGrades`), 8.9 to 9.3 MB.
- **Tests:** `test_graph.py` `test_past_grades_files()`; site part `grades` (17 checks) and a single-file check.
- **To refresh:** run both scripts; the Nexus updates its file when new records arrive.
