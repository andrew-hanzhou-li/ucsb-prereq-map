/*
  req-notes.js: the catalog's own words about a requirement ("Econ 10A must
  be taken at UCSB", "at most two courses from outside the department").

  The data keeps them as `description` and `notes` on a requirement, a list
  in it, or one course. They show in two places:
    - the Plan view: under the requirement (plan-requirements.js)
    - beside the map: in a fold under each section (map-panel.js)
  Nothing here is checked against the plan: the reader has to read them.
*/

const NOTE_START = 240;     // a longer note shows about this much, then "more"
const NOTE_MOST = 2000;     // longer still is a whole catalog page: the rest is a link away

const openNotes = new Set();     // the notes the reader has opened, by the requirement's key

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
  for (const words of [node.description, node.notes]) {
    if (words && shown.includes(words)) continue;
    for (const line of noteLines(words, node)) if (!lines.includes(line)) lines.push(line);
  }
  return lines.join("\n");
}

// Where to cut a long text: after a sentence or a line if one ends near
// `size`, or else between two words.
function noteCut(text, size) {
  const start = text.slice(0, size);
  const sentence = Math.max(start.lastIndexOf(". ") + 1, start.lastIndexOf("\n"));
  return sentence > size / 2 ? sentence : start.lastIndexOf(" ");
}

// Each line after the first in a block of its own, a little apart: each is
// often a rule of its own.
function noteLinesHtml(text) {
  const lines = text.split("\n");
  return escapeHtml(lines[0]) + lines.slice(1).map(l => '<span class="note-line">' + escapeHtml(l) + "</span>").join("");
}

// The text from this place on, or most of it and a link when it's too long.
function noteFromHtml(text, from) {
  if (text.length <= NOTE_MOST) return noteLinesHtml(text.slice(from));
  return noteLinesHtml(text.slice(from, noteCut(text, NOTE_MOST))) + '… <a href="' + escapeHtml(graph.major.source) +
         '" target="_blank" rel="noopener">The rest is in the catalog</a>';
}

// In the Plan view: the note, or its start and a "more" button. (Both parts
// are always on the page, so a printed plan has the whole note: style.css.)
function noteHtml(node, key) {
  const text = noteText(node);
  if (!text) return "";
  if (text.length <= NOTE_START * 1.25) return '<p class="req-note">' + noteLinesHtml(text) + "</p>";
  const cut = noteCut(text, NOTE_START);
  const open = openNotes.has(key);
  return '<p class="req-note">' + noteLinesHtml(text.slice(0, cut)) +
         '<span class="req-note-dots"' + (open ? " hidden" : "") + "> …</span>" +
         '<span class="req-note-rest"' + (open ? "" : " hidden") + ">" + noteFromHtml(text, cut) + "</span> " +
         '<button type="button" class="text-button" data-req-note="' + escapeHtml(key) + '" aria-expanded="' + open + '" aria-label="' +
         (open ? "less" : "more") + ' of this note">' + (open ? "less" : "more") + "</button></p>";
}

function toggleNote(key) {
  if (!openNotes.delete(key)) openNotes.add(key);
}

// Beside the map: a section's notes in a fold, each after the name of its
// list or course (not when that's the section's own name, just above).
function sectionNotesHtml(section) {
  const sectionName = section.name.split(" — ").pop().toLowerCase();
  const found = [];
  function look(node, name) {
    const label = (node.label || "").toLowerCase() === sectionName ? "" : readable(node.label || "");
    const own = node.type === "course" ? node.code || "" : label || name;
    const text = noteText(node);
    if (text && !found.some(f => f.text === text)) found.push({ name: own, text: text });
    for (const item of node.items || []) look(item, own);
  }
  look({ type: "section", notes: section.notes, items: [section.requirement] }, "");
  if (!found.length) return "";
  return '<details class="section-notes"><summary>' + howMany(found.length, "note") + "</summary>" +
         found.map(f => '<p class="note">' + (f.name ? escapeHtml(f.name) + (/[.:)]$/.test(f.name) ? " " : ": ") : "") + noteFromHtml(f.text, 0) + "</p>").join("") +
         "</details>";
}
