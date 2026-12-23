/*
  past-grades.js: past grades per course and per instructor.

  Data: site/data/<campus>/past-grades.json (pipeline/build_past_grades.py),
  for campuses with CAMPUS_DETAILS.<c>.pastGrades: UCSB (Daily Nexus data
  from Public Records Act requests) and Irvine (Anteater API).
    courses: { code: [n, gpa, [A, B, C, D, F], last, [[instructor, n, gpa, last], ...]] }
    (last: an index into "terms")

  Two places use it:
  - the course panel, on the map and in the plan: average GPA, a bar of the
    letter grades, and a folded table of recent instructors;
  - pick lists (a "choose one" slot, a GE slot or area): each course shows
    its average, and the list can be sorted by it.

  The numbers come with no "easy" or "hard" words: a low average can mean
  strict grading as much as a hard course.
*/

let pastGradesData = null;   // { campus, promise, data }

function hasPastGrades() {
  return Boolean((CAMPUS_DETAILS[CAMPUS] || {}).pastGrades);
}

function loadPastGrades() {
  if (!hasPastGrades()) return Promise.resolve(null);
  if (!pastGradesData || pastGradesData.campus !== CAMPUS) {
    const entry = { campus: CAMPUS, data: null };
    entry.promise = (window.EMBEDDED
      ? Promise.resolve(window.EMBEDDED.pastGrades || null)
      : fetch(dataUrl("past-grades.json")).then(r => r.ok ? r.json() : null)
          .catch(() => { pastGradesData = null; return null; }))     // it didn't load: the next program tries again
      .then(data => {
        entry.data = data;
        fillAboutPastGrades(data);
        return data;
      });
    pastGradesData = entry;
  }
  return pastGradesData.promise;
}

// The About box names the source, for campuses that have past grades.
function fillAboutPastGrades(data) {
  const line = document.getElementById("about-past-grades");
  if (!line) return;
  line.hidden = !data;
  if (data) {
    line.innerHTML = 'Past grades come from <a href="' + escapeHtml(data.url) + '" target="_blank" rel="noopener">' +
                     escapeHtml(data.source) + "</a>: letter grades from " + escapeHtml(data.from) + " to " + escapeHtml(data.to) +
                     ". Classes with fewer than 10 letter grades are left out.";
  }
}

function pastGradesReady() {
  return pastGradesData && pastGradesData.campus === CAMPUS && pastGradesData.data ? pastGradesData.data : null;
}

// The entry for a course, or null.
function pastGrades(code) {
  const data = pastGradesReady();
  if (!data) return null;
  const row = data.courses[code];
  if (!row) return null;
  return {
    n: row[0], gpa: row[1], letters: row[2], last: data.terms[row[3]],
    instructors: row[4].map(p => ({ name: p[0], n: p[1], gpa: p[2], last: data.terms[p[3]] })),
  };
}

function gpaText(gpa) {
  return gpa.toFixed(2);
}

// The section in a course panel ("" where the campus has no data).
function pastGradesHtml(code) {
  const data = pastGradesReady();
  if (!data) return "";
  let html = '<section class="past-grades"><h3>Past grades</h3>';
  const entry = pastGrades(code);
  if (!entry) {
    return html + '<p class="note">No letter grades for this course from ' + escapeHtml(data.from) + " to " +
           escapeHtml(data.to) + " (or fewer than 10).</p></section>";
  }
  const shares = entry.letters.map(count => Math.round(100 * count / entry.n));
  const words = "ABCDF".split("").map((letter, i) => letter + " " + shares[i] + "%");
  html += '<p class="facts">Average GPA <strong class="past-gpa">' + gpaText(entry.gpa) + "</strong>, " +
          entry.n.toLocaleString("en-US") + " letter grades, " + escapeHtml(data.from) + " to " + escapeHtml(entry.last) + "</p>";
  html += '<div class="grade-bar" role="img" aria-label="' + escapeHtml(words.join(", ")) + '">' +
          "ABCDF".split("").map((letter, i) => entry.letters[i]
            ? '<span class="grade-' + letter.toLowerCase() + '" style="width:' + (100 * entry.letters[i] / entry.n).toFixed(1) + '%"></span>'
            : "").join("") + "</div>";
  html += '<p class="grade-legend note">' + words.join(", ") + "</p>";
  if (entry.instructors.length) {
    html += '<details class="grade-people"><summary>By instructor (' + entry.instructors.length + ")</summary>" +
            '<table class="grade-table"><thead><tr><th scope="col">Instructor</th><th scope="col">Last taught</th>' +
            '<th scope="col">Grades</th><th scope="col">Avg GPA</th></tr></thead><tbody>' +
            entry.instructors.map(p => "<tr><td>" + escapeHtml(p.name) + "</td><td>" + escapeHtml(p.last) + "</td><td>" +
              p.n.toLocaleString("en-US") + "</td><td>" + gpaText(p.gpa) + "</td></tr>").join("") +
            "</tbody></table></details>";
  }
  html += '<p class="note">From <a href="' + escapeHtml(data.url) + '" target="_blank" rel="noopener">' + escapeHtml(data.source) +
          "</a>. A low average can mean strict grading as much as a hard course. Classes with fewer than 10 letter grades " +
          "are left out; a class with two instructors counts for each.</p></section>";
  return html;
}

// ---------------------------------------------------------------------------
// Pick lists: each course's average, and a sort by it
// ---------------------------------------------------------------------------

// Called by setPanel (map-panel.js) after the panel's HTML changes.
function addPastGradesToPickLists(root) {
  const data = pastGradesReady();
  if (!data) return;
  for (const list of root.querySelectorAll("ul.pick-list")) {
    if (list.dataset.gradesAdded) continue;
    list.dataset.gradesAdded = "1";
    let any = false;
    Array.from(list.children).forEach((item, index) => {
      item.dataset.order = index;
      const button = item.querySelector("button[data-plan-fill], button[data-ge-add]");
      const entry = button && pastGrades(button.dataset.planFill || button.dataset.geAdd);
      if (!entry) return;
      any = true;
      item.dataset.gpa = entry.gpa;
      item.insertAdjacentHTML("beforeend", ' <span class="avg-gpa" title="Average GPA, ' + escapeHtml(data.from) + " to " +
                              escapeHtml(data.to) + '">avg GPA ' + gpaText(entry.gpa) + "</span>");
    });
    if (any && list.children.length > 1) {
      list.insertAdjacentHTML("beforebegin", '<p class="pick-sort">Sort by ' +
        '<button type="button" class="text-button" data-pick-sort="order" aria-pressed="true">list order</button> ' +
        '<button type="button" class="text-button" data-pick-sort="gpa" aria-pressed="false">highest average GPA</button></p>');
    }
  }
}

el.panelBody.addEventListener("click", function (event) {
  const button = event.target.closest("button[data-pick-sort]");
  if (!button) return;
  const list = button.parentElement.nextElementSibling;
  if (!list || !list.matches("ul.pick-list")) return;
  const byGpa = button.dataset.pickSort === "gpa";
  const items = Array.from(list.children);
  items.sort((a, b) => byGpa
    ? (Number(b.dataset.gpa || -1) - Number(a.dataset.gpa || -1)) || (a.dataset.order - b.dataset.order)
    : a.dataset.order - b.dataset.order);
  for (const item of items) list.appendChild(item);
  for (const other of button.parentElement.querySelectorAll("button[data-pick-sort]")) {
    other.setAttribute("aria-pressed", String(other === button));
  }
});
