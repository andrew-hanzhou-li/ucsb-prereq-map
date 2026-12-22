/*
  campus.js: which UC campus this page shows, and everything that depends
  on it: where its data is, where its saved marks and plans are kept, and
  the campus screen ("Choose your university").

  Loaded before every other script, so they can all use CAMPUS.

  Addresses start with the campus:
    #ucsb/economics-ba                 a map
    #ucsb/plan/economics-ba            a plan
    #campus                            the campus screen
  An address with no campus in front (#economics-ba) is a link from before
  campuses were added: those were all UCSB, so it opens as UCSB.

  CAMPUS is fixed for the life of the page. Opening another campus reloads
  the page, so no data, marks or plan from one campus can mix with another's.
*/

// The site's name. A placeholder until Andrew picks one; it's also written
// in index.html and 404.html.
const SITE_NAME = "Stepwise";

// The line under the name. Planning comes first: the map shows the order,
// the plan puts it into quarters (or semesters) you can actually take.
function siteLine(campus) {
  const term = campus && campus.terms === "Semesters" ? "semester" : campus ? "quarter" : "term";
  return "Plan your degree " + term + " by " + term + ", in the order your courses unlock.";
}

// UC's own order. "ready": its data is on the site. "next": being built
// (hasData: its data is on the site, for the preview). "later": not started.
const CAMPUSES = [
  { id: "ucb", name: "UC Berkeley", short: "Berkeley", terms: "Semesters", status: "ready", hasData: true },
  { id: "ucd", name: "UC Davis", short: "Davis", terms: "Quarters", status: "ready", hasData: true },
  { id: "uci", name: "UC Irvine", short: "Irvine", terms: "Quarters", status: "ready", hasData: true },
  { id: "ucla", name: "UCLA", short: "Los Angeles", terms: "Quarters", status: "ready", hasData: true },
  { id: "ucm", name: "UC Merced", short: "Merced", terms: "Semesters", status: "ready", hasData: true },
  { id: "ucr", name: "UC Riverside", short: "Riverside", terms: "Quarters", status: "ready", hasData: true },
  { id: "ucsd", name: "UC San Diego", short: "San Diego", terms: "Quarters", status: "ready", hasData: true },
  { id: "ucsb", name: "UC Santa Barbara", short: "Santa Barbara", terms: "Quarters", status: "ready" },
  { id: "ucsc", name: "UC Santa Cruz", short: "Santa Cruz", terms: "Quarters", status: "ready", hasData: true },
];

// What differs between campuses in the site's words and links.
//   catalog       the catalog's name, as the footer and links say it
//   courseUrl     a course's catalog page from its code, when the catalog has
//                 one page per course; otherwise the data gives each course's
//                 own address (UCSD: one page per department)
//   program(s)    what a student picks: UCSB has majors and minors; UCSD has
//                 majors, plus a course map for each department
//   examples      [address, name] for the front page's "For example"
//   transcript    the student record the transcript reader understands (none: no reader):
//                 system and document name, a sample for the paste box, `format`
//                 (transcript.js, STOP_LINES: the layout) and `columns` (2, or "auto"
//                 to tell from each PDF page)
//   about         the About box's course key, all real courses of this campus:
//                 [needed and unlocked by it (a calculus pair), from another
//                 department (intro psychology), an option beside "needed" in
//                 a "one of", taken and next (an intro programming or writing
//                 pair), not offered now (null: none to show)]
//   degree        units a bachelor's degree needs, and how many upper-division
//                 (null: no campus-wide number, or not confirmed); from each
//                 campus's catalog or registrar (docs/PLAN-all-uc.md, "Graduation units")
//   abbr          the campus's short name in sentences (default: CAMPUS in capitals)
//   unitWord      what the catalog calls units (default "units")
//   pastGrades    true: site/data/<c>/past-grades.json has past grades per
//                 course and instructor (pipeline/build_past_grades.py)
//   termCap       the most units a new plan puts in one term (16 when not given;
//                 Santa Cruz's courses are 5 credits, and 19 is its usual limit)
const CAMPUS_DETAILS = {
  ucsb: {
    degree: { units: 180, upper: 60, upperNote: "College of Letters and Science" },
    about: ["MATH 2A", "MATH 2B", "PSY 1", "MATH 3A", "CMPSC 8", "CMPSC 9", "ECON 141"],
    catalog: "UCSB General Catalog", catalogHome: "https://catalog.ucsb.edu/",
    courseUrl: code => "https://catalog.ucsb.edu/courses/" + encodeURIComponent(code),
    program: "major or minor", programs: "majors and minors", apChart: true, exampleCourse: "CMPSC 40", pastGrades: true,
    transcript: { system: "GOLD", name: "transcript from GOLD", sample: "Fall 2025\nCMPSC 16  PROBLEM SOLVING I  4.0  A-\n…" },
    examples: [["economics-ba", "Economics (B.A.)"], ["statistics-and-data-science-bs", "Statistics and Data Science (B.S.)"],
               ["computer-engineering-bs", "Computer Engineering (B.S.)"]],
  },
  ucsd: {
    degree: { units: 180, upper: 60 },
    about: ["MATH 20A", "MATH 20B", "PSYC 1", "MATH 10A", "CSE 11", "CSE 12", "ECON 155"],
    catalog: "UC San Diego General Catalog", catalogHome: "https://catalog.ucsd.edu/",
    courseUrl: null,
    program: "major or department", programs: "majors and departments", apChart: true, exampleCourse: "CSE 12",
    transcript: { system: "TritonLink", name: "Academic History from TritonLink",
                  sample: "Term: Fall Qtr 2025\nCSE  12  Basic Data Struct & OO Design  4.00  A-  14.80\n…" },
    examples: [["computer-science-bs", "Computer Science (B.S.)"], ["mathematics-bs", "Mathematics (B.S.)"],
               ["general-biology-bs", "General Biology (B.S.)"]],
  },
  ucla: {
    degree: { units: 180, upper: 60 },
    about: ["MATH 31A", "MATH 31B", "PSYCH 10", "MATH 3A", "COM SCI 31", "COM SCI 32", "ECON 122"],
    catalog: "UCLA General Catalog", catalogHome: "https://catalog.registrar.ucla.edu/",
    courseUrl: null,
    program: "major", programs: "majors", apChart: true, exampleCourse: "COM SCI 31",
    examples: [["computer-science-bs", "Computer Science (B.S.)"], ["economics-ba", "Economics (B.A.)"],
               ["psychology-ba", "Psychology (B.A.)"]],
    transcript: { system: "MyUCLA", name: "transcript from MyUCLA", format: "ucla", columns: 2,
                  sample: "fall quarter 2025\nINTRO COMPUTER SCI I   COM SCI 31   4.0  16.0  A\n…" },
  },
  ucb: {
    degree: { units: 120, upper: 36, upperNote: "College of Letters and Science" },
    about: ["MATH 51", "MATH 52", "PSYCH 1", "MATH 10A", "COMPSCI 61A", "COMPSCI 61B", "ECON 123"],
    abbr: "Berkeley",
    catalog: "UC Berkeley Undergraduate Catalog", catalogHome: "https://undergraduate.catalog.berkeley.edu/",
    courseUrl: null,
    program: "major or minor", programs: "majors and minors", apChart: true, exampleCourse: "COMPSCI 61A",
    // CalCentral's Academic Summary (Berkeley has no unofficial transcript).
    transcript: { system: "CalCentral", name: "Academic Summary from CalCentral", format: "berkeley", columns: "auto",
                  sample: "Fall 2025\nClass  Title  Un.  Gr.  Pts.\nCOMPSCI 61A  Structure and Interpretation  4.0  A-  14.8\n…" },
    examples: [["computer-science-ba", "Computer Science (B.A.)"], ["economics-ba", "Economics (B.A.)"],
               ["data-science-ba", "Data Science (B.A.)"]],
  },
  ucd: {
    degree: { units: 180, upper: null, upperNote: "depends on your college (64 in Letters and Science)" },
    about: ["MAT 021A", "MAT 021B", "PSC 001", "MAT 017A", "ECS 036A", "ECS 036B", "ECS 015"],
    abbr: "UC Davis",
    catalog: "UC Davis General Catalog", catalogHome: "https://catalog.ucdavis.edu/",
    courseUrl: null,
    program: "major or minor", programs: "majors and minors", apChart: true, exampleCourse: "ECS 036A",
    transcript: { system: "MyUCDavis", name: "unofficial transcript from MyUCDavis", format: "davis", columns: "auto",
                  sample: "FALL QUARTER 2025\nECS  036A PROGRAMMING  A-  4.00  14.80\n…" },
    examples: [["computer-science-bs", "Computer Science (B.S.)"], ["economics-ab", "Economics (A.B.)"],
               ["psychology-ab", "Psychology (A.B.)"]],
  },
  ucsc: {
    degree: { units: 180, upper: null },
    about: ["MATH 19A", "MATH 19B", "PSYC 1", "MATH 20A", "CSE 20", "CSE 12", null],
    unitWord: "credits",
    catalog: "UC Santa Cruz General Catalog", catalogHome: "https://catalog.ucsc.edu/en/current/general-catalog/",
    courseUrl: null,
    program: "major or minor", programs: "majors and minors", apChart: true, exampleCourse: "CSE 101", termCap: 19,
    transcript: { system: "MyUCSC", name: "unofficial transcript from MyUCSC", format: "peoplesoft", columns: "auto",
                  sample: "2025 Fall Quarter\nCSE  30  Programming Abstractions  5.00  5.00  A-  18.50\n…" },
    examples: [["computer-science-b-s", "Computer Science (B.S.)"], ["economics-b-a", "Economics (B.A.)"],
               ["psychology-b-a-general-psychology-major", "Psychology (B.A.)"]],
  },
  // Riverside's catalog is one PDF: each course links to its page in it.
  ucr: {
    degree: { units: 180, upper: null },
    about: ["MATH 009A", "MATH 009B", "PSYC 001", "MATH 09HA", "CS 010A", "CS 010B", "MATH 008B"],
    catalog: "UC Riverside General Catalog",
    catalogHome: "https://documents.ucr.edu/registrar/UCR%20Catalog%202026-2027_updated.pdf",
    courseUrl: null,
    program: "major or minor", programs: "majors and minors", apChart: true, exampleCourse: "CS 010A",
    transcript: { system: "R'Web", name: "unofficial transcript from R'Web", format: "banner", columns: "auto",
                  sample: "Term: Fall Quarter 2025\nCS  010A  UG  Intro to Computer Science  A-  4.000  14.80\n…" },
    examples: [["computer-science-b-s", "Computer Science (B.S.)"], ["economics-b-a", "Economics (B.A.)"],
               ["psychology-b-a", "Psychology (B.A.)"]],
  },
  // Irvine's catalogue links each course to its search result.
  uci: {
    degree: { units: 180, upper: null },
    about: ["MATH 2A", "MATH 2B", "PSY 9", "MATH 5A", "I&C SCI 31", "I&C SCI 32", null],
    catalog: "UC Irvine General Catalogue", catalogHome: "https://catalogue.uci.edu/",
    courseUrl: null,
    program: "major or minor", programs: "majors and minors", apChart: true, exampleCourse: "I&C SCI 46", pastGrades: true,
    transcript: { system: "StudentAccess", name: "unofficial transcript from StudentAccess", format: "irvine", columns: "auto",
                  sample: "2025 Fall Quarter\nINTRO TO PROGRAMMING  I&C SCI  31  4.0  A-  14.8\n…" },
    examples: [["computer-science-b-s", "Computer Science (B.S.)"], ["economics-b-a", "Economics (B.A.)"],
               ["psychology-b-a", "Psychology (B.A.)"]],
  },
  // Merced's catalog links each course to its own page.
  ucm: {
    degree: { units: 120, upper: null },
    about: ["MATH 021", "MATH 022", "PSY 001", "MATH 011", "WRI 001", "WRI 010", "ECON 156"],
    catalog: "UC Merced General Catalog", catalogHome: "https://catalog.ucmerced.edu/",
    courseUrl: null,
    program: "major or minor", programs: "majors and minors", apChart: true, exampleCourse: "CSE 030",
    transcript: { system: "MyStudentRecord", name: "academic transcript from MyStudentRecord", format: "banner", columns: "auto",
                  sample: "Term: Fall Semester 2025\nCSE  030  Main  UG  Intro Programming  A-  4.000  14.80\n…" },
    examples: [["computer-science-and-engineering-b-s", "Computer Science and Engineering (B.S.)"],
               ["economics-b-a", "Economics (B.A.)"], ["psychology-b-a", "Psychology (B.A.)"]],
    // 18: Merced's most units in a first semester (Bobcat Advising Center);
    // its engineering majors need 17-18-unit semesters to finish in four years.
    termCap: 18,
  },
};

function campusDetails() {
  return CAMPUS_DETAILS[CAMPUS] || CAMPUS_DETAILS.ucsb;
}

// The most units a new plan puts in one term.
function defaultTermCap() {
  return campusDetails().termCap || 16;
}

// "This course in the UCSB General Catalog", linked. `url` is the course's
// own address from the data, when there is one; only https links are used.
// lastCatalog: a retired course links to the last catalog that listed it
// ("2024-25"), and says so.
function catalogLinkFor(code, url, lastCatalog) {
  const details = campusDetails();
  let href = url && /^https:\/\//.test(url) ? url : null;
  if (!href) href = details.courseUrl ? details.courseUrl(code) : details.catalogHome;
  const name = lastCatalog ? "the " + lastCatalog + " catalog (the last one that listed it)" : "the " + details.catalog;
  return '<a href="' + escapeCampusText(href) + '" target="_blank" rel="noopener">This course in ' +
         escapeCampusText(name) + "</a>";
}

const CAMPUS_SCREEN = "campus";               // the address of the campus screen
const REMEMBERED_CAMPUS_KEY = "prereq.campus";
// Every address before campuses were added was UCSB's.
const CAMPUS_OF_OLD_LINKS = "ucsb";

function campusById(id) {
  return CAMPUSES.find(c => c.id === id) || null;
}

// Preview: opening the site with "?preview" in the address also opens the
// "Coming next" campuses, to check them before they're marked ready. It's
// remembered on this device until "?preview=off".
const PREVIEW_KEY = "prereq.preview";
const PREVIEW = (function () {
  const asked = new URLSearchParams(location.search).get("preview");
  try {
    if (asked !== null) {
      if (asked === "off") localStorage.removeItem(PREVIEW_KEY);
      else localStorage.setItem(PREVIEW_KEY, "1");
    }
    return localStorage.getItem(PREVIEW_KEY) === "1";
  } catch (error) {
    return asked !== null && asked !== "off";     // storage blocked: this page only
  }
})();

function isReady(id) {
  const campus = campusById(id);
  // The one-file copy carries only UCSB's data.
  if (window.EMBEDDED) return id === "ucsb";
  if (!campus) return false;
  return campus.status === "ready" || (PREVIEW && campus.status === "next" && campus.hasData === true);
}

function decodedHash() {
  try {
    return decodeURIComponent(location.hash.slice(1));
  } catch (error) {
    return "";              // a mangled link: treat it as no address
  }
}

// "ucsb/economics-ba" -> { campus: "ucsb", rest: "economics-ba" }.
// No campus in front -> campus null, and rest is the whole address.
function splitCampus(raw) {
  const slash = raw.indexOf("/");
  const first = (slash < 0 ? raw : raw.slice(0, slash)).toLowerCase();    // "#UCSB/..." too
  if (campusById(first)) return { campus: first, rest: slash < 0 ? "" : raw.slice(slash + 1) };
  return { campus: null, rest: raw };
}

function rememberedCampus() {
  try {
    const id = localStorage.getItem(REMEMBERED_CAMPUS_KEY);
    if (isReady(id)) return id;
    // Someone who used the site before campuses were added has data under
    // the old UCSB names: they're a UCSB student.
    const oldUser = ["taken", "credit", "plan"].some(n => localStorage.getItem("ucsb-prereq-map." + n) !== null);
    return oldUser ? "ucsb" : null;
  } catch (error) {
    return null;            // storage blocked (private window): nothing remembered
  }
}

function rememberCampus(id) {
  try {
    localStorage.setItem(REMEMBERED_CAMPUS_KEY, id);
  } catch (error) {
    // Storage blocked: the campus screen shows again next time.
  }
}

/*
  Which campus the current address asks for:
    a campus id      that campus
    CAMPUS_SCREEN    the campus screen
    null             nothing chosen yet (empty address, nothing remembered)
  `current` is the campus already open, which an empty address keeps.
*/
function campusForAddress(current) {
  if (window.EMBEDDED) return "ucsb";          // the one-file copy is UCSB only
  const raw = decodedHash().replace(/\/$/, "");
  if (raw === CAMPUS_SCREEN) return CAMPUS_SCREEN;
  if (!raw) return current || rememberedCampus();
  return splitCampus(raw).campus || CAMPUS_OF_OLD_LINKS;
}

// The campus this page shows. null: the campus screen, until one is picked.
const CAMPUS = (function () {
  const wanted = campusForAddress(null);
  return wanted === CAMPUS_SCREEN ? null : wanted;
})();

// Each campus's own colors and heading typeface, from its brand guide
// (docs/PLAN-all-uc.md, "Campus themes"). Only the masthead, the rule under
// it and the "you are here" highlight take them; the map keeps its working
// red and blue. `band` is the campus's dark blue, with white text on it;
// `gold` is its gold, only ever a background behind ink. `font`: the web
// typeface the guide names (Google Fonts), for headings only; none when the
// guide names no free web font. `team`: the athletics name, shown after the
// campus name in the masthead; `cheer`: the campus's own cheer, said when
// Auto-fill plans every requirement; `teamInk`: the team name's color when
// gold text on the band would be too faint to read (under 4.5:1). (Names only: no mascot art or logos,
// because the site is unofficial.)
//   preview: ?theme=colors (no typeface), ?theme=off (the plain site)
const CAMPUS_THEMES = {
  ucb:  { band: "#002676", gold: "#FDB515", font: "Inter",         team: "Golden Bears",  cheer: "Go Bears!" },        // Berkeley Blue, California Gold
  ucd:  { band: "#022851", gold: "#FFBF00",                        team: "Aggies",        cheer: "Go Ags!" },          // Aggie Blue, Aggie Gold
  uci:  { band: "#255799", gold: "#FECC07", font: "Montserrat",    team: "Anteaters",     cheer: "Zot! Zot! Zot!" },   // UCI Blue, UCI Gold
  ucla: { band: "#2774AE", gold: "#FFD100",                        team: "Bruins",        cheer: "Go Bruins!", teamInk: "#fff" },  // UCLA Blue, UCLA Gold (gold text on this blue is too faint)
  ucm:  { band: "#002856", gold: "#DAA900",                        team: "Golden Bobcats", cheer: "Go Bobcats!" },     // Boomer Blue, Bobcat Gold
  ucr:  { band: "#003DA5", gold: "#FFB81C", font: "Oswald",        team: "Highlanders",   cheer: "Go Highlanders!" },  // UCR Blue, UCR Gold; Oswald for Rift
  ucsb: { band: "#003660", gold: "#FEBC11", font: "Nunito Sans",   team: "Gauchos",       cheer: "Ol\u00e9!" },          // Navy, Gold; Nunito Sans for Avenir
  ucsc: { band: "#003C6C", gold: "#FDC700", font: "Roboto",        team: "Banana Slugs",  cheer: "Go Slugs!" },        // Primary Blue, Primary Yellow
  ucsd: { band: "#182B49", gold: "#FFCD00", font: "Source Sans 3", team: "Tritons",       cheer: "Go Tritons!" },      // Navy, Yellow; Source Sans for Brix
};

const THEME_MODE = (function () {
  const asked = new URLSearchParams(location.search).get("theme");
  return asked === "off" || asked === "colors" ? asked : "full";
})();

function applyCampusTheme() {
  const theme = CAMPUS && CAMPUS_THEMES[CAMPUS];
  if (!theme || THEME_MODE === "off") return;
  const root = document.documentElement;
  root.dataset.campus = CAMPUS;
  root.style.setProperty("--campus", theme.band);
  root.style.setProperty("--hi", theme.gold);
  root.style.setProperty("--team", theme.teamInk || theme.gold);
  // The phone's browser bar and the tab icon in the campus's colors.
  const bar = document.querySelector('meta[name="theme-color"]');
  if (bar) bar.content = theme.band;
  const icon = document.querySelector('link[rel="icon"]');
  if (icon) {
    icon.href = "data:image/svg+xml," + encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">' +
      '<rect width="32" height="32" fill="' + theme.band + '"/>' +
      '<path d="M6 9H26M6 15H20M6 21H24" stroke="#fff" stroke-width="2"/>' +
      '<path d="M8 11C10 18 18 14 22 23" stroke="' + theme.gold + '" stroke-width="2" fill="none"/></svg>');
  }
  // The heading typeface, from the site itself (fonts/nunito-sans.woff2 for
  // "Nunito Sans"; one file holds every weight), not from Google.
  if (theme.font && THEME_MODE === "full" && !window.EMBEDDED) {
    const face = document.createElement("style");
    face.textContent = '@font-face { font-family: "' + theme.font + '"; font-weight: 600 800; font-display: swap; ' +
      "src: url(fonts/" + theme.font.toLowerCase().replace(/ /g, "-") + '.woff2) format("woff2"); }';
    document.head.appendChild(face);
    root.style.setProperty("--display", '"' + theme.font + '", var(--sans)');
  }
}

// The campus's cheer, or "" (no theme, or ?theme=off).
function campusCheer() {
  const theme = CAMPUS && CAMPUS_THEMES[CAMPUS];
  return theme && THEME_MODE !== "off" ? theme.cheer : "";
}

applyCampusTheme();

// An old link (#economics-ba) is rewritten as #ucsb/economics-ba, without
// adding a Back step, so a copied address is always the new kind. Run at
// load, and by app.js when the address changes.
function updateOldLink() {
  const raw = decodedHash();
  if (raw && raw.replace(/\/$/, "") !== CAMPUS_SCREEN && !splitCampus(raw).campus) {
    history.replaceState(null, "", "#" + CAMPUS_OF_OLD_LINKS + "/" + location.hash.slice(1));
  }
}
updateOldLink();

// Where this campus's data files are on the site.
function dataUrl(fileName) {
  return "data/" + CAMPUS + "/" + fileName;
}

// The start of every address on this campus ("#ucsb/").
function campusHash() {
  return "#" + CAMPUS + "/";
}

/*
  Where this campus's marks, credit and plan are saved in the browser.
  Before campuses were added, UCSB's were saved under "ucsb-prereq-map.*";
  they're copied to the new names the first time, and the old ones are left
  in place (an older copy of the site, like a saved one-file copy, still
  reads them).
*/
function storageKey(name) {
  return "prereq." + CAMPUS + "." + name;
}

(function copyOldUcsbData() {
  if (CAMPUS !== "ucsb") return;
  for (const name of ["taken", "credit", "plan"]) {
    try {
      const old = localStorage.getItem("ucsb-prereq-map." + name);
      if (old !== null && localStorage.getItem(storageKey(name)) === null) {
        localStorage.setItem(storageKey(name), old);
      }
    } catch (error) {
      return;               // storage blocked: nothing to copy
    }
  }
})();

// ---------------------------------------------------------------------------
// The campus screen
// ---------------------------------------------------------------------------

function escapeCampusText(text) {
  return String(text).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

// (A campus that can be picked says nothing: its name is a link. Andrew,
// 2026-12-04: no "Ready" label.)
const STATUS_TEXT = { ready: "", preview: "Preview", next: "Coming next", later: "" };

// `note`: shown above the list, e.g. when a link asked for a campus that
// isn't ready yet.
function showCampusScreen(note) {
  const screen = document.getElementById("campus-screen");
  document.body.classList.add("choosing-campus");
  document.title = SITE_NAME + " · Choose your university";
  screen.hidden = false;
  const noteBox = document.getElementById("campus-note");
  noteBox.textContent = note || "";
  noteBox.hidden = !note;
  document.getElementById("campus-list").innerHTML = CAMPUSES.map(function (campus, i) {
    const name = escapeCampusText(campus.short);
    let status = campus.status === "ready" && !isReady(campus.id) ? "later" : campus.status;   // one-file copy
    if (campus.status === "next" && isReady(campus.id)) status = "preview";
    // Only a campus that can open is a link; the rest say why they can't be picked.
    const label = isReady(campus.id)
      ? '<a class="campus-name" href="#' + campus.id + '/">' + name + "</a>"
      : '<span class="campus-name">' + name + '<span class="visually-hidden"> (not available yet)</span></span>';
    return '<li class="campus-row ' + status + (campus.id === CAMPUS ? " current" : "") + '">' +
      '<span class="campus-number" aria-hidden="true">' + (i + 1) + "</span>" + label +
      '<span class="campus-terms">' + campus.terms + "</span>" +
      '<span class="campus-status">' + STATUS_TEXT[status] + "</span></li>";
  }).join("");
}

function hideCampusScreen() {
  document.body.classList.remove("choosing-campus");
  document.getElementById("campus-screen").hidden = true;
}

/*
  "change" beside the campus name: a short list of the campuses, to go to
  another one directly (Andrew, 2026-12-05), without the front page.
  Picking one changes the address, and app.js opens that campus.
*/
function fillCampusMenu() {
  const menu = document.getElementById("campus-menu");
  menu.innerHTML = CAMPUSES.filter(campus => isReady(campus.id)).map(function (campus) {
    const here = campus.id === CAMPUS;
    return '<li' + (here ? ' class="current"' : "") + '><a href="#' + campus.id + '/"' + (here ? ' aria-current="page"' : "") + ">" +
      escapeCampusText(campus.name) + "</a></li>";
  }).join("");
}

function setCampusMenu(open) {
  const menu = document.getElementById("campus-menu");
  const button = document.getElementById("campus-change");
  if (open) fillCampusMenu();
  menu.hidden = !open;
  button.setAttribute("aria-expanded", open ? "true" : "false");
  if (open) {
    // On a phone the list moves left to stay on the screen (16px edge).
    menu.style.left = "0px";
    const over = menu.getBoundingClientRect().right - (document.documentElement.clientWidth - 16);
    if (over > 0) menu.style.left = -over + "px";
    const here = menu.querySelector("li.current a") || menu.querySelector("a");
    if (here) here.focus();
    if (typeof growFrom === "function") growFrom(menu, button);     // motion.js
  }
}

document.getElementById("campus-change").addEventListener("click", function () {
  setCampusMenu(document.getElementById("campus-menu").hidden);
});
document.getElementById("campus-menu").addEventListener("click", function (event) {
  if (event.target.closest("a")) setCampusMenu(false);       // the address change does the rest
});
// A click anywhere else, or Esc, closes it.
document.addEventListener("click", function (event) {
  if (!event.target.closest(".campus-switch")) setCampusMenu(false);
});
document.addEventListener("keydown", function (event) {
  if (event.key !== "Escape" || document.getElementById("campus-menu").hidden) return;
  setCampusMenu(false);
  document.getElementById("campus-change").focus();
});
// Up and down arrows move through the list.
document.getElementById("campus-menu").addEventListener("keydown", function (event) {
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  const links = Array.from(this.querySelectorAll("a"));
  const at = links.indexOf(document.activeElement);
  const next = links[(at + (event.key === "ArrowDown" ? 1 : links.length - 1)) % links.length];
  if (next) { event.preventDefault(); next.focus(); }
});

// Keys 1 to 9 pick a campus while the campus screen is showing.
document.addEventListener("keydown", function (event) {
  if (!document.body.classList.contains("choosing-campus")) return;
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  if (document.querySelector("dialog[open]")) return;     // typing in the About box
  if (event.target.closest && event.target.closest("input, textarea, select")) return;
  const campus = CAMPUSES[Number(event.key) - 1];
  if (/^[1-9]$/.test(event.key) && campus && isReady(campus.id)) location.hash = "#" + campus.id + "/";
});

// Offline use and "Add to Home Screen" (sw.js). Not in the one-file copy,
// which is already a file on the device, and only where browsers allow it
// (https, or this computer while testing).
if ("serviceWorker" in navigator && !window.EMBEDDED &&
    (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")) {
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("sw.js").catch(function () { /* offline use is a bonus */ });
  });
  // On a first visit the worker starts after the page has loaded its files,
  // so it hasn't kept them. Once it's running, ask for those files again (the
  // browser still has them), and the site opens offline after one visit.
  // (An observer, because some of them may still be on their way.)
  if (!navigator.serviceWorker.controller) {
    navigator.serviceWorker.addEventListener("controllerchange", function () {
      const started = performance.now();
      new PerformanceObserver(function (list) {
        for (const file of list.getEntries()) {
          if (file.startTime < started && file.name.startsWith(location.origin)) fetch(file.name).catch(() => null);
        }
      }).observe({ type: "resource", buffered: true });
    }, { once: true });
  }
}

// Andrew's chat with Claude (claude-chat.js). Loaded only on a browser that
// has set it up, or when the address has "?claude"; other visitors never
// download it, and the one-file copy leaves it out. From here on it also
// notes script errors, so a message can say what went wrong on the page.
function wantsClaudeChat() {
  if (window.EMBEDDED || location.protocol === "file:") return false;
  if (/[?&]claude\b/.test(location.search)) return true;
  try {
    return localStorage.getItem("stepwise-claude-chat") !== null;
  } catch (error) {
    return false;
  }
}

if (wantsClaudeChat()) {
  window.stepwiseErrors = [];
  const noteError = function (text) {
    window.stepwiseErrors.push(text);
    if (window.stepwiseErrors.length > 10) window.stepwiseErrors.shift();
  };
  window.addEventListener("error", function (event) {
    noteError(event.message + " (" + (event.filename || "").split("/").pop() + ":" + event.lineno + ")");
  });
  window.addEventListener("unhandledrejection", function (event) {
    noteError("Unhandled: " + (event.reason && event.reason.message ? event.reason.message : event.reason));
  });
  window.addEventListener("load", function () {
    const script = document.createElement("script");
    script.src = "claude-chat.js";
    document.body.appendChild(script);
  });
}
