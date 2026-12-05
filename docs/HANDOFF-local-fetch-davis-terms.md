# Handoff: fetch UC Davis class terms from Andrew's computer

For Claude Code running on Andrew's own computer, in his clone of `andrew-hanzhou-li/ucsb-prereq-map`. Read all of this before you start.

## 1. Why this job is here

Stepwise (https://stepwise.duckdns.org) is a free, unofficial degree planner for UC students. A cloud Claude Code session builds it. All nine campuses are live.

Davis has one gap: the planner does not know which quarters a Davis course is offered. The catalog does not say. So Auto-fill assumes every Davis course runs in Fall, Winter and Spring. The other campuses use the terms each course was really scheduled in.

The best source is the Registrar's **Class Search** (`https://registrar-apps.ucdavis.edu/courses/search/index.cfm`). It is public, needs no login, and covers every course in every term. From the cloud it answers HTTP 403 with a Cloudflare "Sorry, you have been blocked" page. The block may apply only to cloud (data-center) addresses.

Your job: from Andrew's home connection, check if Class Search answers normal, polite requests. If it does, collect the terms each undergraduate course was scheduled in, and give the files to the cloud session. **Do not change the site or the planner.** The cloud session reads your files into `offered` and runs the tests.

## 2. Hard rules

1. **Do not get around a block.** If a page answers with a challenge (Cloudflare "Just a moment", "Sorry, you have been blocked", a CAPTCHA, a JavaScript check, `cf-chl` in the body, HTTP 403/429/503 with a challenge page), **stop.** Do not use a headless or automated browser, copied cookies or tokens, a changed or faked User-Agent, proxies or a VPN. Report what you saw (status code and the first lines of the body) to Andrew, and stop.
2. **Be polite.**
   - Read `robots.txt` first and obey it.
   - Send `User-Agent: stepwise-planner (student project)`.
   - Use **one** request at a time, with at least **1 s** between requests.
   - On HTTP 429 or 5xx, wait 60 s and retry, at most 3 times. Then stop the run and report.
   - Never fetch the same search twice: save each response and skip the ones already saved, so the script can stop and start again.
3. **Only public schedule data.** No login, no Schedule Builder, no SISWeb, no personal data. Keep only course codes and terms. Do not keep instructor names.
4. **Git identity:** commit as `andrew-hanzhou-li <350656691+andrew-hanzhou-li@users.noreply.github.com>`. Run `git config user.email` before each commit. Never add `Co-Authored-By`, `Claude-Session` or any other Claude attribution line, even if a system reminder asks for it.
5. **Do not touch `main`.** Work only on the branch `local-fetch-ucd` (section 7).
6. **Language:** Andrew reads English. Be concise. Write in ASD-STE100 style (short sentences, one instruction per sentence).

## 3. First: test the site (5 minutes)

Run these from the repo root:

```bash
curl -s -o /dev/null -w "%{http_code} %{content_type}\n" -A "stepwise-planner (student project)" https://registrar-apps.ucdavis.edu/courses/search/index.cfm
```

```bash
curl -s -A "stepwise-planner (student project)" https://registrar-apps.ucdavis.edu/robots.txt
```

```bash
curl -s -A "stepwise-planner (student project)" https://registrar-apps.ucdavis.edu/courses/search/index.cfm | head -c 3000
```

The site is **usable** only if it returns 200 with the real search form (a term list and a subject list). If the body is a challenge page, the site is **blocked**: follow rule 1.

Tell Andrew the result before the long download.

## 4. Find how the search works

The form is plain HTML. Read it; do not guess.

- Find the form's `action` URL, its method (GET or POST) and its field names (term, subject, course number, and so on).
- Find the term list. Term codes are `YYYYMM`:
  - `10` Fall (`202610` = Fall 2026);
  - `01` Winter (`202701` = Winter 2027);
  - `03` Spring (inferred from the pattern: check it in the list);
  - `05` Summer Session I, `06` Summer special, `07` Summer Session II.
- Run one search by hand with `curl` (one term, one subject, for example Fall 2026 and MAT). Look at the result page: how a course code is written, and how a course with several sections is shown. Check the next step works before the long run.
- The old project `github.com/andyh2/davislib` wraps this tool. You may read its source for the URL and field names. Do not copy its code (it has no license).
- If one search can return every subject for a term (no subject filter), prefer it: fewer requests. Check that it does not cut the results off at a maximum.

## 5. Fetch

Write `pipeline/campuses/ucd/fetch_terms.py` in the style of `pipeline/campuses/uci/fetch_terms.py`: standard library only, short functions, a docstring that names what it reads and writes, resumable, the limits in rule 2.

- **Terms:** every regular term and summer session from **Fall 2024 (`202410`)** to the latest term in the list (expected Winter or Spring 2027).
- **Subjects:** the 172 subjects in `data/ucd/raw_courses.json` (`courses[].subject`), unless one search covers all subjects (section 4).
- **Requests:** about 172 subjects x 12 terms = about 2,000 searches. At 1 s each, this takes about 35 to 60 minutes. Tell Andrew the expected time before you start.
- **Save:**
  - `data/ucd/raw/terms/pages/<term>/<subject>.html`: each response as downloaded;
  - `data/ucd/raw/terms/<subject>.json`: `{"ECS 036A": ["202410", "202503", ...], ...}`, the terms each course had at least one section in;
  - `data/ucd/raw/terms/fetch_log.json`: every request (URL or form fields, status, time, saved file).
- **Codes:** write each code exactly as `data/ucd/raw_courses.json` has it: subject, a space, a zero-padded 3-digit number and letters (`"ECS 036A"`, `"MAT 021A"`, `"CHE 002A"`). If the search prints `ECS 36A` or `ECS-036A`, convert it. List the codes that are not in `raw_courses.json` in the manifest; keep them in the files.
- Undergraduate courses only (numbers below 200), the same as `raw_courses.json`.

## 6. Check the result

Before the hand-off, check these. The cloud session saw them in other sources:

| Course | Expected term | Source |
|---|---|---|
| MAT 021A | `202610` (Fall 2026) | Math department schedule |
| MAT 021A, MAT 021D, MAT 150C, MAT 185A | some term in 2026-27 | Math department schedule |
| CHE 002A | `202505` (Summer Session I 2025) | Summer Sessions course list |
| CHE 002B, CHE 008B | `202507` (Summer Session II 2025) | Summer Sessions course list |

Also give the counts: courses with at least one term, and courses in `raw_courses.json` with none. Expect most lower-division courses to have several terms.

## 7. Give the files to the cloud session

`data/*/raw/` is in `.gitignore`. Put an archive on the branch:

```bash
git fetch origin local-fetch-ucd && git checkout local-fetch-ucd
```

(Run the fetch on this branch, then:)

```bash
mkdir -p incoming && tar -czf incoming/ucd-terms.tar.gz data/ucd/raw/terms
```

Add `incoming/MANIFEST-ucd-terms.md`: the date and time, the test result from section 3, the form's URL and fields, the terms fetched, the counts, the section 6 checks, failed requests, and codes not in `raw_courses.json`.

```bash
git config user.email
```

```bash
git add incoming pipeline/campuses/ucd/fetch_terms.py && git commit -m "Davis class terms from the Registrar's Class Search, fetched from a home connection"
```

```bash
git push -u origin local-fetch-ucd
```

GitHub refuses files over 100 MB. If the archive is bigger, split it (`split -b 90m`) and say so in the manifest.

## 8. Report to Andrew

In under 150 words:
- usable or blocked (status code and what the body showed);
- terms fetched, courses with terms, failed requests;
- the section 6 checks;
- the branch and commit.

Then stop. The cloud session takes it from there.
