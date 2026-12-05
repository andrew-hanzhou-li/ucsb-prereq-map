"""
pipeline/convert/: code that several campus converters (build_majors.py)
share. Rule: a campus's own rules stay in its own converter; only code that
two or more campuses use goes here. After any change here, run

    python3 pipeline/check_converters.py

and check that only the campuses you meant to change differ.

    edits.py      hand fixes in the "edits" format (Berkeley, Davis, Santa
                  Cruz, Riverside, Irvine, Merced)
    rows.py       course nodes, retired codes and successors, replace/remove
                  hand fixes, translated rows of words (Davis, Santa Cruz,
                  Riverside, Irvine, Merced)
    prose.py      codes from prose translations: aliases, ranges, twins, unit
                  caps (Riverside, Santa Cruz, Irvine, Merced)
    shorthand.py  shorthand lists expanded into courses (UCSD, UCLA)
"""
