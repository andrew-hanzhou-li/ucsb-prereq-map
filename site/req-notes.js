/*
  req-notes.js: what the catalog says about a requirement in words ("Econ 10A
  must be taken at UCSB", "at most two courses from outside the department").

  The data keeps this as `description` and `notes` on a requirement, a list
  in it, or one course. (Some notes were written for this site: how the plan
  reads an unclear rule.) They show in three places:
    - the Plan view: under the requirement (plan-requirements.js)
    - and together, once every course is planned (plan-check.js)
    - beside the map: in a fold under each section (map-panel.js)
  Nothing here is checked against the plan: the reader has to read them.
*/

const NOTE_START = 240;     // a longer note shows about this much, then "more"
const NOTE_MOST = 2000;     // longer still is a whole catalog page: the rest is a link away

const openNotes = new Set();     // the notes the reader has opened, as noteId() names them

// (A requirement's key is its place in the list, so another program has the same ones.)
function noteId(key) {
  return graph.major.id + " " + key;
}

// The program's page in the catalog. With two programs open, a section
// belongs to the last program that starts at or before it.
function catalogPage(key) {
  const section = parseInt(key.slice(1), 10);
  const program = (graph.major.programs || []).filter(p => p.first <= section).pop();
  return program ? program.source : graph.major.source;
}

const NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];

// "Select two courses from:" over a list the site heads "Choose 2 of these":
// nothing new. (With another number in it, it's shown.)
function repeatsHeading(line, node) {
  const found = line.match(/^(?:please )?(?:select|choose|complete|take) (?:any |at least |a minimum of )?(\w+)( [a-z ]+)?[:.]?$/i);
  if (!found) return false;
  const plain = /^(?: (?:of|from|the|this|following|area|list|options?|courses?|series|sequences?|sets?|units|credits|minimum))*$/i;
  if (!plain.test(found[2] || "")) return false;
  const number = /^\d+$/.test(found[1]) ? Number(found[1]) : NUMBER_WORDS.indexOf(found[1].toLowerCase());
  return number === (node.type === "units" ? node.units : node.type === "choose" ? node.count : null);
}

// One field of the data as lines to show; none when it says nothing new.
function noteLines(words, node) {
  let lines = (words || "").replace(/\*\*/g, "").split("\n").map(l => l.replace(/\s+/g, " ").trim()).filter(Boolean);
  if (lines.length && repeatsHeading(lines[0], node)) lines = lines.slice(1);
  const bullets = lines.length > 0 && lines.every(l => l.startsWith("- "));
  if (!bullets) return lines;
  const items = lines.map(l => l.slice(2));
  if (items.every(i => /^[A-Z][A-Z& ]* [A-Z]*\d+[A-Z]*(-[A-Z]+)?$/.test(i))) {
    // Only courses: the ones the list doesn't have already.
    const listed = coursesInRequirement(node);
    const others = items.filter(i => !listed.includes(i));
    return others.length ? ["The catalog also lists " + others.join(", ") + "."] : [];
  }
  if (items.every(i => /^(AP|IB|ALEVEL|HKDSE)\b/.test(i))) return ["Exam scores the catalog lists here:"].concat(lines);
  return items.length === 1 ? items : lines;
}

function noteText(node) {
  const shown = node.type === "text" ? node.text || node.description || "" : "";
  const lines = [];
  if (node.type === "units" && !node.units) {
    lines.push("Stepwise has no number of units for this list, so the plan can't count it. Look it up in the catalog.");
  }
  for (const words of [node.description, node.notes]) {
    if (words && shown.includes(words)) continue;
    for (const line of noteLines(words, node)) if (!lines.includes(line)) lines.push(line);
  }
  return lines.join("\n");
}

// The words of a text requirement ("" for the others).
function textWords(node) {
  return node.type === "text" ? node.text || node.description || node.label || "" : "";
}

// Where to cut a long text: after a sentence or a line if one ends near
// `size`, or else between two words.
function noteCut(text, size) {
  const start = text.slice(0, size);
  const sentence = Math.max(start.lastIndexOf(". ") + 1, start.lastIndexOf("\n"));
  return sentence > size / 2 ? sentence : start.lastIndexOf(" ");
}

// The lines a little apart: each is often a rule of its own.
function noteLinesHtml(text) {
  return text.split("\n").map(escapeHtml).join('<span class="note-gap"></span>');
}

// The text from this place on, or most of it and a link to `page` (the
// program in the catalog) when it's too long.
function noteFromHtml(text, from, page) {
  if (text.length <= NOTE_MOST) return noteLinesHtml(text.slice(from));
  return noteLinesHtml(text.slice(from, noteCut(text, NOTE_MOST))) + '… <a href="' + escapeHtml(page) +
         '" target="_blank" rel="noopener">The rest is in the catalog</a>';
}

// In the Plan view: the note, or its start and a "more" button. (Both parts
// are always on the page, so a printed plan has both: style.css.)
function noteHtml(node, key) {
  return foldedNoteHtml(noteText(node), key, catalogPage(key));
}

function foldedNoteHtml(text, key, page) {
  if (!text) return "";
  if (text.length <= NOTE_START * 1.25) return '<p class="req-note">' + noteLinesHtml(text) + "</p>";
  const cut = noteCut(text, NOTE_START);
  const open = openNotes.has(noteId(key));
  return '<p class="req-note">' + noteLinesHtml(text.slice(0, cut)) +
         '<span class="req-note-dots"' + (open ? " hidden" : "") + "> …</span>" +
         '<span class="req-note-rest"' + (open ? "" : " hidden") + ">" + noteFromHtml(text, cut, page) + "</span> " +
         '<button type="button" class="text-button" data-req-note="' + escapeHtml(key) + '" aria-expanded="' + open + '" aria-label="' +
         (open ? "less" : "more") + ' of this note">' + (open ? "less" : "more") + "</button></p>";
}

function toggleNote(key) {
  if (!openNotes.delete(noteId(key))) openNotes.add(noteId(key));
}

// The name before a note: its list or course. Lists with the same note share
// it ("Area A; Area B"). None when the note is for the whole section (one of
// the names is empty), or begins with that name itself.
function noteName(names, text) {
  if (names.includes("")) return "";
  const some = names.length > 4 ? names.slice(0, 3).concat("and " + (names.length - 3) + " more lists") : names;
  const name = some.join("; ");
  return text.toLowerCase().startsWith(name.toLowerCase()) ? "" : name + ": ";
}

// A section's rules in words, its text requirements too: each text, with
// the names it goes with and the place of the first. `applies(node, key,
// list)` can leave out a requirement and all that's in it.
function sectionNotes(section, key, applies) {
  const sectionName = section.name.split(" — ").pop().toLowerCase();
  const found = new Map();
  function look(node, key, nameAbove, list) {
    if (applies && !applies(node, key, list)) return;
    const label = (node.label || "").toLowerCase() === sectionName ? "" : readable(node.label || "");
    const name = node.type === "course" ? node.code || "" : label.replace(/[.:]+$/, "") || nameAbove;
    const text = [textWords(node), noteText(node)].filter(Boolean).join("\n");
    if (text && !found.has(text)) found.set(text, { names: new Set(), key: key });
    if (text) found.get(text).names.add(name);
    (node.items || []).forEach((item, i) => look(item, key + "." + i, name, node));
  }
  look({ type: "section", notes: section.notes }, key + " section", "");
  look(section.requirement, key, "");
  return found;
}

// Beside the map: the section's rules in a fold (the map shows its text
// requirements nowhere else).
function sectionNotesHtml(section, key) {
  const found = sectionNotes(section, key);
  if (!found.size) return "";
  let html = '<details class="section-notes"><summary>' + howMany(found.size, "note") + "</summary>";
  for (const [text, note] of found) {
    html += '<p class="note">' + escapeHtml(noteName(Array.from(note.names), text)) + noteFromHtml(text, 0, catalogPage(key)) + "</p>";
  }
  return html + "</details>";
}
