# data

Inputs and in-between results of the [pipeline](../pipeline). The website itself loads from `site/data/`, not from here.

## UCSB (this folder)

- **Downloaded from the catalog:** `raw_courses.json`, `raw_programs.json`, `catalog_prereqs.json`
- **Parsed prerequisites:** `prereqs.json`
- **Typed in by hand:** `overrides.json`, `program_overrides.json`, `offering_overrides.json`, `ap_credit.json`
- **Requirements for each program:** `majors/`

## Other campuses (`<campus>/`)

Each campus folder (`ucb`, `ucd`, `uci`, `ucla`, `ucm`, `ucr`, `ucsc`, `ucsd`) has its extracted courses (`raw_courses.json`), parsed prerequisites (`prereqs.json`), program files (`programs/`) and AP chart (`ap_credit.json`). Most also have a translation guide (`TRANSLATE.md`), the translated requirement rows, and hand fixes from the audits (`section_choices.json`). The catalog downloads go in `<campus>/raw/`, which git ignores.

- `ge/`: general education rules (`<campus>_rules.json`) and course areas for UCSB and Davis.
