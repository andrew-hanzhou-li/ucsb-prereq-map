# Translating UC Davis's text rows in major requirements

Davis's catalog shows each program's requirements as tables of rows. A converter (`pipeline/campuses/ucd/build_majors.py`) reads the rows it understands: sections, groups, courses, "Choose one:", "Choose 8 units:", "or" rows, series. Rows of words it can't read are left as text. Your batch file lists, per program, the whole page (`rows`, in order, so you can see what each text row is about) and the text rows to translate (`text_rows`, each with its `text_id`). Turn each text row into one node, so the planner can count it, or say what it is.

Work only from the page's rows. Don't invent courses or numbers.

## How the converter reads the rows (so you know what is already there)

    areaheader     a section ("Preparatory Subject Matter")
    areasubheader  a group in it ("Mathematics"); its rows are needed (all)
    "Choose one:" / "Choose two:" / "Choose 8 units:" / "Choose a series:"
                   a choice over the indented rows right below it (already read)
    "or X"         X is another way to take the row above (already read)
    "OR"           between rows: alternatives (already read)
    "&" in a code  courses taken together (already read)
    a short line with no period ("Statistics", "(a)", "Area 4:")
                   a heading for the rows below it (already read)

A text row stands where it is: in a group (then it is one more thing needed) or inside a choice (then it is one more option).

## Node format

| Node | Meaning |
|---|---|
| `{"type": "course", "code": "ECS 036A"}` | one course; Davis codes as the catalog writes them, zero-padded: "ECS 036A", "MAT 021A", "CHE 002B", "UWP 101" |
| `{"type": "all", "items": [...]}` | every item |
| `{"type": "choose", "count": N, "items": [...]}` | N of the items (an item may be an `all` group: "CHE 008A & CHE 008B" is one option) |
| `{"type": "units", "units": N, "items": [...]}` | at least N units from the items |
| `{"type": "text", "text": "..."}` | a rule that can't be counted; quote the catalog |
| `{"type": "note"}` | not a requirement: a remark, a policy, advice ("All restricted electives must be taken for a letter grade", "Plan in advance to include the required course prerequisites"). The words move to the group's notes. |
| `{"type": "drop", "why": "..."}` | the row only repeats what the rows around it already say (a heading the converter missed, "See below.", a row that restates the choice just above it). Say why in a few words. |

Shorthand items, allowed inside `choose`/`units`:

| Item | Meaning |
|---|---|
| `{"type": "any", "subject": "PSC", "level": "upper", "except": ["PSC 197T"]}` | any course of the subject at that level (`lower` 1-99, `upper` 100-199) |
| `{"type": "range", "subject": "MAT", "from": 111, "to": 185}` | every course of that subject numbered in the range (letters after the number count by the number) |

Fields, allowed on `choose` or `units`:

| Field | Meaning |
|---|---|
| `"limits": [{"most": 2, "codes": [...]}]` | at most 2 of those courses count |
| `"limits": [{"least": 1, "codes": [...]}]` | at least 1 must be among them |
| `"min_units": 20` | the courses counted must add up to at least 20 units (on a `choose`) |
| `"label"`, `"notes"` | a short name; a short quote of conditions |

Subject codes are the ones in course codes. The catalog's words sometimes use names ("Psychology (PSC) courses", "upper division Economics courses"): write the code (PSC, ECN). Graduate courses (200 and up) can't be planned here: leave them out of lists (mention them in `notes`).

## Reading rules

1. "Choose 4 units from MUS 121 or MUS 122 :" -> `units 4` of [MUS 121, MUS 122].
2. "Choose EVE 180A or ENT 180A & EVE 180B or ENT 180B :" -> `all` of [`choose 1` [EVE 180A, ENT 180A], `choose 1` [EVE 180B, ENT 180B]].
3. "Any upper division Psychology (PSC) course(s), except PSC 197T" -> `choose 1` of `any` PSC upper, except PSC 197T. If the row says how many ("Choose any five upper division courses ..."), use that count.
4. "Choose a minimum of seven courses, including at least one MAT or STA course, from the list below" with no list on the page, or a list kept elsewhere ("any approved elective", "courses selected in consultation with an advisor", "with approval of the Faculty Advisor") -> `text` with the rule's words. Don't guess the list. If the page lists the courses (in rows below, or in another section the row names), you may build the node from those rows: then name them all.
5. "Passing the Upper Division Composition Exam." inside a choice of courses -> `text` (an option that is not a course).
6. Grades, GPA, overlap and double-counting rules, "must be taken for a letter grade", advising remarks, "Recommended" -> `note`. A GPA minimum is a note.
7. "OR the equivalent", "Equivalent MATLAB knowledge" as an option -> `text`.
8. A row that names a subject as an option inside a choice ("Chemistry (CHE) courses.", "Animal Genetics (ANG) courses.") -> `any` of that subject, at the level the choice is about (upper if the section is upper division or depth subject matter; otherwise leave `level` out).
9. A row that repeats a choice whose rows the converter already read (e.g. "Choose one from Group B:" right before the "Group B" rows, or "Choose one track:" before the tracks) -> `drop`, "the rows below already make this choice" — but only if the count is the same as what is already there; otherwise give the node with the right count over those rows' courses.

## Output

One JSON object, keyed by `text_id` (copy it exactly): `{"<text_id>": {"node": {...}}, ...}`, written to the file you're told. Every text row in the batch gets an entry. Valid JSON, ASCII hyphens. Report in under 150 words: how many rows you made into structure, text, note and drop, and the 5 hardest calls (text_id's last part + one line).
