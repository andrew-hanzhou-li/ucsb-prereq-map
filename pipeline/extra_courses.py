"""UCSB's course list: raw_courses.json (fetch.py) plus data/extra_courses.json,
courses that programs require but that the catalog's course search leaves out
(the advanced lessons of four B.M. emphases). A course that a later fetch
brings is taken from the fetch."""
import json
import os


def with_extra_courses(courses, path=os.path.join("data", "extra_courses.json")):
    """The fetched courses, and after them the extra ones they lack."""
    with open(path, encoding="utf-8") as f:
        extra = json.load(f)["courses"]
    have = {c["code"] for c in courses}
    return courses + [c for c in extra if c["code"] not in have]
