/*
  planner.js: the Plan view, a quarter-by-quarter plan for the programs on
  screen.

  The page has two views of the same programs (app.js, showView):
    Map    the prerequisite map
    Plan   this file: a grid of years x quarters, and beside it the
           program's requirements with progress in each

  How a course gets placed when you click it (earliestSlot)
  ---------------------------------------------------------
  It goes in the first quarter, counting from Fall of year 1, where:
    1. its prerequisites are done (taken, or AP/college credit) or placed in
       an EARLIER quarter. "May be taken at the same time" prerequisites can
       be in the same quarter. A prerequisite that isn't in the plan at all
       doesn't hold the course back, but the course is flagged.
    2. the course is usually offered that quarter. The catalog lists this for
       only about 115 courses; the rest are assumed Fall, Winter and Spring.
       Summer is used only if "Plan summer quarters" is ticked.
    3. the quarter stays under the unit cap (16 by default; 19 at Santa Cruz).
  So ECON 1 -> Fall, ECON 2 (needs ECON 1) -> Winter, ECON 10A -> Spring.

  The catalog has no sample four-year plans in its data, and there's no
  public record of when students actually take courses, so placement uses
  only these three rules.

  Auto-fill
  ---------
  Places every required course not yet done or planned, in prerequisite
  order (the map's "column" from Part 4), plus the courses from other
  departments they need. For "take one of" requirements it uses an option
  already done or planned, or else the first one the catalog lists. Elective
  lists get labeled slots ("Elective: Area D electives"), placed from year 3
  on; click one to choose the actual course.

  Everything is saved in this browser (student.js) and can be shared as a
  link that carries the plan itself (no grades).

  The Plan view's code is in five files, by section: planner.js (1-3),
  plan-requirements.js (4), plan-grid.js (5-7), plan-autofill.js (8) and
  plan-share.js (9-10).
*/

// Berkeley and Merced use semesters (Fall, Spring, Summer); the rest quarters.
const SEMESTERS = typeof CAMPUS !== "undefined" && typeof campusById === "function" &&
  (campusById(CAMPUS) || {}).terms === "Semesters";
const QUARTERS = SEMESTERS ? [
  { key: "F", name: "Fall" },
  { key: "S", name: "Spring" },
  { key: "U", name: "Summer" },
] : [
  { key: "F", name: "Fall" },
  { key: "W", name: "Winter" },
  { key: "S", name: "Spring" },
  { key: "U", name: "Summer" },
];
// "quarter" or "semester", for the plan's wording.
const TERM_WORD = SEMESTERS ? "semester" : "quarter";
// The terms a course is assumed to run in when the catalog doesn't say.
const REGULAR_TERMS = QUARTERS.filter(q => q.key !== "U").map(q => q.name);
const ELECTIVE_UNITS = 4;     // units assumed for an elective slot

/*
  An elective slot is { id, key, slot, program, at }: a course still to choose
  from the list at `key`, in quarter `slot` (a key starting "ge." is a general
  education slot, ge.js). `program` and `at` say whose list it is, so it stays
  with that program when the programs change (slotKey, plan-requirements.js);
  slots saved before Dec 2026 don't have them. A repeat slot also has `repeat`, a
  course the catalog asks for more than once (six quarters of the MUS A 42
  ensemble): it counts that course's units, and needs no choosing.
*/
function slotUnits(e) {
  return e.repeat ? unitsOf(e.repeat) : ELECTIVE_UNITS;
}

// "1 course", "8 elective slots".
function howMany(n, what) {
  return n + " " + what + (n === 1 ? "" : "s");
}

function slotTitle(e) {
  // (A GE slot's key starts "ge.": ge.js.)
  if (typeof isGeSlot === "function" && isGeSlot(e)) return geSlotTitle(e.key);
  if (e.repeat) return e.repeat + " again";
  return slotKey(e) ? electiveLabel(slotKey(e)) : slotProgramName(e) + " elective";
}

/*
  The same in the plan's narrow cells: "Elective", or a short name that says
  more ("Area F elective", "Modern Literature"). The full name is one click
  away in the panel, and in the box that shows while you point at it.
*/
function slotShortTitle(e) {
  if (e.repeat || e.key.startsWith("ge.")) return slotTitle(e);
  const full = slotTitle(e).replace(/^\(?\w{1,2}[).:]\s+/, "");      // without "(2) " or "b: "
  const part = /^(Area|Group) \S+/.exec(full);
  if (part) return part[0] + " elective";
  // "Three additional courses" and the like name no subject.
  const isRule = /elective|^(one|two|three|four|five|six|seven|eight|nine|ten|select|plus|additional|other)\b/i.test(full);
  return isRule || full.length > 28 ? "Elective" : full;
}

const planEl = {
  area: document.getElementById("plan-area"),
  reqs: document.getElementById("plan-reqs"),
  grid: document.getElementById("plan-grid"),
  start: document.getElementById("plan-start"),
  transfer: document.getElementById("plan-transfer"),
  summer: document.getElementById("plan-summer"),
  cap: document.getElementById("plan-cap"),
  autofill: document.getElementById("plan-autofill"),
  share: document.getElementById("plan-share"),
  download: document.getElementById("plan-download"),
  print: document.getElementById("plan-print"),
  clear: document.getElementById("plan-clear"),
  message: document.getElementById("plan-message"),
};

let planSelected = null;      // course code (or elective slot id) shown in the panel

// Print (or "Save as PDF" in the print box): the grid first, then every
// requirement section open, for an advisor meeting. The print rules are in
// style.css (@media print).
function printPlan() {
  const closed = Array.from(planEl.reqs.querySelectorAll("details:not([open])"));
  closed.forEach(d => { d.open = true; });
  window.addEventListener("afterprint", function () { closed.forEach(d => { d.open = false; }); }, { once: true });
  window.print();
}

// ===========================================================================
// 1. Quarters
// ===========================================================================

// Every quarter in the plan, in order: [{ id: "1-F", year: 1, q: "F" }, …]
// A transfer student who plans their community college years (Transfer
// view, plan.college) has them as years 1 and 2, before the UC's years 3
// and 4; those slots are marked `college`.
function planSlots() {
  const list = [];
  for (let year = planStartYear(); year < plan.firstYear + plan.years; year++) {
    for (const quarter of QUARTERS) {
      if (quarter.key === "U" && !plan.summer) continue;
      list.push({ id: year + "-" + quarter.key, year: year, q: quarter.key, college: year < plan.firstYear });
    }
  }
  return list;
}

// The first year in the grid: 1, or 3 for a transfer plan without its
// community college years.
function planStartYear() {
  return plan.firstYear === 3 && plan.college ? 1 : plan.firstYear;
}

// A slot id ("1-F") or slot in the community college years.
function atCollege(slot) {
  const year = typeof slot === "string" ? Number(slot.split("-")[0]) : slot.year;
  return Boolean(plan.college) && year < plan.firstYear;
}

// A course fits a term's season: at the community college any term does
// (its own schedule isn't known here), at the UC the usual terms.
function offeredInSlot(code, slot) {
  return atCollege(slot) ? (slot.q !== "U" || plan.summer) : offeredIn(code, slot.q);
}

function slotIndex(id) {
  return planSlots().findIndex(s => s.id === id);
}

// "1-F" -> "Fall 2026"; Winter, Spring and Summer fall in the next calendar year.
function slotName(id) {
  const [year, q] = id.split("-");
  const quarter = QUARTERS.find(x => x.key === q);
  const calendar = plan.startYear + (Number(year) - plan.firstYear) + (q === "F" ? 0 : 1);
  return quarter.name + " " + calendar;
}

function yearName(year) {
  const first = plan.startYear + (year - plan.firstYear);
  return "Year " + year + ", " + first + "–" + String(first + 1).slice(2);
}

/*
  The quarter in session at `now`, as slotName writes it ("Fall 2026"), or
  null in summer when summer quarters aren't planned. After fall finals
  (mid-December) it's the coming winter. Dates are approximate: UC quarters
  start in late September, early January and late March. The date is
  California's, wherever the student is.
*/
function currentQuarterName(now) {
  const parts = {};
  for (const part of new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles",
       year: "numeric", month: "numeric", day: "numeric" }).formatToParts(now)) {
    parts[part.type] = Number(part.value);
  }
  const year = parts.year;
  const monthDay = parts.month * 100 + parts.day;
  if (SEMESTERS) {
    // (Semesters: fall from late August, spring from mid-January, summer from late May.)
    if (monthDay >= 1220) return "Spring " + (year + 1);
    if (monthDay >= 820) return "Fall " + year;
    if (monthDay >= 520) return plan.summer ? "Summer " + year : null;
    return "Spring " + year;
  }
  if (monthDay >= 1215) return "Winter " + (year + 1);
  if (monthDay >= 920) return "Fall " + year;
  if (monthDay >= 620) return plan.summer ? "Summer " + year : null;
  if (monthDay >= 325) return "Spring " + year;
  return "Winter " + year;
}

// ===========================================================================
// 2. Facts about a course
// ===========================================================================

/*
  Courses already in the plan may come from a program that's no longer on
  screen, so the plan keeps each placed course's title and units
  (plan.info) and uses them when the course isn't in the current graph.
*/
function courseInfo(code) {
  // (A GE course outside the major: its facts from ge.json, ge.js.)
  const savedFor = c => (plan.info || {})[c] || (typeof geCourseInfo === "function" && geCourseInfo(c)) || null;
  let node = nodesById[code];
  let saved = node ? null : savedFor(code);
  // (Nothing known under this code, one the map doesn't have or an old one:
  // what's known under another of its codes. HUM GEN CM113 is SOC GEN M113, 2 units.)
  if (!saved && !(node && node.title)) {
    const others = codesOf(code).filter(c => c !== code);
    node = others.map(c => nodesById[c]).find(n => n && n.title) || node;
    if (!node) saved = others.map(savedFor).find(Boolean) || {};
  }
  if (node) return { title: node.title, units: node.units, offered: node.offered || [], requires: node.requires, level: node.level, url: node.url };
  // (A course of a list too long for the map: the graph has its units when they aren't 4.)
  const listed = graph && graph.pool_units ? codesOf(code).map(c => graph.pool_units[c]).find(Boolean) : null;
  return { title: saved.title || "", units: listed || saved.units || "4", offered: saved.offered || [], requires: null, level: "" };
}

// "4" -> [4, 4]; "1-4" -> [1, 4]; "" -> [4, 4] (assume 4 if the catalog has none)
function unitRange(code) {
  const text = String(courseInfo(code).units || "");
  const match = text.match(/^(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?$/);
  if (!match) return [4, 4];
  const low = Number(match[1]);
  return [low, match[2] ? Number(match[2]) : low];
}

// Units counted for a course: the student's choice for a variable-unit
// course, otherwise the catalog's (the smallest, for a range they haven't set).
// A graded course keeps the units it was taken for (from the transcript),
// even if the catalog has changed them since.
function unitsOf(code) {
  const range = unitRange(code);
  // (Planned, or marked as taken, under another of its codes: the units chosen there.)
  const planned = (plan.placed[code] ? code : plannedAs(code)) || [code].concat(codesOf(code)).find(c => plan.units[c] !== undefined) || code;
  const chosen = plan.units[planned];
  if (plan.grades[planned] && chosen !== undefined) return chosen;
  if (chosen >= range[0] && chosen <= range[1]) return chosen;
  return range[0];
}

// The quarters a course is usually offered: the catalog's list, or
// Fall/Winter/Spring when it doesn't say. Summer only if the student plans summers.
function offeredList(code) {
  const listed = courseInfo(code).offered;
  return listed.length ? listed : REGULAR_TERMS;
}

// These catalogs almost never say that a course runs in summer, so there any
// course may go in a summer quarter. Elsewhere the list decides.
const SUMMER_NOT_LISTED = ["ucsb", "ucb", "ucsc"];

function offeredIn(code, q) {
  if (q === "U") {
    const listed = courseInfo(code).offered;
    return plan.summer && (SUMMER_NOT_LISTED.includes(CAMPUS) || !listed.length || listed.includes("Summer"));
  }
  const name = QUARTERS.find(x => x.key === q).name;
  return offeredList(code).includes(name);
}

function offeredText(code) {
  const listed = courseInfo(code).offered;
  return listed.length ? listed.join(", ") : "not listed in the catalog (assumed " + REGULAR_TERMS.join(", ") + ")";
}

// ===========================================================================
// 3. Prerequisites in time
// ===========================================================================

function quarterUnits(slotId, except) {
  let total = 0;
  for (const code of Object.keys(plan.placed)) {
    if (plan.placed[code] === slotId && code !== except) total += unitsOf(code);
  }
  for (const slot of plan.electives || []) {
    if (slot.slot === slotId && slot.id !== except) total += slotUnits(slot);
  }
  return total;
}

// Done before quarter number `index`? Done means taken or credited (isDone,
// app.js); or planned for an earlier quarter (the same one, if concurrent).
function readyBy(code, index, concurrent) {
  if (isDone(code)) return true;
  // (Its other codes do as well, as in inPlanOrDone below.)
  return codesOf(code).some(function (c) {
    if (!plan.placed[c] || failedCourse(c)) return false;
    const at = slotIndex(plan.placed[c]);
    return at >= 0 && (concurrent ? at <= index : at < index);
  });
}

function inPlanOrDone(code) {
  return isDone(code) || codesOf(code).some(c => plan.placed[c]);
}

// Done, or done once the plan is followed: a failed course (F or NP) is in
// the plan but meets nothing. (inPlanOrDone still says it's there, so
// Auto-fill and the pick lists don't place it again, which would move it.)
function willBeDone(code) {
  return isDone(code) || codesOf(code).some(c => plan.placed[c] && !failedCourse(c));
}

// Does a course count toward a requirement? While Auto-fill works, a failed
// one does, so nothing is added in its place (another option of a "one of",
// a second track): taking it again is the student's to plan.
let autoFilling = false;
function countsInPlan(code) {
  return autoFilling ? inPlanOrDone(code) : willBeDone(code);
}

// The student's own courses that a transcript is placing again
// (rebuildAfterTranscript): only then may Auto-fill move them into order.
let placingAgain = new Set();

// How many courses a part of a prerequisite tree would add to the plan:
// its courses not planned or done, with their own prerequisites, a few
// levels deep ("one of": the cheapest option). `seen` counts each once.
// Courses in `skip` (options of a list Auto-fill chose against) are never
// added there, so they add nothing.
function addedCost(node, seen, depth, skip) {
  if (!node || node.type === "condition") return 0;
  if (node.type === "course") {
    const code = node.code;
    if (seen.has(code) || inPlanOrDone(code) || retired(code) || (skip && skip.has(code))) return 0;
    seen.add(code);
    const info = nodesById[code];
    return 1 + (info && depth < 4 ? addedCost(info.requires, seen, depth + 1, skip) : 0);
  }
  if (node.type === "or") {
    const options = node.items.filter(hasCourses);
    if (!options.length) return 0;
    return Math.min(...options.map(o => addedCost(o, new Set(seen), depth, skip)));
  }
  return (node.items || []).reduce((sum, item) => sum + addedCost(item, seen, depth, skip), 0);
}

// Would this part of a prerequisite tree add a course with no term in the
// recent schedule (a new course, like Merced's CHE 150)? ("one of": only
// if every option would.)
function addsUnscheduled(node, depth, skip) {
  if (!node || node.type === "condition") return false;
  if (node.type === "course") {
    const code = node.code;
    if (inPlanOrDone(code) || retired(code) || (skip && skip.has(code))) return false;
    const info = nodesById[code];
    if (!info) return false;
    if (!(info.offered || []).length) return true;
    return depth < 4 && addsUnscheduled(info.requires, depth + 1, skip);
  }
  if (node.type === "or") {
    const options = node.items.filter(hasCourses);
    return options.length > 0 && options.every(o => addsUnscheduled(o, depth, skip));
  }
  return (node.items || []).some(item => addsUnscheduled(item, depth, skip));
}

// A requirement's items without online twins whose base course is listed
// too: "PSTAT 120A or PSTATW 120A" is one course for counting and listing.
function withoutTwins(items) {
  const codes = new Set(items.filter(i => i.type === "course").map(i => i.code));
  return items.filter(i => !(i.type === "course" && i.code && onlineBase(i.code) && codes.has(onlineBase(i.code))));
}

// Could this part of a prerequisite tree be met by what's done or planned?
// "ECE 15A and (ECE 2A or ECE 10A + 10AL)" can, with 15A, 10A and 10AL
// planned, even though ECE 2A isn't.
function retired(code) {
  return !isDone(code) && !!nodesById[code] && nodesById[code].status === "not_in_catalog";
}

function plannable(node) {
  return canBeMet(node, inPlanOrDone);
}

function canBeMet(node, have) {
  if (!node || node.type === "condition") return true;
  if (node.type === "course") return have(node.code, node.concurrent) || retired(node.code);
  if (node.type === "and") return node.items.every(item => canBeMet(item, have));
  return node.items.filter(hasCourses).some(item => canBeMet(item, have));
}

/*
  Are a course's prerequisites met by quarter number `index`?
  `relaxed` is for choosing where to put a course: a prerequisite that isn't
  in the plan at all doesn't stop it (it would never be met); the course is
  flagged instead (missingPrereqs).
*/
function metAt(node, index, self, relaxed) {
  if (!node) return true;
  if (node.type === "condition") return true;
  if (node.type === "course") {
    if (node.code === self) return true;
    // A requisite naming a course no longer in the catalog (UCLA's LIFESCI
    // 23L, replaced by 7L) can't be planned, so it doesn't hold a course back.
    if (retired(node.code)) return true;
    if (relaxed && !willBeDone(node.code)) return true;
    return readyBy(node.code, index, node.concurrent);
  }
  if (node.type === "and") return node.items.every(item => metAt(item, index, self, relaxed));
  if (hasPlacementOption(node)) return true;
  // "One of": only course options count when there are some. If none of the
  // options is planned or done yet, a relaxed check lets it through.
  const options = node.items.filter(hasCourses);
  if (!options.length) return true;
  const available = options.filter(option => canBeMet(option, willBeDone));
  if (!available.length) return relaxed;
  // (An option the student has planned or done is the way in: a retired
  // option beside it doesn't meet the "one of" by itself. Irvine's CHEM 51A
  // needs CHEM 1C, H2C, M2C or M3C; H2C and M3C are retired, and with M2C
  // planned, CHEM 51A waits for it.)
  const chosen = available.filter(option => coursesIn(option).length &&
                                            coursesIn(option).every(c => willBeDone(c) && !retired(c)));
  return (chosen.length ? chosen : available).some(option => metAt(option, index, self, false));
}

// The prerequisites not met for a course where it's planned, as words:
// ["ECON 1 (not in your plan)", "MATH 3B (planned for the same quarter)"].
function missingPrereqs(code) {
  const slot = plan.placed[code];
  if (!slot) return [];
  // A course already passed (or ticked as taken, or credited) is never
  // flagged: whatever it needed, the student evidently had. Nor is one that
  // was failed: that attempt is over (it has its own mark, failedNote).
  if (isDone(code) || failedCourse(code)) return [];
  const index = slotIndex(slot);
  const requires = courseInfo(code).requires;
  const missing = [];
  const standing = standingYear(code);
  if (standing && Number(slot.split("-")[0]) < standing.year) {
    missing.push(standing.words + " (year " + standing.year + " or later)");
  }
  if (metAt(requires, index, code, false)) return missing;
  function why(c) {
    const as = plannedAs(c);
    if (!as) return c + " (not in your plan)";
    if (failedCourse(as)) return c + " (failed, take it again)";
    return c + " (planned " + (as === c ? "" : "as " + as + " ") + "for " + slotName(plan.placed[as]) + ")";
  }
  function collect(node) {
    if (!node || node.type === "condition") return;
    if (node.type === "course") {
      if (node.code !== code && !retired(node.code) && !readyBy(node.code, index, node.concurrent)) missing.push(why(node.code));
    } else if (node.type === "and") {
      node.items.forEach(collect);
    } else if (!metAt(node, index, code, false)) {
      const options = node.items.filter(hasCourses).map(option =>
        coursesIn(option).map(c => failedCourse(c) ? c + " (failed)" : c).join(" and "));
      missing.push("one of " + options.join(", or "));
    }
  }
  collect(requires);
  return missing;
}

/*
  Class standing as a year of the plan. The catalog's prerequisites include
  conditions like "senior standing" (parsed in Part 2 as kind "standing").
  UCSB counts standing by units, but for a plan it maps onto years:
    senior                                   year 4 or later
    junior, upper-division                   year 3 or later
    sophomore, "not open to freshmen"        year 2 or later
  Year numbers are the plan's, so a transfer student (who starts in year 3)
  is already a junior. Only conditions every way through the prerequisites
  need (not one option of a "one of") count. Graduate standing and
  freshman standing don't set a minimum year in a bachelor's plan.
  Returns { year, words } or null.
*/
function standingYear(code) {
  let best = null;
  (function walk(node) {
    if (!node) return;
    if (node.type === "and") return node.items.forEach(walk);
    if (node.type !== "condition" || node.kind !== "standing") return;
    const text = (node.text || "").toLowerCase();
    let found = null;
    if (/senior/.test(text)) found = { year: 4, words: "senior standing" };
    else if (/junior|upper[- ]division/.test(text)) found = { year: 3, words: "upper-division standing" };
    else if (/sophomore|not open to freshm/.test(text)) found = { year: 2, words: "sophomore standing" };
    if (found && (!best || found.year > best.year)) best = found;
  })(courseInfo(code).requires);
  return best;
}

/*
  The earliest year the planner itself puts a course in: its standing
  (above), and for an upper-division course (numbered 100 and up) no
  earlier than year 2 even without a standing condition. ECE 139 only says
  "open to EE and CE majors", but the department's 4-year plan has it in
  sophomore Spring. The student can still drag a course earlier; only a
  standing condition then shows "!".
*/
function placementYear(code) {
  const standing = standingYear(code);
  let year = standing ? standing.year : 1;
  // (A course the catalog no longer lists has no level: UC numbers 100-199
  // are upper division.)
  const number = parseInt((/\s(\d+)/.exec(code) || [])[1], 10);
  const level = courseInfo(code).level || (number >= 100 && number < 200 ? "upper" : "");
  if (level === "upper") year = Math.max(year, 2);
  // Community colleges teach only lower-division courses: an upper-division
  // one waits for the UC years.
  if (level !== "lower" && planStartYear() < plan.firstYear) year = Math.max(year, plan.firstYear);
  return year;
}

/*
  The first quarter that's still open for planning: the one after the last
  quarter with a graded course (finished, or In Progress). Quarters up to
  then are the past, filled from a transcript or by hand; the planner
  never puts new courses there.
*/
function firstOpenIndex() {
  let last = -1;
  for (const code of Object.keys(plan.grades)) {
    if (plan.placed[code]) last = Math.max(last, slotIndex(plan.placed[code]));
  }
  return last + 1;
}

/*
  The first quarter (from `fromIndex` on) where a course fits: its
  prerequisites come earlier, it's usually offered then, it's not before
  its earliest year (placementYear), and the quarter stays under the unit
  cap. null if no quarter in the plan fits.
*/
function earliestSlot(code, fromIndex, partners) {
  const slots = planSlots();
  const together = [code].concat(partners || []);
  const units = together.reduce((sum, c) => sum + unitsOf(c), 0);
  for (let i = Math.max(fromIndex || 0, firstOpenIndex()); i < slots.length; i++) {
    if (together.some(c => slots[i].year < placementYear(c) || !offeredInSlot(c, slots[i]))) continue;
    if (quarterUnits(slots[i].id, code) + units > plan.cap) continue;
    if (!together.every(c => metAt(courseInfo(c).requires, i, c, true))) continue;
    return slots[i].id;
  }
  return null;
}

/*
  Courses that must be taken with this one, and that need it in turn: PHYS
  5B requires concurrent PHYS 5M, and PHYS 5M requires concurrent PHYS 5B.
  Placed one at a time, each waits for the other and the pair drifts later
  each time the plan is repaired; so they are placed together.
*/
function concurrentPartners(code) {
  const partners = [];
  (function walk(node) {
    if (!node) return;
    if (node.type === "and") return node.items.forEach(walk);
    if (node.type !== "course" || !node.concurrent || node.code === code || inPlanOrDone(node.code)) return;
    if (!nodesById[node.code] && !courseInfo(node.code).title) return;
    const back = courseInfo(node.code).requires;
    let mutual = false;
    (function find(n) {
      if (!n || mutual) return;
      if (n.type === "course") { if (n.code === code && n.concurrent) mutual = true; return; }
      if (n.type === "and") n.items.forEach(find);
    })(back);
    if (mutual) partners.push(node.code);
  })(courseInfo(code).requires);
  return partners;
}

// Put a course in its earliest quarter, adding years if the plan is full.
// Returns the quarter, or null.
function placeCourse(code) {
  const yearsBefore = plan.years;
  let partners = concurrentPartners(code);
  let slot = earliestSlot(code, 0, partners);
  while (!slot && plan.years + plan.firstYear - 1 < MAX_YEARS) {
    plan.years += 1;
    slot = earliestSlot(code, 0, partners);
  }
  if (!slot && partners.length) {
    // (The pair fits nowhere together: the course goes on its own.)
    partners = [];
    slot = earliestSlot(code);
  }
  if (!slot) {
    // Adding years didn't help (e.g. a summer-only course with summers off),
    // so don't leave the plan stretched to the limit
    plan.years = yearsBefore;
    return null;
  }
  [code].concat(partners).forEach(c => {
    plan.placed[c] = slot;
    delete (plan.auto || {})[c];           // auto-fill marks its own afterwards
    if (autoFilling && c !== code) (plan.auto = plan.auto || {})[c] = true;     // (but knows of no lab placed with it)
    const info = courseInfo(c);
    plan.info = plan.info || {};
    plan.info[c] = { title: info.title, units: info.units, offered: info.offered };
  });
  return slot;
}

