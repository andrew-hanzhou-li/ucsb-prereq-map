/*
  transcript.js: read a student's transcript into the plan, entirely in the browser.

  Privacy: the file is read by JavaScript on the student's own computer
  (FileReader, then pdf.js for a PDF). It is never uploaded; there's no
  server to upload it to. It isn't stored either: only the courses and
  grades the student approves go into their plan (localStorage).

  pdf.js (Mozilla's PDF reader) is loaded from cdnjs the first time a PDF
  is opened. That downloads the library's code; nothing about the file is
  sent. Without internet (say, the one-file copy offline), pasting the
  transcript's text works the same way. See loadPdfJs for how the download
  is checked.

  How GOLD's "Unofficial Transcript - Printable Version" is laid out
  -----------------------------------------------------------------
    Fall 2018
    Course                     Grade EnrlCd Att Comp GPA  Points Additional Info
                                            Unit Unit Unit
    HIST 202 -HISTORICAL       A     27201  4.0  4.0  4.0 16.00
    METHODS
    HIST 295LA-WORKSHOP        A     60137  1.0  1.0  1.0  4.00
    LATIN AM
    Quarter Total (Grad)       GPA 4.00     13.0 13.0 13.0 52.00

  Things that matter for reading it:
    - Long titles wrap onto a second line, and the grade and numbers sit
      halfway between the two lines. In a PDF those are three separate lines
      of text, so a course is read as its first line plus every line after
      it, up to the next course, term or total.
    - A course starts with its subject and number, then a dash and the
      title: "HIST 202 -HISTORICAL", "HIST 295LA-WORKSHOP", "RG ST 251B -REL".
      Old subject codes no longer in the catalog still count.
    - The grade comes right before the 5-digit enrollment code (EnrlCd); the
      units are the first number after it (Att Unit). A course in progress
      has no grade yet.
    - Grades: A+ … F, P, NP; S and U (graduate Satisfactory/Unsatisfactory,
      read as P and NP); I (Incomplete, read as In Progress); W (Withdrawn)
      and courses marked "No Credit" are listed but left unticked.
  Pasted text (copied from GOLD's page) usually has each row on one line;
  the same rules read it.

  How UC San Diego's "Academic History" (TritonLink) is laid out
  ---------------------------------------------------------------
  (From a student-posted copy, printed to PDF; terms come newest first.)
    Term: Fall Qtr 2024
    Subject  Course  Course Title                    Units  Grade  Points  Repeat
    CHIN     10AN    First-Year Chinese I            5.00   A-     18.50
    DSC      180A    Data Science Project I          4.00   A      16.00
             Term Credits Passed: 9.00   Term GPA: 3.833
    ...
    Transfer Courses
    Subject Course Course Title        Units Grade Term Level UCSD Approx
    AP      BI3    Biology             8.00  P     SP19 LD    BILD 10
                   Advanced Placement Credit
    CISC    2      Fundamentals of Comp Sci I 6.00 A WI21 LD  CSE 8A
  Things that matter:
    - The columns after the title are units, grade (blank while in
      progress) and grade points, so they're read by position: "Chinese I"
      ends in a word that looks like a grade.
    - The term lines, the "Term Credits Passed / GPA / Honors / Academic
      Status" lines, "page 1 of 3" and the watermark letters a PDF scatters
      through the text all end a course and are skipped.
    - Transfer and AP courses count as credit for their UCSD equivalent
      (the last column), not as courses in a quarter. A row whose equivalent
      isn't a UCSD course (BILD APC, "no credit") is listed but unticked.

  The other six campuses (Berkeley's Academic Summary, Davis, Irvine's
  StudentAccess page, Riverside's and Merced's Banner transcripts, Santa
  Cruz's PeopleSoft one) are read by STOP_LINES and readLayoutCourse below;
  docs/PLAN-all-uc.md ("Transcript readers") says where each layout comes
  from and how sure it is.

  Everything read is shown in a table to check and correct before it's used.
*/

/*
  pdf.js 4.10.38. Versions before 4.2.67 let a crafted PDF run JavaScript
  (CVE-2024-4367). Each file's SHA-384 hash is fixed here: if cdnjs ever
  served something else, the browser refuses it (Subresource Integrity).
  To upgrade: change the version, download both files, and put in their
  new hashes (openssl dgst -sha384 -binary FILE | openssl base64 -A).
*/
const PDFJS = {
  main: "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.10.38/pdf.min.mjs",
  mainHash: "sha384-+0ti2moQlmLN7WZHE2RHIf5lV8hHxhxEalN0il3YZceG26fUPyOkR0hp9daxk1i7",
  worker: "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.10.38/pdf.worker.min.mjs",
  workerHash: "sha384-ToeVvShCxKc6CEvhHeMt0Q8A06pSPDbAlngO9nokrDmh914gk/pYd0N7D0a4Lz2o",
};
const GRADE_WORDS = ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-", "F", "P", "NP", "IP"];
// Grades on a transcript that the plan stores differently.
const GRADE_ALIASES = { S: "P", U: "NP", I: "IP", DR: "IP", NR: "IP" };
const TRANSCRIPT_GRADES = GRADE_WORDS.concat(Object.keys(GRADE_ALIASES), ["W"]);

const transcriptEl = {
  box: document.getElementById("transcript"),
  open: document.getElementById("plan-import"),
  file: document.getElementById("transcript-file"),
  text: document.getElementById("transcript-text"),
  read: document.getElementById("transcript-read"),
  status: document.getElementById("transcript-status"),
  review: document.getElementById("transcript-review"),
  apply: document.getElementById("transcript-apply"),
};

let transcriptRows = [];     // what was read: { code, title, term, units, grade, use }

// ===========================================================================
// 1. Getting the text
// ===========================================================================

/*
  pdf.js 4 comes only as a JavaScript module, and a module loaded with
  import() can't carry an integrity hash. So each file is downloaded with
  fetch(), which does check one, and then run from a local copy in memory
  (a "blob:" address). The main file sets window.pdfjsLib; the worker (the
  part that reads the PDF in the background) is pointed at its own copy.
*/
async function checkedCopy(url, hash) {
  const response = await fetch(url, { integrity: hash, mode: "cors", credentials: "omit" });
  if (!response.ok) throw new Error("pdf.js didn't load (" + response.status + ")");
  return URL.createObjectURL(new Blob([await response.text()], { type: "text/javascript" }));
}

let pdfJsLoading = null;
function loadPdfJs() {
  if (!pdfJsLoading) {
    pdfJsLoading = (async function () {
      const main = await checkedCopy(PDFJS.main, PDFJS.mainHash);
      await import(main);
      window.pdfjsLib.GlobalWorkerOptions.workerSrc = await checkedCopy(PDFJS.worker, PDFJS.workerHash);
      return window.pdfjsLib;
    })();
    pdfJsLoading.catch(function () { pdfJsLoading = null; });     // let a later try start over
  }
  return pdfJsLoading;
}

/*
  A PDF stores text as separate pieces placed on the page, not as lines.
  To get lines back, pieces at the same height (y) are joined left to right.
*/
// onPage(done, total), if given, hears after each page (the Read button's bar).
async function pdfText(file, onPage) {
  const pdfjs = await loadPdfJs();
  // isEvalSupported: false: never build code from what's in the PDF (the
  // CVE above came through that path; it's off as a second guard).
  const pdf = await pdfjs.getDocument({ data: await file.arrayBuffer(), isEvalSupported: false }).promise;
  const lines = [];
  for (let n = 1; n <= pdf.numPages; n++) {
    const page = await pdf.getPage(n);
    const content = await page.getTextContent();
    if (onPage) onPage(n, pdf.numPages);
    // UCLA's transcript is printed in two columns: read the left one down
    // the page, then the right one, so a line never mixes two terms.
    // "auto" (Davis prints two columns; the other campuses one): two when
    // most lines have text on both sides of the middle and almost none run
    // across it.
    const asked = (campusDetails().transcript || {}).columns;
    const middle = page.getViewport({ scale: 1 }).width / 2;
    const columns = asked === 2 ? 2 : asked === "auto" && twoColumns(content.items, middle) ? 2 : 1;
    for (let column = 0; column < columns; column++) {
      const rows = {};
      for (const item of content.items) {
        if (!item.str.trim()) continue;
        if (columns === 2 && (item.transform[4] < middle) !== (column === 0)) continue;
        const y = Math.round(item.transform[5] / 2) * 2;     // within 2 points counts as the same line
        (rows[y] = rows[y] || []).push({ x: item.transform[4], text: item.str });
      }
      Object.keys(rows).map(Number).sort((a, b) => b - a).forEach(function (y) {
        lines.push(rows[y].sort((a, b) => a.x - b.x).map(p => p.text).join(" "));
      });
    }
  }
  return lines.join("\n");
}

// Is this page printed in two columns? Lines are grouped as in pdfText.
function twoColumns(items, middle) {
  const rows = {};
  for (const item of items) {
    if (!item.str.trim()) continue;
    const y = Math.round(item.transform[5] / 2) * 2;
    (rows[y] = rows[y] || []).push(item);
  }
  let both = 0, across = 0;
  for (const row of Object.values(rows)) {
    if (row.some(i => i.transform[4] < middle - 4 && i.transform[4] + (i.width || 0) > middle + 4)) across += 1;
    else if (row.some(i => i.transform[4] < middle) && row.some(i => i.transform[4] >= middle)) both += 1;
  }
  return both >= 5 && across <= both / 10;
}

/*
  A web page saved from the student system (Irvine's StudentAccess, Santa
  Cruz's "Viewable Transcript (HTML)"), as text: each table row on its own
  line, its cells apart. Read with the browser's own HTML reader; nothing
  in the page is run or loaded (scripts and pictures stay off in a
  DOMParser document).
*/
function htmlText(html) {
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll("script, style, noscript").forEach(e => e.remove());
  doc.querySelectorAll("td, th").forEach(e => e.append(doc.createTextNode("  ")));
  doc.querySelectorAll("tr, p, div, li, br, h1, h2, h3, h4, h5, h6, table, caption").forEach(e => e.append(doc.createTextNode("\n")));
  return (doc.body ? doc.body.textContent : "").replace(/[ \t\u00a0]+/g, " ");
}

// ===========================================================================
// 2. Reading terms and courses
// ===========================================================================

/*
  Every catalog code, to match "CS 10A" to "CS 010A", comes from the course
  index, loaded before reading. So do the subjects, for a campus without an
  AP chart (credit.json has the subject list).
*/
let transcriptCodes = null;       // Set of the catalog's course codes
let transcriptSubjects = null;    // subject codes, longest first

async function loadTranscriptCodes() {
  if (transcriptCodes) return;
  try {
    const index = window.EMBEDDED ? window.EMBEDDED.courseIndex : await (await fetch(dataUrl("course-index.json"))).json();
    transcriptCodes = new Set(Object.keys(index || {}));
  } catch (error) {
    transcriptCodes = new Set();
  }
  const subjects = new Set();
  transcriptCodes.forEach(code => subjects.add(code.slice(0, code.lastIndexOf(" "))));
  transcriptSubjects = Array.from(subjects).filter(Boolean).sort((a, b) => b.length - a.length);
}

// The catalog's spelling of a code: "CS 10A" is "CS 010A" at Riverside,
// "CSE 030" is "CSE 30" at Santa Cruz. Unknown codes stay as written.
function catalogCode(code) {
  if (!transcriptCodes || !transcriptCodes.size || transcriptCodes.has(code)) return code;
  const at = code.lastIndexOf(" ");
  const number = code.slice(at + 1).match(/^([A-Z]{0,2})(\d+)(.*)$/);
  if (!number) return code;
  const digits = String(Number(number[2]));
  for (const width of [3, 2, 1]) {
    const tried = code.slice(0, at) + " " + number[1] + digits.padStart(width, "0") + number[3];
    if (transcriptCodes.has(tried)) return tried;
  }
  return code;
}

/*
  Lines that end a course (and are skipped) in each campus's layout,
  besides the ones every layout shares (see parseTranscript).
*/
const STOP_LINES = {
  // Berkeley's Academic Summary: the column headings, the profile block,
  // the transfer and exam block.
  berkeley: /^(Class Title\b|Academic Summary|Student Profile|Enrollment\b|Undergraduate Transfer|Exam\/Other|Total Exam|Totals:|Advanced Placement|International Baccalaureate|Cumulative (Units|GPA)|Total Units|Transfer Units|P\/NP|Terms Information|Expected Graduation)/i,
  // Davis: term and cumulative totals, the transfer block, notes.
  davis: /^(TERM:|UC CUM:|UCD CUM:|COMPL\b|IN PROGRESS CREDITS|WORK IN PROGRESS|TRANSFER CREDIT|TOTAL TRANSFER|INSTITUTION CREDIT|UNIT REDUCTION|ENROLLED IN|ADVANCED PLACEMENT|JC TRANSFER|AP ADVANCED|ADMITTED|CURRENT (COLLEGE|MAJOR)|UNDERGRADUATE ACADEMIC|CONTINUED|\*{3}|OFFICIAL|PAGE:)/i,
  // Banner (Riverside, Merced): the term's details and totals.
  banner: /^(Term Totals|Current Term:|Cumulative:|Total Institution|Total Transfer|Overall:|College:|Major( and Department)?:|Program:|Student Type:|Academic Standing:|Additional Standing|Subject Course\b|Hours\b|Points\b|Dates\b|RELEASE:|INSTITUTION CREDIT|TRANSCRIPT TOTALS|COURSES IN PROGRESS|STUDENT INFORMATION|Curriculum Information|Current Program|Transcript (Data|type)|Unofficial Transcript|Attempt\b|Earned\b|Quality\b|Institution Credit)/i,
  // PeopleSoft (Santa Cruz): the record's headings and totals.
  peoplesoft: /^(Beginning of|End of|Plan:|Program:|Non-Course|Test Credits|Transfer (Credit|Totals)|Term GPA|Term Totals|Cum GPA|Cum Totals|Undergraduate Career Totals|Subject\b|Course\b|Attempted\b|Description\b|Units\b|Grade\b|Points\b|Academic Standing|Print Date|Page \d)/i,
  // Irvine's StudentAccess page: headings and totals.
  irvine: /^(.*\((Score \d|Units \d)|Course Title|Title\b|Dept\b|Units\b|Grade\b|Term (GPA|Units|Totals)|Cumulative|Totals?\b|Unofficial Transcript|Chronological|By School|Grade Points)/i,
};

// Grade words that mean "no grade yet" in the new layouts.
function plainGrade(word) {
  if (!word) return { grade: "IP", use: true, note: "" };
  let grade = word.toUpperCase().replace(/\*$/, "");          // Davis: "P*" = taken Pass/No Pass
  if (/^[\u2014\u2013-]+$/.test(grade)) return { grade: "IP", use: true, note: "" };     // Berkeley: "—" in progress
  if (grade === "W") return { grade: "IP", use: false, note: "withdrawn" };
  if (grade === "NG" || grade === "Y") grade = "IP";
  if (GRADE_ALIASES[grade]) grade = GRADE_ALIASES[grade];
  return { grade: grade, use: true, note: "" };
}

// (T before a grade: Banner's transfer grades, "TA", "TP".)
const GRADE_PATTERN = "(?:T?[A-D][+\\-]?|T?F|T?P|NP|S|U|I|IP|W|NG|NR|Y|DR|TC)\\*?|[\u2014\u2013]";

/*
  A course's units and grade in the new layouts, read from the right:
    Berkeley    title  units  grade  points        "Reading and Composition 4.0 A+ 16.0"
    Davis       title  grade  units  points        "INTRO TO PROGRAMMING A+ 4.00 16.00"
    Banner      [campus] [level] title  grade  credit hours  quality points  [R]
                                                    "Main UG Intro Programming A 4.000 16.00"
    PeopleSoft  title  attempted  earned  grade  points  "Programming Abstractions 5.00 5.00 A 20.00"
    Irvine      title  units  grade  points        (after its subject and number)
  A course in progress has no grade (and no points). A title that wrapped
  can come after the numbers, so the numbers are found anywhere.
  Davis and Banner put the grade right after the title, so a title's last
  letter can look like one: "Capstone in Writing Studies A 4.000". Both list
  the courses in progress under a heading of their own (`inProgress`): there,
  a single letter without points stays in the title.
*/
function readLayoutCourse(code, text, format, inProgress) {
  let match = null, units = null, gradeWord = null, title = text, titleLetter = "";
  const g = "(" + GRADE_PATTERN + ")";
  const cut = m => (text.slice(0, m.index) + " " + titleLetter + " " + text.slice(m.index + m[0].length)).trim();
  if (format === "davis") {
    match = text.match(new RegExp("(?:\\s" + g + ")?\\s+(\\d+\\.\\d\\d)(?:\\s+(\\d*\\.\\d\\d))?(?=\\s|$)"));
    if (match) { gradeWord = match[1]; units = Number(match[2]); }
  } else if (format === "banner") {
    text = text.trim().replace(/^(?:Main\s+|[A-Z][a-z]+\s+(?=(?:UG|GR|LD|UD)\s))?(?:UG|GR|LD|UD)\s+/, "");
    match = text.match(new RegExp("(?:\\s" + g + ")?\\s+(\\d+\\.\\d{3})(?:\\s+(\\d+\\.\\d\\d))?(?:\\s+[EIA])?(?=\\s|$)"));
    if (match) { gradeWord = match[1]; units = Number(match[2]); }
  } else if (format === "peoplesoft") {
    match = text.match(new RegExp("\\s(\\d+\\.\\d\\d\\d?)(?:\\s+(\\d+\\.\\d\\d\\d?))?(?:\\s+" + g + ")?(?:\\s+(\\d+\\.\\d\\d\\d?))?(?:\\s+(?:R|RPT|RP))?(?=\\s|$)"));
    if (match) { units = Number(match[1]); gradeWord = match[3]; }
  } else {
    // Berkeley and Irvine: units, then grade, then points.
    match = text.match(new RegExp("\\s(\\d{1,2}\\.\\d{1,3})(?:\\s+" + g + ")?(?:\\s+(\\d{1,3}\\.\\d{1,3}))?(?=\\s|$)"));
    if (match) { units = Number(match[1]); gradeWord = match[2]; }
  }
  if (inProgress && match && /^[A-Z]$/.test(gradeWord || "") && !match[3]) {
    titleLetter = gradeWord;
    gradeWord = null;
  }
  if (match) title = cut(match);
  const read = plainGrade(gradeWord);
  title = title.replace(/\((Session [A-Z0-9]+|Summer Session[^)]*)\)/gi, "").replace(/\s+/g, " ").trim();
  return { code: code, title: title, units: units, grade: read.grade, use: read.use, note: read.note };
}

/*
  Irvine: the title comes first, then the subject and number in their own
  cells ("INTRO TO PROGRAMMING  I&C SCI  31  4.0  A  16.0"). A subject can
  hold spaces and "&", so the longest one followed by a number is used.
*/
function titleFirstCourse(line, subjects) {
  // (Every place the subject appears: "ACADEMIC WRITING  WRITING  40".)
  for (const subject of subjects) {
    for (let at = line.indexOf(" " + subject + " "); at >= 0; at = line.indexOf(" " + subject + " ", at + 1)) {
      const after = line.slice(at + subject.length + 2).match(/^([A-Z]{0,2}\d{1,3}[A-Z]{0,4})\s+(\d{1,2}\.\d.*)$/);
      if (after) return { code: subject + " " + after[1], rest: line.slice(0, at) + " " + after[2] };
    }
  }
  return null;
}

/*
  Berkeley Extension courses carry an X before a shortened subject
  ("XENGLIS R1A", "XPOLSCI 1"): the subject is the one it starts.
*/
function extensionCourse(line, subjects) {
  const m = line.match(/^X([A-Z]{3,})\s+([A-Z]{0,2}\d{1,3}[A-Z]{0,4})\b(.*)$/);
  if (!m) return null;
  const subject = subjects.find(s => s === m[1]) || (function () {
    const found = subjects.filter(s => s.replace(/[^A-Z]/g, "").startsWith(m[1]));
    return found.length === 1 ? found[0] : null;
  })();
  return subject ? { code: subject + " " + m[2], rest: m[3], note: "UC Berkeley Extension" } : null;
}

function parseTranscript(text) {
  const subjects = ((creditTable && creditTable.subjects) || transcriptSubjects || []).slice().sort((a, b) => b.length - a.length);
  // The layout: "" (GOLD, TritonLink), "ucla", or one of STOP_LINES's.
  const format = (campusDetails().transcript || {}).format || "";
  const layout = STOP_LINES[format] ? format : "";
  const rows = [];
  let term = null;
  let pending = null;      // the course being read: its first line plus what follows

  function finish() {
    if (!pending) return;
    const course = layout ? readLayoutCourse(pending.code, pending.text, layout, pending.inProgress) : readCourse(pending.code, pending.text);
    course.code = catalogCode(course.code);
    course.term = pending.term;
    if (pending.note) course.note = course.note ? course.note + "; " + pending.note : pending.note;
    if (pending.transfer) {
      // Banner's "Transfer Credit Accepted": the campus course it counts as.
      course.transfer = true;
      course.term = null;
      course.grade = null;
      course.note = (course.note ? course.note + "; " : "") + "transfer credit";
    }
    rows.push(course);
    pending = null;
  }

  let transfer = false;     // in UCSD's "Transfer Courses" section
  let bannerTransfer = false;   // in Banner's "Transfer Credit Accepted by Institution"
  let inProgress = false;       // under Banner's "Courses in Progress" or Davis's "Work in Progress"
  const ucla = (campusDetails().transcript || {}).format === "ucla";
  let columnTerms = [];     // UCLA, pasted with both columns on one line: each column's term

  for (const raw of text.split(/\r?\n/)) {
    const line = raw.replace(/\s+/g, " ").trim();
    if (!line) continue;
    // A PDF's watermark ("Not Official Transcript") comes out as stray letters.
    if (line.length <= 2 || /^\**\s*(this is )?not (an )?official transcript/i.test(line)) continue;
    if (/^Transfer Courses\b/i.test(line)) {
      finish();
      transfer = true;
      continue;
    }
    if (transfer) {
      const credit = transferRow(line, subjects);
      if (credit) rows.push(credit);
      continue;
    }
    if (ucla) {
      // Two term headings on one line: the two columns' terms.
      const headings = Array.from(line.matchAll(TERM_HEADING));
      if (headings.length === 2) {
        columnTerms = headings.map(termOf);
        term = columnTerms[0];
        continue;
      }
      const found = uclaCourses(raw, subjects);
      if (found.length) {
        finish();
        found.forEach(function (course, i) {
          const right = columnTerms.length === 2 && (found.length === 2 ? i === 1 : course.at > raw.length / 2);
          course.term = right ? columnTerms[1] : (columnTerms.length === 2 ? columnTerms[0] : term);
          delete course.at;
          rows.push(course);
        });
        continue;
      }
    }
    if (layout === "banner" && /^TRANSFER CREDIT ACCEPTED/i.test(line)) {
      finish();
      bannerTransfer = true;
      continue;
    }
    if (layout === "banner" && /^(INSTITUTION CREDIT|COURSES IN PROGRESS)/i.test(line)) bannerTransfer = false;
    if (layout === "banner" || layout === "davis") {
      if (/^(COURSES|WORK) IN PROGRESS/i.test(line)) inProgress = true;
      else if (/^(IN PROGRESS CREDITS|INSTITUTION CREDIT|TRANSCRIPT TOTALS)/i.test(line)) inProgress = false;
    }
    const start = courseStart(line, subjects, Boolean(layout), !format) ||
      (layout === "irvine" ? titleFirstCourse(" " + line, subjects) : null) ||
      (layout === "berkeley" ? extensionCourse(line, subjects) : null);
    if (start) {
      finish();
      pending = { code: start.code, text: start.rest, term: term, note: start.note || "", transfer: bannerTransfer, inProgress: inProgress };
      continue;
    }
    // Year first: "2022 Fall Quarter" (Irvine, Santa Cruz).
    const yearFirst = line.match(/^(\d{4})\s+(Fall|Winter|Spring|Summer)\b/i);
    if (yearFirst && line.length < 60) {
      finish();
      term = termOf([null, yearFirst[2], yearFirst[1]]);
      continue;
    }
    // "Fall 2018" (GOLD), "Term: Fall Qtr 2024" (UCSD), "summer sessions 2018" (UCLA).
    const termMatch = line.match(/^(?:Term:\s*)?(Fall|Winter|Spring|Summer)\b(?:\s+(?:Quarter|Qtr|Semester|Sessions?|Sess)\b)?(?:\s+(?:I{1,3}|1|2|3|Med\w*|Special))?\s+(\d{4})\b/i);
    if (termMatch && line.length < 60) {
      finish();
      term = termOf(termMatch);
      columnTerms = [];
      continue;
    }
    if (layout && STOP_LINES[layout].test(line)) {
      finish();
      continue;
    }
    // Totals, column headings and page headers end a course.
    if (/^(Quarter Total|Cumulative Total|Term Total|Course\b|Unit\b|Dean'?s|University of California|https?:|\d{1,2}\/\d{1,2}\/\d{2,4}|Term (Credits|GPA|Grade|Honors)|Academic (Status|History)|Subject\b|page \d+ of \d+|Transfer Credit|Entity Name|Cumulative Summary|Create Date|General Information|All credits|UCSD Undergraduate)/i.test(line)) {
      finish();
      continue;
    }
    if (pending) pending.text += " " + line;
  }
  finish();

  /*
    A course taken more than once: every attempt is listed. The latest one
    that counts is used ("repeated: F replaced by B"); earlier ones stay in
    the table, unticked, so nothing disappears without explanation. The
    plan keeps one grade per course, so only one attempt can be applied.
    UCSD lists the newest term first, so attempts are put in order of their
    terms. (Transfer rows have no term; with one, the order read is kept.)
  */
  const attempts = {};
  for (const row of rows) (attempts[row.code] = attempts[row.code] || []).push(row);
  for (const code of Object.keys(attempts)) {
    const list = attempts[code];
    if (list.length < 2) continue;
    if (list.every(r => r.term)) list.sort((a, b) => compareTermNames(termName(a.term), termName(b.term)));     // explore.js
    const kept = list.slice().reverse().find(r => r.use) || list[list.length - 1];
    const others = list.filter(r => r !== kept);
    for (const r of others) {
      r.use = false;
      r.note = (r.note ? r.note + "; " : "") + "earlier attempt, replaced by " + (kept.grade === "IP" ? "the current one" : kept.grade);
    }
    kept.note = (kept.note ? kept.note + "; " : "") + "repeated: " + others.map(r => r.grade === "IP" ? (/withdrawn/.test(r.note) ? "W" : "no grade") : r.grade).join(", ") +
                " replaced by " + (kept.grade === "IP" ? "In Progress" : kept.grade);
  }
  return rows;
}

/*
  Does this line start a course? Two forms:
    GOLD's:  "HIST 202 -HISTORICAL", "HIST 295LA-WORKSHOP" (a dash after the
             number). Any subject made of capital letters counts, since old
             transcripts can have subject codes the catalog has since dropped.
             Only for the campuses whose records are written this way
             (`dashed`): at Irvine, "TOPICS IN 20TH-CENTURY LITERATURE" is a title.
    plain:   "ECE 15A Fund of Logic Design 4.0 A-" (no dash). Only a real
             catalog subject counts, so ordinary text isn't mistaken for one.
*/
function courseStart(line, subjects, prefixed, dashed) {
  const gold = dashed && line.match(/^([A-Z][A-Z&]*(?: [A-Z&]+){0,2}) (\d{1,3}[A-Z]{0,4}) ?-(.*)$/);
  if (gold) return { code: gold[1] + " " + gold[2], rest: gold[3] };
  const upper = line.toUpperCase();
  const subject = subjects.find(s => upper.startsWith(s + " "));
  if (!subject) return null;
  // `prefixed`: numbers may start with letters (Berkeley's "DATA C8",
  // "COLWRIT R1A"; Merced's "CSE 030" doesn't need it).
  const number = line.slice(subject.length).trim().match(prefixed ? /^([A-Z]{0,2}\d{1,3}[A-Z]{0,4})\b(.*)$/ : /^(\d{1,3}[A-Z]{0,4})\b(.*)$/i);
  if (!number) return null;
  return { code: subject + " " + number[1].toUpperCase(), rest: number[2] };
}

const TERM_HEADING = /\b(Fall|Winter|Spring|Summer)(?:\s+(?:Quarter|Qtr|Sessions?))?\s+(\d{4})\b/gi;

function termOf(match) {
  return { quarter: match[1][0].toUpperCase() + match[1].slice(1).toLowerCase(), year: Number(match[2]) };
}

/*
  UCLA's transcript lines: an abbreviated title, then the course, units,
  grade points earned and the grade:
    "MACHINE LEARNING      COM SCI M146  4.0   14.8   A-"
    "ELECTRODYNMC&OPTICS   PHYSICS 1C    5.0    0.0   I"
  (from a real transcript, 2021 format). Pasted from a two-column PDF, a
  line can hold two of them, so every match is returned, with where it
  starts (`at`).
*/
function uclaCourses(line, subjects) {
  const found = [];
  // Title and subject together, then number, units, points, grade.
  const pattern = /(\S(?:.*?\S)?)\s+([A-Z]{0,2}\d{1,3}[A-Z]{0,3})\s+(\d{1,2}\.\d)\s+(\d{1,3}\.\d)\s+([A-Z][A-Z+\-]?)(?=\s|$)/g;
  for (const m of line.matchAll(pattern)) {
    const before = m[1].replace(/\s+/g, " ");
    // The subject is the longest code the words before the number end with
    // ("… MACHINE LEARNING COM SCI" -> COM SCI; subjects are longest first).
    const subject = subjects.find(s => before === s || before.endsWith(" " + s));
    if (!subject) continue;
    let grade = m[5].toUpperCase();
    if (!TRANSCRIPT_GRADES.concat(["DR", "NR"]).includes(grade)) continue;
    const withdrawn = grade === "W";
    if (GRADE_ALIASES[grade]) grade = GRADE_ALIASES[grade];
    // With two columns on one line, the title is only the words after the
    // gap (the raw line keeps the spacing).
    const title = before.slice(0, before.length - subject.length).trim();
    found.push({ code: subject + " " + m[2], title: title, units: Number(m[3]), grade: withdrawn ? "IP" : grade,
                 use: !withdrawn, note: withdrawn ? "withdrawn" : "", at: m.index });
  }
  return found;
}

/*
  One row of UCSD's "Transfer Courses": the course at the other school (or
  the AP exam), then units, grade, term ("WI21"), level, and the UCSD course
  it counts as. Becomes credit for that UCSD course.
*/
function transferRow(line, subjects) {
  const match = line.match(/^(\S+)\s+(\S+)\s+(.*?)\s+(\d+\.\d\d)\s+(?:(\S{1,2})\s+)?(FA|WI|SP|S[123U]|SU)\d{2}\s+(?:LD|UD)\b\s*(.*)$/i);
  if (!match) return null;
  const from = match[1].toUpperCase() === "AP" ? "AP " + match[3] : match[1] + " " + match[2];
  const equivalent = match[7].trim().toUpperCase().replace(/\s+/g, " ");
  const subject = subjects.find(s => equivalent.startsWith(s + " "));
  const real = subject && /^\d{1,3}[A-Z]{0,4}$/.test(equivalent.slice(subject.length + 1));
  return {
    code: real ? equivalent : (equivalent || "—"), title: from, term: null, transfer: true,
    units: Number(match[4]), grade: null, use: Boolean(real),
    note: real ? (match[1].toUpperCase() === "AP" ? "AP credit" : "transfer credit") : "no matching UCSD course",
  };
}

// Grade, units and title from a course's text (everything after its code).
function readCourse(code, text) {
  const words = text.trim().split(" ").filter(Boolean);
  let grade = null;
  let units = null;
  // UCSD's columns: title, units, [grade], points, [repeat], read from the right.
  const ucsd = text.trim().match(/^(.*?)\s*(\d+\.\d\d)\s+(?:(\S{1,2})\s+)?(\d+\.\d\d)(?:\s+(\S+))?$/);
  if (ucsd && (!ucsd[3] || TRANSCRIPT_GRADES.includes(ucsd[3].toUpperCase()))) {
    let ucsdGrade = (ucsd[3] || "IP").toUpperCase();
    const withdrawn = ucsdGrade === "W";
    const repeated = Boolean(ucsd[5]);
    if (GRADE_ALIASES[ucsdGrade]) ucsdGrade = GRADE_ALIASES[ucsdGrade];
    return { code: code, title: ucsd[1].trim(), units: Number(ucsd[2]), grade: withdrawn ? "IP" : ucsdGrade,
             use: !withdrawn, note: withdrawn ? "withdrawn" : repeated ? "marked repeated" : "" };
  }
  const numbersAt = words.findIndex(w => /^\d{5}$/.test(w));       // the EnrlCd

  if (numbersAt >= 0) {
    // GOLD's columns: [grade] EnrlCd AttUnit CompUnit GPAUnit Points
    const before = (words[numbersAt - 1] || "").toUpperCase();
    if (TRANSCRIPT_GRADES.includes(before)) grade = before;
    const att = Number(words[numbersAt + 1]);
    if (!isNaN(att)) units = att;
  } else {
    // Plain text: the last grade-like word, and the first sensible number.
    for (const word of words) {
      if (TRANSCRIPT_GRADES.includes(word.toUpperCase())) grade = word.toUpperCase();
      const value = Number(word);
      if (units === null && /^\d+(\.\d+)?$/.test(word) && value >= 0.5 && value <= 12) units = value;
    }
  }
  if (/in progress/i.test(text)) grade = "IP";

  // The title: the words that aren't the grade, numbers or the notes column.
  const title = words.filter(function (w, i) {
    if (numbersAt >= 0 && (i === numbersAt - 1 && grade) ) return false;
    if (/^\d+(\.\d+)?$/.test(w)) return false;
    return numbersAt < 0 ? !TRANSCRIPT_GRADES.includes(w.toUpperCase()) : true;
  }).join(" ").replace(/\b(No Credit|Honors|Repeated|In Progress)\b/gi, "").replace(/\s+/g, " ").trim();

  const noCredit = /no credit/i.test(text);
  let use = !noCredit && grade !== "W";
  let note = noCredit ? "no credit" : grade === "W" ? "withdrawn" : "";
  if (grade === "W") grade = null;
  if (grade && GRADE_ALIASES[grade]) grade = GRADE_ALIASES[grade];
  return { code: code, title: title, units: units, grade: grade || "IP", use: use, note: note };
}

// ===========================================================================
// 3. Checking what was read, then using it
// ===========================================================================

function termName(term) {
  return term ? term.quarter + " " + term.year : "term not found";
}

function showReview() {
  if (!transcriptRows.length) {
    transcriptEl.review.innerHTML = '<p class="flag">No courses found. If this is a PDF, try copying its text and pasting it instead.</p>';
    transcriptEl.apply.hidden = true;
    return;
  }
  const gradeOptions = g => ["", ...GRADE_WORDS].map(x =>
    '<option value="' + x + '"' + (x === g ? " selected" : "") + ">" + (x === "IP" ? "In Progress" : x || "—") + "</option>").join("");
  transcriptEl.review.innerHTML = '<p class="note">' + transcriptRows.length +
    " courses read. Check them, fix anything wrong, untick any to leave out, then apply.</p>" +
    '<table class="review-table"><thead><tr><th>Use</th><th>Course</th><th>Term</th><th>Units</th><th>Grade</th></tr></thead><tbody>' +
    transcriptRows.map((r, i) =>
      '<tr><td><input type="checkbox" data-row="' + i + '" data-field="use" aria-label="Use ' + escapeHtml(r.code) + '"' + (r.use ? " checked" : "") + "></td>" +
      "<td><strong>" + escapeHtml(r.code) + '</strong> <span class="note">' + escapeHtml(r.title) +
      (r.note ? " (" + escapeHtml(r.note) + ")" : "") + "</span></td>" +
      "<td>" + escapeHtml(r.transfer ? "credit" : termName(r.term)) + "</td>" +
      '<td><input type="number" step="0.5" min="0" max="12" data-row="' + i + '" data-field="units" aria-label="Units for ' + escapeHtml(r.code) +
      '" value="' + (r.units === null ? "" : r.units) + '"></td>' +
      '<td><select data-row="' + i + '" data-field="grade" aria-label="Grade for ' + escapeHtml(r.code) + '">' + gradeOptions(r.grade) + "</select></td></tr>").join("") +
    "</tbody></table>";
  transcriptEl.apply.hidden = false;
}

transcriptEl.review.addEventListener("change", function (event) {
  const row = transcriptRows[Number(event.target.dataset.row)];
  if (!row) return;
  const field = event.target.dataset.field;
  if (field === "use") row.use = event.target.checked;
  if (field === "units") row.units = event.target.value === "" ? null : Number(event.target.value);
  if (field === "grade") row.grade = event.target.value || null;
});

// The plan quarter for a term: Fall 2026 is year 1 if the plan starts in
// Fall 2026; Winter and Spring 2027 are year 1 too.
function slotForTerm(term) {
  const academicYear = term.quarter === "Fall" ? term.year : term.year - 1;
  const year = academicYear - plan.startYear + plan.firstYear;
  const q = { Fall: "F", Winter: "W", Spring: "S", Summer: "U" }[term.quarter];
  return { year: year, id: year + "-" + q };
}

/*
  Courses to take out of the plan before the new rows go in:
    - withdrawn on this transcript, and still In Progress in the plan in
      that same term (from an earlier reading): it isn't planned any more
    - the same course saved under another spelling ("MATH 9B", now read as
      "MATH 009B"), which would count twice
*/
function replacedByTranscript(rows) {
  const read = new Set(rows.map(r => r.code));
  const withdrawn = transcriptRows.filter(r => !r.use && r.term && /withdrawn/.test(r.note) && !read.has(r.code) &&
    plan.grades[r.code] === "IP" && plan.placed[r.code] === slotForTerm(r.term).id).map(r => r.code);
  const respelled = Object.keys(plan.placed).filter(c => !read.has(c) && read.has(catalogCode(c)));
  return { withdrawn: Array.from(new Set(withdrawn)), respelled: respelled };
}

function removeFromPlan(code) {
  for (const kept of [plan.placed, plan.grades, plan.units, plan.auto || {}, plan.added]) delete kept[code];
}

// The box is done: nothing from this transcript is left to be read again.
function closeTranscript() {
  transcriptRows = [];
  transcriptEl.text.value = "";
  transcriptEl.file.value = "";
  transcriptEl.box.close();
}

// "1 course was" / "3 courses were"
function coursesWere(count) {
  return count + (count === 1 ? " course was" : " courses were");
}

function applyTranscript() {
  const credits = transcriptRows.filter(r => r.use && r.transfer && r.code);
  const rows = transcriptRows.filter(r => r.use && r.term && !r.transfer);
  const noTerm = transcriptRows.filter(r => r.use && !r.term && !r.transfer).map(r => r.code);
  const old = replacedByTranscript(rows);
  if (!rows.length && !credits.length && !old.withdrawn.length) {
    transcriptEl.status.textContent = noTerm.length
      ? "Nothing was added: no term was found for these courses. Put the term above them (like “Fall 2025”), paste the text and read it again."
      : "Nothing was added: no course is ticked.";
    return;
  }
  old.withdrawn.concat(old.respelled).forEach(removeFromPlan);
  // What the message adds: courses taken out, left out, or out of sight.
  let more = "";
  if (old.withdrawn.length) more += " " + old.withdrawn.join(", ") + (old.withdrawn.length === 1 ? " is" : " are") + " no longer in your plan (withdrawn).";
  if (noTerm.length) more += " " + coursesWere(noTerm.length) + " left out, with no term found: " + noTerm.join(", ") + ".";
  // AP and transfer courses (UCSD's Academic History lists them) become credit.
  for (const r of credits) if (!credit.transfer.includes(r.code)) credit.transfer.push(r.code);
  if (!rows.length) {
    closeTranscript();
    say(((credits.length ? credits.length + " transfer and AP courses are now in your credit." : "") + more).trim());
    if (credits.length) creditUpdated();
    if (old.withdrawn.length) planChanged();
    return;
  }
  // Start the plan at the first term on the transcript, if that's earlier.
  const firstAcademic = Math.min(...rows.map(r => (r.term.quarter === "Fall" ? r.term.year : r.term.year - 1)));
  if (firstAcademic < plan.startYear || Object.keys(plan.placed).length === 0) {
    const shift = plan.startYear - firstAcademic;
    for (const code of Object.keys(plan.placed)) {
      const [year, q] = plan.placed[code].split("-");
      plan.placed[code] = (Number(year) + shift) + "-" + q;
    }
    for (const e of plan.electives || []) {
      const [year, q] = e.slot.split("-");
      e.slot = (Number(year) + shift) + "-" + q;
    }
    plan.startYear = firstAcademic;
  }
  plan.info = plan.info || {};
  for (const r of rows) {
    const slot = slotForTerm(r.term);
    while (slot.year > plan.firstYear + plan.years - 1 && plan.years < MAX_YEARS) plan.years += 1;
    if (r.term.quarter === "Summer") plan.summer = true;
    plan.placed[r.code] = slot.id;
    if (r.grade) plan.grades[r.code] = r.grade; else delete plan.grades[r.code];
    if (r.units !== null) plan.units[r.code] = r.units;
    // A course outside the programs on screen has no catalog details here,
    // so its units come from the transcript (what the student actually took).
    const node = nodesById[r.code];
    plan.info[r.code] = node
      ? { title: node.title, units: node.units, offered: node.offered || [] }
      : { title: r.title, units: String(r.units === null ? 4 : r.units), offered: [] };
  }
  for (const r of rows) for (const mark of [plan.auto || {}, plan.added]) delete mark[r.code];
  const pastEnd = rows.filter(r => slotIndex(plan.placed[r.code]) < 0).map(r => r.code);
  if (pastEnd.length) more += " The plan shows " + MAX_YEARS + " years, so " + pastEnd.join(", ") + " can't be seen in it.";
  pruneCovered();
  rebuildAfterTranscript(new Set(rows.map(r => r.code)));
  closeTranscript();
  say(rows.length + " courses from your transcript are in your plan, with their grades" +
      (credits.length ? ", and " + credits.length + " transfer and AP courses are in your credit" : "") +
      ". The rest of your plan now starts after them." + more);
  if (credits.length) creditUpdated();
  planChanged();
  if (graph) draw();
}

// ===========================================================================
// 4. The box
// ===========================================================================

transcriptEl.open.addEventListener("click", function () {
  transcriptEl.status.textContent = "";
  transcriptEl.review.innerHTML = "";
  transcriptEl.apply.hidden = true;
  transcriptEl.box.showModal();
});

// A file chosen now is the one to read, not text pasted before it.
transcriptEl.file.addEventListener("change", function () {
  if (transcriptEl.file.files.length) transcriptEl.text.value = "";
});

// While it reads, the button is its own progress bar: a PDF fills it page
// by page (motion.js, buttonProgress). The status line says the same in words.
let transcriptRun = 0;     // the newest reading; an older one stops without touching the page
let transcriptFile = null;  // the file chosen when it started

transcriptEl.read.addEventListener("click", async function () {
  // Already reading this file. Pasted text or another file starts over instead, in case it's stuck.
  const reading = transcriptEl.read.getAttribute("aria-disabled") === "true";
  if (reading && !transcriptEl.text.value.trim() && transcriptEl.file.files[0] === transcriptFile) return;
  transcriptFile = transcriptEl.file.files[0];
  const run = ++transcriptRun;
  transcriptEl.status.textContent = "Reading…";
  const bar = typeof buttonProgress === "function" ? buttonProgress(transcriptEl.read) : { step() {}, done() {} };
  let ok = true;
  try {
    let text = transcriptEl.text.value;
    const file = transcriptEl.file.files[0];
    if (!text.trim() && file) {
      if (/\.pdf$/i.test(file.name) || file.type === "application/pdf") {
        bar.step(0.1, "Opening…");
        text = await pdfText(file, function (n, total) {
          if (run !== transcriptRun) return;
          bar.step(0.15 + 0.75 * n / total, "Page " + n + " of " + total);
          transcriptEl.status.textContent = "Reading page " + n + " of " + total + "…";
        });
      } else {
        text = await file.text();
      }
      if (/\.html?$/i.test(file.name) || /^\s*</.test(text)) text = htmlText(text);
    }
    bar.step(0.92, "Matching courses");
    await loadTranscriptCodes();
    if (run !== transcriptRun) return;
    transcriptRows = parseTranscript(text);
    transcriptEl.status.textContent = "";
    showReview();
  } catch (error) {
    if (run !== transcriptRun) return;
    transcriptEl.status.textContent = "Couldn't read that file (" + error.message + "). Try pasting its text instead.";
    ok = false;
  }
  bar.done(ok);
});

transcriptEl.apply.addEventListener("click", applyTranscript);
closeOnBackdrop(transcriptEl.box);     // map-panel.js
