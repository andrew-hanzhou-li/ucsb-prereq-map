# Translating UC Santa Cruz's text rows in major requirements

Santa Cruz's catalog shows each program's requirements as headings, tables of courses and paragraphs. A converter (`pipeline/campuses/ucsc/build_majors.py`) reads what it understands: sections, groups, course tables, choice headings ("Plus one of the following courses:"), option rows ("Either these courses / or these courses"), and paragraphs that say a choice over the table after them. Paragraphs and list items it can't read are left as text. Your batch file lists, per program, the page's rows (`rows`, in order, so you can see what each text row is about), the converter's result as an outline (`outline`, where each text row shows as `TEXT [tN]`), and the text rows to translate (`text_rows`, each with its `key` tN and `text_id`). Turn each text row into one node, so the planner can count it, or say what it is.

Work only from the page's rows. Don't invent courses or numbers.

## How the converter reads the rows (so you know what is already there)

    h3/h4 heading   a section ("Lower-Division Courses", "Electives", "Comprehensive Requirement")
    h5/h6 heading   a group in it ("Mathematics"); its contents are needed (all), unless the
                    heading says a choice ("Plus one of the following courses:" = choose 1,
                    "Two of the following" = choose 2, "All of the following" = all)
    tr  CODE | title | credits     a course row; "ENVS 130B /LGST 130B" is one course (either code)
    tr  | Either these courses |   the course rows below it are one option ...
    tr  | or this course |         ... this row starts another option; the options are a choice of one
    tr  | OR |                     the rows before and after are alternatives
    p   "One of the following:"    a choice over the course rows right after it (already read)
    p   "... an additional course from the following options."   the same (already read)
    p / li  other words            text rows: yours to translate

A text row stands where it is in the outline: in a group (then it is one more thing needed), or inside a choice (then it is one more option).

## Node format

| Node | Meaning |
|---|---|
| `{"type": "course", "code": "CSE 101"}` | one course; codes as the catalog writes them: "CSE 101", "MATH 19A", "PHYS 5L" |
| `{"type": "all", "items": [...]}` | every item |
| `{"type": "choose", "count": N, "items": [...]}` | N of the items (an item may be an `all` group: "STAT 7 and STAT 7L" is one option) |
| `{"type": "units", "units": N, "items": [...]}` | at least N credits from the items |
| `{"type": "text", "text": "..."}` | a requirement that can't be counted; quote the catalog |
| `{"type": "note"}` | not a requirement: a remark, a policy, advice, a description of a course ("Students of every major must satisfy that major's DC requirement", "MUSC 101C is typically offered in the spring", "Lecture/lab combinations count as one course", "Minimum grade of C required"). The words move to the group's notes. |
| `{"type": "drop", "why": "..."}` | the row only repeats what the outline already shows (a heading the converter kept as words, "Students must take:", "Any course from the following list:" right above the courses, "The following courses should be taken alongside MUSC 30"). Say why in a few words. |

Shorthand items, allowed inside `choose`/`units`:

| Item | Meaning |
|---|---|
| `{"type": "any", "subject": "PSYC", "level": "upper", "except": ["PSYC 195"]}` | any course of the subject at that level (`lower` 1-99, `upper` 100-199) |
| `{"type": "range", "subject": "CSE", "from": 100, "to": 189, "except": ["CSE 115A"]}` | every course of that subject numbered in the range (letters after the number count by the number) |

Fields, allowed on `choose` or `units`:

| Field | Meaning |
|---|---|
| `"limits": [{"most": 2, "codes": [...]}]` | at most 2 of those courses count |
| `"limits": [{"least": 1, "codes": [...]}]` | at least 1 must be among them |
| `"min_units": 20` | the courses counted must add up to at least 20 credits (on a `choose`) |
| `"label"`, `"notes"` | a short name; a short quote of conditions |

Subject codes are the ones in course codes. The catalog's words sometimes use names ("history courses", "HAVC courses 60-69", "upper-division psychology courses"): write the code (HIS, HAVC, PSYC). The subject codes in use are in `/home/user/ucsb-prereq-map/data/ucsc/subject_names.json` (name -> code). Graduate courses (200 and up) can't be planned here: leave them out of lists (mention them in `notes`).

## Reading rules

1. A list item inside a choice that names a set of courses is an option set: "Any 5-credit or more CSE course with a number between 100 and 189, except for the DC courses CSE 115A and CSE 185E/CSE 185S" -> `range` CSE 100-189 except those codes. "Chinese: CHIN 100-199" -> `range`. "HAVC courses 60-69: Native Americas" -> `range` HAVC 60-69 with that label. "CSE 195 (if not used to satisfy the DC requirement)" -> the course, with the condition in `notes`.
2. A paragraph that states a count over a list kept elsewhere ("any approved elective", "courses selected in consultation with an adviser", "four additional courses in the region of concentration") with no list on the page -> `text` with the rule's words. Don't guess the list. If the page lists the courses (in rows below, or in another section the row names), you may build the node from those rows: then name them all.
3. "Four upper-division history courses" with no other limit -> `choose` 4 of `any` HIS upper. "One 5-credit upper-division history course" -> `choose` 1 of `any` HIS upper.
4. A thesis or project option written in words ("Thesis (two quarters: HIS 195A and HIS 195B)", "a senior thesis (POLI 195A, POLI 195B, POLI 195C)") -> the courses it names, as an `all`. If the words describe several ways to satisfy one requirement (seminar, thesis, exam), and the outline doesn't already make them a choice, give a `choose` 1 over the ways (a way with no course is `text`).
5. Grades, GPA, overlap and double-counting rules, "must be taken for a letter grade", advising remarks, scheduling ("offered every fall"), prerequisites of a course, "recommended", descriptions of what a course covers -> `note`.
6. "Students of every major must satisfy that major's upper-division DC requirement." -> `note`. The sentence that says how ("The DC requirement in X is satisfied by completing CSE 115A") is a requirement: give the course(s).
7. A row that repeats a choice whose rows the converter already read ("Students may choose from one of the following capstone courses ..." right above the courses, when the outline already shows CHOOSE 1 over them) -> `drop`, "the rows below already make this choice" — but only if the count is the same as what is already there; otherwise give the node with the right count over those rows' courses.
8. Steps and procedures (finding a sponsor, submitting a proposal, deadlines) -> `note`.

## Output

One JSON object, keyed by `text_id` (copy it exactly from `text_rows`): `{"<text_id>": {"node": {...}}, ...}`, written to the file you're told. Every text row in the batch gets an entry. Valid JSON, ASCII hyphens. Then run `python3 /home/user/ucsb-prereq-map/pipeline/campuses/ucsc/check_translations.py <your file>` and fix what it reports. Report in under 150 words: how many rows you made into structure, text, note and drop, and the 5 hardest calls (program + one line).
