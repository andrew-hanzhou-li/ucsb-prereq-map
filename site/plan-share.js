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

  Links are made shorter by compressing the JSON first (the browser's own
  CompressionStream, about 460 letters for a full plan instead of 1,200).
  A compressed link starts with "z"; one from before starts with "e" (the
  base64 of '{"'), and both open.
*/
function planData() {
  // (A slot's program and position are last: a tab still on an older version
  // reads only the first three, so the key is the one for these programs.)
  const slotData = e => e.program ? [slotKey(e) || e.key, e.slot, e.repeat || "", e.program, e.at]
                                  : e.repeat ? [e.key, e.slot, e.repeat] : [e.key, e.slot];
  // (Courses of a program that isn't in the link: their title and units, which
  // the reader's page can't look up.)
  const info = {};
  for (const code of Object.keys(plan.placed)) {
    const saved = (plan.info || {})[code];
    if (!nodesById[code] && saved) info[code] = [saved.title || "", saved.units || ""];
  }
  return {
    f: plan.firstYear, y: plan.years, s: plan.startYear, u: plan.summer ? 1 : 0, c: plan.cap,
    k: plan.college || undefined,
    g: plan.ge && (plan.ge.system || plan.ge.off) ? [plan.ge.system || "", plan.ge.off ? 1 : 0] : undefined,
    p: plan.placed, v: plan.units, e: (plan.electives || []).map(slotData),
    i: Object.keys(info).length ? info : undefined,
    a: Object.keys(plan.added).length ? Object.keys(plan.added) : undefined,
  };
}

// The first kind of link: base64 of the JSON.
function packPlan() {
  return btoa(JSON.stringify(planData())).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

// The shorter kind: "z", then base64 of the compressed JSON.
async function packPlanShort() {
  if (typeof CompressionStream === "undefined") return packPlan();
  const stream = new Blob([JSON.stringify(planData())]).stream().pipeThrough(new CompressionStream("deflate-raw"));
  const bytes = new Uint8Array(await new Response(stream).arrayBuffer());
  let letters = "";
  for (const b of bytes) letters += String.fromCharCode(b);
  return "z" + btoa(letters).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

// A link's plan, either kind; null if it can't be read.
async function unpackSharedPlan(text) {
  if (!text.startsWith("z")) return unpackPlan(text);
  try {
    const letters = atob(text.slice(1).replace(/-/g, "+").replace(/_/g, "/"));
    const bytes = Uint8Array.from(letters, c => c.charCodeAt(0));
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
    return planFromData(JSON.parse(await new Response(stream).text()));
  } catch (error) {
    return null;
  }
}

function unpackPlan(text) {
  try {
    return planFromData(JSON.parse(atob(text.replace(/-/g, "+").replace(/_/g, "/"))));
  } catch (error) {
    return null;
  }
}

// A course code: plain letters, digits and signs, and short. Text that somebody
// hid in a link as a "code" must not be shown, saved or sent on as one (the
// owner's chat box sends the selected course). Nor a name every object has
// ("constructor"): looked up, it would be found.
function isCourseCode(code) {
  return typeof code === "string" && /^[\x20-\x7E]{1,30}$/.test(code) && !(code in {});
}

function planFromData(data) {
  // A link can hold anything, and what it holds is saved, so keep only
  // what a real plan has: a start year near now, quarters like "1-F",
  // numbers of units, and elective slots with a key and a quarter.
  // (cleanPlan, student.js, then puts the quarters inside the plan.)
  const start = Number(data.s);
  const isSlot = slot => typeof slot === "string" && /^-?\d+-[FWSU]$/.test(slot);
  const placed = {};
  for (const [code, slot] of Object.entries(data.p && typeof data.p === "object" ? data.p : {})) {
    if (isSlot(slot) && isCourseCode(code)) placed[code] = slot;
  }
  const units = {};
  for (const [code, n] of Object.entries(data.v && typeof data.v === "object" ? data.v : {})) {
    if (Number.isFinite(n) && n >= 0 && isCourseCode(code)) units[code] = n;
  }
  const info = {};
  for (const [code, facts] of Object.entries(data.i && typeof data.i === "object" ? data.i : {})) {
    if (!Array.isArray(facts) || !placed[code]) continue;
    const [title, range] = facts.map(String);
    // (At most three digits: the panel lists every number in the range.)
    if (/^\d{1,3}(\.\d+)?(-\d{1,3}(\.\d+)?)?$/.test(range)) info[code] = { title: title.slice(0, 200), units: range, offered: [] };
  }
  const electives = (Array.isArray(data.e) ? data.e : [])
    .filter(e => Array.isArray(e) && typeof e[0] === "string" && isSlot(e[1]));
  return cleanPlan({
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
    info: info,
    added: Object.fromEntries((Array.isArray(data.a) ? data.a : []).filter(code => placed[code]).map(code => [code, true])),
    // (A third entry is a repeated course: [key, slot, "MUS A 42"]. Then the
    // slot's program and the position inside it, slotKey.)
    electives: electives.map((e, i) => Object.assign({ id: "e" + i, key: e[0], slot: e[1] },
                                                     isCourseCode(e[2]) ? { repeat: e[2] } : {},
                                                     typeof e[3] === "string" && typeof e[4] === "string" && /^s\d+(\.\d+)*$/.test(e[4]) ? { program: e[3], at: e[4] } : {})),
  });
}

// Safari lets a page copy only during the click itself, and the link takes a
// moment to make. So copying starts at once, with a promise of the text.
// A browser that can't do that copies the plain text once it's ready.
async function copyWhenReady(text) {
  try {
    const blob = text.then(t => new Blob([t], { type: "text/plain" }));
    await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
  } catch (error) {
    await navigator.clipboard.writeText(await text);
  }
}

async function shareLink() {
  const making = packPlanShort().then(packed => location.href.split("#")[0].split("?")[0] + planHashFor(currentPrograms) + "/" + packed);
  const copying = navigator.clipboard && location.protocol !== "file:" ? copyWhenReady(making) : null;
  const copied = copying ? await copying.then(() => true, () => false) : false;
  say(copied ? "Link copied. It holds your plan (not your grades); anyone who opens it gets a copy."
             : "Copy this link: " + await making);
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

// No "Are you sure?": Undo brings the plan back.
function clearPlan() {
  plan.placed = {};
  plan.electives = [];
  planSelected = null;
  planChanged();
  sayWithUndo("Plan cleared. Grades and credit stay.");
}

/*
  Undo: the plan as it was before the last change (student.js keeps every
  saved version while the page is open). Ctrl+Z (Cmd+Z on a Mac) in the
  Plan view, or the "Undo" button after Clear plan, Auto-fill and remove.
*/
function undoPlan() {
  if (!planHistory.length) {
    say("Nothing to undo.");
    return;
  }
  planSavedJson = planHistory.pop();
  plan = Object.assign(emptyPlan(), JSON.parse(planSavedJson));
  try {
    localStorage.setItem(PLAN_KEY, planSavedJson);
  } catch (error) {
    // Storage unavailable: the plan still works until the page is closed.
  }
  doneChanged();
  say("Undone.");
  refreshPlan();
  if (typeof drawTransfer === "function") drawTransfer();
}

// A message with an "Undo" button after it.
function sayWithUndo(text) {
  say(text);
  offerUndo();
}

// The "Undo" button, after whatever the message says now.
function offerUndo() {
  if (!planHistory.length) return;
  planEl.message.insertAdjacentHTML("beforeend", ' <button type="button" class="text-button" data-plan-undo>Undo</button>');
}

document.addEventListener("keydown", function (event) {
  if (currentView !== "plan" || !(event.ctrlKey || event.metaKey) || event.shiftKey || event.altKey) return;
  if (event.key.toLowerCase() !== "z" || document.querySelector("dialog[open]")) return;
  // In a text box, Ctrl+Z undoes typing, as usual.
  if (event.target.closest && event.target.closest("input, textarea, select, [contenteditable]")) return;
  event.preventDefault();
  undoPlan();
});

// (Not autoFill itself: the click event would be its "quiet" argument, and the
// message would never show.)
planEl.autofill.addEventListener("click", function () {
  autoFill();
  offerUndo();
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
  if ("planUndo" in target.dataset) {
    undoPlan();
  } else if (target.dataset.reqToggle) {
    const group = target.closest(".req-group");
    openGroups[target.dataset.reqToggle] = group.classList.contains("collapsed");
    drawRequirements();
  } else if ("planCheck" in target.dataset) {
    showCheck();                            // plan-check.js
  } else if (target.dataset.reqNote) {
    toggleNote(target.dataset.reqNote);     // req-notes.js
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
    // (A plan that is longer already, because its last summer was turned off, keeps its years.)
    const most = Math.max(plan.years, MAX_YEARS - plan.firstYear + 1);
    plan.years = Math.min(most, Math.max(1, plan.years + change));
    planChanged();
  }
});

// "I took it" on a retired course: the same mark as the map's "I've taken
// this course" box, so it counts toward the requirements.
function markRetiredTaken(code) {
  if (taken.has(code)) taken.delete(code); else taken.add(code);
  // (Taken already: the place held for its substitute goes.)
  if (taken.has(code)) {
    delete plan.placed[code];
    savePlan();
  }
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
  } else if (target.dataset.planShow) {
    // (A course named in the summary's warnings.)
    showPlanCourse(target.dataset.planShow);
  } else if (target.dataset.planMove) {
    moveSelected(Number(target.dataset.planMove));
  } else if ("planRemove" in target.dataset) {
    const elective = (plan.electives || []).find(e => e.id === planSelected);
    const name = elective ? slotTitle(elective) : planSelected;
    removeSelected();
    sayWithUndo(name + " removed from the plan.");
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
  if (currentView !== "plan") return;
  if ("planMoveTo" in event.target.dataset) {
    // "Move to": any term in the plan, in one step.
    moveTo(planSelected, event.target.value);
    say((nodesById[planSelected] || plan.placed[planSelected] ? planSelected : "The slot") + " moved to " + slotName(event.target.value) + ".");
    return;
  }
  if (!event.target.dataset.planUnits) return;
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
