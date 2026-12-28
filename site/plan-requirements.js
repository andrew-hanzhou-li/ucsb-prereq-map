/*
  plan-requirements.js: requirements and progress in the Plan view.

  Part of the Plan view (planner.js), cut into files by section (the section numbers are
  the Plan view (planner.js)'s). All the site's scripts share one set of names, so a function
  here can call one in any other file; only code that runs while the
  page loads must use names from this file or from files loaded before it
  (index.html lists them in order).
*/

// ===========================================================================
// 4. Requirements and progress
// ===========================================================================

/*
  Progress through a requirement, as { have, need }:
    course           need 1; have 1 if it's done or planned (and not failed)
    all of           the sum of its parts
    choose N         need N; have = how many of its parts are complete
                     (or planned), plus elective slots for it, up to N
    N units from     need N units; have = units done or planned, up to N
    text             nothing to count
*/
/*
  Each course counts toward one requirement. "Two lab courses" and "five
  electives, labs included" are two groups that share courses; counted on
  their own, two labs would fill both and the student would look done three
  courses early. So before counting, every course done or planned is given
  to one group:
    - groups are a single required course, a "choose N" list (its courses),
      or an "N units from" list (every course inside it);
    - the narrowest group goes first (a required course before a list of
      40), so a course lands where it's needed most;
    - a list takes only as many courses as it needs, leaving the rest free.
      Its elective slots fill places too: a course goes to a list still
      short before one that is full with slots.
  Going one group at a time can still give a course to the wrong list, so
  after that, a list left short takes a course from another list that has
  something else to use, or from a track the student isn't following
  (countProgram).
  Each program of a double major is counted on its own: a course may count
  toward both majors.
  An AP exam that counts as one of several courses counts once too: when
  MATH 2A counts, the same exam's MATH 3A doesn't (examSpent, student.js).
  A requirement that needs both still needs MATH 3A taken (stillToTake).
  The result maps a course's place in the tree ("s1.3.0") to true, and a
  units list's place to the courses it took.
*/
let activeAllocation = null;    // set while drawing, so it's worked out once

// (The last answer is kept: Auto-fill asks many times between two changes.)
let lastAllocation = { graph: null, state: "", counted: null };

function allocateCourses() {
  const state = JSON.stringify([plan, Array.from(taken), credit, creditTable !== null, autoFilling]);
  if (lastAllocation.graph !== graph || lastAllocation.state !== state) {
    lastAllocation = { graph: graph, state: state, counted: bestAllocation() };
  }
  return lastAllocation.counted;
}

// Davis's Calculus BC counts as MAT 017A, or as 021A and 021B. Where the
// first course listed (017A) shuts out a pair that fills more places, count
// the pair instead: it's what the student would choose.
function bestAllocation() {
  let best = allocateWith([]);
  if (!best.sameExam.size) return best;
  const filled = counted => Object.values(counted).flat().length;
  for (const pair of examChoices().flat().filter(option => option.length > 1)) {
    const other = allocateWith(pair);
    if (filled(other) > filled(best)) best = other;
  }
  return best;
}

// (`first`: courses a list counts before its others.)
function allocateWith(first) {
  const sectionsByProgram = {}, limitsOf = {};
  const labels = (graph.major.programs || []).map(p => p.label);
  graph.major.sections.forEach(function (section, i) {
    const program = labels.length > 1 ? (labels.find(l => section.name.startsWith(l + " — ")) || "") : "";
    (sectionsByProgram[program] = sectionsByProgram[program] || []).push(["s" + i, section.requirement]);
    limitsOf[program] = programLimits(program);
  });
  const counted = {};
  const somewhere = new Set();
  Object.defineProperty(counted, "somewhere", { value: somewhere });   // every course counted anywhere
  const sameExam = new Set();
  Object.defineProperty(counted, "sameExam", { value: sameExam });   // left out: another course of its AP exam counts
  const toTake = new Set();
  Object.defineProperty(counted, "toTake", { value: toTake });       // of those, the ones their program counts nowhere
  const noCredit = new Map();
  Object.defineProperty(counted, "noCredit", { value: noCredit });   // left out: earns no credit beside this other course
  const atMost = {};
  Object.defineProperty(counted, "atMost", { value: atMost });       // courses of which a shared limit counts only a part
  const inShared = new Map();
  Object.defineProperty(counted, "inShared", { value: inShared });   // how much each shared limit has
  for (const [program, sections] of Object.entries(sectionsByProgram)) {
    const result = countProgram(sections, first, limitsOf[program]);
    Object.assign(counted, result.counted);
    Object.assign(atMost, result.counted.atMost);
    result.inShared.forEach((amount, limit) => inShared.set(limit, amount));
    result.somewhere.forEach(code => somewhere.add(code));
    result.noCredit.forEach((other, code) => { if (!result.somewhere.has(code)) noCredit.set(code, other); });
    result.sameExam.forEach(code => {
      sameExam.add(code);
      if (!result.somewhere.has(code) && !plannedAs(code)) toTake.add(code);
    });
  }
  return counted;
}

// A course the student has only from an AP exam that already counts as another
// course: prerequisites call it done, but a requirement that needs both still
// needs this one taken, so it can be planned.
function stillToTake(code) {
  return allocateCourses().toTake.has(code);
}

// Nothing left to plan for this course?
function settled(code) {
  return inPlanOrDone(code) && !stillToTake(code);
}

/*
  Give a program's courses to its groups, then mend what going group by group
  got wrong. A list left short takes a course another list holds, if that
  leaves no list with less than before: the other list has a different course
  to use (POL S 121 counts for International Relations, so POL S 120 can
  count for American Politics), or is a track the student isn't following.
  Every try is filled again from the start under the same rules (limits, one
  place per course, AP exams), so a mended count is as strict as the first.
  Most short lists can't be raised, and canBeRaised sees that without trying.
  The other searches end after MOST_MOVES tries.
*/
const MOST_MOVES = 200;

function countProgram(sections, first, limits) {
  const lists = requirementGroups(sections, limits);
  // (Worked out once: the lists below are filled many times.)
  const codes = lists.groups.flatMap(g => g.options).flatMap(o => [o].concat(o.with || [])).map(o => o.code);
  lists.planned = new Set(codes.filter(countsInPlan));
  lists.sameAs = new Map(codes.map(code => [code, codesOf(code)[0]]));
  lists.slotsIn = new Map(lists.groups.map(g => [g, slotsOf(g.key)]));
  // (Only what's done or planned matters from here on: a list can name 300 courses.)
  for (const group of lists.groups) {
    if (group.kind !== "course") group.options = asTaken(group.options.filter(option => lists.planned.has(option.code)));
  }
  const tops = listsInside(sections.filter(([key]) => !graph.major.sections[Number(key.slice(1))].optional));
  let best = fillGroups(lists, first, []);
  best.have = tops.map(top => progressWith(top.node, top.key, best.counted).have);
  if (tops.every((top, i) => best.have[i] >= top.need)) return best;
  const options = lists.groups.flatMap(g => g.options).filter(option => lists.planned.has(option.code));
  // (As if every course counted everywhere: the most each part of a list could have.)
  const everywhere = {};
  lists.groups.forEach(g => g.options.forEach(o => [o].concat(o.with || []).forEach(place => {
    everywhere[place.key] = g.kind === "units" ? g.options.map(x => x.code) : true;
  })));
  const found = { lists: lists, options: options, everywhere: everywhere, tops: tops, first: first };
  for (let raised = true; raised;) {
    raised = false;
    tops.forEach(function (top, i) {
      lists.moves = 0;
      const next = best.have[i] < top.need && canBeRaised(found, best, i) && raiseList(found, best, i, [], 2);
      if (next) { best = next; raised = true; }
    });
  }
  return best;
}

// A list that names a course under two codes counts it under the one the student
// has: GEOG M125 is also ENVIRON M125, but with GEOG M127 it's a second Geography
// course, and UCLA's International Development Studies takes one from each department.
function asTaken(options) {
  const own = new Set(options.map(o => o.code).filter(code => !heldAs(code)));
  return options.filter(option => own.has(option.code) || !codesOf(option.code).some(code => own.has(code)));
}

// The lists (and required courses) reached through "all of" only: of a
// program's sections, what every student must complete.
function listsInside(nodes) {
  const tops = [];
  (function visit(inside) {
    for (const [key, node] of inside) {
      if (node.optional || node.type === "text") continue;
      if (node.type === "all") visit(node.items.map((item, i) => [key + "." + i, item]));
      else tops.push({ key: key, node: node, need: progressWith(node, key, {}).need });
    }
  })(nodes);
  return tops;
}

// The parts of a list that each fill a place in it: its courses, pairs and
// lists, and for a "one of" inside it, that one's parts.
function partsOf(node, key) {
  if (node.type === "units" || node.type === "course") return [{ node: node, key: key }];
  return (node.items || []).flatMap((item, i) => item.type === "choose" && item.count === 1
    ? partsOf(item, key + "." + i) : [{ node: item, key: key + "." + i }]);
}

/*
  Can list number `i` be raised at all? It needs a course from another list,
  which needs one in return, and so on, until one of them takes a course that is
  free: planned, but counted nowhere, or where nothing is lost without it. If
  none can be reached, every swap leaves some list shorter. The answer is also
  yes where a swap alone could help, so that raiseList tries:
    - a list with limits, or one counted as shared;
    - a list with more units than it needs, or a place filled by two courses;
    - a 4-unit course of a list counted in courses, for a 2-unit one of a list
      counted in units.
*/
function canBeRaised(found, start, i) {
  const { tops, lists } = found;
  const isIn = (key, top) => key === top.key || key.startsWith(top.key + ".");
  const known = {};
  const shorterWithout = function (key, code) {      // the lists that are
    const place = key + " " + code;
    if (known[place]) return known[place];
    const without = Object.assign({}, start.counted, { [key]: start.counted[key] === true ? false : start.counted[key].filter(c => c !== code) });
    return known[place] = tops.map((top, j) => j).filter(j => isIn(key, tops[j]) && progressWith(tops[j].node, tops[j].key, without).have < start.have[j]);
  };
  const reached = new Set([i]);
  const swaps = { choose: [], units: [] };      // units of the courses a list in courses, or in units, could give the other kind
  for (const j of reached) {      // (it grows on the way)
    const top = tops[j];
    const inside = lists.groups.filter(g => isIn(g.key, top));
    const plain = inside.every(g => !(g.limits || []).length && !g.shared.length && !g.minUnits && !g.eachUnits && !g.share && g.options.every(o => !o.with && (o.weight || 1) === 1));
    if (!plain || !inside.length) return true;      // (no list of its own: a pair, inside the list that names it)
    const slots = inside.flatMap(g => lists.slotsIn.get(g));
    const courses = inside.flatMap(g => g.kind === "units" ? start.counted[g.key] || [] : g.options.filter(o => start.counted[o.key]).map(o => o.code));
    if (top.node.type === "units" ? totalUnits(courses) + slots.reduce((sum, e) => sum + slotUnits(e), 0) > top.need
                                  : courses.length + slots.length > start.have[j]) return true;
    for (const option of inside.flatMap(g => g.options)) {
      if (!lists.planned.has(option.code) || isCountedAt(start.counted, option)) continue;
      const held = start.usedAt[lists.sameAs.get(option.code)] || [];
      const losers = held.flatMap(([key, code]) => shorterWithout(key, code));
      if (!losers.length) return true;
      // (A course required by name: its list has no other to take.)
      if (losers.some(k => tops[k].node.type === "course")) continue;
      losers.forEach(k => {
        reached.add(k);
        if ((tops[k].node.type === "units") !== (top.node.type === "units")) swaps[tops[k].node.type].push(unitsOf(option.code));
      });
    }
  }
  return swaps.choose.length > 0 && swaps.units.length > 0 && Math.max(...swaps.choose) > Math.min(...swaps.units);
}

/*
  Try to add to list number `i`, which is short, without taking from the
  others. `tried` are the courses already on the move; `depth` is how many
  more lists may pass a course on. Returns the new count, or null.
*/
function raiseList(found, start, i, tried, depth) {
  const top = found.tops[i];
  for (const part of partsOf(top.node, top.key)) {
    // (A track the student has too few courses for can't fill a place.)
    const most = progressWith(part.node, part.key, found.everywhere);
    if (part.key !== top.key && most.have < most.need) continue;
    if (part.node.type === "all") {
      const next = raiseTrack(found, start, i, part, tried, depth);
      if (next && next.have[i] > start.have[i]) return next;
      continue;
    }
    const has = result => progressWith(part.node, part.key, result.counted).have;
    const options = found.options.filter(o => o.key === part.key || o.key.startsWith(part.key + "."));
    let now = start;
    // (A list that lacks two courses needs both before it fills its place.)
    for (const option of options) {
      if (tried.includes(option.code) || isCountedAt(now.counted, option)) continue;
      if (found.lists.moves >= MOST_MOVES) return null;
      const next = moveCourse(found, now, option, tried, depth);
      if (!next || has(next) <= has(now)) continue;
      now = next;
      if (now.have[i] > start.have[i]) return now;
    }
  }
  return null;
}

// A track (or a pair) in list number `i` fills its place only when each of its
// lists is full. So they are raised one by one, as lists that may not lose a
// course to another. (List `i` itself is worked out only at the end if it has
// nothing to lose: with a major's three tracks that is most of the work.)
function raiseTrack(found, start, i, track, tried, depth) {
  const later = { key: track.key + " its list", node: { type: "text" }, need: 0 };
  const tops = found.tops.map((top, j) => j === i && start.have[i] === 0 ? later : top).concat(listsInside([[track.key, track.node]]));
  const inside = Object.assign({}, found, { tops: tops });
  let now = Object.assign({}, start, { have: tops.map((top, j) => j < found.tops.length ? start.have[j] : progressWith(top.node, top.key, start.counted).have) });
  for (let j = found.tops.length; j < tops.length; j++) {
    while (now && now.have[j] < tops[j].need) now = canBeRaised(inside, now, j) && raiseList(inside, now, j, tried, depth);
    if (!now) return null;
  }
  const have = now.have.slice(0, found.tops.length);
  have[i] = progressWith(found.tops[i].node, found.tops[i].key, now.counted).have;
  return Object.assign({}, now, { have: have });
}

function isCountedAt(counted, option) {
  return counted[option.key] === true || (counted[option.key] || []).includes(option.code);
}

// Count a course at `option`, and find the list that loses it another one.
// null if a list would be left with less than it had.
function moveCourse(found, start, option, tried, depth) {
  found.lists.moves += 1;
  let next = fillGroups(found.lists, found.first, [option].concat(start.places));
  // (A list that counts the same courses has the same count, so only the others are worked out.)
  const changed = Object.keys(Object.assign({}, start.counted, next.counted))
    .filter(key => String(start.counted[key]) !== String(next.counted[key]));
  next.have = found.tops.map((top, i) => changed.some(key => key === top.key || key.startsWith(top.key + "."))
    ? progressWith(top.node, top.key, next.counted).have : start.have[i]);
  const loser = () => next.have.findIndex((have, i) => have < start.have[i]);
  while (loser() >= 0) {
    next = depth > 0 && raiseList(found, next, loser(), tried.concat(option.code), depth - 1);
    if (!next) return null;
  }
  return next;
}

/*
  Shared limits: "no more than 8 units of 195, 198 and 199 may be applied toward
  the major". A list's own limits are for that list. These stand on the program
  (graph.major.limits) or on an "all of", and hold for all the lists inside it
  together: each course counts once in them, however many lists it's in.
*/
function programLimits(label) {
  const program = graph.major.programs && graph.major.programs.length > 1 ? graph.major.programs.find(p => p.label === label) : graph.major;
  return (program && program.limits) || [];
}

// A program's groups (described above), the narrowest first, and the places
// of its "one of" choices. (`limits`: the program's shared ones.)
function requirementGroups(sections, limits) {
  const groups = [];
  const oneOf = new Set();      // places of "one of" choices: their options never meet
  // A requirement marked may_share ("the practicum may be the same course
  // as Field Research") counts its courses without using them up.
  // `outright`: reached only through "all of" groups. A course required
  // outright in two places (PSTAT 120A-B in Mathematics BA's core and its
  // statistics concentration) is taken once and counts in both.
  function visit(node, key, share, outright, shared) {
    if (!node || node.optional) return;
    if (node.type === "all" && node.limits) shared = shared.concat(node.limits);
    const from = groups.length;
    addGroups(node, key, share, outright, shared);
    groups.slice(from).forEach(g => { g.shared = g.shared || shared; });
  }
  function addGroups(node, key, share, outright, shared) {
    share = share || !!node.may_share;
    outright = outright !== false && node.type !== "choose" && node.type !== "units";
    if (node.type === "choose" && node.count === 1) oneOf.add(key);
    if (node.type === "course") {
      if (node.code) groups.push({ kind: "course", key: key, need: 1, share: share, outright: outright,
                                   options: [{ code: node.code, key: key }] });
      return;
    }
    if (!node.items) return;
    const kept = withoutTwins(node.items);
    if (node.type === "units") {
      const options = coursesInRequirement(node).map(code => ({ code: code, key: key }));
      groups.push({ kind: "units", key: key, need: node.units, share: share, options: options, limits: node.limits || [], eachUnits: node.each_units || 0 });
      return;
    }
    if (node.type === "choose") {
      const options = [];
      const hasRules = Boolean((node.limits || []).length || node.min_units || node.each_units);
      node.items.forEach(function (item, i) {
        if (!kept.includes(item)) return;
        // (A course may stand for a series: Japanese 100S counts as 100A-B-C.)
        if (item.type === "course") { if (item.code) options.push({ code: item.code, key: key + "." + i, weight: item.weight || 1 }); }
        else if (hasRules && isSmallGroup(item)) options.push(...smallGroupOptions(item, key + "." + i));
        else visit(item, key + "." + i, share, false, shared);
      });
      if (options.length) groups.push({ kind: "choose", key: key, need: node.count, share: share, options: options,
                                        limits: node.limits || [], minUnits: node.min_units || 0, eachUnits: node.each_units || 0 });
      return;
    }
    node.items.forEach((item, i) => { if (kept.includes(item)) visit(item, key + "." + i, share, outright, shared); });
  }
  sections.forEach(([key, requirement]) => visit(requirement, key, false, true,
    graph.major.sections[Number(key.slice(1))].optional ? [] : limits || []));
  groups.forEach(g => g.options.forEach(option => { option.group = g; }));
  groups.forEach((g, order) => { g.order = order; });
  // (On a tie, a course required by name goes before a list that also
  // names it: CIVENG 93 is required outright, and is also one option of a
  // "two of" list whose other options are lists of their own.)
  const rank = g => g.kind === "course" ? 0 : 1;
  groups.sort((a, b) => (a.options.length - b.options.length) || (rank(a) - rank(b)) || (a.order - b.order));
  return { groups: groups, oneOf: oneOf };
}

/*
  A list with limits or a unit minimum counts the courses of a cross-listed
  "one of" (UWP 101, 101V or 101Y) or of a pair (a lecture and its lab)
  itself, so its rules see them. Such an option also has:
    place   the "one of" or pair, which fills one place
    names   every course of the "one of"
    with    the pair's other courses, taken together with the first
*/
function isSmallGroup(item) {
  return (item.type === "all" || (item.type === "choose" && item.count === 1)) && !item.optional && !item.may_share &&
         item.items.length > 0 && item.items.every(c => c.type === "course" && c.code);
}

function smallGroupOptions(item, key) {
  const kept = withoutTwins(item.items);
  const courses = item.items.map((c, i) => ({ code: c.code, key: key + "." + i, place: key })).filter((c, i) => kept.includes(item.items[i]));
  if (item.type === "all") return [Object.assign({}, courses[0], { with: courses.slice(1) })];
  return courses.map(c => Object.assign({}, c, { names: courses.map(other => other.code) }));
}

/*
  Give each course to the groups in order. Returns { counted, somewhere,
  sameExam, places }: `places` are the options taken, each { code, key }.
  `kept` are options to take before all others, in order: the ones of an
  earlier count, with the course to move in front (its old place is then
  refused, because a course counts once).
*/
function fillGroups(lists, first, kept) {
  const { groups, oneOf } = lists;
  const counted = {};
  const countedSomewhere = new Set();
  const choices = examChoices();
  const sameExam = new Set();
  const noCredit = new Map();
  const usedAt = {};      // course -> the places it already counts, [key, code]
  const same = code => lists.sameAs.get(code);     // (all codes of a course are one course)
  // Two places in different options of one "one of" choice can share a
  // course: MATH 20D is in both "MATH 20A-E" and "honors MATH 31AH-CH +
  // 20D", and a student takes only one of the two.
  function apart(a, b) {
    const x = a.split("."), y = b.split(".");
    let i = 0;
    while (i < x.length && i < y.length && x[i] === y[i]) i += 1;
    return i < x.length && i < y.length && oneOf.has(x.slice(0, i).join("."));
  }
  const outrightAt = new Set();
  const places = [];      // everything counted, in order
  const coursesOf = option => [option].concat(option.with || []);      // (a pair: both)
  const countedBeside = option => places.flatMap(coursesOf).filter(place => !apart(place.key, option.key)).map(place => place.code);
  const spent = option => choices.length > 0 && examSpent(option.code, countedBeside(option), choices);
  const rivalOf = option => (graph.one_credit || []).length > 0 ? withoutCredit(option.code, countedBeside(option)) : null;
  const free = (code, key, outright) => (usedAt[same(code)] || []).filter(([other]) =>
    !apart(other, key) && !(outright && outrightAt.has(other))).length < timesHeld(code);
  // Each list's count so far, and how many of each limit's courses it has.
  // (Its elective slots fill places from the start.)
  const slotsIn = lists.slotsIn;
  const unitsIn = slots => slots.reduce((sum, e) => sum + slotUnits(e), 0);
  const state = new Map(groups.map(g => [g, { got: g.kind === "units" ? unitsIn(slotsIn.get(g)) : slotsIn.get(g).length,
                                              units: unitsIn(slotsIn.get(g)), usedIn: (g.limits || []).map(() => 0), has: [] }]));
  // Is a course one of a limit's? (Merced's PHIL 110A is also COGS 110A, so
  // it can count as that one, and "at most one Philosophy course" leaves it out.)
  const inLimit = (limit, option) => limit.most !== undefined && option.names ? option.names.every(code => limit.codes.includes(code))
                                                                              : coursesOf(option).some(c => isOfLimit(limit, c.code));
  // How much a course adds to a limit: units for "up to 8 units of CS 188",
  // else one course (or the series it stands for).
  const measure = (limit, option) => limit.units ? totalUnits(coursesOf(option).map(c => c.code).filter(code => isOfLimit(limit, code)))
                                                 : (option.weight || 1);
  // A list is full at its count, or past it while a unit minimum ("six courses,
  // 24 units") isn't met yet, or an "at least" (which slots can't meet).
  const full = function (group) {
    const { got, units, usedIn } = state.get(group);
    return got >= group.need && !(group.minUnits && units < group.minUnits) &&
           (group.limits || []).every((limit, i) => limit.least === undefined || usedIn[i] >= limit.least);
  };
  // The shared limits: how much each has so far, and of which courses.
  const inShared = new Map();
  Object.defineProperty(counted, "atMost", { value: {} });
  const sharedState = limit => inShared.get(limit) || { amount: 0, has: new Set() };
  const newTo = (limit, group, option) => coursesOf(option).map(c => c.code).filter(code => isOfLimit(limit, code) &&
    (!sharedState(limit).has.has(same(code)) || (timesHeld(code) > 1 && !group.share)));
  const adds = (limit, group, option) => {
    const codes = newTo(limit, group, option);
    return limit.units ? totalUnits(codes) : codes.length ? option.weight || 1 : 0;
  };
  // (In a list counted in units, what is left of a unit limit counts: 4 units of a
  // 5-unit course after 4 of 8.)
  const fitsShared = (group, option) => group.shared.every(limit => limit.most === undefined || !adds(limit, group, option) ||
    (group.kind === "units" && limit.units ? sharedState(limit).amount < limit.most : sharedState(limit).amount + adds(limit, group, option) <= limit.most));
  const allowed = function (group, option) {
    if (!fitsShared(group, option)) return false;
    const { got, usedIn } = state.get(group);
    const step = group.kind === "units" ? unitsOf(option.code) : (option.weight || 1);
    return (group.limits || []).every(function (limit, i) {
      const inside = inLimit(limit, option);
      // (In a list counted in units, a unit cap counts what's left of it: an
      // 8-unit EE BIOL 124A counts 4 under "only 4 units of 124A".)
      if (limit.most !== undefined) return !inside || (group.kind === "units" && limit.units ? usedIn[i] < limit.most
                                                                                     : usedIn[i] + measure(limit, option) <= limit.most);
      // Keep room for what an "at least" still needs (in the list's own measure).
      const still = Math.max(0, limit.least - usedIn[i]);
      const room = group.kind === "units" ? (limit.units ? still : still * 4) : (limit.units ? Math.ceil(still / 4) : still);
      return inside || !room || group.need - got - step >= room;
    });
  };
  const take = function (group, option) {
    const st = state.get(group);
    if (full(group)) return false;
    const courses = coursesOf(option);
    if (!courses.every(c => lists.planned.has(c.code) && (group.share || free(c.code, c.key, group.outright)))) return false;
    // (A shared list, too, counts a course once; and no place is filled twice.)
    if (courses.some(c => st.has.filter(code => code === same(c.code)).length >= timesHeld(c.code))) return false;
    if (group.kind === "units" ? (counted[group.key] || []).includes(option.code) : counted[option.key]) return false;
    if (option.place && Object.keys(counted).some(key => key.startsWith(option.place + "."))) return false;     // its place is filled
    if (!allowed(group, option)) return false;
    // ("Two electives, a minimum of 4 units each": a lecture with its lab is one.)
    if (group.eachUnits && totalUnits(courses.map(c => c.code)) < group.eachUnits) return false;
    const left = courses.filter(spent);
    if (left.length) { left.forEach(c => sameExam.add(c.code)); return false; }
    const unpaid = courses.filter(rivalOf);
    if (unpaid.length) { unpaid.forEach(c => noCredit.set(c.code, rivalOf(c))); return false; }
    places.push(option);
    let part = Infinity;      // (the units that a shared limit leaves of a course)
    group.shared.forEach(function (limit) {
      const { amount, has } = sharedState(limit);
      const more = adds(limit, group, option);
      if (!more) return;
      if (limit.most !== undefined) part = Math.min(part, limit.most - amount);
      newTo(limit, group, option).forEach(code => has.add(same(code)));
      inShared.set(limit, { amount: limit.most === undefined ? amount + more : Math.min(limit.most, amount + more), has: has });
    });
    (group.limits || []).forEach((limit, i) => { if (inLimit(limit, option)) st.usedIn[i] += measure(limit, option); });
    st.units += totalUnits(courses.map(c => c.code));
    if (group.outright) outrightAt.add(option.key);
    for (const c of courses) {
      st.has.push(same(c.code));
      if (!group.share) (usedAt[same(c.code)] = usedAt[same(c.code)] || []).push([c.key, c.code]);
      countedSomewhere.add(c.code);
    }
    if (group.kind === "units") {
      (counted[group.key] = counted[group.key] || []).push(option.code);
      if (part < unitsOf(option.code)) counted.atMost[group.key + " " + option.code] = part;
      st.got += Math.min(part, cappedUnits(group.limits, option.code, counted[group.key].slice(0, -1)));
    } else {
      courses.forEach(c => { counted[c.key] = true; });
      st.got += option.weight || 1;
    }
    return true;
  };
  for (const option of kept) take(option.group, option);
  // First, an "at least two upper-division" limit takes its courses, so a
  // shorter list that also names them (and could use others) doesn't use them up.
  // (But not a course the major requires by name: Nuclear Engineering's
  // core NUCENG 100 is not one of its "at least 17 units of NUCENG" electives.)
  const requiredByName = new Set(groups.filter(g => g.kind === "course" && !g.share).map(g => same(g.options[0].code)));
  for (const group of groups) {
    (group.limits || []).forEach(function (limit, i) {
      if (limit.least === undefined) return;
      for (const option of group.options) {
        if (state.get(group).usedIn[i] >= limit.least) break;
        if (requiredByName.has(same(option.code))) continue;
        if (inLimit(limit, option)) take(group, option);
      }
    });
  }
  // Is another option of a "one of" above this place complete already?
  // Then a second course of an exam waits: San Diego's Calculus BC is 10A
  // and 10B, and once 10A is "one mathematics course", 10B can be the "one
  // additional course" of the next list.
  const complete = function (branch) {
    const inside = groups.filter(g => g.key === branch || g.key.startsWith(branch + "."));
    return inside.length > 0 && inside.every(full);
  };
  const metByAnother = key => [...oneOf].some(function (place) {
    const depth = place.split(".").length + 1;
    const branches = new Set(groups.filter(g => g.key.startsWith(place + ".")).map(g => g.key.split(".").slice(0, depth).join(".")));
    return key.startsWith(place + ".") && [...branches].some(b => apart(b, key) && complete(b));
  });
  const fromExam = new Set(choices.flat(2));
  const waits = option => fromExam.has(option.code) && metByAnother(option.key);
  const waiting = [];
  const isFirst = option => first.includes(option.code) ? 1 : 0;
  for (const group of groups) {
    const options = first.length ? group.options.slice().sort((a, b) => isFirst(b) - isFirst(a)) : group.options;
    for (const option of options) {
      if (full(group)) break;
      if (waits(option)) waiting.push([group, option]);
      else take(group, option);
    }
  }
  waiting.forEach(([group, option]) => take(group, option));
  // Courses no other list needs take the places of a list's slots, so a list
  // whose courses are all taken reads "done", not "planned".
  for (const group of groups) {
    const slots = slotsIn.get(group);
    if (!slots.length) continue;
    state.get(group).got -= group.kind === "units" ? unitsIn(slots) : slots.length;
    state.get(group).units -= unitsIn(slots);
    group.options.filter(option => !waits(option)).forEach(option => take(group, option));
  }
  return { counted: counted, inShared: new Map(Array.from(inShared, ([limit, { amount }]) => [limit, amount])), somewhere: countedSomewhere, sameExam: sameExam, noCredit: noCredit, places: places, usedAt: usedAt };
}

// A list's elective slots: each fills a place until its course is chosen.
// (A total has the slots of the lists it counts too, listsInTotals.)
function slotsOf(key) {
  const counts = listsInTotals()[key] || [];
  return (plan.electives || []).filter(e => slotKey(e) === key || counts.includes(slotKey(e)));
}

/*
  "At least 18 units in all" counts the courses of the lists beside it. So a
  slot kept in one of those lists is a place in the total as well, and
  Auto-fill keeps no second one for it. { the total's place: the places of
  the lists whose every course it counts }. One of the two is may_share, or a
  course would count in only one of them.
*/
const totalsKnown = new WeakMap();      // (worked out once for the programs on screen)
function listsInTotals() {
  if (!graph || !graph.major) return {};
  if (totalsKnown.has(graph.major)) return totalsKnown.get(graph.major);
  const lists = [];
  (function visit(nodes, share, options) {
    for (const [key, node] of nodes) {
      if (node.optional || !node.items) continue;
      const shared = share || Boolean(node.may_share);
      if (node.type === "choose" || node.type === "units") lists.push({ key: key, node: node, share: shared, options: options });
      const isOneOf = node.type === "choose" && node.count === 1;
      visit(node.items.map((item, i) => [key + "." + i, item]), shared, isOneOf ? options.concat(key) : options);
    }
  })(graph.major.sections.map((s, i) => ["s" + i, s.requirement]), false, []);
  const isIn = (key, other) => key.startsWith(other + ".");
  // (Two options of one "one of": a student takes only one of them.)
  const step = (key, other) => key.split(".")[other.split(".").length];
  const apart = (a, b) => a.options.some(key => isIn(b.key, key) && step(a.key, key) !== step(b.key, key));
  const program = key => slotHome(key).program;
  const totals = {}, taken = [];
  for (const total of lists.filter(l => l.node.type === "units")) {
    const beside = lists.filter(l => l !== total && (l.share || total.share) && !isIn(l.key, total.key) && !isIn(total.key, l.key) &&
                                     !apart(total, l) && program(l.key) === program(total.key));
    if (!beside.length) continue;
    const codes = new Set(coursesInRequirement(total.node));
    const inside = beside.filter(l => !l.node.open && !hasWords(l.node) && coursesInRequirement(l.node).every(code => codes.has(code)));
    // (A course counts in one total that isn't shared itself, so its slot does too.)
    const free = total.share ? inside : inside.filter(l => !taken.some(([list, other]) => list === l && !apart(other, total)));
    if (!total.share) free.forEach(l => taken.push([l, total]));
    if (free.length) totals[total.key] = free.map(l => l.key);
  }
  totalsKnown.set(graph.major, totals);
  return totals;
}

// Whether a list has a rule in words among its options.
function hasWords(node) {
  return node.type === "text" || (node.items || []).some(hasWords);
}

/*
  Where an elective slot's list is among the programs on screen, "" if its
  program isn't one of them. (A key is a position: "s2.3" is item 3 of
  section 2. With Economics gone, the minor's section 5 is section 2, so a
  slot saves its program, and its position inside that program.)
*/
function slotKey(e) {
  if (!e.program || !e.at) return e.key;
  const program = graph.major.programs.find(p => p.stem === e.program);
  return program ? moveSection(e.at, program.first) : "";
}

// The program and the position inside it, to save with a slot for the list at `key`.
function slotHome(key) {
  const program = graph.major.programs.filter(p => p.first <= Number(key.split(".")[0].slice(1))).pop();
  return { program: program.stem, at: moveSection(key, -program.first) };
}

/*
  The programs on screen are about to change. A slot saved before slots had a
  program (or by a tab still open from then) gets its program now, while its
  position still says which. If one of them fits no list on screen, the plan was
  made with other programs, so none is changed.
*/
function giveSlotsPrograms() {
  const without = (plan.electives || []).filter(e => !e.program && !isGeSlot(e));
  const isList = node => Boolean(node) && (node.type === "choose" || node.type === "units");
  if (!graph || !without.length || !without.every(e => isList(nodeForKey(e.key)))) return;
  without.forEach(e => Object.assign(e, slotHome(e.key)));
  planSavedJson = JSON.stringify(plan);      // (nothing to undo: the plan looks the same)
  savePlan();
}

function moveSection(key, by) {
  return key.replace(/^s(\d+)/, (all, section) => "s" + (Number(section) + by));
}

// The name of a slot's program, for one that isn't on screen.
function slotProgramName(e) {
  const program = majors.find(m => stem(m.file) === e.program);
  return program ? displayName(program.name) : "Another program's";
}

function totalUnits(codes) {
  return codes.reduce((sum, code) => sum + unitsOf(code), 0);
}

// The places filled in a "choose" list, each { codes, weight }: the courses
// counted there (two for a lecture and its lab), and how many places they are.
function filledPlaces(node, key, counted) {
  const kept = withoutTwins(node.items);
  const codesAt = (item, at) => item.type === "course" ? (counted[at] === true ? [item.code] : [])
    : item.type === "units" ? counted[at] || [] : (item.items || []).flatMap((c, i) => codesAt(c, at + "." + i));
  return node.items.flatMap(function (item, i) {
    const p = kept.includes(item) ? progressWith(item, key + "." + i, counted) : { need: 0 };
    return p.need > 0 && p.have >= p.need ? [{ codes: codesAt(item, key + "." + i), weight: (item.type === "course" && item.weight) || 1 }] : [];
  });
}

// Is a course one of a limit's? "At least three EPS courses" takes one listed
// together with EPS under any of its codes (ESPM C129 is EPS C129). "At most two
// ECON courses" is about the code the student has (see asTaken): ENVECON C102 is
// ECON C102 too, but no ECON course. The same department's other code is
// (COGSCI C131 under a limit that names COGSCI 131).
function isOfLimit(limit, code) {
  if (limit.least !== undefined) return codesOf(code).some(c => limit.codes.includes(c));
  const own = heldAs(code) || code;
  const department = c => c.replace(/ \S+$/, "");
  return codesOf(own).some(c => limit.codes.includes(c) && department(c) === department(own));
}

// How much the courses counted in a list have of one of its limits: places,
// or units for a limit in units.
function countedInLimit(node, key, limit, counted) {
  const places = node.type === "units" ? (counted[key] || []).map(code => ({ codes: [code], weight: 1 })) : filledPlaces(node, key, counted);
  return places.reduce(function (sum, place) {
    const inside = place.codes.filter(code => isOfLimit(limit, code));
    return sum + (!inside.length ? 0 : limit.units ? totalUnits(inside) : place.weight);
  }, 0);
}

// A course's units in a list counted in units, under its unit caps ("only 4
// units of EE BIOL 124A"), given the courses the list already counts.
function cappedUnits(limits, code, before) {
  let amount = unitsOf(code);
  for (const limit of limits || []) {
    if (limit.most === undefined || !limit.units || !limit.codes.includes(code)) continue;
    const used = before.filter(c => limit.codes.includes(c)).reduce((sum, c) => sum + unitsOf(c), 0);
    amount = Math.max(0, Math.min(amount, limit.most - used));
  }
  return amount;
}

// Work out who counts where once, for everything drawn inside fn.
// True when every section that isn't optional has all it needs, done or planned.
function everyRequirementPlanned() {
  return withAllocation(sectionsPlanned);
}

// The same, inside withAllocation().
function sectionsPlanned() {
  return graph.major.sections.every(function (section, i) {
    if (section.optional || section.requirement.optional) return true;
    const p = progress(section.requirement, "s" + i);
    return p.have >= p.need;
  });
}

function withAllocation(fn) {
  const before = activeAllocation;
  activeAllocation = allocateCourses();
  try { return fn(); } finally { activeAllocation = before; }
}

function progress(node, key) {
  return progressWith(node, key, activeAllocation || allocateCourses());
}

function progressWith(node, key, counted) {
  // "have" counts done or planned; "done" counts only done (taken, credit,
  // passed), so the wording can say which.
  // (Nor is a course done that is planned beside its exam.)
  const finished = code => isDone(code) && !plannedAgain(code, counted);
  // (An optional group, such as an honors program, is shown but not counted.)
  if (node.optional) return { have: 0, done: 0, need: 0 };
  if (node.type === "course") {
    if (!node.code) return { have: 0, done: 0, need: 1 };
    const counts = counted[key] === true;
    return { have: counts && countsInPlan(node.code) ? 1 : 0, done: counts && finished(node.code) ? 1 : 0, need: 1 };
  }
  if (node.type === "text") return { have: 0, done: 0, need: 0 };
  const keySlots = slotsOf(key);
  if (node.type === "units") {
    let units = keySlots.reduce((sum, e) => sum + slotUnits(e), 0);
    let done = 0;
    const before = [];
    for (const code of counted[key] || []) {
      const part = (counted.atMost || {})[key + " " + code];
      const amount = Math.min(part === undefined ? Infinity : part, cappedUnits(node.limits, code, before));
      units += amount;
      if (finished(code)) done += amount;
      before.push(code);
    }
    // ("At least 8 units must be upper-division EC ENGR": what's missing of it
    // holds back that much of the total.)
    const shortUnits = (node.limits || []).reduce(function (most, limit) {
      if (limit.least === undefined) return most;
      return Math.max(most, (limit.least - countedInLimit(node, key, limit, counted)) * (limit.units ? 1 : 4));
    }, 0);
    return { have: Math.min(node.units - shortUnits, units), done: Math.min(node.units - shortUnits, done), need: node.units };
  }
  // (After "units": a list of 390 electives has no parts to work out.)
  const kept = withoutTwins(node.items);
  const parts = node.items.map((item, i) => progressWith(item, key + "." + i, counted)).filter((p, i) => kept.includes(node.items[i]));
  const slots = keySlots.length;
  if (node.type === "all") {
    // (San Diego's department maps list a course under each of its codes: DSC 10
    // and DSC 10R. It's one course to take.)
    const courses = node.items.filter(item => kept.includes(item));
    const again = i => courses[i].type === "course" && courses[i].code &&
                       courses.slice(0, i).some(c => c.type === "course" && codesOf(courses[i].code).includes(c.code));
    return parts.filter((p, i) => !again(i)).reduce((sum, p) => ({ have: sum.have + p.have, done: sum.done + p.done, need: sum.need + p.need }),
                        { have: 0, done: 0, need: 0 });
  }
  // choose N
  // (A course that stands for a series, like Japanese 100S, counts as that many.)
  const weightOf = i => (node.items[i].type === "course" && node.items[i].weight) || 1;
  const keptIndex = node.items.map((item, i) => i).filter(i => kept.includes(node.items[i]));
  const complete = keptIndex.reduce((sum, i, j) => sum + (parts[j].need > 0 && parts[j].have >= parts[j].need ? weightOf(i) : 0), 0) + slots;
  const completeDone = keptIndex.reduce((sum, i, j) => sum + (parts[j].need > 0 && parts[j].done >= parts[j].need ? weightOf(i) : 0), 0);
  // (An "at least one astronomy course" not yet met holds back the last place.)
  const short = (node.limits || []).reduce(function (most, limit) {
    if (limit.least === undefined) return most;
    const taken = countedInLimit(node, key, limit, counted);
    return Math.max(most, limit.units ? Math.ceil((limit.least - taken) / 4) : limit.least - taken);
  }, 0);
  // ("Six courses, minimum 24 units": units short of it hold back a place per 4 units.)
  const unitsShort = function (which) {
    if (!node.min_units) return 0;
    const units = totalUnits(filledPlaces(node, key, counted).flatMap(place => place.codes).filter(which)) +
                  (which === finished ? 0 : keySlots.reduce((sum, e) => sum + slotUnits(e), 0));
    return Math.max(0, Math.ceil((node.min_units - units) / 4));
  };
  const cap = which => node.count - Math.max(short, unitsShort(which));
  return { have: Math.min(cap(countsInPlan), complete), done: Math.min(cap(finished), completeDone), need: node.count };
}

// Every course named anywhere inside a requirement.
// Every course named anywhere inside a requirement, once (an online twin
// whose base course is also named counts as that course).
function coursesInRequirement(node) {
  if (node.type === "course") return node.code ? [node.code] : [];
  const all = (node.items || []).flatMap(coursesInRequirement);
  return all.filter(code => !(onlineBase(code) && all.includes(onlineBase(code))));
}

// "done", "planned", "0/2 done", "1/3 done or planned".
function progressText(p) {
  if (!p.need) return "";
  if (p.have >= p.need) return p.done >= p.need ? "done" : "planned";
  return p.have + "/" + p.need + (p.have > p.done ? " done or planned" : " done");
}

// The same, short, for the requirement list: a check mark (green when done,
// blue when planned) or "1/3"; the words are kept for screen readers and
// as the tooltip.
function progressHtml(p) {
  const words = progressText(p);
  if (!words) return "";
  const shown = p.have >= p.need ? "✓" : p.have + "/" + p.need;
  const kind = p.have >= p.need ? (p.done >= p.need ? " is-done" : " is-planned") : "";
  return '<span class="req-progress' + kind + '" title="' + escapeHtml(words) + '"><span aria-hidden="true">' + shown +
         '</span><span class="visually-hidden">' + escapeHtml(words) + "</span></span>";
}

// A course of 1 to 5 units marked as taken counts as 1 until the student says how
// many it was. In a list that asks for units ("3 units of MAT 192") the row says
// so, with a button to the course's panel, where the units are chosen.
function unitsNotSetHtml(code, key) {
  const range = unitRange(code);
  const parts = key.split(".");
  const asksUnits = parts.some(function (_, i) {
    const above = i > 0 && nodeForKey(parts.slice(0, i).join("."));
    return above && (above.type === "units" || above.min_units || above.each_units);
  });
  if (range[0] === range[1] || !asksUnits || !isDone(code) || plannedAs(code) || codesOf(code).some(c => plan.units[c] !== undefined)) return "";
  return ' <span class="req-elsewhere">counted as ' + range[0] + (range[0] === 1 ? " unit" : " units") +
         ': <button type="button" class="text-button" data-plan-show="' + escapeHtml(code) + '">set your units</button></span>';
}

// A requirement tree as nested lists, each course clickable to add it.
function requirementHtml(node, key, depth, sectionName, insideChoice) {
  if (node.type === "text") {
    return '<li class="req-text">' + escapeHtml(node.text || node.description || node.label || "") + noteHtml(node, key) + "</li>";
  }
  if (node.type === "course") {
    if (!node.code) return '<li class="req-course muted">A course the catalog doesn\'t name' + noteHtml(node, key) + "</li>";
    // A course done or planned that counts toward a different requirement.
    const parts = key.split(".");
    const inUnitsAbove = parts.some((_, i) => i > 0 && activeAllocation &&
      (activeAllocation[parts.slice(0, i).join(".")] || []).includes?.(node.code));
    // (Under any of its codes; but not when this list has counted it under
    // another one: then the row's "as DATA C100" says it.)
    const codes = codesOf(node.code);
    const listKey = parts.slice(0, -1).join(".");
    const besideIt = codes.length > 1 && listKey && nodeForKey(listKey).items.some((item, i) =>
      item.type === "course" && item.code !== node.code && codes.includes(item.code) &&
      (activeAllocation || {})[listKey + "." + i]);
    const elsewhere = activeAllocation && !activeAllocation[key] && !inUnitsAbove && !besideIt &&
                      codes.some(c => activeAllocation.somewhere.has(c)) && !stillToTake(node.code);
    const sameExam = activeAllocation && !activeAllocation[key] && !inUnitsAbove && activeAllocation.sameExam.has(node.code);
    return "<li>" + requirementCourse(node.code) +
           (elsewhere ? ' <span class="req-elsewhere">counted under another requirement</span>'
            : sameExam ? ' <span class="req-elsewhere">same AP exam: counted once</span>' : unitsNotSetHtml(node.code, key)) + noteHtml(node, key) + "</li>";
  }
  const p = progress(node, key);
  let rule = "";
  if (node.type === "choose") rule = node.count === 1 && node.items.length <= 4 ? "One of these" : "Choose " + node.count + " of these";
  if (node.type === "units") rule = (node.units ? node.units + " units" : "Units") + " from these";
  if (node.type === "all") rule = depth > 0 ? "All of these" : "";
  // The catalog often repeats the section's name as a rule's label; skip that.
  const label = node.label && node.label.toLowerCase() !== (sectionName || "").split(" — ").pop().toLowerCase() ? node.label : "";
  const head = [label, rule].filter(Boolean).join(": ") + (node.type === "all" ? "" : limitWords(node)) + (node.optional && depth > 0 ? " (optional)" : "");
  const isChoice = node.type === "choose";
  // (Keys use each item's place in the full list, so slots stay matched.)
  const kept = withoutTwins(node.items);
  const items = node.items.map((item, i) => kept.includes(item) ? requirementHtml(item, key + "." + i, depth + 1, sectionName, isChoice) : "").join("");
  // Progress inside a "one of" option ("0 of 2") reads like something is
  // missing when the student simply took the other option, so it's left off.
  const showProgress = depth > 0 && !insideChoice;
  // (An "open" list, "three technical breadth courses from an approved list",
  // names no courses: it's filled with slots.)
  const canSlot = (node.type === "choose" || node.type === "units") && p.have < p.need &&
                  (node.items.some(i => i.type === "course") || node.open) &&
                  node.items.every(i => i.type === "course" || i.type === "text") && (slotsAllowed(sectionName) || pooled(node));
  const slotButton = canSlot
    ? ' <button type="button" class="text-button" data-plan-elective="' + escapeHtml(key) + '">add a slot</button>'
    : "";
  // The top of an area has no line of its own: the area itself folds.
  if (depth === 0) {
    return '<li class="req-group">' + (head ? '<span class="req-head">' + escapeHtml(head) + "</span> " : "") + slotButton +
           noteHtml(node, key) + sharedLimitsHtml(node) + "<ul>" + items + "</ul></li>";
  }
  /*
    Inside an area, a group's courses hang off a thin vertical line, as in a
    Reddit thread: clicking the line (or the group's heading) collapses the
    whole group to one line, and clicking again opens it. Long lists start
    collapsed. What's open is remembered while the page is open (openGroups).
    The catalog's note stays in view either way: a long list is where most
    of the rules are ("at most two from outside the department").
  */
  const collapsed = groupCollapsed(key, node);
  const count = coursesInRequirement(node).length;
  return '<li class="req-group' + (collapsed ? " collapsed" : "") + '">' +
         '<button type="button" class="req-toggle" data-req-toggle="' + escapeHtml(key) + '" aria-expanded="' + !collapsed + '">' +
         '<span class="req-head">' + escapeHtml(head || "Courses") + "</span>" +
         (showProgress && progressText(p) ? " " + progressHtml(p) : "") +
         (collapsed ? ' <span class="req-hidden">(' + count + (count === 1 ? " course" : " courses") + ")</span>" : "") +
         "</button>" + slotButton + noteHtml(node, key) + sharedLimitsHtml(node) +
         '<div class="req-children"><button type="button" class="req-thread" data-req-toggle="' + escapeHtml(key) +
         '" aria-label="Collapse this group" tabindex="-1"></button><ul>' + items + "</ul></div></li>";
}

// A line for each shared limit of an "all of", or of a program: "At most 8 units
// from AF AMER 195, AF AMER 198A, AF AMER 199 in all of these together (4 of 8 used)."
// Call inside withAllocation().
function sharedLimitsHtml(node, label) {
  if (node.type && node.type !== "all") return "";
  return (node.limits || []).filter(limit => limit.most !== undefined).map(function (limit) {
    const { codes, amount } = limitParts(limit);
    const used = activeAllocation && activeAllocation.inShared.get(limit) || 0;
    return '<p class="note req-shared">' + escapeHtml((label ? label + ": at" : "At") + " most " + amount + " from " + codes +
      (node.type ? " in all of these together (" : " in the whole program (") + used + " of " + limit.most + " used).") + "</p>";
  }).join("");
}

function limitParts(limit) {
  const most = limit.most !== undefined ? limit.most : limit.least;
  return { codes: limit.codes.length > 4 ? limit.codes.slice(0, 3).join(", ") + " and " + (limit.codes.length - 3) + " more" : limit.codes.join(", "),
           amount: limit.units ? most + " units" : most };
}

// "; at most 1 from PSYCH 127A, 127B, 127C" for a list's limits.
function limitWords(node) {
  return (node.limits || []).map(function (limit) {
    const { codes, amount } = limitParts(limit);
    return limit.most !== undefined ? "; at most " + amount + " from " + codes
                                    : "; at least " + amount + " from " + codes;
  }).join("") + (node.min_units ? "; at least " + node.min_units + " units in all" : "") +
    (node.each_units ? "; each course for at least " + node.each_units + " units" : "") +
    (node.items || []).filter(item => item.type === "course" && item.weight > 1)
      .map(item => "; " + item.code + " counts as " + item.weight + " courses").join("");
}

// Which groups the student has opened or closed (key -> true for open).
const openGroups = {};

function groupCollapsed(key, node) {
  if (key in openGroups) return !openGroups[key];
  return node.items.length > 8;
}

/*
  Elective slots ("a course from this list, to be chosen") belong in the
  upper-division part of a program, where students genuinely pick from a
  list. In Pre-major and Preparation for the major, students choose
  specific courses, so no slots there, in the sidebar or from auto-fill.
*/
// A list too long for the map (shown as one box), even in Preparation: its
// courses can't be picked here one by one, so it takes elective slots.
function pooled(node) {
  const courses = (node.items || []).filter(i => i.type === "course" && i.code);
  return courses.length > 0 && courses.filter(i => !nodesById[i.code]).length > courses.length / 2;
}

// (Preparation and lower-division lists belong in the first years: Auto-fill
// picks their courses instead of leaving elective slots for years 3 and 4.
// Berkeley calls them "Lower Division".)
function slotsAllowed(sectionName) {
  return !/pre-?major|preparation|lower[- ]division/i.test(sectionName || "");
}

function requirementCourse(code) {
  const info = courseInfo(code);
  const add = '<button type="button" class="text-button" data-plan-add="' + escapeHtml(code) + '">add</button>';
  let state = add;
  // (A retired course can't be planned; a student who took it marks it taken.)
  if (isRetired(code) && !isDone(code)) {
    state = '<span class="req-retired">retired</span> <button type="button" class="text-button" data-plan-taken="' +
            escapeHtml(code) + '">I took it</button>';
  }
  const other = heldAs(code);
  const asOther = other ? " as " + escapeHtml(other) : "";
  if (isDone(code) && !plannedAgain(code, activeAllocation || allocateCourses())) {
    state = '<span class="req-done">✓ ' + (creditFor(other || code) ? "credit" : "taken") + asOther + "</span>" +
            (isRetired(code) ? ' <span class="req-retired">retired</span>' : stillToTake(code) ? " " + add : "");
  } else if (plan.placed[other || code]) {
    state = '<span class="req-planned">' + escapeHtml(slotName(plan.placed[other || code])) + asOther + "</span>" +
            (isSubstitute(code) ? ' <span class="req-retired">place held: not in the catalog</span>' : "") +
            (failedCourse(other || code) ? ' <span class="flag">failed, take it again</span>' : "");
  }
  const rival = (activeAllocation || allocateCourses()).noCredit.get(other || code);
  if (rival) state += ' <span class="req-elsewhere">no credit beside ' + escapeHtml(rival) + "</span>";
  return '<span class="req-course" draggable="true" data-plan-drag="' + escapeHtml(code) + '">' +
         '<button type="button" class="req-code" data-plan-show="' + escapeHtml(code) + '" title="' + escapeHtml(info.title || "") + '">' +
         escapeHtml(code) + "</button></span> " + state;
}

/*
  The column beside the grid, top to bottom ("Check these yourself" comes
  above the areas once all are planned: plan-check.js):
    1. Your credit: AP exams and college courses, with a button to add them.
       It's at the top because it changes everything below it (AP Calculus
       AB means MATH 3A is done, so MATH 3B isn't flagged).
    2. One fold per requirement area (Preparation for the major, Upper
       division…), with progress. Only one is open at a time, so the list
       stays short; it starts on the first area that isn't complete.
    3. "Needed first, from other departments": courses the requirements
       need that aren't in the program itself (CMPSC 8 for CMPSC 16 in
       Computer Engineering).
*/
let openArea = null;      // which fold is open ("s0", "s1"…, "outside"); null = choose one

function drawRequirements() {
  withAllocation(drawRequirementAreas);
}

function drawRequirementAreas() {
  const areas = [];
  graph.major.sections.forEach(function (section, i) {
    const key = "s" + i;
    areas.push({
      key: key,
      title: readable(section.name) + (section.optional || section.requirement.optional ? " (optional)" : ""),
      progress: progress(section.requirement, key),
      body: noteHtml({ type: "section", notes: section.notes }, key + " section") +
            '<ul class="req-list">' + requirementHtml(section.requirement, key, 0, section.name, false) + "</ul>",
    });
  });
  for (const pool of graph.pools) {
    areas.push({
      key: pool.id,
      title: pool.list_name || pool.label,
      progress: { have: 0, need: 0 },
      body: '<p class="note">Earn ' + escapeHtml(pool.rule) + " from a list of " + pool.courses.length +
            " courses (too long to list here; see the map).</p>",
    });
  }
  const outside = outsideCourses();
  if (outside.length) {
    areas.push({
      key: "outside",
      title: "Needed first, from other departments",
      progress: { have: outside.filter(willBeDone).length, done: outside.filter(isDone).length, need: outside.length },
      body: '<p class="note">Not part of ' + escapeHtml(thisProgram()) + ", but courses in it need them.</p>" +
            '<ul class="req-list">' + outside.map(code => "<li>" + requirementCourse(code) + "</li>").join("") + "</ul>",
    });
  }

  // General education (ge.js), for campuses with GE data.
  const ge = typeof geArea === "function" ? geArea() : null;
  if (ge) areas.push(ge);

  if (!openArea || !areas.some(a => a.key === openArea)) {
    const first = areas.find(a => a.progress.need && a.progress.have < a.progress.need);
    openArea = first ? first.key : areas[0] && areas[0].key;
  }
  // (With nothing left to plan, what's left to read comes first: plan-check.js.)
  const programs = graph.major.programs && graph.major.programs.length > 1 ? graph.major.programs : [graph.major];
  const shared = programs.map(p => sharedLimitsHtml({ limits: p.limits }, programs.length > 1 ? p.label : "")).join("");
  const html = creditSummaryHtml() + checkHtml() + shared + areas.map(a =>
    '<details class="req-section" data-area="' + escapeHtml(a.key) + '"' + (a.key === openArea ? " open" : "") + "><summary><h3>" +
    escapeHtml(a.title) + " " + progressHtml(a.progress) + "</h3></summary>" +
    a.body + (a.key === "ge" ? "" : reportLinkHtml(graph.major.name, a.title)) + "</details>").join("");
  keepFocus(planEl.reqs, function () { planEl.reqs.innerHTML = html; });     // map-panel.js
  refreshFinished();      // plan-check.js
}

// Options the plan does without: a "one of these" or a list that has all it
// needs doesn't need its other courses. (Economics at UCSB takes ECON 5 or
// PSTAT 120A. With ECON 5 planned, the MATH 4A before PSTAT 120A isn't needed.)
// So does an optional section or group, until a course in it is planned.
// Call inside withAllocation().
function optionsNotUsed() {
  const named = new Set(), used = new Set();
  function visit(node, key, needed) {
    if (node.type === "course") {
      if (!node.code) return;
      named.add(node.code);
      if (needed || inPlanOrDone(node.code)) used.add(node.code);
      return;
    }
    if (!node.items) return;
    let open = needed && !node.optional;
    if (open && node.type !== "all") {
      const p = progress(node, key);
      open = p.have < p.need;
    }
    node.items.forEach((item, i) => visit(item, key + "." + i, open));
  }
  graph.major.sections.forEach((section, i) => visit(section.requirement, "s" + i, !section.optional));
  return new Set(Array.from(named).filter(code => !used.has(code)));
}

// What's still missing from a course's prerequisites: every option, where
// it's one of several.
function stillLacked(node) {
  if (canBeMet(node, willBeDone) || hasPlacementOption(node)) return [];
  return node.type === "and" ? node.items.flatMap(stillLacked) : coursesIn(node);
}

// Courses from other departments that the plan needs, in prerequisite order:
// what the map adds, but not for an option the plan does without. Two kinds
// of those stay listed all the same: one that's in the plan, and one that a
// planned course's "needs" note names. (The Physics minor's PHYS 129L, an
// elective, needs PHYS 29.)
function outsideCourses() {
  const settings = { electives: false, everyOutside: false, inactive: false, skipDone: true };
  const needed = chooseShown(Object.assign({ notUsed: optionsNotUsed() }, settings));
  const lacked = new Set(Object.keys(plan.placed).filter(code => missingPrereqs(code).length)
    .flatMap(code => stillLacked(courseInfo(code).requires)));
  chooseShown(settings).forEach(code => { if (inPlanOrDone(code) || lacked.has(code)) needed.add(code); });
  // (The online version, when that's the one in the plan: ENGR W 3 for ENGR 3.)
  const asPlanned = code => [code].concat(codesOf(code)).find(c => plan.placed[c] && nodesById[c]) || code;
  return Array.from(new Set(Array.from(needed, asPlanned))).filter(code => !nodesById[code].in_major)
    .sort((a, b) => (nodesById[a].column - nodesById[b].column) || bySortKey(a, b));
}

// "Your credit": what's counted already, and the way to add more. The full
// box with its invitation shows until the reader has opened the credit
// list once (creditSeen()); then it's one line, so the requirements start
// near the top.
function creditSummaryHtml() {
  const items = [];
  for (const exam of Object.keys(credit.ap)) {
    const row = apRow(exam, credit.ap[exam]);
    items.push({ text: "AP " + exam + " (" + credit.ap[exam] + ")",
                 counts: row && row.equivalents.length ? row.equivalents.join(", ") : "" });
  }
  if (credit.transfer.length) items.push({ text: "College credit", counts: credit.transfer.join(", ") });
  if (!items.length && !creditSeen()) {
    return '<p class="req-credit">Have AP or college credit? <button type="button" class="text-button" data-open-credit>Add it</button> and it counts as done.</p>';
  }
  const full = items.map(i => i.text + (i.counts ? ": " + i.counts : "")).join("\n");
  const shown = items.length ? items.map(i => escapeHtml(i.text)).join(", ") : "none";
  return '<p class="req-credit one-line"' + (full ? ' title="' + escapeHtml(full) + '"' : "") + ">" +
         '<span class="credit-label">AP and college credit:</span> <span class="credit-shown">' + shown + "</span> " +
         '<button type="button" class="text-button" data-open-credit>' + (items.length ? "change" : "add") + "</button></p>";
}

// Whether this reader has opened the credit list before (kept in the browser).
function creditSeen() {
  try { return localStorage.getItem("stepwise.creditSeen") === "yes"; } catch (e) { return false; }
}

// One area open at a time: opening a fold closes the others.
function openOnly(area) {
  openArea = area.dataset.area;
  for (const other of planEl.reqs.querySelectorAll("details.req-section[open]")) {
    if (other !== area) other.open = false;
  }
}

// At the click, by mouse or key: "toggle" comes a moment later, and if the
// list was drawn again just then, the fold would shut.
planEl.reqs.addEventListener("click", function (event) {
  const summary = event.target.closest("details.req-section > summary");
  if (summary && !summary.parentElement.open) openOnly(summary.parentElement);
});

// (Opened without a click: the browser's "find in page" does that.)
planEl.reqs.addEventListener("toggle", function (event) {
  if (event.target.matches("details.req-section") && event.target.open) openOnly(event.target);
}, true);

// The requirement node behind an elective slot's key ("s2.0.3").
function nodeForKey(key) {
  const parts = key.split(".");
  let node = graph.major.sections[Number(parts[0].slice(1))];
  if (!node) return null;
  node = node.requirement;
  for (const i of parts.slice(1)) {
    if (!node || !node.items) return null;
    node = node.items[Number(i)];
  }
  return node;
}

function sectionNameForKey(key) {
  const section = graph.major.sections[Number(key.split(".")[0].slice(1))];
  return section ? section.name : "";
}

// "Area D electives", named the same way as the map's elective lists
// (groupTitle, app.js), so a slot matches its list on the map.
function electiveLabel(key) {
  const node = nodeForKey(key);
  const section = sectionNameForKey(key);
  return node && node.label ? groupTitle(section + ": " + node.label) : readable(section.split(" — ").pop()) + " elective";
}

