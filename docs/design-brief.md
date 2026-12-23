# Design brief: direction C, "Timetable"

Chosen 2026-11-27. The mock-ups it came from: `docs/design/c-timetable-*.png`.

## Idea

A plain, dense tool that reads like a printed timetable or a departures board: big type for the thing you choose, small type for the details, space between sections. It should look like it was made for this job, not from a template.

## Type

- **Libre Franklin** only, on every campus (since Dec 23, 2026; six campuses had their own heading face before): 400 for body text, 600 for labels and course codes, 800 for big names (campus list, the chosen major).
- **Tabular figures** (`font-variant-numeric: tabular-nums`) wherever numbers line up: units, totals, GPA, counts.
- **Served from the site** (`site/fonts/`, latin-only woff2, each with its OFL licence), not from Google Fonts: no request leaves the site, and the offline app has its type.
- **Four sizes, no others** (`--big`, `--head`, `--text`, `--small` in `style.css`): 28px for page titles, campus names and step numbers; 20px for section names; 16px for text and course codes; 13px for details. The test part `look` checks every screen.

## Color

| Token | Hex | Use |
|---|---|---|
| `--ink` | `#16181d` | body text, heavy rules |
| `--muted` | `#5b616b` | titles under codes, secondary text |
| `--hair` | `#d8dadf` | thin rules between rows |
| `--paper` | `#ffffff` | background |
| `--hi` | `#f2c230` | "you are here": the current term, the chosen campus number. Never for text on white. |
| `--ok` | `#1f7a3a` | "Ready", taken, requirement met |

The map keeps its working colors: red for "what it needs", blue for "what it unlocks". Nothing else gets color.

## Layout rules

- **Space, not boxes:** courses and sections are set apart by space. A 1px hair rule separates the rows of a table; the 3px rule is only under the header. No box around a course, no dotted rules, no shadows, no cards.
- **Map:** the courses sit in columns, each below the ones it needs, with a big number for each step. Thin gray lines always show the prerequisites (dashed for "one of" two or three; longer lists of choices show when a course is chosen); a line that a longer chain already implies is left out, and no line runs through words (`site/map-routes.js`). Below three columns (phones, and windows under about 1,000px) there is no room for the lines, so they show when a course is chosen.
- **Controls:** one style for each kind. A filled ink button for the screen's one main action, underlined words for the rest, and a line under anything you type in or choose from (boxes for pasting a lot of text keep a thin border). Switches, tabs, checkboxes and buttons share one 3px corner.
- **Header:** the name as a plain wordmark, then the campus name and a "change" link, then Credit / Help / About on the right. A 3px ink rule under it. No tagline.
- **Campus screen:** a numbered list, one campus per row, in UC's own order. Campuses that aren't ready are grey and can't be picked. Keys 1 to 9 pick a ready campus.
- **Plan:** term columns in a dense grid; the current term has the yellow background. An open slot says "Elective" in gray; its title and panel name the list. Requirements as rows with a fraction ("4 / 7") and a thin bar.
- **Phones:** one column; the same rules and type, smaller campus names.

## Copy

- Sentence case everywhere. Buttons name the action.
- Say it once. A screen gets one line of instructions; the rest is in About.
- "Unofficial" is said in the footer and in About (phones have no footer, so there it is in the panel).
- No middots in labels, no arrows on buttons, no ALL-CAPS labels.

## Motion

Only in answer to something the student does: a click, a key, a drag, or a program loading after a click. Andrew asked for ten small movements on 2026-12-17 (`docs/ui-polish.md`); nine of them are the only motion besides the course panel opening.

- Only `transform` and `opacity` move.
- `prefers-reduced-motion` turns all of it off, and the page then changes at once.
- The one that follows the pointer (the drag tilt) never runs on a touch screen.
- Movement never carries meaning alone: each state is also in the text, the color or the screen reader's words.

## Checks before shipping

- The silhouette test: with the text blurred, it should not look like a generic SaaS page.
- The checklist in `PLAN-all-uc.md`, "Design: not looking machine-made".
- Contrast: all text at least 4.5:1 (yellow is only a background behind ink).
