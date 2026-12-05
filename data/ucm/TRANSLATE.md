# Translating UC Merced's major and minor requirements

Each Merced program has a page in the 2026-27 General Catalog (catalog.ucmerced.edu). `pipeline/campuses/ucm/program_text.py` saves each page's text as an outline, `data/ucm/program_text/<stem>.txt`. You turn the outlines you are given into program files that the planner can count. Work only from the outline. Don't invent courses, counts or rules.

## Reading an outline

    URL: https://catalog.ucmerced.edu/...       the page's address
    CATEGORY: Undergraduate Degrees              or "Minors"
    # Computer Science and Engineering, B.S.     the page's title (the program)
    ## Required Major Preparation [30 Units]     a heading (a section)
    ### Mathematics Requirement [20 units]       a sub-heading (a group in the section)
    Complete the following five courses:        a sentence that says how many
    - MATH 021: Calculus I ... Units: 4          a course row: code, title, units
    - MATH 023: Vector Calculus Units: 4 or MATH 023H
                                                 an "or" row: choose 1 of the codes in the row
    - BIO 120: General Microbiology Units: 4 and BIO 120L
                                                 an "and" row: both courses, as one item

- Emphases are programs of their own: each page is one program, with the shared major requirements written out on it. Translate everything on the page.
- The bracketed units ("[20 units]", "[13 Units Minimum]") are the group's size. Use them for `units` nodes when the page counts units, and as a check of your counts.
- Course codes are the catalog's: subject, space, three-digit number, optional letters ("CSE 030", "MATH 023H", "BIO 105L", "CHEM 008HL"). Write them exactly like that, with the leading zeros. A code the page writes short ("CSE 30", "PSY 160") is still the three-digit code ("CSE 030", "PSY 160").

## What to write

One program for each outline you are given (a B.A., a B.S. or a minor).

Leave out: the "Four-Year Course Plan" line; General Education and School requirements that the page names but doesn't list ("must adhere to General Education and School of Engineering Requirements"); "Transfer Students" sections (admission rules, not degree requirements); minor guidelines that apply to every minor ("Guidelines Applying to all SSHA Minors": put the rules about counting and grades in `narrative` as short quotes); advising and grade rules (`narrative`).

A School requirement list that the page writes out as part of the major (for example "Required Major Preparation" in an engineering major) is part of the major: keep it.

## Program format

    {
      "id": "computer-science-and-engineering-bs",   the outline's file name without ".txt"
      "name": "Computer Science and Engineering B.S.",
                                                     "<Major> B.A." / "<Major> B.S." / "<Minor> Minor";
                                                     an emphasis: "Biological Sciences B.S. (Molecular and Cell Biology Emphasis)"
      "type": "BS",                                  "BA", "BS" or "Minor"
      "kind": "major",                               "major" or "minor"
      "departments": ["Computer Science and Engineering"],
      "source": "computer-science-and-engineering-bs.txt",   the outline's file name
      "narrative": ["..."],                          short quotes: unit totals, grade and GPA rules, advising
      "sections": [
        {"name": "Required Major Preparation", "requirement": {node}},
        {"name": "Computer Science and Engineering Core", "requirement": {node}}
      ]
    }

A section is one "##" heading that holds requirements; its `requirement` is usually an `all` whose items are its "###" groups, each with a `label` (the group's heading without the bracket). A "##" heading with only rows under it is one node. A minor with only one list is one section.

## Nodes

| Node | Meaning |
|---|---|
| `"CSE 030"` | one course, as a plain string |
| `{"type": "course", "code": "CSE 195", "notes": "..."}` | one course with a note |
| `{"type": "all", "items": [...]}` | every item |
| `{"type": "choose", "count": N, "items": [...]}` | N of the items. An item may be an `all`: "BIO 120 and BIO 120L" in a "choose one" list is an `all` of the two. |
| `{"type": "units", "units": N, "items": [...]}` | at least N units from the items ("A total of 28 units of ...") |
| `{"type": "text", "text": "..."}` | a requirement that can't be counted (no course list, or a rule the nodes can't say). Quote the page. |

Shorthand items, allowed inside `choose` and `units`:

| Item | Meaning |
|---|---|
| `{"type": "any", "subject": "HIST", "level": "lower", "except": ["HIST 095"]}` | any course of the subject at that level (`lower` 1-99, `upper` 100-199) |
| `{"type": "range", "subject": "PSY", "from": 160, "to": 169, "except": ["PSY 165"]}` | every course of the subject numbered in the range ("PSY 160-169"; letters after the number don't matter) |

Fields, allowed on `choose` and `units`:

| Field | Meaning |
|---|---|
| `"limits": [{"most": 4, "units": true, "codes": ["CSE 195"]}]` | at most 4 units from those courses count ("A maximum of 4 units of Undergraduate Research (CSE 195) may be used"); without `"units": true`, at most that many courses |
| `"limits": [{"least": 2, "codes": [...]}]` | at least 2 must be among them |
| `"min_units": 13` | on a `choose`: the chosen courses must add up to at least 13 units |
| `"label"`, `"notes"` | on any node: a short name ("Evolution Elective"), a short quote of conditions |

## Reading rules

1. **Lists.** "Complete the following courses:" (or rows with no sentence) = all. "Complete one of the following:" = choose 1. "Complete two courses from the following list" = choose 2.
2. **"or" rows.** "MATH 023: Vector Calculus Units: 4 or MATH 023H" = choose 1 of MATH 023 and MATH 023H. A cross-listed twin ("HIST 012 ... or CRES 012") is the same: choose 1.
3. **"and" rows.** "BIO 120: General Microbiology Units: 4 and BIO 120L" = an `all` of both, as one item of its list.
4. **Units groups.** "[13 Units Minimum]" over a list where the student picks courses = `units` 13 of the list (or a `choose` with `min_units` when the page also gives a count). "A total of 28 units of CSE upper division courses (outside of Core)" = `units` 28 over `any` CSE upper, with `except` for the core courses the page names.
5. **Counts over a subject.** "Complete three additional lower division HIST courses" = choose 3 of `any` HIST lower (with `except` for courses the major already lists, when the page says "additional"). "PSY 160-169, PSY 180-189, or any upper division COGS course" = a `choose` 1 over two `range` items and one `any` item.
6. **Groups.** "At least one course from Group A, Group B and Group C" with four courses in all = `choose` 4 over the three groups' courses, with `limits` `least` 1 for each group's codes; or, when the page lists the groups as lists, an `all` of three labelled `choose` 1 groups plus a `choose` for the rest. Pick the form that counts exactly what the page says.
7. **Lists the page doesn't give.** "courses approved by the advisor", "Other upper division courses outside your major area of study can be selected with approval": `notes` (or `text` when there is no list at all). Don't guess a list.
8. **Exclusions and overlaps.** "Courses used in one section may not apply to another", "may not double count": the planner already counts each course once; put the words in `notes`. When the page says a course **may** count in two places, put that in `notes` too.
9. **Grades, GPA, residence, advising, "recommended" courses, "should be taken before"**: not requirements. Put them in `narrative` (short quotes), or leave them out.
10. **Graduate courses** (200 and up) can't be planned here: leave them out of lists (mention them in `notes`).
11. **"Example ... courses include:"** a list of examples, not the full list ("Complete one course with an R designation ... Example Research Intensive courses include: ..."): a `choose` of the listed courses, with `notes` quoting the rule, so the planner has real options.
12. **Variable-unit and repeated courses** ("may be repeated for credit"): the course once, with the words in `notes`.

## Output

Write one JSON file, the one you are told: `{"programs": [ ... ]}` with every program from your outlines, in the order given. Valid JSON, plain ASCII hyphens and quotes in codes. Then run

    python3 /home/user/ucsb-prereq-map/pipeline/campuses/ucm/check_translations.py <your file>

and fix every error it reports (warnings about codes not in the catalog are fine when the page really names that code: a retired course stays as written). Write only your output file; don't change any other file, and don't leave helper scripts behind.

Report in under 200 words: the programs you wrote (count of majors and minors), any outline you left out and why, and the 5 hardest calls (program + one line).
