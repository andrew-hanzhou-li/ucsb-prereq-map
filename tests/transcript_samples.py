"""Made-up transcripts in each campus's layout, for test_site.py (no real student data;
layouts from registrar samples and student tools, see docs/PLAN-all-uc.md, "Transcript readers")."""
BERKELEY = """Academic Summary
Student Profile
Name Oski Bear
Cumulative GPA 3.500
Enrollment
Undergraduate Transfer Credit Transfer Credit Report
Exam/Other Credits Units
Advanced Placement (AP) 21.200
Total Exam Units: 21.200
Fall 2024
Class Title Un. Gr. Pts.
COMPSCI 61A The Structure and Interpretation of Computer
Programs 4.0 A- 14.8
XPOLSCI 1 Introduction to American Politics 4.0 P 0.0
DATA C8 Foundations of Data Science 4.0 B+ 13.2
Summer 2025
MATH 10A (Session A) Methods of Mathematics: Calculus, Statistics, and Combinatorics 4.0 A 16.0
Fall 2025
Class Title Un. Gr. Pts.
COMPSCI 61B Data Structures 4.0 — 0.0
PHYSICS 7A Physics for Scientists and Engineers 4.0 W 0.0
"""
BERKELEY_WANT = [["COMPSCI 61A", "A-", 4, True, "Fall 2024"], ["XPOLSCI 1", "P", 4, True, "Fall 2024"],
                 ["DATA C8", "B+", 4, True, "Fall 2024"], ["MATH 10A", "A", 4, True, "Summer 2025"],
                 ["COMPSCI 61B", "IP", 4, True, "Fall 2025"], ["PHYSICS 7A", "IP", 4, False, "Fall 2025"]]

DAVIS = """UNDERGRADUATE ACADEMIC RECORD
TRANSFER CREDIT:
AP ADVANCED PLACEMENT 0524
ADVANCED PLACEMENT EXAM 32.00
TOTAL TRANSFER UNITS ALLOWED: 32.00
INSTITUTION CREDIT:
FALL QUARTER 2024
ECS 032A INTRO TO PROGRAMMING A+ 4.00 16.00
MAT 021A CALCULUS A- 4.00 14.80
UWP 001 INTRO TO ACADEMIC LIT P* 4.00 .00
COMPL ATTM PSSD GPTS GPA
TERM: 12.00 8.00 8.00 30.80 3.850
UC CUM: 12.00 8.00 8.00 30.80 3.850
DEAN'S LIST, LETTERS & SCIENCE
WINTER QUARTER 2025
ECS 036A PROGRAMMING B+ 4.00 13.20
UNIT REDUCTION PER CATALOG.
MAT 021B CALCULUS I 4.00 .00
SPRING QUARTER 2025
WORK IN PROGRESS:
ECS 036B SOFTWARE DEVEL & OBJ-ORIENT 4.00
ECS 020 DISCRETE MATH FOR CS 4.00
IN PROGRESS CREDITS: 8.00
"""
DAVIS_WANT = [["ECS 032A", "A+", 4, True, "Fall 2024"], ["MAT 021A", "A-", 4, True, "Fall 2024"],
              ["UWP 001", "P", 4, True, "Fall 2024"], ["ECS 036A", "B+", 4, True, "Winter 2025"],
              ["MAT 021B", "IP", 4, True, "Winter 2025"], ["ECS 036B", "IP", 4, True, "Spring 2025"],
              ["ECS 020", "IP", 4, True, "Spring 2025"]]

IRVINE_HTML = """<html><head><title>Unofficial Transcript</title><script>document.title='x'</script></head><body>
<div id="chrono-view"><table class="lineItems">
<tr class="title"><td colspan="7">2024 Fall Quarter</td></tr>
<tr><th></th><th>Course Title</th><th>Dept</th><th>Num</th><th>Units</th><th>Grade</th><th>Grade Points</th></tr>
<tr class="grades"><td></td><td>INTRO TO PROGRAMMING</td><td>I&amp;C SCI</td><td>31</td><td>4.0</td><td>A</td><td>16.0</td></tr>
<tr class="grades"><td></td><td>CALCULUS</td><td>MATH</td><td>2A</td><td>4.0</td><td>P</td><td>0.0</td></tr>
<tr class="grades"><td></td><td>CRITICAL READING&amp;RHET WRITING</td><td>WRITING</td><td>30</td><td>4.0</td><td>B+</td><td>13.2</td></tr>
<tr class="title"><td colspan="7">2025 Winter Quarter</td></tr>
<tr class="grades"><td></td><td>PROGRAMMING IN C/C++</td><td>I&amp;C SCI</td><td>32</td><td>4.0</td><td></td><td></td></tr>
<tr class="grades"><td></td><td>CALCULUS</td><td>MATH</td><td>2B</td><td>4.0</td><td>W</td><td></td></tr>
</table></div>
<div id="school-view"><table class="lineItems"><tr><td>AP CALCULUS BC (Score 5, Units 8.0)</td><td>06/24</td></tr></table></div>
</body></html>"""
IRVINE_WANT = [["I&C SCI 31", "A", 4, True, "Fall 2024"], ["MATH 2A", "P", 4, True, "Fall 2024"],
               ["WRITING 30", "B+", 4, True, "Fall 2024"], ["I&C SCI 32", "IP", 4, True, "Winter 2025"],
               ["MATH 2B", "IP", 4, False, "Winter 2025"]]

RIVERSIDE = """Unofficial Transcript
TRANSFER CREDIT ACCEPTED BY INSTITUTION
Fall 2024: Riverside City College
Subject Course Title Grade Credit Hours Quality Points R
MATH 009A First Year Calculus TA 4.000 0.00
INSTITUTION CREDIT
Term: Fall Quarter 2024
College: Bourns College of Engineering
Major: Computer Science
Student Type: First Year
Academic Standing: Good Standing
Subject Course Level Title Grade Credit Hours Quality Points R
CS 010A UG C++ Programming I A 4.000 16.00
MATH 9B UG First Year Calculus B+ 4.000 13.20
Term Totals (Undergraduate)
Current Term: 8.000 8.000 8.000 8.000 29.20 3.650
Cumulative: 8.000 8.000 8.000 8.000 29.20 3.650
Term: Winter Quarter 2025
CS 010B UG C++ Programming II W 4.000 0.00
COURSES IN PROGRESS
Term: Spring Quarter 2025
CS 010B UG C++ Programming II 4.000
CS 111 UG Discrete Structures 4.000
"""
RIVERSIDE_WANT = [["MATH 009A", None, 4, True, None], ["CS 010A", "A", 4, True, "Fall 2024"],
                  ["MATH 009B", "B+", 4, True, "Fall 2024"], ["CS 010B", "IP", 4, False, "Winter 2025"],
                  ["CS 010B", "IP", 4, True, "Spring 2025"], ["CS 111", "IP", 4, True, "Spring 2025"]]

SANTA_CRUZ = """Beginning of Undergraduate Record
Test Credits
Transfer Totals: 20.00
2024 Fall Quarter
Plan: Computer Science B.S.
Subject Number Title Attempted Earned Grade Points
CSE 20 Beginning Programming in Python 5.00 5.00 A 20.00
MATH 19A Calculus for Science, Engineering, and Mathematics 5.00 5.00 P 0.00
AM 10 Mathematical Methods for Engineers I 5.00 0.00 NP 0.00
Term GPA: 4.00
2025 Winter Quarter
CSE 30 Programming Abstractions in Python 5.00 5.00 A- 18.50
CSE 101 Introduction to Data Structures and Algorithms 5.00 0.00 W 0.00
2025 Spring Quarter
CSE 101 Introduction to Data Structures and Algorithms 5.00
Non-Course Milestones
"""
SANTA_CRUZ_WANT = [["CSE 20", "A", 5, True, "Fall 2024"], ["MATH 19A", "P", 5, True, "Fall 2024"],
                   ["AM 10", "NP", 5, True, "Fall 2024"], ["CSE 30", "A-", 5, True, "Winter 2025"],
                   ["CSE 101", "IP", 5, False, "Winter 2025"], ["CSE 101", "IP", 5, True, "Spring 2025"]]

MERCED = """UC Merced Unofficial Transcript
This is NOT an official transcript. Courses that are in progress appear at the bottom of this transcript.
Institution Credit Transcript Totals Courses in Progress
Transcript Data
STUDENT INFORMATION
***Transcript type:WEB is NOT Official ***
INSTITUTION CREDIT -Top-
Term: Fall Semester 2024
College: School of Engineering
Major: Computer Science & Engineering
Student Type: First Year
Academic Standing: Good Standing
Subject Course Campus Level Title Grade Credit Quality Start R CEU
Hours Points and Contact
End Hours
Dates
CSE 030 Main UG Introduction to Programming A 4.000 16.00 I
MATH 021 Main UG Calculus I for Physical B+ 4.000 13.20 I
Sciences and Engineering
PHYS 008 Main UG Introductory Physics I for S 4.000 0.00
Physical Sciences
Term Totals (Undergraduate)
Attempt Passed Earned GPA Quality GPA
Hours Hours Hours Hours Points
Current Term: 12.000 12.000 12.000 8.000 29.20 3.650
Cumulative: 12.000 12.000 12.000 8.000 29.20 3.650
TRANSCRIPT TOTALS (UNDERGRADUATE) -Top-
Total Institution: 12.000 12.000 12.000 8.000 29.20 3.650
COURSES IN PROGRESS -Top-
Term: Spring Semester 2025
Subject Course Campus Level Title Credit Hours Start and End Dates
CSE 031 Main UG Computer Organization and Assembly 4.000
MATH 022 Main UG Calculus II for Physical Sciences 4.000
RELEASE: 8.7.1
"""
MERCED_WANT = [["CSE 030", "A", 4, True, "Fall 2024"], ["MATH 021", "B+", 4, True, "Fall 2024"],
               ["PHYS 008", "P", 4, True, "Fall 2024"], ["CSE 031", "IP", 4, True, "Spring 2025"],
               ["MATH 022", "IP", 4, True, "Spring 2025"]]
