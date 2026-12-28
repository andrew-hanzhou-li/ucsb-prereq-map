# tests

Run from the repo root. On Windows, set `PYTHONUTF8=1` first (`test_graph.py` needs it).

- `test_graph.py`: data checks over every program's graph on all nine campuses, and checks that the index, GE and past-grade files are current. Run with `py tests/test_graph.py`.
- `test_parser.py`: checks for UCSB's prerequisite parser and notation, plus a floor on its score against `test_labels.json`.
- `test_ucsd.py`, `test_ucd.py`, `test_ucsc.py`, `test_ucr.py`, `test_uci.py`, `test_ucm.py`: each campus's prerequisite reader on catalog lines whose reading once went wrong. All but `test_ucsd.py` also hold a floor on the reader's score.
- `test_pipeline.py`: checks for `build_majors.py`, `fetch.py`, `build_credit.py`, `same_courses.py` (which codes are one course, which can be repeated) and the shared converter code on made-up data.
- `test_site.py`: browser tests with Playwright. Serve `site/` first, then run `py tests/test_site.py 8765`. Add part names to run only some of them, for example `py tests/test_site.py 8765 map ap`.
- `transcript_samples.py`: made-up transcripts in each campus's layout, for the transcript reader tests.
- `live_check.py`: run after each deploy. It opens a major on every campus of the live site and checks that the map draws with no script error.
- `test_labels.json` (UCSB, 450 courses) and `<campus>_labels.json`: labeled courses that `pipeline/measure.py` scores each reader against. The labels were made with AI help.
