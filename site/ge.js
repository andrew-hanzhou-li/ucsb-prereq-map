/*
  ge.js: general education (GE) requirements in the Plan.

  Each campus with GE data has data/<campus>/ge.json (pipeline/build_ge.py):
    systems   the rules: one per college or degree ("Letters and Science,
              B.A."), each with groups of areas and a count per area
    courses   { "ANTH 2": [["D", "NWC"], title, units, terms] }: the GE
              areas each course carries

  What it adds:
    - a "General education" fold in the column beside the grid, with each
      area's progress from courses done and planned (courses in the major
      count too: ANTH 2 in Anthropology is also Area D and World Cultures);
    - GE slots, which Auto-fill adds in the room the major leaves. A slot is
      an elective slot (plan.electives) whose key starts "ge.": "ge.D" is
      one Area D course, "ge.E+WRT" one Area E course that is also a
      writing course. Click a slot to choose its course from the list.

  Counting:
    - An area counts courses ("count"), or units ("units": Davis's topical
      breadth, 12 units of Arts and Humanities); a GE slot is 4 units.
    - In an "exclusive" group (UCSB's general subject areas) a course counts
      toward one area only. Courses with one area go first, then the rest,
      each to the area that still needs the most.
    - In other groups (special subjects) a course counts toward every area
      whose tags it carries.

  A transfer student (plan.firstYear 3) usually finishes lower-division GE
  at the college (Cal-GETC), so Auto-fill adds no GE slots then.

  The student's choices are in plan.ge: { system: "ls-bs", off: true }
  (off: Auto-fill leaves GE out).
*/

let geData = null;        // { campus, promise, data } for this campus's ge.json

function loadGe() {
  if (!geData || geData.campus !== CAMPUS) {
    const entry = { campus: CAMPUS, data: null };
    entry.promise = (window.EMBEDDED
      ? Promise.resolve(window.EMBEDDED.ge || null)
      : fetch(dataUrl("ge.json")).then(r => r.ok ? r.json() : null)
          .catch(() => { geData = null; return null; }))     // it didn't load: the next program tries again
      .then(data => {
        entry.data = data;
        return data;
      });
    geData = entry;
  }
  return geData.promise;
}

function geReady() {
  return geData && geData.campus === CAMPUS && geData.data ? geData.data : null;
}

// ---------------------------------------------------------------------------
// The rules that apply
// ---------------------------------------------------------------------------

// "Economics - BA" -> "BA"; "Music - BM - Cello Emphasis" -> "BM".
function degreeOf(name) {
  const parts = String(name || "").split(" - ").map(s => s.trim());
  return parts.find(p => /^(BA|BS|BFA|BM)$/.test(p)) || "";
}

// The system for the major on screen (the first program that is a major),
// unless the student chose another.
function geSystem() {
  const data = geReady();
  if (!data) return null;
  const chosen = plan.ge && data.systems.find(s => s.id === plan.ge.system);
  if (chosen) return chosen;
  const major = currentPrograms.find(p => p.kind === "major") || (graph && graph.major.kind === "major" ? graph.major : null);
  const name = major ? major.name : "";
  for (const system of data.systems) {
    const match = system.match || {};
    if ((match.name || []).some(n => name.startsWith(n))) return system;
  }
  const degree = degreeOf(name);
  return data.systems.find(s => ((s.match || {}).degree || []).includes(degree)) || data.systems[0];
}

function geTags(area) {
  return area.tags || [area.key];
}

// A course's GE areas (from ge.json), or [].
function geAreasOf(code) {
  const data = geReady();
  const row = data && data.courses[code];
  return row ? row[0] : [];
}

// Title, units and terms of a GE course outside the major, for courseInfo().
function geCourseInfo(code) {
  const data = geReady();
  const row = data && data.courses[code];
  return row ? { title: row[1], units: row[2] || "4", offered: row[3] || [] } : null;
}

// "ge.E+WRT" -> ["E", "WRT"]: the areas a slot's course counts for, at most
// one from each group where a course counts once ("exclusive").
function geSlotKeys(key) {
  return key.slice(3).split("+").filter(Boolean);
}

function isGeSlot(e) {
  return typeof e.key === "string" && e.key.startsWith("ge.");
}

function geAreaByKey(system, key) {
  for (const group of system.groups) {
    const area = group.areas.find(a => a.key === key);
    if (area) return area;
  }
  return null;
}

// "Area D" for a general area, the name for a special subject.
function geShortName(system, key) {
  const area = geAreaByKey(system, key);
  if (!area) return key;
  return area.name.split(":")[0].replace(/ \(.*\)$/, "");
}

// "GE: Area E, Writing"
function geSlotTitle(key) {
  const system = geReady() && geSystem();
  if (!system) return "GE course";
  return "GE: " + geSlotKeys(key).map(k => geShortName(system, k)).join(", ");
}

// ---------------------------------------------------------------------------
// Progress
// ---------------------------------------------------------------------------

// The GE courses done or planned, done ones first.
function geCountedCourses() {
  const data = geReady();
  if (!data) return [];
  const codes = Object.keys(data.courses).filter(countsInPlan)
    .sort((a, b) => (isDone(b) - isDone(a)) || bySortKey(a, b));
  // (An online twin counts once: DANCEW 36 is DANCE 36.)
  const seen = new Set();
  return oncePerExam(codes.filter(code => {
    if ([onlineTwin(code), onlineBase(code)].some(t => t && seen.has(t))) return false;
    seen.add(code);
    return true;
  }));
}

// Without the extra courses of an AP exam that counts as one of several
// (student.js, examSpent). An option with more GE courses goes first: of
// "11A, or 19A and 19B", the pair.
function oncePerExam(codes) {
  const choices = examChoices();
  if (!choices.length) return codes;
  const inOption = code => Math.max(0, ...choices.flat().filter(option => option.includes(code))
                                                        .map(option => option.filter(c => codes.includes(c)).length));
  const kept = [];
  for (const code of codes.slice().sort((a, b) => inOption(b) - inOption(a))) {
    if (!examSpent(code, kept, choices)) kept.push(code);
  }
  return codes.filter(code => kept.includes(code));
}

/*
  Each area's progress: { key: { have, done, need, courses: [codes], slots } }.
  `have` counts courses done or planned and GE slots.
*/
// How much a course (or a slot, code null) adds to an area: 1, or its units.
function geWeight(area, code) {
  return area.units ? (code ? unitsOf(code) : ELECTIVE_UNITS) : 1;
}

function geProgress(system) {
  const result = {};
  const courses = geCountedCourses();
  const slots = (plan.electives || []).filter(isGeSlot).map(e => geSlotKeys(e.key));
  for (const group of system.groups) {
    for (const area of group.areas) {
      result[area.key] = { have: 0, done: 0, need: area.units || area.count, units: Boolean(area.units), courses: [], slots: 0 };
    }
    if (group.exclusive) {
      for (const keys of slots) {
        const area = group.areas.find(a => keys.includes(a.key));
        if (area) {
          result[area.key].have += geWeight(area, null);
          result[area.key].slots += 1;
        }
      }
      const keys = group.areas.map(a => a.key);
      const byKey = Object.fromEntries(group.areas.map(a => [a.key, a]));
      // (An area's tags: "V" takes Va or Vb courses.)
      const eligible = code => keys.filter(k => geAreasOf(code).some(t => geTags(byKey[k]).includes(t)));
      // Courses with fewer areas first; each to the area still needing the most.
      const list = courses.filter(code => eligible(code).length)
        .sort((a, b) => eligible(a).length - eligible(b).length);
      for (const code of list) {
        let best = null;
        for (const k of eligible(code)) {
          const room = result[k].need - result[k].have;
          if (room > 0 && (!best || room > result[best].need - result[best].have)) best = k;
        }
        if (!best) continue;
        result[best].have += geWeight(byKey[best], code);
        if (isDone(code)) result[best].done += geWeight(byKey[best], code);
        result[best].courses.push(code);
      }
    } else {
      for (const area of group.areas) {
        const tags = geTags(area);
        const r = result[area.key];
        for (const code of courses) {
          if (geAreasOf(code).some(k => tags.includes(k))) {
            r.have += geWeight(area, code);
            if (isDone(code)) r.done += geWeight(area, code);
            r.courses.push(code);
          }
        }
        for (const keys of slots) {
          if (keys.some(k => k === area.key || tags.includes(k))) {
            r.have += geWeight(area, null);
            r.slots += 1;
          }
        }
      }
    }
  }
  return result;
}

// Areas met, of all areas (some count courses, some units).
function geTotals(system, progressByArea) {
  let have = 0, done = 0, need = 0;
  for (const group of system.groups) {
    for (const area of group.areas) {
      const p = progressByArea[area.key];
      if (p.have >= p.need) have += 1;
      if (p.done >= p.need) done += 1;
      need += 1;
    }
  }
  return { have: have, done: done, need: need };
}

// ---------------------------------------------------------------------------
// The fold beside the grid (an area of drawRequirementAreas)
// ---------------------------------------------------------------------------

function geArea() {
  const data = geReady();
  if (!data || onlyDepartmentMaps()) return null;
  const system = geSystem();
  const p = geProgress(system);
  let body = '<p class="ge-system"><label for="ge-system">Rules</label> <select id="ge-system">' +
             data.systems.map(s => '<option value="' + escapeHtml(s.id) + '"' + (s.id === system.id ? " selected" : "") + ">" +
                                   escapeHtml(s.name) + "</option>").join("") + "</select></p>";
  if (plan.firstYear === 3) {
    body += '<p class="note">Transfer students who finish Cal-GETC (or IGETC) at their college have most of this done. ' +
            "Check what is still needed with your college's advisors.</p>";
  }
  for (const group of system.groups) {
    body += '<h4 class="ge-group">' + escapeHtml(group.name) + "</h4><ul class=\"req-list ge-list\">";
    for (const area of group.areas) {
      const r = p[area.key];
      const shown = r.courses.map(code => '<button type="button" class="req-code" data-plan-show="' + escapeHtml(code) + '">' +
                                          escapeHtml(code) + "</button>").join(" ");
      const slotWord = r.slots ? ' <span class="note">' + r.slots + (r.slots === 1 ? " slot" : " slots") + "</span>" : "";
      const short = r.have < r.need
        ? ' <button type="button" class="text-button" data-ge-area="' + escapeHtml(area.key) + '">choose</button>' : "";
      body += '<li class="ge-area"><span class="ge-name">' + escapeHtml(area.name) + "</span> " +
              progressHtml({ have: Math.min(r.have, r.need), done: Math.min(r.done, r.need), need: r.need }) +
              (r.units && r.have < r.need ? ' <span class="note">units</span>' : "") +
              (shown ? " " + shown : "") + slotWord + short +
              (area.note ? '<span class="note ge-note">' + escapeHtml(area.note) + "</span>" : "") + "</li>";
    }
    body += "</ul>";
  }
  body += '<p class="ge-auto"><label><input type="checkbox" id="ge-autofill"' + (plan.ge && plan.ge.off ? "" : " checked") +
          "> Auto-fill adds GE slots</label></p>";
  body += '<p class="note">' + escapeHtml(data.note || "") + ' <a href="' + escapeHtml(system.source || data.source) +
          '" target="_blank" rel="noopener">The rules</a>. Check with your college\'s advisors.</p>';
  return { key: "ge", title: "General education", progress: geTotals(system, p), body: body };
}

// ---------------------------------------------------------------------------
// Choosing a course
// ---------------------------------------------------------------------------

// GE courses that count for every area in `keys`, not yet done or planned, by code.
function geChoices(keys, system) {
  const data = geReady();
  const wanted = keys.map(k => {
    const area = geAreaByKey(system, k);
    return area ? geTags(area) : [k];
  });
  return Object.keys(data.courses).filter(code => {
    const areas = data.courses[code][0];
    return wanted.every(tags => areas.some(k => tags.includes(k))) && !inPlanOrDone(code);
  }).sort(bySortKey);
}

function geChoiceList(codes, attribute) {
  const data = geReady();
  if (!codes.length) return '<p class="note">No course in the catalog fits: ask your college\'s advisors.</p>';
  return '<p><label for="ge-filter">Filter</label> <input id="ge-filter" type="search" autocomplete="off" placeholder="code or title"></p>' +
         '<ul class="pick-list ge-pick">' + codes.map(code =>
           '<li data-ge-text="' + escapeHtml((code + " " + data.courses[code][1]).toLowerCase()) + '"><button type="button" class="text-button" ' +
           attribute + '="' + escapeHtml(code) + '">' + escapeHtml(code) + "</button> " + escapeHtml(data.courses[code][1]) +
           ' <span class="note">' + escapeHtml(data.courses[code][2] || "") + "</span></li>").join("") + "</ul>";
}

// The panel for a GE slot (showElectiveSlot calls this for "ge." keys).
function geSlotHtml(slot) {
  const system = geReady() && geSystem();
  if (!system) {
    loadGe();
    return '<p class="note">The GE course list hasn\'t loaded yet. Open this slot again in a moment.</p>';
  }
  const keys = geSlotKeys(slot.key);
  return "<p>Choose a course that counts for " + escapeHtml(keys.map(k => geShortName(system, k)).join(" and ")) + ":</p>" +
         geChoiceList(geChoices(keys, system), "data-plan-fill");
}

// The panel for an area still short ("choose" in the fold).
function showGeArea(key) {
  const system = geSystem();
  const area = geAreaByKey(system, key);
  if (!area) return;
  planSelected = null;
  let html = '<div class="panel-nav"><button type="button" class="nav-button" data-plan-close>close</button></div>';
  html += "<h2>" + escapeHtml(area.name) + "</h2>";
  if (area.note) html += '<p class="note">' + escapeHtml(area.note) + "</p>";
  html += "<p>Add a course to the plan: it goes in the first " + TERM_WORD + " with room.</p>";
  html += geChoiceList(geChoices([key], system), "data-ge-add");
  setPanel(html, area.name);
  openSheet();
}

// ---------------------------------------------------------------------------
// Auto-fill
// ---------------------------------------------------------------------------

/*
  GE slots for every area still short, after the major is planned. The
  first group's areas get a slot each; an area of another group rides on
  one of those when a course has both (a writing course in Area E; at Davis
  a World Cultures course in Arts and Humanities), so the plan doesn't take
  more courses than it needs. Areas marked "early" (first-year writing) go
  in the first terms with room, in order.
  Returns how many slots were added, and how many didn't fit.
*/
function planGeSlots() {
  const data = geReady();
  if (!data || plan.firstYear === 3 || (plan.ge && plan.ge.off) || onlyDepartmentMaps()) return { added: 0, left: 0 };
  const system = geSystem();
  const p = geProgress(system);
  const primary = system.groups.find(g => g.exclusive) || system.groups[0];
  const pending = [];
  for (const area of primary.areas) {
    for (let i = 0; i < geSlotsNeeded(area, p[area.key]); i++) pending.push({ keys: [area.key], early: Boolean(area.early) });
  }
  for (const group of system.groups) {
    if (group === primary) continue;
    const groupKeys = new Set(group.areas.map(a => a.key));
    for (const area of group.areas) {
      const tags = geTags(area);
      for (let i = 0; i < geSlotsNeeded(area, p[area.key]); i++) {
        // A slot that counts already (an Area A1 slot is a writing course), else one
        // that can take a course with both, else a slot of its own.
        const free = s => !s.keys.includes(area.key) && !(s.covers || []).includes(area.key);
        let slot = group.exclusive ? null : pending.find(s => free(s) && s.keys.some(k => tags.includes(k)));
        if (!slot) {
          slot = pending.filter(s => free(s) && !(group.exclusive && s.keys.some(k => groupKeys.has(k))) &&
                                     geChoices(s.keys.concat([area.key]), system).length)
            .sort((a, b) => a.keys.length - b.keys.length)[0];
          if (slot) slot.keys.push(area.key);
        }
        if (slot) {
          slot.covers = (slot.covers || []).concat([area.key]);
        } else {
          pending.push({ keys: [area.key], early: Boolean(area.early) });
        }
      }
    }
  }
  let added = 0;
  let after = -1;          // (Area A2 comes after A1.)
  for (const s of pending) {
    const slot = addGeSlot("ge." + s.keys.join("+"), s.early, after);
    if (slot) {
      added += 1;
      if (s.early) after = slotIndex(slot);
    }
  }
  return { added: added, left: pending.length - added };
}

// Slots an area still needs: one per course, or per 4 units.
function geSlotsNeeded(area, r) {
  const short = Math.max(0, r.need - r.have);
  return area.units ? Math.ceil(short / ELECTIVE_UNITS) : short;
}

// A GE slot goes in the regular term with the fewest units (the earliest of
// those that tie), from the first open term on; an early one (first-year
// writing) in the first term with room, after `after`. No year is added for it.
// Returns the term, or null.
function addGeSlot(key, earliest, after) {
  plan.electives = plan.electives || [];
  let best = null;
  const slots = planSlots();
  for (let i = Math.max(firstOpenIndex(), (after === undefined ? -1 : after) + 1); i < slots.length; i++) {
    const s = slots[i];
    if (s.q === "U" || atCollege(s)) continue;
    const used = quarterUnits(s.id);
    if (used + ELECTIVE_UNITS > plan.cap) continue;
    if (best === null || used < quarterUnits(best.id)) best = s;
    if (earliest) break;
  }
  if (!best) return null;
  plan.electives.push({ id: "g" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), key: key, slot: best.id });
  return best.id;
}

// ---------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------

if (planEl.reqs) {
  planEl.reqs.addEventListener("change", function (event) {
    if (event.target.id === "ge-system") {
      plan.ge = Object.assign({}, plan.ge, { system: event.target.value });
      planChanged();
    } else if (event.target.id === "ge-autofill") {
      plan.ge = Object.assign({}, plan.ge, { off: !event.target.checked });
      planChanged();
    }
  });
  planEl.reqs.addEventListener("click", function (event) {
    const button = event.target.closest("button[data-ge-area]");
    if (button) showGeArea(button.dataset.geArea);
  });
}

el.panelBody.addEventListener("click", function (event) {
  const button = event.target.closest("button[data-ge-add]");
  if (!button || currentView !== "plan") return;
  const code = button.dataset.geAdd;
  const info = geCourseInfo(code);
  plan.info = plan.info || {};
  if (info) plan.info[code] = info;
  addCourse(code);
});

el.panelBody.addEventListener("input", function (event) {
  if (event.target.id !== "ge-filter") return;
  const words = event.target.value.trim().toLowerCase();
  for (const item of el.panelBody.querySelectorAll(".ge-pick li")) {
    item.hidden = Boolean(words) && !item.dataset.geText.includes(words);
  }
});
