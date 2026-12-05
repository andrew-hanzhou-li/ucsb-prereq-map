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
// earns the units once). A course both done and in the plan counts once.
function earnedCodes() {
  const codes = new Set(taken);
  for (const code of credit.transfer) codes.add(code);
  for (const examName of Object.keys(credit.ap)) {
    const row = apRow(examName, credit.ap[examName]);
    if (row && row.equivalents.length) codes.add(row.equivalents[0]);
  }
  for (const code of Object.keys(plan.placed)) codes.delete(code);
  return Array.from(codes);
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
  for (const code of Object.keys(plan.placed)) {
    const units = unitsOf(code);
    planned += units;
    if (isUpperDivision(code)) upper += units;
  }
  planned += (plan.electives || []).reduce((sum, e) => sum + slotUnits(e), 0);
  for (const code of earnedCodes()) {
    const units = nodesById[code] || (plan.info || {})[code] ? unitsOf(code) : ELECTIVE_UNITS;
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
  html += "<p>" + (t.earned ? t.earned + " done + " : "") + t.planned + " planned = <strong>" + total + "</strong> of the " +
          degree.units + " " + word + " a bachelor's degree needs. " +
          (total < degree.units ? "The other " + (degree.units - total) + " are general education and free electives, which this plan doesn't hold." : "") +
          "</p>";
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
  prerequisite done, and usually offered then. Required courses come first,
  then the ones with the longest chain of courses after them (the ones that
  hold the most back). Electives count only when their prerequisites are
  real courses the student has done (canTakeNext), or the list would be
  every elective with no prerequisites.
*/
function nextTermCourses(term) {
  const season = QUARTERS.find(q => q.key === term.key).name;
  const rank = { required: 0, choice: 1, prerequisite: 2, elective: 3 };
  const skip = optionsNotNeeded();
  // Courses planned for this term or earlier are under way, not next.
  const names = planSlots().map(x => slotName(x.id));
  const nextAt = names.indexOf(term.name);
  const before = code => plan.placed[code] && nextAt >= 0 && names.indexOf(slotName(plan.placed[code])) < nextAt;
  return graph.nodes.filter(function (n) {
    if (isDone(n.id) || n.status !== "active" || !isMet(n.requires) || skip.has(n.id) || before(n.id)) return false;
    if (n.role === "elective" && !canTakeNext(n)) return false;
    if (term.key === "U") return plan.summer;
    return offeredList(n.id).includes(season);
  }).sort(function (a, b) {
    return (rank[a.role] - rank[b.role]) ||
           ((typeof chainAfter === "function" ? chainAfter(b.id) - chainAfter(a.id) : 0)) ||
           a.id.localeCompare(b.id);
  });
}

/*
  Options a student no longer needs: in a "one of" (or "N of") whose count
  is already met by done or planned options, the other options. MATH 3A
  isn't worth suggesting once MATH 2A-2B fill the same place.
*/
function optionsNotNeeded() {
  const skip = new Set();
  const have = code => isDone(code) || Boolean(plan.placed[code]);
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

function nextTermHtml() {
  if (!graph || !graph.nodes.length) return "";
  const term = nextTerm();
  const list = nextTermCourses(term);
  let html = '<section class="explore" id="explore-next"><h3>You can take in ' + escapeHtml(term.name) + "</h3>";
  if (!list.length) return html + "<p>Nothing in this " + escapeHtml(thisProgram()) + " is open to you then.</p></section>";
  html += "<ul class=\"course-list\">" + list.slice(0, NEXT_SHOWN).map(function (n) {
    const where = plan.placed[n.id] ? ' <span class="note">in your plan, ' + escapeHtml(slotName(plan.placed[n.id])) + "</span>" : "";
    return '<li><button type="button" class="link-button" data-explore-course="' + escapeHtml(n.id) + '">' +
           escapeHtml(n.id) + "</button> " + escapeHtml(n.title || "") + where + "</li>";
  }).join("") + "</ul>";
  if (list.length > NEXT_SHOWN) html += '<p class="note">and ' + (list.length - NEXT_SHOWN) + " more.</p>";
  html += '<p class="note">From what you\'ve marked taken or have credit for, and when each course is usually offered. Check the Schedule of Classes.</p>';
  return html + "</section>";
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
  return slotName((plan.firstYear + Math.floor(i / keys.length)) + "-" + keys[i % keys.length]);
}

// The first term from `i` on when the course is usually offered.
function offeredFrom(code, i) {
  const keys = yearKeys();
  for (let j = i; j < i + 3 * keys.length; j++) if (offeredIn(code, keys[j % keys.length])) return j;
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
    if (pos[node.code] === undefined) return null;
    return node.concurrent ? pos[node.code] : pos[node.code] + 1;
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
    return '<section class="explore" id="explore-add"><h3>' + title + "</h3>" +
           "<p>Plan two programs together: the plan shows the courses they share and fills both.</p>" +
           '<button type="button" class="link-button" data-explore-focus>Choose another program</button></section>';
  }
  const shared = graph.nodes.filter(n => n.programs && n.programs.length > 1 &&
                                         (plan.placed[n.id] || isDone(n.id))).map(n => n.id).sort();
  let html = '<section class="explore" id="explore-shared"><h3>Shared by your programs</h3>';
  if (!shared.length) return html + "<p>No course in your plan counts toward more than one of them.</p></section>";
  html += "<p>" + shared.length + (shared.length === 1 ? " course counts" : " courses count") +
          " toward more than one program: " + shared.map(escapeHtml).join(", ") + ".</p>";
  html += '<p class="note">The plan counts them in each program. Campuses and departments limit how many courses a major ' +
          "and a minor (or two majors) may share; check the catalog or ask your advisor.</p>";
  return html + "</section>";
}

// ===========================================================================
// 5-6. Other programs: what's close, and what a switch keeps
// ===========================================================================

let requirementIndex = null;      // { campus, promise } for data/<campus>/requirements.json

function loadRequirementIndex() {
  if (window.EMBEDDED) return Promise.resolve(null);
  if (!requirementIndex || requirementIndex.campus !== CAMPUS) {
    requirementIndex = { campus: CAMPUS, promise: fetch(dataUrl("requirements.json")).then(r => r.json()).catch(() => null) };
  }
  return requirementIndex.promise;
}

/*
  The courses still needed for a requirement (the short form from
  build_reqindex.py), choosing the options with the fewest courses left.
  Each course counts toward one list only (`used`); a course required
  outright in two places is taken once. The same rule as fewest() there.
*/
const MAX_UNITS = 12;
function indexUnits(index, code) {
  const units = (index.courses[code] || [4])[0];
  return units > 0 && units <= MAX_UNITS ? units : 4;
}

function remaining(node, have, used, index) {
  if (typeof node === "string") {
    if (used.has(node)) return [];
    used.add(node);
    return have.has(node) ? [] : [node];
  }
  if (node.a) return node.a.flatMap(item => remaining(item, have, used, index));
  const items = node.i.filter(i => !(typeof i === "string" && used.has(i)));
  const order = items.map((item, n) => [remaining(item, have, new Set(used), index).length, n]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const missing = [];
  let groups = 0, units = 0;
  for (const [, n] of order) {
    if (node.c && groups >= node.c) break;
    if (node.u && units >= node.u) break;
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
  const have = new Set(Object.keys(plan.placed));
  for (const code of Object.keys(index.courses)) if (isDone(code)) have.add(code);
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
  return '<section class="explore" id="explore-close" hidden></section>';
}

function fillClose(index) {
  const box = document.getElementById("explore-close");
  if (!box || !index) return;
  const rows = closePrograms(index);
  if (!rows.length) return;
  const entry = program => majors.find(m => m.file === program.file);
  box.innerHTML = "<h3>You're close to</h3><ul class=\"program-list\">" + rows.map(function (r) {
    const name = displayName(r.program.name);
    const left = r.left.length + " more: " + r.left.map(escapeHtml).join(", ");
    const more = r.program.text ? '; plus rules written in words' : "";
    return "<li><strong>" + escapeHtml(name) + "</strong> " + left + more +
           ' <button type="button" class="link-button" data-explore-add="' + escapeHtml(r.program.file) + '"' +
           (entry(r.program) ? "" : " hidden") + ">add to " + (currentView === "plan" ? "plan" : "map") + "</button></li>";
  }).join("") + "</ul>";
  box.innerHTML += '<p class="note">Counting the courses you\'ve taken, have credit for and planned. A course often may count ' +
                   "toward only one program, so check the overlap rules.</p>";
  box.hidden = false;
}

function compareHtml() {
  if (window.EMBEDDED || !majors.length) return "";
  const options = majors.filter(m => m.kind === "major" || m.kind === "minor")
    .map(m => '<option value="' + escapeHtml(displayName(m.name)) + '">').join("");
  return '<section class="explore" id="explore-compare"><h3>Thinking of switching?</h3>' +
         '<form class="compare-form" id="compare-form"><label for="compare-input">Compare with</label> ' +
         '<input id="compare-input" list="compare-options" autocomplete="off" placeholder="another ' +
         escapeHtml(campusDetails().program) + '…"><datalist id="compare-options">' + options + "</datalist> " +
         '<button type="submit" class="text-button">compare</button></form><div id="compare-result"></div></section>';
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
  if (view === "plan") return unitsHtml() + scheduleHtml() + nextTermHtml() + sharedHtml() + closeHtml() + compareHtml();
  return nextTermHtml() + closeHtml() + compareHtml();
}

// After the panel is drawn: the parts that need the requirement file, and
// the buttons.
function fillExplore() {
  const panel = document.getElementById("panel-body");
  if (!panel || !panel.querySelector(".explore")) return;
  panel.querySelectorAll("[data-explore-course]").forEach(function (button) {
    button.addEventListener("click", function () {
      const code = button.dataset.exploreCourse;
      if (currentView === "plan") showPlanCourse(code); else selectCourse(code, false);
    });
  });
  const focus = panel.querySelector("[data-explore-focus]");
  if (focus) focus.addEventListener("click", function () { el.majorInput.focus(); });
  const form = document.getElementById("compare-form");
  if (form) {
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
