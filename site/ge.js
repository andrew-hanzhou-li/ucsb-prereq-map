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
      : fetch(dataUrl("ge.json")).then(r => r.ok ? r.json() : null).catch(() => null))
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

// "ge.E+WRT" -> { general: "E", specials: ["WRT"] } (general: null when the
// slot is for a special subject alone).
function geSlotParts(key, system) {
  const parts = key.slice(3).split("+");
  const general = new Set();
  for (const group of system.groups) {
    if (group.exclusive) group.areas.forEach(a => general.add(a.key));
  }
  return { general: general.has(parts[0]) ? parts[0] : null, specials: parts.filter(p => !general.has(p)) };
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
  const parts = geSlotParts(key, system);
  return "GE: " + [parts.general].concat(parts.specials).filter(Boolean).map(k => geShortName(system, k)).join(", ");
}

// ---------------------------------------------------------------------------
// Progress
// ---------------------------------------------------------------------------

// The GE courses done or planned, done ones first.
function geCountedCourses() {
  const data = geReady();
  if (!data) return [];
  const codes = Object.keys(data.courses).filter(code => inPlanOrDone(code))
    .sort((a, b) => (isDone(b) - isDone(a)) || bySortKey(a, b));
  // (An online twin counts once: DANCEW 36 is DANCE 36.)
  const seen = new Set();
  return codes.filter(code => {
    if ([onlineTwin(code), onlineBase(code)].some(t => t && seen.has(t))) return false;
    seen.add(code);
    return true;
  });
}

/*
  Each area's progress: { key: { have, done, need, courses: [codes], slots } }.
  `have` counts courses done or planned and GE slots.
*/
function geProgress(system) {
  const result = {};
  const courses = geCountedCourses();
  const slots = (plan.electives || []).filter(isGeSlot).map(e => geSlotParts(e.key, system));
  for (const group of system.groups) {
    for (const area of group.areas) result[area.key] = { have: 0, done: 0, need: area.count, courses: [], slots: 0 };
    if (group.exclusive) {
      for (const s of slots) {
        if (s.general && result[s.general]) {
          result[s.general].have += 1;
          result[s.general].slots += 1;
        }
      }
      const keys = group.areas.map(a => a.key);
      const eligible = code => geAreasOf(code).filter(k => keys.includes(k));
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
        result[best].have += 1;
        if (isDone(code)) result[best].done += 1;
        result[best].courses.push(code);
      }
    } else {
      for (const area of group.areas) {
        const tags = geTags(area);
        const r = result[area.key];
        for (const code of courses) {
          if (geAreasOf(code).some(k => tags.includes(k))) {
            r.have += 1;
            if (isDone(code)) r.done += 1;
            r.courses.push(code);
          }
        }
        for (const s of slots) {
          if ((s.general && tags.includes(s.general)) || s.specials.some(k => k === area.key || tags.includes(k))) {
            r.have += 1;
            r.slots += 1;
          }
        }
      }
    }
  }
  return result;
}

function geTotals(system, progressByArea) {
  let have = 0, done = 0, need = 0;
  for (const group of system.groups) {
    for (const area of group.areas) {
      const p = progressByArea[area.key];
      have += Math.min(p.have, p.need);
      done += Math.min(p.done, p.need);
      need += p.need;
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

// GE courses that fit a slot or area, not yet done or planned, by code.
function geChoices(general, specials, system) {
  const data = geReady();
  const specialTags = specials.map(k => {
    const area = geAreaByKey(system, k);
    return area ? geTags(area) : [k];
  });
  return Object.keys(data.courses).filter(code => {
    const areas = data.courses[code][0];
    if (general && !areas.includes(general)) return false;
    if (!specialTags.every(tags => areas.some(k => tags.includes(k)))) return false;
    return !inPlanOrDone(code);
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
  if (!system) return '<p class="note">The GE course list is still loading.</p>';
  const parts = geSlotParts(slot.key, system);
  return "<p>Choose a course that counts for " + escapeHtml([parts.general].concat(parts.specials).filter(Boolean)
           .map(k => geShortName(system, k)).join(" and ")) + ":</p>" +
         geChoiceList(geChoices(parts.general, parts.specials, system), "data-plan-fill");
}

// The panel for an area still short ("choose" in the fold).
function showGeArea(key) {
  const system = geSystem();
  const area = geAreaByKey(system, key);
  if (!area) return;
  planSelected = null;
  const general = system.groups.some(g => g.exclusive && g.areas.includes(area));
  let html = '<div class="panel-nav"><button type="button" class="nav-button" data-plan-close>close</button></div>';
  html += "<h2>" + escapeHtml(area.name) + "</h2>";
  if (area.note) html += '<p class="note">' + escapeHtml(area.note) + "</p>";
  html += "<p>Add a course to the plan: it goes in the first " + TERM_WORD + " with room.</p>";
  html += geChoiceList(geChoices(general ? key : null, general ? [] : [key], system), "data-ge-add");
  setPanel(html, area.name);
  openSheet();
}

// ---------------------------------------------------------------------------
// Auto-fill
// ---------------------------------------------------------------------------

/*
  GE slots for every area still short, after the major is planned. A special
  subject rides on a general-area slot when a course has both (a writing
  course in Area E), so the plan doesn't take more courses than it needs.
  Returns how many slots were added, and how many didn't fit.
*/
function planGeSlots() {
  const data = geReady();
  if (!data || plan.firstYear === 3 || (plan.ge && plan.ge.off) || onlyDepartmentMaps()) return { added: 0, left: 0 };
  const system = geSystem();
  const p = geProgress(system);
  const pending = [];
  for (const group of system.groups) {
    if (!group.exclusive) continue;
    for (const area of group.areas) {
      for (let i = p[area.key].have; i < area.count; i++) pending.push({ general: area.key, specials: [], covers: new Set() });
    }
  }
  for (const group of system.groups) {
    if (group.exclusive) continue;
    for (const area of group.areas) {
      const tags = geTags(area);
      for (let i = p[area.key].have; i < area.count; i++) {
        // A slot that counts already (an Area A1 slot is a writing course), else one
        // that can take a course with both, else a slot of its own.
        let slot = pending.find(s => !s.covers.has(area.key) && tags.includes(s.general));
        if (!slot) {
          slot = pending.filter(s => !s.covers.has(area.key) && s.general &&
                                     geChoices(s.general, s.specials.concat([area.key]), system).length)
            .sort((a, b) => a.specials.length - b.specials.length)[0];
          if (slot) slot.specials.push(area.key);
        }
        if (!slot) {
          slot = { general: null, specials: [area.key], covers: new Set() };
          pending.push(slot);
        }
        slot.covers.add(area.key);
      }
    }
  }
  let added = 0;
  let after = -1;          // (Area A2 comes after A1.)
  for (const s of pending) {
    const writing = /^A\d/.test(s.general || "");
    const slot = addGeSlot("ge." + [s.general].concat(s.specials).filter(Boolean).join("+"), writing, after);
    if (slot) {
      added += 1;
      if (writing) after = slotIndex(slot);
    }
  }
  return { added: added, left: pending.length - added };
}

// A GE slot goes in the regular term with the fewest units (the earliest of
// those that tie), from the first open term on; a writing slot (Area A) in
// the first term with room, after `after`. No year is added for it.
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
