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
    html += '<button type="button" class="nav-button" data-back>← back to ' + escapeHtml(name) + "</button>";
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
  const isTaken = taken.has(course.id);
  const fromCredit = creditFor(course.id);

  let html = panelNav();
  html += "<h2>" + escapeHtml(course.id) + "</h2>";
  html += '<p class="course-title">' + escapeHtml(course.title) + "</p>";
  const facts = [];
  if (course.units) facts.push(escapeHtml(course.units) + " units");
  if (stepOf[course.id]) facts.push(stepName(stepOf[course.id]).toLowerCase() + " on this map");
  if (facts.length) html += '<p class="facts">' + facts.join(" · ") + "</p>";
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
  html += '<p class="facts">' + escapeHtml(graph.major.catalog_year) + " catalog</p>";
  html += "<p>" + graph.stats.courses_in_major + " courses" +
          (outside ? ", plus " + outside + " from other departments that they need" : "") + ". " +
          (steps === 1 ? "The required ones are all in step 1. "
                       : "The required ones are in " + steps + " steps: each course's prerequisites are in earlier steps. ") +
          "Electives are listed below the steps.</p>";
  html += "<p>Point at or click a course to see what it needs and what it unlocks. Tick off the courses you've taken, and the ones you can take next are marked “next”.</p>";

  const inMajor = graph.nodes.filter(n => n.in_major);
  const done = inMajor.filter(n => isDone(n.id)).length;
  if (done) html += "<p>You've taken, or have credit for, " + done + " of the " + inMajor.length + " courses in " + thisProgram() + ".</p>";

  if (typeof exploreHtml === "function") html += exploreHtml("map");

  html += "<h3>Requirements</h3><ul>";
  for (const section of graph.major.sections) html += "<li>" + escapeHtml(readable(section.name)) + "</li>";
  html += "</ul>";
  if (graph.major.narrative.length) {
    html += "<details><summary>Notes from the catalog</summary>" +
            graph.major.narrative.map(t => '<p class="note">' + escapeHtml(t) + "</p>").join("") + "</details>";
  }
  html += '<p class="note">Unofficial student project, built from the ' + escapeHtml(graph.major.catalog_year) + " " +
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
  navigator.clipboard.writeText(location.href).then(
    function () { done("Link copied"); },
    function () { done("Couldn't copy here; copy the address bar instead"); });
}

function setPanel(html, handleText) {
  el.panelBody.className = "";
  el.panelBody.innerHTML = html;
  el.panelBody.scrollTop = 0;
  el.panel.scrollTop = 0;
  el.panelHandle.textContent = handleText;
  if (typeof addPastGradesToPickLists === "function") addPastGradesToPickLists(el.panelBody);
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
function openSheet() { el.panel.classList.add("open"); }
function closeSheet() { el.panel.classList.remove("open"); }
el.panelHandle.addEventListener("click", function () { el.panel.classList.toggle("open"); });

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
  (the tagline and the "add a program" box go), and comes back at the top.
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
el.about.addEventListener("click", function (event) {
  if (event.target === el.about) el.about.close();     // a click outside the box closes it
});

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
  const body = "Page: " + location.href + "\n" +
               "Program: " + program + "\n" + (section ? "Section: " + section + "\n" : "") + "\n" +
               "What is wrong:\n\n\n" +
               "What the official catalog says (a link helps):\n";
  const url = REPO_URL + "/issues/new?title=" + encodeURIComponent(title) + "&body=" + encodeURIComponent(body);
  return '<p class="report-link"><a href="' + escapeHtml(url) + '" target="_blank" rel="noopener">Report a problem' +
         (section ? " with this section" : "") + "</a> <span class=\"note\">(needs a free GitHub account)</span></p>";
}
