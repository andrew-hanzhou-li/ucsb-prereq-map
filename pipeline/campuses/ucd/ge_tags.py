"""
ge_tags.py: the general education areas of each UC Davis course, from the
catalog pages already saved (data/ucd/raw/courses/, fetch.py).

Each course block has a line such as
    General Education: Arts & Humanities (AH) or Social Sciences (SS);
                       World Cultures (WC); Writing Experience (WE).
The codes in brackets are the areas. "AH or SS" means the course counts for
one of the two (the planner chooses), so both are kept.

    python3 pipeline/campuses/ucd/ge_tags.py

Writes data/ge/ucd_courses.json ({"courses": {"ECS 036A": ["QL", "SE"], ...}}),
which pipeline/build_ge.py reads.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import RAW_DIR, course_from_block, labelled_lines   # noqa: E402

OUTPUT = os.path.join("data", "ge", "ucd_courses.json")


def main():
    courses = {}
    for name in sorted(os.listdir(RAW_DIR)):
        with open(os.path.join(RAW_DIR, name), encoding="utf-8") as f:
            page = f.read()
        for block in page.split('<div class="courseblock">')[1:]:
            course = course_from_block(block, name[:-len(".html")])
            if course is None or course["_ended"]:
                continue
            text = labelled_lines(block).get("General Education", "")
            areas = sorted(set(re.findall(r"\(([A-Z]{2,4})\)", text)))
            if areas:
                courses[course["code"]] = areas
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "w") as f:
        json.dump({"source": "catalog.ucdavis.edu course pages", "courses": dict(sorted(courses.items()))}, f, indent=0)
    print("%d courses have a GE area" % len(courses))


if __name__ == "__main__":
    main()
