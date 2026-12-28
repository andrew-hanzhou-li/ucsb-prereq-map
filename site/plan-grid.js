/*
  plan-grid.js: the grid, the panel beside the plan, opening, redrawing and settings.

  Part of the Plan view (planner.js), cut into files by section (the section numbers are
  the Plan view (planner.js)'s). All the site's scripts share one set of names, so a function
  here can call one in any other file; only code that runs while the
  page loads must use names from this file or from files loaded before it
  (index.html lists them in order).
*/

// ===========================================================================
// 5. The grid
// ===========================================================================

/*
  A "?" marks a course whose terms the catalog doesn't list (assumed Fall,
  Winter and Spring). Where that's most of the plan (UCSB lists terms for
  few courses), one line above the grid says so instead of a "?" on nearly
  every course.
*/
let markAssumedEach = true;

function isAssumed(code) {
  return !courseInfo(code).offered.length && !plan.grades[code];
}

function drawGrid() {
  const quarters = QUARTERS.filter(q => q.key !== "U" || plan.summer);
  const now = currentQuarterName(new Date());
  const placed = Object.keys(plan.placed).filter(code => !isSubstitute(code));
  const assumed = placed.filter(isAssumed).length;
  markAssumedEach = assumed <= placed.length / 2;
  let html = !markAssumedEach
    ? '<p class="plan-assumed note">Most of these courses don\'t list when they\'re offered, so the plan assumes ' +
      REGULAR_TERMS.join(" and ").replace(/ and (?=.* and )/g, ", ") + ". Check the Schedule of Classes.</p>"
    : "";
  html += '<table class="plan-table"><thead><tr><th><span class="visually-hidden">Year</span></th>' +
             quarters.map(q => "<th>" + q.name + "</th>").join("") + "</tr></thead><tbody>";
  for (let year = planStartYear(); year < plan.firstYear + plan.years; year++) {
    const college = atCollege(year + "-F");
    html += '<tr' + (college ? ' class="college-year"' : "") + '><th class="plan-year">' + escapeHtml(yearName(year)) +
            (college ? '<span class="college-name">at ' + escapeHtml(plan.college) + "</span>" : "") + "</th>";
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
  keepFocus(planEl.grid, function () { planEl.grid.innerHTML = html; });     // map-panel.js
}

function chipHtml(code) {
  const problems = missingPrereqs(code);
  const failed = failedCourse(code);
  const classes = ["chip"];
  const twice = plannedTwice(code);
  if (problems.length || failed || twice) classes.push("warn");
  if (code === planSelected) classes.push("selected");
  // A place held for the course that replaces a retired one (planSubstitutes).
  const substitute = isSubstitute(code);
  if (substitute) classes.push("substitute");
  // A faint "?" when nobody says which quarters it's offered (assumed F/W/S).
  const assumed = isAssumed(code);
  if (assumed) classes.push("assumed");
  const hover = substitute ? "Not in the current catalog: this place is for the course your department names instead"
              : failed ? "Failed: it doesn't count, so plan it again"
              : twice ? "The same course as " + twice + ", so it counts once"
              : problems.length ? "Needs first: " + problems.join("; ")
              : assumed ? "When it's offered isn't listed; assumed " + REGULAR_TERMS.join(" and ").replace(/ and (?=.* and )/g, ", ")
              : plan.grades[code] ? "" : "Usually offered: " + courseInfo(code).offered.join(", ");
  // A course planned too early says what it needs, in the cell itself.
  const needs = problems.length && !substitute
    ? '<span class="chip-needs">needs ' + escapeHtml(problems[0].replace(/ \((planned for|not in your plan)[^)]*\)$/, "")) +
      (problems.length > 1 ? " and " + (problems.length - 1) + " more" : "") + "</span>"
    : failed ? '<span class="chip-needs">failed, take it again</span>'
    : twice ? '<span class="chip-needs">same as ' + escapeHtml(twice) + "</span>" : "";
  return '<button type="button" class="' + classes.join(" ") + '" draggable="true" data-plan-show="' + escapeHtml(code) +
         '" data-plan-drag="' + escapeHtml(code) + '"' + (hover ? ' title="' + escapeHtml(hover) + '"' : "") + ">" +
         '<span class="chip-code">' + (problems.length && !substitute ? "! " : "") + escapeHtml(code) +
         (assumed && !substitute && markAssumedEach ? '<span class="chip-assumed">?</span>' : "") +
         (substitute ? ' <span class="chip-sub">place held</span>' : "") + "</span>" +
         '<span class="chip-units">' + (plan.grades[code] ? '<span class="chip-grade">' + escapeHtml(plan.grades[code]) + "</span> " : "") +
         unitsOf(code) + "</span>" + needs + "</button>";
}

// "Move to": every term in the plan, the current one chosen.
function moveToHtml(current) {
  return '<label class="move-to">Move to <select data-plan-move-to>' + planSlots().map(s =>
    '<option value="' + s.id + '"' + (s.id === current ? " selected" : "") + ">" + escapeHtml(slotName(s.id)) + "</option>").join("") +
    "</select></label>";
}

function electiveChipHtml(slot) {
  return '<button type="button" class="chip elective-slot' + (slot.key.startsWith("ge.") ? " ge-slot" : "") + (slot.id === planSelected ? " selected" : "") +
         '" draggable="true" data-plan-show="' + escapeHtml(slot.id) + '" data-plan-drag="' + escapeHtml(slot.id) +
         '" title="' + escapeHtml(slotTitle(slot)) + '">' +
         '<span class="chip-code">' + escapeHtml(slotShortTitle(slot)) + "</span>" +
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
  html += otherCodesNote(code) + oneCreditNote(code);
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
    if (stillToTake(code) || plannedAgain(code, allocateCourses())) {
      html += "<p>That exam already counts as another course, so this one counts too only if you take it.</p>";
    }
  }
  if (failedCourse(code)) html += failedNote(code);      // grades.js
  if (plan.placed[code]) {
    html += "<p>Planned for <strong>" + escapeHtml(slotName(plan.placed[code])) + "</strong>.</p>";
    if (plannedTwice(code)) {
      html += '<div class="flag"><p>This is the same course as ' + escapeHtml(plannedTwice(code)) +
              ", which is in your plan too. It counts once, so remove one of them.</p></div>";
    }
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
    html += '<p class="plan-actions"><button type="button" class="text-button" data-plan-move="-1">earlier</button> ' +
            '<button type="button" class="text-button" data-plan-move="1">later</button> ' + moveToHtml(plan.placed[code]) +
            ' <button type="button" class="text-button" data-plan-remove>remove from plan</button>' +
            (cannotTakeNow(code) ? ' <button type="button" class="text-button" data-plan-taken="' + escapeHtml(code) +
                                   '">I took this course</button>' : "") + "</p>";
  } else if (plannedAs(code)) {
    const as = plannedAs(code);
    html += "<p>Planned as <strong>" + escapeHtml(as) + "</strong> for <strong>" + escapeHtml(slotName(plan.placed[as])) + "</strong>.</p>";
  } else if (isRetired(code)) {
    html += '<p class="plan-actions"><button type="button" class="text-button" data-plan-taken="' + escapeHtml(code) + '">' +
            (taken.has(code) ? "I didn't take it after all" : "I took this course before it was retired") + "</button></p>";
  } else if (!settled(code)) {
    html += '<p class="plan-actions"><button type="button" class="text-button" data-plan-add="' + escapeHtml(code) + '">add to plan</button></p>';
  }
  html += "<p>" + catalogLinkFor(code, info.url, (nodesById[code] || {}).last_catalog) + "</p>";
  if (typeof gradeHtml === "function") html += gradeHtml(code);
  if (typeof pastGradesHtml === "function") html += pastGradesHtml(code);
  setPanel(html, code + "  " + (info.title || ""));
  openSheet();
  drawGrid();
}

// An elective slot: pick the actual course from its list.
function showElectiveSlot(id) {
  planSelected = id;
  const slot = plan.electives.find(e => e.id === id);
  const key = slotKey(slot);
  const node = !key || key.startsWith("ge.") ? null : nodeForKey(key);
  let html = '<div class="panel-nav"><button type="button" class="nav-button" data-plan-close>close</button></div>';
  html += "<h2>" + escapeHtml(slotTitle(slot)) + "</h2>";
  html += '<p class="facts">' + escapeHtml(slotName(slot.slot)) + ", " + slotUnits(slot) +
          (slot.repeat ? " units</p>" : " units assumed</p>");
  if (typeof isGeSlot === "function" && isGeSlot(slot)) {
    html += geSlotHtml(slot);
  } else if (!key) {
    html += "<p>This slot is for a list of " + escapeHtml(slotProgramName(slot)) + ". That program isn't on screen, so the slot " +
            "counts for nothing here. Add the program again, or remove the slot.</p>";
  } else if (slot.repeat) {
    html += "<p>Another " + TERM_WORD + " of " + escapeHtml(slot.repeat) + ": " + escapeHtml(electiveLabel(key)) +
            " asks for it more than once.</p>";
  } else if (node && node.items) {
    const options = node.items.filter(i => i.type === "course" && i.code && !settled(i.code) &&
                                           (nodesById[i.code] || {}).status !== "inactive");
    html += "<p>Choose the course for this slot:</p><ul class=\"pick-list\">" + options.map(i =>
      '<li><button type="button" class="text-button" data-plan-fill="' + escapeHtml(i.code) + '">' + escapeHtml(i.code) +
      "</button> " + escapeHtml((nodesById[i.code] || {}).title || "") + "</li>").join("") + "</ul>";
  }
  html += '<p class="plan-actions"><button type="button" class="text-button" data-plan-move="-1">earlier</button> ' +
          '<button type="button" class="text-button" data-plan-move="1">later</button> ' + moveToHtml(slot.slot) +
          ' <button type="button" class="text-button" data-plan-remove>remove this slot</button></p>';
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
  const geSlots = (plan.electives || []).filter(e => e.key.startsWith("ge.")).length;
  if (!Object.keys(plan.placed).length && !(plan.electives || []).length) {
    // An empty plan says what to do, not "0 courses, 0 units".
    html += "<p>Nothing planned yet. " + (onlyDepartmentMaps() ? "Add" : "Press <strong>Auto-fill the rest</strong>, or add") +
            " courses from the requirements list.</p>";
  } else {
    html += "<p>" + Object.keys(plan.placed).length + " courses, " + ((plan.electives || []).length - geSlots) +
            " elective slots" + (geSlots ? " and " + geSlots + " general education slots" : "") + " planned" + (typeof unitsHtml === "function" && campusDetails().degree ? "." : ", " + total + " units.") + "</p>";
  }
  const failed = Object.keys(plan.placed).filter(failedCourse);
  if (failed.length) {
    html += '<div class="flag"><p>Failed, so not counted: plan ' + (failed.length === 1 ? "it" : "them") + " again.</p><ul>" +
            failed.map(c => '<li><button type="button" class="text-button" data-plan-show="' + escapeHtml(c) + '">' + escapeHtml(c) +
                            "</button> " + escapeHtml(plan.grades[c]) + " in " + escapeHtml(slotName(plan.placed[c])) + "</li>").join("") + "</ul></div>";
  }
  if (flagged.length) {
    html += '<div class="flag"><p>' + flagged.length + (flagged.length === 1 ? " course is" : " courses are") +
            " planned before " + (flagged.length === 1 ? "its" : "their") + " prerequisites (marked !):</p><ul>" +
            flagged.map(c => '<li><button type="button" class="text-button" data-plan-show="' + escapeHtml(c) + '">' + escapeHtml(c) +
                             "</button> needs " + escapeHtml(missingPrereqs(c).join("; ")) + "</li>").join("") + "</ul></div>";
  }
  if (typeof exploreHtml === "function") html += exploreHtml("plan");
  if (typeof gpaSummaryHtml === "function") html += gpaSummaryHtml() + goalHtml();
  html += '<details class="how"><summary>How the plan works</summary>';
  html += "<p>Press “add” beside a course in the requirements list. It goes in the first " + TERM_WORD + " after its prerequisites, " +
          "when it's usually offered, under " + plan.cap + " units. To move a course, select it and choose another " + TERM_WORD +
          ", or drag it on a computer.</p>";
  html += '<p class="note">The gray text under a requirement comes from the catalog, sometimes with a remark on how the plan reads it. The plan doesn\'t check those rules, so read them yourself. Once every course is planned, they\'re together under “Check these yourself”.</p>';
  html += '<p class="note">When a course is offered is known for only some courses (from the catalog' +
          (CAMPUS === "ucsb" ? ", plus hand corrections" : "") + "). " +
          "The rest are assumed " + REGULAR_TERMS.join(" and ").replace(/ and (?=.* and )/g, ", ") +
          (markAssumedEach ? " and marked with a faint ? in the plan" : "") + ". Check the Schedule of Classes before you enroll.</p>";
  html += '<p class="note narrow-only">Unofficial student project. Requirements change; confirm your plan with a department advisor.</p></details>';
  setPanel(html, "Your plan");
  if (typeof fillExplore === "function") fillExplore();
  drawGrid();
}

// ===========================================================================
// 7. Opening, redrawing, settings
// ===========================================================================

// Called by app.js when the Plan view opens. `shared` is a plan from a link
// (a compressed one, starting "z", is read in the background: plan-share.js).
async function openPlan(shared) {
  let unread = false;
  if (shared) {
    const incoming = shared.startsWith("z") ? await unpackSharedPlan(shared) : unpackPlan(shared);
    if (currentView !== "plan") return;     // another view was opened meanwhile
    if (incoming) {
      const hasOwn = Object.keys(plan.placed).length > 0 || (plan.electives || []).length > 0;
      if (!hasOwn || window.confirm("Replace your saved plan with the one in this link?")) {
        // (The reader's own grades stay, with the units they were earned for.)
        const units = Object.assign({}, incoming.units);
        for (const code of Object.keys(plan.grades)) {
          if (code in plan.units) units[code] = plan.units[code]; else delete units[code];
        }
        plan = Object.assign(emptyPlan(), incoming, { grades: plan.grades, units: units });
        savePlan();
      }
    } else unread = true;
    history.replaceState(null, "", planHashFor(currentPrograms));
  }
  planEl.autofill.hidden = onlyDepartmentMaps();
  // The requirements start open (where they fold away) only while the plan
  // is empty: then they're where courses come from.
  reqsOpen = !Object.keys(plan.placed).length && !(plan.electives || []).length;
  reqsChosen = false;
  closeSheet();      // (a course's sheet from the map doesn't cover the plan)
  refreshPlan();
  showPlanSummary();
  if (unread) {
    say("This link couldn't be read; part of it may be missing. Ask for it again." +
        (Object.keys(plan.placed).length ? " The plan here is your own." : ""));
  }
}

function refreshPlan() {
  if (!graph || currentView !== "plan") return;
  // "First quarter at UCSB": the last eight Falls and the next one (three,
  // for someone who may be starting community college now).
  const thisFall = defaultStartYear();
  const lastFall = thisFall + (plan.college ? 3 : 1);
  const years = [];
  for (let y = Math.min(plan.startYear, thisFall - 8); y <= Math.max(plan.startYear, lastFall); y++) years.push(y);
  planEl.start.innerHTML = years.map(y => '<option value="' + y + '">' + y + "</option>").join("");
  planEl.start.value = plan.startYear;
  planEl.transfer.checked = plan.firstYear === 3;
  planEl.summer.checked = plan.summer;
  planEl.cap.value = plan.cap;
  drawRequirements();
  drawGrid();
  syncReqs();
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
  if (typeof drawTransfer === "function") drawTransfer();     // transfer.js, loaded later
}

/*
  After credit, grades or a transcript change what's done: take out the
  courses auto-fill placed that are now done, or no longer needed (CMPSC 8
  once CMPSC 16 is passed). Courses the student chose, moved or graded
  stay, and so does one a requirement is short without: its exam counts as
  another course (stillToTake). Returns how many were removed.
*/
function pruneCovered() {
  if (!graph) return 0;
  doneChanged();
  const needed = chooseShown({ electives: false, everyOutside: false, inactive: false, skipDone: true });
  const met = () => graph.major.sections.reduce((sum, s, i) => sum + progress(s.requirement, "s" + i).have, 0);
  let removed = 0;
  for (const code of Object.keys(plan.placed)) {
    if (!(plan.auto || {})[code] || plan.grades[code]) continue;
    const node = nodesById[code];
    const unneeded = node && !node.in_major && !needed.has(code);
    if (isDone(code) || unneeded) {
      const all = plan.placed;
      const before = met();
      plan.placed = Object.assign({}, all);
      delete plan.placed[code];
      if (met() < before) {
        plan.placed = all;
        continue;
      }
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
  During that run it may move the chosen courses too, because their
  prerequisites are planned again after them. They stay the student's own.
*/
function rebuildAfterTranscript(fromTranscript) {
  const chosen = [];
  let hadAuto = false;
  for (const code of Object.keys(plan.placed)) {
    if (fromTranscript.has(code) || plan.grades[code]) continue;
    if ((plan.auto || {})[code]) hadAuto = true;
    // (Not one the transcript has under another of its codes.)
    else if (!codesOf(code).some(c => fromTranscript.has(c) && !failedCourse(c))) chosen.push(code);
    delete plan.placed[code];
  }
  plan.auto = {};
  const slots = plan.electives || [];
  plan.electives = [];
  for (const code of prerequisiteOrder(chosen.filter(c => nodesById[c]))) placeCourse(code);
  for (const code of chosen.filter(c => !nodesById[c])) placeCourse(code);
  if (hadAuto) {
    // (With the lab that placeCourse put beside a chosen lecture.)
    placingAgain = new Set(Object.keys(plan.placed).filter(code => !fromTranscript.has(code) && !plan.grades[code]));
    try { autoFill(true); } finally { placingAgain = new Set(); }
  } else {
    for (const e of slots) {
      if (isGeSlot(e)) addGeSlot(e.key);
      else addElectiveSlot(e.key, e.repeat, e.program ? { program: e.program, at: e.at } : {});
    }
  }
}

// The line under the plan's buttons. Screen readers hear it through the
// announce box (map-panel.js), so the same message twice is read twice.
/*
  "Requirements": under 1440px wide the list folds away and this button
  shows or hides it beside the grid (style.css). On phones the list is under
  the grid, and the button scrolls down to it.
*/
const reqsButton = document.getElementById("plan-reqs-button");
let reqsOpen = false;
let reqsChosen = false;     // the student opened or closed them (not the default)

function syncReqs() {
  planEl.area.classList.toggle("show-reqs", reqsOpen);
  if (isPhone()) {
    reqsButton.removeAttribute("aria-expanded");
    reqsButton.textContent = "Requirements";
  } else {
    reqsButton.setAttribute("aria-expanded", reqsOpen ? "true" : "false");
    reqsButton.textContent = reqsOpen ? "Hide requirements" : "Requirements";
  }
}

// Scroll to something in the requirements. On a phone the whole plan scrolls,
// elsewhere the list by itself. (scrollIntoView() would move the page too.)
function scrollReqsTo(target) {
  const box = isPhone() ? planEl.area : planEl.reqs;
  const top = box.scrollTop + target.getBoundingClientRect().top - box.getBoundingClientRect().top - 8;
  box.scrollTo({ top: top, behavior: scrollBehavior() });
}

reqsButton.addEventListener("click", function () {
  if (isPhone()) {
    // (Focus first: moving focus stops a smooth scroll that's under way.)
    planEl.reqs.focus({ preventScroll: true });
    scrollReqsTo(planEl.reqs);
    return;
  }
  reqsOpen = !reqsOpen;
  reqsChosen = true;
  syncReqs();
});

// After Auto-fill the grid is what matters: requirements that were open
// only by default fold away.
function foldReqsAfterFill() {
  if (reqsChosen || !reqsOpen) return;
  reqsOpen = false;
  syncReqs();
}
window.addEventListener("resize", function () { if (currentView === "plan") syncReqs(); });

function say(text) {
  planEl.message.textContent = text;
  announce(text);
}

planEl.start.addEventListener("change", function () {
  const year = parseInt(planEl.start.value, 10);
  if (year >= 2000 && year <= 2100) plan.startYear = year;
  planChanged();
});

// A transfer student starts in year 3, with two years to plan.
planEl.transfer.addEventListener("change", function () {
  // A plan with community college years (transfer.js) becomes four UC years:
  // the courses stay where they are (and in the same years), now at the UC.
  if (!planEl.transfer.checked && plan.college) {
    makeFourYears(plan);     // student.js
    planChanged();
    return;
  }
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
  const inSummer = slot => slot.endsWith("-U");
  const graded = Object.keys(plan.placed).filter(c => plan.grades[c] && inSummer(plan.placed[c]));
  if (!planEl.summer.checked && graded.length) {
    // (A course with a grade stays in the term it was taken.)
    planEl.summer.checked = true;
    say("Summer stays on: " + graded.map(c => c + " has a grade in " + slotName(plan.placed[c])).join(", ") + ".");
    return;
  }
  plan.summer = planEl.summer.checked;
  if (!plan.summer) {
    // Courses and elective slots in summer quarters move to the next Fall,
    // in a year added to the plan if it's the last summer.
    const nextFall = function (slot) {
      const year = Number(slot.split("-")[0]) + 1;
      plan.years = Math.max(plan.years, year - plan.firstYear + 1);
      return year + "-F";
    };
    for (const code of Object.keys(plan.placed)) {
      if (inSummer(plan.placed[code])) plan.placed[code] = nextFall(plan.placed[code]);
    }
    for (const e of plan.electives || []) {
      if (inSummer(e.slot)) e.slot = nextFall(e.slot);
    }
  }
  planChanged();
});

planEl.cap.addEventListener("change", function () {
  const cap = parseInt(planEl.cap.value, 10);
  if (cap >= 4 && cap <= 30) plan.cap = cap;
  planChanged();
});

