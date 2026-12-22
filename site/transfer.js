/*
  transfer.js: the Transfer view, for a community college student who
  plans to transfer to this UC.

  On one page:
    1. Your community college. Choosing it adds two years at that college
       before the UC years in the Plan (planner.js: planStartYear(),
       atCollege()). Lower-division courses can go in those years; each
       stands for the college course that counts as it.
    2. The lower-division courses this program needs, in prerequisite
       order, with what's done, planned and where.
    3. What the UC asks of transfer applicants, with links.

  ASSIST.org holds the official agreements (which college course counts as
  which UC course). Its terms of use don't allow a site to copy them, so
  this page never reads ASSIST: the student looks up their agreement there
  and enters what counts here (as college credit, credit.js), or plans it.
*/

const transferEl = {
  area: document.getElementById("transfer-area"),
};

// This campus's name ("UC Davis", "UCLA").
function campusName() {
  const here = CAMPUSES.find(c => c.id === CAMPUS);
  return here ? here.name : CAMPUS.toUpperCase();
}

// A message at the top of the page, kept across redraws until the next one.
let transferMessage = "";
function transferSay(text) {
  transferMessage = text;
  announce(text);     // read out (map-panel.js); the page is drawn again after
}

// Campuses in the Transfer Admission Guarantee (TAG) program.
const TAG_CAMPUSES = ["ucd", "uci", "ucm", "ucr", "ucsb", "ucsc"];

let collegeNames = null;          // a promise of the list of colleges

function loadColleges() {
  if (!collegeNames) {
    collegeNames = window.EMBEDDED
      ? Promise.resolve(window.EMBEDDED.colleges || [])
      : fetch("data/community_colleges.json").then(r => r.ok ? r.json() : []).catch(() => []);
  }
  return collegeNames;
}

function openTransfer() {
  drawTransfer();
}

// The college names in the box's list: after every redraw, once loaded.
function fillCollegeOptions() {
  loadColleges().then(function (names) {
    const list = document.getElementById("college-options");
    if (list && !list.options.length) list.innerHTML = names.map(n => '<option value="' + escapeHtml(n) + '">').join("");
  });
}

// The lower-division courses the program needs (the ones its map shows in
// steps, not electives), in prerequisite order.
function transferCourses() {
  if (!graph) return [];
  const needed = chooseShown({ electives: false, everyOutside: false, inactive: false });
  return Array.from(needed).filter(code => nodesById[code] && nodesById[code].level === "lower")
    .sort((a, b) => (nodesById[a].column - nodesById[b].column) || bySortKey(a, b));
}

// Where a course stands: done, planned at the college, planned at the UC, or not yet.
function transferState(code) {
  if (isDone(code)) return { kind: "done", text: creditFor(code) ? "✓ credit" : "✓ taken" };
  const slot = plan.placed[code];
  const when = slot ? slotName(slot) + (failedCourse(code) ? " (failed)" : "") : "";
  if (slot && atCollege(slot)) return { kind: "college", text: "at " + plan.college + ", " + when };
  if (slot) return { kind: "uc", text: "at " + campusName() + ", " + when };
  return { kind: "none", text: "" };
}

function drawTransfer() {
  if (!transferEl.area || currentView !== "transfer" || !graph) return;
  const short = campusName();
  const college = plan.college || "";
  const courses = transferCourses();
  const done = courses.filter(c => isDone(c)).length;
  const atCollegeCount = courses.filter(c => plan.placed[c] && atCollege(plan.placed[c])).length;

  let html = '<div class="transfer-page">';
  html += "<h2>Transferring to " + escapeHtml(short) + "</h2>";
  html += '<p class="transfer-message">' + escapeHtml(transferMessage) + "</p>";
  html += '<p class="lede">Plan your years at a California community college and at ' + escapeHtml(short) +
          " together. The courses below are the lower-division part of " + escapeHtml(thisProgram()) +
          ": most can be taken at a community college before you transfer.</p>";

  // 1. The college
  html += '<section class="transfer-section"><h3>1. Your community college</h3>' +
          '<form class="transfer-college" id="college-form"><label for="college-input">College</label> ' +
          '<input id="college-input" list="college-options" autocomplete="off" placeholder="Start typing a college…" value="' +
          escapeHtml(college) + '"><datalist id="college-options"></datalist> ' +
          '<button type="submit" class="main-button">' + (college ? "Change" : "Plan my years there") + "</button>" +
          (college ? ' <button type="button" class="text-button" id="college-clear">not at a college</button>' : "") +
          "</form>";
  html += college
    ? "<p>Your plan has two years at " + escapeHtml(college) + " (years 1 and 2), then " + escapeHtml(short) +
      ' from year 3. <a href="' + escapeHtml(planHashFor(currentPrograms)) + '">Open the plan</a> to move courses; Auto-fill puts ' +
      "lower-division courses in your college years first.</p>"
    : '<p class="note">Choose your college to add your years there to the plan. Already transferred, or not planning ' +
      'your college years? Mark the courses you took below, or tick "transfer student" in the Plan.</p>';
  html += "</section>";

  // 2. The courses
  html += '<section class="transfer-section"><h3>2. Lower-division courses for ' + escapeHtml(thisProgram()) + "</h3>";
  if (!courses.length) {
    html += "<p>This program lists no lower-division courses.</p>";
  } else {
    html += "<p>" + courses.length + " courses" + (done ? "; " + done + " done" : "") +
            (atCollegeCount ? "; " + atCollegeCount + " planned at " + escapeHtml(college) : "") + ". " +
            'For each one, find the course at your college that counts as it in your college\'s agreement with ' +
            escapeHtml(short) + ' on <a href="https://assist.org/" target="_blank" rel="noopener">ASSIST.org</a>. ' +
            "Some have no match at your college; take those at " + escapeHtml(short) + ".</p>";
    html += '<table class="transfer-table"><thead><tr><th scope="col">' + escapeHtml(short) + ' course</th>' +
            '<th scope="col">Where it stands</th><th scope="col"><span class="visually-hidden">Actions</span></th></tr></thead><tbody>';
    for (const code of courses) {
      const node = nodesById[code];
      const state = transferState(code);
      const choice = node.role === "choice" ? ' <span class="note">(one of a choice)</span>' : "";
      const outside = node.in_major ? "" : ' <span class="note">(needed first)</span>';
      let actions = "";
      if (state.kind !== "done") {
        actions += '<button type="button" class="text-button" data-transfer-took="' + escapeHtml(code) + '">I took it</button>';
        if (college && state.kind !== "college") {
          actions += ' <button type="button" class="text-button" data-transfer-plan="' + escapeHtml(code) + '">plan at college</button>';
        }
      } else if (creditFor(code) && credit.transfer.includes(code)) {
        actions += '<button type="button" class="text-button" data-transfer-untake="' + escapeHtml(code) + '">undo</button>';
      }
      html += '<tr class="state-' + state.kind + '"><th scope="row"><span class="transfer-code">' + escapeHtml(code) + "</span> " +
              '<span class="transfer-title">' + escapeHtml(node.title || "") + "</span>" + choice + outside + "</th>" +
              "<td>" + escapeHtml(state.text) + "</td><td>" + actions + "</td></tr>";
    }
    html += "</tbody></table>";
    html += '<p class="note">"I took it" counts the course as college credit (the same as in Credit), so the courses after it ' +
            "are open to you. Check each match on ASSIST: this site does not have the agreements.</p>";
  }
  html += "</section>";

  // 3. What UC asks
  html += '<section class="transfer-section"><h3>3. What the UC asks of transfer applicants</h3><ul class="transfer-facts">' +
          "<li>At least 60 semester (90 quarter) units of UC-transferable courses.</li>" +
          "<li>Seven courses: two in English composition, one in mathematics, and four more from at least two of " +
          "arts and humanities, social and behavioral sciences, and physical and biological sciences.</li>" +
          "<li>A GPA of at least 2.4 in UC-transferable courses (2.8 for nonresidents); most majors expect more.</li>" +
          "<li>Many majors want their preparation courses done before you transfer: the list above.</li>" +
          "<li>Cal-GETC, completed at your college, covers the lower-division general education.</li>" +
          (TAG_CAMPUSES.includes(CAMPUS)
            ? "<li>" + escapeHtml(short) + " takes part in the Transfer Admission Guarantee (TAG): meet its terms and admission is guaranteed.</li>"
            : "<li>" + escapeHtml(short) + " does not take part in the Transfer Admission Guarantee (TAG).</li>") +
          "</ul>" +
          '<p class="note">Rules change: check <a href="https://admission.universityofcalifornia.edu/admission-requirements/transfer-requirements/" ' +
          'target="_blank" rel="noopener">UC transfer requirements</a> and talk to your college\'s transfer counselor.</p></section>';
  html += "</div>";
  keepFocus(transferEl.area, function () { transferEl.area.innerHTML = html; });     // map-panel.js
  fillCollegeOptions();
}

// Choose the college: two years there, before the UC years.
function setCollege(name) {
  const college = name.trim().slice(0, 80);
  if (!college) return;
  if (plan.firstYear !== 3) {
    // A four-year plan becomes a transfer plan: years 1 and 2 are now the
    // college's, so upper-division courses there go to the UC years.
    // The plan still starts the same Fall, so the first Fall at the UC
    // (startYear) is two years later.
    plan.firstYear = 3;
    plan.startYear += 2;
    plan.years = Math.max(2, plan.years - 2);
  }
  plan.college = college;
  for (const code of Object.keys(plan.placed)) {
    if (atCollege(plan.placed[code]) && !isDone(code) && placementYear(code) >= plan.firstYear) {
      delete plan.placed[code];
      placeCourse(code);
    }
  }
  transferSay("Your plan now has two years at " + college + ", then " + campusName() + ".");
  planChanged();
}

// Not at a college after all: the college years go, and what was planned
// there is taken out of the plan. Courses with a grade stay in their terms,
// so with any there, years 1 and 2 stay too, as years at the UC.
function clearCollege() {
  for (const code of Object.keys(plan.placed)) {
    if (atCollege(plan.placed[code]) && !plan.grades[code]) delete plan.placed[code];
  }
  plan.electives = (plan.electives || []).filter(e => !atCollege(e.slot));
  const graded = Object.keys(plan.placed).filter(code => atCollege(plan.placed[code]));
  if (graded.length) {
    makeFourYears(plan);     // student.js
    transferSay("Your plan is a four-year one again: " + graded.join(", ") + (graded.length === 1 ? " has a grade, so it stays" : " have grades, so they stay") + " in years 1 and 2.");
  } else {
    delete plan.college;
    transferSay("Your college years are out of the plan.");
  }
  planChanged();
}

if (transferEl.area) {
  transferEl.area.addEventListener("submit", function (event) {
    if (event.target.id !== "college-form") return;
    event.preventDefault();
    setCollege(document.getElementById("college-input").value);
  });
  transferEl.area.addEventListener("click", function (event) {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.id === "college-clear") return clearCollege();
    const took = button.dataset.transferTook;
    const planIt = button.dataset.transferPlan;
    const untake = button.dataset.transferUntake;
    if (took) {
      if (!credit.transfer.includes(took)) credit.transfer.push(took);
      delete plan.placed[took];
      creditUpdated();
    } else if (untake) {
      credit.transfer = credit.transfer.filter(c => c !== untake);
      creditUpdated();
    } else if (planIt) {
      delete plan.placed[planIt];
      const slot = earliestSlot(planIt, 0, []);
      if (slot && atCollege(slot)) {
        plan.placed[planIt] = slot;
        planChanged();
      } else {
        transferSay(planIt + " can't go in your college years: its prerequisites come later in the plan, or it's upper division.");
        placeCourse(planIt);
        planChanged();
      }
    }
  });
}
