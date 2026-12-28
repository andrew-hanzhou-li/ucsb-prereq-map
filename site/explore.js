/*
  explore.js: what the side panel tells a student beyond the program on
  screen. Each part is a short section in the map's summary (map-panel.js,
  showMajorSummary) or the plan's (plan-grid.js, showPlanSummary):

    1. Units to graduate     the plan's units against the degree's total
                             (campus.js, CAMPUS_DETAILS.degree)
    2. Next term             courses whose prerequisites are done and that
                             are usually offered next quarter or semester
    3. Keep on schedule      courses in the coming year that, taken a term
                             later, push the end of the plan back
    4. Shared courses        with two programs, the courses that count in both
    5. Close to              minors and majors 1-3 courses away, from what is
                             done and planned (data/<campus>/requirements.json,
                             pipeline/build_reqindex.py)
    6. Compare with          what carries over to another major

  Parts 5 and 6 read every program's requirements, so they load that file
  the first time they're needed. The one-file copy doesn't have it and
  leaves them out.

  Loaded after the plan's files: it uses their names only when called.
*/

// ===========================================================================
// 1. Units to graduate
// ===========================================================================

// Units already earned: courses marked taken, college credit, and one
// course for each AP exam (an exam that counts as "MATH 2A, 3A or 34A"
// earns the units once). A course both done and in the plan counts once, and
// so does one marked under two of its codes.
function earnedCodes() {
  const codes = new Set(taken);
  for (const code of credit.transfer) codes.add(code);
  for (const examName of Object.keys(credit.ap)) {
    const row = apRow(examName, credit.ap[examName]);
    if (row && row.equivalents.length) codes.add(row.equivalents[0]);
  }
  const once = new Set();
  const own = new Set();
  for (const code of codes) {
    if ((canRepeat.has(code) ? plan.placed[code] : plannedAs(code)) || own.has(ownName(code))) continue;
    own.add(ownName(code));
    once.add(code);
  }
  return Array.from(once);
}

// UC numbering: 100-199 is upper division at every campus ("ECS 140A",
// "CS 010A", "MATH 023").
function isUpperDivision(code) {
  const info = courseInfo(code);
  if (info.level) return info.level === "upper";
  const number = code.match(/(\d+)[A-Z]*$/);
  return Boolean(number) && Number(number[1]) >= 100 && Number(number[1]) < 200;
}

function unitTotals() {
  let planned = 0, earned = 0, upper = 0;
  const counted = new Set();
  for (const code of Object.keys(plan.placed)) {
    if (failedCourse(code)) continue;      // (no units for a failed course)
    if (counted.has(ownName(code))) continue;     // (nor for the same course again)
    if (withoutCredit(code, [], true)) continue;        // (nor for one that earns none after another)
    counted.add(ownName(code));
    const units = unitsOf(code);
    planned += units;
    if (isUpperDivision(code)) upper += units;
  }
  planned += (plan.electives || []).reduce((sum, e) => sum + slotUnits(e), 0);
  for (const code of earnedCodes()) {
    const units = codesOf(code).some(c => nodesById[c] || (plan.info || {})[c]) ? unitsOf(code) : ELECTIVE_UNITS;
    earned += units;
    if (isUpperDivision(code)) upper += units;
  }
  return { planned: planned, earned: earned, upper: upper };
}

function unitsHtml() {
  const degree = campusDetails().degree;
  if (!degree) return "";
  const t = unitTotals();
  const total = t.planned + t.earned;
  const word = campusDetails().unitWord || "units";
  const share = n => Math.min(100, Math.round(100 * n / degree.units)) + "%";
  let html = '<section class="explore" id="explore-units"><h3>' + word.charAt(0).toUpperCase() + word.slice(1) +
             " to graduate</h3>";
  html += '<div class="unit-bar" role="img" aria-label="' + total + " of " + degree.units + " " + word + '">' +
          '<span class="earned" style="width:' + share(t.earned) + '"></span>' +
          '<span class="planned" style="width:' + share(t.planned) + '"></span></div>';
  html += "<p><strong>" + total + "</strong> of the " + degree.units + " " + word + " a bachelor's degree needs" +
          (t.earned ? ": " + t.earned + " done and " + t.planned + " planned" : "") + "." +
          (total < degree.units ? " General education and free electives make up the rest." : "") + "</p>";
  if (degree.upper) {
    html += "<p>Upper division: " + t.upper + " of " + degree.upper + " " + word +
            (degree.upperNote ? " (" + escapeHtml(degree.upperNote) + ")" : "") + ".</p>";
  } else {
    html += "<p>Upper division in this plan: " + t.upper + " " + word +
            (degree.upperNote ? "; the number needed " + escapeHtml(degree.upperNote) : "; check your college for the number needed") + ".</p>";
  }
  return html + "</section>";
}

// ===========================================================================
// 2. Next term
// ===========================================================================

// The terms of a plan year, in order: F W S (U) or F S (U).
function yearKeys() {
  return QUARTERS.filter(q => q.key !== "U" || plan.summer).map(q => q.key);
}

// The quarter or semester after the one in session: { key, name } ("W", "Winter 2027").
function nextTerm(now) {
  const current = currentQuarterName(now || new Date());
  const keys = yearKeys();
  const byName = name => QUARTERS.find(q => q.name === name);
  if (!current) {
    // A summer that isn't planned: next is Fall.
    const year = Number(new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles", year: "numeric" }).format(now || new Date()));
    return { key: "F", name: "Fall " + year };
  }
  const [season, yearText] = current.split(" ");
  const key = byName(season).key;
  const next = keys[(keys.indexOf(key) + 1) % keys.length];
  const year = Number(yearText) + (key === "F" ? 1 : 0);
  return { key: next, name: QUARTERS.find(q => q.key === next).name + " " + year };
}

/*
  Courses to take next term: not done, still in the catalog, every course
  prerequisite done or planned before then, and usually offered then. Required courses come first,
  then the ones with the longest chain of courses after them (the ones that
  hold the most back). Electives count only when their prerequisites are
  real courses the student has done (canTakeNext), or the list would be
  every elective with no prerequisites.
*/
function nextTermCourses(term) {
  const season = QUARTERS.find(q => q.key === term.key).name;
  const rank = { required: 0, choice: 1, prerequisite: 2, elective: 3 };
  const skip = optionsNotNeeded();
  // Courses planned for this term or earlier are under way, not next (a failed one is over).
  const names = planSlots().map(x => slotName(x.id));
  const nextAt = names.indexOf(term.name);
  const before = code => plannedAs(code) && !failedCourse(plannedAs(code)) && nextAt >= 0 &&
                         names.indexOf(slotName(plan.placed[plannedAs(code)])) < nextAt;
  return graph.nodes.filter(function (n) {
    if (isDone(n.id) || n.status !== "active" || skip.has(n.id) || before(n.id)) return false;
    // Prerequisites done, or planned before that term (the plan's own order).
    if (!(nextAt >= 0 ? metAt(n.requires, nextAt, n.id) : isMet(n.requires))) return false;
    if (n.role === "elective" && !canTakeNext(n)) return false;
    // A course outside the program (a prerequisite's option) only when the
    // plan takes it: most are other ways to meet a prerequisite.
    if (!n.in_major && !plannedAs(n.id)) return false;
    if (term.key === "U") return plan.summer;
    return offeredList(n.id).includes(season);
  }).sort(function (a, b) {
    return (rank[a.role] - rank[b.role]) ||
           ((typeof chainAfter === "function" ? chainAfter(b.id) - chainAfter(a.id) : 0)) ||
           a.id.localeCompare(b.id);
  }).filter((n, i, all) => all.findIndex(m => codesOf(n.id).includes(m.id)) === i);     // (a course under two codes once)
}

/*
  Options a student no longer needs: in a "one of" (or "N of") whose count
  is already met by done or planned options, the other options. MATH 3A
  isn't worth suggesting once MATH 2A-2B fill the same place.
*/
function optionsNotNeeded() {
  const skip = new Set();
  const have = code => isDone(code) || Boolean(plannedAs(code) && !failedCourse(plannedAs(code)));
  function codes(node) {
    if (!node) return [];
    if (node.type === "course") return node.code ? [node.code] : [];
    return (node.items || []).flatMap(codes);
  }
  function visit(node) {
    if (!node || !node.items) return;
    if (node.type === "choose") {
      const met = node.items.filter(item => { const c = codes(item); return c.length && c.every(have); });
      if (met.length >= (node.count || 1)) {
        for (const item of node.items) if (!met.includes(item)) codes(item).filter(c => !have(c)).forEach(c => skip.add(c));
        return;
      }
    }
    node.items.forEach(visit);
  }
  for (const section of graph.major.sections) visit(section.requirement);
  return skip;
}

const NEXT_SHOWN = 8;

// A section folded to its one-line heading, with a count beside it. The
// panel is redrawn after every change to the plan, so the sections the
// reader opened stay open (openFolds).
const openFolds = new Set();
function foldStart(id, title, count) {
  return '<details class="explore fold" id="' + id + '"' + (openFolds.has(id) ? " open" : "") + "><summary><h3>" +
         escapeHtml(title) + "</h3>" + (count ? ' <span class="fold-count">' + count + "</span>" : "") + "</summary>";
}

function nextTermHtml() {
  if (!graph || !graph.nodes.length) return "";
  const term = nextTerm();
  const list = nextTermCourses(term);
  let html = foldStart("explore-next", "You can take in " + term.name, list.length);
  if (!list.length) return html + "<p>Nothing in this " + escapeHtml(thisProgram()) + " is open to you then.</p></details>";
  html += "<ul class=\"course-list\">" + list.slice(0, NEXT_SHOWN).map(function (n) {
    const as = plannedAs(n.id);
    const where = as ? ' <span class="note">' + (failedCourse(as) ? "failed in " : "in your plan, ") + escapeHtml(slotName(plan.placed[as])) + "</span>" : "";
    return '<li><button type="button" class="link-button" data-explore-course="' + escapeHtml(n.id) + '">' +
           escapeHtml(n.id) + "</button> " + escapeHtml(n.title || "") + where + "</li>";
  }).join("") + "</ul>";
  if (list.length > NEXT_SHOWN) html += '<p class="note">and ' + (list.length - NEXT_SHOWN) + " more.</p>";
  html += '<p class="note">From what you\'ve taken, have credit for or planned before then, and when each course is usually offered. Check the Schedule of Classes.</p>';
  return html + "</details>";
}

// ===========================================================================
// 3. Keep on schedule
// ===========================================================================

// Where each placed course sits: { code: index into planSlots() }.
function planPositions() {
  const ids = planSlots().map(s => s.id);
  const pos = {};
  for (const code of Object.keys(plan.placed)) {
    const i = ids.indexOf(plan.placed[code]);
    if (i >= 0) pos[code] = i;
  }
  return pos;
}

function lastIndex(pos) {
  const ids = planSlots().map(s => s.id);
  let last = -1;
  for (const code of Object.keys(pos)) last = Math.max(last, pos[code]);
  for (const e of plan.electives || []) last = Math.max(last, ids.indexOf(e.slot));
  return last;
}

// The name of term `i`, counting on past the plan's last year if needed.
function termNameAt(i) {
  const keys = yearKeys();
  return slotName((planStartYear() + Math.floor(i / keys.length)) + "-" + keys[i % keys.length]);
}

// The first term from `i` on when the course is usually offered.
function offeredFrom(code, i) {
  const keys = yearKeys();
  const slots = planSlots();
  for (let j = i; j < i + 3 * keys.length; j++) {
    const slot = slots[j] || { year: Infinity, q: keys[j % keys.length] };
    if (offeredInSlot(code, slot)) return j;
  }
  return i;
}

/*
  The earliest term a course can be in, given where its prerequisites are
  (`pos`): after each one, or with it if "may be taken at the same time".
  "One of" takes its earliest option. A prerequisite that is neither done
  nor in the plan sets no limit (the plan already flags it).
*/
function earliestIndex(node, pos) {
  if (!node) return null;
  if (node.type === "course") {
    if (isDone(node.code)) return -1;
    const at = pos[codesOf(node.code).find(c => pos[c] !== undefined)];
    if (at === undefined) return null;
    return node.concurrent ? at : at + 1;
  }
  if (node.type === "condition") return null;
  const values = node.items.map(i => earliestIndex(i, pos)).filter(v => v !== null);
  if (!values.length) return null;
  return node.type === "and" ? Math.max(...values) : Math.min(...values);
}

/*
  Move `code` one term later (to the next term it's offered) and push every
  course after it as far as its prerequisites now need. Returns the plan's
  last term before and after. Unit limits are left out: it's a warning, not
  a new plan.
*/
function delayEffect(code) {
  const pos = planPositions();
  const before = lastIndex(pos);
  const moved = Object.assign({}, pos);
  moved[code] = offeredFrom(code, pos[code] + 1);
  const order = Object.keys(pos).filter(c => c !== code).sort((a, b) => pos[a] - pos[b]);
  for (let round = 0; round < 20; round++) {
    let changed = false;
    for (const other of order) {
      const earliest = earliestIndex(courseInfo(other).requires, moved);
      if (earliest !== null && moved[other] < earliest) {
        moved[other] = offeredFrom(other, earliest);
        changed = true;
      }
    }
    if (!changed) break;
  }
  return { before: before, after: lastIndex(moved) };
}

// The courses in the coming year of terms, from the one in session (or the
// plan's first year, when it starts later), that would push the plan back.
function scheduleRisks() {
  const slots = planSlots();
  const names = slots.map(s => slotName(s.id));
  const current = currentQuarterName(new Date());
  let from = current ? names.indexOf(current) : -1;
  if (from < 0) {
    const firstName = names[0];
    from = 0;
    if (current && firstName && compareTermNames(current, firstName) > 0) return [];   // the plan is over
  }
  const risks = [];
  for (const code of Object.keys(plan.placed)) {
    const i = slots.findIndex(s => s.id === plan.placed[code]);
    if (i < from || i >= from + yearKeys().length || isDone(code)) continue;
    const effect = delayEffect(code);
    if (effect.after > effect.before) risks.push({ code: code, term: names[i], before: effect.before, after: effect.after });
  }
  return risks.sort((a, b) => (b.after - b.before) - (a.after - a.before) || a.code.localeCompare(b.code));
}

// "Spring 2027" vs "Fall 2026": which comes later (positive if a is later).
function compareTermNames(a, b) {
  const order = ["Winter", "Spring", "Summer", "Fall"];
  const [sa, ya] = a.split(" "), [sb, yb] = b.split(" ");
  return (Number(ya) - Number(yb)) || (order.indexOf(sa) - order.indexOf(sb));
}

function scheduleHtml() {
  const risks = scheduleRisks();
  if (!risks.length) return "";
  let html = '<section class="explore" id="explore-schedule"><h3>Keep on schedule</h3>';
  html += "<ul class=\"course-list\">" + risks.map(function (r) {
    return '<li><button type="button" class="link-button" data-explore-course="' + escapeHtml(r.code) + '">' +
           escapeHtml(r.code) + "</button> in " + escapeHtml(r.term) + ": a " + TERM_WORD +
           " later moves your last " + TERM_WORD + " from " + escapeHtml(termNameAt(r.before)) + " to " +
           escapeHtml(termNameAt(r.after)) + ".</li>";
  }).join("") + "</ul>";
  html += '<p class="note">Each starts a chain of courses with no room to spare, counting when they\'re usually offered.</p>';
  return html + "</section>";
}

// ===========================================================================
// 4. Shared courses
// ===========================================================================

function sharedHtml() {
  const programs = graph.major.programs || [];
  if (programs.length < 2) {
    // One program: say that a minor or a second major can go beside it.
    const title = majors.some(m => m.kind === "minor") ? "Add a minor or second major" : "Add a second major";
    return foldStart("explore-add", title) +
           "<p>Plan two programs together: the plan shows the courses they share and fills both.</p>" +
           '<button type="button" class="link-button" data-explore-focus>Choose another program</button></details>';
  }
  const shared = graph.nodes.filter(n => n.programs && n.programs.length > 1 &&
                                         willBeDone(n.id)).map(n => n.id).sort();
  let html = foldStart("explore-shared", "Shared by your programs", shared.length);
  if (!shared.length) return html + "<p>No course in your plan counts toward more than one of them.</p></details>";
  html += "<p>" + shared.length + (shared.length === 1 ? " course counts" : " courses count") +
          " toward more than one program: " + shared.map(escapeHtml).join(", ") + ".</p>";
  html += '<p class="note">The plan counts them in each program. Campuses and departments limit how many courses a major ' +
          "and a minor (or two majors) may share; check the catalog or ask your advisor.</p>";
  return html + "</details>";
}

// ===========================================================================
// 5-6. Other programs: what's close, and what a switch keeps
// ===========================================================================

let requirementIndex = null;      // { campus, promise } for data/<campus>/requirements.json

function loadRequirementIndex() {
  if (window.EMBEDDED) return Promise.resolve(null);
  if (!requirementIndex || requirementIndex.campus !== CAMPUS) {
    requirementIndex = { campus: CAMPUS, promise: fetch(dataUrl("requirements.json")).then(r => r.json())
      .catch(() => { requirementIndex = null; return null; }) };     // it didn't load: the next look tries again
  }
  return requirementIndex.promise;
}

/*
  The courses still needed for a requirement (the short form from
  build_reqindex.py), choosing the options with the fewest courses left.
  Each course counts toward one list only (`used`); a course required
  outright in two places is taken once. The same rule as fewest() there.
  `used` and `have` hold one code for each course, whatever codes it has
  (index.same, for the courses of programs that aren't on screen).
*/
function oneCode(index, code) {
  return (index.same || {})[code] || code;
}

const MAX_UNITS = 12;
function indexUnits(index, code) {
  const units = (index.courses[code] || [4])[0];
  return units > 0 && units <= MAX_UNITS ? units : 4;
}

// An option of a list whose courses all count already, here or in another list.
function usedUp(node, used, index) {
  if (typeof node === "string") return used.has(oneCode(index, node));
  return (node.a || node.i).every(item => usedUp(item, used, index));
}

function remaining(node, have, used, index) {
  if (typeof node === "string") {
    const course = oneCode(index, node);
    if (used.has(course)) return [];
    used.add(course);
    return have.has(course) ? [] : [node];
  }
  if (node.a) return node.a.flatMap(item => remaining(item, have, used, index));
  const items = node.i.filter(i => !usedUp(i, used, index));
  const order = items.map((item, n) => [remaining(item, have, new Set(used), index).length, n]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const missing = [];
  let groups = 0, units = 0;
  for (const [, n] of order) {
    if (node.c && groups >= node.c) break;
    if (node.u && units >= node.u) break;
    if (usedUp(items[n], used, index)) continue;     // (by an option just taken)
    const counted = new Set(used);
    const left = remaining(items[n], have, used, index);
    for (const code of used) if (!counted.has(code)) units += indexUnits(index, code);
    missing.push(...left);
    groups += 1;
  }
  if (node.u && units < node.u) {
    // Not enough listed courses for the units: a repeatable course again.
    const per = missing.length ? units / missing.length : 4;
    for (let k = Math.ceil((node.u - units) / (per || 4)); k > 0; k--) missing.push("(another course from the list)");
  }
  return missing;
}

function programLeft(program, have, index) {
  const used = new Set();
  return program.req.flatMap(node => remaining(node, have, used, index));
}

// Done and planned courses, the starting point for both parts.
function haveSet(index) {
  const have = new Set(Object.keys(plan.placed).filter(code => !failedCourse(code)).map(code => oneCode(index, code)));
  for (const code of Object.keys(index.courses).concat(Object.keys(index.same || {}))) if (isDone(code)) have.add(oneCode(index, code));
  return have;
}

function onScreen(program) {
  return currentPrograms.some(p => p.file === program.file);
}

const CLOSE_LIMIT = 3;

// Programs 1-3 courses away, that the student's courses already count
// toward (at least two), fewest left first.
function closePrograms(index) {
  const have = haveSet(index);
  if (!have.size) return [];
  const rows = [];
  for (const program of index.programs) {
    // (UCSB's pre-majors are a step toward a major, not a program to add.)
    if (onScreen(program) || /^Pre-/.test(program.name)) continue;
    const all = programLeft(program, new Set(), index);
    const left = programLeft(program, have, index);
    if (all.length < 3 || !left.length || left.length > CLOSE_LIMIT || all.length - left.length < 2) continue;
    rows.push({ program: program, left: left, total: all.length });
  }
  return rows.sort((a, b) => a.left.length - b.left.length || (a.program.kind === "minor" ? -1 : 1) ||
                              a.program.name.localeCompare(b.program.name)).slice(0, 6);
}

function closeHtml() {
  if (window.EMBEDDED) return "";
  return foldStart("explore-close", "You're close to").replace("<details", "<details hidden") + "</details>";
}

function fillClose(index) {
  const box = document.getElementById("explore-close");
  if (!box || !index) return;
  const rows = closePrograms(index);
  if (!rows.length) return;
  const entry = program => majors.find(m => m.file === program.file);
  box.querySelector(".fold-count") || box.querySelector("summary").insertAdjacentHTML("beforeend", ' <span class="fold-count"></span>');
  box.querySelector(".fold-count").textContent = rows.length;
  box.querySelectorAll("summary ~ *").forEach(e => e.remove());
  box.insertAdjacentHTML("beforeend", "<ul class=\"program-list\">" + rows.map(function (r) {
    const name = displayName(r.program.name);
    const left = r.left.length + " more: " + r.left.map(escapeHtml).join(", ");
    const more = r.program.text ? '; plus rules written in words' : "";
    return "<li><strong>" + escapeHtml(name) + "</strong> " + left + more +
           ' <button type="button" class="link-button" data-explore-add="' + escapeHtml(r.program.file) + '"' +
           (entry(r.program) ? "" : " hidden") + ">add to " + (currentView === "plan" ? "plan" : "map") + "</button></li>";
  }).join("") + "</ul>" +
    '<p class="note">Counting the courses you\'ve taken, have credit for and planned. A course often may count ' +
    "toward only one program, so check the overlap rules.</p>");
  box.hidden = false;
}

function compareHtml() {
  if (window.EMBEDDED || !majors.length) return "";
  const options = majors.filter(m => m.kind === "major" || m.kind === "minor")
    .map(m => '<option value="' + escapeHtml(displayName(m.name)) + '">').join("");
  return foldStart("explore-compare", "Thinking of switching?") +
         '<form class="compare-form" id="compare-form"><label for="compare-input">Compare with</label> ' +
         '<input id="compare-input" list="compare-options" autocomplete="off" placeholder="another ' +
         escapeHtml(campusDetails().program) + '…"><datalist id="compare-options">' + options + "</datalist> " +
         '<button type="submit" class="text-button">compare</button></form><div id="compare-result"></div></details>';
}

// Courses a term at this plan's pace: the planned courses over the terms they fill.
function planPace() {
  const used = new Set(Object.values(plan.placed));
  for (const e of plan.electives || []) used.add(e.slot);
  const courses = Object.keys(plan.placed).length + (plan.electives || []).length;
  return used.size ? Math.max(1, courses / used.size) : 3;
}

function compareWith(name, index) {
  const result = document.getElementById("compare-result");
  if (!result) return;
  const wanted = name.trim().toLowerCase();
  const other = index && index.programs.find(p => displayName(p.name).toLowerCase() === wanted || p.name.toLowerCase() === wanted);
  if (!other) {
    result.innerHTML = '<p class="note">Choose a program from the list.</p>';
    return;
  }
  const have = haveSet(index);
  const current = index.programs.filter(onScreen);
  const nowLeft = current.reduce((sum, p) => sum + programLeft(p, have, index).length, 0);
  const left = programLeft(other, have, index);
  const all = programLeft(other, new Set(), index);
  const counted = all.length - left.length;
  const pace = planPace();
  const extra = Math.ceil((left.length - nowLeft) / pace);
  const entry = majors.find(m => m.file === other.file);
  let html = "<p><strong>" + escapeHtml(displayName(other.name)) + "</strong>: " + counted + " of your courses count toward it; about " +
             left.length + " more to take (" + nowLeft + " left now in " + escapeHtml(thisProgram()) + ").</p>";
  if (extra > 0) html += "<p>At your plan's pace (" + pace.toFixed(1).replace(/\.0$/, "") + " a " + TERM_WORD + "), about " + extra + " more " +
                         TERM_WORD + (extra === 1 ? "" : "s") + ".</p>";
  else if (left.length < nowLeft) html += "<p>That's fewer courses than you have left now.</p>";
  if (left.length) html += '<p class="note">Still to take, for example: ' + left.slice(0, 12).map(escapeHtml).join(", ") + (left.length > 12 ? ", …" : "") + "</p>";
  if (other.text) html += '<p class="note">It also has rules written in words that this count leaves out.</p>';
  if (entry) html += '<p><a href="' + escapeHtml(hashFor([entry], null)) + '">Open its map</a> (your taken courses stay marked)</p>';
  result.innerHTML = html;
}

// ===========================================================================
// Putting it in the panel
// ===========================================================================

// The sections for the map's summary (`view` "map") or the plan's ("plan").
function exploreHtml(view) {
  if (!graph) return "";
  if (view === "plan") return unitsHtml() + scheduleHtml() + nextTermHtml() + sharedHtml() + closeHtml() + compareHtml() + acrossHtml();
  return nextTermHtml() + closeHtml() + compareHtml() + acrossHtml();
}

// After the panel is drawn: the parts that need the requirement file, and
// the buttons.
function fillExplore() {
  const panel = document.getElementById("panel-body");
  if (!panel || !panel.querySelector(".explore")) return;
  panel.querySelectorAll("details.fold").forEach(function (box) {
    box.addEventListener("toggle", function () {
      if (box.open) openFolds.add(box.id); else openFolds.delete(box.id);
    });
  });
  panel.querySelectorAll("[data-explore-course]").forEach(function (button) {
    button.addEventListener("click", function () {
      const code = button.dataset.exploreCourse;
      if (currentView === "plan") showPlanCourse(code); else selectCourse(code, false);
    });
  });
  fillAcross();
  const focus = panel.querySelector("[data-explore-focus]");
  if (focus) focus.addEventListener("click", function () { el.majorInput.focus(); });
  const form = document.getElementById("compare-form");
  if (form) {
    form.addEventListener("keydown", enterSends);      // search.js
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      const name = document.getElementById("compare-input").value;
      loadRequirementIndex().then(index => compareWith(name, index));
    });
  }
  if (!document.getElementById("explore-close")) return;
  loadRequirementIndex().then(function (index) {
    fillClose(index);
    document.querySelectorAll("[data-explore-add]").forEach(function (button) {
      button.addEventListener("click", function () {
        const entry = majors.find(m => m.file === button.dataset.exploreAdd);
        if (entry) pickProgram({ program: entry });
      });
    });
  });
}

// ===========================================================================
// 7. The same major at the other UCs (data/campuses.json, build_reqindex.py)
// ===========================================================================

let campusTable = null;           // a promise of data/campuses.json

function loadCampusTable() {
  if (window.EMBEDDED) return Promise.resolve(null);
  if (!campusTable) {
    campusTable = fetch("data/campuses.json").then(r => r.json())
      .catch(() => { campusTable = null; return null; });            // it didn't load: the next look tries again
  }
  return campusTable;
}

const NAME_STOP_WORDS = new Set(["and", "of", "the", "in", "with", "for"]);
const DEGREE_MARKS = { BS: "BS", BA: "BA", AB: "BA", BFA: "BFA", BM: "BM", BAS: "BAS", MINOR: "MINOR" };

/*
  A program's name in parts, for every campus's way of writing it:
    "Computer Science - BS - Bioinformatics"   (UCSB, UCSD, UCLA, Berkeley, Davis)
    "Psychology B.A. (Health Psychology Emphasis)", "Computer Science Minor"
    "Computer Science: Computer Game Design B.S."  (Santa Cruz)
  Returns { base: "computer science", words: [...], degree: "BS", extra: true
  when there is an emphasis or concentration }.
*/
function nameParts(name) {
  let degree = "", rest = name;
  const parts = name.split(/\s+-\s+/);
  let base = parts[0];
  let extra = parts.length > 2;
  for (const part of parts.slice(1)) {
    const mark = DEGREE_MARKS[part.replace(/\./g, "").toUpperCase()];
    if (mark && !degree) degree = mark; else extra = true;
  }
  if (parts.length === 1) {
    const found = rest.match(/\s(B\.?\s?[SAFM]\.?(?:\s?A\.?)?|A\.?\s?B\.?|Minor)(?=[\s(]|$)/i);
    if (found) {
      degree = DEGREE_MARKS[found[1].replace(/[.\s]/g, "").toUpperCase()] || "";
      base = rest.slice(0, found.index);
      extra = /\S/.test(rest.slice(found.index + found[0].length));
    }
    if (base.includes(":")) { base = base.split(":")[0]; extra = true; }
    if (base.includes("(")) { base = base.split("(")[0]; extra = true; }
  }
  const words = base.toLowerCase().replace(/&/g, " and ").replace(/[^a-z0-9]+/g, " ").trim()
                    .split(" ").filter(w => w && !NAME_STOP_WORDS.has(w));
  return { base: words.join(" "), words: words, degree: degree, extra: extra };
}

/*
  The best program at each campus for `query`: every query word must start
  a word of the program's name. Ranked: the same name, then the same kind
  and degree, then the plain program before one with an emphasis.
  `want` = { kind, degree } of the program being compared, when there is one.
*/
function matchAcross(table, queryWords, want) {
  const rows = {};
  if (!queryWords.length) return rows;
  const queryBase = queryWords.join(" ");
  for (const campus of Object.keys(table)) {
    let best = null, others = [];
    for (const row of table[campus]) {
      if (want && row.kind !== want.kind) continue;
      const parts = nameParts(row.name);
      if (!queryWords.every(q => parts.words.some(w => sameWord(q, w)))) continue;
      let score = 0;
      if (parts.base === queryBase) score += 8;
      score -= Math.abs(parts.words.length - queryWords.length);
      if (want && row.kind === want.kind) score += 4;
      if (!want && row.kind === "major") score += 4;
      if (want && want.degree && parts.degree === want.degree) score += 2;
      if (!parts.extra) score += 1;
      if (/^Pre-/.test(row.name)) score -= 3;
      if (!best || score > best.score) {
        if (best) others.push(best.row.name);
        best = { row: row, score: score };
      } else {
        others.push(row.name);
      }
    }
    if (best) rows[campus] = { row: best.row, others: others };
  }
  return rows;
}

// "psych" and "psychology" match; so do "psychology" and "psychological"
// (a shared start of 6 letters or more that covers most of the shorter word).
function sameWord(query, word) {
  if (word.startsWith(query)) return true;
  let n = 0;
  while (n < query.length && n < word.length && query[n] === word[n]) n++;
  return n >= 6 && n >= 0.75 * Math.min(query.length, word.length);
}

function searchWords(text) {
  return text.toLowerCase().replace(/&/g, " and ").replace(/[^a-z0-9]+/g, " ").trim()
             .split(" ").filter(w => w && !NAME_STOP_WORDS.has(w));
}

// The table: one row per campus, in CAMPUSES order. `here` marks this campus.
// `narrow`: in the side panel, without the lower/upper column (the front
// page has the room for it).
function acrossTableHtml(matches, here, narrow) {
  const found = CAMPUSES.filter(c => matches[c.id]);
  if (!found.length) return '<p class="note">No program by that name at any UC on this site.</p>';
  let html = '<table class="across"><thead><tr><th scope="col">Campus</th><th scope="col">Program</th>' +
             '<th scope="col">Courses</th>' + (narrow ? "" : '<th scope="col">Lower / upper</th>') +
             '<th scope="col">Units</th></tr></thead><tbody>';
  for (const campus of CAMPUSES) {
    const match = matches[campus.id];
    if (!match) {
      html += '<tr class="none"><th scope="row">' + escapeHtml(campus.short) + '</th><td colspan="' + (narrow ? 3 : 4) + '">No match</td></tr>';
      continue;
    }
    const row = match.row;
    const details = CAMPUS_DETAILS[campus.id] || {};
    const unitWord = details.unitWord || "units";
    const semester = campus.terms === "Semesters";
    const href = "#" + campus.id + "/" + row.file.replace(/\.json$/, "");
    html += '<tr' + (campus.id === here ? ' class="here"' : "") + '><th scope="row">' + escapeHtml(campus.short) + "</th>" +
            '<td><a href="' + escapeHtml(href) + '">' + escapeHtml(row.name) + "</a>" +
            (match.others.length ? '<span class="others" title="' + escapeHtml(match.others.sort().join("\n")) +
              '"> (+' + match.others.length + " related)</span>" : "") + "</td>" +
            "<td>" + row.courses + "</td>" + (narrow ? "" : "<td>" + row.lower + " / " + row.upper + "</td>") +
            "<td>" + row.units + " " + escapeHtml(semester ? "semester " + unitWord : unitWord) + "</td></tr>";
  }
  html += "</tbody></table>";
  html += '<p class="note">The fewest courses that finish each program\'s listed requirements, ' +
          "not counting general education or rules written only in words. A semester unit is about " +
          "1.5 quarter units. Always check the campus catalog.</p>";
  return html;
}

// In a program's summary: a folded section that fills when opened.
function acrossHtml() {
  if (window.EMBEDDED || !currentPrograms.length) return "";
  return foldStart("explore-across", "At other UCs") +
         '<div class="across-body"><p class="note">Loading…</p></div></details>';
}

function fillAcross() {
  const box = document.getElementById("explore-across");
  if (!box) return;
  // Filled when opened, or at once when the reader left it open.
  const fill = function () {
    if (!box.open || box.dataset.filled) return;
    box.dataset.filled = "yes";
    loadCampusTable().then(function (table) {
      const body = box.querySelector(".across-body");
      if (!table) {
        body.innerHTML = '<p class="note">The comparison didn\'t load. Close this and open it again to retry.</p>';
        delete box.dataset.filled;
        return;
      }
      body.innerHTML = currentPrograms.map(function (program) {
        const parts = nameParts(program.name);
        const matches = matchAcross(table, parts.words, { kind: program.kind, degree: parts.degree });
        return (currentPrograms.length > 1 ? "<h4>" + escapeHtml(displayName(program.name)) + "</h4>" : "") +
               acrossTableHtml(matches, CAMPUS, true);
      }).join("");
    });
  };
  box.addEventListener("toggle", fill);
  fill();
}

// On the campus screen: search one major at every UC.
(function () {
  const form = document.getElementById("across-form");
  if (!form) return;
  if (window.EMBEDDED) { form.closest("section").hidden = true; return; }
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    const words = searchWords(document.getElementById("across-input").value);
    const out = document.getElementById("across-results");
    if (!words.length) { out.innerHTML = ""; return; }
    out.innerHTML = '<p class="note">Loading…</p>';
    loadCampusTable().then(function (table) {
      out.innerHTML = table ? acrossTableHtml(matchAcross(table, words, null), null)
                            : '<p class="note">The comparison didn\'t load.</p>';
    });
  });
})();
