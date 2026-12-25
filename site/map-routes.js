/*
  map-routes.js: where each course sits on the map, and where the lines run.

  Two ideas make the map read as a map:
  - A course sits under the course it needs when it can, so a chain such as
    CMPSC 16, 24, 32 is one straight line down the page.
  - A line never passes behind words. It runs in the gaps: across between two
    lines of courses, and down between two columns. Lines that start at the
    same course share one track; lines from different courses run side by side.

  Used by map-layout.js (draw) and map-lines.js (focusOn).
*/

const EXIT_X = 5;            // a line leaves this far in from a course's left edge...
const ENTER_X = 17;          // ...and arrives here, so the two are never drawn on top of each other
const TRACK = 6;             // the most space between two lines that run side by side
const CORNER = 6;            // how round a line's corners are

// ---------------------------------------------------------------------------
// Placing the courses
// ---------------------------------------------------------------------------

// How many columns of courses fit. 0 while the map is hidden (another view is open).
function mapColumns() {
  const grid = el.stage.querySelector(".grid");
  if (!grid || !grid.clientWidth) return 0;
  const style = getComputedStyle(grid);
  const gap = parseFloat(style.columnGap) || 0;
  const least = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--col-min"));
  return Math.max(1, Math.floor((grid.clientWidth + gap) / (least + gap)));
}

/*
  Give every course in the steps a place: { row, column } inside its step.
  Courses that lead to the most others choose first. Each one takes the free
  place nearest to the column of the course it needs. Courses joined to
  nothing come last and, below a step's first line, start from the right, so
  the lines from the courses above have a clear way down (phones, with two
  columns and no lines, just fill up). A course that can be taken together
  with the one it needs (PHYS 7L with PHYS 7C) shares its step, on a lower line.
*/
function placeSteps(columns) {
  const steps = [];
  for (const code of Object.keys(stepOf)) (steps[stepOf[code] - 1] = steps[stepOf[code] - 1] || []).push(code);
  const followers = {};
  for (const code of Object.keys(stepOf)) {
    for (const before of ancestorsOf(code)) followers[before] = (followers[before] || 0) + 1;
  }
  const places = {};
  for (const codes of steps) {
    const rows = Math.ceil(codes.length / columns);
    const full = new Set();
    const order = codes.slice().sort((a, b) =>
      (followers[b] || 0) - (followers[a] || 0) || roleRank(a) - roleRank(b) || bySortKey(a, b));
    const together = {};           // what each course needs from its own step
    for (const code of codes) together[code] = neededTogether(code).filter(from => codes.includes(from));
    const goesFirst = new Set(Object.values(together).flat());
    for (const code of order) {
      const wanted = wantedColumn(code, places);
      const alone = wanted === null && !followers[code];
      const top = Math.max(0, ...together[code].map(from => places[from] ? places[from].row + 1 : 0));
      let best = null;
      // (With no free place below what the course needs, the step gets one more line.)
      for (let row = top; row < Math.max(rows, top + 1) || !best; row++) {
        for (let column = 0; column < columns; column++) {
          if (full.has(row + "," + column)) continue;
          // With no course to sit under, fill the step from its top left.
          const across = alone && row && columns >= 3 ? columns - 1 - column : column;
          let cost = wanted === null ? row * columns + across : Math.abs(column - wanted) + row * 1.5;
          if (goesFirst.has(code) && row === rows - 1) cost += columns * rows;     // leave a line below it
          if (!best || cost < best.cost) best = { row: row, column: column, cost: cost };
        }
      }
      full.add(best.row + "," + best.column);
      places[code] = { row: best.row, column: best.column };
    }
  }
  return places;
}

// Courses this one needs that may be in its own step. A lecture and lab that
// each need the other have no order, so they aren't listed.
function neededTogether(code) {
  const required = c => prereqsOnMap(c).filter(p => p.type === "required").map(p => p.from);
  return required(code).filter(from => stepOf[from] === stepOf[code] && !required(from).includes(code));
}

// The column of the course this one needs: the latest one, since that is the nearest above.
function wantedColumn(code, places) {
  const before = prereqsOnMap(code).filter(p => places[p.from]);
  if (!before.length) return null;
  before.sort((a, b) => (a.type === "required" ? 0 : 1) - (b.type === "required" ? 0 : 1) || stepOf[b.from] - stepOf[a.from]);
  return places[before[0].from].column;
}

// Put the boxes where placeSteps says, in reading order (Tab and the arrow keys follow it).
function arrangeMap() {
  const columns = mapColumns();
  if (!columns) return;
  el.stage.style.setProperty("--columns", columns);
  const places = placeSteps(columns);
  const hadFocus = el.stage.contains(document.activeElement) ? document.activeElement : null;
  for (const grid of el.stage.querySelectorAll(".step-row .grid")) {
    const boxes = Array.from(grid.children);
    const at = box => places[box.dataset.code];
    boxes.sort((a, b) => at(a).row - at(b).row || at(a).column - at(b).column);
    for (const box of boxes) {
      box.style.gridRow = at(box).row + 1;
      box.style.gridColumn = at(box).column + 1;
      grid.appendChild(box);
    }
  }
  if (hadFocus && document.activeElement !== hadFocus) hadFocus.focus({ preventScroll: true });
}

// ---------------------------------------------------------------------------
// Which lines show while nothing is chosen
// ---------------------------------------------------------------------------

/*
  Every course's prerequisites, without the ones a longer chain already
  shows: MATH 3A, 3B, 4A needs no extra line from MATH 3A to MATH 4A.
  (Chemical Engineering at UCSB goes from 99 lines to 55.)
*/
function linesWithoutShortcuts(codes) {
  const required = code => prereqsOnMap(code).filter(p => p.type === "required").map(p => p.from);
  const allBefore = {};
  function before(code) {
    if (!allBefore[code]) {
      const result = allBefore[code] = new Set();
      for (const from of required(code)) {
        result.add(from);
        before(from).forEach(c => result.add(c));
      }
    }
    return allBefore[code];
  }
  // A lecture and lab that need each other get one line, not one each way.
  const isSecondWay = (from, to) => required(from).includes(to) && required(to).includes(from) && bySortKey(from, to) > 0;
  const lines = [];
  for (const code of codes) {
    for (const p of prereqsOnMap(code)) {
      const shortcut = required(code).some(other => other !== p.from && before(other).has(p.from) && !before(p.from).has(other));
      if (!shortcut && !isSecondWay(p.from, code)) lines.push({ from: p.from, to: code, type: p.type });
    }
  }
  return lines;
}

/*
  The gray lines: what each course in the steps always needs. A course that
  needs "one of" a few courses, and nothing else, gets dashed lines from
  them, so it doesn't look as if it needs nothing. (Longer lists of choices
  show when you point at the course.) A phone's two columns leave no room for
  them all, so there the lines wait until a course is tapped.
*/
function drawQuietLines() {
  const svg = el.stage.querySelector(".arrows");
  if (!svg) return;
  svg.querySelectorAll(".quiet").forEach(p => p.remove());
  if (mapColumns() < 3) return;
  const all = linesWithoutShortcuts(Object.keys(stepOf)).filter(line => stepOf[line.from] !== undefined);
  const into = {};
  for (const line of all) (into[line.to] = into[line.to] || []).push(line);
  const lines = Object.values(into).flatMap(function (list) {
    const required = list.filter(line => line.type === "required");
    return required.length ? required : list.length <= 3 ? list : [];
  });
  sizeDrawing(svg);
  const paths = routeLines(lines, () => 1).map((d, i) =>
    d ? '<path class="quiet' + (lines[i].type === "required" ? "" : " alternative") + '" d="' + d + '"/>' : "");
  svg.insertAdjacentHTML("afterbegin", paths.join(""));
}

// The drawing covers the whole map, so a line can join any two courses.
function sizeDrawing(svg) {
  svg.setAttribute("width", el.stage.offsetWidth);
  svg.setAttribute("height", el.stage.offsetHeight);
}

// ---------------------------------------------------------------------------
// Where the lines run
// ---------------------------------------------------------------------------

// The lines of courses down the page, as laid out: each one's top and bottom,
// where the gap above it starts, and which columns have a course.
function mapLayoutNow() {
  const boxes = {};
  const byTop = new Map();
  for (const box of el.stage.querySelectorAll(".box[data-code]")) {
    const place = { x: box.offsetLeft, y: box.offsetTop, w: box.offsetWidth, h: box.offsetHeight };
    boxes[box.dataset.code] = place;
    if (!byTop.has(place.y)) {
      const label = box.closest(".row").querySelector(".row-label");
      byTop.set(place.y, { top: place.y, bottom: 0, labelBottom: label.offsetTop + label.offsetHeight, lefts: new Set() });
    }
    const line = byTop.get(place.y);
    line.bottom = Math.max(line.bottom, place.y + place.h);
    line.lefts.add(place.x);
  }
  const rows = Array.from(byTop.values()).sort((a, b) => a.top - b.top);
  rows.forEach(function (row, i) {
    const above = i ? rows[i - 1].bottom : row.top - 30;
    // An elective list's heading is above its courses: lines run below it.
    row.gapTop = row.labelBottom < row.top ? Math.max(above, row.labelBottom) : above;
    row.index = i;
  });
  for (const place of Object.values(boxes)) place.row = byTop.get(place.y).index;
  const gutter = parseFloat(getComputedStyle(el.stage.querySelector(".grid")).columnGap) || 0;
  return { boxes: boxes, rows: rows, gutter: gutter, lefts: Array.from(new Set(Object.values(boxes).map(b => b.x))).sort((a, b) => a - b) };
}

/*
  Lines that run side by side in one gap. Each starting course has its own
  track, unless two of them use different ends of the gap and can share.
*/
function makeTracks() {
  const gaps = {};
  return {
    use: function (gap, from, a, b) {
      const spans = gaps[gap] = gaps[gap] || {};
      const span = spans[from] = spans[from] || { start: Infinity, end: -Infinity };
      span.start = Math.min(span.start, a, b);
      span.end = Math.max(span.end, a, b);
    },
    assign: function () {
      for (const spans of Object.values(gaps)) {
        const done = [];
        for (const span of Object.values(spans).sort((a, b) => a.start - b.start)) {
          span.track = 0;
          while (done.some(d => d.track === span.track && d.start <= span.end + TRACK && span.start <= d.end + TRACK)) span.track++;
          done.push(span);
        }
        const count = Math.max(...done.map(d => d.track)) + 1;
        done.forEach(d => { d.count = count; });
      }
    },
    get: function (gap, from) { return gaps[gap][from]; },
  };
}

/*
  The path of each line (an SVG "d"), in the order given; null for a line
  with an end that isn't on the map. scaleOf(code) is how much a course has
  grown or shrunk (focusOn).
*/
function routeLines(lines, scaleOf) {
  const map = mapLayoutNow();
  const across = makeTracks();       // in the gap above a line of courses: "3" is above rows[3]
  const down = makeTracks();         // in the gap left of a column, or down through its empty places
  const isEmpty = (left, first, last) => map.rows.slice(first, last + 1).every(row => !row.lefts.has(left));

  const routes = lines.map(function (line) {
    const a = map.boxes[line.from];
    const b = map.boxes[line.to];
    if (!a || !b) return null;
    const route = { from: line.from, a: a, b: b, below: a.row + 1, above: b.row, exit: a.x + EXIT_X, enter: b.x + ENTER_X };
    if (b.row > a.row && a.x === b.x && isEmpty(a.x, a.row + 1, b.row - 1)) {
      route.straight = true;
      return route;
    }
    if (route.below === route.above) {
      across.use(route.above, line.from, route.exit, route.enter);
      return route;
    }
    if (b.row > a.row && isEmpty(a.x, a.row + 1, b.row - 1)) {
      route.turn = route.exit;                          // straight down its own column first
    } else if (b.row > a.row && isEmpty(b.x, a.row + 1, b.row - 1)) {
      route.lane = "through " + b.x;                    // down the column it is going to
    } else {
      // Down a gap between columns: the one on the side the line comes from.
      const next = map.lefts[map.lefts.indexOf(b.x) + 1];
      route.lane = "beside " + (a.x > b.x && next !== undefined ? next : b.x);
    }
    if (route.lane) down.use(route.lane, line.from, route.below, route.above);
    return route;
  });
  down.assign();

  // Now that the ways down are known, so is how far each line goes across.
  for (const route of routes) {
    if (!route || !route.lane) continue;
    const span = down.get(route.lane, route.from);
    const left = parseFloat(route.lane.split(" ")[1]);
    route.turn = route.lane.startsWith("through")
      ? left + ENTER_X + span.track * TRACK
      : left - map.gutter / 2 + (span.track - (span.count - 1) / 2) * Math.min(TRACK, (map.gutter - 6) / span.count);
  }
  for (const route of routes) {
    if (!route || route.turn === undefined) continue;
    if (route.turn !== route.exit) across.use(route.below, route.from, route.exit, route.turn);
    across.use(route.above, route.from, route.turn, route.enter);
  }
  across.assign();

  const trackY = function (gap, from) {
    const span = across.get(gap, from);
    const last = map.rows[map.rows.length - 1];
    const top = gap < map.rows.length ? map.rows[gap].gapTop : last.bottom;
    const bottom = gap < map.rows.length ? map.rows[gap].top : last.bottom + 30;
    const space = Math.min(TRACK, (bottom - top - 14) / span.count);
    return (top + bottom) / 2 + (span.track - (span.count - 1) / 2) * space;
  };

  return routes.map(function (route, i) {
    if (!route) return null;
    const startY = route.a.y + route.a.h * (1 + scaleOf(lines[i].from)) / 2 + 3;
    const endY = route.b.y + route.b.h * (1 - scaleOf(lines[i].to)) / 2 - 3;
    if (route.straight) return "M" + route.exit + "," + startY + "V" + endY;
    const points = [[route.exit, startY]];
    if (route.turn === undefined) {
      const y = trackY(route.above, route.from);
      points.push([route.exit, y], [route.enter, y]);
    } else {
      if (route.turn !== route.exit) {
        const y = trackY(route.below, route.from);
        points.push([route.exit, y], [route.turn, y]);
      }
      const y = trackY(route.above, route.from);
      points.push([route.turn, y], [route.enter, y]);
    }
    points.push([route.enter, endY]);
    return roundedPath(points);
  });
}

// A path through the points, with each corner rounded.
function roundedPath(points) {
  const toward = function (p, q, distance) {
    const length = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1;
    const part = Math.min(distance, length / 2) / length;
    return (p[0] + (q[0] - p[0]) * part).toFixed(1) + "," + (p[1] + (q[1] - p[1]) * part).toFixed(1);
  };
  let d = "M" + points[0];
  for (let i = 1; i < points.length - 1; i++) {
    d += "L" + toward(points[i], points[i - 1], CORNER) + "Q" + points[i] + " " + toward(points[i], points[i + 1], CORNER);
  }
  return d + "L" + points[points.length - 1];
}
