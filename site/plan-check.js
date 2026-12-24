/*
  plan-check.js: "Check these yourself", at the top of the requirements when
  every course the program asks for is planned or done.

  The plan counts courses. It can't check what the catalog gives only in
  words ("a C or better in each", "at most two from outside the
  department"), so a full plan can still miss something. Each of those
  notes shows under its own requirement too (req-notes.js); here they are
  together, at the moment a student might think nothing is left.

  Left out: optional parts, and choices the plan doesn't use (the note on
  Track B, when Track A is planned).
*/

// Whether the plan counts anything in this program. (A few have all their
// requirements in words, so nothing is ever missing.) Call inside withAllocation().
function countsAnything() {
  return graph.major.sections.some((section, i) => !section.optional && progress(section.requirement, "s" + i).need > 0);
}

// Whether a note on this requirement is about this plan. `list` is the
// requirement it's in, and `key` its place (as in progress()).
function usedInPlan(node, key, list) {
  if (node.optional) return false;
  if (!list || list.type === "all") return true;
  if (list.type === "units") {
    const counted = activeAllocation[key.slice(0, key.lastIndexOf("."))] || [];
    return node.type === "text" || coursesInRequirement(node).some(code => counted.includes(code));
  }
  if (node.type === "text") {
    // In a "one of these", words are one more option ("or pass the exam"):
    // another one is taken. Unless they limit the choice.
    const words = node.text || node.description || node.label || "";
    return list.count > 1 || list.items.length === 1 || /\b(must|only|cannot|maximum|no more)\b|^and\b/i.test(words);
  }
  const p = progress(node, key);
  return p.need > 0 && p.have >= p.need;
}

// A note without what isn't a rule: the lines this site adds about more
// courses and exams (choices), and a bare heading.
function onlyRules(text) {
  const rules = text.replace(/^The catalog also lists .*$/m, "").replace(/^Exam scores the catalog lists here:(\n- .*)*/m, "")
                    .replace(/\n{2,}/g, "\n").trim();
  return /^(General Guidelines|\W*)$/.test(rules) ? "" : rules;
}

// Everything to check, by section: [{ title, notes: [{ text, key, page }] }].
// Call inside withAllocation().
function notesToCheck() {
  const groups = [];
  graph.major.sections.forEach(function (section, i) {
    if (section.optional || section.requirement.optional) return;
    const notes = [];
    for (const [text, note] of sectionNotes(section, "s" + i, usedInPlan)) {
      const rule = onlyRules(text);
      if (rule) notes.push({ text: noteName(Array.from(note.names), rule) + rule, key: "check " + note.key, page: catalogPage(note.key) });
    }
    if (notes.length) groups.push({ title: readable(section.name), notes: notes });
  });
  const whole = graph.major.narrative.map(function (words, i) {
    // (With two programs open, each begins with its program's name.)
    const program = graph.major.programs.find(p => words.startsWith(p.label + ": "));
    return { text: noteLines(words, {}).join("\n"), key: "check program " + i, page: (program || graph.major).source };
  }).filter(note => note.text);
  if (whole.length) groups.push({ title: graph.major.programs.length > 1 ? "For each whole program" : "For the whole program", notes: whole });
  return groups;
}

function countNotes(groups) {
  return groups.reduce((sum, group) => sum + group.notes.length, 0);
}

// The list as a fold of its own: opening a requirement leaves it open, to
// compare the two. "" while a course is missing.
let checkOpen = true;      // until the reader closes it

function checkHtml() {
  if (!sectionsPlanned() || !countsAnything()) return "";
  const groups = notesToCheck();
  if (!groups.length) return "";
  return '<details class="req-check"' + (checkOpen ? " open" : "") + "><summary><h3>Check these yourself " +
         '<span class="req-progress">' + howMany(countNotes(groups), "note") + "</span></h3></summary>" +
         '<p class="note">Every course requirement is planned or done. The plan can\'t check what the catalog gives only in words, so read these notes yourself.</p>' +
         groups.map(group => "<h4>" + escapeHtml(group.title) + "</h4>" +
                             group.notes.map(note => foldedNoteHtml(note.text, note.key, note.page)).join("")).join("") + "</details>";
}

planEl.reqs.addEventListener("toggle", function (event) {
  if (event.target.classList.contains("req-check")) checkOpen = event.target.open;
}, true);

// The end of Auto-fill's message when nothing is left to plan: that it's
// done, the campus's own cheer (campus.js), and how many notes to read.
function finishedPlan() {
  return withAllocation(function () {
    if (!sectionsPlanned()) return { words: "", notes: 0 };
    if (!countsAnything()) {
      return { words: " The plan can't count this program's requirements: the catalog gives them only in words, so read them yourself.", notes: 0 };
    }
    const notes = countNotes(notesToCheck());
    return { words: (campusCheer() ? " Every requirement is planned. " + campusCheer() : "") +
                    (notes ? " The catalog also has " + howMany(notes, "note") + " that the plan can't check." : ""), notes: notes };
  });
}

// After that message: a button that goes to the notes. On a phone they're
// far down, and on a small window the requirements are folded away.
function offerCheck(notes) {
  checkOpen = true;
  planEl.message.insertAdjacentHTML("beforeend", ' <button type="button" class="text-button" data-plan-check>' +
                                    (notes === 1 ? "Read it" : "Read them") + "</button>");
}

function showCheck() {
  checkOpen = true;
  if (!isPhone() && !reqsOpen) {
    reqsOpen = true;
    reqsChosen = true;
    syncReqs();      // plan-grid.js
  }
  drawRequirements();
  // (Gone if the plan changed since the message: then the requirements.)
  const target = planEl.reqs.querySelector(".req-check > summary") || planEl.reqs;
  target.focus({ preventScroll: true });
  scrollReqsTo(target);
}
