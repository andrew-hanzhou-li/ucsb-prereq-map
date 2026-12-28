# Translating UC Berkeley's prose major rules

Most of each Berkeley program comes from the catalog as structured lists. Some rules are only words ("Complete at least 16 units from the following: COMPSCI 152, 160, …", "Please select your courses from the following options: CHEM 1A and 1AL OR CHEM 4A …"). Each such rule is in the batch file you're given (`rule_id`, `major`, `section`, `title`, `page`, `text`). Turn each into one requirement node, so the planner can count it.

Work only from the rule's text (and the program page, if you need context). Don't invent courses or numbers.

Keep every course the rule names, also one that is no longer in the current course list (retired): a student who took it before still has it. The converter marks it inactive, and Auto-fill doesn't plan it. A course the rule excludes ("not X", "excluding X", "X will not be accepted", a list under "Exclusions") is never an option. `pipeline/campuses/ucb/check_translations.py` lists retired codes a rule's words name that its node lacks.

## Node format

| Node | Meaning |
|---|---|
| `{"type": "course", "code": "COMPSCI 61B"}` | one course; Berkeley codes as the catalog writes them, one space before the number: "COMPSCI 61B", "MATH 51", "ELENG 16A", "DATA C100" |
| `{"type": "all", "items": [...]}` | every item |
| `{"type": "choose", "count": N, "items": [...]}` | N of the items (an item may be an `all` group: "CHEM 1A and 1AL" is one option) |
| `{"type": "units", "units": N, "items": [...]}` | at least N units from the items |
| `{"type": "text", "text": "…"}` | a rule that can't be counted; quote the catalog |

Shorthand items, allowed inside `choose`/`units`:

| Item | Meaning |
|---|---|
| `{"type": "range", "subject": "COMPSCI", "from": 100, "to": 194, "except": ["COMPSCI 197"]}` | every course of that subject numbered in the range (letters around the number, C100 or H195A, count by their number) |
| `{"type": "any", "subject": "ELENG", "level": "upper", "except": [...]}` | any course of the subject at that level (`lower` 1–99, `upper` 100–199) |

Limits, allowed on a `choose` or `units` node:

| Field | Meaning |
|---|---|
| `"limits": [{"most": 2, "codes": [...]}]` | at most 2 of those courses count |
| `"limits": [{"least": 1, "codes": [...]}]` | at least 1 must be among them |
| `"limits": [{"most": 8, "codes": [...], "units": true}]` | the number is units, not courses |
| `"min_units": 20` | the courses counted must add up to at least 20 units (on a `choose`) |

Subject codes are the ones in course codes ("COMPSCI", "ELENG", "MCELLBI", "INTEGBI", "CHMENG"). The catalog's words sometimes use names ("Chemical Engineering 143", "Anthropology 1", "Chem 12B"); write the code. "EL ENG" is "ELENG", "CHM ENG" is "CHMENG", "COMP SCI" is "COMPSCI". Graduate courses (200 and up) can't be planned by undergraduates on this site: leave them out of lists (mention them in `notes`).

## Reading rules

1. "Complete at least 3 of: - Any 3+ unit AFRICAM 100-196 course" -> `choose 3` of a `range` AFRICAM 100–196.
2. "Complete at least 16 units from the following: - COMPSCI 152, 160, 161 - ELENG C128, 130" -> `units 16` of those courses.
3. "Please select your courses from the following options: CHEM 1A and CHEM 1AL OR CHEM 4A AND CHEM 3A and CHEM 3AL OR CHEM 12A" -> `all` of [`choose 1` of [`all` [CHEM 1A, CHEM 1AL], CHEM 4A], `choose 1` of [`all` [CHEM 3A, CHEM 3AL], CHEM 12A]]. OR binds tighter than the AND between groups, as the catalog lays them out.
4. A list the catalog keeps elsewhere ("from the list provided by the instructor", "any course that satisfies the Arts & Literature Breadth Requirement", "an approved technical elective") -> a `text` node with the rule's words. Don't guess the list.
5. Honors, advising notes, policies (grades, GPA, overlap with minors) and anything optional -> `{"type": "text", "text": "…", "optional": true}`.
6. A language or proficiency rule ("Level 4 or higher of a Romance language") -> `text`.
7. "No more than two courses may be taken from the same department" and similar -> count what can be counted and add `limits` where the courses are named; otherwise put the rule in `notes`.
8. Each node may carry `"label"` (the rule's `title`) and `"notes"` (a short quote of conditions).

## Output

One JSON object, keyed by `rule_id`: `{"<rule_id>": {"major": "...", "title": "...", "node": {...}}, ...}`, written to the file you're told. Every rule in the batch gets an entry. Valid JSON, ASCII hyphens. Report: how many rules you translated as structure vs text, and the 5 hardest calls (rule id + one line).
