# Translating UC Irvine's major and minor requirements

Each Irvine program has a page in the 2026-27 catalogue (catalogue.uci.edu). `pipeline/campuses/uci/program_text.py` turns each page into a plain outline, `data/uci/program_text/<stem>.txt`. You turn the outlines you are given into program files that the planner can count. Work only from the outline. Don't invent courses, counts or rules.

## Reading an outline

    # Computer Science, B.S.                    the page's title (the program)
    URL: https://catalogue.uci.edu/...          its address
    OVERVIEW (context only): ...                the start of the overview tab, for context only
    == TAB: requirements ==                     the requirements tab (some pages add tabs: specializations, emphases)
    ## Requirements for the B.S. in ...         a heading
    Students must complete ...                  a paragraph
    - ...                                       a list item
    [list] ... [end of list]                    a course list (a table on the page)
    ### Lower-division                          a heading row in the list
    > A. Select one of the following series:    a comment row (words in the list)
      I&C SCI 31 - I&C SCI 32 - I&C SCI 33 | Introduction to Programming and ...
                                                a course row: code(s) | title; two spaces per level of indent
      or                                        an "or" row between the rows around it
    or MATH 3A | Introduction to Linear Algebra an "or" course row: an alternative to the row just before it
    [footnotes] 1. ...                          the list's footnotes

- **Series:** "I&C SCI 31 - I&C SCI 32 - I&C SCI 33" in one row is a series: all three courses.
- **"or" rows:** an indented row (or group of rows), then an indented "or", then another indented row or group: choose 1 of the groups. "or MATH 3A" right after "I&C SCI 6N" = choose 1 of I&C SCI 6N and MATH 3A.
- **Ranges:** "COMPSCI 103 -189" (a row with a number range, not a link) = every COMPSCI course numbered 103 to 189: a `range` item.
- **Comment rows** carry the counts and rules: "Select one of the following series:", "Complete nine courses from the list below.", "Two courses from ...". The rows under a comment (often indented) are its list, up to the next comment or heading row.

## What to write

One program for each **undergraduate** major (B.A., B.S., B.F.A., B.Mus.) and each minor in your outlines. Normally one outline is one program. When the page has **specializations, concentrations or emphases** that change the requirements:

- if the student must choose one: one program per specialization ("Biological Sciences, B.S. (Specialization in ...)"), each with the shared requirements repeated;
- if a specialization is optional: the program itself, plus one program per specialization.

Leave out graduate programs, honors programs, teaching credentials, combined B.S./M.S. programs, sample programs of study, and the University and School requirements (General Education, writing, school breadth lists): "All students must meet the University Requirements" is not a major requirement. A School requirement list that the page puts inside the major's own list (for example "School Requirements" inside an engineering major's list) is part of the major: keep it.

Information and Computer Science, B.S. is self-designed (no course list): write one section with a `text` node quoting the page.

## Program format

    {
      "id": "computer-science-bs",                 lowercase words joined by "-": name + degree
      "name": "Computer Science B.S.",             "<Major> B.A." / "B.S." / "B.F.A." / "B.Mus." / "<Minor> Minor"
      "type": "BS",                                "BA", "BS", "BFA", "BMus" or "Minor"
      "kind": "major",                             "major" or "minor"
      "departments": ["Computer Science"],
      "source": "computerscience_bs.txt",          the outline's file name
      "narrative": ["..."],                        short quotes: unit totals, grade and GPA rules, advising
      "sections": [
        {"name": "Lower-division", "requirement": {node}},
        {"name": "Upper-division (17 courses)", "requirement": {node}}
      ]
    }

A section is one heading row of the list ("### Lower-division") or one heading of the page; its `requirement` is usually an `all` whose items are the lettered parts (A., B., C. ...). A minor with only one list is one section ("Requirements for the minor").

## Nodes

| Node | Meaning |
|---|---|
| `"I&C SCI 46"` | one course, as a plain string. Write codes exactly as the outline does: subject, space, number ("I&C SCI 46", "BIO SCI 93", "MATH 2A", "CHEM H2A", "CHC/LAT 115C"). |
| `{"type": "course", "code": "COMPSCI 180A", "notes": "..."}` | one course with a note |
| `{"type": "all", "items": [...]}` | every item |
| `{"type": "choose", "count": N, "items": [...]}` | N of the items. An item may be an `all`: "I&C SCI 31 - 32 - 33 or I&C SCI H32 - 33" = choose 1 of two `all` groups. |
| `{"type": "units", "units": N, "items": [...]}` | at least N units from the items ("At least 12 units from ...") |
| `{"type": "text", "text": "..."}` | a requirement that can't be counted (no course list, or a rule the nodes can't say). Quote the page. |

Shorthand items, allowed inside `choose` and `units`:

| Item | Meaning |
|---|---|
| `{"type": "any", "subject": "HISTORY", "level": "upper", "except": ["HISTORY 197"]}` | any course of the subject at that level (`lower` 1-99, `upper` 100-199) |
| `{"type": "range", "subject": "COMPSCI", "from": 103, "to": 189, "except": ["COMPSCI 180A"]}` | every course of the subject numbered in the range (letters before or after the number don't matter: "H2A" counts as 2) |

Fields, allowed on `choose` and `units`:

| Field | Meaning |
|---|---|
| `"limits": [{"most": 1, "codes": ["COMPSCI 199"]}]` | at most 1 of those courses counts; with `"units": 4`, at most 4 units from them |
| `"limits": [{"least": 2, "codes": [...]}]` | at least 2 must be among them |
| `"min_units": 20` | on a `choose`: the chosen courses must add up to at least 20 units |
| `"label"`, `"notes"` | on any node: a short name ("Flexible core"), a short quote of conditions |

Irvine courses are mostly 4 units, so "Complete nine courses" is `choose` 9, and "12 units" of 4-unit courses is `units` 12 (prefer `units` when the page counts units).

## Reading rules

1. **Lists.** Rows under "Complete:" (or with no comment) are all needed. "Select one of the following:" = choose 1. "Complete nine courses from the list below" = choose 9 of the rows below it.
2. **Same course, two codes.** "Same as" twins written as one row ("ANTHRO 125A / SOCIOL 125A" or "ECON 15A or STATS 7"): choose 1. A course listed in two places of one choice list counts once; write it once.
3. **Honors versions.** "MATH 2A or MATH H2A" (an "or" row) = choose 1.
4. **Areas and focus areas.** "Complete one course from at least four distinct focus areas listed below" with lists FA1..FA7 = `choose` 4 over the focus areas, each area a labelled `choose` 1 of its courses. (The planner reads a `choose` whose items are groups as "this many of the groups".) "One course from each area" = `all` of labelled `choose` 1 groups.
5. **Counts over a list.** "Two courses from the following" = choose 2. "Four upper-division courses in History" = choose 4 of `any` HISTORY upper. "16 units of upper-division courses in ..." = units 16. Keep the list exactly as given, including courses outside the department.
6. **Lists the page doesn't give.** "electives approved by the department", "courses approved for General Education category II", "consult the department for the approved list": `text` with the page's words. Don't guess a list.
7. **Exclusions and overlaps.** "Courses used in one section may not apply to another", "may not double count": the planner already counts each course once; put the words in `notes`. When the page says a course **may** count in two sections ("except COMPSCI 145 which may apply to sections B and D"), put that in `notes` too.
8. **Grades, GPA, residence, advising, sample programs, "recommended" courses**: not requirements. Put them in `narrative` (short quotes), or leave them out.
9. **Prerequisites of courses** ("MATH 2A is a prerequisite to ..."): leave out.
10. **Graduate courses** (200 and up) can't be planned here: leave them out of lists (mention them in `notes`).
11. **Footnotes**: read them; a footnote that changes a requirement ("May substitute X for Y") goes in `notes` on that node, or changes the node when it is a plain alternative ("or X").
12. **Variable-unit and repeated courses** ("COMPSCI 199 may be taken for up to 8 units"): the course once, with the words in `notes`.

## Output

Write one JSON file, the one you are told: `{"programs": [ ... ]}` with every program from your outlines, in the order given. Valid JSON, plain ASCII hyphens and quotes in codes. Then run

    python3 /home/user/ucsb-prereq-map/pipeline/campuses/uci/check_translations.py <your file>

and fix every error it reports (warnings about codes not in the catalogue are fine when the page really names that code: a retired or graduate-only course stays as written, or is left out as rule 10 says). Write only your output file; don't change any other file, and don't leave helper scripts behind.

Report in under 200 words: the programs you wrote (count of majors and minors), the outlines you left out and why, and the 5 hardest calls (program + one line).
