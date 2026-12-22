/*
  access.js: two keyboard helps (Andrew, 2026-12-17: "ease of access is one
  of the most important things"). Summary: docs/ui-polish.md.

  - The skip link: the first Tab on the page shows "Skip to the main
    content"; Enter moves focus past the header to the heading of what's on
    screen (the map, the plan, the transfer page or the program list).
  - "/" jumps to the search box, as on many sites: the course search on the
    map, otherwise the program search (the comparison box on the campus
    screen). Not while typing, and not in an open dialog.
*/

// The address names the program and view, so the link's own "#" mustn't
// change it: the click is handled here instead.
document.getElementById("skip-link").addEventListener("click", function (event) {
  event.preventDefault();
  focusViewHeading();     // app.js
  const heading = document.activeElement;
  if (heading && heading.scrollIntoView) heading.scrollIntoView({ block: "nearest" });
});

document.addEventListener("keydown", function (event) {
  if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
  if (document.querySelector("dialog[open]")) return;
  const target = event.target;
  if (target.closest && target.closest("input, textarea, select, [contenteditable]")) return;
  // The front page has a course search too, but there the program search comes first.
  const inputs = currentPrograms.length ? ["course-input", "major-input"] : ["major-input", "course-input"];
  const choices = (document.body.classList.contains("choosing-campus") ? ["across-input"] : inputs)
    .map(id => document.getElementById(id));
  const box = choices.find(input => input && !input.disabled && input.offsetParent !== null);
  if (!box) return;
  event.preventDefault();      // or the "/" would be typed into the box
  box.focus();
  box.select();
});
