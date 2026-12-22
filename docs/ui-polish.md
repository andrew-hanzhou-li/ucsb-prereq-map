# Small movements, access and quality of life (December 2026)

Andrew asked for ten micro-interactions from a video, each used where it fits Stepwise, then a WCAG 2.2 AA accessibility pass and any quality-of-life changes worth making ("ease of access is one of the most important things"). The work is on the branch `ui-polish`. It isn't merged or published.

## The ten movements and where they are

Code: `site/motion.js` (one numbered section per movement) and `site/motion.css`. The heart is in `site/saved.js`.

| # | Movement | Where it is | Keyboard and screen reader |
|---|---|---|---|
| 1 | Toggle squash: the knob stretches as it slides, then lands round | The five on/off settings: "Show: electives / every outside course / courses not offered now", and the plan's "transfer student" and "summer quarters" | They stay real checkboxes with `role="switch"`, so Space toggles them and a screen reader says "switch, on" |
| 2 | Hold to confirm: the bar fills while you hold, and drains back if you let go early | "Forget this device" in the Claude chat box, the one delete with no Undo (it replaces a pop-up) | Hold Space, or press twice within 4 seconds (Enter, a click or a screen reader's tap), as the old "Are you sure?" box asked. A screen reader hears "Hold to confirm, or press twice" |
| 3 | Magnetic button: it leans toward the pointer, and its label leans further | "Auto-fill the rest" (the plan's main button) and "Compare" on the campus screen | Nothing changes for the keyboard; mouse and trackpad only |
| 4 | Tab pill glide: the front edge moves first, then the back catches up | The Map / Plan / Transfer links | The current link keeps `aria-current="page"` |
| 5 | Skeleton handoff: the shimmer band leads the skeleton off, and the map appears behind it | Opening a program that takes more than 150 ms to load. A quick load shows no skeleton | The page is marked `aria-busy` while it loads; the skeleton is hidden from screen readers |
| 6 | Button to progress: the button becomes its own progress bar, then turns back | "Read it" in Read your transcript. A PDF fills it page by page ("Page 2 of 3") | The status line says the same in words |
| 7 | Origin-aware menu: it grows out of the button you clicked | The plan's "More" menu and the campus "change" list | Focus and Esc work as before |
| 8 | Search expand: the icon slides aside and the line unrolls from it | The program search and "Find a course" | The box is always there; only its decoration moves |
| 9 | Velocity tilt: a dragged course swings with the drag's speed and settles level | Dragging a course in the plan grid | "Move to" is still the keyboard and touch way to move a course |
| 10 | Liquid heart: it fills like a liquid, sloshes and settles | A new heart beside each program's name, which saves it (see below) | A toggle button (`aria-pressed`) named "Save Economics (B.A.)"; saving is read out |

Rules they all follow:

- Only `transform` and `opacity` move.
- With "reduce motion" on (`prefers-reduced-motion`), nothing moves and the page changes at once.
- The two that follow the pointer (3 and 9) never run on a touch screen.
- A movement never carries meaning on its own. Every state is also in the text, the color or what a screen reader says.

## Choices made, and why

- **Hold to confirm went on one button only.** "Clear plan" and "Clear all marks" keep a single click, because each has an Undo. That was decided before ("Clear no longer asks first" in `docs/PLAN-all-uc.md`, and the comment on `clearPlan()` in `plan-share.js`), and the site tests click those buttons once. If you want holds on them too, it's a small change, but the tests would need to hold instead of click, so it's your call.
- **The heart needed something to save,** and the site had no favorites. Saving a program fits, because students compare majors and come back to them. Saved programs are listed on the front page and kept in this browser only, like marks and plans.
- **The search box doesn't collapse into an icon.** Hiding the program search behind a click would hide the main way to start. The icon and the line move, and the box stays.
- **Colors stay inside the design brief.** The heart is ink, because red and blue mean "needs" and "unlocks" on the map. The hold bar is a pale red, the usual color for a delete. The switch is rounded; the brief's rule against rounded corners is about cards.
- **The design brief's "Motion" rule** now allows these movements, and says the same limits as above (`docs/design-brief.md`).

## Accessibility pass (WCAG 2.2 AA)

How it was checked:

- axe-core 4.14.1, run on every view: the campus screen; the UCSB front page, map (with a course chosen), plan (with the More menu open) and transfer page; the About, Credit and transcript boxes; the front page of each of the other eight campuses; and the five main pages at phone size (375px).
- Reflow at 320px wide and at 640px (200% zoom on a 1280px screen).
- Tab through each page (up to 60 stops), checking that every stop has a visible focus outline.
- Touch target sizes at 375px.

These checks were scripts run during the work; they aren't in the repo (axe-core isn't a project dependency). The `polish` test part repeats the touch-area and phone checks.

What it found: axe reported no WCAG 2.2 AA violations on the branch. Nothing scrolls sideways at 320px or at 200% zoom, and every Tab stop checked has a visible outline. The UI review of December 8 had already fixed focus and announcements.

What changed:

- **44px touch areas on phones and tablets.** Many controls were 21 to 29px tall. On touch screens (`pointer: coarse`) controls now answer across 44 by 44px (a switch through its label), except where another control is closer than that, and in the search boxes. That is WCAG's stricter AAA size; AA asks for 24px, which the site already met. In lists (requirements, menus, the plan grid), the switches and the plan's settings, the rows grew to 44px. In the rest of the header and the plan's tools, the touch area is an invisible layer around the control, so the header doesn't grow and the map and plan still start near the top of a small phone (two existing tests check that). A layer never covers the part of another control you can see: a touch goes to the control under the finger (the `polish` part checks this). The search boxes have no layer, because it would stop a touch from placing the cursor. One limit: on a small phone the header's "Map" link and the plan's "Settings" sit about 20px apart, so their touch areas overlap by about 10px. A touch there still goes to one of the two, never to nothing.
- **"Reduce motion" now reaches everything.** The old rule stopped animations on elements but not on `::before` and `::after`, which the new switch and search line use. They are named in `motion.css`.
- **High contrast mode (Windows):** the switches use system colors, so their state still shows.

## Quality of life

- Saved programs: the heart, and "Saved:" links on the front page.
- Undo after "Clear all marks", as Clear plan already had. Focus moves to Undo, and the line is read out.
- A skip link. The first Tab shows "Skip to the main content", and Enter moves past the header to the heading of the map, plan or list on screen, without changing the address.
- "/" jumps to the search box: the course search on the map, the program search elsewhere, and the comparison box on the campus screen. It does nothing while you type in a box or have a dialog open. The About box mentions it.
- The transcript reader shows its progress page by page on the Read button.

## How to review it

1. Serve the branch and open it:

   ```powershell
   cd $HOME\stepwise-docs; git checkout ui-polish; py -m http.server 8765 -d site
   ```

   Then open http://localhost:8765/#ucsb/economics-ba.

2. Try each movement in the table above.
   - To see the skeleton, slow the network in DevTools (Network, "Slow 4G"), then open another program.
   - To try "Forget this device", open the page with `?claude` (it needs the chat set up).

3. Turn on "reduce motion" (DevTools, Rendering, "Emulate CSS prefers-reduced-motion: reduce") and repeat. Nothing should move, and everything should still work.

4. Try it on a phone, or at phone size with touch on in DevTools. The magnetic button and the tilt should be off, and every control easy to hit.

5. Run the tests:

   ```powershell
   py tests/test_site.py 8765 polish
   ```

   The `polish` part (74 checks) covers each movement, its keyboard path, "reduce motion", touch screens, the saved programs, Undo, the skip link and "/". On the branch, the full site suite passes 2,011 checks with none failing, and the Python suites pass too.

## What isn't verified

- Real screen readers (NVDA, VoiceOver, TalkBack) and real phones. The checks are automated: axe-core, Playwright in Chromium, and touch emulation.
- Firefox and Safari. The drag tilt follows Firefox's `dragover` events, which report the pointer, but no test runs there.
