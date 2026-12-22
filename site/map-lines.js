/*
  map-lines.js: highlighting and arrows; selecting, hovering and getting back.

  Part of the map (app.js), cut into files by section (the section numbers are
  the map (app.js)'s). All the site's scripts share one set of names, so a function
  here can call one in any other file; only code that runs while the
  page loads must use names from this file or from files loaded before it
  (index.html lists them in order).
*/

// ===========================================================================
// 5. Highlighting and arrows
// ===========================================================================

function boxFor(code) {
  return el.stage.querySelector('.box[data-code="' + cssEscape(code) + '"]');
}

// While a course is lit up, the courses it unlocks grow a little and the
// unrelated ones shrink a little, so the ones that matter stand out. (More
// than 1.05 and two grown boxes side by side would touch; see .grid's gap.)
const SCALE = { selected: 1.05, unlocks: 1.05, needs: 1, other: 0.9 };

let focus = null;           // the lit-up course (hovered or clicked) and its relatives

/*
  Light up one course: it, everything that leads to it (red) and what it
  directly unlocks (blue); fade and shrink the rest; draw the arrows.
  focusOn(null) clears it. Hovering calls this too, then puts the clicked
  course back.
*/
function focusOn(code) {
  const svg = el.stage.querySelector(".arrows");
  if (!svg) return;
  svg.querySelectorAll("path.arrow").forEach(p => p.remove());

  const onMap = code && shown.has(code);
  el.stage.classList.toggle("focused", Boolean(onMap));
  const needs = onMap ? ancestorsOf(code) : new Set();
  const unlocks = onMap ? new Set(unlocksOf(code)) : new Set();
  focus = onMap ? { code: code, needs: needs, unlocks: unlocks } : null;
  function scaleOf(c) {
    if (!onMap) return 1;
    if (c === code) return SCALE.selected;
    if (unlocks.has(c)) return SCALE.unlocks;
    if (needs.has(c)) return SCALE.needs;
    return SCALE.other;
  }
  for (const button of el.stage.querySelectorAll(".box[data-code]")) {
    const c = button.dataset.code;
    button.classList.toggle("selected", c === code);
    button.classList.toggle("needs", needs.has(c));
    button.classList.toggle("unlocks", unlocks.has(c));
    const scale = scaleOf(c);
    button.style.transform = scale === 1 ? "" : "scale(" + scale + ")";
  }
  updateOffscreen();
  if (!onMap) return;

  // The svg covers the whole map, so arrows can join boxes in any rows.
  svg.setAttribute("width", el.stage.scrollWidth);
  svg.setAttribute("height", el.stage.scrollHeight);
  // Where each course ends up once it has grown or shrunk (from its left
  // edge, so the column stays lined up; see transform-origin in style.css).
  // Worked out from the layout rather than measured on screen, because the
  // courses are still animating to their new size at this moment.
  const rects = {};
  function rect(c) {
    if (!rects[c]) {
      const box = boxFor(c);
      if (!box) return null;
      const s = scaleOf(c);
      const w = box.offsetWidth;
      const h = box.offsetHeight;
      rects[c] = { x: box.offsetLeft, y: box.offsetTop + h * (1 - s) / 2, w: w * s, h: h * s };
    }
    return rects[c];
  }
  let paths = "";
  function arrow(from, to, cls) {
    const a = rect(from);
    const b = rect(to);
    if (a && b) paths += '<path class="arrow ' + cls + '" d="' + curve(a, b) + '"/>';
  }
  // Farther back first, so the selected course's own arrows end up on top.
  for (const ancestor of needs) {
    for (const p of prereqsOnMap(ancestor)) arrow(p.from, ancestor, "chain" + (p.type === "alternative" ? " alternative" : ""));
  }
  for (const p of prereqsOnMap(code)) arrow(p.from, code, "needs" + (p.type === "alternative" ? " alternative" : ""));
  for (const u of unlocks) arrow(code, u, "unlocks");
  svg.insertAdjacentHTML("beforeend", paths);
}

/*
  Linked courses that are off screen. In a long list (Anthropology's 80
  electives), the courses ANTH 2 unlocks can all be far below. A bar at the
  bottom (or top) edge of the map names them, and clicking it scrolls there.
*/
function updateOffscreen() {
  for (const bar of [el.offUp, el.offDown]) bar.hidden = true;
  if (!focus) return;
  const view = visibleArea();
  const groups = { up: { self: false, unlocks: [], needs: [] }, down: { self: false, unlocks: [], needs: [] } };
  function place(c, kind) {
    const box = boxFor(c);
    if (!box) return;
    const r = box.getBoundingClientRect();
    const side = r.bottom < view.top + 8 ? "up" : r.top > view.bottom - 8 ? "down" : null;
    if (!side) return;
    if (kind === "self") groups[side].self = true; else groups[side][kind].push({ code: c, top: r.top });
  }
  place(focus.code, "self");
  focus.unlocks.forEach(c => place(c, "unlocks"));
  focus.needs.forEach(c => place(c, "needs"));

  for (const side of ["up", "down"]) {
    const g = groups[side];
    // "↓ Further down: ANTH 2 unlocks ANTH 105BW, ANTH 106 and 11 more"
    const parts = [];
    if (g.unlocks.length) parts.push("unlocks " + listCodes(g.unlocks));
    if (g.needs.length) parts.push("needs " + listCodes(g.needs));
    const arrowSign = side === "up" ? "↑ " : "↓ ";
    let text;
    if (parts.length) {
      text = arrowSign + (side === "up" ? "Further up: " : "Further down: ") + focus.code + " " + parts.join("; ");
      if (g.self) text += "; and " + focus.code + " itself";
    } else if (g.self) {
      text = arrowSign + "Back to " + focus.code;
    } else {
      continue;
    }
    const bar = side === "up" ? el.offUp : el.offDown;
    bar.textContent = text;
    bar.hidden = false;
  }
  // On phones, keep the bottom bar above the course sheet when it's open.
  el.offDown.style.bottom = (view.coveredBelow + 10) + "px";
}

// "ANTH 105BW, ANTH 106, ANTH 120MJ and 10 more", nearest first.
function listCodes(items) {
  const codes = items.sort((a, b) => a.top - b.top).map(i => i.code);
  const first = codes.slice(0, 3).join(", ");
  return codes.length > 3 ? first + " and " + (codes.length - 3) + " more" : first;
}

// The part of the map you can see (in screen coordinates), and how much of
// its bottom the phone's course sheet covers.
function visibleArea() {
  const map = el.map.getBoundingClientRect();
  let bottom = map.bottom;
  if (isPhone() && el.panel.classList.contains("open")) bottom = Math.min(bottom, el.panel.getBoundingClientRect().top);
  return { top: map.top, bottom: bottom, coveredBelow: Math.max(0, map.bottom - bottom) };
}

// Clicking a bar keeps the course selected (if it was only hovered) and
// scrolls to the nearest of the linked courses in that direction.
function jumpOffscreen(side) {
  if (!focus) return;
  const code = focus.code;
  if (selected !== code) selectCourse(code, false);
  const view = visibleArea();
  const targets = [code, ...focus.unlocks, ...focus.needs]
    .map(c => boxFor(c))
    .filter(Boolean)
    .map(box => box.getBoundingClientRect())
    .filter(r => side === "up" ? r.bottom < view.top + 8 : r.top > view.bottom - 8);
  if (!targets.length) return;
  // Down: the nearest one below goes near the top, so the ones after it show too.
  // Up: the nearest one above goes near the bottom.
  const target = side === "down"
    ? targets.reduce((a, b) => (b.top < a.top ? b : a))
    : targets.reduce((a, b) => (b.bottom > a.bottom ? b : a));
  const shift = side === "down" ? target.top - view.top - 70 : target.bottom - view.bottom + 70;
  el.map.scrollTo({ top: el.map.scrollTop + shift, behavior: scrollBehavior() });
}

for (const [bar, side] of [[document.getElementById("offscreen-up"), "up"], [document.getElementById("offscreen-down"), "down"]]) {
  bar.addEventListener("click", function () { jumpOffscreen(side); });
  // Moving the mouse from a hovered course to the bar keeps the preview.
  bar.addEventListener("pointerenter", function () { clearTimeout(hoverTimer); });
  bar.addEventListener("pointerleave", function (event) {
    if (event.pointerType !== "mouse") return;
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(function () { focusOn(selected); }, 250);
  });
}

let scrollFrame = null;
el.map.addEventListener("scroll", function () {
  if (scrollFrame) return;
  scrollFrame = requestAnimationFrame(function () { scrollFrame = null; updateOffscreen(); });
});

/*
  A curved arrow from box a to box b. Going down the page (the usual case:
  an earlier step to a later one), it leaves a's bottom and enters b's top.
  Going up, the reverse. Within one row, it goes side to side.
*/
function curve(a, b) {
  let x1, y1, x2, y2;
  if (b.y >= a.y + a.h - 2) {
    x1 = a.x + a.w / 2; y1 = a.y + a.h; x2 = b.x + b.w / 2; y2 = b.y;
  } else if (b.y + b.h <= a.y + 2) {
    x1 = a.x + a.w / 2; y1 = a.y; x2 = b.x + b.w / 2; y2 = b.y + b.h;
  } else {
    const right = a.x < b.x;
    x1 = right ? a.x + a.w : a.x; y1 = a.y + a.h / 2;
    x2 = right ? b.x : b.x + b.w; y2 = b.y + b.h / 2;
    const bend = Math.max(24, Math.abs(x2 - x1) * 0.35) * (right ? 1 : -1);
    return "M" + x1 + "," + y1 + " C" + (x1 + bend) + "," + y1 + " " + (x2 - bend) + "," + y2 + " " + x2 + "," + y2;
  }
  const bend = Math.max(Math.abs(y2 - y1) * 0.4, 20) * (y2 > y1 ? 1 : -1);
  return "M" + x1 + "," + y1 + " C" + x1 + "," + (y1 + bend) + " " + x2 + "," + (y2 - bend) + " " + x2 + "," + y2;
}

function arrowHead(id) {
  return '<marker id="' + id + '" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
         '<path d="M0,0 L10,5 L0,10 z"/></marker>';
}

// Boxes move when the window is resized, so redraw the arrows.
let resizeTimer = null;
window.addEventListener("resize", function () {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(function () { if (graph) focusOn(selected); }, 120);
});

// ===========================================================================
// 6. Selecting, hovering and getting back
// ===========================================================================

el.stage.addEventListener("click", function (event) {
  const button = event.target.closest(".box");
  if (!button) {
    if (selected) clearSelection();       // a click on empty space clears
    return;
  }
  if (button.dataset.pool) selectPool(button.dataset.pool);
  else selectCourse(button.dataset.code, false);
});

/*
  Pointing at a course with a mouse previews its chain, but only while
  nothing is clicked: a clicked course stays lit, however the mouse moves
  (say, while scrolling), until you click elsewhere or on another course.
  (Touch screens have no hover; tapping selects.)
  While one preview is showing, the next course has to be pointed at for a
  moment before it takes over, so the mouse can cross other courses on its
  way to the "Further down" line without losing the preview.
*/
el.stage.addEventListener("pointerover", function (event) {
  if (event.pointerType !== "mouse" || selected) return;
  const button = event.target.closest(".box[data-code]");
  if (!button) return;
  const code = button.dataset.code;
  clearTimeout(hoverTimer);
  if (focus && focus.code === code) return;
  hoverTimer = setTimeout(function () { focusOn(code); }, focus ? 120 : 0);
});
el.stage.addEventListener("pointerout", function (event) {
  if (event.pointerType !== "mouse" || selected) return;
  if (event.relatedTarget && event.relatedTarget.closest && event.relatedTarget.closest(".box[data-code]")) return;
  clearTimeout(hoverTimer);
  hoverTimer = setTimeout(function () { focusOn(selected); }, 250);
});

// Select a course by its code (from a click, the finder or a link in the
// panel). Courses that aren't on the map just show in the panel.
function selectCourse(code, scrollToIt, goingBack) {
  if (!nodesById[code]) return;
  if (!goingBack && selected && selected !== code) {
    previous.push(selected);
    if (previous.length > BACK_LIMIT) previous.shift();
  }
  selected = code;
  focusOn(code);
  if (scrollToIt && shown.has(code)) scrollToBox(code);
  showDetails(code);
  openSheet();
  rememberInAddress();
}

function selectPool(id) {
  if (selected && selected !== id) previous.push(selected);
  selected = id;
  focusOn(null);
  showDetails(id);
  openSheet();
  rememberInAddress();
}

// Back to the whole map: nothing selected, the major's summary in the panel.
function clearSelection() {
  selected = null;
  previous = [];
  focusOn(null);
  showMajorSummary();
  closeSheet();
  rememberInAddress();
}

// The panel's Back button: the course looked at before this one.
function goBack() {
  const code = previous.pop();
  if (!code) {
    clearSelection();
  } else if (code.startsWith("pool-")) {
    selected = code;
    focusOn(null);
    showDetails(code);
  } else {
    selectCourse(code, true, true);
  }
}

document.addEventListener("keydown", function (event) {
  // Esc inside the About or Credit box closes the box, nothing else.
  if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
  if (document.body.classList.contains("choosing-campus")) return;
  // In a search box, Esc closes its list. (A checkbox, like "I've taken this course", has no use for it.)
  if (document.activeElement && document.activeElement.matches("input:not([type=checkbox])")) return;
  if (selected) clearSelection();
});

function scrollToBox(code) {
  const box = boxFor(code);
  if (!box) return;
  const map = el.map.getBoundingClientRect();
  const r = box.getBoundingClientRect();
  // On phones, keep the course in the strip above the open sheet.
  const visible = isPhone() ? el.map.clientHeight - window.innerHeight * 0.62 : el.map.clientHeight;
  const top = el.map.scrollTop + (r.top - map.top) - Math.max(16, (visible - r.height) / 2);
  el.map.scrollTo({ top: Math.max(0, top), behavior: scrollBehavior() });
}

/*
  The keyboard on the map. Tab stops at one course and then goes on past the
  map, instead of through every box (94 in Computer Engineering). The arrow
  keys move between courses: left and right in reading order, up and down to
  the nearest course in the row above or below; Home and End go to the first
  and the last. Enter selects, as a click does.
*/
function setKeyboardBox(box) {
  el.stage.querySelectorAll(".box").forEach(b => { b.tabIndex = b === box ? 0 : -1; });
}

// After the map is drawn: the selected course takes Tab, or else the first.
function resetKeyboardBox() {
  const first = el.stage.querySelector(".box");
  if (first) setKeyboardBox((selected && boxFor(selected)) || first);
}

el.stage.addEventListener("focusin", function (event) {
  const box = event.target.closest(".box");
  if (box) setKeyboardBox(box);
});

el.stage.addEventListener("keydown", function (event) {
  const box = event.target.closest && event.target.closest(".box");
  if (!box || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const boxes = Array.from(el.stage.querySelectorAll(".box")).filter(b => b.offsetParent !== null);
  const at = boxes.indexOf(box);
  let next;
  if (event.key === "ArrowRight") next = boxes[at + 1];
  else if (event.key === "ArrowLeft") next = boxes[at - 1];
  else if (event.key === "Home") next = boxes[0];
  else if (event.key === "End") next = boxes[boxes.length - 1];
  else if (event.key === "ArrowDown" || event.key === "ArrowUp") next = boxInNextRow(box, boxes, event.key === "ArrowDown");
  else return;
  event.preventDefault();
  if (!next) return;
  next.focus({ preventScroll: true });
  next.scrollIntoView({ block: "nearest", behavior: scrollBehavior() });
});

// The course in the row below (or above) nearest to `box` from side to side.
function boxInNextRow(box, boxes, down) {
  const here = box.getBoundingClientRect();
  const middle = r => r.left + r.width / 2;
  const beyond = boxes.map(b => [b, b.getBoundingClientRect()])
    .filter(([, r]) => down ? r.top >= here.bottom - 2 : r.bottom <= here.top + 2);
  if (!beyond.length) return null;
  const tops = beyond.map(([, r]) => r.top);
  const rowTop = down ? Math.min(...tops) : Math.max(...tops);
  const row = beyond.filter(([, r]) => Math.abs(r.top - rowTop) < 4);
  row.sort((a, b) => Math.abs(middle(a[1]) - middle(here)) - Math.abs(middle(b[1]) - middle(here)));
  return row[0][0];
}

// Smooth scrolling, unless the device asks for less motion.
function scrollBehavior() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

el.allLink.addEventListener("click", function () {
  // Its href is the campus's front page (set in start).
  el.majorInput.value = "";
});

