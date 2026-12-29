/*
  student.js: what the student brings with them, kept in this browser.

  Everything here is saved in localStorage on the student's own device and
  never sent anywhere (there's no server to send it to). Some browsers
  block localStorage, for example in private windows; every read and write
  is wrapped in try/catch so the site still works, it just forgets on close.

  This file holds:
    - credit already earned before UCSB:
        AP exams and scores        -> UCSB course equivalents, from the
                                      catalog's AP chart (data/credit.json)
        college / dual-enrollment  -> the UCSB courses the student says
                                      they have credit for
    - hasCredit(code) and creditFor(code), which the map and the planner
      use to treat that credit as done.

  Loaded before app.js; the Credit box (credit.js) edits it.
*/

const CREDIT_KEY = storageKey("credit");   // campus.js

let creditTable = null;     // data/credit.json: the AP chart, loaded at start
let credit = loadCredit();  // { ap: { "Calculus BC": 4 }, transfer: ["CMPSC 40"] }

function loadCredit() {
  try {
    const saved = JSON.parse(localStorage.getItem(CREDIT_KEY) || "null");
    if (saved && typeof saved === "object") {
      return { ap: saved.ap || {}, transfer: Array.isArray(saved.transfer) ? saved.transfer : [] };
    }
  } catch (error) {
    // Storage unavailable or damaged: start empty.
  }
  return { ap: {}, transfer: [] };
}

function saveCredit() {
  try {
    localStorage.setItem(CREDIT_KEY, JSON.stringify(credit));
  } catch (error) {
    // Storage unavailable: credit still works until the page is closed.
  }
}

// The row of the AP chart a score earns, or null (no such exam, or a 1 or 2).
function apRow(examName, score) {
  if (!creditTable) return null;
  const exam = creditTable.ap.find(e => e.name === examName);
  if (!exam) return null;
  return exam.rows.find(r => r.scores.includes(Number(score))) || null;
}

/*
  Every UCSB course the student has credit for, with where it came from:
    "MATH 3A" -> "AP Calculus BC, score 4"
    "CMPSC 40" -> "college credit"
  An AP exam that counts as "MATH 2A, 3A or 34A" gives credit for all three,
  so a prerequisite naming any of them is satisfied.
*/
function creditSources() {
  const sources = {};
  for (const examName of Object.keys(credit.ap)) {
    const row = apRow(examName, credit.ap[examName]);
    if (!row) continue;
    for (const code of row.equivalents) {
      sources[code] = "AP " + examName + ", score " + credit.ap[examName];
    }
  }
  for (const code of credit.transfer) {
    if (!sources[code]) sources[code] = "college credit";
  }
  return sources;
}

/*
  An exam that counts as "MATH 2A, 3A or 34A" is one course, not three: all
  three are done for a prerequisite, but only one can count toward the
  requirements or toward GE. The chart's rows say which courses are such
  alternatives (`one_of`, described in pipeline/build_credit.py):
    examChoices()   those lists, for the student's exams; each is a list of
                    options, and an option is the courses that go together
                    ([["MATH 11A", "MATH 11B"], ["MATH 19A", "MATH 19B"]])
    examSpent()     is this course only an exam's, with another option of
                    the exam already among the `counted` courses?
    plannedAgain()  is this course planned though the student has it from an
                    exam, because that exam counts as another of its courses?
                    Then it's still to be taken, not done.
*/
function examChoices() {
  const rows = Object.keys(credit.ap).map(exam => apRow(exam, credit.ap[exam])).filter(Boolean);
  return rows.flatMap(row => row.one_of || []).map(options => options.map(option => [].concat(option)));
}

function examSpent(code, counted, choices) {
  // (Also done or planned as a course of its own: then it doesn't need the exam.)
  const ownCourse = codesOf(code).some(c => taken.has(c) || credit.transfer.includes(c) ||
                                            (plan.placed[c] && !["F", "NP"].includes(plan.grades[c])));
  return !ownCourse && examUsed(code, counted, choices);
}

// Is another option of this course's exam among the `counted` courses?
function examUsed(code, counted, choices) {
  return choices.some(function (options) {
    if (!options.some(option => option.includes(code))) return false;
    const together = counted.filter(c => options.some(option => option.includes(c))).concat(code);
    return !options.some(option => together.every(c => option.includes(c)));
  });
}

/*
  "Students may not receive credit for both CSE 151A and COGS 188": they are two
  courses, but only one of them earns credit, so only one can count. The rules
  are in the graph's `one_credit` (build_graph.py):
    { codes: ["CSE 151A", "COGS 188"] }           the one taken first; without
                                                  quarters, whichever counts first
    { codes: ["BILD 10"], after: ["BILD 1"] }     BILD 10 earns nothing after
                                                  BILD 1; before it, both count
    { codes: ["ECE 109"], after: [...], units: 1 }     1 unit then: only a note
    { codes: [...], outside: true }               some are only prerequisites of the
                                                  program: Auto-fill plans one, and
                                                  the count leaves it alone
    { codes: [...], major_only: true }            the second counts for units, not for
                                                  the major
    withoutCredit()   the course among `others` that leaves this one without
                      credit, or null (`forUnits`: without units toward the degree).
                      Of "only one of these", an exam gives way: with PHYS 2A from AP
                      Physics C and PHYS 40A taken, 40A counts and 2A doesn't. But "no
                      credit after MATH 10A" holds after an exam too: the exam came first
    besidePlan()      the same, among everything done or planned (`examToo`: also an
                      exam whose credit this course would take the place of)
    earnsNothingAfter()   does this course earn nothing once the other one was taken?
                      (for two courses that need not be planned yet)
*/
function withoutCredit(code, others, forUnits) {
  const own = codesOf(code);
  const fromExam = examOnly(code);
  const afterExam = other => !fromExam && examOnly(other) && Boolean(plannedAs(code) || doneDirectly(code));
  const givesWay = other => fromExam && !examOnly(other) && Boolean(plannedAs(other) || doneDirectly(other));
  for (const rule of graph.one_credit || []) {
    if (rule.units || rule.outside || (forUnits && rule.major_only) || !rule.codes.some(c => own.includes(c))) continue;
    // (After a course: whether or not that one counts for this program.)
    const rival = rule.after ? rule.after.find(other => !own.includes(other) && willBeDone(other) && (comesAfter(code, other) || afterExam(other)))
                             : rule.codes.find(other => !own.includes(other) && willBeDone(other) && (comesAfter(code, other) || givesWay(other)) && !withoutCredit(other, [], forUnits)) ||
                               others.find(other => !own.includes(other) && (fromExam || !examOnly(other)) && codesOf(other).some(c => rule.codes.includes(c)));
    if (rival) return rival;
  }
  return null;
}

// (For a course that isn't planned yet, so before its quarter is known: "not after
// BILD 1" keeps BILD 10 out beside a planned BILD 1, and BILD 1 beside a planned BILD 10.)
function besidePlan(code, examToo) {
  const own = codesOf(code);
  const there = (codes, exams) => codes.find(c => !own.includes(c) && inPlanOrDone(c) && (exams || !examOnly(c)));
  for (const rule of graph.one_credit || []) {
    if (rule.units) continue;
    const rival = rule.codes.some(c => own.includes(c)) ? (rule.after ? there(rule.after, true) : there(rule.codes, examToo))
                : rule.after && rule.after.some(c => own.includes(c)) ? rule.codes.find(c => plannedAs(c) && !isDone(c)) : null;
    if (rival) return rival;
  }
  return null;
}

function earnsNothingAfter(code, first) {
  const own = codesOf(code), before = codesOf(first);
  return !own.includes(first) && (graph.one_credit || []).some(rule => !rule.units &&
    rule.codes.some(c => own.includes(c)) && (rule.after || rule.codes).some(c => before.includes(c)));
}

// Is `code` taken after `other`? (Without quarters for both, nobody can say: no.
// Nor for a course that is done only because a later one needs it: MATH 170A,
// when 170B has a grade.)
function comesAfter(code, other) {
  const at = c => plannedAs(c) ? slotIndex(plan.placed[plannedAs(c)]) : -1;
  return at(code) >= 0 && at(code) > at(other) && (at(other) >= 0 || (doneDirectly(other) && !examOnly(other)));
}

// Is a course done through an exam alone, and not planned?
const examOnly = code => codesOf(code).some(hasCredit) && !plannedAs(code) && onlyFromExam(code);

// For a course's panel: "Only one of CSE 151A and COGS 188 earns credit."
function oneCreditNote(code) {
  const own = codesOf(code);
  const listed = (codes, word) => codes.length > 1 ? codes.slice(0, -1).join(", ") + word + codes[codes.length - 1] : codes[0];
  const lines = (graph.one_credit || []).filter(rule => rule.codes.concat(rule.after || []).some(c => own.includes(c))).map(rule =>
    !rule.after ? "Only one of " + listed(rule.codes, " and ") + " earns credit."
                : rule.codes[0] + (rule.units ? " earns only " + rule.units + (rule.units === 1 ? " unit" : " units") : " earns no credit") +
                  " after " + listed(rule.after, " or ") + ".");
  return lines.length ? '<p class="note">' + escapeHtml(Array.from(new Set(lines)).join(" ")) + "</p>" : "";
}

function plannedAgain(code, counted) {
  if (!plan.placed[code] || !hasCredit(code) || taken.has(code) || credit.transfer.includes(code) || passedCourse(code)) return false;
  const byExam = [...(counted.somewhere || [])].filter(c => c !== code && !plan.placed[c] && hasCredit(c));
  return examUsed(code, byExam, examChoices());
}

// Exams that got their full name on the chart (`was` is the old one: UCLA's
// "US" is United States History or Government): move a score saved under
// the old name to the new one. Called when the chart has loaded (app.js).
function moveRenamedExams() {
  const renamed = creditTable.ap.filter(e => e.was && credit.ap[e.was]);
  for (const exam of renamed) {
    if (!credit.ap[exam.name]) credit.ap[exam.name] = credit.ap[exam.was];
    delete credit.ap[exam.was];
  }
  if (renamed.length) creditChanged();
}

let creditCache = null;
function creditChanged() {
  creditCache = null;
  if (typeof doneChanged === "function") doneChanged();
  saveCredit();
}

function creditFor(code) {
  if (!creditCache) creditCache = creditSources();
  return creditCache[code] || null;
}

// Does the AP chart give `needed` for another exam than the student's own one(s) for `code`?
function otherExamGives(needed, code) {
  const giving = c => creditTable.ap.filter(e => e.rows.some(r => r.equivalents.includes(c))).map(e => e.name);
  const forCode = giving(code).filter(name => credit.ap[name]);
  const forNeeded = giving(needed);
  return forNeeded.length > 0 && !forNeeded.some(name => forCode.includes(name));
}

function hasCredit(code) {
  return Boolean(creditFor(code));
}

function hasAnyCredit() {
  return Object.keys(credit.ap).length > 0 || credit.transfer.length > 0;
}

/*
  The student's plan: which quarter each course goes in, and the settings
  for the grid. One plan per browser, whatever programs are on screen, so
  switching or adding a program keeps everything already placed.

    plan.placed   { "ECON 1": "1-F" }   year number, then F/W/S/U
                                         (Fall, Winter, Spring, Summer)
    plan.units    { "ANTH 99": 2 }       units chosen for variable-unit courses
    plan.grades   { "ECON 1": "A-" }     grades (Phase 4)
    plan.auto     { "MATH 2A": true }    placed by auto-fill, not chosen by
                                         the student; only these are ever
                                         removed automatically
    plan.added    { "ECON 5": true }     chosen by the student with "add", so
                                         the site picked the term: Auto-fill
                                         may move it, but not remove it
*/
const PLAN_KEY = storageKey("plan");   // campus.js
const MAX_YEARS = 8;

function emptyPlan() {
  return {
    firstYear: 1,       // 3 for a transfer student, who starts in year 3
                        // (plan.college, transfer.js: their community
                        // college, whose years 1 and 2 come first)
    years: 4,
    startYear: defaultStartYear(),
    summer: false,
    cap: defaultTermCap(),   // most units to place in one term (campus.js)
    placed: {},
    units: {},
    grades: {},
    added: {},
  };
}

// The Fall that started the current academic year: Fall 2026 for any date
// from September 2026 to August 2027. Most people using the planner are
// current students; an incoming freshman can pick next Fall.
function defaultStartYear() {
  const now = new Date();
  return now.getMonth() >= 8 ? now.getFullYear() : now.getFullYear() - 1;
}

let plan = loadPlan();

// A course code: plain letters, digits and signs, and short. Text that somebody
// hid in a link as a "code" must not be shown, saved or sent on as one (the
// owner's chat box sends the selected course). Nor a name every object has
// ("constructor"): looked up, it would be found.
function isCourseCode(code) {
  return typeof code === "string" && /^[\x20-\x7E]{1,30}$/.test(code) && !(code in {});
}

/*
  A plan the page can show, from a saved plan or a share link. Names that
  can't be a course's or a slot's are dropped (isCourseCode). A term this
  campus doesn't have (Winter at Berkeley) or a year outside the plan breaks
  every page with that course in it, and the plan is saved, so it would stay
  broken. So:
    - a course or elective slot in such a term goes to the nearest one the
      plan can have, and one with no term at all is dropped;
    - the plan gets the years and summers its courses are in, so nothing is
      counted that can't be seen;
    - the unit limit stays within what the settings allow.
*/
function cleanPlan(saved) {
  const p = Object.assign(emptyPlan(), saved);
  for (const name of ["placed", "units", "grades", "added"]) {
    if (!p[name] || typeof p[name] !== "object") p[name] = {};
    for (const code of Object.keys(p[name])) if (!isCourseCode(code)) delete p[name][code];
  }
  // (Facts of courses outside the program. The panel lists every number in a
  // range of units, so one with four digits would freeze the page.)
  for (const code of Object.keys(p.info || {})) {
    if (!isCourseCode(code) || /\d{4}/.test((p.info[code] || {}).units)) delete p.info[code];
  }
  // (An elective slot's key: "s2.0.3", or "ge.E+WRT" in ge.js.)
  p.electives = (Array.isArray(p.electives) ? p.electives : []).filter(e => e && typeof e.key === "string" && /^[\w.+|-]{1,60}$/.test(e.key));
  for (const e of p.electives) {
    if (e.repeat && !isCourseCode(e.repeat)) delete e.repeat;
    if (e.program && !(/^[\w.-]{1,120}$/.test(e.program) && /^[\w.]{1,60}$/.test(e.at))) { delete e.program; delete e.at; }
  }
  p.firstYear = p.firstYear === 3 ? 3 : 1;
  p.cap = Math.min(30, Math.max(4, Number(p.cap) || defaultTermCap()));

  const seasons = (campusById(CAMPUS) || {}).terms === "Semesters" ? "FSU" : "FWSU";
  const read = slot => typeof slot === "string" ? /^(-?\d+)-([FWSU])$/.exec(slot) : null;
  const years = () => Object.values(p.placed).map(slot => read(slot) ? Number(read(slot)[1]) : p.firstYear);
  // (Graded courses in years 1 and 2 of a transfer plan with no college:
  // "not at a college" used to leave them there, out of sight.)
  if (p.firstYear === 3 && !p.college && years().some(year => year === 1 || year === 2)) makeFourYears(p);

  const first = p.college ? 1 : p.firstYear;
  // (Graded courses before the first year, where turning "transfer student" off
  // used to put them: the plan starts that much earlier, so they keep their terms.)
  const early = first - Math.min(first, ...Object.keys(p.placed).filter(code => p.grades[code] && read(p.placed[code]))
    .map(code => Number(read(p.placed[code])[1])));
  if (early > 0 && early <= MAX_YEARS) {
    const later = slot => read(slot) ? Number(read(slot)[1]) + early + "-" + read(slot)[2] : slot;
    for (const code of Object.keys(p.placed)) p.placed[code] = later(p.placed[code]);
    p.electives.forEach(e => { e.slot = later(e.slot); });
    p.startYear -= early;
    p.years += early;
  }
  const last = MAX_YEARS + 2;       // (a transfer plan starts in year 3)
  const nearest = function (slot, graded) {
    const term = read(slot);
    if (!term) return null;
    const year = Math.max(first, Number(term[1]));
    // (A transcript can go on past the years shown: transcript.js says so.)
    return (graded ? year : Math.min(last, year)) + "-" + (seasons.includes(term[2]) ? term[2] : "F");
  };
  for (const code of Object.keys(p.placed)) {
    p.placed[code] = nearest(p.placed[code], p.grades[code]);
    if (!p.placed[code]) delete p.placed[code];
  }
  p.electives.forEach(e => { e.slot = nearest(e.slot); });
  p.electives = p.electives.filter(e => e.slot);

  const slots = Object.values(p.placed).concat(p.electives.map(e => e.slot));
  const lastYear = Math.max(p.firstYear + (Math.round(Number(p.years)) || 4) - 1, ...slots.map(slot => Number(read(slot)[1])));
  p.years = Math.max(1, Math.min(last, lastYear) - p.firstYear + 1);
  if (slots.some(slot => slot.endsWith("U"))) p.summer = true;
  return p;
}

// A transfer plan becomes a four-year one that starts two years earlier, so
// courses keep their year numbers and their terms.
function makeFourYears(p) {
  delete p.college;
  p.firstYear = 1;
  p.startYear -= 2;
  p.years += 2;
}

// Undo (plan-share.js): the plan as it was saved before each change, newest
// last, while the page is open (up to 50 changes back).
const PLAN_HISTORY_LIMIT = 50;
let planHistory = [];
let planSavedJson = JSON.stringify(plan);

// Keep the version before this one for Undo. Returns the plan as text.
function rememberPlan() {
  const json = JSON.stringify(plan);
  if (json !== planSavedJson) {
    planHistory.push(planSavedJson);
    if (planHistory.length > PLAN_HISTORY_LIMIT) planHistory.shift();
    planSavedJson = json;
  }
  return json;
}

function loadPlan() {
  try {
    const saved = JSON.parse(localStorage.getItem(PLAN_KEY) || "null");
    if (saved && typeof saved === "object") return cleanPlan(saved);
  } catch (error) {
    // Storage unavailable or damaged: start empty.
  }
  return emptyPlan();
}

function savePlan() {
  // Grades may have changed what counts as done (app.js).
  if (typeof doneChanged === "function") doneChanged();
  const json = rememberPlan();
  try {
    localStorage.setItem(PLAN_KEY, json);
  } catch (error) {
    // Storage unavailable: the plan still works until the page is closed.
  }
}

/*
  The site open in two tabs: each has its own copy of the plan, the credit
  and the courses taken, and saves the whole copy. The browser sends this
  event to the other tabs when one of them saves; without taking the new
  version over, this tab's next change would erase it. Nothing is saved
  here, so two tabs can't answer each other forever. (The functions are in
  later files, loaded by the time another tab saves.)
*/
window.addEventListener("storage", function (event) {
  const changed = key => event.key === key || event.key === null;     // (null: everything was cleared)
  if (!changed(PLAN_KEY) && !changed(CREDIT_KEY) && !changed(SAVE_KEY)) return;
  if (changed(PLAN_KEY)) {
    plan = loadPlan();
    rememberPlan();
  }
  if (changed(CREDIT_KEY)) {
    credit = loadCredit();
    if (creditTable) moveRenamedExams();     // (saved by a tab that still has the old names)
  }
  if (changed(SAVE_KEY)) taken = loadTaken();
  redrawStudent();
});

// Draws again whatever shows the plan, the credit or the courses taken,
// after they came from somewhere else than a click here. Saves nothing and
// takes nothing out of the plan.
function redrawStudent() {
  creditCache = null;
  doneChanged();
  if (creditEl.box.open) fillCreditBox();
  if (!graph) return;
  draw();
  refreshPlan();
  drawTransfer();
  if (currentView === "map") {
    if (selected) showDetails(selected); else showMajorSummary();
  }
}
