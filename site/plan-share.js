/*
  plan-share.js: sharing, downloading, clearing, clicks and dragging.

  Part of the Plan view (planner.js), cut into files by section (the section numbers are
  the Plan view (planner.js)'s). All the site's scripts share one set of names, so a function
  here can call one in any other file; only code that runs while the
  page loads must use names from this file or from files loaded before it
  (index.html lists them in order).
*/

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
    k: plan.college || undefined,
    g: plan.ge && (plan.ge.system || plan.ge.off) ? [plan.ge.system || "", plan.ge.off ? 1 : 0] : undefined,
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
      // (The community college, transfer.js: only with a transfer plan.)
      college: data.f === 3 && typeof data.k === "string" ? data.k.slice(0, 80) : undefined,
      years: Math.min(MAX_YEARS, Math.max(1, Number(data.y) || 4)),
      startYear: Number.isInteger(start) && Math.abs(start - defaultStartYear()) <= 50 ? start : defaultStartYear(),
      summer: Boolean(data.u),
      cap: Number(data.c) || defaultTermCap(),
      // (General education, ge.js: the rules chosen, and whether Auto-fill adds slots.)
      ge: Array.isArray(data.g) && typeof data.g[0] === "string" ? { system: data.g[0].slice(0, 40), off: Boolean(data.g[1]) } : undefined,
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

// The plan's file name: the campus and the programs ("ucsb-economics-ba-plan.csv").
function planFileName() {
  return CAMPUS + "-" + currentPrograms.map(p => stem(p.file)).join("-and-") + "-plan.csv";
}

// The plan as a spreadsheet file (CSV opens in Excel, Numbers or Google Sheets).
// ("Semester" at Berkeley and Merced.)
function downloadPlan() {
  const term = TERM_WORD.charAt(0).toUpperCase() + TERM_WORD.slice(1);
  const rows = [["Year", term, "Course", "Title", "Units", "Grade"]];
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
  link.download = planFileName();
  document.body.appendChild(link);
  link.click();
  link.remove();
  say("Downloaded " + link.download + ".");
}

function clearPlan() {
  if (!window.confirm("Clear every course and elective slot from your plan? Grades and credit stay.")) return;
  plan.placed = {};
  plan.electives = [];
  planSelected = null;
  say("Plan cleared.");
  planChanged();
}

// (Not autoFill itself: the click event would be its "quiet" argument, and the
// message would never show.)
planEl.autofill.addEventListener("click", function () {
  autoFill();
  foldReqsAfterFill();     // plan-grid.js
});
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
