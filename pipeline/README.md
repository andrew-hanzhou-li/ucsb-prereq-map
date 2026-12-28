# pipeline

Python scripts that download each UC campus's catalog and build the data the website loads. Run them from the repo root. The main [README](../README.md) explains the stages, and `All-UCPlanner.md` gives the rebuild commands for each campus.

## Shared scripts (this folder)

- **Build the site's data:** `build_graph.py --campus <c>` writes one graph per program to `site/data/<c>/` and then runs `build_reqindex.py`, which writes the indexes the Explore features use (`requirements.json` and `site/data/campuses.json`).
- **Courses with several codes:** `same_courses.py` finds the codes of one course (cross-listed in the catalog, or printed by several departments with one title and one description, or from before a department's new name) for `build_graph.py`, which writes them into the site's `same_as`.
- **Credit, GE and past grades:** `build_credit.py --campus <c>` (AP charts), `build_ge.py` (general education), and `fetch_past_grades.py` with `build_past_grades.py` (UCSB and Irvine).
- **Check converters:** `check_converters.py --only <campus>` reruns every campus's converter on a copy and fails if a campus not named changes. Converter code that several campuses share is in `convert/`.
- **Score a prerequisite reader:** `measure.py --campus <c>` scores it on `tests/<c>_labels.json`, using the label notation in `notation.py`.
- **Site extras:** `build_single.py` (the UCSB one-file copy) and `build_preview.py` (the link preview image).

## UCSB

UCSB was the first campus, so its scripts are in this folder rather than in `campuses/`:

- **Download:** `fetch.py`, `fetch_programs.py`, `fetch_ge_ucsb.py`
- **Parse prerequisites:** `parser.py`, `subjects.py`, `build_prereqs.py`
- **Translate requirements:** `build_majors.py`, checked by eye with `show_major.py`

## Other campuses

Each other campus has its own folder in `campuses/<id>/` (`ucb`, `ucd`, `uci`, `ucla`, `ucm`, `ucr`, `ucsc`, `ucsd`). Each folder has a fetcher or text extractor, a prerequisite reader (`build_prereqs.py`) and a program converter (`build_majors.py`), plus whatever else that catalog needs, such as class schedule fetchers, a PDF text reader at Riverside, and translation and fix checks. UC San Diego, for example:

```
python pipeline/campuses/ucsd/fetch.py            # about 86 pages, one a second; skips pages already saved
python pipeline/campuses/ucsd/extract.py
python pipeline/campuses/ucsd/build_prereqs.py
python pipeline/campuses/ucsd/build_departments.py
python pipeline/build_graph.py --campus ucsd
python pipeline/measure.py --campus ucsd --quiet  # reader accuracy on tests/ucsd_labels.json
```
