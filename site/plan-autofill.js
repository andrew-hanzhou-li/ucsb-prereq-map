/*
  plan-autofill.js: adding, moving and removing courses, and Auto-fill.

  Part of the Plan view (planner.js), cut into files by section (the section numbers are
  the Plan view (planner.js)'s). All the site's scripts share one set of names, so a function
  here can call one in any other file; only code that runs while the
  page loads must use names from this file or from files loaded before it
  (index.html lists them in order).
*/

// ===========================================================================
// 8. Adding, moving and removing
// ===========================================================================

function addCourse(code) {
  if (isDone(code) && !stillToTake(code)) {
    say(code + " is already done (taken or credit).");
    return;
  }
  const as = plannedAs(code);
  if (as && as !== code && !failedCourse(as) && !canRepeat.has(code)) {
    say(code + " is the same course as " + as + ", which is in your plan.");
    showPlanCourse(as);
    return;
  }
  const slot = placeCourse(code);
  if (slot) plan.added[code] = true;
  if (slot) say(code + " goes in " + slotName(slot) + ".");
  else if (!plan.summer && offeredList(code).every(q => q === "Summer")) {
    say(code + " is only offered in summer. Turn on summer " + TERM_WORD + "s to plan it.");
  } else say("No room for " + code + " in " + MAX_YEARS + " years.");
  planChanged();
  showPlanCourse(code);
}

/*
  Auto-fill: everything required that isn't done or planned yet, in
  prerequisite order, then a slot for each elective still needed.
*/
// A department course map lists every course a department teaches, not a
// set of requirements, so there's nothing to fill a plan with.
function onlyDepartmentMaps() {
  return currentPrograms.length > 0 && currentPrograms.every(p => p.kind === "department");
}

// An honors course: its title says so ("Honors Calculus"), or its number
// starts with H (Irvine's I&C SCI H32 and MATH H2A, Berkeley's MATH H1B).
function isHonors(code) {
  return /honors/i.test((nodesById[code] || {}).title || "") || / H\d/.test(code);
}

function autoFill(quiet) {
  if (onlyDepartmentMaps()) return;
  autoFilling = true;       // (planner.js, countsInPlan)
  try { fillAgain(quiet); } finally { autoFilling = false; }
  planChanged();
}

/*
  Auto-fill keeps the courses it planned before, like the student's own. But of
  two series only one earns credit: with MATH 5A-5B planned for an Irvine biology
  major, a Chemistry major or a Statistics minor added later still needs MATH
  2A-2B. So when the filled plan has a gap, it's filled once more without
  Auto-fill's own earlier picks, and the plan with fewer gaps stays. What the
  student added, moved or graded stays in both.
*/
function fillAgain(quiet) {
  const copy = () => JSON.parse(JSON.stringify(plan));
  const before = copy();
  const picks = Object.keys(plan.placed).filter(code => (plan.auto || {})[code] && !plan.grades[code] && !(plan.added || {})[code] && !isDone(code));
  fillPlan(quiet);
  if (!picks.length) return;
  const gaps = planGaps();
  if (!gaps) return;
  const first = copy(), said = planEl.message.innerHTML;
  plan = before;
  for (const code of picks) for (const kept of [plan.placed, plan.auto, plan.units || {}]) delete kept[code];
  fillPlan(quiet, picks);
  if (planGaps() < gaps) return;
  plan = first;
  if (!quiet) planEl.message.innerHTML = said;
}

// What a filled plan still lacks: requirements, prerequisites, and courses that earn no credit.
function planGaps() {
  const counted = allocateCourses();
  const placed = Object.keys(plan.placed);
  return graph.major.sections.reduce(function (sum, section, i) {
    const p = progressWith(section.requirement, "s" + i, counted);
    return sum + (section.optional ? 0 : Math.max(0, p.need - p.have));
  }, 0) + placed.filter(code => missingPrereqs(code).length).length + placed.filter(code => withoutCredit(code, [])).length;
}

// (`dropped`: picks of an earlier Auto-fill, taken out to choose again.)
function fillPlan(quiet, dropped) {
  const needed = chooseShown({ electives: false, everyOutside: false, inactive: false, skipDone: true });
  const skip = new Set();
  // "Take one of": keep an option already done or planned, else the first
  // one the catalog still offers. A required "one of" adds that option even
  // if the map calls its courses electives.
  const sets = withAllocation(pickOneSets);
  const choices = new Map();
  // How many of an option's courses another list's choice has already: a course
  // counts once, so "MATH 10A or 20A" in two lists needs a second course.
  // (Asked only for the lists read by optionParts, like leftOpen.)
  const chosenElsewhere = (set, code, shared) => Array.from(choices).some(([other, chosen]) =>
    other !== set && other.required && Boolean(set.share || other.share) === shared && chosen.includes(code));
  const alsoChosen = (set, option) => !set.open ? 0 : option.filter(code => chosenElsewhere(set, code, false)).length;
  // (But where a list shares its courses, one choice does for both: Santa Cruz's
  // ESCI 191 or 195 is the capstone and the writing course.)
  const doesForBoth = (set, option) => set.required && option.length > 0 && option.every(code => chosenElsewhere(set, code, true)) ? 1 : 0;
  const inSets = new Set(sets.flatMap(set => set.options.flat()));
  const withoutCreditIn = creditClashes(needed, new Set(sets.flatMap(set => set.options.concat(set.others || []).flat())), choices);
  for (const set of sets) {
    const options = set.options;
    const clashes = new Map(options.map(option => [option, withoutCreditIn(set, option)]));
    const onlyWords = option => leftOpen(set, option) >= 10 ? 1 : 0;
    const offered = option => leftOpen(set, option) < Infinity && option.every(code => nodesById[code] && nodesById[code].status === "active");
    // Prefer an option already started (a course done or planned); then one
    // that isn't honors; then the one with the fewest courses still to take
    // (with AP Calculus AB, MATH 2A-B or 3A-B each need one more); then one
    // the catalog still offers.
    const toTake = option => option.length || !set.open ? option.filter(code => !inPlanOrDone(code)).length : set.toChoose[options.indexOf(option)];
    // (An honors sequence such as MATH 31AH-BH-CH is shorter than the
    // regular one but isn't what most students take.)
    // (One course of an honors option doesn't start it: MATH 180A alone, of "MATH 31CH and 180A".)
    const onlyBeside = option => option.some(code => isHonors(code) && !inPlanOrDone(code)) && !option.some(code => isHonors(code) && inPlanOrDone(code));
    const started = option => (option.some(code => inPlanOrDone(code)) && !onlyBeside(option)) || Boolean(set.begun && set.begun[options.indexOf(option)]);
    const honors = option => option.filter(isHonors).length;
    // (And one taught in Fall, Winter or Spring: UCSD's POLI 30 ran only in
    // summer lately, while POLI 30D runs all year. Nor one whose place another
    // course has taken: Davis's BIS 2A, now BIO 2.)
    const regular = option => option.every(code => {
      if ((nodesById[code] || {}).replaced_by) return false;
      const quarters = (nodesById[code] || {}).offered || [];
      return !quarters.length || quarters.some(q => q !== "Summer");
    });
    // (And one whose courses' prerequisites are already wanted: LIFESCI 40
    // needs LIFESCI 30A, which a plan on the Mathematics series won't have.)
    const unready = option => option.reduce((n, code) => n + andCourses(nodesById[code] && nodesById[code].requires)
      .filter(c => !inPlanOrDone(c) && !needed.has(c) && !option.includes(c) && !retired(c)).length, 0);
    // (Honors before readiness: with "CHEM 20B or 20BH" as a choice, the regular
    // course is the plan, even if its own requisites aren't chosen yet. And first
    // of all an option that is only courses by name, with no list left to fill.
    // Before that, one whose courses all earn credit beside the rest of the plan.)
    const byCredit = (a, b) => clashes.get(a) === clashes.get(b) ? 0 : (onlyWords(a) - onlyWords(b)) || (clashes.get(a) - clashes.get(b));
    // (Before all others, an option the student has finished.)
    const finishedAll = option => option.length > 0 && option.every(code => inPlanOrDone(code)) && !leftOpen(set, option);
    const ranked = options.slice().sort((a, b) => (finishedAll(b) - finishedAll(a)) || (started(b) - started(a)) || byCredit(a, b) || (doesForBoth(set, b) - doesForBoth(set, a)) || (leftOpen(set, a) - leftOpen(set, b)) ||
                                                  (alsoChosen(set, a) - alsoChosen(set, b)) || (honors(a) - honors(b)) || (unready(a) - unready(b)) ||
                                                  (regular(b) - regular(a)) || (toTake(a) - toTake(b)) ||
                                                  (offered(b) - offered(a)));
    choices.set(set, ranked.find(offered) || ranked[0]);
  }
  // Choices that agree: if the chosen Physics 1 series needs MATH 31A-32A,
  // the math choice takes the option with them (not Life Sciences 30A-B).
  const requiredBefore = code => andCourses(nodesById[code] && nodesById[code].requires);
  // (Required courses count too: DESMA 28 needs DESMA 25, so the "one of"
  // studio list takes DESMA 25.)
  const requiredNeeds = new Set();
  const requiredMayNeed = [];
  needed.forEach(code => {
    if (inSets.has(code) || !nodesById[code] || nodesById[code].role !== "required") return;
    requiredBefore(code).forEach(c => requiredNeeds.add(c));
    const named = anyCourses(nodesById[code].requires);
    if (named.length) requiredMayNeed.push(new Set(named));
  });
  // How many of an option's courses have prerequisites that only a series can meet
  // which the student isn't on? With AP Calculus BC, UCLA Biology goes on with MATH
  // 32A, so PHYSICS 5A (after LIFESCI 30A-B or MATH 3A-C) can't be taken, and PHYSICS
  // 1A can. (Only beside a series the student has begun: other choices can still change.)
  const freeNow = freeOfClashes([]);
  const stuckIn = function (set, option) {
    const leftOut = new Set();
    for (const [other, chosen] of choices) {
      if (other !== set && chosen.some(inPlanOrDone)) other.options.flat().forEach(c => { if (!chosen.includes(c)) leftOut.add(c); });
    }
    // (Nor a course that earns nothing after one the student has: with Berkeley's MATH
    // 16A, PHYSICS 8A and not 7A, which needs MATH 51.)
    const comes = c => inPlanOrDone(c) || option.includes(c) || (!!nodesById[c] && nodesById[c].status === "active" &&
      (nodesById[c].role === "required" || (!leftOut.has(c) && !isHonors(c) && freeNow({ type: "course", code: c }))));
    const open = node => !node || node.type === "condition" ||
      (node.type === "course" ? comes(node.code) || retired(node.code) : node.type === "and" ? node.items.every(open) :
        node.items.some(item => item.type === "condition" ? anotherWay(item) : open(item)));
    return option.filter(code => !inPlanOrDone(code) && nodesById[code] && !open(nodesById[code].requires)).length;
  };
  for (let round = 0; round < 2; round++) {
    for (const set of sets) {
      const needs = new Set(requiredNeeds);
      const mayNeed = [];
      for (const [other, option] of choices) {
        if (other !== set) option.forEach(code => {
          requiredBefore(code).forEach(c => needs.add(c));
          const named = anyCourses(nodesById[code] && nodesById[code].requires);
          if (named.length) mayNeed.push(new Set(named));
        });
      }
      // (MATH 4A needs MATH 2B or 3B, so of "MATH 2A or 2B" and "MATH 3A-B" the
      // second. Asked only for options read by optionParts: the others have
      // their order already.)
      if (set.open) mayNeed.push(...requiredMayNeed);
      // (The option that gives more of what's needed: CHEM 30A needs 20B and 30AL
      // needs 20L, so the 20 series, with both, wins over the 14 series, with 20L.
      // Then the one that more of the chosen courses name in their requisites:
      // Santa Cruz's PHYS 5A needs MATH 19A or 20A, so the MATH 19 series wins
      // over MATH 11.)
      const score = option => option.filter(code => needs.has(code)).length;
      // (Only when it serves every course the other option serves, and more;
      // and never an honors option over a regular one: UCSD's MATH 31AH-CH is
      // named beside the regular series everywhere, and alone by a few courses.)
      const serves = option => mayNeed.map(named => option.some(code => named.has(code)));
      const honorsIn = option => option.filter(isHonors).length;
      const maybe = (a, b) => {
        if (honorsIn(a) !== honorsIn(b)) return 0;
        const sa = serves(a), sb = serves(b);
        if (sa.every((x, i) => x || !sb[i]) && sa.some((x, i) => x && !sb[i])) return 1;
        if (sb.every((x, i) => x || !sa[i]) && sb.some((x, i) => x && !sa[i])) return -1;
        return 0;
      };
      const better = (a, b) => score(a) - score(b) || maybe(a, b);
      // (An option whose courses all earn credit beside the other choices comes first.)
      const chosen = choices.get(set);
      const clashes = new Map(set.options.map(option => [option, withoutCreditIn(set, option)]));
      // (Then one whose prerequisites the other choices bring.)
      const stuck = new Map(set.options.map(option => [option, stuckIn(set, option)]));
      const fits = set.options.filter(option => option !== chosen && (
          clashes.get(option) < clashes.get(chosen) ? leftOpen(set, option) < 10
          : clashes.get(option) === clashes.get(chosen) && stuck.get(option) < stuck.get(chosen) ? leftOpen(set, option) < 10 && honorsIn(option) <= honorsIn(chosen)
                                                    : clashes.get(option) === clashes.get(chosen) && stuck.get(option) === stuck.get(chosen) && better(option, chosen) > 0 &&
                                                      leftOpen(set, option) <= leftOpen(set, chosen) &&
                                                      doesForBoth(set, option) >= doesForBoth(set, chosen) &&
                                                      alsoChosen(set, option) <= alsoChosen(set, chosen)))
        .sort((a, b) => clashes.get(a) - clashes.get(b) || stuck.get(a) - stuck.get(b) || better(b, a))[0];
      // (An option the student already started stays.)
      if (fits && !chosen.some(code => inPlanOrDone(code)) && !(set.begun && set.begun[set.options.indexOf(chosen)])) choices.set(set, fits);
    }
  }
  // Beside the chosen course of its own option, a course isn't planned for this
  // list. It stays if a required course names it and nothing else that it names
  // is chosen: with MATH 2A taken, MATH 4A needs 2B.
  const chosenCodes = new Set(Array.from(choices.values()).flat());
  const isRequired = code => !!nodesById[code] && nodesById[code].role === "required";
  const besideNeeded = code => requiredMayNeed.some(named => named.has(code) &&
    !Array.from(named).some(c => inPlanOrDone(c) || chosenCodes.has(c) || (isRequired(c) && needed.has(c))));
  for (const set of sets) {
    const options = set.options;
    const chosen = choices.get(set);
    for (const option of options) {
      // (A course in both options, like MATH 20D, stays: the chosen one needs it.)
      // (Nor a course the major requires anyway, like CSE 151B in AI.)
      // (In a list read by optionParts it isn't planned for the list, but a later
      // course that needs it can bring it: EARTH 134 needs MATH 3A-B, also when
      // the student took MATH 34A-B for the list.)
      if (option !== chosen) option.forEach(code => {
        if (chosen.includes(code) || isRequired(code)) return;
        if (set.open) needed.delete(code); else skip.add(code);
      });
    }
    (set.others || []).forEach((codes, i) => codes.forEach(code => {
      if (chosen.includes(code) || inPlanOrDone(code)) return;
      if (!set.open) skip.add(code);
      else if (options[i] === chosen && besideNeeded(code)) chosenCodes.add(code);
      else if (!isRequired(code)) needed.delete(code);
    }));
  }
  // (Last, because a course one list decided against can be another's choice.)
  for (const set of sets) {
    if (set.required) choices.get(set).forEach(code => { needed.add(code); skip.delete(code); });
  }
  // An AP exam counts as one of its courses: Irvine's World History is HISTORY
  // 21B or 21C, so a program that needs both needs the second one taken.
  const byName = new Set(graph.nodes.filter(n => n.role === "required").map(n => n.id)
    .concat(sets.filter(set => set.required).flatMap(set => choices.get(set))));
  const counted = [];
  const besideExam = new Set();
  for (const code of new Set(graph.major.sections.flatMap(s => coursesInRequirement(s.requirement)))) {
    if (!byName.has(code)) continue;
    if (!examSpent(code, counted, examChoices())) counted.push(code);
    else if (stillToTake(code)) besideExam.add(code);
  }
  besideExam.forEach(code => needed.add(code));
  // A course that is only a prerequisite is kept only if a course still wanted
  // needs it: MATH 32B was added for the Physics 1 series, but with the Physics 5
  // series chosen instead nothing needs it.
  const wanted = new Set(Array.from(needed).filter(code => !skip.has(code)));
  const reached = withPrerequisites(Array.from(wanted).filter(code => nodesById[code] &&
    (byName.has(code) || (nodesById[code].in_major && nodesById[code].role !== "elective"))), wanted);
  const list = prerequisiteOrder(Array.from(reached)
    .filter(code => (!inPlanOrDone(code) || besideExam.has(code)) && nodesById[code] && nodesById[code].status === "active"));
  let placed = 0;
  plan.auto = plan.auto || {};
  for (const code of list) {
    if (placeCourse(code)) {
      plan.auto[code] = true;
      placed += 1;
    }
  }
  repairOrder();

  // Elective slots, for lists of courses still short.
  let slots = 0;
  let lastResort = false;      // (then also a course whose exam counts as another one: stillToTake)
  const there = code => inPlanOrDone(code) && !(lastResort && stillToTake(code));
  const fillLists = () => graph.major.sections.forEach(function (section, i) {
    (function visit(node, key, insideChoice) {
      if (!node.items || node.optional) return;
      // A list of courses, or of short sequences ("ECE 152A + 152B"), to choose from.
      // (A written rule in the list, such as "or another approved course",
      // doesn't stop slots: the courses listed are still the choices.)
      const leafList = (node.type === "choose" || node.type === "units") &&
        (node.items.some(item => item.type !== "text") || node.open) && !node.items.some(item => isSmallExtra(node, item)) &&
        node.items.every(item => item.type === "course" || item.type === "text" ||
                                 ((item.type === "all" || item.count === 1) && item.items.every(c => c.type === "course" ||
                                   // ("both BCH 110A/110HA and BCH 110B/110HB": a pair of "one of"s.)
                                   (item.type === "all" && oneOfCourses(c)) ||
                                   // ("CHE 199, for 3 units, or CHE 194HA".)
                                   (c.type === "units" && c.items.length === 1 && c.items[0].type === "course") ||
                                   // ("PHYSICS 3A-3C or PHYSICS 7C-7E" as one item of a list: a choice of series.)
                                   (item.type === "choose" && c.type === "all" && c.items.every(d => d.type === "course")))));
      // (A choice between lists, "one of two 6-course concentrations", isn't
      // a list itself: its first list is filled instead.)
      const met = () => { const p = progress(node, key); return p.have >= p.need; };
      if (met()) return;
      // An "at least one astronomy course" limit is met with real courses first:
      // an elective slot could be anything, so it can't count for it.
      // (Counted as progress counts them: a planned A&O SCI 101 that another
      // list takes doesn't count for this one.)
      const countedHere = limit => countedInLimit(node, key, limit, allocateCourses());
      for (const limit of node.limits || []) {
        if (limit.least === undefined) continue;
        // (Courses whose prerequisites are planned already, and that run in
        // the regular year, first: of MSE's technical electives, BME 110B
        // waits on BME 60B and 110A, while MSE 141 can be taken now.)
        const unmet = code => (plannable((nodesById[code] || {}).requires) ? 0 : 1);
        const summerOnly = code => {
          const quarters = (nodesById[code] || {}).offered || [];
          return quarters.length && quarters.every(q => q === "Summer") ? 1 : 0;
        };
        // (Then the one that fits earliest: UCLA's A&O SCI 101 is Fall only and
        // 5 units, and every Fall is nearly full, while A&O SCI 102 fits now.)
        const fitsAt = code => {
          if (inPlanOrDone(code) || !nodesById[code]) return Infinity;
          const slot = earliestSlot(code, 0, concurrentPartners(code));
          return slot ? slotIndex(slot) : Infinity;
        };
        const ordered = limit.codes.map((code, k) => [code, k, fitsAt(code)])
          .sort((a, b) => (summerOnly(a[0]) - summerOnly(b[0])) || (unmet(a[0]) - unmet(b[0])) ||
                          (a[2] - b[2]) || (a[1] - b[1]))
          .map(pair => pair[0]);
        for (const code of ordered) {
          if (countedHere(limit) >= limit.least) break;
          if (inPlanOrDone(code) || !nodesById[code] || nodesById[code].status !== "active" || besidePlan(code)) continue;
          if (unitsOf(code) < (node.each_units || 0)) continue;
          // (A course whose "one of" item is met already, by a cross-listed
          // twin, adds nothing: ENSC 103 planned, ENTX 103 is left.)
          const twinPlanned = node.items.some(item => item.type === "choose" && item.count === 1 &&
            item.items.some(c => c.code === code) && item.items.some(c => c.code !== code && inPlanOrDone(c.code)));
          if (twinPlanned) continue;
          if (placeCourse(code)) {
            plan.auto[code] = true;
            placed += 1;
          }
        }
      }
      if (met()) return;
      const shortOneOf = node.type === "choose" && node.count === 1 && node.items.length <= 4 && !node.open;
      if (leafList && !shortOneOf && (slotsAllowed(section.name) || pooled(node) || node.open) && !repeatList(node)) {
        let p = progress(node, key);
        while (p.have < p.need && slots < 60) {
          if (!addElectiveSlot(key)) return;
          slots += 1;
          const before = p.have;
          p = progress(node, key);
          // (A slot that doesn't count, against an "at least" limit only real
          // courses can meet, isn't added again and again.)
          if (p.have <= before) {
            plan.electives.pop();
            slots -= 1;
            return;
          }
        }
        return;
      }
      // Where slots don't fit (a short "one of", or a list in "Preparation
      // for the major", which belongs in the first years), pick courses.
      if (leafList) {
        placed += pickCourses(node, key, there);
        slots += repeatSlots(node, key);
        return;
      }
      // A list of required courses inside a choice (one concentration of
      // five): the map calls them electives, so they're placed here.
      if (node.type === "all" && insideChoice) {
        for (const item of node.items) {
          if (item.type !== "course" || !item.code || there(item.code)) continue;
          if (nodesById[item.code] && nodesById[item.code].status === "active" && placeCourse(item.code)) {
            plan.auto[item.code] = true;
            placed += 1;
          }
        }
      }
      // Fill a choice's parts only until the choice is met, so "one of two
      // tracks" doesn't get both. (The chosen option first.)
      const set = sets.find(s => s.open && s.node === node);
      const picked = set ? set.options.indexOf(choices.get(set)) : 0;
      const order = node.items.map((item, j) => j).sort((a, b) => (b === picked) - (a === picked));
      // (Of whole tracks, only the chosen ones at first, also when one ends a course
      // short: Davis's Sustainable Agriculture had places in all three of its tracks.)
      const tracks = node.type === "choose" && node.items.every(item => item.type === "all");
      for (const j of tracks && !lastResort ? order.slice(0, node.count) : order) {
        if (node.type === "choose" && met()) break;
        visit(node.items[j], key + "." + j, insideChoice || node.type === "choose");
      }
    })(section.requirement, "s" + i, false);
  });
  // (Again when a list filled later took a course from one filled before it.)
  for (let round = 0; round < 3; round++) {
    const before = placed + slots;
    fillLists();
    if (placed + slots === before || everyRequirementPlanned()) break;
  }
  if (allocateCourses().toTake.size && !everyRequirementPlanned()) {
    lastResort = true;
    fillLists();
  }
  // Courses placed for a list (DESMA 28 from a "choose" list) bring the
  // prerequisites they need (DESMA 25), a few rounds deep.
  const broughtOutright = new Set();
  for (let round = 0; round < 3; round++) {
    const missing = new Set();
    const free = freeOfClashes(Object.keys(plan.placed).filter(code => nodesById[code] && nodesById[code].in_major));
    // (`outright`: the course is needed by a course the major requires, with
    // no "one of" between them. And so on: Santa Cruz's MATH 103A needs 23B,
    // which needs 23A.)
    let outright = false;
    const want = function walk(node) {
      if (!node) return;
      if (node.type === "course") {
        const info = nodesById[node.code];
        // (Not a course of a "one of" option Auto-fill decided against: the
        // Mathematics 31 series when it took Life Sciences 30. That stays
        // flagged for the student to choose. But a required course's own
        // prerequisite is added: Irvine's Dance Choreography requires DANCE
        // 164, which needs DANCE 163, an option of a list it chose 164 for.)
        // (Nor one that would cost a course of the major its credit: Davis's BIS 2A
        // before BIO 2. The course that asks for it stays flagged.)
        if (!inPlanOrDone(node.code) && info && info.status === "active" && !retired(node.code) &&
            (!skip.has(node.code) || outright) && free(node)) {
          missing.add(node.code);
          if (outright) broughtOutright.add(node.code);
        }
      } else if (node.type === "and") {
        node.items.forEach(walk);
      } else if (node.type === "or") {
        if (hasPlacementOption(node)) return;
        const options = node.items.filter(hasCourses);
        // (plannable: a cross-listed twin inside an option is a "one of",
        // so Merced's "EE 102, EE 105 and EE 122 (or ME 141)" is met.)
        // (Nor when a course found just before brings one: EARTH 134 takes MATH
        // 2A-B or 3A-B, and EARTH 124IG the same two the other way round.)
        if (options.some(o => canBeMet(o, code => inPlanOrDone(code) || missing.has(code)))) return;
        // (The first option, unless it brings a course with no term in the
        // recent schedule: then the option, of those that don't, that adds
        // the fewest courses with their prerequisites. Merced's ENGR 194
        // lists CHE 150, a new course, first; it brought the whole Chemical
        // Engineering chain to Electrical Engineering plans. Options with a
        // course Auto-fill chose against are left: they add nothing.)
        // (Honors courses aren't the way round a credit rule: after Davis's CHE 4A-B, CHE 2B
        // earns nothing, and CHE 2AH-2BH would be the same chemistry again.)
        const fits = options.filter(o => canBeMet(o, c => nodesById[c] && nodesById[c].status === "active"));
        const newHonors = o => coursesIn(o).some(c => isHonors(c) && !inPlanOrDone(c));
        const freeOnes = fits.filter(free);
        const usable = freeOnes.every(newHonors) && !fits.every(newHonors) ? [] : freeOnes;
        let pick = usable[0];
        if (pick && addsUnscheduled(pick, 0, skip)) {
          let best = Infinity;
          usable.slice(1).forEach(o => {
            if (coursesIn(o).some(c => skip.has(c) && !inPlanOrDone(c)) || addsUnscheduled(o, 0, skip)) return;
            const cost = addedCost(o, new Set(), 0, skip);
            if (cost < best) { best = cost; pick = o; }
          });
        }
        const was = outright;
        outright = false;
        if (pick) walk(pick);
        outright = was;
      }
    };
    // (A course already passed needs nothing more: CMPSC 16 passed means no CMPSC 8.)
    Object.keys(plan.placed).filter(code => !isDone(code)).forEach(code => {
      outright = broughtOutright.has(code) || (!!nodesById[code] && nodesById[code].role === "required");
      want(nodesById[code] && nodesById[code].requires);
    });
    if (!missing.size) break;
    for (const code of prerequisiteOrder(Array.from(missing))) {
      if (placeCourse(code)) {
        plan.auto[code] = true;
        placed += 1;
      }
    }
    repairOrder();
  }
  if (placed) repairOrder();
  // Last, a place for the course that replaces each required course that
  // can't be taken now (retired, or not in the current catalog).
  const held = planSubstitutes();
  if (held.length) repairOrder();
  pullLateCourses();
  // General education slots in the room left (ge.js).
  const ge = typeof planGeSlots === "function" ? planGeSlots() : { added: 0, left: 0 };
  if (!quiet) {
    // When nothing is left to plan, so and what's left to read (plan-check.js).
    const failed = Object.keys(plan.placed).filter(failedCourse);
    const again = failed.length ? " " + failed.join(", ") + (failed.length === 1 ? " was failed, so it doesn't" : " were failed, so they don't") +
      " count: click " + (failed.length === 1 ? "it" : "each one") + " to plan it again." : "";
    const finished = ge.left || failed.length ? { words: "", toRead: "", notes: 0 } : finishedPlan();
    const holds = held.length ? " " + held.join(", ") + (held.length === 1 ? " isn't" : " aren't") +
      " in the current catalog: the plan holds " + (held.length === 1 ? "its place" : "their places") +
      " (dashed). Ask your department which course to take instead." : "";
    const replanned = (dropped || []).filter(code => plan.placed[code]).length;
    const out = (dropped || []).filter(code => !plan.placed[code]);
    const parts = [howMany(placed + held.length - replanned, "course")];
    if (slots) parts.push(howMany(slots, "elective slot"));
    if (ge.added) parts.push(howMany(ge.added, "general education slot"));
    const last = parts.pop();
    const text = "Auto-fill placed " + (parts.length ? parts.join(", ") + " and " : "") + last + "." +
        (slots || ge.added ? " Click a slot to choose its course." : "") +
        (ge.left ? " " + howMany(ge.left, "general education slot") + " didn't fit." : "") +
        (out.length ? " It changed an earlier choice of its own: " + out.join(", ") + (out.length === 1 ? " is" : " are") + " out." : "") + holds + again;
    say(text + finished.words + finished.toRead);
    planEl.message.textContent = text;       // (the end again, with its button)
    sayFinished(finished);
  }
}

/*
  Of some courses only one earns credit (student.js, besidePlan). These four keep
  Auto-fill from planning two of them:
    clashesBeside()      how many courses of an option earn nothing beside others, or would
                         cost one of those its credit? Riverside's MATH 5C does for "MATH
                         5C or 9B", when Physics needs MATH 9C.
    creditClashes()      the same for a "one of" beside the courses the plan needs anyway
                         and the options chosen for the other lists
    freeOfClashes()      for a prerequisite: can it be met without costing one of
                         `planned` its credit? (It comes first, and needs no credit itself.)
    withPrerequisites()  `start` and the prerequisites it needs, of those in `wanted`
*/
let ruledCache = { graph: null, codes: new Set() };
// Is this option of an "or" a way in that a student can count on, though it names no
// course? UCSB's ECON 5 wants "MATH 34B or 2B, or 3B can be taken simultaneously". Not
// consent, an equivalent or an exam score: those the student would have to have.
function anotherWay(item) {
  if (item.type !== "condition" || item.kind === "consent") return false;
  return hasPlacementOption({ type: "or", items: [item] }) || !/equivalent|exam|score|better|higher/i.test(item.text || "");
}

function ruledCourses() {
  if (ruledCache.graph !== graph) {
    const rules = (graph.one_credit || []).filter(rule => !rule.units);
    ruledCache = { graph: graph, codes: new Set(rules.flatMap(rule => rule.codes.concat(rule.after || [])).flatMap(codesOf)) };
  }
  return ruledCache.codes;
}

// What a credit rule can touch when `codes` are planned:
//   { courses: [[code, is it planned for its own sake?], ...], with what they need outright,
//     oneOf: [the "one of" prerequisites of all of these] }
function ruledWithNeeds(codes) {
  const ruled = ruledCourses();
  if (!ruled.size) return { courses: [], oneOf: [] };
  const found = new Map(codes.map(code => [code, true]));
  const oneOf = [];
  const toVisit = codes.slice();
  const visit = function (node) {
    if (!node || node.type === "condition") return;
    if (node.type === "and") return node.items.forEach(visit);
    if (node.type === "or") {
      if (!node.items.some(anotherWay) && !canBeMet(node, inPlanOrDone) && coursesIn(node).some(code => ruled.has(code))) oneOf.push(node);
      return;
    }
    if (found.has(node.code) || inPlanOrDone(node.code) || !nodesById[node.code] || nodesById[node.code].status !== "active") return;
    found.set(node.code, false);
    toVisit.push(node.code);
  };
  while (toVisit.length) visit((nodesById[toVisit.pop()] || {}).requires);
  return { courses: Array.from(found).filter(([code]) => ruled.has(code)), oneOf: oneOf };
}

// ("No credit for SPAN 50 after SPAN 190" is no clash: 190 needs 50, so it comes after.)
// (But MATH 20A takes MATH 10A or a placement test, so nothing puts 10A first.)
const namesOutsidePlacement = (node, code) => !!node && (node.type === "course" ? node.code === code
  : !hasPlacementOption(node) && (node.items || []).some(item => namesOutsidePlacement(item, code)));
const neededBefore = (a, b) => namesOutsidePlacement((nodesById[b] || {}).requires, a) && !earnsNothingAfter(b, a);
const clash = ([a, countsA], [b, countsB]) =>
  (countsA && earnsNothingAfter(a, b) && !neededBefore(a, b)) || (countsB && earnsNothingAfter(b, a) && !neededBefore(b, a));
const comesBefore = (a, b) => coursesIn((nodesById[b] || {}).requires).includes(a) && !earnsNothingAfter(b, a);

function clashesBeside(option, others) {
  const own = ruledWithNeeds(option);
  // (A course from an exam loses nothing beside them, and takes nothing away: besidePlan.)
  const beside = others.courses.filter(([code]) => !own.courses.some(([c]) => c === code) && !examOnly(code));
  const forCredit = courses => courses.filter(([, counts]) => counts).map(([code]) => code);
  // (A "one of" prerequisite clashes when each of its options does: STAT 155 needs
  // MATH 9C or 9HC, and neither goes with MATH 5C.)
  const stuck = (oneOf, courses) => oneOf.filter(node => !freeOfClashes(forCredit(courses))(node)).length;
  return own.courses.filter(course => !inPlanOrDone(course[0]) && ((course[1] && besidePlan(course[0])) ||
    beside.some(other => clash(course, other)))).length + stuck(others.oneOf, own.courses) + stuck(own.oneOf, beside);
}

function creditClashes(needed, inSets, choices) {
  if (!ruledCourses().size) return () => 0;
  // (A course required by name is certain, also when a "one of" names it too: Irvine's
  // Chemistry B.S. requires MATH 2A, one of the two series of a biology major.)
  const certain = ruledWithNeeds(Array.from(needed).filter(code => nodesById[code].in_major &&
    (nodesById[code].role === "required" || (!inSets.has(code) && nodesById[code].role !== "elective"))));
  return function (set, option) {
    const all = [certain].concat(Array.from(choices).filter(([other, chosen]) => other !== set && (other.required || chosen.some(code => needed.has(code)))).map(([, chosen]) => ruledWithNeeds(chosen)));
    return clashesBeside(option, { courses: all.flatMap(part => part.courses), oneOf: all.flatMap(part => part.oneOf) });
  };
}

function freeOfClashes(all) {
  const planned = all.filter(code => !examOnly(code));
  // (Nor a course that earns nothing after one the student has: MATH 9C after MATH 5C.
  // What asks for it stays flagged.)
  const had = Array.from(ruledCourses()).filter(code => doneDirectly(code) && !examOnly(code));
  return function free(node) {
    if (!node || node.type === "condition") return true;
    if (node.type === "course") return inPlanOrDone(node.code) || !had.some(code => earnsNothingAfter(node.code, code)) && !planned.some(code => earnsNothingAfter(code, node.code) && !comesBefore(code, node.code));
    return node.type === "and" ? node.items.every(free) : !hasCourses(node) || node.items.filter(hasCourses).some(free);
  };
}

function withPrerequisites(start, wanted) {
  const reached = new Set(start);
  const free = freeOfClashes(start);
  let choicesLeft = [];         // the "one of" prerequisites, looked at once all the others are in
  const meets = (node, have) => node.type === "course" ? have(node.code)
    : node.type === "and" ? node.items.filter(hasCourses).every(item => meets(item, have))
    : node.items.filter(hasCourses).some(item => meets(item, have));
  const inPlace = code => reached.has(code) || inPlanOrDone(code);
  function visit(node) {
    if (!node) return;
    if (node.type === "course") {
      if (!wanted.has(node.code) || reached.has(node.code) || !free(node)) return;
      reached.add(node.code);
      visit(nodesById[node.code].requires);
    } else if (node.type === "and") {
      node.items.forEach(visit);
    } else if (node.type === "or" && hasCourses(node)) {
      choicesLeft.push(node);
    }
  }
  // (A course the student has needs nothing more: with MATH 31A from AP Calculus, no MATH 1.)
  start.filter(code => !isDone(code) || stillToTake(code)).forEach(code => visit(nodesById[code].requires));
  // Of each, the first option that can be met whole (an honors course last); and
  // first those that leave no choice.
  const honors = item => coursesIn(item).filter(isHonors).length;
  const old = item => coursesIn(item).filter(code => (nodesById[code] || {}).replaced_by).length;
  const optionsOf = function (node) {
    const some = node.items.filter(hasCourses).filter(item => free(item) && coursesIn(item).some(code => wanted.has(code)));
    const whole = some.filter(item => meets(item, code => inPlace(code) || wanted.has(code)));
    return (whole.length ? whole : some).sort((a, b) => honors(a) - honors(b) || old(a) - old(b));
  };
  while (choicesLeft.length) {
    choicesLeft = choicesLeft.filter(node => !meets(node, inPlace) && optionsOf(node).length);
    const next = choicesLeft.find(node => optionsOf(node).length === 1) || choicesLeft[0];
    if (!next) break;
    choicesLeft = choicesLeft.filter(node => node !== next);
    visit(optionsOf(next)[0]);
  }
  return reached;
}

/*
  A course the program names that can't be taken now: retired (no longer in
  the catalog) or listed as inactive. A student who took it marks it taken.
  Otherwise its department names a course to take in its place, so Auto-fill
  holds a place in the plan for that course: the retired code, marked
  "substitute" (isSubstitute) until the student marks it taken or moves it.
*/
function cannotTakeNow(code) {
  const node = nodesById[code];
  return !!node && (!!node.retired || node.status === "not_in_catalog" || node.status === "inactive");
}

function isSubstitute(code) {
  return !!plan.placed[code] && !isDone(code) && cannotTakeNow(code);
}

// For each required part still short only because its course can't be taken
// now, hold that course's place. Returns the codes held.
function planSubstitutes() {
  const held = [];
  graph.major.sections.forEach(function (section, i) {
    if (section.optional || section.requirement.optional) return;
    (function visit(node, key) {
      if (!node || node.optional || node.type === "text") return;
      const met = () => { const p = progress(node, key); return p.have >= p.need; };
      if (met()) return;
      if (node.type === "course") {
        if (node.code && !inPlanOrDone(node.code) && cannotTakeNow(node.code) && placeCourse(node.code)) {
          plan.auto[node.code] = true;
          held.push(node.code);
        }
        return;
      }
      // (A list, "choose 2", stops once it's met: it doesn't hold a place
      // for every retired course it names.)
      for (let j = 0; j < (node.items || []).length; j++) {
        if (node.type !== "all" && met()) break;
        visit(node.items[j], key + "." + j);
      }
    })(section.requirement, "s" + i);
  });
  return held;
}

/*
  A list asking for more than its courses can give once: "6 of" MUS A 42,
  or 6 units from two 1-unit ensembles. The courses are taken again, so the
  rest is filled with repeat slots of the first one (pickCourses places
  each course once first).
*/
// The courses a requisite tree needs outright (not one option of a "one of").
// Every course a requisite names, in "and" or "or" parts.
function anyCourses(node) {
  if (!node) return [];
  if (node.type === "course") return [node.code];
  return (node.items || []).flatMap(anyCourses);
}

function andCourses(node) {
  if (!node) return [];
  if (node.type === "course") return [node.code];
  if (node.type === "and") return node.items.flatMap(andCourses);
  return [];
}

function repeatList(node) {
  const codes = node.items.filter(i => i.type === "course" && i.code).map(i => i.code);
  if (!codes.length || codes.length !== node.items.filter(i => i.type !== "text").length) return false;
  if (node.type === "choose") return node.count > codes.length;
  if (node.type === "units") return node.units > codes.reduce((sum, code) => sum + unitsOf(code), 0);
  return false;
}

function repeatSlots(node, key) {
  if (!repeatList(node)) return 0;
  const course = node.items.find(i => i.type === "course" && nodesById[i.code] && nodesById[i.code].status === "active");
  if (!course) return 0;
  let added = 0;
  let p = progress(node, key);
  while (p.have < p.need && added < 12) {
    if (!addElectiveSlot(key, course.code)) break;
    added += 1;
    p = progress(node, key);
  }
  return added;
}

/*
  "One of PLS 192 and PLS 199, at least 3 units", or "2 units of PLS 192": once
  a list's places are filled, the variable-unit courses Auto-fill planned for it
  get the units still missing, if they can have that many. (Left alone, each
  counts with its fewest units, and the list would take a second course.)
*/
function giveMissingUnits(node, key) {
  const inUnits = node.type === "units";
  if (!inUnits && !node.min_units) return;
  const counted = allocateCourses();
  const places = inUnits ? [] : filledPlaces(node, key, counted);
  if (!inUnits && places.length < node.count) return;
  const codes = inUnits ? counted[key] || [] : places.flatMap(place => place.codes);
  const spare = code => plan.auto[plannedAs(code)] && !plan.grades[plannedAs(code)] ? unitRange(code)[1] - unitsOf(code) : 0;
  let missing = inUnits ? node.units - progressWith(node, key, counted).have : node.min_units - totalUnits(codes);
  if (missing <= 0 || codes.reduce((sum, code) => sum + spare(code), 0) < missing) return;
  for (const code of codes) {
    const more = Math.min(missing, spare(code));
    if (more <= 0) continue;
    const as = plannedAs(code);
    plan.units[as] = unitsOf(code) + more;
    missing -= more;
    // (With more units its quarter can go over the limit: then it goes to the first one with room.)
    if (quarterUnits(plan.placed[as]) > plan.cap && placeCourse(as)) plan.auto[as] = true;
  }
}

/*
  Courses for a list that doesn't take elective slots, until it's met. The
  best choices first:
    - one already done or planned (it may count here);
    - one taught in Fall, Winter or Spring;
    - one whose prerequisites are done or planned already (so the plan
      doesn't grow a chain of courses just for this);
    - then the catalog's order.
  An option that is a short sequence ("ECE 152A + 152B") is placed whole.
  Returns how many courses were placed. `there(code)`: is this course done or
  planned, so nothing to place?
*/
// A "one of" over plain courses ("BCH 110A or BCH 110HA").
function oneOfCourses(node) {
  return node.type === "choose" && node.count === 1 && node.items.every(c => c.type === "course");
}

function pickCourses(node, key, there) {
  // Each course is an option; so is each course of a "one of" inside the
  // list; a group ("all of") is one option, taken whole. (With "MATH 100A, 100B
  // and one more" the one more isn't 100A or 100B again, though its list has them.)
  // (Prerequisites that would earn no credit are missing too: San Diego's MATH 100C, after
  // 100B, for a student who has taken 103A-B.)
  const freeNow = freeOfClashes([]);
  const canFollow = code => there(code) || freeNow(nodesById[code].requires);
  const oneMore = function (oneOf, group) {
    const named = group.items.filter(c => c.type === "course").map(c => c.code);
    const others = oneOf.items.filter(c => !named.includes(c.code) && nodesById[c.code] && nodesById[c.code].status === "active" &&
                                           !(besidePlan(c.code) && !there(c.code)));
    const codes = others.map(c => c.code);
    return others.length ? codes.filter(canFollow).concat(codes.filter(code => !canFollow(code))) : oneOf.items.map(c => c.code);
  };
  const options = node.items.flatMap(function (item) {
    if (item.type === "course") return item.code ? [[item.code]] : [];
    if (item.type === "choose") return item.items.flatMap(function (c) {
      if (c.type === "course") return c.code ? [[c.code]] : [];
      // (A series in a "one of": the series is one option, taken whole.)
      if (c.type === "all" && c.items.every(d => d.type === "course" && d.code)) return [c.items.map(d => d.code)];
      return [];
    });
    if (item.type === "all") return [item.items.map(c => oneOfCourses(c) ? oneMore(c, item)[0] : c.code)];
    return [];
  });
  // Last of all, such a group with a second "one more": the first can be missing in
  // another list too. (Mathematics B.S. asks for one with MATH 140A-B and for one with
  // 100A-B, so MATH 100C alone completes neither while the other has 100B.)
  // (When the first is in the plan already, the second is a new one: the other list counts the first.)
  const twoMore = function (oneOf, group) {
    const codes = oneMore(oneOf, group);
    const second = there(codes[0]) ? codes.find(code => !there(code)) : codes[1];
    return second ? [codes[0], second] : codes.slice(0, 2);
  };
  const withTwo = node.items.filter(item => item.type === "all" && item.items.some(c => oneOfCourses(c) && oneMore(c, item).length > 1))
    .map(item => item.items.flatMap(c => oneOfCourses(c) ? twoMore(c, item) : [c.code]));
  // ("A minimum of 4 units each": a research course of 1 to 4 units is planned for 4,
  // if the list has nothing else.)
  const each = node.each_units || 0;
  const most = option => option.reduce((sum, code) => sum + unitRange(code)[1], 0);
  const small = option => totalUnits(option) < each;
  const usable = options.concat(withTwo).filter(option => option.every(code => nodesById[code] && nodesById[code].status === "active") && most(option) >= each);
  const regular = option => option.every(code => {
    if ((nodesById[code] || {}).replaced_by) return false;
    const quarters = (nodesById[code] || {}).offered || [];
    return !quarters.length || quarters.some(q => q !== "Summer");
  });
  const missing = option => option.reduce((n, code) => {
    const requires = (nodesById[code] || {}).requires;
    if (!requires || hasPlacementOption(requires) || (plannable(requires) && freeNow(requires))) return n;
    return n + 1;
  }, 0);
  // (A course that earns no credit beside the plan's isn't an option. One that would
  // make an exam's credit give way comes last.)
  const beside = (option, examToo) => option.some(code => !there(code) && besidePlan(code, examToo)) ? 1 : 0;
  const ranked = usable.slice().sort((a, b) => (beside(a, true) - beside(b, true)) ||
    (withTwo.includes(a) - withTwo.includes(b)) || (b.every(there) - a.every(there)) || (regular(b) - regular(a)) || (small(a) - small(b)) || (missing(a) - missing(b)));
  // How many courses count inside this list. ("Choose three, at least 12
  // units": the first course doesn't raise the count of places filled, but
  // it does count here.)
  const countedHere = function () {
    const counted = allocateCourses();
    return Object.keys(counted).filter(k => (k === key || k.startsWith(key + ".")) && counted[k] === true).length;
  };
  let placed = 0;
  giveMissingUnits(node, key);     // (Its courses can be in the plan already, for another list.)
  for (const option of ranked) {
    const before = progress(node, key);
    if (before.have >= before.need) break;
    if (option.every(there) || beside(option)) continue;
    const countedBefore = node.min_units ? countedHere() : 0;
    const forUnits = option.length === 1 && small(option) && !there(option[0]) ? option[0] : null;
    if (forUnits) plan.units[forUnits] = each;
    const added = prerequisiteOrder(option.filter(code => !there(code))).filter(code => placeCourse(code));
    if (forUnits && !added.length) delete plan.units[forUnits];
    added.forEach(code => { plan.auto[code] = true; });
    placed += added.length;
    // A variable-unit course in a list of units ("3 units of internship")
    // is planned for the units still missing, up to its most.
    if (node.type === "units") {
      added.forEach(function (code) {
        const range = unitRange(code);
        const missingUnits = node.units - progress(node, key).have;
        if (range[1] > range[0] && missingUnits > 0) plan.units[code] = Math.min(range[1], unitsOf(code) + missingUnits);
        // (With more units its quarter can go over the limit: then it goes to the first one with room.)
        if (plan.units[code] && quarterUnits(plan.placed[code]) > plan.cap && placeCourse(code)) plan.auto[code] = true;
      });
    }
    giveMissingUnits(node, key);
    // A course that only counts elsewhere doesn't help this list: take it back.
    if (progress(node, key).have <= before.have && !(node.min_units && countedHere() > countedBefore)) {
      added.forEach(code => { delete plan.units[code]; });
      added.forEach(code => { delete plan.placed[code]; delete plan.auto[code]; });
      placed -= added.length;
    }
  }
  return placed;
}

/*
  Courses in an order where each comes after the ones it needs (among the
  courses being added): a depth-first walk that adds a course only after
  its prerequisites. This is what a "topological sort" is (CS 24). Ties go
  by the map's column, then code.
*/
function prerequisiteOrder(codes) {
  const inList = new Set(codes);
  // (A lecture and its lab that require each other, PHYSICS 7D and 7LD, are
  // taken together: neither waits for the other.)
  const needs = new Map(codes.map(code => [code, coursesIn(nodesById[code].requires)
    .filter(c => inList.has(c) && c !== code && !coursesIn(nodesById[c].requires).includes(code))]));
  // Each round takes, of the courses whose listed prerequisites are in the
  // order, the one with the longest chain of the map's courses waiting on it
  // (chainAfter); then by the map's column, then code. MSE 165A comes before
  // MSE 165B, 165C and 189A (Fall, Winter, Spring, Fall), so it goes in
  // before a course nothing waits on, and the chain starts early.
  const order = [];
  const done = new Set();
  const rank = (a, b) => (chainAfter(b) - chainAfter(a)) || (nodesById[a].column - nodesById[b].column) || bySortKey(a, b);
  let left = codes.slice();
  while (left.length) {
    let ready = left.filter(code => needs.get(code).every(c => done.has(c)));
    if (!ready.length) ready = left;        // (a loop: the map has none, but be safe)
    const next = ready.sort(rank)[0];
    order.push(next);
    done.add(next);
    left = left.filter(code => code !== next);
  }
  return order;
}

// The longest chain of courses on the map that need a course, one after
// another (PHYSICS 7D: ENGRMAE 60, then 106, then 151A, then 151B: 4).
// Counted over the whole map, not only the courses being placed, since the
// courses that wait on it may be added later. Kept per map.
let chainCache = { graph: null, lengths: new Map() };
function chainAfter(code) {
  if (chainCache.graph !== graph) {
    const waiting = new Map();
    Object.values(nodesById).forEach(function (node) {
      coursesIn(node.requires).forEach(function (need) {
        if (need === node.id) return;
        if (!waiting.has(need)) waiting.set(need, []);
        waiting.get(need).push(node.id);
      });
    });
    chainCache = { graph: graph, lengths: new Map(), waiting: waiting };
  }
  const lengths = chainCache.lengths;
  const waiting = chainCache.waiting;
  function walk(c, trail) {
    if (lengths.has(c)) return lengths.get(c);
    if (trail.has(c)) return 0;
    trail.add(c);
    const n = (waiting.get(c) || []).reduce((most, next) => Math.max(most, 1 + walk(next, trail)), 0);
    trail.delete(c);
    lengths.set(c, n);
    return n;
  }
  return walk(code, new Set());
}

// A safety pass: a course that still sits before a prerequisite placed
// later (a full quarter can push a prerequisite back) is placed again.
/*
  A course Auto-fill put after the regular years, because the quarters it
  is offered in were full when its turn came, moves back when a course in
  one of those quarters can move to a later quarter with room. Riverside's
  CS 168 (Fall only) went to year 5 while Spring of year 4 was empty; CS 152
  moves to that Spring and CS 168 takes its Fall. When its prerequisites
  stop it, they are pulled back first, the same way, up to four deep
  (Irvine's CHEM 145A waits on CHEM 132A-C, which wait on CHEM 5). A move
  is kept only if no course's prerequisites stop being met. Elective slots
  past the regular years then move to a regular quarter with room, and
  empty years go. Quarters already over (firstOpenIndex, planner.js) get
  nothing: a student who is behind finishes later.
*/
function pullLateCourses() {
  const regularYears = plan.firstYear === 3 ? 2 : 4;
  const lastRegular = plan.firstYear + regularYears - 1;
  const yearOf = slot => Number(slot.split("-")[0]);
  const auto = plan.auto || {};
  const flagged = () => Object.keys(plan.placed).filter(c => missingPrereqs(c).length).sort().join("|");
  const open = firstOpenIndex();
  const regular = planSlots().filter(s => s.year <= lastRegular && s.q !== "U" && slotIndex(s.id) >= open);
  const movable = c => (auto[c] || placingAgain.has(c)) && !isDone(c) && !concurrentPartners(c).length;
  const fits = (code, slot) => offeredInSlot(code, slot) && slot.year >= placementYear(code) &&
    quarterUnits(slot.id, code) + unitsOf(code) <= plan.cap && metAt(courseInfo(code).requires, slotIndex(slot.id), code, true);
  let before = "";

  // Put `code` in `slot`, moving one other course of that quarter to a
  // later regular quarter if there's no room.
  function putIn(code, slot) {
    const from = plan.placed[code];
    if (fits(code, slot)) {
      plan.placed[code] = slot.id;
      if (flagged() === before) return true;
      plan.placed[code] = from;
      return false;
    }
    const others = Object.keys(plan.placed).filter(c => plan.placed[c] === slot.id && c !== code && movable(c));
    for (const other of others) {
      for (const later of regular.filter(s => slotIndex(s.id) > slotIndex(slot.id))) {
        plan.placed[other] = later.id;            // (moved first, so its units leave the quarter)
        if (fits(other, later) && fits(code, slot)) {
          plan.placed[code] = slot.id;
          if (flagged() === before) return true;
          plan.placed[code] = from;
        }
        plan.placed[other] = slot.id;
      }
    }
    return false;
  }

  // The planned courses that keep a requisite from being met by quarter
  // number i: in a "one of", those of the option already planned (CHEM 5,
  // of "CHEM 5 or MATH 3A and a programming course").
  function blockingCourses(node, i, self) {
    if (!node || metAt(node, i, self, true)) return [];
    if (node.type === "course") {
      const as = plannedAs(node.code);
      return as && as !== self && !isDone(as) ? [as] : [];
    }
    if (node.type === "and") return node.items.flatMap(item => blockingCourses(item, i, self));
    if (node.type === "or") {
      const planned = node.items.find(o => hasCourses(o) && plannable(o));
      return planned ? blockingCourses(planned, i, self) : [];
    }
    return [];
  }

  // Move `code` to a regular quarter before quarter number `limit`.
  function pullBefore(code, limit, depth) {
    const requires = courseInfo(code).requires;
    for (const slot of regular) {
      const i = slotIndex(slot.id);
      if (i >= limit) break;
      if (!offeredInSlot(code, slot) || slot.year < placementYear(code)) continue;
      const saved = Object.assign({}, plan.placed);
      if (!metAt(requires, i, code, true)) {
        const blocking = blockingCourses(requires, i, code);
        if (!depth || !blocking.length || !blocking.every(c => movable(c) && pullBefore(c, i, depth - 1)) ||
            !metAt(requires, i, code, true)) {
          plan.placed = saved;
          continue;
        }
      }
      if (putIn(code, slot)) return true;
      plan.placed = saved;
    }
    return false;
  }

  const late = Object.keys(plan.placed).filter(c => movable(c) && yearOf(plan.placed[c]) > lastRegular)
    .sort((a, b) => slotIndex(plan.placed[a]) - slotIndex(plan.placed[b]));
  for (const code of late) {
    before = flagged();
    const saved = Object.assign({}, plan.placed);
    if (!pullBefore(code, slotIndex(plan.placed[code]), 4) || flagged() !== before) plan.placed = saved;
  }
  // Elective slots past the regular years: to the regular quarter from year
  // 3 with the most room.
  for (const entry of plan.electives || []) {
    if (yearOf(entry.slot) <= lastRegular || entry.repeat) continue;
    let best = null;
    for (const slot of regular) {
      if (slot.year < Math.min(3, lastRegular)) continue;
      const used = quarterUnits(slot.id);
      if (used + slotUnits(entry) <= plan.cap && (best === null || used < quarterUnits(best.id))) best = slot;
    }
    if (best) entry.slot = best.id;
  }
  const used = Object.values(plan.placed).concat((plan.electives || []).map(e => e.slot));
  while (plan.years > regularYears && !used.some(slot => yearOf(slot) === plan.firstYear + plan.years - 1)) plan.years -= 1;
}

// Two courses that each need the other one first (Berkeley's ARMENI 1A and 1B)
// can't be put in order: each repair would move one of them after the other, a
// term later every time. Is that all that a course lacks where it is?
function lacksOnlyEachOther(code) {
  const index = slotIndex(plan.placed[code]);
  const requires = courseInfo(code).requires;
  const ready = (c, concurrent) => readyBy(c, index, concurrent);
  const needsThis = c => plannedAs(c) && plannable(courseInfo(c).requires) &&
                         !canBeMet(courseInfo(c).requires, other => !codesOf(code).includes(other) && inPlanOrDone(other));
  // (A lab that may be taken with its lecture, Riverside's CHEM 08LB, can still move to the lecture's term.)
  if (canBeMet(requires, (c, concurrent) => ready(c, concurrent) || (concurrent && needsThis(c)))) return false;
  return canBeMet(requires, (c, concurrent) => ready(c, concurrent) || (!concurrent && needsThis(c)));
}

function repairOrder() {
  for (let round = 0; round < 6; round++) {      // (a course moved later can leave the next one before it)
    let moved = false;
    for (const code of Object.keys(plan.placed)) {
      if (isDone(code) || !missingPrereqs(code).length) continue;
      // (A course with a grade, one in progress and one the student put in a term stay
      // where they are, with their "needs" mark: the student may have AP credit
      // or a placement score the plan doesn't know.)
      const own = !(plan.auto || {})[code];
      if (plan.grades[code] || (own && !placingAgain.has(code) && !plan.added[code])) continue;
      if (lacksOnlyEachOther(code)) continue;
      const before = plan.placed[code];
      delete plan.placed[code];
      if (!placeCourse(code)) plan.placed[code] = before;
      if (!own) plan.auto[code] = true;
      if (plan.placed[code] !== before) moved = true;
    }
    if (!moved) return;
  }
}

/*
  "Take one of" lists of 2–4 options: { options: [["MATH 2A"], ["MATH 3A"]],
  required }. `required` means every rule above it is "all of", so the
  student must take one of them (not one option among electives).
  A required list with an option that isn't courses only (a "one of", a list
  or a written rule inside it) is read by optionParts, and also has { node,
  open, begun, toChoose }: for each option, how many of its parts aren't courses
  by name, and whether the student has a course in one of those. An option that
  is only a list has no open part, but the number of courses to choose from it;
  one that is only a written rule can't be planned (open: Infinity).
*/
const isShortOneOf = node => node.type === "choose" && node.count === 1 && node.items.length <= 4;
const isAllOf = node => node.type === "all" ||
  (node.type === "choose" && node.count >= node.items.filter(i => i.type !== "text").length);

// "Choose one: 4 units", where the page also names a 1-unit colloquium (Davis's
// NAS 050): that course is enough, but Auto-fill plans one from the list beside it.
const isSmallExtra = (node, item) => node.type === "choose" && node.count === 1 && item.type === "course" && Boolean(item.code) &&
  node.items.some(other => other.min_units > unitsOf(item.code));

// An option's courses by name, { codes, open }. A "one of" inside it counts as
// one choice: one the student has, else the first the catalog still offers. (Of
// Davis's CHE 118A-C or 128A-C the second, when CHE 129A-B stand `beside` it in
// the option: those need 128A-B, and only one of the two series earns credit.)
function optionParts(item, beside) {
  if (item.type === "course" && item.code) return { codes: [item.code], open: 0 };
  if (item.items && isAllOf(item)) {
    const named = ruledWithNeeds(item.items.filter(i => !(i.items && isShortOneOf(i))).flatMap(i => optionParts(i).codes));
    // (And those of the group around it: ARE 106 needs ARE 100A, and another part of its track has ECN 100A.)
    if (beside) { named.courses = named.courses.concat(beside.courses); named.oneOf = named.oneOf.concat(beside.oneOf); }
    const parts = item.items.map(i => optionParts(i, named));
    return { codes: parts.flatMap(p => p.codes), open: parts.reduce((n, p) => n + p.open, 0) };
  }
  if (item.items && isShortOneOf(item)) {
    const clashes = new Map();
    const parts = item.items.map(i => optionParts(i)).filter(p => p.codes.length);
    parts.forEach(p => clashes.set(p, beside ? clashesBeside(p.codes, beside) : 0));
    const old = p => p.codes.some(code => (nodesById[code] || {}).replaced_by) ? 1 : 0;
    parts.sort((a, b) => clashes.get(a) - clashes.get(b) || old(a) - old(b));
    const offered = p => p.codes.every(code => nodesById[code] && nodesById[code].status === "active");
    // (The one whose prerequisites still earn credit: pickOneSets, "the lab that goes with".)
    const free = freeOfClashes([]);
    const goes = p => p.codes.every(code => free((nodesById[code] || {}).requires));
    return parts.find(p => p.codes.every(inPlanOrDone)) || parts.find(p => p.codes.some(inPlanOrDone)) ||
      parts.find(p => offered(p) && !p.open && goes(p)) || parts.find(p => offered(p) && !p.open) || parts.find(offered) || parts[0] || { codes: [], open: 1 };
  }
  // (A written rule is worse than any list: no slot in the plan stands for it.)
  return { codes: [], open: item.type === "text" ? 10 : 1 };
}

// The courses the map shows for an option: all but those of its longer lists.
function namedCourses(item) {
  if (item.type === "course") return item.code ? [item.code] : [];
  return item.items && (isAllOf(item) || isShortOneOf(item)) ? item.items.flatMap(namedCourses) : [];
}

const leftOpen = (set, option) => set.open ? set.open[set.options.indexOf(option)] : 0;

function pickOneSets() {
  const sets = [];
  // (The lab that goes with the lecture the student has: with CHEM 002B, the lab 02LB,
  // because 01LB needs CHEM 001B, which earns nothing now.)
  const free = freeOfClashes([]);
  // (And the courses required by name: with MATH 20A in one program, "MATH 10A or 20A" is 20A.)
  const certain = ruledWithNeeds(graph.nodes.filter(n => n.role === "required" && n.status === "active").map(n => n.id));
  // An option's courses: one course, or a group of them; inside a group, a
  // "one of" list counts as the course the student has or planned, else as its
  // first course still offered ("POLI 5 or POLI 5D or ECON 5" -> POLI 5).
  function codesOf(item) {
    if (item.type === "course") return item.code ? [item.code] : null;
    if (item.type === "all") {
      const parts = item.items.map(function (i) {
        if (i.type === "course") return i.code ? [i.code] : null;
        if (i.type === "choose" && i.count === 1 && i.items.length && i.items.every(c => c.type === "course" && c.code)) {
          const first = i.items.find(c => inPlanOrDone(c.code)) ||
            i.items.find(c => nodesById[c.code] && nodesById[c.code].status === "active" && free(nodesById[c.code].requires)) || i.items.find(c => nodesById[c.code] && nodesById[c.code].status === "active") || i.items[0];
          return [first.code];
        }
        return null;
      });
      return parts.every(Boolean) ? parts.flat() : null;
    }
    return null;
  }
  (function visitAll(nodes, required, share) {
    for (const [key, node] of nodes) {
      if (node.optional) continue;      // (an honors program isn't filled in)
      const shared = share || !!node.may_share;
      // "One of" up to four courses, or of any number of course groups
      // (Data Science: one of five two-course pairs). A longer list of
      // single courses is an elective list and gets a slot instead.
      const groups = node.items && node.items.every(i => i.type === "all");
      if (node.type === "choose" && node.count === 1 && node.items.length >= 2 && (node.items.length <= 4 || groups)) {
        const options = node.items.map(codesOf);
        if (options.every(Boolean)) {
          // (The other courses of an option's own "one of", like CHEM 14AE beside
          // 14A: not planned unless the student picks them.)
          const others = node.items.map(item => item.type !== "all" ? [] : item.items
            .filter(i => i.type === "choose" && i.count === 1).flatMap(i => i.items.map(c => c.code).filter(Boolean))
            .filter(code => !codesOf(item).includes(code)));
          sets.push({ options: options, others: others, required: required, share: shared });
          continue;
        }
        const parts = node.items.map(item => optionParts(item, certain));
        node.items.forEach((item, i) => { if (isSmallExtra(node, item)) parts[i].open += 2; });
        if (required && node.items.length <= 4 && parts.some(p => p.codes.length)) {
          sets.push({ node: node, options: parts.map(p => p.codes), required: true, share: shared,
                      open: parts.map((p, i) => p.codes.length ? p.open : coursesInRequirement(node.items[i]).length ? 0 : Infinity),
                      toChoose: node.items.map((item, i) => progress(item, key + "." + i)).map(p => p.need - p.have),
                      begun: node.items.map((item, i) => parts[i].open > 0 && progress(item, key + "." + i).have > 0),
                      others: node.items.map((item, i) => namedCourses(item).filter(code => !parts[i].codes.includes(code))) });
          continue;
        }
      }
      // ("Choose 5" of exactly five items is all of them.)
      if (node.items) visitAll(node.items.map((item, i) => [key + "." + i, item]), required && isAllOf(node), shared);
    }
  })(graph.major.sections.map((s, i) => ["s" + i, s.requirement]), true, false);
  return sets;
}

/*
  An elective slot goes, from year 3 on, in the quarter with the fewest
  units so far (the earliest one if several tie). Filling the first quarter
  with room each time used to load Fall and Winter of year 4 and leave
  Spring nearly empty; this spreads them out. A year is added only when
  no quarter has room. `home` is the list's program and the position inside
  it, if they aren't those of `key` now.
*/
function addElectiveSlot(key, repeat, home) {
  plan.electives = plan.electives || [];
  const slots = planSlots();
  const units = repeat ? unitsOf(repeat) : ELECTIVE_UNITS;
  // (A repeated course, like an ensemble, goes from the first year.)
  let from = repeat ? firstOpenIndex() : Math.max(0, slots.findIndex(s => s.year >= 3), firstOpenIndex());
  for (;;) {
    const list = planSlots();
    let best = null;
    for (let i = from; i < list.length; i++) {
      if (list[i].q === "U") continue;
      const used = quarterUnits(list[i].id);
      if (used + units <= plan.cap && (best === null || used < quarterUnits(best.id))) best = list[i];
    }
    if (best) {
      const entry = { id: "e" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), key: key, slot: best.id };
      Object.assign(entry, home || slotHome(key));
      if (repeat) entry.repeat = repeat;
      plan.electives.push(entry);
      return true;
    }
    if (plan.years + plan.firstYear - 1 >= MAX_YEARS) return false;
    plan.years += 1;
  }
}

// Move a course or elective slot one quarter earlier (-1) or later (+1).
function moveSelected(step) {
  const slots = planSlots();
  const elective = (plan.electives || []).find(e => e.id === planSelected);
  const current = elective ? elective.slot : plan.placed[planSelected];
  const index = slots.findIndex(s => s.id === current) + step;
  if (index < 0) return;
  if (index >= slots.length) {
    if (plan.years + plan.firstYear - 1 >= MAX_YEARS) return;
    plan.years += 1;
  }
  const target = planSlots()[index].id;
  if (elective) elective.slot = target;
  else {
    plan.placed[planSelected] = target;
    delete (plan.auto || {})[planSelected];     // (the student's choice now, as in moveTo)
    delete plan.added[planSelected];
  }
  planChanged();
}

function moveTo(id, slotId) {
  const elective = (plan.electives || []).find(e => e.id === id);
  // (Dropped under another code than the one in the plan: that one moves.)
  const as = elective ? null : plannedAs(id);
  if (as && as !== id && !failedCourse(as) && !canRepeat.has(id)) {
    say(id + " is the same course as " + as + ", which is in your plan: " + as + " moves.");
    id = as;
  }
  if (elective) elective.slot = slotId;
  else {
    plan.placed[id] = slotId;
    delete (plan.auto || {})[id];          // moved by hand: the student's choice now
    delete plan.added[id];
    const info = courseInfo(id);
    plan.info = plan.info || {};
    plan.info[id] = { title: info.title, units: info.units, offered: info.offered };
  }
  planChanged();
}

function removeSelected() {
  if ((plan.electives || []).some(e => e.id === planSelected)) {
    plan.electives = plan.electives.filter(e => e.id !== planSelected);
  } else {
    delete plan.placed[planSelected];
    delete plan.added[planSelected];
  }
  planSelected = null;
  planChanged();
  showPlanSummary();
}

