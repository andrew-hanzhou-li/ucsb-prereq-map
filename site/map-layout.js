/*
  map-layout.js: which courses the map shows, and building the page.

  Part of the map (app.js), cut into files by section (the section numbers are
  the map (app.js)'s). All the site's scripts share one set of names, so a function
  here can call one in any other file; only code that runs while the
  page loads must use names from this file or from files loaded before it
  (index.html lists them in order).
*/

// ===========================================================================
// 3. Which courses to show
// ===========================================================================

/*
  The courses on the map:
    - every course in the major (electives only if "Electives" is ticked;
      courses not offered now only if that box is ticked),
    - courses from other departments that the major's required courses need.
      For "one of" prerequisites, nothing extra is added if the major already
      has one of the options (CMPSC 130A needs ECE 139 or PSTAT 120A; ECE 139
      is in Computer Engineering, so PSTAT 120A isn't added). If none of the
      options is in the major, the first one the catalog lists is added.
      "Every outside course" adds all the rest.
  The settings come from the map's Show checkboxes, or from the planner,
  which always wants { electives: false, everyOutside: false, inactive: false }
  (and skipDone or notUsed: see the end of chooseShown).
*/
function mapSettings() {
  return { electives: el.showElectives.checked, everyOutside: el.showOutside.checked, inactive: el.showInactive.checked };
}

// "Math Placement Exam qualifying score, or MATH 4C or MATH 10A": most
// students place in, so a "one of" with a placement exam among its options
// is treated as met (not "AP", which is credit and is entered as such).
// ("Advanced Placement" is taken out first. A pattern with "not after
// advanced" in it stops this whole file in Safari before 16.4.)
function hasPlacementOption(node) {
  return !!node && node.type === "or" &&
    node.items.some(item => item.type === "condition" &&
      /placement|diagnostic (?:test|exam)/i.test((item.text || "").replace(/advanced placement/gi, "")));
}

function chooseShown(settings) {
  const result = new Set();
  for (const course of graph.nodes) {
    if (!course.in_major) continue;
    if (course.status !== "active" && !settings.inactive) continue;
    if (course.role === "elective" && !settings.electives) continue;
    result.add(course.id);
  }
  if (settings.everyOutside) {
    for (const course of graph.nodes) {
      if (!course.in_major && course.status === "active") result.add(course.id);
    }
    return withoutOnlineTwins(result);
  }

  const needed = [];
  function want(code) {
    const course = nodesById[code];
    if (!course || result.has(code) || course.status !== "active") return;
    result.add(code);
    needed.push(code);
  }
  function walk(node) {
    if (!node) return;
    if (node.type === "course") {
      want(node.code);
    } else if (node.type === "and") {
      node.items.forEach(walk);
    } else if (node.type === "or") {
      // A placement exam is the usual way in, so nothing needs adding for it.
      if (hasPlacementOption(node)) return;
      const options = node.items.filter(hasCourses);
      if (!options.length) return;
      const covered = options.some(option => coursesIn(option).some(code => result.has(code)));
      // Otherwise the first option whose courses are all still offered
      // (CMPSC 48 is retired, so CMPSC 189A's "48 or 56 or …" picks 56).
      const offered = options.find(option => coursesIn(option).every(code => nodesById[code] && nodesById[code].status === "active"));
      // (In "Needed first", first of all an option that's planned already, and not failed.)
      const planned = settings.notUsed && options.find(option => coursesIn(option).every(willBeDone));
      if (!covered) walk(planned || offered || options[0]);
    }
  }
  // (The planner passes skipDone: a course already done doesn't need its
  // prerequisites added. Passing CMPSC 16 means no CMPSC 8. notUsed: options
  // the plan does without, so it doesn't need what they need either.)
  for (const course of graph.nodes) {
    if (course.in_major && result.has(course.id) && (course.role === "required" || course.role === "choice")) {
      if (settings.skipDone && isDone(course.id)) continue;
      if (settings.notUsed && settings.notUsed.has(course.id)) continue;
      walk(course.requires);
    }
  }
  // Outside courses can need outside courses of their own (PHYS 7B needs PHYS 7A).
  while (needed.length) {
    const code = needed.pop();
    if (settings.skipDone && isDone(code)) continue;
    walk(nodesById[code].requires);
  }
  return withoutOnlineTwins(result);
}

// A course and its online twin are one card: drop the twin when its base
// course is there too.
function withoutOnlineTwins(codes) {
  for (const code of Array.from(codes)) {
    const base = onlineBase(code);
    if (base && codes.has(base)) codes.delete(code);
  }
  return codes;
}

function coursesIn(node) {
  if (!node) return [];
  if (node.type === "course") return [node.code];
  if (node.type === "condition") return [];
  return node.items.flatMap(coursesIn);
}

/*
  "Pick one of a few" requirements from the major's requirement tree
  (Part 3), e.g. "MATH 2A or 3A". Returns, for each course in one, the
  other options, so its box can say "or MATH 2A".
*/
function findPartners() {
  const result = {};
  function codesOf(item) {
    if (item.type === "course") return item.code ? [item.code] : null;
    if (item.type === "all" && item.items.every(i => i.type === "course" && i.code)) {
      return item.items.map(i => i.code);
    }
    return null;
  }
  function visit(node) {
    if (node.type === "choose" && node.count === 1 && node.items.length >= 2 && node.items.length <= 4) {
      const options = node.items.map(codesOf);
      if (options.every(Boolean)) {
        options.forEach(function (option, i) {
          const others = options.filter((_, j) => j !== i).map(joinCodes);
          for (const code of option) result[code] = others;
        });
        return;
      }
    }
    for (const item of node.items || []) visit(item);
  }
  for (const section of graph.major.sections) visit(section.requirement);
  return result;
}

/*
  A course's prerequisites that are on the map: {from, type, concurrent}.
  type "required" or "alternative" (one option of a "one of"). If a
  prerequisite isn't on the map (an outside course you didn't ask for), we
  look further back through ITS prerequisites, so the chain stays unbroken.

  A "one of" only counts as a choice if more than one of its options is on
  the map. ECE 152A needs "ECE 15A and 10A, or CMPSC 30 or 64"; with
  CMPSC 30 and 64 off the map, ECE 15A and 10A are what this major takes,
  so their arrows are solid, not dashed. (An option that only reaches the
  map by looking back through a hidden course doesn't count while another
  option is on the map itself.)
*/
function prereqsOnMap(code) {
  if (prereqCache[code]) return prereqCache[code];
  const visited = new Set([code]);
  function walk(node) {
    if (!node) return [];
    if (node.type === "course") {
      if (node.code === code) return [];
      if (shown.has(node.code)) {
        return [{ from: node.code, type: "required", concurrent: Boolean(node.concurrent), throughHidden: false }];
      }
      if (nodesById[node.code] && !visited.has(node.code)) {
        visited.add(node.code);
        // Hidden: look further back.
        return walk(nodesById[node.code].requires).map(p => Object.assign({}, p, { throughHidden: true }));
      }
      return [];
    }
    if (node.type === "and") return node.items.flatMap(walk);
    if (node.type === "or") {
      let options = node.items.map(walk).filter(found => found.length);
      const onMapItself = options.filter(found => found.some(p => !p.throughHidden));
      if (onMapItself.length) options = onMapItself;
      if (options.length <= 1) return options[0] || [];
      return options.flat().map(p => Object.assign({}, p, { type: "alternative" }));
    }
    return [];
  }
  const found = {};
  for (const p of walk(nodesById[code] && nodesById[code].requires)) {
    if (!found[p.from] || p.type === "required") found[p.from] = { from: p.from, type: p.type, concurrent: p.concurrent };
  }
  prereqCache[code] = Object.values(found);
  return prereqCache[code];
}

// Everything on the map that leads to a course, all the way back.
function ancestorsOf(code) {
  const result = new Set();
  const stack = [code];
  while (stack.length) {
    for (const p of prereqsOnMap(stack.pop())) {
      if (!result.has(p.from)) {
        result.add(p.from);
        stack.push(p.from);
      }
    }
  }
  return result;
}

// Courses on the map that list this one as a prerequisite.
function unlocksOf(code) {
  return Array.from(shown).filter(other => prereqsOnMap(other).some(p => p.from === code));
}

// ===========================================================================
// 4. Building the page
// ===========================================================================

function bySortKey(a, b) {
  return a.localeCompare(b, "en", { numeric: true });
}

/*
  Steps start from each course's "column" in the graph file (Part 4): the
  number of quarters of prerequisites before it, with upper-division courses
  never placed before the major's first upper-division core course (that's
  what puts ECE 139, which has no course prerequisites, with ECE 152A).

  The column for "MATH 4A or 4AI" counts the earlier of the two, but the map
  may show only MATH 4A. So each course is then pushed below the
  prerequisites it actually shows (to the same step, for "may be taken at
  the same time"), and below the earliest option of each "one of"
  (afterOneOfs). Only steps that have a course in them are numbered.
*/
function assignSteps(codes) {
  const level = {};
  for (const code of codes) level[code] = nodesById[code].column;
  for (let pass = 0; pass < codes.length; pass++) {
    let moved = false;
    for (const code of codes) {
      let needed = afterOneOfs(code, level);
      for (const p of prereqsOnMap(code)) {
        if (p.type !== "required" || level[p.from] === undefined) continue;
        needed = Math.max(needed, level[p.from] + (p.concurrent ? 0 : 1));
      }
      if (level[code] < needed) {
        level[code] = needed;
        moved = true;
      }
    }
    if (!moved) break;
  }
  return level;
}

/*
  The first level a course can have after the "one of"s it needs: below the
  option that comes first. (UCSD's PHYS 2A needs MATH 20A, 20B or 20C, so it
  goes below MATH 20A.) Only options with all their courses on the map count.
  An exam, consent or another non-course option, or an elective (it has no
  step), doesn't hold a course back.
*/
function afterOneOfs(code, level) {
  function after(node) {
    if (node.type === "condition") return 0;
    if (node.type === "course") {
      if (needsFirst(node, code)) return Infinity;
      return level[node.code] === undefined ? 0 : level[node.code] + (node.concurrent ? 0 : 1);
    }
    if (node.type === "and") return Math.max(...node.items.map(after));
    const onMap = node.items.filter(item => coursesIn(item).every(c => shown.has(c)));
    return Math.min(...onMap.map(after));
  }
  function oneOfs(node) {
    if (!node || !node.items) return [];
    return node.type === "or" ? [node] : node.items.flatMap(oneOfs);
  }
  return Math.max(0, ...oneOfs(nodesById[code].requires).map(after).filter(Number.isFinite));
}

// Does this option need `code` itself first? Then it can't be the way into
// `code`, and pushing one below the other would never end. A lecture and lab
// that must be taken together are fine: they share a step.
function needsFirst(option, code) {
  if (option.code === code) return true;
  const seen = new Set();
  const stack = [{ code: option.code, earlier: !option.concurrent }];
  while (stack.length) {
    const at = stack.pop();
    for (const p of prereqsOnMap(at.code)) {
      const earlier = at.earlier || !p.concurrent;
      if (p.from === code && earlier) return true;
      if (p.from === code || seen.has(p.from + earlier)) continue;
      seen.add(p.from + earlier);
      stack.push({ code: p.from, earlier: earlier });
    }
  }
  return false;
}

function core() {
  return Array.from(shown).filter(code => nodesById[code].role !== "elective");
}

function electiveGroups() {
  const groups = {};
  for (const code of shown) {
    const course = nodesById[code];
    if (course.role !== "elective") continue;
    const key = course.groups[0] || "Electives";
    (groups[key] = groups[key] || []).push(code);
  }
  return groups;
}

function draw() {
  shown = chooseShown(mapSettings());
  partners = findPartners();
  prereqCache = {};

  const coreCodes = core();
  const level = assignSteps(coreCodes);
  const columns = Array.from(new Set(coreCodes.map(code => level[code]))).sort((a, b) => a - b);
  stepOf = {};
  for (const code of coreCodes) stepOf[code] = columns.indexOf(level[code]) + 1;

  let html = '<svg class="arrows" aria-hidden="true"><defs>' +
             arrowHead("head-needs") + arrowHead("head-chain") + arrowHead("head-unlocks") + "</defs></svg>";
  html += mapHeader();

  columns.forEach(function (column, i) {
    const codes = coreCodes.filter(code => level[code] === column)
      .sort((a, b) => (roleRank(a) - roleRank(b)) || bySortKey(a, b));
    html += '<section class="row step-row"><h3 class="row-label"><span class="visually-hidden">' + stepName(i + 1) +
            '</span><span aria-hidden="true">' + (i + 1) + "</span></h3>" +
            '<div class="grid">' + codes.map(boxHtml).join("") + "</div></section>";
  });

  const groups = electiveGroups();
  for (const key of Object.keys(groups).sort(bySortKey)) {
    const codes = groups[key].sort((a, b) => (nodesById[a].column - nodesById[b].column) || bySortKey(a, b));
    const rule = describeGroupRule(key);
    html += '<section class="row elective-row"><h3 class="row-label">' + escapeHtml(groupTitle(key)) +
            ' <span class="row-count">' + codes.length + " courses" + (rule ? "; " + escapeHtml(rule) : "") +
            "</span></h3>" + '<div class="grid">' + codes.map(boxHtml).join("") + "</div></section>";
  }

  // Huge lists ("any upper-division course in Letters and Science") from
  // Part 4 stay as one card each.
  if (el.showElectives.checked && graph.pools.length) {
    html += '<section class="row elective-row"><h3 class="row-label">Open-ended electives</h3><div class="grid">';
    for (const pool of graph.pools) {
      html += '<button type="button" class="box kind-pool" data-pool="' + escapeHtml(pool.id) + '">' +
              '<span class="line strong">' + escapeHtml(pool.list_name || pool.label) + "</span>" +
              '<span class="line">Choose from ' + pool.courses.length + " courses</span></button>";
    }
    html += "</div></section>";
  }
  if (!shown.size && !graph.pools.length) {
    html += '<p class="map-note">Nothing to show with these settings. Tick "Electives" or "Courses not offered now" above.</p>';
  }

  keepFocus(el.stage, function () { el.stage.innerHTML = html; });     // map-panel.js
  mapSize = "";
  arrangeMap();          // map-routes.js
  drawQuietLines();
  resetKeyboardBox();

  if (selected && (shown.has(selected) || nodesById[selected])) {
    focusOn(selected);
  } else if (selected && selected.startsWith("pool-")) {
    focusOn(null);
  } else {
    selected = null;
    focusOn(null);
  }
}

// The line at the top of a map: how to use it. What the marks mean is in the
// About box, and on phones also behind "How to read this".
let howToReadOpen = false;

function mapHeader() {
  return '<div class="map-head' + (howToReadOpen ? " open" : "") + '">' +
    '<p><span class="wide-only">' + (Object.keys(stepOf).length ? "Read down the steps. " : "") +
    "Point at a course, or use the arrow keys, to see its chain. " +
    (hasAnyCredit() ? "Your AP and college credit counts as taken. " : "Have AP or college credit? ") +
    '<button type="button" class="text-button" data-open-credit>' + (hasAnyCredit() ? "Change it" : "Add it") + "</button>.</span>" +
    '<span class="narrow-only">Tap a course to see what it needs and unlocks. ' +
    '<button type="button" class="text-button" data-how-to-read aria-expanded="' + howToReadOpen + '">' +
    (howToReadOpen ? "Hide the key" : "How to read this") + "</button></span></p>" +
    '<p class="map-key narrow-only">In <span class="red">red</span>, what it needs; in <span class="blue">blue</span>, what it unlocks. ' +
    "† from another department. <span class=\"ok\">✓</span> taken; <span class=\"ok\">next</span>, ready to take." +
    (el.showInactive.checked ? " Grayed: not offered now." : "") + "</p>" +
    '<p class="credit-invite map-key narrow-only">' + (hasAnyCredit()
      ? "Your AP and college credit counts as taken. "
      : "Have AP or college credit? ") +
    '<button type="button" class="text-button" data-open-credit>' + (hasAnyCredit() ? "Change it" : "Add it") +
    "</button>, and the map treats those courses as done.</p></div>";
}

// "Step one", "Step two"… (numbers past twelve).
const STEP_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
function stepName(n) {
  return "Step " + (STEP_WORDS[n - 1] || n);
}

function roleRank(code) {
  const order = { required: 0, choice: 1, elective: 2, prerequisite: 3 };
  return order[nodesById[code].role];
}

function boxHtml(code) {
  return '<button type="button" class="' + boxClasses(code) + '" data-code="' + escapeHtml(code) + '">' +
         boxInnerHtml(code) + "</button>";
}

function boxInnerHtml(code) {
  const course = nodesById[code];
  let html = '<span class="line strong">' + (isDone(code) ? "✓ " : "") + escapeHtml(code) + "</span>" +
             '<span class="line title">' + escapeHtml(course.title || "") + "</span>";
  let tag = "";
  if (isRetired(code)) tag = course.last_catalog ? "retired (last listed " + course.last_catalog + ")" : "retired";
  else if (course.status !== "active") tag = "not offered now";
  else if (course.role === "choice" && partners[code]) tag = "or " + partners[code].join(" or ");
  if (tag) html += '<span class="line tag">' + escapeHtml(tag) + "</span>";
  const twin = onlineTwin(code);
  if (twin && !shown.has(twin)) html += '<span class="line tag">' + escapeHtml("or online " + twin) + "</span>";
  if (course.programs && course.programs.length > 1) {
    html += '<span class="line tag both">counts toward ' + (course.programs.length === 2 ? "both" : course.programs.length) + "</span>";
  }
  return html;
}

function boxClasses(code) {
  const course = nodesById[code];
  const classes = ["box", "role-" + course.role];
  if (course.status !== "active") classes.push("inactive");
  if (isRetired(code)) classes.push("retired");
  const progress = progressOf(code);
  if (progress) classes.push(progress);
  return classes.join(" ");
}

// ["MATH 2A", "MATH 2B"] -> "MATH 2A + 2B"
function joinCodes(codes) {
  let text = codes[0];
  const subject = codes[0].replace(/\s*\S+$/, "");
  for (const code of codes.slice(1)) {
    text += " + " + (code.startsWith(subject + " ") ? code.slice(subject.length + 1) : code);
  }
  return text;
}

function groupTitle(key) {
  // "Statistical Science (minor) — UPPER DIVISION: Electives" -> "Statistical Science (minor): Electives"
  const dash = key.indexOf(" — ");
  if (dash >= 0) return key.slice(0, dash) + ": " + groupTitle(key.slice(dash + 3));
  // "UUPPER-DIVISION MAJOR: D." -> "Area D electives"; "...: Computer Engineering electives" -> that.
  const parts = key.split(": ");
  const label = parts.length > 1 ? parts.slice(1).join(": ") : readable(parts[0]);
  if (label.length <= 3) return "Area " + label.replace(".", "") + " electives";
  return label;
}

// The rule behind an elective list ("complete at least 6"), found in the
// major's requirement tree the same way build_graph.py labeled the groups.
function describeGroupRule(key) {
  let found = "";
  function visit(node, section, label) {
    if (found || node.type === "course" || node.type === "text") return;
    const here = node.label || label;
    const name = section + (here && here !== section ? ": " + here : "");
    if (name === key && (node.type === "choose" || node.type === "units")) {
      found = node.type === "units"
        ? "earn at least " + node.units + " units"
        : "complete at least " + node.count;
      return;
    }
    for (const item of node.items || []) visit(item, section, here);
  }
  for (const section of graph.major.sections) visit(section.requirement, section.name, "");
  return found;
}

