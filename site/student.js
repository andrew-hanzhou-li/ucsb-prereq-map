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
*/
function examChoices() {
  const rows = Object.keys(credit.ap).map(exam => apRow(exam, credit.ap[exam])).filter(Boolean);
  return rows.flatMap(row => row.one_of || []).map(options => options.map(option => [].concat(option)));
}

function examSpent(code, counted, choices) {
  // (Also done or planned as a course of its own: then it doesn't need the exam.)
  const ownCourse = taken.has(code) || credit.transfer.includes(code) ||
                    (plan.placed[code] && !["F", "NP"].includes(plan.grades[code]));
  if (ownCourse) return false;
  return choices.some(function (options) {
    if (!options.some(option => option.includes(code))) return false;
    const together = counted.filter(c => options.some(option => option.includes(c))).concat(code);
    return !options.some(option => together.every(c => option.includes(c)));
  });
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
*/
const PLAN_KEY = storageKey("plan");   // campus.js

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
    if (saved && typeof saved === "object") return Object.assign(emptyPlan(), saved);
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
});
