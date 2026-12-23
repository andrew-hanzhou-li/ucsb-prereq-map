/*
  saved.js: save a program with the heart beside its name, and find it again
  on the front page (Andrew, 2026-12-17: the "liquid heart").

  Saved programs are kept per campus in this browser (localStorage), like
  marks and plans. Nothing is sent anywhere.

  The heart is a toggle button (aria-pressed). When you save, it fills like
  a liquid: the ink rises, sloshes and settles (motion.css, section 10).
  With less motion, it just fills.
*/

function savedKey() {
  return "stepwise-saved-" + CAMPUS;
}

// The list, only when the browser can't store it: then it lasts until the page closes.
let unstoredStems = null;

// The saved programs' file stems ("economics-ba"), oldest first.
function savedStems() {
  if (unstoredStems) return unstoredStems;
  try {
    const list = JSON.parse(localStorage.getItem(savedKey()) || "[]");
    return Array.isArray(list) ? list.filter(s => typeof s === "string") : [];
  } catch (error) {
    return [];
  }
}

function setSavedStems(list) {
  try {
    localStorage.setItem(savedKey(), JSON.stringify(list));
    unstoredStems = null;
  } catch (error) {
    unstoredStems = list;
  }
}

let heartCount = 0;    // each heart's liquid needs its own clip-path id

// The heart button for one program (app.js, showChosen).
function heartHtml(program) {
  const stemName = stem(program.file);
  const saved = savedStems().includes(stemName);
  const id = "heart-clip-" + (++heartCount);
  const shape = "M12 21s-7.5-4.6-9.6-9.4C1 8.4 3 5 6.4 5c2.1 0 3.6 1.2 4.6 2.6l1 1.3 1-1.3C14 6.2 15.5 5 17.6 5 21 5 23 8.4 21.6 11.6 19.5 16.4 12 21 12 21z";
  return '<button type="button" class="heart" data-save="' + escapeHtml(stemName) + '" aria-pressed="' + saved + '"' +
    ' aria-label="Save ' + escapeHtml(displayName(program.name)) + '">' +
    '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<defs><clipPath id="' + id + '"><path d="' + shape + '"/></clipPath></defs>' +
    '<g clip-path="url(#' + id + ')"><path class="heart-liquid" d="M-24 3 q6 -3 12 0 t12 0 t12 0 t12 0 t12 0 t12 0 t12 0 V30 H-24 Z"/></g>' +
    '<path class="heart-outline" d="' + shape + '"/></svg></button>';
}

// The liquid rises from the bottom, its surface sloshing side to side,
// and settles level at the top.
function pourHeart(button) {
  const liquid = button.querySelector(".heart-liquid");
  if (!liquid || !liquid.animate || (typeof lessMotion === "function" && lessMotion())) return;
  liquid.animate([
    { transform: "translate(0px, 24px)" },
    { transform: "translate(-8px, 8px)", offset: 0.45 },
    { transform: "translate(-14px, -2px)", offset: 0.7 },
    { transform: "translate(-18px, 1px)", offset: 0.85 },
    { transform: "translate(-24px, 0px)" },
  ], { duration: 700, easing: "cubic-bezier(.3,.6,.4,1)" });
}

document.addEventListener("click", function (event) {
  const button = event.target.closest && event.target.closest("button.heart[data-save]");
  if (!button) return;
  const stemName = button.dataset.save;
  const list = savedStems().filter(s => s !== stemName);
  const save = button.getAttribute("aria-pressed") !== "true";
  if (save) list.push(stemName);
  setSavedStems(list);
  button.setAttribute("aria-pressed", save ? "true" : "false");
  if (save) pourHeart(button);
  const name = button.getAttribute("aria-label").replace(/^Save /, "");
  if (typeof announce === "function") announce(save ? name + " saved. It's listed on the front page." : name + " is no longer saved.");
  fillSaved();
});

// "Saved:" on the front page, above the examples: a link to each saved
// program that still exists (a renamed one drops out quietly).
function fillSaved() {
  const box = document.getElementById("welcome-saved");
  if (!box || typeof majors === "undefined") return;
  const found = savedStems().map(s => majors.find(m => stem(m.file) === s)).filter(Boolean);
  box.hidden = !found.length;
  box.innerHTML = found.length ? "Saved: " + found.map(m =>
    '<a href="' + campusHash() + escapeHtml(stem(m.file)) + '">' + escapeHtml(displayName(m.name)) + "</a>").join(", ") : "";
}
