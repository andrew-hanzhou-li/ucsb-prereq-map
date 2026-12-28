/*
  map-marks.js: "Taken" marks on the map.

  Part of the map (app.js), cut into files by section (the section numbers are
  the map (app.js)'s). All the site's scripts share one set of names, so a function
  here can call one in any other file; only code that runs while the
  page loads must use names from this file or from files loaded before it
  (index.html lists them in order).
*/

// ===========================================================================
// 2. "Taken" marks
// ===========================================================================

function toggleTaken(code) {
  switchTaken(code);
  doneChanged();
  saveTaken();
  updateTakenStatus();
  applyProgress();
  if (selected) showDetails(selected);
}

// Mark a course taken, or take the mark away (whichever of its codes has it).
function switchTaken(code) {
  const marked = codesOf(code).filter(c => taken.has(c));
  if (marked.length) marked.forEach(c => taken.delete(c)); else taken.add(code);
}

// A retired course: the program names it, but the current catalog no longer
// lists it (Riverside; last_catalog is the newest earlier catalog that did,
// from old_catalogs.py). It's never planned, but a student who took it before
// it was retired can mark it taken, and it counts.
function isRetired(code) {
  return !!(nodesById[code] && nodesById[code].retired);
}

function retiredNote(code) {
  const last = nodesById[code].last_catalog;
  return '<p class="retired-note"><span class="retired-flag">Retired</span> No longer offered: ' +
         (last ? "the " + escapeHtml(last) + " catalog was the last to list it. "
               : "the current catalog doesn't list it. ") +
         "Took it before it was retired? Mark it taken and it counts. " +
         "Took the course that replaced it? Mark that course instead.</p>";
}

// "Clear all marks", then an "Undo" in its place, as Clear plan has, so a
// slip of the finger costs nothing. Focus moves to Undo, since the button
// that had it is gone; the line is read out (aria-live in index.html).
let takenBeforeClear = null;

function clearTaken() {
  takenBeforeClear = new Set(taken);
  taken = new Set();
  marksChanged();
  el.takenStatus.innerHTML = 'Marks cleared. <button type="button" class="text-button" id="undo-clear-taken">Undo</button>';
  const undo = document.getElementById("undo-clear-taken");
  undo.addEventListener("click", undoClearTaken);
  undo.focus();
}

function undoClearTaken() {
  if (!takenBeforeClear) return;
  taken = takenBeforeClear;
  takenBeforeClear = null;
  marksChanged();
  const again = document.getElementById("clear-taken");
  if (again) again.focus();
}

function marksChanged() {
  doneChanged();
  saveTaken();
  updateTakenStatus();
  applyProgress();
  // The plan and the Transfer view count the marks too.
  if (currentView === "plan") refreshPlan();
  else if (currentView === "transfer") drawTransfer();
  else if (selected) showDetails(selected);
  else showMajorSummary();
}

// A course is done if it's ticked as taken, the student has credit for it
// from AP or another college (student.js), or it has a passing grade in the
// plan (grades.js).
function isDone(code) {
  return doneDirectly(code) || impliedDone().has(code);
}

function doneDirectly(code) {
  return codesOf(code).some(c => taken.has(c) || hasCredit(c) || passedCourse(c));
}

/*
  Online twins. Many courses have an online version with "W" in the
  subject: PSTATW 120A for PSTAT 120A, CMPSCW 8 for CMPSC 8, ENGR W 3 for
  ENGR 3. They're the same course, so the map shows one card ("or online
  PSTATW 120A"), and taking either counts for both. Davis writes it as a "V"
  after the number instead: SOC 100V for SOC 100.
    onlineBase("PSTATW 120A") -> "PSTAT 120A"   (null if not a twin)
    onlineTwin("PSTAT 120A")  -> "PSTATW 120A"  (null if it has none)
*/
let twinOfBase = {};

/*
  One course, several codes. Departments list a course together (COMPSCI C100,
  DATA C100 and STAT C100), and a department that changes its name gives its
  courses new codes (Davis's GEL 150A is EPS 150A now). The catalog says so, and
  build_graph.py writes the other codes into a course's `same_as`. It's one
  course: a student has it under one of its codes, it counts for a
  requirement that names another, and a list that names two counts it once.
    codesOf("DATA C100") -> ["COMPSCI C100", "DATA C100", "STAT C100"]
  The course's own code is among them, and so is its online twin.
    timesHeld(code)  how many times the student has it: once, whatever its codes,
                     except where it can be repeated ("with topic change") and the
                     student has it under two of them. UCLA's ENGL M191D and
                     GENDER M191D were two topics then, so they are two courses.
    ownName(code)    one name for a course, for lists of what the student has;
                     a course that can be repeated keeps the code it was taken under.
*/
let codesOfCourse = {};
let canRepeat = new Set();

function codesOf(code) {
  if (codesOfCourse[code]) return codesOfCourse[code];
  // (An online course the map doesn't have: ECONW 1 beside its ECON 1.)
  const base = onlineBase(code);
  return base ? codesOf(base).concat(code) : [code];
}

function timesHeld(code) {
  if (!canRepeat.has(code)) return 1;
  const has = c => Boolean(taken.has(c) || credit.transfer.includes(c) || (plan.placed[c] && !failedCourse(c)));
  return Math.max(1, codesOf(code).filter(has).length);
}

const ownName = code => canRepeat.has(code) ? code : codesOf(code)[0];

// The code under which a student has this course: of an attempt that failed and
// one that didn't, the one that didn't.
function placedAs(code, has) {
  const codes = [code].concat(codesOf(code));
  return codes.find(c => has(c) && !failedCourse(c)) || codes.find(has) || null;
}

// The other code a student has this course under, taken or planned; null if
// it's there under this one, or not at all.
function heldAs(code) {
  const as = placedAs(code, c => Boolean(taken.has(c) || hasCredit(c) || plan.placed[c]));
  return as === code ? null : as;
}

// The other code this planned course is planned under too, for the later of the
// two (an old plan or a link can have both): it counts once. Null if there's none.
function plannedTwice(code) {
  if (!plan.placed[code] || canRepeat.has(code) || failedCourse(code)) return null;
  const at = c => slotIndex(plan.placed[c]);
  return codesOf(code).find(c => c !== code && plan.placed[c] && !failedCourse(c) &&
                                 (at(c) < at(code) || (at(c) === at(code) && c < code))) || null;
}

// The code this course has in the plan: this one or another of its codes; null
// if it isn't planned.
function plannedAs(code) {
  return placedAs(code, c => Boolean(plan.placed[c]));
}

// "Same course as DATA C100 and STAT C100", for a course's panel. (Its online
// twin has its own line on the map.)
function otherCodesNote(code) {
  // (Nor the same code with other zeros, CHEM 01HLA.)
  const plain = c => c.replace(/ 0+/, " ");
  const others = codesOf(code).filter(c => c !== code && plain(c) !== plain(code) && c !== onlineTwin(code) && c !== onlineBase(code));
  if (!others.length) return "";
  const names = others.length > 1 ? others.slice(0, -1).join(", ") + " and " + others[others.length - 1] : others[0];
  return '<p class="note">Same course as ' + escapeHtml(names) + ". It counts once, whichever code you took it under" +
         (canRepeat.has(code) ? ", unless you took it again with another topic" : "") + ".</p>";
}

// (The codes joined so far are one array, shared by all of them.)
function joinSameCourse(a, b) {
  const one = codesOf(a), other = codesOf(b);
  if (one === other || a === b) return;
  const all = one.concat(other).sort();
  all.forEach(c => { codesOfCourse[c] = all; });
}

function onlineBase(code) {
  const match = String(code).match(CAMPUS === "ucd" ? /^(\S+) (\S+)V$/ : /^(.+?)\s?W (\S+)$/);
  if (!match) return null;
  const base = match[1] + " " + match[2];
  return nodesById[base] ? base : null;
}

function onlineTwin(code) {
  return twinOfBase[code] || null;
}

function findTwins() {
  twinOfBase = {};
  codesOfCourse = {};
  canRepeat = new Set((graph.repeats || []).concat(graph.nodes.filter(n => n.repeats).map(n => n.id)));
  for (const code of Object.keys(nodesById)) {
    const base = onlineBase(code);
    if (base) {
      twinOfBase[base] = code;
      joinSameCourse(base, code);
    }
    (nodesById[code].same_as || []).forEach(other => joinSameCourse(code, other));
  }
  // (Courses of a long list have no node: their other codes are in the graph's own table.)
  for (const [code, others] of Object.entries(graph.same_as || {})) others.forEach(other => joinSameCourse(code, other));
  canRepeat = new Set([...canRepeat].flatMap(codesOf));
}

/*
  Done by implication: the required prerequisites of a course that's done.
  If you passed ECON 10A, which needs "ECON 1 and 2", you have ECON 1 and 2
  in some form (AP, placement, another school), so they count as done for
  the map's "next" marks and the planner. Only prerequisites every way
  through need ("and"), not one option of a "one of" (passing CMPSC 16
  doesn't say which of CMPSC 8, ECE 3 or prior experience you had), and
  not "may be taken at the same time" ones. A course with an F or NP isn't
  one of them: passing the next course doesn't give credit for it.
  An AP score is not a course passed here, so it says less: French credit
  for FRNCH 4 covers FRNCH 3, but Macroeconomics (ECON 2) says nothing about
  ECON 1, which another exam gives (otherExamGives, student.js).
  Worked out once and kept until something changes (doneChanged).
*/
let impliedCache = null;

function impliedDone() {
  if (impliedCache) return impliedCache;
  impliedCache = new Set();
  // Add what the courses in `stack` need, and what those need.
  function follow(stack, leftOut) {
    while (stack.length) {
      const node = nodesById[stack.pop()];
      (function walk(req) {
        if (!req) return;
        if (req.type === "and") return req.items.forEach(walk);
        if (req.type !== "course" || req.concurrent || req.code === node.id) return;
        if (!impliedCache.has(req.code) && !doneDirectly(req.code) && !failingGrade(req.code) && !leftOut(req.code)) {
          impliedCache.add(req.code);
          if (nodesById[req.code]) stack.push(req.code);
        }
      })(node && node.requires);
    }
  }
  const done = Object.keys(nodesById).filter(doneDirectly);
  follow(done.filter(code => !onlyFromExam(code)), () => false);
  done.filter(onlyFromExam).forEach(code => follow([code], needed => otherExamGives(needed, code)));
  return impliedCache;
}

// Is a course done through an AP score alone (not passed here or at a college)?
function onlyFromExam(code) {
  return !codesOf(code).some(c => taken.has(c) || passedCourse(c) || credit.transfer.includes(c));
}

// Call after taken marks, credit, grades or the programs change.
function doneChanged() {
  impliedCache = null;
}

/*
  Have the prerequisites in a tree (from Part 2) been met?
    course     met if it's done (taken, or credit for it)
    all of     met if every part is met
    one of     met if any part is met
    condition  ("consent of instructor", "upper-division standing") can't be
               checked here, so it counts as met; the panel reminds you.
               (Except as an option in "one of": see below.)
*/
function isMet(node) {
  if (!node) return true;
  if (node.type === "course") return isDone(node.code);
  if (node.type === "condition") return true;
  if (node.type === "and") return node.items.every(isMet);
  // "One of": a condition option like "or an AP exam score" can't be checked,
  // so when there are course options, only a taken course counts.
  const courseOptions = node.items.filter(hasCourses);
  return (courseOptions.length ? courseOptions : node.items).some(isMet);
}

function hasCourses(node) {
  if (!node) return false;
  if (node.type === "course") return true;
  if (node.type === "condition") return false;
  return node.items.some(hasCourses);
}

// "Can take next": not taken yet, has course prerequisites, and they're all
// met. (Courses with no course prerequisites would always qualify, which
// isn't useful to highlight.)
function canTakeNext(course) {
  return !isDone(course.id) && hasCourses(course.requires) && isMet(course.requires);
}

function progressOf(code) {
  if (isDone(code)) return "taken";
  return canTakeNext(nodesById[code]) ? "ready" : "";
}

function applyProgress() {
  for (const button of el.stage.querySelectorAll(".box[data-code]")) {
    const code = button.dataset.code;
    button.classList.remove("taken", "ready");
    const progress = progressOf(code);
    if (progress) button.classList.add(progress);
    button.innerHTML = boxInnerHtml(code);
  }
}

function updateTakenStatus() {
  if (taken.size === 0) {
    el.takenStatus.innerHTML = "";
    return;
  }
  el.takenStatus.innerHTML = "You've marked " + taken.size + (taken.size === 1 ? " course" : " courses") +
    ' as taken. <button type="button" class="text-button" id="clear-taken">Clear all marks</button>';
  document.getElementById("clear-taken").addEventListener("click", clearTaken);
}

