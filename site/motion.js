/*
  motion.js: small movements that answer what you do (Andrew, 2026-12-17).
  Styles: motion.css. Summary and how to review: docs/ui-polish.md.

  Rules for every one of them:
  - Only transform and opacity move, so the browser can run them smoothly.
  - None runs when the device asks for less motion (prefers-reduced-motion);
    the page then just changes, at once.
  - The two that follow the pointer (the magnetic button and the drag tilt)
    run only with a mouse or trackpad, never on a touch screen.
  - Each works the same from the keyboard and with a screen reader; the
    movement is extra, never the only way to see what happened.

  Loaded last. Nothing here runs while the page loads: the other files call
  these functions on a click, a key or a load, guarded by `typeof`, so the
  one-file copy and a page without this file still work.
*/

function lessMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// A mouse or trackpad (not a finger): the pointer can hover.
function finePointer() {
  return window.matchMedia("(hover: hover) and (pointer: fine)").matches;
}

// ===========================================================================
// 1. Switches: the knob stretches as it slides, then lands round
// ===========================================================================
// The "Show:" options and the plan's "transfer student" and "summer" are
// on/off settings, so they look like switches (index.html: class="switch",
// role="switch"). They stay real checkboxes, so keyboards, screen readers
// and forms treat them as before. The stretch is a CSS animation; it starts
// only after a change, so nothing moves when the page opens.
document.addEventListener("change", function (event) {
  if (event.target.matches && event.target.matches("input.switch")) event.target.classList.add("moved");
});

// ===========================================================================
// 2. Hold to confirm, for a delete that can't be undone
// ===========================================================================
// Hold the button (mouse, finger, or Space) until its bar fills; let go
// early and the bar drains back. Enter and a screen reader's tap can't
// hold, so a press that wasn't a hold asks once more ("Press again to
// confirm") and a second, separate press within 4 seconds does it, as the
// old "Are you sure?" box did. (A phone screen reader's double tap looks
// like any click, so every click gets this path.)
const HOLD_MS = 1200;

function holdToConfirm(button, action) {
  if (button.dataset.hold) return;
  button.dataset.hold = "on";
  button.classList.add("hold-button");
  const label = button.textContent;
  button.innerHTML = '<span class="hold-fill" aria-hidden="true"></span><span class="hold-label"></span>';
  const labelEl = button.querySelector(".hold-label");
  labelEl.textContent = label;
  button.setAttribute("aria-description", "Hold to confirm, or press twice.");
  button.title = "Hold to confirm, or press twice";
  let timer = null;
  let armedUntil = 0;           // a second press before this time confirms
  let justHeld = false;         // the click that ends a mouse or finger hold is not a press
  let heldSince = 0;            // when the current hold began
  let letGo = false;            // a hold let go early: its click is not a press either

  function start(byPointer) {
    if (timer) return;
    heldSince = Date.now();
    button.classList.add("holding");
    labelEl.textContent = "Keep holding…";
    timer = setTimeout(function () {
      timer = null;
      justHeld = byPointer;       // (a Space hold makes no click: keyup is stopped below)
      finish();
      action();
    }, HOLD_MS);
  }
  function stop() {
    if (!timer) return;
    letGo = Date.now() - heldSince > 300;     // a real hold, ended too soon
    clearTimeout(timer);
    timer = null;
    button.classList.remove("holding");     // the bar drains back (motion.css)
    labelEl.textContent = label;
  }
  function finish() {
    button.classList.remove("holding");
    labelEl.textContent = label;
    armedUntil = 0;
  }

  button.addEventListener("pointerdown", function (event) {
    if (event.button !== 0) return;
    justHeld = letGo = false;         // a new press: what ended the last one no longer counts
    start(true);
  });
  // (blur: Esc or Tab during a Space hold moves the focus, so no keyup comes here.)
  for (const name of ["pointerup", "pointerleave", "pointercancel", "blur"]) button.addEventListener(name, stop);
  // A long press on a phone would open the browser's menu instead.
  button.addEventListener("contextmenu", function (event) { event.preventDefault(); });
  button.addEventListener("keydown", function (event) {
    justHeld = letGo = false;
    if (event.key !== " ") return;
    event.preventDefault();           // Space would click on its way up
    if (!event.repeat) start(false);
  });
  button.addEventListener("keyup", function (event) {
    if (event.key !== " ") return;
    event.preventDefault();
    stop();
  });
  button.addEventListener("click", function (event) {
    if (justHeld) { justHeld = false; return; }
    if (letGo) { letGo = false; return; }
    if (event.detail > 1) return;     // the second click of one double-click isn't a second press
    if (Date.now() < armedUntil) {    // the second press
      finish();
      action();
      return;
    }
    armedUntil = Date.now() + 4000;
    labelEl.textContent = "Press again to confirm";
    if (typeof announce === "function") announce("Press again to confirm.");
    setTimeout(function () { if (Date.now() >= armedUntil) labelEl.textContent = label; }, 4100);
  });
}

// ===========================================================================
// 3. Magnetic button: it leans toward the pointer; its label leans further
// ===========================================================================
function magnetic(button) {
  if (!button || button.dataset.magnetic) return;
  button.dataset.magnetic = "on";
  const label = document.createElement("span");
  label.className = "magnet-label";
  while (button.firstChild) label.appendChild(button.firstChild);
  button.appendChild(label);
  button.addEventListener("pointermove", function (event) {
    if (event.pointerType !== "mouse" || !finePointer() || lessMotion()) return;
    const box = button.getBoundingClientRect();
    const x = (event.clientX - box.left - box.width / 2) / (box.width / 2);    // -1 to 1
    const y = (event.clientY - box.top - box.height / 2) / (box.height / 2);
    button.style.transform = "translate(" + (x * 4).toFixed(1) + "px, " + (y * 3).toFixed(1) + "px)";
    label.style.transform = "translate(" + (x * 3).toFixed(1) + "px, " + (y * 2).toFixed(1) + "px)";
  });
  button.addEventListener("pointerleave", function () {
    button.style.transform = "";
    label.style.transform = "";
  });
}

// ===========================================================================
// 4. The Map / Plan / Transfer pill: its front edge moves first
// ===========================================================================
// One ink pill sits behind the current view's link. On a change it
// stretches toward the new link (the front edge goes first), then the back
// edge catches up. Called by showView() in app.js.
const PILL_BASE = 100;           // the pill's own width in px; scaleX sizes it
let pillAt = null;               // {left, width} of the link it sits behind

function placeViewPill() {
  const nav = document.getElementById("views");
  if (!nav) return;
  let pill = nav.querySelector(".views-pill");
  if (!pill) {
    pill = document.createElement("span");
    pill.className = "views-pill";
    pill.setAttribute("aria-hidden", "true");
    nav.prepend(pill);
    // Fonts loading or the header folding change the links' widths.
    if (window.ResizeObserver) new ResizeObserver(function () { placeViewPill.quiet = true; placeViewPill(); }).observe(nav);
  }
  const quiet = placeViewPill.quiet;
  placeViewPill.quiet = false;
  const link = nav.querySelector("a.current");
  // Not placed: the links draw their own background again (style.css).
  if (!link || nav.offsetWidth === 0) { pillAt = null; nav.classList.remove("pill-on"); return; }
  nav.classList.add("pill-on");
  const to = { left: link.offsetLeft, width: link.offsetWidth };
  pill.style.height = link.offsetHeight + "px";
  pill.style.top = link.offsetTop + "px";
  const at = function (left, width) { return "translateX(" + left + "px) scaleX(" + (width / PILL_BASE) + ")"; };
  pill.style.transform = at(to.left, to.width);
  const from = pillAt;
  pillAt = to;
  if (quiet || !from || (from.left === to.left && from.width === to.width) || lessMotion() || !pill.animate) return;
  // Halfway, the pill covers both links: only its front edge has moved.
  const middle = to.left > from.left
    ? at(from.left, to.left + to.width - from.left)
    : at(to.left, from.left + from.width - to.left);
  // The front edge eases into place; then the back edge sets off slowly
  // and catches up.
  pill.animate([
    { transform: at(from.left, from.width), easing: "cubic-bezier(.3,.7,.4,1)" },
    { transform: middle, offset: 0.45, easing: "cubic-bezier(.6,0,.3,1)" },
    { transform: at(to.left, to.width) },
  ], { duration: 380 });
}

// ===========================================================================
// 5. Loading a program: a skeleton, then the shimmer itself reveals the map
// ===========================================================================
// If a program takes more than 150 ms to load, grey rows stand in for it.
// When it's ready, the skeleton slides off to the right; its bright front
// edge is the shimmer band, so the map appears behind the band. A quick
// load shows no skeleton at all. app.js calls these: whatever is drawn next
// (a program, the front page, the campus screen) ends the skeleton, so a
// load that was given up can't leave it over a page that is ready.
let skeletonTimer = null;

function startSkeleton() {
  const layout = document.querySelector("main.layout");
  if (!layout) return;
  layout.setAttribute("aria-busy", "true");
  clearTimeout(skeletonTimer);
  skeletonTimer = setTimeout(function () {
    if (layout.querySelector(".skeleton-clip")) return;
    const rows = [5, 4, 5, 3].map(function (n) {
      return '<div class="skeleton-row"><span class="skeleton-label"></span>' + '<span class="skeleton-box"></span>'.repeat(n) + "</div>";
    }).join("");
    layout.insertAdjacentHTML("beforeend",
      '<div class="skeleton-clip" aria-hidden="true"><div class="skeleton"><span class="skeleton-band"></span>' +
      '<span class="skeleton-title"></span>' + rows + "</div></div>");
  }, 150);
}

function endSkeleton() {
  clearTimeout(skeletonTimer);
  const layout = document.querySelector("main.layout");
  if (!layout) return;
  layout.removeAttribute("aria-busy");
  const clip = layout.querySelector(".skeleton-clip");
  if (!clip) return;
  const sheet = clip.querySelector(".skeleton");
  if (lessMotion() || !sheet.animate) {
    clip.remove();
    return;
  }
  sheet.classList.add("handing-off");    // the band stops looping and leads
  sheet.animate([{ transform: "translateX(0)" }, { transform: "translateX(101%)" }],
                { duration: 520, easing: "cubic-bezier(.5,0,.2,1)", fill: "forwards" })
    .finished.then(function () { clip.remove(); }, function () { clip.remove(); });
}

// ===========================================================================
// 6. A button that becomes its own progress bar, then turns back
// ===========================================================================
// For work that takes a while, such as reading a transcript PDF page by
// page. The button fills from the left as the work goes and names the
// step; at the end it shows full for a moment, then is a button again.
// Returns {step(fraction, text), done()}.
function buttonProgress(button) {
  if (!button.dataset.label) button.dataset.label = button.textContent;     // its own words, kept across runs
  const label = button.dataset.label;
  button.classList.add("progress-button", "in-progress");
  button.setAttribute("aria-disabled", "true");
  button.style.minWidth = button.offsetWidth + "px";
  button.innerHTML = '<span class="progress-fill" aria-hidden="true"></span><span class="progress-label"></span>';
  const fill = button.querySelector(".progress-fill");
  const text = button.querySelector(".progress-label");
  text.textContent = label;
  function step(fraction, words) {
    fill.style.transform = "scaleX(" + Math.max(0, Math.min(1, fraction)).toFixed(3) + ")";
    if (words) text.textContent = words;
  }
  // done(false): the work failed, so the bar doesn't show it finished.
  function done(ok) {
    if (ok !== false) step(1);
    button.removeAttribute("aria-disabled");      // usable again at once
    setTimeout(function () {
      if (button.getAttribute("aria-disabled") === "true") return;   // a new run started
      button.classList.remove("in-progress");     // the fill fades (motion.css)
      setTimeout(function () {
        if (button.classList.contains("in-progress")) return;   // a new run started
        button.textContent = label;
        button.style.minWidth = "";
        button.classList.remove("progress-button");
      }, lessMotion() ? 0 : 220);
    }, lessMotion() ? 0 : 260);
  }
  step(0.04);
  return { step: step, done: done };
}

// ===========================================================================
// 7. Menus grow out of the button that opened them
// ===========================================================================
// The "change" campus list and the plan's "More" menu start small at the
// button's middle and grow to full size there. Called when they open
// (campus.js setCampusMenu, map-panel.js foldPlanTools).
function growFrom(menu, button) {
  if (!menu || !button || lessMotion() || !menu.animate) return;
  const m = menu.getBoundingClientRect();
  const b = button.getBoundingClientRect();
  if (!m.width) return;
  menu.style.transformOrigin = Math.round(b.left + b.width / 2 - m.left) + "px " + Math.round(b.top + b.height / 2 - m.top) + "px";
  menu.animate([{ transform: "scale(0.6)", opacity: 0 }, { transform: "none", opacity: 1 }],
               { duration: 170, easing: "cubic-bezier(.2,.8,.3,1)" });
}

// ===========================================================================
// 8. Search boxes: the icon slides aside and the field's line unrolls
// ===========================================================================
// All CSS (motion.css, .picker:focus-within); the icons are in index.html.

// ===========================================================================
// 9. Dragging a course in the plan: it swings with the drag's speed
// ===========================================================================
// The browser's own drag picture can't move, so with a mouse the plan
// draws its own copy of the course under the pointer and tilts it by how
// fast it moves; it settles level when the pointer stops. The drop itself
// is the browser's, as before (plan-share.js).
const BLANK_DRAG_IMAGE = new Image();
BLANK_DRAG_IMAGE.src = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
let dragGhost = null;

document.addEventListener("dragstart", function (event) {
  const item = event.target.closest && event.target.closest("[data-plan-drag]");
  if (!item || !finePointer() || !event.dataTransfer || !event.dataTransfer.setDragImage) return;
  const box = item.getBoundingClientRect();
  const ghost = item.cloneNode(true);
  for (const node of [ghost, ...ghost.querySelectorAll("*")]) {
    for (const name of [...node.getAttributeNames()]) {
      if (name === "id" || name.startsWith("data-") || name === "draggable" || name.startsWith("aria-")) node.removeAttribute(name);
    }
  }
  ghost.classList.add("drag-ghost");
  ghost.setAttribute("aria-hidden", "true");
  ghost.style.width = box.width + "px";
  document.body.appendChild(ghost);
  event.dataTransfer.setDragImage(BLANK_DRAG_IMAGE, 0, 0);
  dragGhost = {
    el: ghost, dx: event.clientX - box.left, dy: event.clientY - box.top,
    x: event.clientX, y: event.clientY, lastX: event.clientX, lastTime: performance.now(), angle: 0, speed: 0,
  };
  moveGhost();
  requestAnimationFrame(tiltGhost);
});

// Chrome reports the pointer on "drag"; Firefox only on "dragover".
function followDrag(event) {
  if (!dragGhost || (event.clientX === 0 && event.clientY === 0)) return;
  dragGhost.x = event.clientX;
  dragGhost.y = event.clientY;
}
document.addEventListener("drag", followDrag);
document.addEventListener("dragover", followDrag);
// The drag is over: "dragend" as a rule; "drop" and the button's release
// too, in case a browser skips "dragend".
function endDragGhost() {
  if (dragGhost) dragGhost.el.remove();
  dragGhost = null;
}
for (const name of ["dragend", "drop", "mouseup"]) document.addEventListener(name, endDragGhost, true);

function moveGhost() {
  const g = dragGhost;
  g.el.style.transform = "translate(" + (g.x - g.dx) + "px, " + (g.y - g.dy) + "px) rotate(" + g.angle.toFixed(2) + "deg)";
}

// Each frame: the speed across the screen sets the lean (up to 12 degrees),
// and the angle eases toward it, so it swings and then settles.
function tiltGhost(now) {
  const g = dragGhost;
  if (!g) return;
  const seconds = Math.max(0.001, (now - g.lastTime) / 1000);
  const speed = (g.x - g.lastX) / seconds;               // px per second, + to the right
  g.speed += (speed - g.speed) * 0.25;
  g.lastX = g.x;
  g.lastTime = now;
  const target = lessMotion() ? 0 : Math.max(-12, Math.min(12, g.speed * 0.012));
  g.angle += (target - g.angle) * 0.2;
  moveGhost();
  requestAnimationFrame(tiltGhost);
}

// ===========================================================================
// Start: the buttons that get these, once the page is ready
// ===========================================================================
magnetic(document.getElementById("plan-autofill"));
magnetic(document.querySelector("#across-form button[type=submit]"));
if (typeof placeViewPill === "function" && typeof currentPrograms !== "undefined" && currentPrograms.length) placeViewPill();
