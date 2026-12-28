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

  The map's code is in five files, by section: app.js (1, loading),
  map-marks.js (2), map-layout.js (3-4), map-lines.js (5-6) and
  map-panel.js (7-8).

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
let currentView = "map";    // "map", "plan" (planner.js) or "transfer" (transfer.js)
let graph = null;           // the loaded major's graph
let loading = 0;            // counts loads, so a slow one can't replace a newer one
let onItsWay = 0;           // the load that is still running (its number in `loading`), or 0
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
  viewTransfer: document.getElementById("view-transfer"),
  mapArea: document.querySelector(".map-area"),
  planArea: document.getElementById("plan-area"),
  transferArea: document.getElementById("transfer-area"),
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

  await loadCreditTable();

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
    else location.hash = currentView === "plan" ? planHashFor(programs)
                       : currentView === "transfer" ? transferHashFor(programs) : hashFor(programs, null);
  });


  for (const box of [el.showElectives, el.showOutside, el.showInactive]) {
    box.addEventListener("change", function () {
      draw();
      if (selected) showDetails(selected); else showMajorSummary();     // both count what's on the map
    });
  }

  // The address bar remembers the major and course (#economics-ba/ECON+10A),
  // so a map can be shared as a link and the back button works.
  window.addEventListener("hashchange", function () { loadFromHash().then(focusNewView); });
  loadFromHash();

  // The single file doesn't need a link to download itself.
  if (window.EMBEDDED) el.footerDownload.hidden = true;
  // The About box's link to the one-file copy: in the copy itself, it would point at itself.
  if (window.EMBEDDED) document.querySelectorAll(".download-link").forEach(a => a.removeAttribute("href"));
  updateTakenStatus();
}

// The AP chart, for the Credit box. Without it the site still works; only
// AP credit can't be entered. Opening the box tries again (credit.js).
// Two askers at once share one download, so a late failure can't undo it.
let chartOnItsWay = null;

async function loadCreditTable() {
  if (creditTable || !campusDetails().apChart) return;
  if (!chartOnItsWay) {
    chartOnItsWay = window.EMBEDDED ? Promise.resolve(window.EMBEDDED.credit)
                                    : fetch(dataUrl("credit.json")).then(r => r.json());
  }
  try {
    creditTable = await chartOnItsWay;
    moveRenamedExams();      // student.js
  } catch (error) {
    chartOnItsWay = null;
  }
}

// A file only some campuses have: null where there is none. Any other
// trouble is an error, so whoever asked can ask again later.
async function fetchIfThere(url) {
  const response = await fetch(url);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(url + ": " + response.status);
  return response.json();
}

// The words on the page that name the campus, its catalog and what a
// student picks there (campus.js, CAMPUS_DETAILS).
function fillCampusWords() {
  const details = campusDetails();
  const campus = campusById(CAMPUS);
  document.querySelectorAll(".campus-short").forEach(e => { e.textContent = details.abbr || CAMPUS.toUpperCase(); });
  const units = details.unitWord || "units";
  document.querySelectorAll(".unit-word").forEach(e => { e.textContent = units; });
  document.querySelectorAll(".unit-one").forEach(e => { e.textContent = units.replace(/s$/, ""); });
  fillAboutKey(details.about);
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

// The About box's key ("How courses are marked") names real courses of the
// campus: campus.js, CAMPUS_DETAILS.<campus>.about.
function fillAboutKey(about) {
  if (!about) return;
  const names = ["needed", "unlocked", "other", "alt", "taken", "next", "retired"];
  names.forEach((name, i) => {
    document.querySelectorAll('[data-about="' + name + '"]').forEach(e => { e.textContent = about[i] || ""; });
  });
  document.querySelectorAll(".about-retired").forEach(e => { e.hidden = !about[6]; });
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
  // The Transfer view (transfer.js): "transfer/" in front.
  if (raw.startsWith("transfer/")) {
    const programs = raw.slice(9).split("/")[0];
    return { view: "transfer", stems: programs ? programs.split("+") : [], course: null, shared: null };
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

function transferHashFor(programs) {
  return campusHash() + "transfer/" + programs.map(p => stem(p.file)).join("+");
}

// The part of the address after "#", put together from what the site knows.
// The address itself can have a stranger's words in it (from a link), and
// they must not go into the owner's message to Claude (claude-chat.js) or a
// problem report.
function knownHash() {
  if (!CAMPUS || document.body.classList.contains("choosing-campus")) return "#campus";
  const asked = readHash();
  const programs = asked.stems.map(s => majors.find(m => stem(m.file) === s)).filter(Boolean);
  if (asked.view === "plan") return planHashFor(programs);
  if (asked.view === "transfer") return transferHashFor(programs);
  return hashFor(programs, nodesById[asked.course] ? asked.course : null);
}

// Keep the address bar in step with the selection, so copying it shares this
// exact view. replaceState changes the address without adding a Back step
// for every click, and without firing "hashchange".
function rememberInAddress() {
  if (!currentPrograms.length || currentView !== "map") return;
  if (document.body.classList.contains("choosing-campus")) return;   // the address is #campus
  if (onItsWay === loading) return;       // the address already names the program that is loading
  const code = selected && nodesById[selected] ? selected : null;
  const target = hashFor(currentPrograms, code);
  if (location.hash !== target) history.replaceState(null, "", target);
}

async function loadFromHash() {
  const campus = campusForAddress(CAMPUS);
  if (campus === CAMPUS_SCREEN) {
    loading += 1;           // a map still loading mustn't appear over the campus screen
    if (typeof endSkeleton === "function") endSkeleton();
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
  // A slow load shows a skeleton until the view is drawn (motion.js).
  if (programs.map(p => p.id).join("+") !== currentPrograms.map(p => p.id).join("+")) {
    if (typeof startSkeleton === "function") startSkeleton();
    // Not loaded: a newer choice is on its way and ends the skeleton, or showHome() did.
    if (!(await loadPrograms(programs))) return;
  } else {
    loading += 1;           // Back to the open program: one still loading mustn't replace it
  }
  try {
    showView(wanted.view, wanted.shared);
  } finally {
    if (typeof endSkeleton === "function") endSkeleton();     // even if drawing the view failed
  }
  if (wanted.view !== "map") return;
  if (wanted.course && nodesById[wanted.course]) {
    // Already selected (Back from the plan): the panel and the arrows still need drawing.
    selectCourse(wanted.course, wanted.course !== selected);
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
  document.body.dataset.view = view;     // (style.css: what the phone header shows)
  el.viewMap.href = hashFor(currentPrograms, null);
  el.viewPlan.href = planHashFor(currentPrograms);
  el.viewTransfer.href = transferHashFor(currentPrograms);
  for (const [link, name] of [[el.viewMap, "map"], [el.viewPlan, "plan"], [el.viewTransfer, "transfer"]]) {
    link.classList.toggle("current", view === name);
    if (view === name) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
  }
  // The tab's title names the view too ("Plan: Economics (B.A.) · Stepwise").
  const viewWord = { map: "", plan: "Plan: ", transfer: "Transfer: " }[view];
  if (graph) document.title = viewWord + graph.major.name + " · " + SITE_NAME;
  el.views.hidden = false;
  el.mapArea.hidden = view !== "map";
  el.planArea.hidden = view !== "plan";
  el.transferArea.hidden = view !== "transfer";
  el.panel.hidden = view === "transfer";     // the Transfer view is one page, with no side panel
  el.toggles.hidden = view !== "map";
  el.courseInput.parentElement.hidden = view !== "map";
  el.top.classList.remove("compact");      // a new view starts at its top, with the full header
  if (view === "plan") {
    openPlan(shared);
  } else if (view === "transfer") {
    openTransfer();
  } else if (!selected) {
    showMajorSummary();
  }
  if (typeof placeViewPill === "function") placeViewPill();     // motion.js
}

// A message at the top of the front page, in place of the welcome text.
// (#notice is role="alert": shown first, then filled, so it is read out.)
function showNotice(html) {
  el.notice.hidden = false;
  el.notice.innerHTML = html;
  el.welcome.hidden = true;
  el.empty.hidden = false;
  el.empty.scrollTop = 0;
}

// Back to the front page: no map, the welcome text and the lists.
function showHome() {
  loading += 1;           // any load still in progress is no longer wanted
  if (typeof endSkeleton === "function") endSkeleton();     // motion.js
  giveSlotsPrograms();    // plan-requirements.js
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
  document.body.dataset.view = "home";
  el.views.hidden = true;
  el.mapArea.hidden = false;
  el.planArea.hidden = true;
  el.transferArea.hidden = true;
  el.toggles.hidden = true;             // nothing to show or hide until a program is open
  el.courseInput.parentElement.hidden = false;
  el.courseInput.disabled = false;      // course search works from the front page too
  el.footerCatalog.textContent = "Built from the " + (dataDates.catalogYear ? dataDates.catalogYear + " " : "") +
    campusDetails().catalog + builtWords() + ".";
  document.title = SITE_NAME + " · " + campusById(CAMPUS).name;
  el.panel.hidden = true;           // nothing to show until a map is open
  el.top.classList.remove("compact");
  closeSheet();
  if (typeof fillSaved === "function") fillSaved();     // saved.js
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
    only.major.programs = [{ id: entries[0].id, name: labels[0], label: labels[0], source: only.major.source,
                             stem: stem(entries[0].file), first: 0 }];
    for (const node of only.nodes) node.programs = node.in_major ? [labels[0]] : [];
    return only;
  }
  const strength = { prerequisite: 0, elective: 1, choice: 2, required: 3 };
  const byId = {};
  const sections = [];
  const firsts = [];       // where each program's sections start (plan-requirements.js, slotKey)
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
    firsts.push(sections.length);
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
      programs: entries.map((e, i) => ({ id: e.id, name: labels[i], label: labels[i], source: graphs[i].major.source,
                                         stem: stem(e.file), first: firsts[i], limits: graphs[i].major.limits || [] })),
    },
    nodes: nodes,
    pools: pools,
    same_as: Object.assign({}, ...graphs.map(g => g.same_as || {})),
    pool_units: Object.assign({}, ...graphs.map(g => g.pool_units || {})),
    one_credit: graphs.flatMap(g => g.one_credit || []),
    repeats: graphs.flatMap(g => g.repeats || []),
    stats: { courses_in_major: nodes.filter(n => n.in_major).length },
  };
}

// The programs on the map, as names with an × to take each one off.
function showChosen() {
  el.chosen.innerHTML = currentPrograms.map(p =>
    '<span class="chosen-item">' + (typeof heartHtml === "function" ? heartHtml(p) : "") + escapeHtml(displayName(p.name)) +
    ' <button type="button" class="remove" data-remove="' + escapeHtml(p.id) + '" aria-label="Remove ' +
    escapeHtml(displayName(p.name)) + '">×</button></span>').join('<span class="plus">+</span>');
  const program = campusDetails().program;
  el.majorInput.placeholder = currentPrograms.length ? "Add another " + program + "…" : "Choose a " + program + "…";
}

// Load the programs' graphs, put them together and draw the map.
// Returns false if they didn't load.
async function loadPrograms(programs) {
  const ticket = ++loading;
  onItsWay = ticket;
  el.majorInput.blur();
  let loaded;
  try {
    loaded = await Promise.all(programs.map(fetchMajor));
  } catch (error) {
    if (ticket !== loading) return false;
    showHome();
    showNotice("<h2>" + escapeHtml(programs.map(p => displayName(p.name)).join(" + ")) + " didn't load</h2>" +
               '<p>Check your internet connection, then <button type="button" class="text-button">try again</button>.</p>');
    // (Its link in the list can't: the address already names it, so nothing would change.)
    el.notice.querySelector("button").addEventListener("click", function () { loadFromHash().then(focusNewView); });
    return false;
  }
  // (General education, ge.js: loaded once per campus, before the plan needs it.)
  // (Past grades, past-grades.js: the same, for campuses that have them.)
  await Promise.all([typeof loadGe === "function" ? loadGe() : null,
                     typeof loadPastGrades === "function" ? loadPastGrades() : null]);
  if (ticket !== loading) return false;     // another program was picked meanwhile
  onItsWay = 0;
  giveSlotsPrograms();     // plan-requirements.js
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

/*
  After a link changes what's on the page (a program from the front page's
  lists, a campus, the Map/Plan/Transfer links), the link that had focus is
  often gone, and keyboard focus falls to the top of the page. Then focus
  goes to the new view's heading, so a keyboard or screen reader user
  starts there.
*/
function focusNewView() {
  const active = document.activeElement;
  if (active && active !== document.body && document.contains(active) && active.offsetParent !== null) return;
  focusViewHeading();
}

// The heading at the top of what's on screen now (also the skip link's
// target, access.js).
function focusViewHeading() {
  const heading = document.body.classList.contains("choosing-campus") ? document.querySelector("#campus-screen .campus-heading")
                : !currentPrograms.length ? document.getElementById(el.notice.hidden ? "welcome-title" : "notice")
                : currentView === "plan" ? document.getElementById("plan-heading")
                : currentView === "transfer" ? el.transferArea.querySelector("h2")
                : document.getElementById("map-heading");
  if (!heading) return;
  if (!heading.hasAttribute("tabindex")) heading.setAttribute("tabindex", "-1");
  heading.focus({ preventScroll: true });
}

// Kept here, not in map-marks.js: `taken` is read from storage while this
// file loads, before map-marks.js exists.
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

