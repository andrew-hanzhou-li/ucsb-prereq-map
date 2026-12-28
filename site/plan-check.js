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

// The programs in which the plan can't count anything: all their
// requirements are in words, so nothing ever looks missing. Call inside
// withAllocation().
function onlyInWords() {
  const sections = graph.major.sections;
  return graph.major.programs.filter(function (program, i, programs) {
    const end = i + 1 < programs.length ? programs[i + 1].first : sections.length;
    return !sections.slice(program.first, end).some((section, j) =>
      !section.optional && progress(section.requirement, "s" + (program.first + j)).need > 0);
  });
}

// Whether an option says more than its name. ("Anthropology", one of the
// subjects to choose from, is no rule.)
function saysMore(node) {
  return (textWords(node) + " " + noteText(node)).trim().split(/\s+/).length > 6 || (node.items || []).some(saysMore);
}

// Whether a note on this requirement is about this plan. `list` is the
// requirement it's in, and `key` its place (as in progress()).
function usedInPlan(node, key, list) {
  if (node.optional) return false;
  if (!list || list.type === "all") return true;
  // An elective slot can still become any course of its list.
  if (slotsOf(key.slice(0, key.lastIndexOf("."))).length && saysMore(node)) return true;
  if (list.type === "units") {
    const counted = activeAllocation[key.slice(0, key.lastIndexOf("."))] || [];
    return node.type === "text" || coursesInRequirement(node).some(code => counted.includes(code));
  }
  if (node.type === "text") {
    // In a "one of these", words are one more option ("or pass the exam"):
    // another one is taken. Unless they limit the choice.
    return list.count > 1 || list.items.length === 1 || /\b(must|only|cannot|maximum|no more)\b|^and\b/i.test(textWords(node));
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
  const words = onlyInWords();
  if (!sectionsPlanned() || words.length === graph.major.programs.length) return "";
  const groups = notesToCheck();
  if (!groups.length) return "";
  return '<details class="req-check"' + (checkOpen ? " open" : "") + "><summary><h3>Check these yourself " +
         '<span class="req-progress">' + howMany(countNotes(groups), "note") + "</span></h3></summary>" +
         '<p class="note">The plan has a course or an elective slot for everything it can count in ' + escapeHtml(graph.major.name.replace(/\.$/, "")) + "." +
         (words.length ? " In " + escapeHtml(words.map(p => p.name).join(" and ")) + " it can't count anything." : "") +
         " It can't check these notes: rules that the catalog gives only in words, and remarks on how Stepwise read the catalog. Read them yourself.</p>" +
         groups.map(group => "<h4>" + escapeHtml(group.title) + "</h4>" +
                             group.notes.map(note => foldedNoteHtml(note.text, note.key, note.page)).join("")).join("") + "</details>";
}

// (The click, by mouse or key: "toggle" comes later, after a redraw maybe.)
planEl.reqs.addEventListener("click", function (event) {
  const summary = event.target.closest(".req-check > summary");
  if (summary) checkOpen = !summary.parentElement.open;
});

// The end of Auto-fill's message when nothing is left to plan: that it's
// done, with the campus's own cheer (campus.js), and what's left to read.
function finishedPlan() {
  return withAllocation(function () {
    if (!sectionsPlanned()) return { words: "", toRead: "", notes: 0 };
    const words = onlyInWords();
    const names = words.length === graph.major.programs.length ? thisProgram() : words.map(p => p.name).join(" and ");
    const notes = words.length === graph.major.programs.length ? 0 : countNotes(notesToCheck());
    return {
      words: words.length ? " The plan can't count the requirements of " + names + ": the catalog gives them only in words, so read them yourself."
           : campusCheer() ? " Every requirement is planned. " + campusCheer() : "",
      toRead: !notes ? "" : notes === 1 ? " There is also 1 note that the plan can't check." : " There are also " + notes + " notes that the plan can't check.",
      notes: notes,
    };
  });
}

// The same with a button that goes to the notes: on a phone they're far
// down, and in a small window the requirements are folded away.
function finishedHtml(finished) {
  return escapeHtml(finished.words + finished.toRead) + (!finished.notes ? "" :
    ' <button type="button" class="text-button" data-plan-check>' + (finished.notes === 1 ? "Read it" : "Read them") + "</button>");
}

function sayFinished(finished) {
  checkOpen = true;
  // (Nothing to say after "3 general education slots didn't fit": and an empty end
  // would be filled in by refreshFinished, "Every requirement is planned".)
  if (!finished.words && !finished.toRead) return;
  planEl.message.insertAdjacentHTML("beforeend", '<span class="plan-finished" data-program="' + escapeHtml(graph.major.id) + '" data-notes="' +
                                    finished.notes + '">' + finishedHtml(finished) + "</span>");
}

// Auto-fill's message stays when the plan changes. This end of it has to
// stay true: gone when a course is missing again or another program is
// open, and with the number of notes there are now.
function refreshFinished() {
  const said = planEl.message.querySelector(".plan-finished");
  if (!said) return;
  const finished = finishedPlan();
  if (said.dataset.program !== graph.major.id || !(finished.words || finished.toRead)) {
    said.remove();
  } else if (said.dataset.notes !== String(finished.notes)) {
    said.dataset.notes = finished.notes;
    said.innerHTML = finishedHtml(finished);
  }
}

function showCheck() {
  checkOpen = true;
  if (!isPhone() && !reqsOpen) {
    reqsOpen = true;
    reqsChosen = true;
    syncReqs();      // plan-grid.js
  }
  drawRequirements();
  const summary = planEl.reqs.querySelector(".req-check > summary");
  summary.focus({ preventScroll: true });
  scrollReqsTo(summary);
}
