# Translating UC Riverside's major and minor requirements

Riverside's General Catalog is a PDF. Each department's section describes its majors and minors in numbered prose:

    Computer Science Major
    1. Lower-division requirements (65 units minimum)
    a) ENGR 001-I
    b) CS 010A, CS 010B, CS 010C, CS 061
    c) CS 011/MATH 011
    d) MATH 005A, MATH 005B, MATH 005C; or MATH 009A, MATH 009B, MATH 009C; MATH 010A; and either MATH 031 or EE 020B.
    2. Upper-division requirements (79 units minimum)
    ...
    g) At least 32 units of technical electives to be chosen from an approved list of courses which currently includes CS 105, CS 108, ... CS 193 (4 units maximum), ...

`pipeline/campuses/ucr/program_text.py` cuts each department's text out of the PDF (`data/ucr/program_text/<slug>.txt`, with `[page N]` marks). You turn the text of your departments into program files that the planner can count. Work only from the text. Don't invent courses, counts or rules.

The text came out of a PDF, so expect slips: a letter split from its word ("M ATH 005A" = MATH 005A, "L ower-division"), a stray single letter on its own line or at a line's start, words broken at a line end with a hyphen, a list that runs into the next column. Read through them.

## What to write

One program for each **undergraduate** major and each minor in your text:

- A major with several degrees or several concentrations (options, tracks, emphases) whose requirements differ: one program per degree or concentration ("Computer Science Applications B.S. (Bioinformatics concentration)"). Shared requirements are repeated in each.
- Combined majors ("Art History/Administrative Studies") are majors too.
- Leave out graduate programs (M.A., M.S., Ph.D., M.F.A., M.B.A., M.D., credentials), designated emphases, combined B.S./M.S. programs, honors programs, and the college breadth requirements (when the text says "the major uses the following requirements toward the satisfaction of the college's breadth requirements", that list is not a major requirement: leave it out; say so in `narrative` if it helps).
- Degree type: B.A. or B.S. The text often says only "the Anthropology major". The catalog's degree table (`/home/user/ucsb-prereq-map/data/ucr/program_text/degrees.txt`, columns B.A., B.S., M.A., M.S., Ph.D.) or the text ("the B.S. degree in ...") tells you which. If the table gives both B.A. and B.S. and the text doesn't split them, write one program and put both in `name` ("Physics B.A./B.S."): ask yourself whether the requirements differ first.

## Program format

    {
      "id": "computer-science-bs",                 lowercase words joined by "-": name + degree
      "name": "Computer Science B.S.",             "<Major> B.A." / "<Major> B.S." / "<Minor> Minor"
      "type": "BS",                                "BA", "BS" or "Minor"
      "kind": "major",                             "major" or "minor"
      "departments": ["Computer Science and Engineering"],
      "pages": [271, 272],                         the PDF pages its requirements are on ([page N] marks)
      "narrative": ["..."],                        short quotes: unit totals, grade and GPA rules, advising
      "sections": [
        {"name": "Lower-division requirements (65 units minimum)", "requirement": {node}},
        {"name": "Upper-division requirements (79 units minimum)", "requirement": {node}}
      ]
    }

A section is one numbered requirement ("1. Lower-division requirements ..."); its `requirement` is usually an `all` whose items are the lettered parts (a), b), c) ...). A minor with only one list is one section ("Requirements for the minor (24 units)").

## Nodes

| Node | Meaning |
|---|---|
| `"CS 010A"` | one course, as a plain string. Write codes as Riverside does: subject, space, zero-padded number ("CS 010A", "MATH 009A", "MATH 09HA", "PHYS 02LA", "CHEM 1HLA"). |
| `{"type": "course", "code": "CS 111", "notes": "..."}` | one course with a note |
| `{"type": "all", "items": [...]}` | every item |
| `{"type": "choose", "count": N, "items": [...]}` | N of the items. An item may be an `all`: "MATH 005A, MATH 005B, MATH 005C; or MATH 009A, MATH 009B, MATH 009C" = choose 1 of two `all` groups. |
| `{"type": "units", "units": N, "items": [...]}` | at least N units from the items ("At least 32 units of technical electives from ...") |
| `{"type": "text", "text": "..."}` | a requirement that can't be counted (no course list, or a rule the nodes can't say). Quote the catalog. |

Shorthand items, allowed inside `choose` and `units`:

| Item | Meaning |
|---|---|
| `{"type": "any", "subject": "HIST", "level": "upper", "except": ["HIST 197"]}` | any course of the subject at that level (`lower` 1-99, `upper` 100-199) |
| `{"type": "range", "subject": "CS", "from": 100, "to": 189, "except": ["CS 190"]}` | every course of the subject numbered in the range (letters after the number count by the number) |

Fields, allowed on `choose` and `units`:

| Field | Meaning |
|---|---|
| `"limits": [{"most": 1, "codes": ["CS 179"], "units": 4}]` | at most 4 units from those courses count ("CS 179 (E-Z) (4 units maximum)"); without `units`, at most that many courses. (build_majors.py writes a unit cap as the planner reads it: `{"most": 4, "units": true, ...}`.) |
| `"limits": [{"least": 2, "codes": [...]}]` | at least 2 must be among them ("at least half of the units from Computer Science courses": use `units`) |
| `"min_units": 20` | on a `choose`: the chosen courses must add up to at least 20 units |
| `"label"`, `"notes"` | on any node: a short name ("Technical electives"), a short quote of conditions |

Courses are mostly 4 units, so "8 units from" a list of 4-unit courses is `units` 8 (or `choose` 2: either is right; prefer `units` when the text counts units).

## Reading rules

1. **Lists.** "CS 010A, CS 010B, CS 010C" = all of them. "A or B" = choose 1. "either A or B" = choose 1. A semicolon separates parts that are all needed, except "...; or ..." which joins the groups on each side as alternatives: "MATH 005A, MATH 005B, MATH 005C; or MATH 009A, MATH 009B, MATH 009C; MATH 010A; and either MATH 031 or EE 020B" = choose 1 of the two calculus groups, and MATH 010A, and choose 1 of MATH 031 / EE 020B.
2. **Slashes and twins.** "CS 011/MATH 011", "CS 120A/EE 120A", "CS/EE 168" are one course listed under two subjects: choose 1 of both codes (it counts once).
3. **Topics courses.** "CS 179 (E-Z)", "ENGR 001-I", "ENGR 001I": write the topics course's code as the catalog lists it (`data/ucr/raw_courses.json`: "CS 179", "ENGR 001"). A letter after a topics number names a segment; the planner knows only the topics course. (Not always: "ANTH 115E-Z" and "LWSO 175 (E-Z)" are courses of their own in the course list, such as ANTH 115M. Write the number, and list it in the program's `lettered` in `section_choices.json`.)
4. **Honors versions.** "MATH 009A or MATH 09HA": both codes, choose 1. A course and its lab together ("CHEM 001A, CHEM 01LA or CHEM 01HA, CHEM 1HLA") = choose 1 of the pairs, each pair an `all`.
5. **Counts over a list.** "Two courses from the following: ..." = choose 2. "At least 12 units from ..." = units 12. "Four upper-division Philosophy courses" = choose 4 of `any` PHIL upper. "16 units of upper-division Anthropology courses" = units 16 of `any` ANTH upper. Keep the list exactly as given, including courses outside the department.
6. **Lists the text doesn't give.** "electives chosen in consultation with an advisor", "an approved list available in the department office", "courses selected from the approved list on the department website" with no list in the text: `text` with the catalog's words. Don't guess a list. If the text gives a list "which currently includes ...", use that list.
7. **Exclusions and overlaps.** "distinct from courses used in 2.a)-f)", "may not be used to satisfy both ...", "no course may count twice": the planner already counts each course once; put the words in `notes`.
8. **Grades, GPA, residence, advising, sample programs, "recommended" courses**: not requirements. Put them in `narrative` (short quotes), or leave them out. A course that is only recommended is not in the nodes.
9. **Prerequisites of courses** ("MATH 009A is a prerequisite to ..."): leave out.
10. **Graduate courses** (200 and up) can't be planned here: leave them out of lists (mention them in `notes`).
11. **Areas and breadth inside a major** ("one course from each of the following areas: Area A: ...; Area B: ...") = an `all` of choose-1 groups, each with its `label`. "Three courses from at least two of the areas" can't be said in nodes: give `choose` 3 over all the areas' courses, and the rule's words in `notes`.
12. **Units in a heading** ("(65 units minimum)") stay in the section name; you don't need a `units` node for them when the lettered parts list every course.
13. **Choices of whole tracks** ("Students choose one of the following options: Option 1 ...; Option 2 ...") inside one major: `choose` 1 over `all` groups, each labelled, unless the text calls them concentrations of the degree (then separate programs).

## Output

Write one JSON file, the one you are told: `{"programs": [ ... ]}` with every program from your departments, in the order of the text. Valid JSON, plain ASCII hyphens and quotes in codes. Then run

    python3 /home/user/ucsb-prereq-map/pipeline/campuses/ucr/check_translations.py <your file>

and fix every error it reports (warnings about codes not in the catalog are fine when the catalog's text really names that code: retired courses stay as written). Write only your output file; don't change any other file.

Report in under 200 words: the programs you wrote (count of majors and minors), the programs you left out and why, and the 5 hardest calls (program + one line).
