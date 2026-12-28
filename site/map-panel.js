/*
  map-panel.js: the side panel (a bottom sheet on phones), phones, and the About box.

  Part of the map (app.js), cut into files by section (the section numbers are
  the map (app.js)'s). All the site's scripts share one set of names, so a function
  here can call one in any other file; only code that runs while the
  page loads must use names from this file or from files loaded before it
  (index.html lists them in order).
*/

// ===========================================================================
// 7. The side panel (a bottom sheet on phones)
// ===========================================================================

function readable(name) {
  // "Statistical Science (minor) — UPPER DIVISION": tidy each part on its own.
  if (name.includes(" — ")) return name.split(" — ").map(readable).join(" — ");
  if (name !== name.toUpperCase()) return name;
  const lower = name.toLowerCase();
  return lower.charAt(0).toUpperCase() + lower.slice(1);
}

// "PREPARATION FOR THE MAJOR: D." -> "Preparation for the major: D.". A
// label that only repeats the section's name ("Preparation for the major:
// Preparation") is left off.
function readableGroup(key) {
  const parts = key.split(": ");
  const section = readable(parts[0]);
  const label = parts.slice(1).join(": ");
  const sectionName = section.split(" — ").pop().toLowerCase();
  if (!label || sectionName.startsWith(label.toLowerCase().replace(/[^a-z ]/g, "").trim())) return section;
  return section + ": " + label;
}

function escapeHtml(text) {
  return String(text || "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function cssEscape(text) {
  return String(text).replace(/["\\]/g, "\\$&");
}

// "this major", "this minor" or "these programs", for the page's wording.
function thisProgram() {
  if (!graph) return "this major";
  if (graph.major.programs.length > 1) return "these programs";
  if (graph.major.kind === "department") return "this department";
  return graph.major.kind === "minor" ? "this minor" : "this major";
}

// A course code as a button that selects it.
function courseLink(code) {
  const course = nodesById[code];
  const text = (isDone(code) ? "✓ " : "") + escapeHtml(code);
  if (course) {
    let note = "";
    if (isRetired(code)) note = ' <span class="note retired-word">(retired)</span>';
    else if (course.status !== "active") note = ' <span class="note">(not offered now)</span>';
    else if (!shown.has(code)) note = ' <span class="note">(not on the map)</span>';
    return '<button type="button" class="course-link" data-code="' + escapeHtml(code) + '">' + text + "</button>" + note;
  }
  return "<strong>" + text + '</strong> <span class="note">(not in the current catalog)</span>';
}

// Turn a prerequisite tree (from Part 2) into nested "All of / One of" lists.
function treeHtml(node) {
  if (!node) return "";
  if (node.type === "course") {
    let text = courseLink(node.code);
    const extras = [];
    if (node.min_grade) extras.push(node.min_grade + " or better");
    if (node.concurrent) extras.push("can be taken at the same time");
    if (extras.length) text += ' <span class="note">(' + extras.join(", ") + ")</span>";
    return "<li>" + text + "</li>";
  }
  if (node.type === "condition") {
    const names = {
      standing: "Class standing", consent: "Instructor or department approval",
      restriction: "Major or program restriction", exam: "Exam score", other: "Other",
    };
    const detail = node.text ? ": " + escapeHtml(node.text) : "";
    return '<li><span class="tree-label">' + names[node.kind] + "</span>" + detail + "</li>";
  }
  const label = node.type === "and" ? "All of:" : "One of:";
  return '<li><span class="tree-label">' + label + '</span><ul class="tree">' +
         node.items.map(treeHtml).join("") + "</ul></li>";
}

function hasConditions(node) {
  if (!node) return false;
  if (node.type === "condition") return true;
  if (node.type === "course") return false;
  return node.items.some(hasConditions);
}

// Back and Close, at the top of the panel whenever something is selected.
function panelNav() {
  const last = previous[previous.length - 1];
  let html = '<div class="panel-nav">';
  if (last) {
    const name = last.startsWith("pool-") ? "previous list" : last;
    html += '<button type="button" class="nav-button" data-back>back to ' + escapeHtml(name) + "</button>";
  }
  html += '<button type="button" class="nav-button" data-close>close</button></div>';
  return html;
}

function showDetails(id) {
  if (nodesById[id]) {
    showCourse(nodesById[id]);
  } else {
    const pool = graph.pools.find(p => p.id === id);
    if (pool) showPool(pool);
  }
}

function showCourse(course) {
  const unlockList = Array.from(shown).filter(other => (other !== course.id) &&
    JSON.stringify(nodesById[other].requires || null).includes('"code":"' + course.id + '"')).sort(bySortKey);
  const isTaken = codesOf(course.id).some(c => taken.has(c));
  const fromCredit = creditFor(course.id);

  let html = panelNav();
  html += "<h2>" + escapeHtml(course.id) + "</h2>";
  html += '<p class="course-title">' + escapeHtml(course.title) + "</p>";
  const facts = [];
  if (course.units) facts.push(escapeHtml(course.units) + (String(course.units) === "1" ? " unit" : " units"));
  if (stepOf[course.id]) facts.push(stepName(stepOf[course.id]).toLowerCase() + " on this map");
  if (facts.length) html += '<p class="facts">' + facts.join(", ") + "</p>";
  html += otherCodesNote(course.id) + oneCreditNote(course.id);
  if (isRetired(course.id)) html += retiredNote(course.id);

  if (fromCredit) {
    html += '<p class="credit-note">✓ You have credit for this: ' + escapeHtml(fromCredit) + ".</p>";
  } else {
    html += '<label class="taken-row' + (isTaken ? " is-taken" : "") + '"><input type="checkbox" data-taken="' +
            escapeHtml(course.id) + '"' + (isTaken ? " checked" : "") + "> " +
            (isRetired(course.id) ? "I took this course before it was retired" : "I've taken this course") + "</label>";
  }
  if (!isTaken && !fromCredit && canTakeNext(course)) {
    html += '<p class="ready-note">You\'ve taken the courses this needs' +
            (hasConditions(course.requires) ? ", but check the other conditions below." : ".") + "</p>";
  }
  if (course.status !== "active" && !isRetired(course.id)) {
    html += '<p><span class="flag">Not offered now</span> The catalog lists this course but marks it as not currently offered.</p>';
  }

  if (isRetired(course.id)) {
    // (It can't be taken now, so what it needed only explains what it was.)
    if (course.prereq_text) html += '<p class="catalog-text">Prerequisites in the old catalog: "' + escapeHtml(course.prereq_text) + '"</p>';
  } else {
    html += '<h3><span class="needs-key">Needs</span></h3>';
    html += course.requires ? '<ul class="tree">' + treeHtml(course.requires) + "</ul>" : "<p>No course prerequisites listed.</p>";
    if (course.requires && !hasCourses(course.requires)) {
      html += '<p class="note">No courses are required first, only the condition above.</p>';
    }
    if (course.ambiguous) {
      html += '<p class="note">The catalog wording mixes "and" and "or" without punctuation, so this reading is a best guess. Check the wording below.</p>';
    }
    if (course.prereq_text) {
      html += '<p class="catalog-text">Catalog wording: "' + escapeHtml(course.prereq_text) + '"</p>';
    }
  }
  const chain = shown.has(course.id) ? Array.from(ancestorsOf(course.id)).sort(bySortKey) : [];
  const direct = new Set(prereqsOnMap(course.id).map(p => p.from));
  const earlier = chain.filter(code => !direct.has(code));
  if (earlier.length) {
    html += '<p class="note">Further back on the map: ' + earlier.map(courseLink).join(", ") + "</p>";
  }

  html += '<h3><span class="unlocks-key">Unlocks in ' + thisProgram() + "</span></h3>";
  html += unlockList.length
    ? "<ul>" + unlockList.map(code => "<li>" + courseLink(code) + "</li>").join("") + "</ul>"
    : "<p>Nothing on this map lists it as a prerequisite.</p>";

  html += "<h3>In " + thisProgram() + "</h3><p>" + ROLE_NAMES[course.role] + "</p>";
  if (graph.major.programs.length > 1) {
    html += "<p>Counts toward " + (course.programs.length ? course.programs.map(escapeHtml).join(" and ") : "neither directly") + ".</p>";
  }
  if (course.groups.length) {
    html += "<ul>" + course.groups.map(g => "<li>" + escapeHtml(readableGroup(g)) + "</li>").join("") + "</ul>";
  }
  if (partners[course.id]) {
    html += '<p class="note">You can take ' + partners[course.id].map(escapeHtml).join(" or ") + " instead.</p>";
  }

  if (typeof pastGradesHtml === "function") html += pastGradesHtml(course.id);

  html += "<h3>More</h3><ul>";
  html += '<li><button type="button" class="text-button" data-copy-link>Copy a link to this course</button></li>';
  html += "<li>" + catalogLinkFor(course.id, course.url, course.last_catalog) + "</li>";
  if (course.level === "lower") {
    html += '<li><a href="https://assist.org/" target="_blank" rel="noopener">Community college equivalents on ASSIST</a></li>';
  }
  html += "</ul>";
  if (course.description) {
    html += "<details><summary>Course description</summary><p class=\"note\">" + escapeHtml(course.description) + "</p></details>";
  }
  setPanel(html, course.id + "  " + course.title);
}

function showPool(pool) {
  let html = panelNav();
  html += "<h2>" + escapeHtml(pool.list_name || pool.label) + "</h2>";
  html += '<p class="facts">' + escapeHtml(readable(pool.section)) + "</p>";
  html += "<p>Earn " + escapeHtml(pool.rule) + " from a list of " + pool.courses.length +
          " courses. The list is too long to draw, so it appears as one box.</p>";
  html += "<details><summary>Show all " + pool.courses.length + " courses</summary><p class=\"note\">" +
          pool.courses.map(escapeHtml).join(", ") + "</p></details>";
  setPanel(html, pool.list_name || pool.label);
}

function showMajorSummary() {
  if (!graph) return;
  const steps = Math.max(0, ...Object.values(stepOf));
  const outside = Array.from(shown).filter(code => !nodesById[code].in_major).length;
  let html = "<h2>" + escapeHtml(graph.major.name) + "</h2>";
  html += '<p class="facts">' + graph.stats.courses_in_major + " courses" + (steps > 1 ? " in " + steps + " steps" : steps ? ", the required ones all in step 1" : "") +
          (outside ? ", plus " + outside + " from other departments" : "") + ", " + escapeHtml(graph.major.catalog_year) + " catalog</p>";

  const inMajor = graph.nodes.filter(n => n.in_major);
  const done = inMajor.filter(n => isDone(n.id)).length;
  if (done) html += "<p>You've taken, or have credit for, " + done + " of the " + inMajor.length + " courses in " + thisProgram() + ".</p>";

  if (typeof exploreHtml === "function") html += exploreHtml("map");

  html += "<h3>Requirements</h3><ul>";
  graph.major.sections.forEach(function (section, i) {
    html += "<li>" + escapeHtml(readable(section.name)) + sectionNotesHtml(section, "s" + i) + "</li>";      // req-notes.js
  });
  html += "</ul>";
  if (graph.major.narrative.length) {
    html += "<details><summary>Notes from the catalog</summary>" +
            graph.major.narrative.map(t => '<p class="note">' + escapeHtml(t) + "</p>").join("") + "</details>";
  }
  // (Wide screens say this in the footer, which phones don't have room for.)
  html += '<p class="note narrow-only">Unofficial student project, built from the ' + escapeHtml(graph.major.catalog_year) + " " +
          escapeHtml(campusDetails().catalog) + '. Requirements change; confirm your plan with a department advisor. <a href="' +
          escapeHtml(graph.major.source) + '" target="_blank" rel="noopener">' +
          (graph.major.kind === "department" ? "The department's courses" : "Official requirements") + "</a></p>";
  html += reportLinkHtml(graph.major.name, "");
  setPanel(html, graph.major.name);
  if (typeof fillExplore === "function") fillExplore();
}

// Copies the address (which names the major and selected course) to the
// clipboard. Some browsers only allow this on secure (https) pages.
function copyLink(button) {
  function done(text) {
    button.textContent = text;
    setTimeout(function () { button.textContent = "Copy a link to this course"; }, 2500);
  }
  if (!navigator.clipboard || location.protocol === "file:") {
    done(location.protocol === "file:" ? "Links work on the website, not the downloaded file"
                                       : "Couldn't copy here; copy the address bar instead");
    return;
  }
  navigator.clipboard.writeText(location.origin + location.pathname + location.hash).then(
    function () { done("Link copied"); },
    function () { done("Couldn't copy here; copy the address bar instead"); });
}

/*
  The panel shows something new (another course, the plan's summary) or the
  same thing again after a change (a course moved one quarter later). Only
  something new is read out by screen readers, as one short line (announce),
  and if keyboard focus was in the panel it goes to the new heading; the
  same thing again keeps focus on the same button.
*/
function setPanel(html, handleText) {
  const same = el.panelHandle.textContent === handleText && !el.panelBody.classList.contains("panel-empty");
  keepFocus(el.panelBody, function () {
    el.panelBody.className = "";
    el.panelBody.innerHTML = html;
  }, !same);
  if (!same) {
    el.panelBody.scrollTop = 0;
    el.panel.scrollTop = 0;
    announce(handleText.replace(/\s+/g, " "));
  }
  el.panelHandle.textContent = handleText;
  if (typeof addPastGradesToPickLists === "function") addPastGradesToPickLists(el.panelBody);
}

/*
  Keeping keyboard focus when part of the page is drawn again. Most changes
  redraw a part from scratch (innerHTML), which throws away the button that
  had focus, and focus jumps to the top of the page. keepFocus notes which
  control had focus inside `box`, runs draw(), then puts focus back on the
  same control (the same data-... attributes), or else on one for the same
  course, or else on the box's heading. With toHeading, it goes straight to
  the heading (the box shows something new).
*/
const FOCUSABLE = "button, a[href], input, select, textarea, summary, [tabindex]";

function keepFocus(box, draw, toHeading) {
  const had = document.activeElement;
  if (!had || had === box || !box.contains(had)) {
    draw();
    return;
  }
  const data = Array.from(had.attributes).filter(a => a.name.startsWith("data-")).map(a => [a.name, a.value]);
  const index = Array.from(box.querySelectorAll(FOCUSABLE)).indexOf(had);
  draw();
  // Still there, or draw() put focus somewhere itself: leave it.
  if (document.contains(had) || (document.activeElement && document.activeElement !== document.body)) return;
  const all = Array.from(box.querySelectorAll(FOCUSABLE));
  const codes = data.map(d => d[1]).filter(v => v.length > 2);
  const candidates = toHeading ? [] : [
    data.length && all.find(e => e.tagName === had.tagName && data.every(([name, value]) => e.getAttribute(name) === value)),
    codes.length && all.find(e => Array.from(e.attributes).some(a => a.name.startsWith("data-") && codes.includes(a.value))),
    !data.length && all[index] && all[index].tagName === had.tagName && all[index],
  ];
  const heading = box.querySelector("h2");
  if (heading && !heading.hasAttribute("tabindex")) heading.setAttribute("tabindex", "-1");
  candidates.push(heading);
  for (const candidate of candidates) {
    if (!candidate) continue;
    candidate.focus();
    if (document.activeElement === candidate) return;
  }
}

// One short line for screen readers (the #announce box, out of sight). It is
// emptied first, so the same words twice are read twice.
let announceTimer = null;
function announce(text) {
  const box = document.getElementById("announce");
  if (!box) return;
  box.textContent = "";
  clearTimeout(announceTimer);
  announceTimer = setTimeout(function () { box.textContent = text; }, 60);
}

// A click outside a dialog box (on the dimmed page behind it) closes it.
// Only when the press and the release are both outside: a click on the
// box's own padding, or a text selection that ends outside, keeps it open.
function closeOnBackdrop(dialog) {
  let pressedOutside = false;
  function outside(event) {
    if (event.target !== dialog) return false;
    const r = dialog.getBoundingClientRect();
    return event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom;
  }
  dialog.addEventListener("pointerdown", function (event) { pressedOutside = outside(event); });
  dialog.addEventListener("click", function (event) {
    if (pressedOutside && outside(event)) dialog.close();
    pressedOutside = false;
  });
}

// Buttons inside the panel. One listener handles them all, using the
// data-... attribute on the button that was clicked.
el.panelBody.addEventListener("click", function (event) {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.code) {
    selectCourse(button.dataset.code, true);
  } else if ("back" in button.dataset) {
    goBack();
  } else if ("close" in button.dataset) {
    if (graph) clearSelection(); else el.panel.hidden = true;
  } else if ("copyLink" in button.dataset) {
    copyLink(button);
  }
});

// The "I've taken this course" checkbox.
el.panelBody.addEventListener("change", function (event) {
  if (event.target.dataset.taken) toggleTaken(event.target.dataset.taken);
});

// ===========================================================================
// 8. Phones, and the About box
// ===========================================================================

function isPhone() {
  return window.innerWidth <= 800;
}

// On phones the panel is a sheet at the bottom of the screen. Selecting a
// course opens it; the handle at its top opens and closes it.
// While the sheet is closed, what's in it is out of reach of the keyboard
// and screen readers (inert), and the handle says it's closed (aria-expanded).
function syncSheet() {
  const open = el.panel.classList.contains("open");
  el.panelHandle.setAttribute("aria-expanded", open ? "true" : "false");
  el.panelBody.inert = isPhone() && !open;
}
function openSheet() { el.panel.classList.add("open"); syncSheet(); }
function closeSheet() { el.panel.classList.remove("open"); syncSheet(); }
el.panelHandle.addEventListener("click", function () { el.panel.classList.toggle("open"); syncSheet(); });
window.addEventListener("resize", syncSheet);

// On phones, "Find a course" and the Show checkboxes sit behind an Options button.
el.optionsButton.addEventListener("click", function () {
  const open = el.top.classList.toggle("show-options");
  el.optionsButton.setAttribute("aria-expanded", open ? "true" : "false");
});

// "How to read this" at the top of a map (phones): show or hide the key.
el.stage.addEventListener("click", function (event) {
  const button = event.target.closest("[data-how-to-read]");
  if (!button) return;
  howToReadOpen = !howToReadOpen;
  button.closest(".map-head").classList.toggle("open", howToReadOpen);
  button.setAttribute("aria-expanded", howToReadOpen ? "true" : "false");
  button.textContent = howToReadOpen ? "Hide the key" : "How to read this";
});

// On phones the Plan view's settings fold behind "Settings". On every
// screen, the less-used plan actions are in the "More" menu. Each button
// opens its own part and closes the other.
const planTools = document.getElementById("plan-tools");
function foldPlanTools(part) {
  for (const name of ["settings", "more"]) {
    const open = name === part && !planTools.classList.contains("show-" + name);
    planTools.classList.toggle("show-" + name, open);
    document.getElementById("plan-" + name + "-button").setAttribute("aria-expanded", open ? "true" : "false");
    if (open && name === "more" && typeof growFrom === "function") {
      growFrom(document.getElementById("plan-more-menu"), document.getElementById("plan-more-button"));     // motion.js
    }
  }
}
document.getElementById("plan-settings-button").addEventListener("click", function () { foldPlanTools("settings"); });
document.getElementById("plan-more-button").addEventListener("click", function () { foldPlanTools("more"); });
// Picking an action closes the menu again; so does a click elsewhere or esc.
document.getElementById("plan-more-menu").addEventListener("click", function (event) {
  if (event.target.closest("button")) foldPlanTools(null);
});
document.addEventListener("click", function (event) {
  if (planTools.classList.contains("show-more") && !event.target.closest(".plan-more")) foldPlanTools(null);
});
document.addEventListener("keydown", function (event) {
  if (event.key === "Escape" && planTools.classList.contains("show-more")) {
    foldPlanTools(null);
    document.getElementById("plan-more-button").focus();
  }
});

/*
  On phones the header shrinks once you scroll down the map or the plan
  (the "add a program" box goes), and comes back at the top.
  Two thresholds, 80px and 10px, so it doesn't flicker in between.
  Scroll events don't bubble, so this listens in the capture phase.
*/
document.addEventListener("scroll", function (event) {
  const box = event.target;
  if (!isPhone() || !box.closest || !box.closest(".layout")) return;
  if (box.scrollTop > 80) el.top.classList.add("compact");
  else if (box.scrollTop < 10) el.top.classList.remove("compact");
}, true);

// About is a box over the page (not a separate page), so it also works in
// the single-file version.
document.getElementById("about-button").addEventListener("click", function () {
  el.about.showModal();
});
closeOnBackdrop(el.about);

// Start once every script on the page has loaded (planner.js, grades.js…),
// not as soon as this one has. In the one-file copy, a link straight to a
// program used to start before grades.js existed.
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", start);
} else {
  start();
}

// ", data of 5 Dec 2026": the day this campus's data was built (majors.json),
// so a user can tell how fresh it is.
function builtWords() {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dataDates.built || "");
  if (!match) return "";
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return ", data of " + Number(match[3]) + " " + months[Number(match[2]) - 1] + " " + match[1];
}

// "Report a problem": a new GitHub issue, filled in with the campus, the
// program, the section and this page's address. The audits leave a few
// errors; users who know their major find the rest.
function reportLinkHtml(program, section) {
  if (!REPO_URL) return "";
  const where = program + (section ? ": " + section : "");
  const title = "[" + campusById(CAMPUS).name + "] " + where;
  // The one-file copy's address is a folder on the user's computer, often with
  // their name in it, and issues are public: only the part after the # goes.
  // And only what the site knows of that, not a stranger's words: "@claude" in an
  // issue calls Claude (.github/workflows/claude.yml).
  // (When the list of programs didn't load, that is the program's file name.)
  const asked = readHash().stems.filter(s => /^[a-z0-9-]{1,120}$/.test(s)).map(s => ({ file: s }));
  const page = (location.protocol === "file:" ? "one-file copy, " : location.origin + location.pathname) + (majors.length ? knownHash() : hashFor(asked));
  const body = "Page: " + page + "\n" +
               "Program: " + program + "\n" + (section ? "Section: " + section + "\n" : "") + "\n" +
               "What is wrong:\n\n\n" +
               "What the official catalog says (a link helps):\n";
  const url = REPO_URL + "/issues/new?title=" + encodeURIComponent(title) + "&body=" + encodeURIComponent(body);
  return '<p class="report-link"><a href="' + escapeHtml(url) + '" target="_blank" rel="noopener">Report a problem' +
         (section ? " with this section" : "") + "</a> <span class=\"note\">(needs a free GitHub account)</span></p>";
}
