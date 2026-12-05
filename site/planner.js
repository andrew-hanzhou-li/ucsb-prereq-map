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
const MAX_YEARS = 8;
const ELECTIVE_UNITS = 4;     // units assumed for an elective slot

/*
  An elective slot is { id, key, slot }: a course still to choose from the
  list at `key`, in quarter `slot`. A repeat slot also has `repeat`, a
  course the catalog asks for more than once (six quarters of the MUS A 42
  ensemble): it counts that course's units, and needs no choosing.
*/
function slotUnits(e) {
  return e.repeat ? unitsOf(e.repeat) : ELECTIVE_UNITS;
}

function slotTitle(e) {
  return e.repeat ? e.repeat + " again" : electiveLabel(e.key);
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
function planSlots() {
  const list = [];
  for (let year = plan.firstYear; year < plan.firstYear + plan.years; year++) {
    for (const quarter of QUARTERS) {
      if (quarter.key === "U" && !plan.summer) continue;
      list.push({ id: year + "-" + quarter.key, year: year, q: quarter.key });
    }
  }
  return list;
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
  const node = nodesById[code];
  if (node) return { title: node.title, units: node.units, offered: node.offered || [], requires: node.requires, level: node.level, url: node.url };
  const saved = (plan.info || {})[code] || {};
  return { title: saved.title || "", units: saved.units || "4", offered: saved.offered || [], requires: null, level: "" };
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
function unitsOf(code) {
  const range = unitRange(code);
  const chosen = plan.units[code];
  if (chosen >= range[0] && chosen <= range[1]) return chosen;
  return range[0];
}

// The quarters a course is usually offered: the catalog's list, or
// Fall/Winter/Spring when it doesn't say. Summer only if the student plans summers.
function offeredList(code) {
  const listed = courseInfo(code).offered;
  return listed.length ? listed : REGULAR_TERMS;
}

function offeredIn(code, q) {
  if (q === "U") return plan.summer;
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
  const slot = plan.placed[code];
  if (!slot) return false;
  const at = slotIndex(slot);
  return at >= 0 && (concurrent ? at <= index : at < index);
}

function inPlanOrDone(code) {
  return isDone(code) || [code, onlineTwin(code), onlineBase(code)].some(c => c && plan.placed[c]);
}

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
  if (!node || node.type === "condition") return true;
  if (node.type === "course") return inPlanOrDone(node.code) || retired(node.code);
  if (node.type === "and") return node.items.every(plannable);
  return node.items.filter(hasCourses).some(plannable);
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
    if (relaxed && !inPlanOrDone(node.code)) return true;
    return readyBy(node.code, index, node.concurrent);
  }
  if (node.type === "and") return node.items.every(item => metAt(item, index, self, relaxed));
  if (hasPlacementOption(node)) return true;
  // "One of": only course options count when there are some. If none of the
  // options is planned or done yet, a relaxed check lets it through.
  const options = node.items.filter(hasCourses);
  if (!options.length) return true;
  const available = options.filter(plannable);
  if (!available.length) return relaxed;
  // (An option the student has planned or done is the way in: a retired
  // option beside it doesn't meet the "one of" by itself. Irvine's CHEM 51A
  // needs CHEM 1C, H2C, M2C or M3C; H2C and M3C are retired, and with M2C
  // planned, CHEM 51A waits for it.)
  const chosen = available.filter(option => coursesIn(option).length &&
                                            coursesIn(option).every(c => inPlanOrDone(c) && !retired(c)));
  return (chosen.length ? chosen : available).some(option => metAt(option, index, self, false));
}

// The prerequisites not met for a course where it's planned, as words:
// ["ECON 1 (not in your plan)", "MATH 3B (planned for the same quarter)"].
function missingPrereqs(code) {
  const slot = plan.placed[code];
  if (!slot) return [];
  // A course already passed (or ticked as taken, or credited) is never
  // flagged: whatever it needed, the student evidently had.
  if (isDone(code)) return [];
  const index = slotIndex(slot);
  const requires = courseInfo(code).requires;
  const missing = [];
  const standing = standingYear(code);
  if (standing && Number(slot.split("-")[0]) < standing.year) {
    missing.push(standing.words + " (year " + standing.year + " or later)");
  }
  if (metAt(requires, index, code, false)) return missing;
  function why(c) {
    if (!plan.placed[c]) return c + " (not in your plan)";
    return c + " (planned for " + slotName(plan.placed[c]) + ")";
  }
  function collect(node) {
    if (!node || node.type === "condition") return;
    if (node.type === "course") {
      if (node.code !== code && !retired(node.code) && !readyBy(node.code, index, node.concurrent)) missing.push(why(node.code));
    } else if (node.type === "and") {
      node.items.forEach(collect);
    } else if (!metAt(node, index, code, false)) {
      const options = node.items.filter(hasCourses).map(option => coursesIn(option).join(" and "));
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
    if (together.some(c => slots[i].year < placementYear(c) || !offeredIn(c, slots[i].q))) continue;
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
    const info = courseInfo(c);
    plan.info = plan.info || {};
    plan.info[c] = { title: info.title, units: info.units, offered: info.offered };
  });
  return slot;
}

// ===========================================================================
// 4. Requirements and progress
// ===========================================================================

/*
  Progress through a requirement, as { have, need }:
    course           need 1; have 1 if it's done or planned
    all of           the sum of its parts
    choose N         need N; have = how many of its parts are complete
                     (or planned), plus elective slots for it, up to N
    N units from     need N units; have = units done or planned, up to N
    text             nothing to count
*/
/*
  Each course counts toward one requirement. "Two lab courses" and "five
  electives, labs included" are two groups that share courses; counted on
  their own, two labs would fill both and the student would look done three
  courses early. So before counting, every course done or planned is given
  to one group:
    - groups are a single required course, a "choose N" list (its courses),
      or an "N units from" list (every course inside it);
    - the narrowest group goes first (a required course before a list of
      40), so a course lands where it's needed most;
    - a list takes only as many courses as it needs, leaving the rest free.
  Each program of a double major is counted on its own: a course may count
  toward both majors.
  The result maps a course's place in the tree ("s1.3.0") to true, and a
  units list's place to the courses it took.
*/
let activeAllocation = null;    // set while drawing, so it's worked out once

function allocateCourses() {
  const sectionsByProgram = {};
  const labels = (graph.major.programs || []).map(p => p.label);
  graph.major.sections.forEach(function (section, i) {
    const program = labels.length > 1 ? (labels.find(l => section.name.startsWith(l + " — ")) || "") : "";
    (sectionsByProgram[program] = sectionsByProgram[program] || []).push(["s" + i, section.requirement]);
  });
  const counted = {};
  const countedSomewhere = new Set();
  Object.defineProperty(counted, "somewhere", { value: countedSomewhere });   // every course counted anywhere
  for (const sections of Object.values(sectionsByProgram)) {
    const groups = [];
    const oneOf = new Set();      // places of "one of" choices: their options never meet
    // A requirement marked may_share ("the practicum may be the same course
    // as Field Research") counts its courses without using them up.
    // `outright`: reached only through "all of" groups. A course required
    // outright in two places (PSTAT 120A-B in Mathematics BA's core and its
    // statistics concentration) is taken once and counts in both.
    function visit(node, key, share, outright) {
      if (!node || node.optional) return;
      share = share || !!node.may_share;
      outright = outright !== false && node.type !== "choose" && node.type !== "units";
      if (node.type === "choose" && node.count === 1) oneOf.add(key);
      if (node.type === "course") {
        if (node.code) groups.push({ kind: "course", key: key, need: 1, share: share, outright: outright,
                                     options: [{ code: node.code, key: key }] });
        return;
      }
      if (!node.items) return;
      const kept = withoutTwins(node.items);
      if (node.type === "units") {
        const options = coursesInRequirement(node).map(code => ({ code: code, key: key }));
        groups.push({ kind: "units", key: key, need: node.units, share: share, options: options, limits: node.limits || [] });
        return;
      }
      if (node.type === "choose") {
        const options = [];
        node.items.forEach(function (item, i) {
          if (!kept.includes(item)) return;
          // (A course may stand for a series: Japanese 100S counts as 100A-B-C.)
          if (item.type === "course") { if (item.code) options.push({ code: item.code, key: key + "." + i, weight: item.weight || 1 }); }
          else visit(item, key + "." + i, share, false);
        });
        if (options.length) groups.push({ kind: "choose", key: key, need: node.count, share: share, options: options,
                                          limits: node.limits || [], minUnits: node.min_units || 0 });
        return;
      }
      node.items.forEach((item, i) => { if (kept.includes(item)) visit(item, key + "." + i, share, outright); });
    }
    sections.forEach(([key, requirement]) => visit(requirement, key, false));
    groups.forEach((g, order) => { g.order = order; });
    // (On a tie, a course required by name goes before a list that also
    // names it: CIVENG 93 is required outright, and is also one option of a
    // "two of" list whose other options are lists of their own.)
    const rank = g => g.kind === "course" ? 0 : 1;
    groups.sort((a, b) => (a.options.length - b.options.length) || (rank(a) - rank(b)) || (a.order - b.order));
    const usedAt = {};      // course -> the places it already counts
    const same = code => onlineBase(code) || code;     // a course and its online twin are one course
    // Two places in different options of one "one of" choice can share a
    // course: MATH 20D is in both "MATH 20A-E" and "honors MATH 31AH-CH +
    // 20D", and a student takes only one of the two.
    function apart(a, b) {
      const x = a.split("."), y = b.split(".");
      let i = 0;
      while (i < x.length && i < y.length && x[i] === y[i]) i += 1;
      return i < x.length && i < y.length && oneOf.has(x.slice(0, i).join("."));
    }
    const outrightAt = new Set();
    const free = (code, key, outright) => (usedAt[same(code)] || []).every(other =>
      apart(other, key) || (outright && outrightAt.has(other)));
    // Each list's count so far, and how many of each limit's courses it has.
    const state = new Map(groups.map(g => [g, { got: 0, units: 0, usedIn: (g.limits || []).map(() => 0) }]));
    // How much a course adds to a limit: units for "up to 8 units of CS 188",
    // else one course (or the series it stands for).
    const measure = (limit, option) => limit.units ? unitsOf(option.code) : (option.weight || 1);
    // A list is full at its count, or past it while a unit minimum ("six courses,
    // 24 units") isn't met yet.
    const full = group => state.get(group).got >= group.need && !(group.minUnits && state.get(group).units < group.minUnits);
    const allowed = function (group, option) {
      const { got, usedIn } = state.get(group);
      const step = group.kind === "units" ? unitsOf(option.code) : (option.weight || 1);
      return (group.limits || []).every(function (limit, i) {
        const inside = limit.codes.includes(option.code);
        // (In a list counted in units, a unit cap counts what's left of it: an
        // 8-unit EE BIOL 124A counts 4 under "only 4 units of 124A".)
        if (limit.most !== undefined) return !inside || (group.kind === "units" && limit.units ? usedIn[i] < limit.most
                                                                                       : usedIn[i] + measure(limit, option) <= limit.most);
        // Keep room for what an "at least" still needs (in the list's own measure).
        const still = Math.max(0, limit.least - usedIn[i]);
        const room = group.kind === "units" ? (limit.units ? still : still * 4) : (limit.units ? Math.ceil(still / 4) : still);
        return inside || group.need - got - step >= room;
      });
    };
    const take = function (group, option) {
      const st = state.get(group);
      if (full(group)) return false;
      if (!inPlanOrDone(option.code) || (!group.share && !free(option.code, option.key, group.outright))) return false;
      if (!allowed(group, option)) return false;
      (group.limits || []).forEach((limit, i) => { if (limit.codes.includes(option.code)) st.usedIn[i] += measure(limit, option); });
      st.units += unitsOf(option.code);
      if (group.outright) outrightAt.add(option.key);
      if (!group.share) (usedAt[same(option.code)] = usedAt[same(option.code)] || []).push(option.key);
      countedSomewhere.add(option.code);
      if (group.kind === "units") {
        (counted[group.key] = counted[group.key] || []).push(option.code);
        st.got += cappedUnits(group.limits, option.code, counted[group.key].slice(0, -1));
      } else {
        counted[option.key] = true;
        st.got += option.weight || 1;
      }
      return true;
    };
    // First, an "at least two upper-division" limit takes its courses, so a
    // shorter list that also names them (and could use others) doesn't use them up.
    // (But not a course the major requires by name: Nuclear Engineering's
    // core NUCENG 100 is not one of its "at least 17 units of NUCENG" electives.)
    const requiredByName = new Set(groups.filter(g => g.kind === "course" && !g.share).map(g => same(g.options[0].code)));
    for (const group of groups) {
      (group.limits || []).forEach(function (limit, i) {
        if (limit.least === undefined) return;
        for (const option of group.options) {
          if (state.get(group).usedIn[i] >= limit.least) break;
          if (requiredByName.has(same(option.code))) continue;
          if (limit.codes.includes(option.code)) take(group, option);
        }
      });
    }
    for (const group of groups) {
      for (const option of group.options) {
        if (full(group)) break;
        take(group, option);
      }
    }
  }
  return counted;
}

// A course's units in a list counted in units, under its unit caps ("only 4
// units of EE BIOL 124A"), given the courses the list already counts.
function cappedUnits(limits, code, before) {
  let amount = unitsOf(code);
  for (const limit of limits || []) {
    if (limit.most === undefined || !limit.units || !limit.codes.includes(code)) continue;
    const used = before.filter(c => limit.codes.includes(c)).reduce((sum, c) => sum + unitsOf(c), 0);
    amount = Math.max(0, Math.min(amount, limit.most - used));
  }
  return amount;
}

// Work out who counts where once, for everything drawn inside fn.
// True when every section that isn't optional has all it needs, done or planned.
function everyRequirementPlanned() {
  return withAllocation(function () {
    return graph.major.sections.every(function (section, i) {
      if (section.optional || section.requirement.optional) return true;
      const p = progress(section.requirement, "s" + i);
      return p.have >= p.need;
    });
  });
}

function withAllocation(fn) {
  const before = activeAllocation;
  activeAllocation = allocateCourses();
  try { return fn(); } finally { activeAllocation = before; }
}

function progress(node, key) {
  return progressWith(node, key, activeAllocation || allocateCourses());
}

function progressWith(node, key, counted) {
  // "have" counts done or planned; "done" counts only done (taken, credit,
  // passed), so the wording can say which.
  // (An optional group, such as an honors program, is shown but not counted.)
  if (node.optional) return { have: 0, done: 0, need: 0 };
  if (node.type === "course") {
    if (!node.code) return { have: 0, done: 0, need: 1 };
    const counts = counted[key] === true;
    return { have: counts && inPlanOrDone(node.code) ? 1 : 0, done: counts && isDone(node.code) ? 1 : 0, need: 1 };
  }
  if (node.type === "text") return { have: 0, done: 0, need: 0 };
  const kept = withoutTwins(node.items);
  const parts = node.items.map((item, i) => progressWith(item, key + "." + i, counted)).filter((p, i) => kept.includes(node.items[i]));
  const keySlots = (plan.electives || []).filter(e => e.key === key);
  const slots = keySlots.length;
  if (node.type === "all") {
    return parts.reduce((sum, p) => ({ have: sum.have + p.have, done: sum.done + p.done, need: sum.need + p.need }),
                        { have: 0, done: 0, need: 0 });
  }
  if (node.type === "units") {
    let units = keySlots.reduce((sum, e) => sum + slotUnits(e), 0);
    let done = 0;
    const before = [];
    for (const code of counted[key] || []) {
      const amount = cappedUnits(node.limits, code, before);
      units += amount;
      if (isDone(code)) done += amount;
      before.push(code);
    }
    // ("At least 8 units must be upper-division EC ENGR": what's missing of it
    // holds back that much of the total.)
    const shortUnits = (node.limits || []).reduce(function (most, limit) {
      if (limit.least === undefined) return most;
      const inside = (counted[key] || []).filter(code => limit.codes.includes(code));
      const taken = limit.units ? inside.reduce((sum, code) => sum + unitsOf(code), 0) : inside.length;
      return Math.max(most, (limit.least - taken) * (limit.units ? 1 : 4));
    }, 0);
    return { have: Math.min(node.units - shortUnits, units), done: Math.min(node.units - shortUnits, done), need: node.units };
  }
  // choose N
  // (A course that stands for a series, like Japanese 100S, counts as that many.)
  const weightOf = i => (node.items[i].type === "course" && node.items[i].weight) || 1;
  const keptIndex = node.items.map((item, i) => i).filter(i => kept.includes(node.items[i]));
  const complete = keptIndex.reduce((sum, i, j) => sum + (parts[j].need > 0 && parts[j].have >= parts[j].need ? weightOf(i) : 0), 0) + slots;
  const completeDone = keptIndex.reduce((sum, i, j) => sum + (parts[j].need > 0 && parts[j].done >= parts[j].need ? weightOf(i) : 0), 0);
  const countedCourses = node.items.filter((item, i) => item.type === "course" && counted[key + "." + i] === true);
  // (An "at least one astronomy course" not yet met holds back the last place.)
  const short = (node.limits || []).reduce(function (most, limit) {
    if (limit.least === undefined) return most;
    const inside = countedCourses.filter(item => limit.codes.includes(item.code) && inPlanOrDone(item.code));
    const taken = inside.reduce((sum, item) => sum + (limit.units ? unitsOf(item.code) : (item.weight || 1)), 0);
    return Math.max(most, limit.units ? Math.ceil((limit.least - taken) / 4) : limit.least - taken);
  }, 0);
  // ("Six courses, minimum 24 units": units short of it hold back a place per 4 units.)
  const unitsShort = function (which) {
    if (!node.min_units) return 0;
    const units = countedCourses.filter(item => which(item.code)).reduce((sum, item) => sum + unitsOf(item.code), 0) +
                  (which === isDone ? 0 : keySlots.reduce((sum, e) => sum + slotUnits(e), 0));
    return Math.max(0, Math.ceil((node.min_units - units) / 4));
  };
  const cap = which => node.count - Math.max(short, unitsShort(which));
  return { have: Math.min(cap(inPlanOrDone), complete), done: Math.min(cap(isDone), completeDone), need: node.count };
}

// Every course named anywhere inside a requirement.
// Every course named anywhere inside a requirement, once (an online twin
// whose base course is also named counts as that course).
function coursesInRequirement(node) {
  if (node.type === "course") return node.code ? [node.code] : [];
  const all = (node.items || []).flatMap(coursesInRequirement);
  return all.filter(code => !(onlineBase(code) && all.includes(onlineBase(code))));
}

// "done", "planned", "0/2 done", "1/3 done or planned".
function progressText(p) {
  if (!p.need) return "";
  if (p.have >= p.need) return p.done >= p.need ? "done" : "planned";
  return p.have + "/" + p.need + (p.have > p.done ? " done or planned" : " done");
}

// A requirement tree as nested lists, each course clickable to add it.
function requirementHtml(node, key, depth, sectionName, insideChoice) {
  if (node.type === "text") {
    return '<li class="req-text">' + escapeHtml(node.text || node.description || "") + "</li>";
  }
  if (node.type === "course") {
    if (!node.code) return '<li class="req-course muted">A course the catalog doesn\'t name</li>';
    // A course done or planned that counts toward a different requirement.
    const parts = key.split(".");
    const inUnitsAbove = parts.some((_, i) => i > 0 && activeAllocation &&
      (activeAllocation[parts.slice(0, i).join(".")] || []).includes?.(node.code));
    const elsewhere = activeAllocation && !activeAllocation[key] && !inUnitsAbove &&
                      activeAllocation.somewhere.has(node.code);
    return "<li>" + requirementCourse(node.code) +
           (elsewhere ? ' <span class="req-elsewhere">counted under another requirement</span>' : "") + "</li>";
  }
  const p = progress(node, key);
  let rule = "";
  if (node.type === "choose") rule = node.count === 1 && node.items.length <= 4 ? "One of these" : "Choose " + node.count + " of these";
  if (node.type === "units") rule = node.units + " units from these";
  if (node.type === "all") rule = depth > 0 ? "All of these" : "";
  // The catalog often repeats the section's name as a rule's label; skip that.
  const label = node.label && node.label.toLowerCase() !== (sectionName || "").split(" — ").pop().toLowerCase() ? node.label : "";
  const head = [label, rule].filter(Boolean).join(": ") + limitWords(node) + (node.optional && depth > 0 ? " (optional)" : "");
  const isChoice = node.type === "choose";
  // (Keys use each item's place in the full list, so slots stay matched.)
  const kept = withoutTwins(node.items);
  const items = node.items.map((item, i) => kept.includes(item) ? requirementHtml(item, key + "." + i, depth + 1, sectionName, isChoice) : "").join("");
  // Progress inside a "one of" option ("0 of 2") reads like something is
  // missing when the student simply took the other option, so it's left off.
  const showProgress = depth > 0 && !insideChoice;
  // (An "open" list, "three technical breadth courses from an approved list",
  // names no courses: it's filled with slots.)
  const canSlot = (node.type === "choose" || node.type === "units") && p.have < p.need &&
                  (node.items.some(i => i.type === "course") || node.open) &&
                  node.items.every(i => i.type === "course" || i.type === "text") && (slotsAllowed(sectionName) || pooled(node));
  const slotButton = canSlot
    ? ' <button type="button" class="text-button" data-plan-elective="' + escapeHtml(key) + '">add a slot</button>'
    : "";
  // The top of an area has no line of its own: the area itself folds.
  if (depth === 0) {
    return '<li class="req-group">' + (head ? '<span class="req-head">' + escapeHtml(head) + "</span> " : "") + slotButton +
           "<ul>" + items + "</ul></li>";
  }
  /*
    Inside an area, a group's courses hang off a thin vertical line, as in a
    Reddit thread: clicking the line (or the group's heading) collapses the
    whole group to one line, and clicking again opens it. Long lists start
    collapsed. What's open is remembered while the page is open (openGroups).
  */
  const collapsed = groupCollapsed(key, node);
  const count = coursesInRequirement(node).length;
  return '<li class="req-group' + (collapsed ? " collapsed" : "") + '">' +
         '<button type="button" class="req-toggle" data-req-toggle="' + escapeHtml(key) + '" aria-expanded="' + !collapsed + '">' +
         '<span class="req-head">' + escapeHtml(head || "Courses") + "</span>" +
         (showProgress && progressText(p) ? ' <span class="req-progress">· ' + progressText(p) + "</span>" : "") +
         (collapsed ? ' <span class="req-hidden">· ' + count + (count === 1 ? " course" : " courses") + "</span>" : "") +
         "</button>" + slotButton +
         '<div class="req-children"><button type="button" class="req-thread" data-req-toggle="' + escapeHtml(key) +
         '" aria-label="Collapse this group" tabindex="-1"></button><ul>' + items + "</ul></div></li>";
}

// "· at most 1 from PSYCH 127A, 127B, 127C" for a list's limits.
function limitWords(node) {
  return (node.limits || []).map(function (limit) {
    const codes = limit.codes.length > 4 ? limit.codes.slice(0, 3).join(", ") + " and " + (limit.codes.length - 3) + " more"
                                         : limit.codes.join(", ");
    const amount = limit.units ? (limit.most !== undefined ? limit.most : limit.least) + " units" : (limit.most !== undefined ? limit.most : limit.least);
    return limit.most !== undefined ? " · at most " + amount + " from " + codes
                                    : " · at least " + amount + " from " + codes;
  }).join("") + (node.min_units ? " · at least " + node.min_units + " units in all" : "") +
    (node.items || []).filter(item => item.type === "course" && item.weight > 1)
      .map(item => " · " + item.code + " counts as " + item.weight + " courses").join("");
}

// Which groups the student has opened or closed (key -> true for open).
const openGroups = {};

function groupCollapsed(key, node) {
  if (key in openGroups) return !openGroups[key];
  return node.items.length > 8;
}

/*
  Elective slots ("a course from this list, to be chosen") belong in the
  upper-division part of a program, where students genuinely pick from a
  list. In Pre-major and Preparation for the major, students choose
  specific courses, so no slots there, in the sidebar or from auto-fill.
*/
// A list too long for the map (shown as one box), even in Preparation: its
// courses can't be picked here one by one, so it takes elective slots.
function pooled(node) {
  const courses = (node.items || []).filter(i => i.type === "course" && i.code);
  return courses.length > 0 && courses.filter(i => !nodesById[i.code]).length > courses.length / 2;
}

// (Preparation and lower-division lists belong in the first years: Auto-fill
// picks their courses instead of leaving elective slots for years 3 and 4.
// Berkeley calls them "Lower Division".)
function slotsAllowed(sectionName) {
  return !/pre-?major|preparation|lower[- ]division/i.test(sectionName || "");
}

function requirementCourse(code) {
  const info = courseInfo(code);
  let state = '<button type="button" class="text-button" data-plan-add="' + escapeHtml(code) + '">add</button>';
  // (A retired course can't be planned; a student who took it marks it taken.)
  if (isRetired(code) && !isDone(code)) {
    state = '<span class="req-retired">retired</span> <button type="button" class="text-button" data-plan-taken="' +
            escapeHtml(code) + '">I took it</button>';
  }
  if (isDone(code)) {
    state = '<span class="req-done">✓ ' + (creditFor(code) ? "credit" : "taken") + "</span>" +
            (isRetired(code) ? ' <span class="req-retired">retired</span>' : "");
  } else if (plan.placed[code]) {
    state = '<span class="req-planned">' + escapeHtml(slotName(plan.placed[code])) + "</span>" +
            (isSubstitute(code) ? ' <span class="req-retired">place held: not in the catalog</span>' : "");
  }
  return '<span class="req-course" draggable="true" data-plan-drag="' + escapeHtml(code) + '">' +
         '<button type="button" class="req-code" data-plan-show="' + escapeHtml(code) + '" title="' + escapeHtml(info.title || "") + '">' +
         escapeHtml(code) + "</button></span> " + state;
}

/*
  The column beside the grid, top to bottom:
    1. Your credit: AP exams and college courses, with a button to add them.
       It's at the top because it changes everything below it (AP Calculus
       AB means MATH 3A is done, so MATH 3B isn't flagged).
    2. One fold per requirement area (Preparation for the major, Upper
       division…), with progress. Only one is open at a time, so the list
       stays short; it starts on the first area that isn't complete.
    3. "Needed first, from other departments": courses the requirements
       need that aren't in the program itself (CMPSC 8 for CMPSC 16 in
       Computer Engineering).
*/
let openArea = null;      // which fold is open ("s0", "s1"…, "outside"); null = choose one

function drawRequirements() {
  withAllocation(drawRequirementAreas);
}

function drawRequirementAreas() {
  const areas = [];
  graph.major.sections.forEach(function (section, i) {
    const key = "s" + i;
    areas.push({
      key: key,
      title: readable(section.name) + (section.optional || section.requirement.optional ? " (optional)" : ""),
      progress: progress(section.requirement, key),
      body: '<ul class="req-list">' + requirementHtml(section.requirement, key, 0, section.name, false) + "</ul>",
    });
  });
  for (const pool of graph.pools) {
    areas.push({
      key: pool.id,
      title: pool.list_name || pool.label,
      progress: { have: 0, need: 0 },
      body: '<p class="note">Earn ' + escapeHtml(pool.rule) + " from a list of " + pool.courses.length +
            " courses (too long to list here; see the map).</p>",
    });
  }
  const outside = outsideCourses();
  if (outside.length) {
    const done = outside.filter(inPlanOrDone).length;
    areas.push({
      key: "outside",
      title: "Needed first, from other departments",
      progress: { have: done, need: outside.length },
      body: '<p class="note">Not part of ' + escapeHtml(thisProgram()) + ", but courses in it need them.</p>" +
            '<ul class="req-list">' + outside.map(code => "<li>" + requirementCourse(code) + "</li>").join("") + "</ul>",
    });
  }

  if (!openArea || !areas.some(a => a.key === openArea)) {
    const first = areas.find(a => a.progress.need && a.progress.have < a.progress.need);
    openArea = first ? first.key : areas[0] && areas[0].key;
  }
  planEl.reqs.innerHTML = creditSummaryHtml() + areas.map(a =>
    '<details class="req-section" data-area="' + escapeHtml(a.key) + '"' + (a.key === openArea ? " open" : "") + "><summary><h3>" +
    escapeHtml(a.title) + ' <span class="req-progress">' + progressText(a.progress) + "</span></h3></summary>" +
    a.body + reportLinkHtml(graph.major.name, a.title) + "</details>").join("");
}

// Courses from other departments that the requirements need (the same ones
// the map adds), sorted by prerequisite order.
function outsideCourses() {
  const needed = chooseShown({ electives: false, everyOutside: false, inactive: false, skipDone: true });
  return Array.from(needed).filter(code => !nodesById[code].in_major)
    .sort((a, b) => (nodesById[a].column - nodesById[b].column) || bySortKey(a, b));
}

// "Your credit": what's counted already, and the way to add more.
function creditSummaryHtml() {
  const lines = [];
  for (const exam of Object.keys(credit.ap)) {
    const row = apRow(exam, credit.ap[exam]);
    lines.push("<li>AP " + escapeHtml(exam) + " (" + credit.ap[exam] + ")" +
               (row && row.equivalents.length ? ': <span class="req-done">' + escapeHtml(row.equivalents.join(", ")) + "</span>" : "") + "</li>");
  }
  if (credit.transfer.length) {
    lines.push('<li>College credit: <span class="req-done">' + escapeHtml(credit.transfer.join(", ")) + "</span></li>");
  }
  return '<section class="req-credit"><h3>Your AP and college credit</h3>' +
         (lines.length ? '<ul class="credit-lines">' + lines.join("") + "</ul>"
                       : '<p class="note">None yet. AP exams and courses from other colleges count as done, so their prerequisites aren\'t flagged.</p>') +
         '<p><button type="button" class="credit-button" data-open-credit>' +
         (lines.length ? "Change your credit" : "Check off AP exams and college credit") + "</button></p></section>";
}

// One area open at a time: opening a fold closes the others.
planEl.reqs.addEventListener("toggle", function (event) {
  const area = event.target.closest && event.target.closest("details.req-section");
  if (!area || event.target !== area || !area.open) return;
  openArea = area.dataset.area;
  for (const other of planEl.reqs.querySelectorAll("details.req-section[open]")) {
    if (other !== area) other.open = false;
  }
}, true);

// The requirement node behind an elective slot's key ("s2.0.3").
function nodeForKey(key) {
  const parts = key.split(".");
  let node = graph.major.sections[Number(parts[0].slice(1))];
  if (!node) return null;
  node = node.requirement;
  for (const i of parts.slice(1)) {
    if (!node || !node.items) return null;
    node = node.items[Number(i)];
  }
  return node;
}

function sectionNameForKey(key) {
  const section = graph.major.sections[Number(key.split(".")[0].slice(1))];
  return section ? section.name : "";
}

// "Area D electives", named the same way as the map's elective lists
// (groupTitle, app.js), so a slot matches its list on the map.
function electiveLabel(key) {
  const node = nodeForKey(key);
  const section = sectionNameForKey(key);
  return node && node.label ? groupTitle(section + ": " + node.label) : readable(section.split(" — ").pop()) + " elective";
}

// ===========================================================================
// 5. The grid
// ===========================================================================

function drawGrid() {
  const quarters = QUARTERS.filter(q => q.key !== "U" || plan.summer);
  const now = currentQuarterName(new Date());
  let html = '<table class="plan-table"><thead><tr><th><span class="visually-hidden">Year</span></th>' +
             quarters.map(q => "<th>" + q.name + "</th>").join("") + "</tr></thead><tbody>";
  for (let year = plan.firstYear; year < plan.firstYear + plan.years; year++) {
    html += '<tr><th class="plan-year">' + escapeHtml(yearName(year)) + "</th>";
    for (const q of quarters) {
      const slotId = year + "-" + q.key;
      const codes = Object.keys(plan.placed).filter(c => plan.placed[c] === slotId).sort(bySortKey);
      const slots = (plan.electives || []).filter(e => e.slot === slotId);
      const units = quarterUnits(slotId);
      const isNow = slotName(slotId) === now;
      html += '<td class="plan-cell' + (units > plan.cap ? " over" : "") + (isNow ? " now" : "") + '" data-plan-slot="' + slotId + '">' +
              '<span class="cell-name">' + escapeHtml(slotName(slotId)) + "</span>" +
              (isNow ? '<span class="cell-now">This ' + TERM_WORD + '</span>' : "") +
              codes.map(chipHtml).join("") + slots.map(electiveChipHtml).join("") +
              (units ? '<span class="cell-units">' + units + " units</span>" : "") + "</td>";
    }
    html += "</tr>";
  }
  html += "</tbody></table>";
  html += '<p class="plan-years"><button type="button" class="text-button" data-plan-years="1">add a year</button>' +
          (plan.years > 1 ? ' <button type="button" class="text-button" data-plan-years="-1">remove the last year</button>' : "") + "</p>";
  planEl.grid.innerHTML = html;
}

function chipHtml(code) {
  const problems = missingPrereqs(code);
  const classes = ["chip"];
  if (problems.length) classes.push("warn");
  if (code === planSelected) classes.push("selected");
  // A place held for the course that replaces a retired one (planSubstitutes).
  const substitute = isSubstitute(code);
  if (substitute) classes.push("substitute");
  // A faint "?" when nobody says which quarters it's offered (assumed F/W/S).
  const assumed = !courseInfo(code).offered.length && !plan.grades[code];
  if (assumed) classes.push("assumed");
  const hover = substitute ? "Not in the current catalog: this place is for the course your department names instead"
              : problems.length ? "Needs first: " + problems.join("; ")
              : assumed ? "When it's offered isn't listed; assumed " + REGULAR_TERMS.join(" and ").replace(/ and (?=.* and )/g, ", ")
              : plan.grades[code] ? "" : "Usually offered: " + courseInfo(code).offered.join(", ");
  return '<button type="button" class="' + classes.join(" ") + '" draggable="true" data-plan-show="' + escapeHtml(code) +
         '" data-plan-drag="' + escapeHtml(code) + '"' + (hover ? ' title="' + escapeHtml(hover) + '"' : "") + ">" +
         '<span class="chip-code">' + (problems.length && !substitute ? "! " : "") + escapeHtml(code) +
         (assumed && !substitute ? '<span class="chip-assumed">?</span>' : "") +
         (substitute ? ' <span class="chip-sub">substitute</span>' : "") + "</span>" +
         '<span class="chip-units">' + (plan.grades[code] ? '<span class="chip-grade">' + escapeHtml(plan.grades[code]) + "</span> " : "") +
         unitsOf(code) + "</span></button>";
}

function electiveChipHtml(slot) {
  return '<button type="button" class="chip elective-slot' + (slot.id === planSelected ? " selected" : "") +
         '" draggable="true" data-plan-show="' + escapeHtml(slot.id) + '" data-plan-drag="' + escapeHtml(slot.id) + '">' +
         '<span class="chip-code">' + escapeHtml(slotTitle(slot)) + "</span>" +
         '<span class="chip-units">' + slotUnits(slot) + "</span></button>";
}

// ===========================================================================
// 6. The panel beside the plan (kept slim)
// ===========================================================================

/*
  Only what's needed right now: name, units, when it's usually offered,
  where it's planned. Prerequisites appear only when they're NOT met where
  the course is planned.
*/
function showPlanCourse(code) {
  planSelected = code;
  const info = courseInfo(code);
  const range = unitRange(code);
  let html = '<div class="panel-nav"><button type="button" class="nav-button" data-plan-close>close</button></div>';
  html += "<h2>" + escapeHtml(code) + "</h2>";
  html += '<p class="course-title">' + escapeHtml(info.title || "") + "</p>";
  if (range[0] !== range[1]) {
    const options = [];
    for (let u = range[0]; u <= range[1]; u++) {
      options.push('<option value="' + u + '"' + (unitsOf(code) === u ? " selected" : "") + ">" + u + "</option>");
    }
    html += '<p class="facts"><label>Units <select data-plan-units="' + escapeHtml(code) + '">' + options.join("") + "</select></label> (variable, " + range[0] + "–" + range[1] + ")</p>";
  } else {
    html += '<p class="facts">' + unitsOf(code) + " units</p>";
  }
  if (isRetired(code)) {
    html += retiredNote(code);
  } else if (cannotTakeNow(code)) {
    html += '<p class="retired-note"><span class="retired-flag">Not in the catalog</span> ' +
            "The program names it, but the current catalog doesn't list it: it may be retired, or new and not listed yet. " +
            "Took it already? Mark it taken and it counts.</p>";
  } else {
    html += '<p class="facts">Usually offered: ' + escapeHtml(offeredText(code)) + "</p>";
  }
  if (isSubstitute(code)) {
    html += '<p class="substitute-note"><strong>A place held.</strong> The program names this course, so the plan keeps ' +
            "its place. Ask your department or advisor which course to take instead (or whether this one is offered), " +
            "then add that course here and remove this one.</p>";
  }

  if (isDone(code)) {
    html += '<p class="credit-note">✓ ' + (creditFor(code) ? "You have credit for this: " + escapeHtml(creditFor(code)) : "Marked as taken") + ".</p>";
  }
  if (plan.placed[code]) {
    html += "<p>Planned for <strong>" + escapeHtml(slotName(plan.placed[code])) + "</strong>.</p>";
    const problems = missingPrereqs(code);
    if (problems.length) {
      html += '<h3><span class="needs-key">Needs first</span></h3><ul>' +
              problems.map(p => "<li>" + escapeHtml(p) + "</li>").join("") + "</ul>";
      html += '<p class="note">Already have one of these from an AP exam or another college? ' +
              '<button type="button" class="text-button" data-open-credit>Add your credit</button> and it counts.</p>';
      if (info.requires && courseInfo(code).requires) {
        html += '<p class="catalog-text">Catalog wording: "' + escapeHtml((nodesById[code] || {}).prereq_text || "") + '"</p>';
      }
    }
    html += '<p class="plan-actions"><button type="button" class="text-button" data-plan-move="-1">earlier</button> · ' +
            '<button type="button" class="text-button" data-plan-move="1">later</button> · ' +
            '<button type="button" class="text-button" data-plan-remove>remove from plan</button>' +
            (cannotTakeNow(code) ? ' · <button type="button" class="text-button" data-plan-taken="' + escapeHtml(code) +
                                   '">I took this course</button>' : "") + "</p>";
  } else if (isRetired(code)) {
    html += '<p class="plan-actions"><button type="button" class="text-button" data-plan-taken="' + escapeHtml(code) + '">' +
            (taken.has(code) ? "I didn't take it after all" : "I took this course before it was retired") + "</button></p>";
  } else if (!isDone(code)) {
    html += '<p class="plan-actions"><button type="button" class="text-button" data-plan-add="' + escapeHtml(code) + '">add to plan</button></p>';
  }
  html += "<p>" + catalogLinkFor(code, info.url, (nodesById[code] || {}).last_catalog) + "</p>";
  if (typeof gradeHtml === "function") html += gradeHtml(code);
  setPanel(html, code + "  " + (info.title || ""));
  openSheet();
  drawGrid();
}

// An elective slot: pick the actual course from its list.
function showElectiveSlot(id) {
  planSelected = id;
  const slot = plan.electives.find(e => e.id === id);
  const node = nodeForKey(slot.key);
  let html = '<div class="panel-nav"><button type="button" class="nav-button" data-plan-close>close</button></div>';
  html += "<h2>" + escapeHtml(slotTitle(slot)) + "</h2>";
  html += '<p class="facts">' + escapeHtml(slotName(slot.slot)) + " · " + slotUnits(slot) +
          (slot.repeat ? " units</p>" : " units assumed</p>");
  if (slot.repeat) {
    html += "<p>Another " + TERM_WORD + " of " + escapeHtml(slot.repeat) + ": " + escapeHtml(electiveLabel(slot.key)) +
            " asks for it more than once.</p>";
  } else if (node && node.items) {
    const options = node.items.filter(i => i.type === "course" && i.code && !inPlanOrDone(i.code) &&
                                           (nodesById[i.code] || {}).status !== "inactive");
    html += "<p>Choose the course for this slot:</p><ul class=\"pick-list\">" + options.map(i =>
      '<li><button type="button" class="text-button" data-plan-fill="' + escapeHtml(i.code) + '">' + escapeHtml(i.code) +
      "</button> " + escapeHtml((nodesById[i.code] || {}).title || "") + "</li>").join("") + "</ul>";
  }
  html += '<p class="plan-actions"><button type="button" class="text-button" data-plan-move="-1">earlier</button> · ' +
          '<button type="button" class="text-button" data-plan-move="1">later</button> · ' +
          '<button type="button" class="text-button" data-plan-remove>remove this slot</button></p>';
  setPanel(html, slotTitle(slot));
  openSheet();
  drawGrid();
}

function showPlanSummary() {
  planSelected = null;
  let total = 0;
  for (const code of Object.keys(plan.placed)) total += unitsOf(code);
  total += (plan.electives || []).reduce((sum, e) => sum + slotUnits(e), 0);
  const flagged = Object.keys(plan.placed).filter(c => missingPrereqs(c).length);
  let html = "<h2>Your plan</h2>";
  html += '<p class="facts">' + escapeHtml(graph.major.name) + "</p>";
  html += "<p>" + Object.keys(plan.placed).length + " courses and " + (plan.electives || []).length +
          " elective slots planned, " + total + " units.</p>";
  if (flagged.length) {
    html += '<p class="flag">' + flagged.length + (flagged.length === 1 ? " course is" : " courses are") +
            " planned before " + (flagged.length === 1 ? "its" : "their") + " prerequisites (marked !): " +
            flagged.map(escapeHtml).join(", ") + ".</p>";
  }
  html += "<p>Click a course on the left to add it. It goes in the first " + TERM_WORD + " after its prerequisites, " +
          "when it's usually offered, under " + plan.cap + " units. Drag courses to move them, or click one for its details.</p>";
  html += '<p class="note">When a course is offered is known for only some courses (from the catalog' +
          (CAMPUS === "ucsb" ? ", plus hand corrections" : "") + "). " +
          "The rest are assumed " + REGULAR_TERMS.join(" and ").replace(/ and (?=.* and )/g, ", ") + " and marked with a faint ? in the plan. Check the Schedule of Classes before you enroll.</p>";
  if (typeof gpaSummaryHtml === "function") html += gpaSummaryHtml() + goalHtml();
  html += '<p class="note">Unofficial student project. Requirements change; confirm your plan with a department advisor.</p>';
  setPanel(html, "Your plan");
  drawGrid();
}

// ===========================================================================
// 7. Opening, redrawing, settings
// ===========================================================================

// Called by app.js when the Plan view opens. `shared` is a plan from a link.
function openPlan(shared) {
  if (shared) {
    const incoming = unpackPlan(shared);
    if (incoming) {
      const hasOwn = Object.keys(plan.placed).length > 0;
      if (!hasOwn || window.confirm("Replace your saved plan with the one in this link?")) {
        plan = Object.assign(emptyPlan(), incoming, { grades: plan.grades });
        savePlan();
      }
    }
    history.replaceState(null, "", planHashFor(currentPrograms));
  }
  planEl.autofill.hidden = onlyDepartmentMaps();
  refreshPlan();
  showPlanSummary();
}

function refreshPlan() {
  if (!graph || currentView !== "plan") return;
  // "First quarter at UCSB": the last eight Falls and the next one.
  const thisFall = defaultStartYear();
  const years = [];
  for (let y = Math.min(plan.startYear, thisFall - 8); y <= Math.max(plan.startYear, thisFall + 1); y++) years.push(y);
  planEl.start.innerHTML = years.map(y => '<option value="' + y + '">' + y + "</option>").join("");
  planEl.start.value = plan.startYear;
  planEl.transfer.checked = plan.firstYear === 3;
  planEl.summer.checked = plan.summer;
  planEl.cap.value = plan.cap;
  drawRequirements();
  drawGrid();
  if (planSelected) {
    if ((plan.electives || []).some(e => e.id === planSelected)) showElectiveSlot(planSelected);
    else if (plan.placed[planSelected] || nodesById[planSelected]) showPlanCourse(planSelected);
    else showPlanSummary();
  } else {
    // Redrawn every time, from the same missingPrereqs that draws the "!"
    // marks, so the summary's warning can't go stale.
    showPlanSummary();
  }
}

function planChanged() {
  savePlan();
  refreshPlan();
}

/*
  After credit, grades or a transcript change what's done: take out the
  courses auto-fill placed that are now done, or no longer needed (CMPSC 8
  once CMPSC 16 is passed). Courses the student chose, moved or graded
  stay. Returns how many were removed.
*/
function pruneCovered() {
  if (!graph) return 0;
  doneChanged();
  const needed = chooseShown({ electives: false, everyOutside: false, inactive: false, skipDone: true });
  let removed = 0;
  for (const code of Object.keys(plan.placed)) {
    if (!(plan.auto || {})[code] || plan.grades[code]) continue;
    const node = nodesById[code];
    const unneeded = node && !node.in_major && !needed.has(code);
    if (isDone(code) || unneeded) {
      delete plan.placed[code];
      delete plan.auto[code];
      removed += 1;
    }
  }
  return removed;
}

/*
  After a transcript is read in: everything planned that isn't from the
  transcript is placed again, after the last quarter on it, so there's no
  gap and nothing sits before what it needs. Courses the student chose are
  kept (just moved); auto-fill's picks are dropped and auto-fill runs again.
*/
function rebuildAfterTranscript(fromTranscript) {
  const chosen = [];
  let hadAuto = false;
  for (const code of Object.keys(plan.placed)) {
    if (fromTranscript.has(code) || plan.grades[code]) continue;
    if ((plan.auto || {})[code]) hadAuto = true; else chosen.push(code);
    delete plan.placed[code];
  }
  plan.auto = {};
  const slots = (plan.electives || []).map(e => e.key);
  plan.electives = [];
  for (const code of prerequisiteOrder(chosen.filter(c => nodesById[c]))) placeCourse(code);
  for (const code of chosen.filter(c => !nodesById[c])) placeCourse(code);
  if (hadAuto) {
    autoFill(true);
  } else {
    slots.forEach(key => addElectiveSlot(key));
  }
}

function say(text) {
  planEl.message.textContent = text;
}

planEl.start.addEventListener("change", function () {
  const year = parseInt(planEl.start.value, 10);
  if (year >= 2000 && year <= 2100) plan.startYear = year;
  planChanged();
});

// A transfer student starts in year 3, with two years to plan.
planEl.transfer.addEventListener("change", function () {
  const firstYear = planEl.transfer.checked ? 3 : 1;
  const shift = firstYear - plan.firstYear;
  // Keep courses in the same position relative to the start.
  for (const code of Object.keys(plan.placed)) {
    const [year, q] = plan.placed[code].split("-");
    plan.placed[code] = (Number(year) + shift) + "-" + q;
  }
  for (const slot of plan.electives || []) {
    const [year, q] = slot.slot.split("-");
    slot.slot = (Number(year) + shift) + "-" + q;
  }
  plan.firstYear = firstYear;
  plan.years = Math.max(firstYear === 3 ? 2 : 4, plan.years);
  if (firstYear === 3) say("Transfer plan: years 3 and 4. Add your community college courses in Credit so their prerequisites count as met.");
  planChanged();
});

planEl.summer.addEventListener("change", function () {
  plan.summer = planEl.summer.checked;
  if (!plan.summer) {
    // Courses in summer quarters move to the next Fall.
    for (const code of Object.keys(plan.placed)) {
      const [year, q] = plan.placed[code].split("-");
      if (q === "U") plan.placed[code] = (Number(year) + 1) + "-F";
    }
  }
  planChanged();
});

planEl.cap.addEventListener("change", function () {
  const cap = parseInt(planEl.cap.value, 10);
  if (cap >= 4 && cap <= 30) plan.cap = cap;
  planChanged();
});

// ===========================================================================
// 8. Adding, moving and removing
// ===========================================================================

function addCourse(code) {
  if (isDone(code)) {
    say(code + " is already done (taken or credit).");
    return;
  }
  const slot = placeCourse(code);
  if (slot) say(code + " goes in " + slotName(slot) + ".");
  else if (!plan.summer && offeredList(code).every(q => q === "Summer")) {
    say(code + " is only offered in summer. Turn on summer " + TERM_WORD + "s to plan it.");
  } else say("No room for " + code + " in " + MAX_YEARS + " years.");
  planChanged();
  showPlanCourse(code);
}

/*
  Auto-fill: everything required that isn't done or planned yet, in
  prerequisite order, then a slot for each elective still needed.
*/
// A department course map lists every course a department teaches, not a
// set of requirements, so there's nothing to fill a plan with.
function onlyDepartmentMaps() {
  return currentPrograms.length > 0 && currentPrograms.every(p => p.kind === "department");
}

// An honors course: its title says so ("Honors Calculus"), or its number
// starts with H (Irvine's I&C SCI H32 and MATH H2A, Berkeley's MATH H1B).
function isHonors(code) {
  return /honors/i.test((nodesById[code] || {}).title || "") || / H\d/.test(code);
}

function autoFill(quiet) {
  if (onlyDepartmentMaps()) return;
  const needed = chooseShown({ electives: false, everyOutside: false, inactive: false, skipDone: true });
  const skip = new Set();
  // "Take one of": keep an option already done or planned, else the first
  // one the catalog still offers. A required "one of" adds that option even
  // if the map calls its courses electives.
  const sets = pickOneSets();
  const choices = new Map();
  for (const set of sets) {
    const options = set.options;
    const offered = option => option.every(code => nodesById[code] && nodesById[code].status === "active");
    // Prefer an option already started (a course done or planned); then one
    // that isn't honors; then the one with the fewest courses still to take
    // (with AP Calculus AB, MATH 2A-B or 3A-B each need one more); then one
    // the catalog still offers.
    const toTake = option => option.filter(code => !inPlanOrDone(code)).length;
    // (An honors sequence such as MATH 31AH-BH-CH is shorter than the
    // regular one but isn't what most students take.)
    const started = option => option.some(code => inPlanOrDone(code));
    const honors = option => option.filter(isHonors).length;
    // (And one taught in Fall, Winter or Spring: UCSD's POLI 30 ran only in
    // summer lately, while POLI 30D runs all year.)
    const regular = option => option.every(code => {
      const quarters = (nodesById[code] || {}).offered || [];
      return !quarters.length || quarters.some(q => q !== "Summer");
    });
    // (And one whose courses' prerequisites are already wanted: LIFESCI 40
    // needs LIFESCI 30A, which a plan on the Mathematics series won't have.)
    const unready = option => option.reduce((n, code) => n + andCourses(nodesById[code] && nodesById[code].requires)
      .filter(c => !inPlanOrDone(c) && !needed.has(c) && !option.includes(c) && !retired(c)).length, 0);
    // (Honors before readiness: with "CHEM 20B or 20BH" as a choice, the regular
    // course is the plan, even if its own requisites aren't chosen yet.)
    const ranked = options.slice().sort((a, b) => (started(b) - started(a)) || (honors(a) - honors(b)) || (unready(a) - unready(b)) ||
                                                  (regular(b) - regular(a)) || (toTake(a) - toTake(b)) ||
                                                  (offered(b) - offered(a)));
    choices.set(set, ranked.find(offered) || ranked[0]);
  }
  // Choices that agree: if the chosen Physics 1 series needs MATH 31A-32A,
  // the math choice takes the option with them (not Life Sciences 30A-B).
  const requiredBefore = code => andCourses(nodesById[code] && nodesById[code].requires);
  // (Required courses count too: DESMA 28 needs DESMA 25, so the "one of"
  // studio list takes DESMA 25.)
  const inSets = new Set(sets.flatMap(set => set.options.flat()));
  const requiredNeeds = new Set();
  needed.forEach(code => {
    if (!inSets.has(code) && nodesById[code] && nodesById[code].role === "required") requiredBefore(code).forEach(c => requiredNeeds.add(c));
  });
  for (let round = 0; round < 2; round++) {
    for (const set of sets) {
      const needs = new Set(requiredNeeds);
      const mayNeed = [];
      for (const [other, option] of choices) {
        if (other !== set) option.forEach(code => {
          requiredBefore(code).forEach(c => needs.add(c));
          const named = anyCourses(nodesById[code] && nodesById[code].requires);
          if (named.length) mayNeed.push(new Set(named));
        });
      }
      // (The option that gives more of what's needed: CHEM 30A needs 20B and 30AL
      // needs 20L, so the 20 series, with both, wins over the 14 series, with 20L.
      // Then the one that more of the chosen courses name in their requisites:
      // Santa Cruz's PHYS 5A needs MATH 19A or 20A, so the MATH 19 series wins
      // over MATH 11.)
      const score = option => option.filter(code => needs.has(code)).length;
      // (Only when it serves every course the other option serves, and more;
      // and never an honors option over a regular one: UCSD's MATH 31AH-CH is
      // named beside the regular series everywhere, and alone by a few courses.)
      const serves = option => mayNeed.map(named => option.some(code => named.has(code)));
      const honorsIn = option => option.filter(isHonors).length;
      const maybe = (a, b) => {
        if (honorsIn(a) !== honorsIn(b)) return 0;
        const sa = serves(a), sb = serves(b);
        if (sa.every((x, i) => x || !sb[i]) && sa.some((x, i) => x && !sb[i])) return 1;
        if (sb.every((x, i) => x || !sa[i]) && sb.some((x, i) => x && !sa[i])) return -1;
        return 0;
      };
      const better = (a, b) => score(a) - score(b) || maybe(a, b);
      const fits = set.options.filter(option => option !== choices.get(set) && better(option, choices.get(set)) > 0)
        .sort((a, b) => better(b, a))[0];
      // (An option the student already started stays.)
      if (fits && !choices.get(set).some(code => inPlanOrDone(code))) choices.set(set, fits);
    }
  }
  for (const set of sets) {
    const options = set.options;
    const chosen = choices.get(set);
    for (const option of options) {
      // (A course in both options, like MATH 20D, stays: the chosen one needs it.)
      // (Nor a course the major requires anyway, like CSE 151B in AI.)
      if (option !== chosen) option.forEach(code => {
        if (!chosen.includes(code) && !(nodesById[code] && nodesById[code].role === "required")) skip.add(code);
      });
    }
    (set.others || []).forEach(codes => codes.forEach(code => {
      if (!chosen.includes(code) && !inPlanOrDone(code)) skip.add(code);
    }));
    if (set.required) chosen.forEach(code => needed.add(code));
  }
  // An outside course is kept only if a course still wanted needs it: MATH 32B
  // was added for the Physics 1 series, but with the Physics 5 series chosen
  // instead nothing needs it.
  const wanted = new Set(Array.from(needed).filter(code => !skip.has(code)));
  const reached = new Set(Array.from(wanted).filter(code => nodesById[code] && nodesById[code].in_major));
  const toVisit = Array.from(reached);
  while (toVisit.length) {
    const code = toVisit.pop();
    for (const prereq of coursesIn(nodesById[code] && nodesById[code].requires)) {
      if (wanted.has(prereq) && !reached.has(prereq)) {
        reached.add(prereq);
        toVisit.push(prereq);
      }
    }
  }
  const list = prerequisiteOrder(Array.from(reached)
    .filter(code => !inPlanOrDone(code) && nodesById[code] && nodesById[code].status === "active"));
  let placed = 0;
  plan.auto = plan.auto || {};
  for (const code of list) {
    if (placeCourse(code)) {
      plan.auto[code] = true;
      placed += 1;
    }
  }
  repairOrder();

  // Elective slots, for lists of courses still short.
  let slots = 0;
  graph.major.sections.forEach(function (section, i) {
    (function visit(node, key, insideChoice) {
      if (!node.items || node.optional) return;
      // A list of courses, or of short sequences ("ECE 152A + 152B"), to choose from.
      // (A written rule in the list, such as "or another approved course",
      // doesn't stop slots: the courses listed are still the choices.)
      const leafList = (node.type === "choose" || node.type === "units") &&
        (node.items.some(item => item.type !== "text") || node.open) &&
        node.items.every(item => item.type === "course" || item.type === "text" ||
                                 ((item.type === "all" || item.count === 1) && item.items.every(c => c.type === "course" ||
                                   // ("both BCH 110A/110HA and BCH 110B/110HB": a pair of "one of"s.)
                                   (item.type === "all" && oneOfCourses(c)) ||
                                   // ("PHYSICS 3A-3C or PHYSICS 7C-7E" as one item of a list: a choice of series.)
                                   (item.type === "choose" && c.type === "all" && c.items.every(d => d.type === "course")))));
      // (A choice between lists, "one of two 6-course concentrations", isn't
      // a list itself: its first list is filled instead.)
      const met = () => { const p = progress(node, key); return p.have >= p.need; };
      if (met()) return;
      // An "at least one astronomy course" limit is met with real courses first:
      // an elective slot could be anything, so it can't count for it.
      // (Counted as progress counts them: a planned A&O SCI 101 that another
      // list takes doesn't count for this one.)
      const countedHere = limit => {
        const counted = allocateCourses();
        if (node.type === "units") {
          const inside = (counted[key] || []).filter(code => limit.codes.includes(code));
          return limit.units ? inside.reduce((sum, code) => sum + unitsOf(code), 0) : inside.length;
        }
        return node.items.filter((item, j) => item.type === "course" && limit.codes.includes(item.code) &&
                                              counted[key + "." + j] === true)
          .reduce((sum, item) => sum + (limit.units ? unitsOf(item.code) : (item.weight || 1)), 0);
      };
      for (const limit of node.limits || []) {
        if (limit.least === undefined) continue;
        // (Courses whose prerequisites are planned already, and that run in
        // the regular year, first: of MSE's technical electives, BME 110B
        // waits on BME 60B and 110A, while MSE 141 can be taken now.)
        const unmet = code => (plannable((nodesById[code] || {}).requires) ? 0 : 1);
        const summerOnly = code => {
          const quarters = (nodesById[code] || {}).offered || [];
          return quarters.length && quarters.every(q => q === "Summer") ? 1 : 0;
        };
        // (Then the one that fits earliest: UCLA's A&O SCI 101 is Fall only and
        // 5 units, and every Fall is nearly full, while A&O SCI 102 fits now.)
        const fitsAt = code => {
          if (inPlanOrDone(code) || !nodesById[code]) return Infinity;
          const slot = earliestSlot(code, 0, concurrentPartners(code));
          return slot ? slotIndex(slot) : Infinity;
        };
        const ordered = limit.codes.map((code, k) => [code, k, fitsAt(code)])
          .sort((a, b) => (summerOnly(a[0]) - summerOnly(b[0])) || (unmet(a[0]) - unmet(b[0])) ||
                          (a[2] - b[2]) || (a[1] - b[1]))
          .map(pair => pair[0]);
        for (const code of ordered) {
          if (countedHere(limit) >= limit.least) break;
          if (inPlanOrDone(code) || !nodesById[code] || nodesById[code].status !== "active") continue;
          // (A course whose "one of" item is met already, by a cross-listed
          // twin, adds nothing: ENSC 103 planned, ENTX 103 is left.)
          const twinPlanned = node.items.some(item => item.type === "choose" && item.count === 1 &&
            item.items.some(c => c.code === code) && item.items.some(c => c.code !== code && inPlanOrDone(c.code)));
          if (twinPlanned) continue;
          if (placeCourse(code)) {
            plan.auto[code] = true;
            placed += 1;
          }
        }
      }
      if (met()) return;
      const shortOneOf = node.type === "choose" && node.count === 1 && node.items.length <= 4 && !node.open;
      if (leafList && !shortOneOf && (slotsAllowed(section.name) || pooled(node) || node.open) && !repeatList(node)) {
        let p = progress(node, key);
        while (p.have < p.need && slots < 60) {
          if (!addElectiveSlot(key)) return;
          slots += 1;
          const before = p.have;
          p = progress(node, key);
          // (A slot that doesn't count, against an "at least" limit only real
          // courses can meet, isn't added again and again.)
          if (p.have <= before) {
            plan.electives.pop();
            slots -= 1;
            return;
          }
        }
        return;
      }
      // Where slots don't fit (a short "one of", or a list in "Preparation
      // for the major", which belongs in the first years), pick courses.
      if (leafList) {
        placed += pickCourses(node, key);
        slots += repeatSlots(node, key);
        return;
      }
      // A list of required courses inside a choice (one concentration of
      // five): the map calls them electives, so they're placed here.
      if (node.type === "all" && insideChoice) {
        for (const item of node.items) {
          if (item.type !== "course" || !item.code || inPlanOrDone(item.code)) continue;
          if (nodesById[item.code] && nodesById[item.code].status === "active" && placeCourse(item.code)) {
            plan.auto[item.code] = true;
            placed += 1;
          }
        }
      }
      // Fill a choice's parts only until the choice is met, so "one of two
      // tracks" doesn't get both.
      for (let j = 0; j < node.items.length; j++) {
        if (node.type === "choose" && met()) break;
        visit(node.items[j], key + "." + j, insideChoice || node.type === "choose");
      }
    })(section.requirement, "s" + i, false);
  });
  // Courses placed for a list (DESMA 28 from a "choose" list) bring the
  // prerequisites they need (DESMA 25), a few rounds deep.
  for (let round = 0; round < 3; round++) {
    const missing = new Set();
    // (`outright`: the course is needed by a course the major requires, with
    // no "one of" between them.)
    let outright = false;
    const want = function walk(node) {
      if (!node) return;
      if (node.type === "course") {
        const info = nodesById[node.code];
        // (Not a course of a "one of" option Auto-fill decided against: the
        // Mathematics 31 series when it took Life Sciences 30. That stays
        // flagged for the student to choose. But a required course's own
        // prerequisite is added: Irvine's Dance Choreography requires DANCE
        // 164, which needs DANCE 163, an option of a list it chose 164 for.)
        if (!inPlanOrDone(node.code) && info && info.status === "active" && !retired(node.code) &&
            (!skip.has(node.code) || outright)) {
          missing.add(node.code);
        }
      } else if (node.type === "and") {
        node.items.forEach(walk);
      } else if (node.type === "or") {
        if (hasPlacementOption(node)) return;
        const options = node.items.filter(hasCourses);
        // (plannable: a cross-listed twin inside an option is a "one of",
        // so Merced's "EE 102, EE 105 and EE 122 (or ME 141)" is met.)
        if (options.some(plannable)) return;
        // (The first option, unless it brings a course with no term in the
        // recent schedule: then the option, of those that don't, that adds
        // the fewest courses with their prerequisites. Merced's ENGR 194
        // lists CHE 150, a new course, first; it brought the whole Chemical
        // Engineering chain to Electrical Engineering plans. Options with a
        // course Auto-fill chose against are left: they add nothing.)
        const usable = options.filter(o => coursesIn(o).every(c => nodesById[c] && nodesById[c].status === "active"));
        let pick = usable[0];
        if (pick && addsUnscheduled(pick, 0, skip)) {
          let best = Infinity;
          usable.slice(1).forEach(o => {
            if (coursesIn(o).some(c => skip.has(c) && !inPlanOrDone(c)) || addsUnscheduled(o, 0, skip)) return;
            const cost = addedCost(o, new Set(), 0, skip);
            if (cost < best) { best = cost; pick = o; }
          });
        }
        const was = outright;
        outright = false;
        if (pick) walk(pick);
        outright = was;
      }
    };
    // (A course already passed needs nothing more: CMPSC 16 passed means no CMPSC 8.)
    Object.keys(plan.placed).filter(code => !isDone(code)).forEach(code => {
      outright = !!nodesById[code] && nodesById[code].role === "required";
      want(nodesById[code] && nodesById[code].requires);
    });
    if (!missing.size) break;
    for (const code of prerequisiteOrder(Array.from(missing))) {
      if (placeCourse(code)) {
        plan.auto[code] = true;
        placed += 1;
      }
    }
    repairOrder();
  }
  if (placed) repairOrder();
  // Last, a place for the course that replaces each required course that
  // can't be taken now (retired, or not in the current catalog).
  const held = planSubstitutes();
  if (held.length) repairOrder();
  pullLateCourses();
  if (!quiet) {
    // When nothing is left to plan, the campus's own cheer (campus.js).
    const cheer = campusCheer() && everyRequirementPlanned() ? " Every requirement is planned. " + campusCheer() : "";
    const holds = held.length ? " " + held.join(", ") + (held.length === 1 ? " isn't" : " aren't") +
      " in the current catalog: the plan holds " + (held.length === 1 ? "its place" : "their places") +
      " (dashed). Ask your department which course to take instead." : "";
    say("Auto-fill placed " + (placed + held.length) + " courses and " + slots + " elective slots. Electives start in year 3; click a slot to choose its course." + holds + cheer);
  }
  planChanged();
}

/*
  A course the program names that can't be taken now: retired (no longer in
  the catalog) or listed as inactive. A student who took it marks it taken.
  Otherwise its department names a course to take in its place, so Auto-fill
  holds a place in the plan for that course: the retired code, marked
  "substitute" (isSubstitute) until the student marks it taken or moves it.
*/
function cannotTakeNow(code) {
  const node = nodesById[code];
  return !!node && (!!node.retired || node.status === "not_in_catalog" || node.status === "inactive");
}

function isSubstitute(code) {
  return !!plan.placed[code] && !isDone(code) && cannotTakeNow(code);
}

// For each required part still short only because its course can't be taken
// now, hold that course's place. Returns the codes held.
function planSubstitutes() {
  const held = [];
  graph.major.sections.forEach(function (section, i) {
    if (section.optional || section.requirement.optional) return;
    (function visit(node, key) {
      if (!node || node.optional || node.type === "text") return;
      const met = () => { const p = progress(node, key); return p.have >= p.need; };
      if (met()) return;
      if (node.type === "course") {
        if (node.code && !inPlanOrDone(node.code) && cannotTakeNow(node.code) && placeCourse(node.code)) {
          plan.auto[node.code] = true;
          held.push(node.code);
        }
        return;
      }
      // (A list, "choose 2", stops once it's met: it doesn't hold a place
      // for every retired course it names.)
      for (let j = 0; j < (node.items || []).length; j++) {
        if (node.type !== "all" && met()) break;
        visit(node.items[j], key + "." + j);
      }
    })(section.requirement, "s" + i);
  });
  return held;
}

/*
  A list asking for more than its courses can give once: "6 of" MUS A 42,
  or 6 units from two 1-unit ensembles. The courses are taken again, so the
  rest is filled with repeat slots of the first one (pickCourses places
  each course once first).
*/
// The courses a requisite tree needs outright (not one option of a "one of").
// Every course a requisite names, in "and" or "or" parts.
function anyCourses(node) {
  if (!node) return [];
  if (node.type === "course") return [node.code];
  return (node.items || []).flatMap(anyCourses);
}

function andCourses(node) {
  if (!node) return [];
  if (node.type === "course") return [node.code];
  if (node.type === "and") return node.items.flatMap(andCourses);
  return [];
}

function repeatList(node) {
  const codes = node.items.filter(i => i.type === "course" && i.code).map(i => i.code);
  if (!codes.length || codes.length !== node.items.filter(i => i.type !== "text").length) return false;
  if (node.type === "choose") return node.count > codes.length;
  if (node.type === "units") return node.units > codes.reduce((sum, code) => sum + unitsOf(code), 0);
  return false;
}

function repeatSlots(node, key) {
  if (!repeatList(node)) return 0;
  const course = node.items.find(i => i.type === "course" && nodesById[i.code] && nodesById[i.code].status === "active");
  if (!course) return 0;
  let added = 0;
  let p = progress(node, key);
  while (p.have < p.need && added < 12) {
    if (!addElectiveSlot(key, course.code)) break;
    added += 1;
    p = progress(node, key);
  }
  return added;
}

/*
  Courses for a list that doesn't take elective slots, until it's met. The
  best choices first:
    - one already done or planned (it may count here);
    - one taught in Fall, Winter or Spring;
    - one whose prerequisites are done or planned already (so the plan
      doesn't grow a chain of courses just for this);
    - then the catalog's order.
  An option that is a short sequence ("ECE 152A + 152B") is placed whole.
  Returns how many courses were placed.
*/
// A "one of" over plain courses ("BCH 110A or BCH 110HA").
function oneOfCourses(node) {
  return node.type === "choose" && node.count === 1 && node.items.every(c => c.type === "course");
}

function pickCourses(node, key) {
  // Each course is an option; so is each course of a "one of" inside the
  // list; a group ("all of") is one option, taken whole.
  const options = node.items.flatMap(function (item) {
    if (item.type === "course") return item.code ? [[item.code]] : [];
    if (item.type === "choose") return item.items.flatMap(function (c) {
      if (c.type === "course") return c.code ? [[c.code]] : [];
      // (A series in a "one of": the series is one option, taken whole.)
      if (c.type === "all" && c.items.every(d => d.type === "course" && d.code)) return [c.items.map(d => d.code)];
      return [];
    });
    if (item.type === "all") return [item.items.map(c => oneOfCourses(c) ? c.items[0].code : c.code)];
    return [];
  });
  const usable = options.filter(option => option.every(code => nodesById[code] && nodesById[code].status === "active"));
  const regular = option => option.every(code => {
    const quarters = (nodesById[code] || {}).offered || [];
    return !quarters.length || quarters.some(q => q !== "Summer");
  });
  const missing = option => option.reduce((n, code) => {
    const requires = (nodesById[code] || {}).requires;
    if (!requires || hasPlacementOption(requires) || plannable(requires)) return n;
    return n + 1;
  }, 0);
  const ranked = usable.slice().sort((a, b) =>
    (b.every(inPlanOrDone) - a.every(inPlanOrDone)) || (regular(b) - regular(a)) || (missing(a) - missing(b)));
  // How many courses count inside this list. ("Choose three, at least 12
  // units": the first course doesn't raise the count of places filled, but
  // it does count here.)
  const countedHere = function () {
    const counted = allocateCourses();
    return Object.keys(counted).filter(k => (k === key || k.startsWith(key + ".")) && counted[k] === true).length;
  };
  let placed = 0;
  for (const option of ranked) {
    const before = progress(node, key);
    if (before.have >= before.need) break;
    if (option.every(inPlanOrDone)) continue;
    const countedBefore = node.min_units ? countedHere() : 0;
    const added = prerequisiteOrder(option.filter(code => !inPlanOrDone(code))).filter(code => placeCourse(code));
    added.forEach(code => { plan.auto[code] = true; });
    placed += added.length;
    // A variable-unit course in a list of units ("3 units of internship")
    // is planned for the units still missing, up to its most.
    if (node.type === "units") {
      added.forEach(function (code) {
        const range = unitRange(code);
        const missingUnits = node.units - progress(node, key).have;
        if (range[1] > range[0] && missingUnits > 0) plan.units[code] = Math.min(range[1], unitsOf(code) + missingUnits);
      });
    }
    // A course that only counts elsewhere doesn't help this list: take it back.
    if (progress(node, key).have <= before.have && !(node.min_units && countedHere() > countedBefore)) {
      added.forEach(code => { delete plan.units[code]; });
      added.forEach(code => { delete plan.placed[code]; delete plan.auto[code]; });
      placed -= added.length;
    }
  }
  return placed;
}

/*
  Courses in an order where each comes after the ones it needs (among the
  courses being added): a depth-first walk that adds a course only after
  its prerequisites. This is what a "topological sort" is (CS 24). Ties go
  by the map's column, then code.
*/
function prerequisiteOrder(codes) {
  const inList = new Set(codes);
  // (A lecture and its lab that require each other, PHYSICS 7D and 7LD, are
  // taken together: neither waits for the other.)
  const needs = new Map(codes.map(code => [code, coursesIn(nodesById[code].requires)
    .filter(c => inList.has(c) && c !== code && !coursesIn(nodesById[c].requires).includes(code))]));
  // Each round takes, of the courses whose listed prerequisites are in the
  // order, the one with the longest chain of the map's courses waiting on it
  // (chainAfter); then by the map's column, then code. MSE 165A comes before
  // MSE 165B, 165C and 189A (Fall, Winter, Spring, Fall), so it goes in
  // before a course nothing waits on, and the chain starts early.
  const order = [];
  const done = new Set();
  const rank = (a, b) => (chainAfter(b) - chainAfter(a)) || (nodesById[a].column - nodesById[b].column) || bySortKey(a, b);
  let left = codes.slice();
  while (left.length) {
    let ready = left.filter(code => needs.get(code).every(c => done.has(c)));
    if (!ready.length) ready = left;        // (a loop: the map has none, but be safe)
    const next = ready.sort(rank)[0];
    order.push(next);
    done.add(next);
    left = left.filter(code => code !== next);
  }
  return order;
}

// The longest chain of courses on the map that need a course, one after
// another (PHYSICS 7D: ENGRMAE 60, then 106, then 151A, then 151B: 4).
// Counted over the whole map, not only the courses being placed, since the
// courses that wait on it may be added later. Kept per map.
let chainCache = { graph: null, lengths: new Map() };
function chainAfter(code) {
  if (chainCache.graph !== graph) {
    const waiting = new Map();
    Object.values(nodesById).forEach(function (node) {
      coursesIn(node.requires).forEach(function (need) {
        if (need === node.id) return;
        if (!waiting.has(need)) waiting.set(need, []);
        waiting.get(need).push(node.id);
      });
    });
    chainCache = { graph: graph, lengths: new Map(), waiting: waiting };
  }
  const lengths = chainCache.lengths;
  const waiting = chainCache.waiting;
  function walk(c, trail) {
    if (lengths.has(c)) return lengths.get(c);
    if (trail.has(c)) return 0;
    trail.add(c);
    const n = (waiting.get(c) || []).reduce((most, next) => Math.max(most, 1 + walk(next, trail)), 0);
    trail.delete(c);
    lengths.set(c, n);
    return n;
  }
  return walk(code, new Set());
}

// A safety pass: a course that still sits before a prerequisite placed
// later (a full quarter can push a prerequisite back) is placed again.
/*
  A course Auto-fill put after the regular years, because the quarters it
  is offered in were full when its turn came, moves back when a course in
  one of those quarters can move to a later quarter with room. Riverside's
  CS 168 (Fall only) went to year 5 while Spring of year 4 was empty; CS 152
  moves to that Spring and CS 168 takes its Fall. When its prerequisites
  stop it, they are pulled back first, the same way, up to four deep
  (Irvine's CHEM 145A waits on CHEM 132A-C, which wait on CHEM 5). A move
  is kept only if no course's prerequisites stop being met. Elective slots
  past the regular years then move to a regular quarter with room, and
  empty years go.
*/
function pullLateCourses() {
  const regularYears = plan.firstYear === 3 ? 2 : 4;
  const lastRegular = plan.firstYear + regularYears - 1;
  const yearOf = slot => Number(slot.split("-")[0]);
  const auto = plan.auto || {};
  const flagged = () => Object.keys(plan.placed).filter(c => missingPrereqs(c).length).sort().join("|");
  const regular = planSlots().filter(s => s.year <= lastRegular && s.q !== "U");
  const movable = c => auto[c] && !isDone(c) && !concurrentPartners(c).length;
  const fits = (code, slot) => offeredIn(code, slot.q) && slot.year >= placementYear(code) &&
    quarterUnits(slot.id, code) + unitsOf(code) <= plan.cap && metAt(courseInfo(code).requires, slotIndex(slot.id), code, true);
  let before = "";

  // Put `code` in `slot`, moving one other course of that quarter to a
  // later regular quarter if there's no room.
  function putIn(code, slot) {
    const from = plan.placed[code];
    if (fits(code, slot)) {
      plan.placed[code] = slot.id;
      if (flagged() === before) return true;
      plan.placed[code] = from;
      return false;
    }
    const others = Object.keys(plan.placed).filter(c => plan.placed[c] === slot.id && c !== code && movable(c));
    for (const other of others) {
      for (const later of regular.filter(s => slotIndex(s.id) > slotIndex(slot.id))) {
        plan.placed[other] = later.id;            // (moved first, so its units leave the quarter)
        if (fits(other, later) && fits(code, slot)) {
          plan.placed[code] = slot.id;
          if (flagged() === before) return true;
          plan.placed[code] = from;
        }
        plan.placed[other] = slot.id;
      }
    }
    return false;
  }

  // The planned courses that keep a requisite from being met by quarter
  // number i: in a "one of", those of the option already planned (CHEM 5,
  // of "CHEM 5 or MATH 3A and a programming course").
  function blockingCourses(node, i, self) {
    if (!node || metAt(node, i, self, true)) return [];
    if (node.type === "course") return node.code !== self && plan.placed[node.code] && !isDone(node.code) ? [node.code] : [];
    if (node.type === "and") return node.items.flatMap(item => blockingCourses(item, i, self));
    if (node.type === "or") {
      const planned = node.items.find(o => hasCourses(o) && plannable(o));
      return planned ? blockingCourses(planned, i, self) : [];
    }
    return [];
  }

  // Move `code` to a regular quarter before quarter number `limit`.
  function pullBefore(code, limit, depth) {
    const requires = courseInfo(code).requires;
    for (const slot of regular) {
      const i = slotIndex(slot.id);
      if (i >= limit) break;
      if (!offeredIn(code, slot.q) || slot.year < placementYear(code)) continue;
      const saved = Object.assign({}, plan.placed);
      if (!metAt(requires, i, code, true)) {
        const blocking = blockingCourses(requires, i, code);
        if (!depth || !blocking.length || !blocking.every(c => movable(c) && pullBefore(c, i, depth - 1)) ||
            !metAt(requires, i, code, true)) {
          plan.placed = saved;
          continue;
        }
      }
      if (putIn(code, slot)) return true;
      plan.placed = saved;
    }
    return false;
  }

  const late = Object.keys(plan.placed).filter(c => movable(c) && yearOf(plan.placed[c]) > lastRegular)
    .sort((a, b) => slotIndex(plan.placed[a]) - slotIndex(plan.placed[b]));
  for (const code of late) {
    before = flagged();
    const saved = Object.assign({}, plan.placed);
    if (!pullBefore(code, slotIndex(plan.placed[code]), 4) || flagged() !== before) plan.placed = saved;
  }
  // Elective slots past the regular years: to the regular quarter from year
  // 3 with the most room.
  for (const entry of plan.electives || []) {
    if (yearOf(entry.slot) <= lastRegular || entry.repeat) continue;
    let best = null;
    for (const slot of planSlots()) {
      if (slot.year > lastRegular || slot.q === "U" || slot.year < Math.min(3, lastRegular)) continue;
      const used = quarterUnits(slot.id);
      if (used + slotUnits(entry) <= plan.cap && (best === null || used < quarterUnits(best.id))) best = slot;
    }
    if (best) entry.slot = best.id;
  }
  const used = Object.values(plan.placed).concat((plan.electives || []).map(e => e.slot));
  while (plan.years > regularYears && !used.some(slot => yearOf(slot) === plan.firstYear + plan.years - 1)) plan.years -= 1;
}

function repairOrder() {
  for (let round = 0; round < 4; round++) {
    let moved = false;
    for (const code of Object.keys(plan.placed)) {
      if (isDone(code) || !missingPrereqs(code).length) continue;
      const before = plan.placed[code];
      const wasAuto = (plan.auto || {})[code];
      delete plan.placed[code];
      if (!placeCourse(code)) plan.placed[code] = before;
      if (wasAuto) plan.auto[code] = true;
      else if (plan.placed[code] !== before) moved = true;
    }
    if (!moved) return;
  }
}

/*
  "Take one of" lists of 2–4 options: { options: [["MATH 2A"], ["MATH 3A"]],
  required }. `required` means every rule above it is "all of", so the
  student must take one of them (not one option among electives).
*/
function pickOneSets() {
  const sets = [];
  // An option's courses: one course, or a group of them; inside a group, a
  // "one of" list counts as its first course still offered ("POLI 5 or
  // POLI 5D or ECON 5" -> POLI 5).
  function codesOf(item) {
    if (item.type === "course") return item.code ? [item.code] : null;
    if (item.type === "all") {
      const parts = item.items.map(function (i) {
        if (i.type === "course") return i.code ? [i.code] : null;
        if (i.type === "choose" && i.count === 1 && i.items.every(c => c.type === "course" && c.code)) {
          const first = i.items.find(c => nodesById[c.code] && nodesById[c.code].status === "active") || i.items[0];
          return [first.code];
        }
        return null;
      });
      return parts.every(Boolean) ? parts.flat() : null;
    }
    return null;
  }
  (function visitAll(nodes, required) {
    for (const node of nodes) {
      if (node.optional) continue;      // (an honors program isn't filled in)
      // "One of" up to four courses, or of any number of course groups
      // (Data Science: one of five two-course pairs). A longer list of
      // single courses is an elective list and gets a slot instead.
      const groups = node.items && node.items.every(i => i.type === "all");
      if (node.type === "choose" && node.count === 1 && node.items.length >= 2 && (node.items.length <= 4 || groups)) {
        const options = node.items.map(codesOf);
        if (options.every(Boolean)) {
          // (The other courses of an option's own "one of", like CHEM 14AE beside
          // 14A: not planned unless the student picks them.)
          const others = node.items.map(item => item.type !== "all" ? [] : item.items
            .filter(i => i.type === "choose" && i.count === 1).flatMap(i => i.items.map(c => c.code).filter(Boolean))
            .filter(code => !codesOf(item).includes(code)));
          sets.push({ options: options, others: others, required: required });
          continue;
        }
      }
      // ("Choose 5" of exactly five items is all of them.)
      const everyItem = node.type === "all" ||
        (node.type === "choose" && node.items && node.count >= node.items.filter(i => i.type !== "text").length);
      if (node.items) visitAll(node.items, required && everyItem);
    }
  })(graph.major.sections.map(s => s.requirement), true);
  return sets;
}

/*
  An elective slot goes, from year 3 on, in the quarter with the fewest
  units so far (the earliest one if several tie). Filling the first quarter
  with room each time used to load Fall and Winter of year 4 and leave
  Spring nearly empty; this spreads them out. A year is added only when
  no quarter has room.
*/
function addElectiveSlot(key, repeat) {
  plan.electives = plan.electives || [];
  const slots = planSlots();
  const units = repeat ? unitsOf(repeat) : ELECTIVE_UNITS;
  // (A repeated course, like an ensemble, goes from the first year.)
  let from = repeat ? firstOpenIndex() : Math.max(0, slots.findIndex(s => s.year >= 3), firstOpenIndex());
  for (;;) {
    const list = planSlots();
    let best = null;
    for (let i = from; i < list.length; i++) {
      if (list[i].q === "U") continue;
      const used = quarterUnits(list[i].id);
      if (used + units <= plan.cap && (best === null || used < quarterUnits(best.id))) best = list[i];
    }
    if (best) {
      const entry = { id: "e" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), key: key, slot: best.id };
      if (repeat) entry.repeat = repeat;
      plan.electives.push(entry);
      return true;
    }
    if (plan.years + plan.firstYear - 1 >= MAX_YEARS) return false;
    plan.years += 1;
  }
}

// Move a course or elective slot one quarter earlier (-1) or later (+1).
function moveSelected(step) {
  const slots = planSlots();
  const elective = (plan.electives || []).find(e => e.id === planSelected);
  const current = elective ? elective.slot : plan.placed[planSelected];
  const index = slots.findIndex(s => s.id === current) + step;
  if (index < 0) return;
  if (index >= slots.length) {
    if (plan.years + plan.firstYear - 1 >= MAX_YEARS) return;
    plan.years += 1;
  }
  const target = planSlots()[index].id;
  if (elective) elective.slot = target; else plan.placed[planSelected] = target;
  planChanged();
}

function moveTo(id, slotId) {
  const elective = (plan.electives || []).find(e => e.id === id);
  if (elective) elective.slot = slotId;
  else {
    plan.placed[id] = slotId;
    delete (plan.auto || {})[id];          // moved by hand: the student's choice now
    const info = courseInfo(id);
    plan.info = plan.info || {};
    plan.info[id] = { title: info.title, units: info.units, offered: info.offered };
  }
  planChanged();
}

function removeSelected() {
  if ((plan.electives || []).some(e => e.id === planSelected)) {
    plan.electives = plan.electives.filter(e => e.id !== planSelected);
  } else {
    delete plan.placed[planSelected];
  }
  planSelected = null;
  planChanged();
  showPlanSummary();
}

// ===========================================================================
// 9. Sharing, downloading, clearing
// ===========================================================================

/*
  A share link carries the plan itself in the address, so it works with no
  server: the plan as JSON, turned into URL-safe letters (base64). Grades
  are left out; they're the student's own business.
*/
function packPlan() {
  const data = {
    f: plan.firstYear, y: plan.years, s: plan.startYear, u: plan.summer ? 1 : 0, c: plan.cap,
    p: plan.placed, v: plan.units, e: (plan.electives || []).map(e => e.repeat ? [e.key, e.slot, e.repeat] : [e.key, e.slot]),
  };
  return btoa(JSON.stringify(data)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function unpackPlan(text) {
  try {
    const data = JSON.parse(atob(text.replace(/-/g, "+").replace(/_/g, "/")));
    // A link can hold anything, and what it holds is saved, so keep only
    // what a real plan has: a start year near now, quarters like "1-F",
    // numbers of units, and elective slots with a key and a quarter.
    const start = Number(data.s);
    const isSlot = slot => typeof slot === "string" && /^-?\d+-[FWSU]$/.test(slot);
    const placed = {};
    for (const [code, slot] of Object.entries(data.p && typeof data.p === "object" ? data.p : {})) {
      if (isSlot(slot)) placed[code] = slot;
    }
    const units = {};
    for (const [code, n] of Object.entries(data.v && typeof data.v === "object" ? data.v : {})) {
      if (typeof n === "number") units[code] = n;
    }
    const electives = (Array.isArray(data.e) ? data.e : [])
      .filter(e => Array.isArray(e) && typeof e[0] === "string" && isSlot(e[1]));
    return {
      firstYear: data.f === 3 ? 3 : 1,
      years: Math.min(MAX_YEARS, Math.max(1, Number(data.y) || 4)),
      startYear: Number.isInteger(start) && Math.abs(start - defaultStartYear()) <= 50 ? start : defaultStartYear(),
      summer: Boolean(data.u),
      cap: Number(data.c) || defaultTermCap(),
      placed: placed,
      units: units,
      // (A third entry is a repeated course: [key, slot, "MUS A 42"].)
      electives: electives.map((e, i) => Object.assign({ id: "e" + i, key: e[0], slot: e[1] },
                                                       typeof e[2] === "string" && e[2] ? { repeat: e[2] } : {})),
    };
  } catch (error) {
    return null;
  }
}

function shareLink() {
  const url = location.href.split("#")[0] + planHashFor(currentPrograms) + "/" + packPlan();
  if (navigator.clipboard && location.protocol !== "file:") {
    navigator.clipboard.writeText(url).then(
      () => say("Link copied. It holds your plan (not your grades); anyone who opens it gets a copy."),
      () => say("Copy this link: " + url));
  } else {
    say("Copy this link: " + url);
  }
}

// The plan as a spreadsheet file (CSV opens in Excel, Numbers or Google Sheets).
function downloadPlan() {
  const rows = [["Year", "Quarter", "Course", "Title", "Units", "Grade"]];
  for (const slot of planSlots()) {
    const codes = Object.keys(plan.placed).filter(c => plan.placed[c] === slot.id).sort(bySortKey);
    for (const code of codes) {
      rows.push([slot.year, slotName(slot.id), code, courseInfo(code).title || "", unitsOf(code), plan.grades[code] || ""]);
    }
    for (const e of (plan.electives || []).filter(e => e.slot === slot.id)) {
      rows.push([slot.year, slotName(slot.id), slotTitle(e), "", slotUnits(e), ""]);
    }
  }
  // A cell starting with = + - or @ is a formula to a spreadsheet; a course
  // code from a shared link could be one, so such cells get a ' in front.
  const cell = v => String(v).replace(/^[=+\-@\t\r]/, "'$&");
  const csv = rows.map(r => r.map(v => '"' + cell(v).replace(/"/g, '""') + '"').join(",")).join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  link.download = "ucsb-plan.csv";
  document.body.appendChild(link);
  link.click();
  link.remove();
  say("Downloaded ucsb-plan.csv.");
}

function clearPlan() {
  if (!window.confirm("Clear every course and elective slot from your plan? Grades and credit stay.")) return;
  plan.placed = {};
  plan.electives = [];
  planSelected = null;
  say("Plan cleared.");
  planChanged();
}

planEl.autofill.addEventListener("click", autoFill);
planEl.share.addEventListener("click", shareLink);
planEl.download.addEventListener("click", downloadPlan);
planEl.print.addEventListener("click", printPlan);
planEl.clear.addEventListener("click", clearPlan);

// ===========================================================================
// 10. Clicks and dragging
// ===========================================================================

planEl.area.addEventListener("click", function (event) {
  const target = event.target.closest("button");
  if (!target) return;
  if (target.dataset.reqToggle) {
    const group = target.closest(".req-group");
    openGroups[target.dataset.reqToggle] = group.classList.contains("collapsed");
    drawRequirements();
  } else if (target.dataset.planAdd) {
    addCourse(target.dataset.planAdd);
  } else if (target.dataset.planTaken) {
    markRetiredTaken(target.dataset.planTaken);
  } else if (target.dataset.planShow) {
    const id = target.dataset.planShow;
    if ((plan.electives || []).some(e => e.id === id)) showElectiveSlot(id); else showPlanCourse(id);
  } else if (target.dataset.planElective) {
    if (addElectiveSlot(target.dataset.planElective)) say("Added an elective slot.");
    planChanged();
  } else if (target.dataset.planYears) {
    const change = Number(target.dataset.planYears);
    const last = plan.firstYear + plan.years - 1;
    if (change < 0 && (Object.values(plan.placed).some(s => s.startsWith(last + "-")) ||
                       (plan.electives || []).some(e => e.slot.startsWith(last + "-")))) {
      say("Year " + last + " has courses in it; move them first.");
      return;
    }
    plan.years = Math.min(MAX_YEARS - plan.firstYear + 1, Math.max(1, plan.years + change));
    planChanged();
  }
});

// "I took it" on a retired course: the same mark as the map's "I've taken
// this course" box, so it counts toward the requirements.
function markRetiredTaken(code) {
  if (taken.has(code)) taken.delete(code); else taken.add(code);
  // (Taken already: the place held for its substitute goes.)
  if (taken.has(code)) delete plan.placed[code];
  doneChanged();
  saveTaken();
  updateTakenStatus();
  refreshPlan();
  showPlanCourse(code);
}

// The panel's buttons, while the Plan view is open.
el.panelBody.addEventListener("click", function (event) {
  if (currentView !== "plan") return;
  const target = event.target.closest("button");
  if (!target) return;
  if ("planClose" in target.dataset) {
    showPlanSummary();
    closeSheet();
  } else if (target.dataset.planMove) {
    moveSelected(Number(target.dataset.planMove));
  } else if ("planRemove" in target.dataset) {
    removeSelected();
  } else if (target.dataset.planAdd) {
    addCourse(target.dataset.planAdd);
  } else if (target.dataset.planTaken) {
    markRetiredTaken(target.dataset.planTaken);
  } else if (target.dataset.planFill) {
    // Fill an elective slot with an actual course, in the same quarter.
    const slot = plan.electives.find(e => e.id === planSelected);
    plan.electives = plan.electives.filter(e => e.id !== planSelected);
    moveTo(target.dataset.planFill, slot.slot);
    showPlanCourse(target.dataset.planFill);
  }
});
el.panelBody.addEventListener("change", function (event) {
  if (currentView !== "plan" || !event.target.dataset.planUnits) return;
  plan.units[event.target.dataset.planUnits] = Number(event.target.value);
  planChanged();
});

// Drag a course (from the grid or the requirements) onto a quarter.
planEl.area.addEventListener("dragstart", function (event) {
  const item = event.target.closest("[data-plan-drag]");
  if (!item) return;
  event.dataTransfer.setData("text/plain", item.dataset.planDrag);
  event.dataTransfer.effectAllowed = "move";
});
planEl.area.addEventListener("dragover", function (event) {
  const cell = event.target.closest("[data-plan-slot]");
  if (!cell) return;
  event.preventDefault();
  cell.classList.add("drop");
});
planEl.area.addEventListener("dragleave", function (event) {
  const cell = event.target.closest("[data-plan-slot]");
  if (cell) cell.classList.remove("drop");
});
planEl.area.addEventListener("drop", function (event) {
  const cell = event.target.closest("[data-plan-slot]");
  if (!cell) return;
  event.preventDefault();
  const id = event.dataTransfer.getData("text/plain");
  if (id) moveTo(id, cell.dataset.planSlot);
});
