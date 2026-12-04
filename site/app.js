/*
  app.js: the prerequisite map and the app around it.

  What happens, in order:
    1. Load the list of majors and minors into the picker and the lists on
       the front page.
    2. When one is picked, load its graph (built by build_graph.py in Part 4).
       The address bar remembers the program and the selected course
       (#economics-ba/ECON+10A), so any view can be shared as a link.
       "Major" in the code below means major or minor.
    3. Decide which courses to show: every course in the major, plus the
       courses from other departments that its required courses need
       (MATH 4A for Computer Engineering's ECE 10A).
    4. Lay them out like a department flowchart:
         - required courses in rows called "steps": a course's
           prerequisites are always in an earlier step (or the same step,
           for "may be taken at the same time"),
         - each elective list in its own block underneath.
       Boxes wrap to fill the screen's width; the page scrolls down.
    5. No lines until you point at or click a course. Then red lines trace
       everything it needs, all the way back, blue lines show what it
       unlocks, and everything else fades.
    6. "I've taken this course": ticked courses get a check mark, and
       courses whose prerequisites you've now met are marked "next". Marks
       are saved in this browser.

  The same code runs two ways:
    - as the website, loading each major's file from data/ when needed,
    - as one self-contained file (built by build_single.py), where every
      major is already inside the page in window.EMBEDDED.
  Everything is plain JavaScript: no libraries, no server code.
*/

// ===========================================================================
// Settings
// ===========================================================================

const SAVE_KEY = storageKey("taken");   // where "taken" marks are saved in the browser (campus.js)
const REPO_URL = "https://github.com/andrew-hanzhou-li/ucsb-prereq-map";   // linked as "Source code" in the footer
const BACK_LIMIT = 50;        // how many earlier courses the panel's Back button remembers

const ROLE_NAMES = {
  required: "Required",
  choice: "Required (pick one of a few)",
  elective: "Elective",
  prerequisite: "Not in this program, but needed for a course that is",
};

// ===========================================================================
// State
// ===========================================================================

let majors = [];            // majors and minors (data/majors.json)
let currentPrograms = [];   // the entries from majors.json on the map (one or more)
let dataDates = {};         // the catalog year and build date in majors.json (footer)
let currentView = "map";    // "map" or "plan" (planner.js)
let graph = null;           // the loaded major's graph
let loading = 0;            // counts loads, so a slow one can't replace a newer one
let nodesById = {};         // course code -> course from the graph
let taken = loadTaken();    // course codes marked as taken (shared by all majors)

// Rebuilt by draw():
let shown = new Set();      // course codes that have a box on the map
let stepOf = {};            // course code -> step number (core courses only)
let partners = {};          // course code -> the other options in its "pick one" requirement
let prereqCache = {};       // course code -> its prerequisites that are on the map

let selected = null;        // course code (or pool id) that's selected
let previous = [];          // courses selected before this one, for the Back button
let hoverTimer = null;

const el = {
  majorInput: document.getElementById("major-input"),
  chosen: document.getElementById("chosen"),
  views: document.getElementById("views"),
  viewMap: document.getElementById("view-map"),
  viewPlan: document.getElementById("view-plan"),
  mapArea: document.querySelector(".map-area"),
  planArea: document.getElementById("plan-area"),
  courseInput: document.getElementById("course-input"),
  allLink: document.getElementById("all-link"),
  toggles: document.getElementById("toggles"),
  showElectives: document.getElementById("show-electives"),
  showOutside: document.getElementById("show-outside"),
  showInactive: document.getElementById("show-inactive"),
  map: document.getElementById("map"),
  stage: document.getElementById("stage"),
  empty: document.getElementById("empty"),
  offUp: document.getElementById("offscreen-up"),
  offDown: document.getElementById("offscreen-down"),
  notice: document.getElementById("notice"),
  welcome: document.getElementById("welcome"),
  browse: document.getElementById("browse"),
  browseCount: document.getElementById("browse-count"),
  panel: document.getElementById("panel"),
  panelHandle: document.getElementById("panel-handle"),
  panelBody: document.getElementById("panel-body"),
  takenStatus: document.getElementById("taken-status"),
  footerCatalog: document.getElementById("footer-catalog"),
  footerRepo: document.getElementById("footer-repo"),
  footerDownload: document.getElementById("footer-download"),
  about: document.getElementById("about"),
  top: document.querySelector(".top"),
  campusName: document.getElementById("campus-name"),
  campusChange: document.getElementById("campus-change"),
  optionsButton: document.getElementById("options-button"),
};

// ===========================================================================
// 1. Majors list, pickers and loading a major
// ===========================================================================

async function start() {
  if (REPO_URL) el.footerRepo.innerHTML = '<a href="' + REPO_URL + '">Source code</a>';
  // No campus chosen yet, or one that isn't on the site: the campus screen
  // instead of the app. Picking a campus changes the address; reloading then
  // starts the app for that campus (campus.js).
  if (!CAMPUS || !isReady(CAMPUS)) {
    showCampusScreen(CAMPUS ? campusById(CAMPUS).name + " isn't on the site yet. Pick another campus, or check back later." : "");
    window.addEventListener("hashchange", function () { location.reload(); });
    return;
  }
  rememberCampus(CAMPUS);
  // Home links carry the campus, so a copied address works on its own.
  // "Stepwise" goes to the front page; in the one-file copy (UCSB only),
  // to UCSB's own front page.
  document.getElementById("home-link").href = window.EMBEDDED ? campusHash() : "#" + CAMPUS_SCREEN;
  el.allLink.href = campusHash();
  // The full name, or "UCSB" on phones, where the header has one line.
  // Then the campus's team name, in its gold (campus.js, CAMPUS_THEMES).
  const theme = THEME_MODE !== "off" && CAMPUS_THEMES[CAMPUS];
  el.campusName.innerHTML = '<span class="wide-only">' + escapeHtml(campusById(CAMPUS).name) + '</span>' +
    '<span class="narrow-only">' + escapeHtml(CAMPUS.toUpperCase()) + "</span>" +
    (theme ? ' <span class="campus-team">' + escapeHtml(theme.team) + "</span>" : "");
  // The one-file copy is UCSB only.
  if (window.EMBEDDED) el.campusChange.hidden = true;
  fillCampusWords();

  try {
    const listing = window.EMBEDDED ? window.EMBEDDED : await (await fetch(dataUrl("majors.json"))).json();
    majors = listing.majors;
    dataDates = { catalogYear: listing.catalog_year || "", built: listing.built || "" };
  } catch (error) {
    showNotice("<h2>The list of majors didn't load</h2>" +
               "<p>Check your internet connection, then refresh the page.</p>");
    return;
  }

  // The AP chart, for the Credit box. Without it the site still works;
  // only AP credit can't be entered.
  try {
    if (!campusDetails().apChart) throw new Error("no AP chart for this campus yet");
    creditTable = window.EMBEDDED ? window.EMBEDDED.credit : await (await fetch(dataUrl("credit.json"))).json();
  } catch (error) {
    creditTable = null;
  }

  fillBrowseLists();
  // The two search boxes (search.js). Picking a program adds it to the ones
  // on the map, or opens it if nothing is open yet.
  startSearch();

  // The × after a program's name takes it off the map.
  el.chosen.addEventListener("click", function (event) {
    const button = event.target.closest("button[data-remove]");
    if (!button) return;
    const programs = currentPrograms.filter(p => p.id !== button.dataset.remove);
    if (!programs.length) location.hash = campusHash();
    else location.hash = currentView === "plan" ? planHashFor(programs) : hashFor(programs, null);
  });


  for (const box of [el.showElectives, el.showOutside, el.showInactive]) {
    box.addEventListener("change", function () { draw(); });
  }

  // The address bar remembers the major and course (#economics-ba/ECON+10A),
  // so a map can be shared as a link and the back button works.
  window.addEventListener("hashchange", loadFromHash);
  loadFromHash();

  // The single file doesn't need a link to download itself.
  if (window.EMBEDDED) el.footerDownload.hidden = true;
  // The About box's link to the one-file copy: in the copy itself, it would point at itself.
  if (window.EMBEDDED) document.querySelectorAll(".download-link").forEach(a => a.removeAttribute("href"));
  updateTakenStatus();
}

// The words on the page that name the campus, its catalog and what a
// student picks there (campus.js, CAMPUS_DETAILS).
function fillCampusWords() {
  const details = campusDetails();
  const campus = campusById(CAMPUS);
  document.querySelectorAll(".campus-short").forEach(e => { e.textContent = CAMPUS.toUpperCase(); });
  document.querySelectorAll(".campus-fullname").forEach(e => { e.textContent = campus.name; });
  document.querySelectorAll(".campus-program-label").forEach(e => {
    e.textContent = details.program.charAt(0).toUpperCase() + details.program.slice(1);
  });
  document.querySelectorAll(".campus-example-course").forEach(e => { e.placeholder = "e.g. " + details.exampleCourse; });
  // Only UCSB has an AP chart and a transcript reader (GOLD's format) so far.
  if (!details.apChart) document.querySelectorAll(".ap-only").forEach(e => { e.hidden = true; });
  if (CAMPUS !== "ucsb") document.querySelectorAll(".ucsb-only").forEach(e => { e.hidden = true; });
  // The transcript reader: each campus's student record (campus.js, transcript).
  document.getElementById("plan-import").hidden = !details.transcript;
  if (details.transcript) {
    document.querySelectorAll(".transcript-system").forEach(e => { e.textContent = details.transcript.system; });
    document.querySelectorAll(".transcript-name").forEach(e => { e.textContent = details.transcript.name; });
    document.getElementById("transcript-text").placeholder = details.transcript.sample;
  }
  document.querySelectorAll(".campus-program").forEach(e => { e.textContent = details.program; });
  document.querySelectorAll(".campus-catalog").forEach(e => { e.textContent = details.catalog; e.href = details.catalogHome; });
  document.getElementById("welcome-title").textContent = "Choose a " + details.program + ".";
  document.getElementById("welcome-line").textContent = siteLine(campus);
  document.querySelectorAll(".term-word").forEach(e => { e.textContent = (campus.terms || "Quarters").toLowerCase(); });
  document.querySelectorAll(".term-one").forEach(e => { e.textContent = campus.terms === "Semesters" ? "semester" : "quarter"; });
  const examples = details.examples.map(([address, name]) =>
    '<a href="' + campusHash() + escapeHtml(address) + '">' + escapeHtml(name) + "</a>");
  document.getElementById("welcome-examples").innerHTML = "For example: " +
    examples.slice(0, -1).join(", ") + ", or " + examples[examples.length - 1] + ".";
  el.majorInput.placeholder = "Choose a " + details.program + "…";
  // The one-file copy holds UCSB only, so other campuses don't offer it.
  if (CAMPUS !== "ucsb") {
    el.footerDownload.hidden = true;
    document.querySelectorAll(".download-link").forEach(a => { (a.closest(".download-note") || a.closest("p")).hidden = true; });
  }
}

function stem(fileName) {
  return fileName.replace(/\.json$/, "");
}

// The front page's index: every major and minor, grouped by department
// (A to Z), majors first in each. A campus that also has department course
// maps (UCSD) lists those after, in one list.
function fillBrowseLists() {
  const departmentMaps = majors.filter(m => m.kind === "department");
  const programs = majors.filter(m => m.kind !== "department");
  const mapList = departmentMaps.length ? '<section class="dept flat"><h3>Department course maps</h3><ul>' +
    departmentMaps.slice().sort((a, b) => a.name.localeCompare(b.name)).map(m =>
      '<li><a href="' + campusHash() + escapeHtml(stem(m.file)) + '">' + escapeHtml(m.name) + "</a></li>").join("") +
    "</ul></section>" : "";
  const departments = {};
  for (const m of programs) (departments[m.department] = departments[m.department] || []).push(m);
  const names = Object.keys(departments).sort((a, b) => a.localeCompare(b));
  const counts = [];
  const majorCount = programs.filter(m => m.kind === "major").length;
  const minorCount = programs.filter(m => m.kind === "minor").length;
  if (majorCount) counts.push(majorCount + " majors");
  if (minorCount) counts.push(minorCount + " minors");
  el.browseCount.textContent = (counts.length ? counts.join(" and ") + ", in " + names.length + " departments" : "") +
    (departmentMaps.length ? (counts.length ? "; " : "") + departmentMaps.length + " department course maps" : "") + ".";
  el.browse.innerHTML = names.map(function (name) {
    const programs = departments[name].sort((a, b) => (a.kind === b.kind ? a.name.localeCompare(b.name) : a.kind === "major" ? -1 : 1));
    return '<section class="dept"><h3>' + escapeHtml(name) + "</h3><ul>" + programs.map(function (m) {
      return '<li><a href="' + campusHash() + escapeHtml(stem(m.file)) + '">' + escapeHtml(displayName(m.name)) + "</a></li>";
    }).join("") + "</ul></section>";
  }).join("") + mapList;
}

/*
  The address:
    #economics-ba                                one program
    #economics-ba+statistical-science-minor      several, joined by "+"
    #economics-ba/ECON+10A                       with a course selected
                                                 ("+" there stands for the
                                                 space in a course code)
*/
function readHash() {
  // Without the campus in front (campus.js). In the one-file copy, which
  // is UCSB only, another campus's address or #campus opens the front page.
  const split = splitCampus(decodedHash());
  const otherCampus = split.campus && split.campus !== CAMPUS;
  const campusScreen = !split.campus && split.rest.replace(/\/$/, "") === CAMPUS_SCREEN;
  const raw = otherCampus || campusScreen ? "" : split.rest;
  // The planner's address: "plan/" in front; a shared plan adds "/" and the
  // plan itself, packed into letters (planner.js, packPlan).
  if (raw.startsWith("plan/")) {
    const parts = raw.slice(5).split("/");
    return { view: "plan", stems: parts[0] ? parts[0].split("+") : [], course: null, shared: parts[1] || null };
  }
  const slash = raw.indexOf("/");
  const programs = slash < 0 ? raw : raw.slice(0, slash);
  const course = slash < 0 ? null : raw.slice(slash + 1).replace(/\+/g, " ").toUpperCase() || null;
  return { view: "map", stems: programs ? programs.split("+") : [], course: course, shared: null };
}

function hashFor(programs, code) {
  return campusHash() + programs.map(p => stem(p.file)).join("+") + (code ? "/" + code.replace(/ /g, "+") : "");
}

function planHashFor(programs) {
  return campusHash() + "plan/" + programs.map(p => stem(p.file)).join("+");
}

// Keep the address bar in step with the selection, so copying it shares this
// exact view. replaceState changes the address without adding a Back step
// for every click, and without firing "hashchange".
function rememberInAddress() {
  if (!currentPrograms.length || currentView === "plan") return;
  if (document.body.classList.contains("choosing-campus")) return;   // the address is #campus
  const code = selected && nodesById[selected] ? selected : null;
  const target = hashFor(currentPrograms, code);
  if (location.hash !== target) history.replaceState(null, "", target);
}

async function loadFromHash() {
  const campus = campusForAddress(CAMPUS);
  if (campus === CAMPUS_SCREEN) {
    loading += 1;           // a map still loading mustn't appear over the campus screen
    showCampusScreen();
    return;
  }
  if (campus !== CAMPUS) {
    location.reload();      // another campus: start fresh (campus.js)
    return;
  }
  hideCampusScreen();
  updateOldLink();
  const wanted = readHash();
  if (!wanted.stems.length) {
    showHome();
    return;
  }
  const programs = wanted.stems.map(s => majors.find(m => stem(m.file) === s));
  if (programs.some(p => !p)) {
    showHome();
    showNotice("<h2>No map at that address</h2>" +
               "<p>That link doesn't match a current " + campusDetails().program + ". It may have been renamed or " +
               "retired from the catalog. Pick one from the lists below.</p>");
    return;
  }
  if (programs.map(p => p.id).join("+") !== currentPrograms.map(p => p.id).join("+")) {
    if (!(await loadPrograms(programs))) return;
  }
  showView(wanted.view, wanted.shared);
  if (wanted.view === "plan") return;
  if (wanted.course && nodesById[wanted.course]) {
    if (wanted.course !== selected) selectCourse(wanted.course, true);
  } else if (selected) {
    clearSelection();
  }
}

/*
  Map or Plan. Both use the same programs, credit and marks; only what's on
  screen changes. The two links under the masthead switch between them.
*/
function showView(view, shared) {
  currentView = view;
  el.viewMap.href = hashFor(currentPrograms, null);
  el.viewPlan.href = planHashFor(currentPrograms);
  el.viewMap.classList.toggle("current", view === "map");
  el.viewPlan.classList.toggle("current", view === "plan");
  el.views.hidden = false;
  el.mapArea.hidden = view !== "map";
  el.planArea.hidden = view !== "plan";
  el.toggles.hidden = view !== "map";
  el.courseInput.parentElement.hidden = view !== "map";
  el.top.classList.remove("compact");      // a new view starts at its top, with the full header
  if (view === "plan") {
    openPlan(shared);
  } else if (!selected) {
    showMajorSummary();
  }
}

// A message at the top of the front page, in place of the welcome text.
function showNotice(html) {
  el.notice.innerHTML = html;
  el.notice.hidden = false;
  el.welcome.hidden = true;
  el.empty.hidden = false;
  el.empty.scrollTop = 0;
}

// Back to the front page: no map, the welcome text and the lists.
function showHome() {
  loading += 1;           // any load still in progress is no longer wanted
  currentPrograms = [];
  showChosen();
  graph = null;
  nodesById = {};
  shown = new Set();
  selected = null;
  previous = [];
  focus = null;
  el.offUp.hidden = true;
  el.offDown.hidden = true;
  el.stage.innerHTML = "";
  el.majorInput.value = "";
  el.empty.hidden = false;
  el.notice.hidden = true;
  el.welcome.hidden = false;
  el.allLink.hidden = true;
  currentView = "map";
  el.views.hidden = true;
  el.mapArea.hidden = false;
  el.planArea.hidden = true;
  el.toggles.hidden = true;             // nothing to show or hide until a program is open
  el.courseInput.parentElement.hidden = false;
  el.courseInput.disabled = false;      // course search works from the front page too
  el.footerCatalog.textContent = "Built from the " + (dataDates.catalogYear ? dataDates.catalogYear + " " : "") +
    campusDetails().catalog + builtWords() + ".";
  document.title = SITE_NAME + " · " + campusById(CAMPUS).name;
  el.panel.hidden = true;           // nothing to show until a map is open
  el.top.classList.remove("compact");
  closeSheet();
}

// One major's graph: from the page itself (single file) or from data/.
async function fetchMajor(major) {
  if (!window.EMBEDDED) return (await fetch(dataUrl(major.file))).json();
  // The single file stores each course's details once (in "courses") and
  // each major's own facts about it (role, step...) separately. Put the two
  // back together into the same shape as a data/ file.
  const program = window.EMBEDDED.programs[major.file];
  const courses = window.EMBEDDED.courses;
  return Object.assign({}, program, {
    nodes: program.nodes.map(n => Object.assign({}, courses[n.id], n)),
  });
}

/*
  The catalog writes program names several ways ("Computer Engineering - BS",
  "Media Arts and Design- Minor", "Anthropology - BA - Archaeology
  Emphasis"). The site shows them all one way:
    Computer Engineering (B.S.)
    Statistical Science (minor)
    Anthropology (B.A., Archaeology Emphasis)
  A name already in this form comes back unchanged.
*/
const DEGREES = { BA: "B.A.", BS: "B.S.", BFA: "B.F.A.", BM: "B.M.", MINOR: "minor" };

function displayName(name) {
  // Split on a dash with a space on at least one side, so "Speech-Language" stays whole.
  const parts = name.split(/\s+-\s*|\s*-\s+/).map(s => s.trim()).filter(Boolean);
  if (parts.length < 2) return name;
  const degree = DEGREES[parts[1].toUpperCase()] || parts[1];
  return parts[0] + " (" + [degree].concat(parts.slice(2)).join(", ") + ")";
}

/*
  Put several programs' graphs together into one, so the rest of the code
  can treat a double major (or a major and a minor) like a single program:
    - each course appears once. Its role is the strongest one it has in any
      of the programs (required beats "pick one", which beats elective), and
      "programs" lists every program it counts toward.
    - requirement sections and elective lists keep their program's name in
      front ("Statistical Science (minor) — UPPER DIVISION"), so two programs'
      lists never merge by accident.
  With one program, the graph is used as it is.
*/
function combine(entries, graphs) {
  const labels = entries.map(e => displayName(e.name));
  if (graphs.length === 1) {
    const only = graphs[0];
    only.major.name = labels[0];
    only.major.programs = [{ id: entries[0].id, name: labels[0], label: labels[0], source: only.major.source }];
    for (const node of only.nodes) node.programs = node.in_major ? [labels[0]] : [];
    return only;
  }
  const strength = { prerequisite: 0, elective: 1, choice: 2, required: 3 };
  const byId = {};
  const sections = [];
  const narrative = [];
  const pools = [];
  graphs.forEach(function (g, i) {
    const label = labels[i];
    for (const node of g.nodes) {
      let merged = byId[node.id];
      if (!merged) {
        merged = byId[node.id] = Object.assign({}, node, { in_major: false, role: "prerequisite", groups: [], programs: [] });
      }
      if (node.in_major) {
        merged.in_major = true;
        merged.status = node.status;
        merged.programs.push(label);
        merged.groups = merged.groups.concat(node.groups.map(group => label + " — " + group));
      }
      if (strength[node.role] > strength[merged.role]) merged.role = node.role;
      merged.column = Math.min(merged.column, node.column);
    }
    for (const section of g.major.sections) sections.push(Object.assign({}, section, { name: label + " — " + section.name }));
    for (const text of g.major.narrative) narrative.push(label + ": " + text);
    for (const pool of g.pools) pools.push(Object.assign({}, pool, { id: "p" + i + "-" + pool.id, section: label + " — " + pool.section }));
  });
  const nodes = Object.values(byId);
  return {
    major: {
      id: entries.map(e => e.id).join("+"),
      name: labels.join(" + "),
      kind: "combined",
      catalog_year: graphs[0].major.catalog_year,
      source: graphs[0].major.source,
      sections: sections,
      narrative: narrative,
      programs: entries.map((e, i) => ({ id: e.id, name: labels[i], label: labels[i], source: graphs[i].major.source })),
    },
    nodes: nodes,
    pools: pools,
    stats: { courses_in_major: nodes.filter(n => n.in_major).length },
  };
}

// The programs on the map, as names with an × to take each one off.
function showChosen() {
  el.chosen.innerHTML = currentPrograms.map(p =>
    '<span class="chosen-item">' + escapeHtml(displayName(p.name)) +
    ' <button type="button" class="remove" data-remove="' + escapeHtml(p.id) + '" aria-label="Remove ' +
    escapeHtml(displayName(p.name)) + '">×</button></span>').join('<span class="plus">+</span>');
  const program = campusDetails().program;
  el.majorInput.placeholder = currentPrograms.length ? "Add another " + program + "…" : "Choose a " + program + "…";
}

// Load the programs' graphs, put them together and draw the map.
// Returns false if they didn't load.
async function loadPrograms(programs) {
  const ticket = ++loading;
  el.majorInput.blur();
  let loaded;
  try {
    loaded = await Promise.all(programs.map(fetchMajor));
  } catch (error) {
    if (ticket !== loading) return false;
    showHome();
    showNotice("<h2>" + escapeHtml(programs.map(p => displayName(p.name)).join(" + ")) + " didn't load</h2>" +
               "<p>Check your internet connection, then refresh the page.</p>");
    return false;
  }
  if (ticket !== loading) return false;     // another program was picked meanwhile
  currentPrograms = programs;
  graph = combine(programs, loaded);
  doneChanged();
  showChosen();

  nodesById = {};
  for (const node of graph.nodes) nodesById[node.id] = node;
  findTwins();
  selected = null;
  previous = [];
  el.empty.hidden = true;
  el.notice.hidden = true;
  el.panel.hidden = false;
  el.allLink.hidden = false;
  el.toggles.hidden = currentView !== "map";
  el.courseInput.disabled = false;
  el.footerCatalog.textContent = "Built from the " + graph.major.catalog_year + " " + campusDetails().catalog +
    builtWords() + (graph.major.kind === "department" ? ". Its courses: " : ". Official requirements: ");
  graph.major.programs.forEach(function (program, i) {
    const source = document.createElement("a");
    source.href = program.source;
    source.textContent = program.name;
    if (i) el.footerCatalog.appendChild(document.createTextNode(", "));
    el.footerCatalog.appendChild(source);
  });
  document.title = graph.major.name + " · " + SITE_NAME;

  draw();
  el.map.scrollTo(0, 0);
  showMajorSummary();
  closeSheet();
  return true;
}

// ===========================================================================
// 2. "Taken" marks
// ===========================================================================

/*
  Marks are saved in the browser's localStorage, so they survive a page
  refresh but stay on this computer. Some browsers block localStorage (for
  example in private windows); then marks just last until the page closes.
*/
function loadTaken() {
  try {
    return new Set(JSON.parse(localStorage.getItem(SAVE_KEY) || "[]"));
  } catch (error) {
    return new Set();
  }
}

function saveTaken() {
  try {
    localStorage.setItem(SAVE_KEY, JSON.stringify(Array.from(taken)));
  } catch (error) {
    // Storage unavailable: marks still work until the page is closed.
  }
}

function toggleTaken(code) {
  if (taken.has(code)) taken.delete(code); else taken.add(code);
  doneChanged();
  saveTaken();
  updateTakenStatus();
  applyProgress();
  if (selected) showDetails(selected);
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

function clearTaken() {
  taken = new Set();
  doneChanged();
  saveTaken();
  updateTakenStatus();
  applyProgress();
  if (selected) showDetails(selected); else showMajorSummary();
}

// A course is done if it's ticked as taken, the student has credit for it
// from AP or another college (student.js), or it has a passing grade in the
// plan (grades.js).
function isDone(code) {
  return doneDirectly(code) || impliedDone().has(code);
}

function doneDirectly(code) {
  return [code, onlineTwin(code), onlineBase(code)].some(c => c && (taken.has(c) || hasCredit(c) || passedCourse(c)));
}

/*
  Online twins. Many courses have an online version with "W" in the
  subject: PSTATW 120A for PSTAT 120A, CMPSCW 8 for CMPSC 8, ENGR W 3 for
  ENGR 3. They're the same course, so the map shows one card ("or online
  PSTATW 120A"), and taking either counts for both.
    onlineBase("PSTATW 120A") -> "PSTAT 120A"   (null if not a twin)
    onlineTwin("PSTAT 120A")  -> "PSTATW 120A"  (null if it has none)
*/
let twinOfBase = {};

function onlineBase(code) {
  const match = String(code).match(/^(.+?)\s?W (\S+)$/);
  if (!match) return null;
  const base = match[1] + " " + match[2];
  return nodesById[base] ? base : null;
}

function onlineTwin(code) {
  return twinOfBase[code] || null;
}

function findTwins() {
  twinOfBase = {};
  for (const code of Object.keys(nodesById)) {
    const base = onlineBase(code);
    if (base) twinOfBase[base] = code;
  }
}

/*
  Done by implication: the required prerequisites of a course that's done.
  If you passed ECON 10A, which needs "ECON 1 and 2", you have ECON 1 and 2
  in some form (AP, placement, another school), so they count as done for
  the map's "next" marks and the planner. Only prerequisites every way
  through need ("and"), not one option of a "one of" (passing CMPSC 16
  doesn't say which of CMPSC 8, ECE 3 or prior experience you had), and
  not "may be taken at the same time" ones.
  Worked out once and kept until something changes (doneChanged).
*/
let impliedCache = null;

function impliedDone() {
  if (impliedCache) return impliedCache;
  impliedCache = new Set();
  const stack = Object.keys(nodesById).filter(doneDirectly);
  while (stack.length) {
    const node = nodesById[stack.pop()];
    (function walk(req) {
      if (!req) return;
      if (req.type === "and") return req.items.forEach(walk);
      if (req.type !== "course" || req.concurrent || req.code === node.id) return;
      if (!impliedCache.has(req.code) && !doneDirectly(req.code)) {
        impliedCache.add(req.code);
        if (nodesById[req.code]) stack.push(req.code);
      }
    })(node && node.requires);
  }
  return impliedCache;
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

// ===========================================================================
// 3. Which courses to show
// ===========================================================================

/*
  The courses on the map:
    - every course in the major (electives only if "Electives" is ticked;
      courses not offered now only if that box is ticked),
    - courses from other departments that the major's required courses need.
      For "one of" prerequisites, nothing extra is added if the major already
      has one of the options (CMPSC 130A needs ECE 139 or PSTAT 120A; ECE 139
      is in Computer Engineering, so PSTAT 120A isn't added). If none of the
      options is in the major, the first one the catalog lists is added.
      "Every outside course" adds all the rest.
  The settings come from the map's Show checkboxes, or from the planner,
  which always wants { electives: false, everyOutside: false, inactive: false }.
*/
function mapSettings() {
  return { electives: el.showElectives.checked, everyOutside: el.showOutside.checked, inactive: el.showInactive.checked };
}

// "Math Placement Exam qualifying score, or MATH 4C or MATH 10A": most
// students place in, so a "one of" with a placement exam among its options
// is treated as met (not "AP", which is credit and is entered as such).
function hasPlacementOption(node) {
  return !!node && node.type === "or" &&
    node.items.some(item => item.type === "condition" && /(?<!advanced )placement|diagnostic (?:test|exam)/i.test(item.text || ""));
}

function chooseShown(settings) {
  const result = new Set();
  for (const course of graph.nodes) {
    if (!course.in_major) continue;
    if (course.status !== "active" && !settings.inactive) continue;
    if (course.role === "elective" && !settings.electives) continue;
    result.add(course.id);
  }
  if (settings.everyOutside) {
    for (const course of graph.nodes) {
      if (!course.in_major && course.status === "active") result.add(course.id);
    }
    return withoutOnlineTwins(result);
  }

  const needed = [];
  function want(code) {
    const course = nodesById[code];
    if (!course || result.has(code) || course.status !== "active") return;
    result.add(code);
    needed.push(code);
  }
  function walk(node) {
    if (!node) return;
    if (node.type === "course") {
      want(node.code);
    } else if (node.type === "and") {
      node.items.forEach(walk);
    } else if (node.type === "or") {
      // A placement exam is the usual way in, so nothing needs adding for it.
      if (hasPlacementOption(node)) return;
      const options = node.items.filter(hasCourses);
      if (!options.length) return;
      const covered = options.some(option => coursesIn(option).some(code => result.has(code)));
      // Otherwise the first option whose courses are all still offered
      // (CMPSC 48 is retired, so CMPSC 189A's "48 or 56 or …" picks 56).
      const offered = options.find(option => coursesIn(option).every(code => nodesById[code] && nodesById[code].status === "active"));
      if (!covered) walk(offered || options[0]);
    }
  }
  // (The planner passes skipDone: a course already done doesn't need its
  // prerequisites added. Passing CMPSC 16 means no CMPSC 8.)
  for (const course of graph.nodes) {
    if (course.in_major && result.has(course.id) && (course.role === "required" || course.role === "choice")) {
      if (settings.skipDone && isDone(course.id)) continue;
      walk(course.requires);
    }
  }
  // Outside courses can need outside courses of their own (PHYS 7B needs PHYS 7A).
  while (needed.length) {
    const code = needed.pop();
    if (settings.skipDone && isDone(code)) continue;
    walk(nodesById[code].requires);
  }
  return withoutOnlineTwins(result);
}

// A course and its online twin are one card: drop the twin when its base
// course is there too.
function withoutOnlineTwins(codes) {
  for (const code of Array.from(codes)) {
    const base = onlineBase(code);
    if (base && codes.has(base)) codes.delete(code);
  }
  return codes;
}

function coursesIn(node) {
  if (!node) return [];
  if (node.type === "course") return [node.code];
  if (node.type === "condition") return [];
  return node.items.flatMap(coursesIn);
}

/*
  "Pick one of a few" requirements from the major's requirement tree
  (Part 3), e.g. "MATH 2A or 3A". Returns, for each course in one, the
  other options, so its box can say "or MATH 2A".
*/
function findPartners() {
  const result = {};
  function codesOf(item) {
    if (item.type === "course") return item.code ? [item.code] : null;
    if (item.type === "all" && item.items.every(i => i.type === "course" && i.code)) {
      return item.items.map(i => i.code);
    }
    return null;
  }
  function visit(node) {
    if (node.type === "choose" && node.count === 1 && node.items.length >= 2 && node.items.length <= 4) {
      const options = node.items.map(codesOf);
      if (options.every(Boolean)) {
        options.forEach(function (option, i) {
          const others = options.filter((_, j) => j !== i).map(joinCodes);
          for (const code of option) result[code] = others;
        });
        return;
      }
    }
    for (const item of node.items || []) visit(item);
  }
  for (const section of graph.major.sections) visit(section.requirement);
  return result;
}

/*
  A course's prerequisites that are on the map: {from, type, concurrent}.
  type "required" or "alternative" (one option of a "one of"). If a
  prerequisite isn't on the map (an outside course you didn't ask for), we
  look further back through ITS prerequisites, so the chain stays unbroken.

  A "one of" only counts as a choice if more than one of its options is on
  the map. ECE 152A needs "ECE 15A and 10A, or CMPSC 30 or 64"; with
  CMPSC 30 and 64 off the map, ECE 15A and 10A are what this major takes,
  so their arrows are solid, not dashed. (An option that only reaches the
  map by looking back through a hidden course doesn't count while another
  option is on the map itself.)
*/
function prereqsOnMap(code) {
  if (prereqCache[code]) return prereqCache[code];
  const visited = new Set([code]);
  function walk(node) {
    if (!node) return [];
    if (node.type === "course") {
      if (node.code === code) return [];
      if (shown.has(node.code)) {
        return [{ from: node.code, type: "required", concurrent: Boolean(node.concurrent), throughHidden: false }];
      }
      if (nodesById[node.code] && !visited.has(node.code)) {
        visited.add(node.code);
        // Hidden: look further back.
        return walk(nodesById[node.code].requires).map(p => Object.assign({}, p, { throughHidden: true }));
      }
      return [];
    }
    if (node.type === "and") return node.items.flatMap(walk);
    if (node.type === "or") {
      let options = node.items.map(walk).filter(found => found.length);
      const onMapItself = options.filter(found => found.some(p => !p.throughHidden));
      if (onMapItself.length) options = onMapItself;
      if (options.length <= 1) return options[0] || [];
      return options.flat().map(p => Object.assign({}, p, { type: "alternative" }));
    }
    return [];
  }
  const found = {};
  for (const p of walk(nodesById[code] && nodesById[code].requires)) {
    if (!found[p.from] || p.type === "required") found[p.from] = { from: p.from, type: p.type, concurrent: p.concurrent };
  }
  prereqCache[code] = Object.values(found);
  return prereqCache[code];
}

// Everything on the map that leads to a course, all the way back.
function ancestorsOf(code) {
  const result = new Set();
  const stack = [code];
  while (stack.length) {
    for (const p of prereqsOnMap(stack.pop())) {
      if (!result.has(p.from)) {
        result.add(p.from);
        stack.push(p.from);
      }
    }
  }
  return result;
}

// Courses on the map that list this one as a prerequisite.
function unlocksOf(code) {
  return Array.from(shown).filter(other => prereqsOnMap(other).some(p => p.from === code));
}

// ===========================================================================
// 4. Building the page
// ===========================================================================

function bySortKey(a, b) {
  return a.localeCompare(b, "en", { numeric: true });
}

/*
  Steps start from each course's "column" in the graph file (Part 4): the
  number of quarters of prerequisites before it, with upper-division courses
  never placed before the major's first upper-division core course (that's
  what puts ECE 139, which has no course prerequisites, with ECE 152A).

  The column for "MATH 4A or 4AI" counts the earlier of the two, but the map
  may show only MATH 4A. So each course is then pushed below the
  prerequisites it actually shows (to the same step, for "may be taken at
  the same time"). Only steps that have a course in them are numbered.
*/
function assignSteps(codes) {
  const level = {};
  for (const code of codes) level[code] = nodesById[code].column;
  for (let pass = 0; pass < codes.length; pass++) {
    let moved = false;
    for (const code of codes) {
      for (const p of prereqsOnMap(code)) {
        if (p.type !== "required" || level[p.from] === undefined) continue;
        const needed = level[p.from] + (p.concurrent ? 0 : 1);
        if (level[code] < needed) {
          level[code] = needed;
          moved = true;
        }
      }
    }
    if (!moved) break;
  }
  return level;
}

function core() {
  return Array.from(shown).filter(code => nodesById[code].role !== "elective");
}

function electiveGroups() {
  const groups = {};
  for (const code of shown) {
    const course = nodesById[code];
    if (course.role !== "elective") continue;
    const key = course.groups[0] || "Electives";
    (groups[key] = groups[key] || []).push(code);
  }
  return groups;
}

function draw() {
  shown = chooseShown(mapSettings());
  partners = findPartners();
  prereqCache = {};

  const coreCodes = core();
  const level = assignSteps(coreCodes);
  const columns = Array.from(new Set(coreCodes.map(code => level[code]))).sort((a, b) => a - b);
  stepOf = {};
  for (const code of coreCodes) stepOf[code] = columns.indexOf(level[code]) + 1;

  let html = '<svg class="arrows" aria-hidden="true"><defs>' +
             arrowHead("head-needs") + arrowHead("head-chain") + arrowHead("head-unlocks") + "</defs></svg>";
  html += mapHeader();

  columns.forEach(function (column, i) {
    const codes = coreCodes.filter(code => level[code] === column)
      .sort((a, b) => (roleRank(a) - roleRank(b)) || bySortKey(a, b));
    const note = i === 0 ? '<span class="row-count">no prerequisites in ' + thisProgram() + "</span>" : "";
    html += '<section class="row step-row"><h3 class="row-label">' + stepName(i + 1) + note + "</h3>" +
            '<div class="grid">' + codes.map(boxHtml).join("") + "</div></section>";
  });

  const groups = electiveGroups();
  for (const key of Object.keys(groups).sort(bySortKey)) {
    const codes = groups[key].sort((a, b) => (nodesById[a].column - nodesById[b].column) || bySortKey(a, b));
    const rule = describeGroupRule(key);
    html += '<section class="row elective-row"><h3 class="row-label">' + escapeHtml(groupTitle(key)) +
            ' <span class="row-count">· ' + codes.length + " courses" + (rule ? " · " + escapeHtml(rule) : "") +
            "</span></h3>" + '<div class="grid">' + codes.map(boxHtml).join("") + "</div></section>";
  }

  // Huge lists ("any upper-division course in Letters and Science") from
  // Part 4 stay as one card each.
  if (el.showElectives.checked && graph.pools.length) {
    html += '<section class="row elective-row"><h3 class="row-label">Open-ended electives</h3><div class="grid">';
    for (const pool of graph.pools) {
      html += '<button type="button" class="box kind-pool" data-pool="' + escapeHtml(pool.id) + '">' +
              '<span class="line strong">' + escapeHtml(pool.list_name || pool.label) + "</span>" +
              '<span class="line">Choose from ' + pool.courses.length + " courses</span></button>";
    }
    html += "</div></section>";
  }
  if (!shown.size && !graph.pools.length) {
    html += '<p class="map-note">Nothing to show with these settings. Tick "Electives" or "Courses not offered now" above.</p>';
  }

  el.stage.innerHTML = html;


  if (selected && (shown.has(selected) || nodesById[selected])) {
    focusOn(selected);
  } else if (selected && selected.startsWith("pool-")) {
    focusOn(null);
  } else {
    selected = null;
    focusOn(null);
  }
}

// The lines at the top of a map: how to use it, and the marks, in words.
// On phones only the first line shows; "How to read this" opens the rest.
let howToReadOpen = false;

function mapHeader() {
  return '<div class="map-head' + (howToReadOpen ? " open" : "") + '">' +
    '<p><span class="wide-only">Point at or click a course to see what it needs and what it unlocks; <kbd>esc</kbd> clears it.</span>' +
    '<span class="narrow-only">Tap a course to see what it needs and unlocks. ' +
    '<button type="button" class="text-button" data-how-to-read aria-expanded="' + howToReadOpen + '">' +
    (howToReadOpen ? "Hide the key" : "How to read this") + "</button></span></p>" +
    '<p class="map-key">In <span class="red">red</span>, what it needs; in <span class="blue">blue</span>, what it unlocks. ' +
    "† from another department. <span class=\"ok\">✓</span> taken; <span class=\"ok\">next</span>, ready to take." +
    (el.showInactive.checked ? " Grayed: not offered now." : "") + "</p>" +
    '<p class="credit-invite map-key">' + (hasAnyCredit()
      ? "Your AP and college credit counts as taken. "
      : "Have AP or college credit? ") +
    '<button type="button" class="text-button" data-open-credit>' + (hasAnyCredit() ? "Change it" : "Add it") +
    "</button>, and the map treats those courses as done.</p></div>";
}

// "Step one", "Step two"… (numbers past twelve).
const STEP_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
function stepName(n) {
  return "Step " + (STEP_WORDS[n - 1] || n);
}

function roleRank(code) {
  const order = { required: 0, choice: 1, elective: 2, prerequisite: 3 };
  return order[nodesById[code].role];
}

function boxHtml(code) {
  return '<button type="button" class="' + boxClasses(code) + '" data-code="' + escapeHtml(code) + '">' +
         boxInnerHtml(code) + "</button>";
}

function boxInnerHtml(code) {
  const course = nodesById[code];
  let html = '<span class="line strong">' + (isDone(code) ? "✓ " : "") + escapeHtml(code) + "</span>" +
             '<span class="line title">' + escapeHtml(course.title || "") + "</span>";
  let tag = "";
  if (isRetired(code)) tag = course.last_catalog ? "retired (last listed " + course.last_catalog + ")" : "retired";
  else if (course.status !== "active") tag = "not offered now";
  else if (course.role === "choice" && partners[code]) tag = "or " + partners[code].join(" or ");
  if (tag) html += '<span class="line tag">' + escapeHtml(tag) + "</span>";
  const twin = onlineTwin(code);
  if (twin && !shown.has(twin)) html += '<span class="line tag">' + escapeHtml("or online " + twin) + "</span>";
  if (course.programs && course.programs.length > 1) {
    html += '<span class="line tag both">counts toward ' + (course.programs.length === 2 ? "both" : course.programs.length) + "</span>";
  }
  return html;
}

function boxClasses(code) {
  const course = nodesById[code];
  const classes = ["box", "role-" + course.role];
  if (course.status !== "active") classes.push("inactive");
  if (isRetired(code)) classes.push("retired");
  const progress = progressOf(code);
  if (progress) classes.push(progress);
  return classes.join(" ");
}

// ["MATH 2A", "MATH 2B"] -> "MATH 2A + 2B"
function joinCodes(codes) {
  let text = codes[0];
  const subject = codes[0].replace(/\s*\S+$/, "");
  for (const code of codes.slice(1)) {
    text += " + " + (code.startsWith(subject + " ") ? code.slice(subject.length + 1) : code);
  }
  return text;
}

function groupTitle(key) {
  // "Statistical Science (minor) — UPPER DIVISION: Electives" -> "Statistical Science (minor): Electives"
  const dash = key.indexOf(" — ");
  if (dash >= 0) return key.slice(0, dash) + ": " + groupTitle(key.slice(dash + 3));
  // "UUPPER-DIVISION MAJOR: D." -> "Area D electives"; "...: Computer Engineering electives" -> that.
  const parts = key.split(": ");
  const label = parts.length > 1 ? parts.slice(1).join(": ") : readable(parts[0]);
  if (label.length <= 3) return "Area " + label.replace(".", "") + " electives";
  return label;
}

// The rule behind an elective list ("complete at least 6"), found in the
// major's requirement tree the same way build_graph.py labeled the groups.
function describeGroupRule(key) {
  let found = "";
  function visit(node, section, label) {
    if (found || node.type === "course" || node.type === "text") return;
    const here = node.label || label;
    const name = section + (here && here !== section ? ": " + here : "");
    if (name === key && (node.type === "choose" || node.type === "units")) {
      found = node.type === "units"
        ? "earn at least " + node.units + " units"
        : "complete at least " + node.count;
      return;
    }
    for (const item of node.items || []) visit(item, section, here);
  }
  for (const section of graph.major.sections) visit(section.requirement, section.name, "");
  return found;
}

// ===========================================================================
// 5. Highlighting and arrows
// ===========================================================================

function boxFor(code) {
  return el.stage.querySelector('.box[data-code="' + cssEscape(code) + '"]');
}

// While a course is lit up, the courses it unlocks grow a little and the
// unrelated ones shrink a little, so the ones that matter stand out. (More
// than 1.05 and two grown boxes side by side would touch; see .grid's gap.)
const SCALE = { selected: 1.05, unlocks: 1.05, needs: 1, other: 0.9 };

let focus = null;           // the lit-up course (hovered or clicked) and its relatives

/*
  Light up one course: it, everything that leads to it (red) and what it
  directly unlocks (blue); fade and shrink the rest; draw the arrows.
  focusOn(null) clears it. Hovering calls this too, then puts the clicked
  course back.
*/
function focusOn(code) {
  const svg = el.stage.querySelector(".arrows");
  if (!svg) return;
  svg.querySelectorAll("path.arrow").forEach(p => p.remove());

  const onMap = code && shown.has(code);
  el.stage.classList.toggle("focused", Boolean(onMap));
  const needs = onMap ? ancestorsOf(code) : new Set();
  const unlocks = onMap ? new Set(unlocksOf(code)) : new Set();
  focus = onMap ? { code: code, needs: needs, unlocks: unlocks } : null;
  function scaleOf(c) {
    if (!onMap) return 1;
    if (c === code) return SCALE.selected;
    if (unlocks.has(c)) return SCALE.unlocks;
    if (needs.has(c)) return SCALE.needs;
    return SCALE.other;
  }
  for (const button of el.stage.querySelectorAll(".box[data-code]")) {
    const c = button.dataset.code;
    button.classList.toggle("selected", c === code);
    button.classList.toggle("needs", needs.has(c));
    button.classList.toggle("unlocks", unlocks.has(c));
    const scale = scaleOf(c);
    button.style.transform = scale === 1 ? "" : "scale(" + scale + ")";
  }
  updateOffscreen();
  if (!onMap) return;

  // The svg covers the whole map, so arrows can join boxes in any rows.
  svg.setAttribute("width", el.stage.scrollWidth);
  svg.setAttribute("height", el.stage.scrollHeight);
  // Where each course ends up once it has grown or shrunk (from its left
  // edge, so the column stays lined up; see transform-origin in style.css).
  // Worked out from the layout rather than measured on screen, because the
  // courses are still animating to their new size at this moment.
  const rects = {};
  function rect(c) {
    if (!rects[c]) {
      const box = boxFor(c);
      if (!box) return null;
      const s = scaleOf(c);
      const w = box.offsetWidth;
      const h = box.offsetHeight;
      rects[c] = { x: box.offsetLeft, y: box.offsetTop + h * (1 - s) / 2, w: w * s, h: h * s };
    }
    return rects[c];
  }
  let paths = "";
  function arrow(from, to, cls) {
    const a = rect(from);
    const b = rect(to);
    if (a && b) paths += '<path class="arrow ' + cls + '" d="' + curve(a, b) + '"/>';
  }
  // Farther back first, so the selected course's own arrows end up on top.
  for (const ancestor of needs) {
    for (const p of prereqsOnMap(ancestor)) arrow(p.from, ancestor, "chain" + (p.type === "alternative" ? " alternative" : ""));
  }
  for (const p of prereqsOnMap(code)) arrow(p.from, code, "needs" + (p.type === "alternative" ? " alternative" : ""));
  for (const u of unlocks) arrow(code, u, "unlocks");
  svg.insertAdjacentHTML("beforeend", paths);
}

/*
  Linked courses that are off screen. In a long list (Anthropology's 80
  electives), the courses ANTH 2 unlocks can all be far below. A bar at the
  bottom (or top) edge of the map names them, and clicking it scrolls there.
*/
function updateOffscreen() {
  for (const bar of [el.offUp, el.offDown]) bar.hidden = true;
  if (!focus) return;
  const view = visibleArea();
  const groups = { up: { self: false, unlocks: [], needs: [] }, down: { self: false, unlocks: [], needs: [] } };
  function place(c, kind) {
    const box = boxFor(c);
    if (!box) return;
    const r = box.getBoundingClientRect();
    const side = r.bottom < view.top + 8 ? "up" : r.top > view.bottom - 8 ? "down" : null;
    if (!side) return;
    if (kind === "self") groups[side].self = true; else groups[side][kind].push({ code: c, top: r.top });
  }
  place(focus.code, "self");
  focus.unlocks.forEach(c => place(c, "unlocks"));
  focus.needs.forEach(c => place(c, "needs"));

  for (const side of ["up", "down"]) {
    const g = groups[side];
    // "↓ Further down: ANTH 2 unlocks ANTH 105BW, ANTH 106 and 11 more"
    const parts = [];
    if (g.unlocks.length) parts.push("unlocks " + listCodes(g.unlocks));
    if (g.needs.length) parts.push("needs " + listCodes(g.needs));
    const arrowSign = side === "up" ? "↑ " : "↓ ";
    let text;
    if (parts.length) {
      text = arrowSign + (side === "up" ? "Further up: " : "Further down: ") + focus.code + " " + parts.join("; ");
      if (g.self) text += " · and " + focus.code + " itself";
    } else if (g.self) {
      text = arrowSign + "Back to " + focus.code;
    } else {
      continue;
    }
    const bar = side === "up" ? el.offUp : el.offDown;
    bar.textContent = text;
    bar.hidden = false;
  }
  // On phones, keep the bottom bar above the course sheet when it's open.
  el.offDown.style.bottom = (view.coveredBelow + 10) + "px";
}

// "ANTH 105BW, ANTH 106, ANTH 120MJ and 10 more", nearest first.
function listCodes(items) {
  const codes = items.sort((a, b) => a.top - b.top).map(i => i.code);
  const first = codes.slice(0, 3).join(", ");
  return codes.length > 3 ? first + " and " + (codes.length - 3) + " more" : first;
}

// The part of the map you can see (in screen coordinates), and how much of
// its bottom the phone's course sheet covers.
function visibleArea() {
  const map = el.map.getBoundingClientRect();
  let bottom = map.bottom;
  if (isPhone() && el.panel.classList.contains("open")) bottom = Math.min(bottom, el.panel.getBoundingClientRect().top);
  return { top: map.top, bottom: bottom, coveredBelow: Math.max(0, map.bottom - bottom) };
}

// Clicking a bar keeps the course selected (if it was only hovered) and
// scrolls to the nearest of the linked courses in that direction.
function jumpOffscreen(side) {
  if (!focus) return;
  const code = focus.code;
  if (selected !== code) selectCourse(code, false);
  const view = visibleArea();
  const targets = [code, ...focus.unlocks, ...focus.needs]
    .map(c => boxFor(c))
    .filter(Boolean)
    .map(box => box.getBoundingClientRect())
    .filter(r => side === "up" ? r.bottom < view.top + 8 : r.top > view.bottom - 8);
  if (!targets.length) return;
  // Down: the nearest one below goes near the top, so the ones after it show too.
  // Up: the nearest one above goes near the bottom.
  const target = side === "down"
    ? targets.reduce((a, b) => (b.top < a.top ? b : a))
    : targets.reduce((a, b) => (b.bottom > a.bottom ? b : a));
  const shift = side === "down" ? target.top - view.top - 70 : target.bottom - view.bottom + 70;
  el.map.scrollTo({ top: el.map.scrollTop + shift, behavior: "smooth" });
}

for (const [bar, side] of [[document.getElementById("offscreen-up"), "up"], [document.getElementById("offscreen-down"), "down"]]) {
  bar.addEventListener("click", function () { jumpOffscreen(side); });
  // Moving the mouse from a hovered course to the bar keeps the preview.
  bar.addEventListener("pointerenter", function () { clearTimeout(hoverTimer); });
  bar.addEventListener("pointerleave", function (event) {
    if (event.pointerType !== "mouse") return;
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(function () { focusOn(selected); }, 250);
  });
}

let scrollFrame = null;
el.map.addEventListener("scroll", function () {
  if (scrollFrame) return;
  scrollFrame = requestAnimationFrame(function () { scrollFrame = null; updateOffscreen(); });
});

/*
  A curved arrow from box a to box b. Going down the page (the usual case:
  an earlier step to a later one), it leaves a's bottom and enters b's top.
  Going up, the reverse. Within one row, it goes side to side.
*/
function curve(a, b) {
  let x1, y1, x2, y2;
  if (b.y >= a.y + a.h - 2) {
    x1 = a.x + a.w / 2; y1 = a.y + a.h; x2 = b.x + b.w / 2; y2 = b.y;
  } else if (b.y + b.h <= a.y + 2) {
    x1 = a.x + a.w / 2; y1 = a.y; x2 = b.x + b.w / 2; y2 = b.y + b.h;
  } else {
    const right = a.x < b.x;
    x1 = right ? a.x + a.w : a.x; y1 = a.y + a.h / 2;
    x2 = right ? b.x : b.x + b.w; y2 = b.y + b.h / 2;
    const bend = Math.max(24, Math.abs(x2 - x1) * 0.35) * (right ? 1 : -1);
    return "M" + x1 + "," + y1 + " C" + (x1 + bend) + "," + y1 + " " + (x2 - bend) + "," + y2 + " " + x2 + "," + y2;
  }
  const bend = Math.max(Math.abs(y2 - y1) * 0.4, 20) * (y2 > y1 ? 1 : -1);
  return "M" + x1 + "," + y1 + " C" + x1 + "," + (y1 + bend) + " " + x2 + "," + (y2 - bend) + " " + x2 + "," + y2;
}

function arrowHead(id) {
  return '<marker id="' + id + '" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
         '<path d="M0,0 L10,5 L0,10 z"/></marker>';
}

// Boxes move when the window is resized, so redraw the arrows.
let resizeTimer = null;
window.addEventListener("resize", function () {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(function () { if (graph) focusOn(selected); }, 120);
});

// ===========================================================================
// 6. Selecting, hovering and getting back
// ===========================================================================

el.stage.addEventListener("click", function (event) {
  const button = event.target.closest(".box");
  if (!button) {
    if (selected) clearSelection();       // a click on empty space clears
    return;
  }
  if (button.dataset.pool) selectPool(button.dataset.pool);
  else selectCourse(button.dataset.code, false);
});

/*
  Pointing at a course with a mouse previews its chain, but only while
  nothing is clicked: a clicked course stays lit, however the mouse moves
  (say, while scrolling), until you click elsewhere or on another course.
  (Touch screens have no hover; tapping selects.)
  While one preview is showing, the next course has to be pointed at for a
  moment before it takes over, so the mouse can cross other courses on its
  way to the "Further down" line without losing the preview.
*/
el.stage.addEventListener("pointerover", function (event) {
  if (event.pointerType !== "mouse" || selected) return;
  const button = event.target.closest(".box[data-code]");
  if (!button) return;
  const code = button.dataset.code;
  clearTimeout(hoverTimer);
  if (focus && focus.code === code) return;
  hoverTimer = setTimeout(function () { focusOn(code); }, focus ? 120 : 0);
});
el.stage.addEventListener("pointerout", function (event) {
  if (event.pointerType !== "mouse" || selected) return;
  if (event.relatedTarget && event.relatedTarget.closest && event.relatedTarget.closest(".box[data-code]")) return;
  clearTimeout(hoverTimer);
  hoverTimer = setTimeout(function () { focusOn(selected); }, 250);
});

// Select a course by its code (from a click, the finder or a link in the
// panel). Courses that aren't on the map just show in the panel.
function selectCourse(code, scrollToIt, goingBack) {
  if (!nodesById[code]) return;
  if (!goingBack && selected && selected !== code) {
    previous.push(selected);
    if (previous.length > BACK_LIMIT) previous.shift();
  }
  selected = code;
  focusOn(code);
  if (scrollToIt && shown.has(code)) scrollToBox(code);
  showDetails(code);
  openSheet();
  rememberInAddress();
}

function selectPool(id) {
  if (selected && selected !== id) previous.push(selected);
  selected = id;
  focusOn(null);
  showDetails(id);
  openSheet();
  rememberInAddress();
}

// Back to the whole map: nothing selected, the major's summary in the panel.
function clearSelection() {
  selected = null;
  previous = [];
  focusOn(null);
  showMajorSummary();
  closeSheet();
  rememberInAddress();
}

// The panel's Back button: the course looked at before this one.
function goBack() {
  const code = previous.pop();
  if (!code) {
    clearSelection();
  } else if (code.startsWith("pool-")) {
    selected = code;
    focusOn(null);
    showDetails(code);
  } else {
    selectCourse(code, true, true);
  }
}

document.addEventListener("keydown", function (event) {
  // Esc inside the About or Credit box closes the box, nothing else.
  if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
  if (document.body.classList.contains("choosing-campus")) return;
  if (document.activeElement && document.activeElement.tagName === "INPUT") return;
  if (selected) clearSelection();
});

function scrollToBox(code) {
  const box = boxFor(code);
  if (!box) return;
  const map = el.map.getBoundingClientRect();
  const r = box.getBoundingClientRect();
  // On phones, keep the course in the strip above the open sheet.
  const visible = isPhone() ? el.map.clientHeight - window.innerHeight * 0.62 : el.map.clientHeight;
  const top = el.map.scrollTop + (r.top - map.top) - Math.max(16, (visible - r.height) / 2);
  el.map.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
}

el.allLink.addEventListener("click", function () {
  // Its href is the campus's front page (set in start).
  el.majorInput.value = "";
});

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

// On phones the Plan view's settings and its five buttons fold behind
// "Settings" and "⋯". Each button opens its own part and closes the other.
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
// Picking one of the five closes the menu again.
document.getElementById("plan-buttons").addEventListener("click", function (event) {
  if (event.target.closest("button") && planTools.classList.contains("show-more")) foldPlanTools(null);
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
