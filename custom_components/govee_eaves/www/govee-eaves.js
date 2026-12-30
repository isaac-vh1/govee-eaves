// The Eave lights page and dashboard card. Plain JavaScript: no build step, no downloads.

const PIECES = {
  straight: { label: "Straight run", bulbs: true },
  peak: { label: "Peak (upside-down V)", short: "Peak", bulbs: true, angle: true },
  slope_up: { label: "Slope up", bulbs: true, angle: true },
  slope_down: { label: "Slope down", bulbs: true, angle: true },
  up: { label: "Straight up", bulbs: true },
  down: { label: "Straight down", bulbs: true },
  corner: { label: "House corner" },
  gap: { label: "Gap without lights", length: true },
  string: { label: "New string", start: true },
};
const PIECE_COLORS = ["ff3b30", "34c759", "0a84ff", "ffcc00", "bf5af2", "ff9500", "5ac8fa", "ff2d92"];
const SWATCHES = [
  ["Warm white", "ffaa50"], ["White", "ffffff"], ["Red", "ff0000"], ["Orange", "ff6600"],
  ["Yellow", "ffcc00"], ["Green", "00ff00"], ["Blue", "0000ff"], ["Purple", "a000ff"], ["Pink", "ff2080"],
];
const TEMPLATES = {
  "One straight run": [["straight", 1]],
  "Single peak": [["peak", 1]],
  "Straight, peak, straight": [["straight", 1], ["peak", 1], ["straight", 1]],
  "Peak, straight, peak": [["peak", 1], ["straight", 1], ["peak", 1]],
};
// In 3D: pieces with their share of the bulbs, or what else they need.
const TEMPLATES_3D = {
  "Front and one side": [["straight", 3], ["corner"], ["straight", 2]],
  "All around the house": [["straight", 3], ["corner"], ["straight", 2], ["corner"], ["straight", 3], ["corner"], ["straight", 2]],
  "Gables on the sides": [["straight", 3], ["corner"], ["peak", 2], ["corner"], ["straight", 3], ["corner"], ["peak", 2]],
  "Garage in front": [["straight", 3], ["string", 0, { name: "Garage", right: 4, up: -5, back: -8 }], ["peak", 2]],
};
const SIDES = [["front", "Front"], ["right", "Right side"], ["back", "Back"], ["left", "Left side"]];
const BENDS = [[90, "Outside corner"], [-90, "Inside corner"], [45, "Half outside corner"], [-45, "Half inside corner"]];
// What an own effect can do. The names of the settings that matter for it are in `uses`.
const KINDS = {
  still: { label: "Stay still", uses: ["width", "gap", "soft", "sparkle"] },
  scroll: { label: "Move", uses: ["width", "gap", "soft", "speed", "direction", "sparkle"] },
  wipe: { label: "Fill up", uses: ["speed", "direction", "sparkle"] },
  twinkle: { label: "Twinkle", uses: ["speed"] },
  fade: { label: "Fade between colors", uses: ["speed", "sparkle"] },
  breathe: { label: "Breathe", uses: ["width", "gap", "soft", "speed", "sparkle"] },
};
const EVENT_TIMES = [["day", "On days with an event"], ["before", "Before an event"], ["during", "During an event"], ["after", "After an event"], ["span", "From before to after an event"]];
const GAME_TIMES = [["day", "On days with a game"], ["before", "Before a game"], ["during", "During a game"], ["win", "After a win"], ["span", "From before to after a game"]];
const DIRECTIONS = [["forward", "From bulb 1"], ["back", "To bulb 1"], ["out", "From the middle"], ["in", "To the middle"], ["bounce", "Back and forth"]];
const STARTS = {
  Stripes: { kind: "scroll", colors: ["ff0000", "ffffff"], width: 3 },
  Comet: { kind: "scroll", colors: ["0060ff"], width: 10, gap: 14, soft: true, speed: 9 },
  Rainbow: { kind: "scroll", colors: ["ff0000", "ff9000", "ffff00", "00ff00", "0040ff", "a000ff"], width: 8, soft: true },
  Snowfall: { kind: "twinkle", colors: ["001030", "ffffff"], speed: 4 },
  Embers: { kind: "twinkle", colors: ["601000", "ff5000", "ffa000"], speed: 6 },
  "Slow fade": { kind: "fade", colors: ["ff0000", "00ff00", "0000ff"], speed: 3 },
};
// The built-in animations as patterns for a step of a timed one.
const BUILT_IN = {
  "Candy cane scroll": { kind: "scroll", colors: [[255, 0, 0], [255, 255, 255]], width: 3, speed: 6 },
  Chase: { kind: "scroll", colors: [[255, 0, 0], [0, 255, 0]], width: 1, gap: 2, speed: 6 },
  "Color wipe": { kind: "wipe", colors: [[255, 0, 0], [0, 255, 0], [255, 255, 255]], speed: 4 },
  Twinkle: { kind: "twinkle", colors: [[60, 35, 10], [255, 200, 120]], speed: 5 },
};
const OFF = "3a4060";
const UNKNOWN = "8a91b0";
const SVG = "http://www.w3.org/2000/svg";

/** Make an element. Text always goes in as text, so names can't inject markup. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && !key.startsWith("aria")) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

const HOME_ELSEWHERE = ["own", "animations"]; // lists that have their own tab on the lights page
const SMALL_PICTURE = 72; // pixels high, once scrolled down

/** Mark every side of a box where there is more to scroll to, which then fades (see STYLES). */
function fadeEnds(box) {
  const update = () => {
    const mark = (name, more) => box.classList.toggle(name, more);
    mark("more-before", box.scrollLeft > 2);
    mark("more-after", box.scrollLeft + box.clientWidth < box.scrollWidth - 2);
    mark("more-above", box.scrollTop > 2);
    mark("more-below", box.scrollTop + box.clientHeight < box.scrollHeight - 2);
  };
  box.classList.add("fades");
  box.addEventListener("scroll", update, { passive: true });
  const sizes = new ResizeObserver(update);
  const watch = () => {
    sizes.disconnect();
    for (const node of [box, ...box.children]) sizes.observe(node);
    update();
  };
  new MutationObserver(watch).observe(box, { childList: true });
  watch();
  return box;
}

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

const rgb = (hex) => [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));

/** Hue 0-360 and saturation 0-100 at full brightness -> [r, g, b]. */
function fromHs(hue, sat) {
  return [5, 3, 1].map((n) => {
    const k = (n + hue / 60) % 6;
    return Math.round(255 * (1 - (sat / 100) * Math.max(0, Math.min(k, 4 - k, 1))));
  });
}

/** A round color picker: hue around the circle, white in the middle. */
class ColorWheel {
  constructor(onpick) {
    this.onpick = onpick;
    this.dot = el("span", { class: "dot-mark" });
    this.root = el("div", {
      class: "wheel", tabindex: 0, role: "application",
      "aria-label": "Color wheel. Left and right change the color, up and down make it stronger or whiter.",
      onpointerdown: (ev) => {
        this.root.setPointerCapture(ev.pointerId);
        this.dragging = true;
        this.point(ev);
      },
      onpointermove: (ev) => { if (this.dragging) this.point(ev); },
      onpointerup: () => this.release(),
      onpointercancel: () => this.release(),
      onkeydown: (ev) => {
        const step = { ArrowRight: [6, 0], ArrowLeft: [-6, 0], ArrowUp: [0, 5], ArrowDown: [0, -5] }[ev.key];
        if (!step) return;
        ev.preventDefault();
        this.set((this.hue + step[0] + 360) % 360, Math.min(100, Math.max(0, this.sat + step[1])));
        this.changed();
      },
    }, this.dot);
    this.set(30, 100);
  }

  set(hue, sat) {
    this.hue = hue;
    this.sat = sat;
    const angle = (hue * Math.PI) / 180;
    this.dot.style.left = `${50 + (sat / 2) * Math.cos(angle)}%`;
    this.dot.style.top = `${50 + (sat / 2) * Math.sin(angle)}%`;
    this.dot.style.background = `rgb(${fromHs(hue, sat)})`;
    this.onset?.();
  }

  point(ev) {
    const box = this.root.getBoundingClientRect();
    const x = ev.clientX - box.left - box.width / 2;
    const y = ev.clientY - box.top - box.height / 2;
    const hue = ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
    this.set(hue, Math.min(100, (Math.hypot(x, y) / (box.width / 2)) * 100));
    this.changed();
  }

  release() { this.dragging = false; }

  /** Send the newest color a few times a second while dragging, and always the last one. */
  async changed() {
    this.waiting = true;
    if (this.sending) return;
    this.sending = true;
    while (this.waiting) {
      this.waiting = false;
      await Promise.all([this.onpick(fromHs(this.hue, this.sat)), new Promise((r) => setTimeout(r, 250))]);
    }
    this.sending = false;
  }

  /** Follow the lights, except while a color is being picked. */
  follow(hs) {
    if (hs && !this.dragging && !this.sending) this.set(hs[0], hs[1]);
  }
}

/** Walk along the pieces and place every bulb. One unit is the gap between two bulbs.
 *  `runs` are the lines per piece; `starts` and `ends` say where each begins and ends, before
 *  mirroring for from_right, as a piece's `at` does. */
function layout(house) {
  let x = 0;
  let y = 0;
  let dir = 1;
  const start = (back = 0) => Object.assign([[x, y]], { back });
  let parts = [start()]; // roof lines; a gap or a piece somewhere else starts a new one
  const [corners, bulbs, owner, runs, starts, ends] = [[], [], [], [], [], []];
  const spot = (back) => ({ right: x, up: -y, back, heading: dir < 0 ? 180 : 0, to_left: dir < 0 });
  house.pieces.forEach((piece, index) => {
    const line = () => parts[parts.length - 1];
    if (piece.at) {
      [x, y, dir] = [piece.at.right, -piece.at.up, piece.at.to_left ? -1 : 1];
      parts.push(start(piece.at.back));
    }
    starts.push(spot(line().back));
    const run = [[x, y]];
    runs.push(run);
    const lineTo = () => { line().push([x, y]); run.push([x, y]); };
    const bulb = (at) => {
      if (piece.dark) return;
      bulbs.push(at);
      owner.push(index);
    };
    const walk = (count, dx, dy) => {
      for (let i = 0; i < count; i++) bulb([x + dir * dx * (i + 0.5), y + dy * (i + 0.5)]);
      x += dir * dx * count;
      y += dy * count;
      lineTo();
    };
    const a = ((piece.angle ?? 35) * Math.PI) / 180;
    const n = (piece.dark ? piece.length : piece.bulbs) || 0;
    if (piece.type === "straight") walk(n, 1, 0);
    else if (piece.type === "slope_up") walk(n, Math.cos(a), -Math.sin(a));
    else if (piece.type === "slope_down") walk(n, Math.cos(a), Math.sin(a));
    else if (piece.type === "up") walk(n, 0, -1);
    else if (piece.type === "down") walk(n, 0, 1);
    else if (piece.type === "peak") {
      const [dx, dy, half] = [dir * Math.cos(a), Math.sin(a), n / 2];
      const [left, low] = [x, y];
      for (let i = 0; i < n; i++) {
        const d = i + 0.5;
        bulb([left + dx * d, low - dy * (d <= half ? d : n - d)]);
      }
      [x, y] = [left + dx * half, low - dy * half];
      lineTo();
      [x, y] = [left + dx * n, low];
      lineTo();
    } else if (piece.type === "corner") {
      corners.push([x + dir * 0.5, y]);
      x += dir;
      lineTo();
    } else if (piece.type === "gap") {
      x += dir * (piece.length || 4);
      parts.push(start(line().back));
    } else if (piece.type === "string" && piece.right !== undefined) {
      [x, y, dir] = [piece.right ?? 0, -(piece.up ?? 0), piece.to_left ? -1 : 1];
      parts.push(start(piece.back ?? 0));
    }
    ends.push(spot(line().back));
  });
  parts = parts.filter((part) => part.length > 1);
  if (!parts.length) parts = [start()];
  // What is in front is drawn last, and of what is in one plane the lowest.
  const height = (part) => Math.max(...part.map((p) => p[1]));
  parts.sort((one, other) => other.back - one.back || height(one) - height(other));
  if (house.from_right) {
    for (const p of new Set([...parts.flat(), ...corners, ...bulbs, ...runs.flat()])) p[0] = -p[0];
  }
  return { parts, corners, bulbs, owner, runs, starts, ends };
}

/** The same in space: x to the right, y up, z towards the street. A wall is what is below one
 *  stretch of lights, with the direction its outside faces. */
function layout3d(house) {
  let at = [0, 0, 0];
  let heading = 0; // 0 goes right along the front, 90 goes back along the right side
  let hand = 1; // -1 when the string goes the other way around the house
  const [walls, owner, runs, starts, ends] = [[], [], [], [], []];
  const spot = () => ({ right: at[0], up: at[1], back: -at[2], heading: ((heading % 360) + 360) % 360, to_left: hand < 0 });
  house.pieces.forEach((piece, index) => {
    if (piece.at) {
      at = [piece.at.right, piece.at.up, -piece.at.back];
      heading = piece.at.heading ?? 0;
      hand = piece.at.to_left ? -1 : 1;
    }
    starts.push(spot());
    const run = [at];
    runs.push(run);
    const n = (piece.dark ? piece.length : piece.bulbs) || 0;
    const a = ((piece.angle ?? 35) * Math.PI) / 180;
    const h = (heading * Math.PI) / 180;
    const walk = (count, flat, rise) => {
      if (!count) return;
      const step = [Math.cos(h) * flat, rise, -Math.sin(h) * flat];
      const place = (d) => at.map((v, i) => v + step[i] * d);
      const bulbs = [];
      // With an odd number, a bulb is right at the top of a peak and counts as going up.
      for (let d = walk.from ?? 0.5; d <= count && !piece.dark; d++) {
        bulbs.push({ at: place(d), number: owner.length });
        owner.push(index);
      }
      walls.push({ from: at, to: place(count), out: [hand * Math.sin(h), hand * Math.cos(h)], bulbs });
      at = place(count);
      run.push(at);
    };
    if (piece.type === "straight") walk(n, 1, 0);
    else if (piece.type === "slope_up") walk(n, Math.cos(a), Math.sin(a));
    else if (piece.type === "slope_down") walk(n, Math.cos(a), -Math.sin(a));
    else if (piece.type === "up") walk(n, 0, 1);
    else if (piece.type === "down") walk(n, 0, -1);
    else if (piece.type === "peak") {
      walk(n / 2, Math.cos(a), Math.sin(a));
      walk.from = n % 2 ? 1 : 0.5;
      walk(n / 2, Math.cos(a), -Math.sin(a));
    } else if (piece.type === "corner") heading += hand * (piece.bend ?? 90);
    else if (piece.type === "gap") {
      at = [at[0] + Math.cos(h) * (piece.length || 4), at[1], at[2] - Math.sin(h) * (piece.length || 4)];
    } else if (piece.type === "string" && piece.right !== undefined) {
      at = [piece.right ?? 0, piece.up ?? 0, -(piece.back ?? 0)];
      hand = piece.to_left ? -1 : 1;
      heading = Math.max(0, SIDES.findIndex(([id]) => id === piece.side)) * 90 + (piece.to_left ? 180 : 0);
    }
    ends.push(spot());
  });
  if (house.from_right) {
    const flip = (p) => [-p[0], ...p.slice(1)];
    for (const wall of walls) {
      Object.assign(wall, { from: flip(wall.from), to: flip(wall.to), out: flip(wall.out) });
      for (const bulb of wall.bulbs) bulb.at = flip(bulb.at);
    }
    runs.forEach((run, i) => { runs[i] = run.map(flip); });
  }
  return { walls, owner, runs, starts, ends };
}

/** Pieces from before 0.5.7, where a string's mark said where it starts. Now its first piece does. */
function placed(pieces) {
  const next = structuredClone(pieces);
  next.forEach((piece, i) => {
    if (piece.type !== "string" || piece.right === undefined) return;
    const { right, up = 0, back = 0, side = "front", to_left = false } = piece;
    const heading = (Math.max(0, SIDES.findIndex(([id]) => id === side)) * 90 + (to_left ? 180 : 0)) % 360;
    for (const key of ["right", "up", "back", "side", "to_left"]) delete piece[key];
    const first = next.slice(i + 1).find((other) => other.type !== "string");
    if (first && !first.at) first.at = { right, up, back, heading, to_left };
  });
  return next;
}

/** Leave out places that say what follows from the piece before anyway. */
function joinEnds(house) {
  const flat = layout(house);
  const space = layout3d(house);
  const where = house.view === "3d" ? space : flat;
  const zero = { right: 0, up: 0, back: 0, heading: 0, to_left: false };
  house.pieces.forEach((piece, i) => {
    if (!piece.at) return;
    const [end, turn] = i ? [where.ends[i - 1], space.ends[i - 1]] : [zero, zero];
    const same = ["right", "up", "back"].every((key) => Math.abs(piece.at[key] - end[key]) < 0.05);
    if (same && (piece.at.heading ?? 0) === turn.heading && Boolean(piece.at.to_left) === turn.to_left) delete piece.at;
  });
  return house;
}

/** Put a new piece in a straight run, using some of its bulbs. */
function splitRun(pieces, index, share, piece) {
  const run = pieces[index];
  const key = run.dark ? "length" : "bulbs";
  const total = run[key];
  const size = PIECES[piece.type].bulbs ? Math.max(1, Math.min(12, Math.floor(total / 3))) : 0;
  const before = Math.max(0, Math.min(total - size, Math.round(share * total - size / 2)));
  const after = total - size - before;
  const middle = size ? { ...piece, bulbs: 0, [key]: size, ...(run.dark ? { dark: true } : {}) } : piece;
  const rest = { ...run, id: before ? newId() : run.id, name: before ? "" : run.name, [key]: after };
  delete rest.at;
  if (!before && run.at) middle.at = run.at;
  return [...pieces.slice(0, index), ...(before ? [{ ...run, [key]: before }] : []), middle, ...(after ? [rest] : []), ...pieces.slice(index + 1)];
}

/** A dark color still shows the bulb itself, as an unlit one does. */
function dimmed(hex) {
  const color = rgb(hex);
  const missing = 1 - Math.max(...color) / 255;
  return missing ? toHex(rgb(OFF).map((c, i) => Math.min(255, Math.round(color[i] + c * missing)))) : hex;
}

/** Walls in the order to draw them, seen from direction [x, z]: each after what is behind it. */
function backToFront(walls, view) {
  const depth = (p) => p[0] * view[0] + p[2] * view[1];
  const middle = (w) => (depth(w.from) + depth(w.to)) / 2;
  // How far a point is in front of the endless plane a wall stands in, seen from the viewer.
  const ahead = (wall, p) => {
    const n = [wall.to[2] - wall.from[2], wall.from[0] - wall.to[0]];
    const size = Math.hypot(...n);
    if (size < 1e-6) return null; // straight up or down: no plane
    const sign = Math.sign(n[0] * view[0] + n[1] * view[1]);
    return (sign * ((p[0] - wall.from[0]) * n[0] + (p[2] - wall.from[2]) * n[1])) / size;
  };
  const all = (wall, other, test) => [other.from, other.to].every((p) => {
    const d = ahead(wall, p);
    return d !== null && test(d);
  });
  const isBehind = (a, b) => all(b, a, (d) => d < 0.01) || all(a, b, (d) => d > -0.01);
  const height = (w) => (w.from[1] + w.to[1]) / 2;
  const sorted = [...walls].sort((a, b) => middle(a) - middle(b));
  const [done, order] = [new Set(), []];
  const add = (wall) => {
    if (done.has(wall)) return;
    done.add(wall);
    for (const other of sorted) {
      if (done.has(other) || !isBehind(other, wall)) continue;
      if (!isBehind(wall, other) || height(other) > height(wall) + 0.01) add(other);
    }
    order.push(wall);
  };
  sorted.forEach(add);
  return order;
}

// How far every 3D picture is turned, in degrees: 0 is the front, 90 the right side.
let turned = 25;

/** Draws the house and colors its bulbs. */
class HouseView {
  constructor(label) {
    this.root = svg("svg", { class: "house", role: "img", "aria-label": label });
    this.dots = [];
    this.side = el("span", { "aria-live": "polite" });
    const button = (text, name, step) => el("button", {
      type: "button", "aria-label": name, title: name,
      onclick: () => this.turnTo((Math.round(turned / 45) + step) * 45),
    }, text);
    this.controls = el("div", { class: "turn", hidden: true },
      button("‹", "Walk around to the left", -1), this.side, button("›", "Walk around to the right", 1));
    this.box = el("div", { class: "sky" }, this.root, this.controls);
    // Dragging sideways walks around the house, unless it is for picking bulbs.
    let from = null;
    this.root.addEventListener("pointerdown", (ev) => {
      this.dragged = false;
      if (this.grab?.(ev)) return;
      if (this.shape && !ev.button && !this.root.classList.contains("picking")) from = [ev.clientX, turned];
    });
    this.root.addEventListener("pointermove", (ev) => {
      if (!from) return;
      const moved = ev.clientX - from[0];
      if (!this.dragged && Math.abs(moved) < 6) return;
      if (!this.dragged) this.root.setPointerCapture(ev.pointerId);
      this.dragged = true;
      this.turnTo(from[1] - (moved * 180) / this.root.clientWidth);
    });
    for (const name of ["pointerup", "pointercancel"]) this.root.addEventListener(name, () => { from = null; });
  }

  turnTo(degrees) {
    turned = ((degrees % 360) + 360) % 360;
    if (this.drawing) return;
    this.drawing = requestAnimationFrame(() => {
      this.drawing = null;
      if (this.shape) this.draw3d();
    });
  }

  setHouse(house) {
    this.strings = []; // which string each bulb is on
    let string = 0;
    for (const piece of house.pieces) {
      if (piece.type === "string") string++;
      for (let i = 0; i < piece.bulbs; i++) this.strings.push(string);
    }
    this.shape = house.view === "3d" ? layout3d(house) : null;
    this.controls.hidden = !this.shape;
    this.root.classList.toggle("space", Boolean(this.shape));
    if (this.shape) this.draw3d();
    else this.drawFlat(house);
  }

  /** Seen from a little above. Walls further away are drawn first, so nearer ones cover them;
   *  they let a little through, so lights on the other side can still be found. */
  draw3d() {
    const { walls, owner } = this.shape;
    this.owner = owner;
    const angle = (turned * Math.PI) / 180;
    const [sin, cos] = [Math.sin(angle), Math.cos(angle)];
    const [tiltSin, tiltCos] = [Math.sin(0.3), Math.cos(0.3)];
    // While dragging a piece the picture keeps its size.
    if (!this.hold || !this.ends) this.ends = walls.length ? walls.flatMap((w) => [w.from, w.to]) : [[0, 0, 0]];
    const { ends } = this;
    const range = (i) => [Math.min(...ends.map((p) => p[i])), Math.max(...ends.map((p) => p[i]))];
    const [[x0, x1], [y0, y1], [z0, z1]] = [range(0), range(1), range(2)];
    const middle = [(x0 + x1) / 2, (z0 + z1) / 2];
    // The same size from every side, so the house doesn't jump while turning.
    const radius = Math.max(7, ...ends.map((p) => Math.hypot(p[0] - middle[0], p[2] - middle[1])));
    const ground = y0 - Math.max(5, radius * 0.28);
    const away = (x, z) => x * sin + z * cos; // larger is nearer
    const project = ([x, y, z]) => {
      const [dx, dz] = [x - middle[0], z - middle[1]];
      return [dx * cos - dz * sin, -(y - ground) * tiltCos + away(dx, dz) * tiltSin];
    };
    const pad = Math.max(2, radius * 0.08);
    const top = -(y1 - ground) * tiltCos - radius * tiltSin * 0.6 - pad - (this.grab ? 6 : 0);
    const bottom = radius * tiltSin + pad;
    this.root.setAttribute("viewBox", [-radius - pad, top, 2 * (radius + pad), bottom - top].map((v) => v.toFixed(2)).join(" "));

    const text = (points) => points.map((p) => project(p).map((v) => v.toFixed(2)).join(",")).join(" ");
    const down = ([x, , z]) => [x, ground, z];
    this.dots = Array(owner.length);
    this.points = Array(owner.length);
    this.root.replaceChildren(svg("ellipse", {
      cx: 0, cy: 0, rx: radius + pad * 0.6, ry: (radius + pad * 0.6) * tiltSin, class: "lawn",
    }));
    for (const wall of backToFront(walls, [sin, cos])) {
      const { from, to, bulbs } = wall;
      const facing = away(...wall.out);
      const group = svg("g");
      group.append(svg("polygon", {
        points: text([from, to, down(to), down(from)]), class: facing > 0 ? "face" : "face behind",
        style: `--light:${Math.round(12 + 14 * Math.max(0, facing))}%`,
      }));
      if (facing > 0.05) {
        // Windows, at a height every wall has.
        const span = Math.hypot(to[0] - from[0], to[2] - from[2]);
        const size = (y0 - ground) * 0.36;
        const count = Math.floor(span / (size * 3.4));
        for (let i = 0; i < count; i++) {
          const spot = (share, y) => [from[0] + (to[0] - from[0]) * share, y, from[2] + (to[2] - from[2]) * share];
          const [center, half] = [(i + 0.5) / count, size / 2 / span];
          const [low, high] = [ground + (y0 - ground) * 0.3, ground + (y0 - ground) * 0.68];
          group.append(svg("polygon", {
            points: text([spot(center - half, high), spot(center + half, high), spot(center + half, low), spot(center - half, low)]), class: "window",
          }));
        }
      }
      group.append(svg("polyline", { points: text([from, to]), class: "roof" }));
      const [glow, core] = [svg("g", { class: "glow" }), svg("g")];
      for (const { at, number } of bulbs) {
        const [cx, cy] = project(at);
        const pair = [svg("circle", { cx, cy: cy + 0.5, r: 0.85 }), svg("circle", { cx, cy: cy + 0.4, r: 0.38 })];
        glow.append(pair[0]);
        core.append(pair[1]);
        this.dots[number] = pair;
        this.points[number] = [cx, cy, facing > 0 ? 0 : 1.5]; // what faces you is picked first
      }
      group.append(glow, core);
      this.root.append(group);
    }
    this.project = project;
    this.lines = this.shape.runs.map((run) => run.map(project));
    this.setChosen(this.chosen);
    const step = Math.round(turned / 45) % 8;
    this.side.textContent = ["Front", "Front right", "Right side", "Back right", "Back", "Back left", "Left side", "Front left"][step];
    if (this.colors) this.setColors(...this.colors);
    this.setPicked(this.picked);
  }

  drawFlat(house) {
    const { parts, corners, bulbs, owner, runs } = layout(house);
    this.owner = owner;
    if (!this.hold || !this.ends) this.ends = [...parts.flat(), ...bulbs];
    const xs = this.ends.map((p) => p[0]);
    const ys = this.ends.map((p) => p[1]);
    const [minX, maxX] = [Math.min(...xs), Math.max(...xs)];
    const [minY, maxY] = [Math.min(...ys), Math.max(...ys)];
    const width = Math.max(12, maxX - minX);
    const wall = Math.max(5, width * 0.15);
    const ground = maxY + wall;
    const pad = Math.max(2, width * 0.04);
    this.root.replaceChildren();
    const above = pad * 1.5 + (this.grab ? 8 : 0); // room to put something on top
    const box = [minX - pad, minY - above, width + pad * 2, ground - minY + above + 0.8];
    this.root.setAttribute("viewBox", box.map((v) => v.toFixed(2)).join(" "));

    for (const part of parts) {
      const points = [...part, [part[part.length - 1][0], ground], [part[0][0], ground]];
      this.root.append(svg("polygon", { points: points.map((p) => p.join(",")).join(" "), class: "wall" }));
      // A few windows so it reads as a house.
      const left = Math.min(...part.map((p) => p[0]));
      const span = Math.max(...part.map((p) => p[0])) - left;
      const size = wall * 0.36;
      const count = Math.floor(span / (size * 3.4));
      for (let i = 0; i < count; i++) {
        const cx = left + (span * (i + 0.5)) / count;
        this.root.append(svg("rect", {
          x: cx - size / 2, y: maxY + wall * 0.36, width: size, height: size * 1.05, rx: size * 0.08, class: "window",
        }));
      }
      this.root.append(svg("polyline", { points: part.map((p) => p.join(",")).join(" "), class: "roof" }));
    }
    for (const [cx, cy] of corners) {
      this.root.append(svg("line", { x1: cx, x2: cx, y1: cy, y2: ground, class: "corner" }));
    }
    this.root.append(svg("line", { x1: box[0], x2: box[0] + box[2], y1: ground, y2: ground, class: "ground" }));
    const glow = svg("g", { class: "glow" });
    const core = svg("g");
    this.points = bulbs;
    this.dots = bulbs.map(([cx, cy]) => {
      const pair = [svg("circle", { cx, cy: cy + 0.5, r: 0.85 }), svg("circle", { cx, cy: cy + 0.4, r: 0.38 })];
      glow.append(pair[0]);
      core.append(pair[1]);
      return pair;
    });
    this.root.append(glow, core);
    this.project = ([x, y]) => [x, y];
    this.lines = runs;
    this.setChosen(this.chosen);
  }

  /** Mark one piece, by its place in the list. */
  setChosen(index) {
    this.chosen = index;
    this.root.querySelector(".chosen")?.remove();
    const line = this.lines[index];
    if (line?.length > 1) this.root.append(svg("polyline", { points: line.map((p) => p.join(",")).join(" "), class: "chosen" }));
    this.drawArrows(line);
  }

  /** The direction on the house that a drag of a piece can't follow from this side, as [x, z], and
   *  what a step that way is in the picture. */
  get deep() {
    const angle = (turned * Math.PI) / 180;
    const [sin, cos] = [Math.sin(angle), Math.cos(angle)];
    const front = Math.abs(cos) >= Math.abs(sin) - 1e-9;
    // Away from whoever looks at it.
    const [x, z] = front ? [0, cos > 0 ? -1 : 1] : [sin > 0 ? -1 : 1, 0];
    return { x, z, step: [x * cos - z * sin, (x * sin + z * cos) * Math.sin(0.3)] };
  }

  /** Two arrows on the picked piece, to push it back or pull it forward. */
  drawArrows(line) {
    this.root.querySelector(".arrows")?.remove();
    this.arrows = [];
    if (!this.grab || !this.shape || !(line?.length > 1)) return;
    const unit = this.root.viewBox.baseVal.width / 100;
    const at = line.length % 2 ? line[(line.length - 1) / 2] : [0, 1].map((i) => (line[line.length / 2 - 1][i] + line[line.length / 2][i]) / 2);
    const { step } = this.deep;
    const size = Math.hypot(...step);
    const [dx, dy] = step.map((v) => v / size);
    const group = svg("g", { class: "arrows" });
    for (const way of [1, -1]) {
      const [x, y] = [at[0] + dx * way * unit * 9, at[1] + dy * way * unit * 9];
      const turn = (Math.atan2(dy * way, dx * way) * 180) / Math.PI;
      group.append(svg("line", { x1: at[0], y1: at[1], x2: x, y2: y, "stroke-width": unit * 0.7 }),
        svg("circle", { cx: x, cy: y, r: unit * 2.6 }),
        svg("path", { d: "M-.6,-1.3L.8,0L-.6,1.3", transform: `translate(${x} ${y}) rotate(${turn}) scale(${unit})` }));
      this.arrows.push([x, y]);
    }
    this.root.append(group);
  }

  /** Whether the pointer is on one of the arrows. */
  onArrow(ev) {
    const [x, y] = this.pointer(ev);
    const reach = (this.root.viewBox.baseVal.width / 100) * 4;
    return (this.arrows ?? []).some((at) => Math.hypot(at[0] - x, at[1] - y) < reach);
  }

  /** What moving an arrow this far in the picture means on the house. */
  pushBy([dx, dy], fromRight) {
    const { x, z, step } = this.deep;
    const size = Math.hypot(...step);
    // Seen from right in front a step back is tiny in the picture, so don't go all too fast there.
    const far = (dx * step[0] + dy * step[1]) / (size * Math.max(size, 0.5));
    return { right: (fromRight ? -1 : 1) * x * far, up: 0, back: -z * far };
  }

  /** Where the pointer is, in the units of the picture. */
  pointer(ev) {
    const { x, y } = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(this.root.getScreenCTM().inverse());
    return [x, y];
  }

  /** The piece nearest to the pointer, and how far along it that is (0 to 1). */
  pieceAt(ev, reach = 4) {
    const [px, py] = this.pointer(ev);
    let best = null;
    this.lines.forEach((line, index) => {
      const sizes = line.slice(1).map((to, i) => Math.hypot(to[0] - line[i][0], to[1] - line[i][1]));
      const total = sizes.reduce((sum, size) => sum + size, 0);
      let passed = 0;
      sizes.forEach((size, i) => {
        if (!size) return;
        const [[ax, ay], [bx, by]] = [line[i], line[i + 1]];
        const share = Math.max(0, Math.min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / size ** 2));
        const away = Math.hypot(ax + (bx - ax) * share - px, ay + (by - ay) * share - py) - (index === this.chosen ? 1 : 0);
        if (away < (best?.away ?? reach)) best = { index, away, share: (passed + share * size) / total };
        passed += size;
      });
    });
    return best;
  }

  /** What moving this far in the picture means on the house. In 3D that is along the front or,
   *  seen more from a side, along that side. */
  moveBy([dx, dy], fromRight) {
    const side = fromRight ? -1 : 1;
    if (!this.shape) return { right: side * dx, up: -dy, back: 0 };
    const angle = (turned * Math.PI) / 180;
    const [sin, cos] = [Math.sin(angle), Math.cos(angle)];
    const [x, z] = Math.abs(cos) >= Math.abs(sin) - 1e-9 ? [dx / cos, 0] : [0, -dx / sin];
    return { right: side * x, up: ((x * sin + z * cos) * Math.sin(0.3) - dy) / Math.cos(0.3), back: -z };
  }

  /** Put a ring around these bulbs (numbered from 1). */
  setPicked(bulbs) {
    this.picked = bulbs;
    const picked = new Set(bulbs ?? []);
    this.dots.forEach(([, core], i) => core.classList.toggle("picked", picked.has(i + 1)));
  }

  /** The bulb nearest to a tap, or null when the tap is far from every bulb. */
  bulbAt(ev, string = null) {
    const at = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(this.root.getScreenCTM().inverse());
    let [best, distance] = [null, 6];
    this.points.forEach(([x, y, behind = 0], i) => {
      if (string !== null && this.strings[i] !== string) return;
      const d = Math.hypot(x - at.x, y + 0.4 - at.y) + behind;
      if (d < distance) [best, distance] = [i + 1, d];
    });
    return best;
  }

  /** Tapping gives onbulb(number, isFirst); with sweep() true, dragging gives every bulb passed. */
  onBulb(onbulb, sweep = () => true) {
    let last = null;
    this.root.addEventListener("pointerdown", (ev) => {
      const bulb = this.bulbAt(ev);
      if (bulb === null || ev.button || !sweep()) return;
      this.root.setPointerCapture(ev.pointerId);
      last = bulb;
      onbulb(bulb, true);
    });
    this.root.addEventListener("pointermove", (ev) => {
      // Stay on one string where two cross.
      const bulb = last === null ? null : this.bulbAt(ev, this.strings[last - 1]);
      if (bulb === null || bulb === last) return;
      const step = bulb > last ? 1 : -1;
      for (let b = last + step; b !== bulb + step; b += step) onbulb(b, false);
      last = bulb;
    });
    for (const name of ["pointerup", "pointercancel"]) this.root.addEventListener(name, () => { last = null; });
    this.root.addEventListener("click", (ev) => {
      const bulb = sweep() || this.dragged ? null : this.bulbAt(ev);
      if (bulb !== null) onbulb(bulb, true);
    });
  }

  /** colors: one hex color per bulb, or null where it isn't known. */
  setColors(colors, brightness = 255) {
    this.colors = [colors, brightness];
    const strength = 0.35 + (0.65 * brightness) / 255;
    this.dots.forEach(([glow, core], i) => {
      const color = colors[i] ?? null;
      const lit = color !== null && color !== "000000";
      core.setAttribute("fill", `#${lit ? dimmed(color) : color === null ? UNKNOWN : OFF}`);
      core.setAttribute("opacity", lit ? strength : 0.8);
      glow.setAttribute("fill", lit ? `#${color}` : "none");
      glow.setAttribute("opacity", strength * 0.45);
    });
  }
}

const toHex = (color) => color.map((c) => c.toString(16).padStart(2, "0")).join("");

/** A timed animation: what every bulb shows at any moment. The same as _timeline in own.py. */
class Timed {
  /** `steps` are the design's, with `frames` and `interval` added to the patterns. */
  constructor(design, steps) {
    this.end = design.end;
    this.steps = steps;
    this.starts = [0];
    for (const step of steps) this.starts.push(this.starts[this.starts.length - 1] + Math.round(step.seconds * 1000));
    this.total = this.starts[this.starts.length - 1];
    let before = [];
    steps.forEach((step, i) => {
      // The same pattern on the same bulbs as in the step before runs on.
      for (const layer of step.layers) layer.begun = before.find((old) => old.key === layer.key)?.begun ?? this.starts[i];
      before = step.layers;
    });
  }

  stepAt(now) {
    const next = this.starts.findIndex((start) => start > now);
    return Math.min(next < 0 ? this.steps.length : next, this.steps.length) - 1;
  }

  picture(step, now, total) {
    const shown = Array(total).fill("000000");
    for (const layer of this.steps[step].layers) {
      const frame = layer.frames?.[Math.floor((now - layer.begun) / 1000 / layer.interval + 1e-6) % layer.frames.length];
      layer.bulbs.forEach((bulb, i) => { if (bulb <= total) shown[bulb - 1] = frame ? frame[i] : layer.color; });
    }
    return shown;
  }

  /** One color per bulb, at a time in seconds. */
  at(seconds, total) {
    let now = Math.round(seconds * 1000);
    const repeat = this.end === "repeat";
    if (repeat) now %= this.total;
    else if (now >= this.total && this.end === "off") return Array(total).fill("000000");
    const step = this.stepAt(now);
    const shown = this.picture(step, now, total);
    const [inside, fade] = [now - this.starts[step], Math.round(this.steps[step].fade * 1000)];
    if (inside >= fade) return shown;
    const last = this.steps.length - 1;
    const old = step ? this.picture(step - 1, now, total)
      : repeat ? this.picture(last, this.total + inside, total) : Array(total).fill("000000");
    return shown.map((hex, i) => {
      const from = rgb(old[i]);
      return hex === old[i] ? hex : toHex(rgb(hex).map((v, k) => Math.round(from[k] + ((v - from[k]) * inside) / fade)));
    });
  }
}

/** Shows looks on a house view, moving where they move. A layer is { bulbs, look }, with bulbs
 *  numbered from 1 or null for all, or { colors } with a function that gives one per bulb.
 *  The frames come from Home Assistant. */
class Player {
  constructor(view, ask) {
    this.view = view;
    this.ask = ask;
    this.cache = new Map();
  }

  /** Resolves to true once it plays, or false when its colors aren't known. */
  async play(layers, brightness = 255) {
    this.brightness = brightness;
    const key = JSON.stringify(layers);
    if (this.key === key) return this.playing;
    this.stop();
    this.key = key;
    this.playing = this.start(layers, key);
    return this.playing;
  }

  async frames(effect, count, design) {
    const name = `${count}:${design ? JSON.stringify(design) : effect}`;
    if (!this.cache.has(name)) {
      if (this.cache.size > 40) this.cache.delete(this.cache.keys().next().value);
      this.cache.set(name, this.ask("preview", design ? { design, count } : { effect, count }).catch(() => ({})));
    }
    return this.cache.get(name);
  }

  /** A timed animation, ready to draw. */
  async timed(design) {
    return new Timed(design, await Promise.all(design.steps.map(async (step) => ({
      ...step,
      layers: await Promise.all(step.layers.map(async ({ bulbs, look }) => ({
        bulbs, key: JSON.stringify([bulbs, look]),
        ...(look.type === "pattern" ? await this.frames("", bulbs.length, look.design) : { color: look.type === "off" ? "000000" : toHex(look.rgb) }),
      }))),
    }))));
  }

  async start(layers, key) {
    const total = this.view.dots.length;
    const ready = await Promise.all(layers.map(async (layer) => {
      if (layer.colors) return layer;
      const bulbs = layer.bulbs ?? Array.from({ length: total }, (_, i) => i + 1);
      const { type, rgb: color, effect, design } = layer.look;
      if (type !== "effect") return { bulbs, color: type === "off" ? "000000" : toHex(color) };
      const found = await this.frames(effect, Math.max(1, bulbs.length), design);
      return found.timeline ? { bulbs, timed: await this.timed(found.timeline) } : { bulbs, ...found };
    }));
    if (this.key !== key) return false;
    if (ready.some((layer) => !layer.colors && !layer.color && !layer.frames && !layer.timed)) return false;
    const begin = performance.now();
    const draw = () => {
      const time = (performance.now() - begin) / 1000;
      const shown = Array(total).fill("000000");
      for (const layer of ready) {
        if (layer.colors) {
          layer.colors().forEach((c, i) => { shown[i] = c ?? "000000"; });
          continue;
        }
        if (layer.timed) {
          const all = layer.timed.at(time, total);
          for (const bulb of layer.bulbs) if (bulb <= total) shown[bulb - 1] = all[bulb - 1];
          continue;
        }
        const frame = layer.frames?.[Math.floor(time / layer.interval) % layer.frames.length];
        layer.bulbs.forEach((bulb, i) => { if (bulb <= total) shown[bulb - 1] = frame ? frame[i] : layer.color; });
      }
      this.view.setColors(shown, this.brightness);
    };
    draw();
    const moving = ready.some((layer) => layer.frames || layer.colors || layer.timed);
    if (moving && !matchMedia("(prefers-reduced-motion: reduce)").matches) this.timer = setInterval(draw, 100);
    return true;
  }

  stop() {
    clearInterval(this.timer);
    this.key = this.playing = null;
  }
}

/** [1, 2, 3, 9] -> "1-3, 9", and back. */
function rangesText(bulbs) {
  const runs = [];
  for (const b of [...bulbs].sort((x, y) => x - y)) {
    const run = runs[runs.length - 1];
    if (run && run[1] === b - 1) run[1] = b;
    else runs.push([b, b]);
  }
  return runs.map(([a, b]) => (a === b ? `${a}` : `${a}-${b}`)).join(", ");
}
function parseRanges(text, most) {
  const bulbs = new Set();
  for (const part of text.split(/[,;]/)) {
    const match = part.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/);
    if (!match) continue;
    const [a, b] = [Number(match[1]), Number(match[2] ?? match[1])].sort((x, y) => x - y);
    for (let i = Math.max(1, a); i <= Math.min(most, b); i++) bulbs.add(i);
  }
  return bulbs;
}

/** What can be controlled by name, the same as groups.py: pieces with bulbs, strings, then groups. */
function partsOf(house, groups, lights) {
  const parts = [];
  const lit = house.pieces.filter((piece) => piece.bulbs);
  const seen = {};
  let first = 1;
  for (const piece of lit) {
    seen[piece.type] = (seen[piece.type] ?? 0) + 1;
    const several = lit.filter((other) => other.type === piece.type).length > 1;
    const bulbs = Array.from({ length: piece.bulbs }, (_, i) => first + i).filter((b) => b <= lights);
    const label = PIECES[piece.type].short ?? PIECES[piece.type].label;
    parts.push({ ref: `piece:${piece.id}`, name: piece.name || (several ? `${label} ${seen[piece.type]}` : label), bulbs });
    first += piece.bulbs;
  }
  const strings = [{ ref: "string:start", name: "", bulbs: [] }];
  let next = 1;
  for (const piece of house.pieces) {
    if (piece.type === "string") strings.push({ ref: `string:${piece.id}`, name: piece.name ?? "", bulbs: [] });
    for (const end = next + piece.bulbs; next < end; next++) {
      if (next <= lights) strings[strings.length - 1].bulbs.push(next);
    }
  }
  const used = strings.filter((string) => string.bulbs.length);
  if (used.length > 1) parts.push(...used.map((string, i) => ({ ...string, name: string.name || `String ${i + 1}` })));
  const collect = (ref, path) => {
    const piece = parts.find((p) => p.ref === ref && !ref.startsWith("group:"));
    if (piece) return piece.bulbs;
    const group = path.includes(ref) ? null : groups.find((g) => `group:${g.id}` === ref);
    return group ? [...group.bulbs, ...group.parts.flatMap((part) => collect(part, [...path, ref]))] : [];
  };
  const mine = groups.map((g) => {
    const bulbs = [...new Set(collect(`group:${g.id}`, []))].filter((b) => b <= lights).sort((a, b) => a - b);
    return { ref: `group:${g.id}`, name: g.name, bulbs, group: g };
  });
  return [...parts, ...mine];
}

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const isoDay = (date) => date.toISOString().slice(0, 10);
const addDays = (iso, days) => isoDay(new Date(Date.parse(iso) + days * 86400000));
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");

/** First and last day of a change to certain days. */
const lastDay = (rule) => rule.until ?? rule.date;
const covers = (rule, day) => Boolean(rule.date) && rule.date <= day && day <= lastDay(rule);

/** Take these days out of the changes that `test` accepts, keeping the rest of a longer one. */
function clearDays(rules, from, to, test = () => true) {
  return rules.flatMap((rule) => {
    if (!rule.date || lastDay(rule) < from || rule.date > to || !test(rule)) return [rule];
    const before = rule.date < from ? [{ ...rule, until: addDays(from, -1) }] : [];
    const after = lastDay(rule) > to ? [{ ...rule, id: before.length ? newId() : rule.id, date: addDays(to, 1), until: lastDay(rule) }] : [];
    return [...before, ...after];
  });
}

/** Move one item of a list to another place. */
function moved(list, from, to) {
  const copy = [...list];
  copy.splice(to, 0, copy.splice(from, 1)[0]);
  return copy;
}

/** A grip that drags its list item to another place. The arrow keys do the same.
 *  onmove(from, to) changes the data and draws the list again. */
function dragHandle(label, onmove) {
  let drag = null;
  const place = () => {
    const dy = drag.y - drag.startY + window.scrollY - drag.startScroll;
    const { boxes, from, item, items } = drag;
    const middle = boxes[from].top + boxes[from].height / 2 + dy;
    drag.to = boxes.filter((b, i) => i !== from && b.top + b.height / 2 < middle).length;
    item.style.transform = `translateY(${dy}px)`;
    items.forEach((other, i) => {
      if (i === from) return;
      const shift = i > from && i <= drag.to ? -1 : i < from && i >= drag.to ? 1 : 0;
      other.style.transform = shift ? `translateY(${shift * boxes[from].height}px)` : "";
    });
  };
  const finish = (keep) => {
    if (!drag) return;
    const { from, to, items, item, timer } = drag;
    clearInterval(timer);
    drag = null;
    item.classList.remove("dragging");
    for (const other of items) other.style.transform = "";
    if (keep && to !== from) onmove(from, to);
  };
  const handle = el("button", {
    type: "button", class: "handle", title: "Drag to move",
    "aria-label": `Move ${label}. Drag it, or press the up and down arrow keys.`,
    onpointerdown: (ev) => {
      if (ev.button) return;
      const item = handle.closest("li");
      const items = [...item.parentElement.children];
      const from = items.indexOf(item);
      handle.setPointerCapture(ev.pointerId);
      item.classList.add("dragging");
      drag = {
        item, items, from, to: from, y: ev.clientY, startY: ev.clientY, startScroll: window.scrollY,
        boxes: items.map((i) => i.getBoundingClientRect()),
      };
      // Near the edge of the screen the page scrolls along.
      const top = (handle.getRootNode().querySelector?.(".stage")?.getBoundingClientRect().bottom ?? 0) + 40;
      drag.timer = setInterval(() => {
        const by = drag.y < top ? -10 : drag.y > window.innerHeight - 50 ? 10 : 0;
        if (by) { window.scrollBy(0, by); place(); }
      }, 16);
    },
    onpointermove: (ev) => { if (drag) { drag.y = ev.clientY; place(); } },
    onpointerup: () => finish(true),
    onpointercancel: () => finish(false),
    onkeydown: async (ev) => {
      const by = { ArrowUp: -1, ArrowDown: 1 }[ev.key];
      if (!by) return;
      ev.preventDefault();
      const [root, list] = [handle.getRootNode(), handle.closest("ol")];
      const from = [...list.children].indexOf(handle.closest("li"));
      const to = from + by;
      if (to < 0 || to >= list.children.length) return;
      await onmove(from, to);
      root.querySelectorAll(`ol.${list.classList[0]} .handle`)[to]?.focus();
    },
  }, "⠿");
  return handle;
}

/** A team's colors as lights can show them: dark ones brighter, black as white. */
function teamColors(team) {
  const bright = team.colors.map((hex) => {
    const color = rgb(hex);
    const most = Math.max(...color);
    return most < 48 ? "ffffff" : color.map((v) => Math.round((v * 255) / most).toString(16).padStart(2, "0")).join("");
  });
  const colors = [...new Set(bright)];
  return colors.length > 1 ? colors : [...new Set([...colors, "ffffff", "ffaa50"])].slice(0, 2);
}

/** When a moment of a game or an event starts and stops, as two short texts. */
function startStop(id, minutes, thing) {
  return {
    before: [`${minutes} min before the ${thing}`, `when the ${thing} starts`],
    during: [`when the ${thing} starts`, thing === "game" ? "when the result is in" : "when the event ends"],
    win: ["when the game is won", `${minutes} min later`],
    after: ["when the event ends", `${minutes} min later`],
  }[id];
}

/** The same, to see at a glance. */
function startStopRows(texts) {
  return ["Starts", "Stops"].map((word, i) => el("div", {}, el("strong", {}, word), ` ${texts[i]}`));
}

/** [r, g, b] -> [hue, saturation] for the wheel. */
function toHs([r, g, b]) {
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  if (!d) return [0, 0];
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [(h * 60 + 360) % 360, (d / max) * 100];
}

/** Buttons of which one is picked. */
const choice = (label, options, value, onpick) => el("div", { class: "chips choice", role: "group", "aria-label": label },
  ...options.map(([id, text]) => el("button", {
    type: "button", "aria-pressed": String(id === value),
    onclick: (ev) => {
      for (const b of ev.target.parentElement.children) b.setAttribute("aria-pressed", String(b === ev.target));
      onpick(id);
    },
  }, text)));

/** A small sample of a look: its colors side by side, or a ring for off. */
function sample(colors) {
  const known = colors.filter(Boolean);
  const stops = known.map((c, i) => `#${c} ${(i * 100) / known.length}% ${((i + 1) * 100) / known.length}%`);
  return el("span", {
    class: "sample", "aria-hidden": "true",
    style: known.length ? `background:linear-gradient(90deg, ${stops.join(", ")})` : "",
  });
}

/** [r, g, b, opacity] of a color as the browser reports it, or null for other notations. */
function readColor(text) {
  const found = text.match(/^rgba?\(([^)]+)\)$/);
  if (!found) return null;
  const [red, green, blue, opacity = 1] = found[1].split(/[\s,/]+/).filter(Boolean).map(Number);
  return [red, green, blue, opacity];
}

const STYLES = `
  :host { --line: var(--divider-color); --solid: var(--card-background-color, #fff); display: block; color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif); -webkit-font-smoothing: antialiased; }
  :host(.dark) { --line: color-mix(in srgb, var(--primary-text-color) 24%, transparent); --bad: color-mix(in srgb, var(--error-color, #db4437) 70%, #fff); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .sky { background: linear-gradient(#10162e, #232c54); border-radius: 12px; overflow: hidden; }
  .house { display: block; width: 100%; max-height: 46vh; }
  .wall { fill: #2f3963; } .window { fill: #ffd68a; opacity: .28; }
  .corner { stroke: #1d2546; stroke-width: .25; } .ground { stroke: #141a35; stroke-width: 1.6; }
  .roof { fill: none; stroke: #c9d0ea; stroke-width: .42; stroke-linejoin: round; stroke-linecap: round; }
  .glow { filter: blur(.4px); }
  .picked { stroke: #fff; stroke-width: .26; }
  .sky { position: relative; }   .house.space { max-height: 36vh; touch-action: pan-y; cursor: grab; } .lawn { fill: #141a35; }
  .face { fill: hsl(228 35% var(--light)); fill-opacity: .86; } .behind { fill-opacity: .7; }
  .turn { position: absolute; bottom: 4px; left: 0; right: 0; display: flex; justify-content: center; align-items: center; gap: 8px; color: #dfe4f7; font-size: 13px; pointer-events: none; }
  .turn button { pointer-events: auto; min-height: 32px; padding: 0 12px; font-size: 20px; line-height: 1; border-color: transparent; background: rgba(16,22,46,.6); } .turn span { min-width: 74px; text-align: center; }
  .arrows { cursor: grab; } .arrows line { stroke: #fff; opacity: .7; } .arrows circle { fill: #fff; stroke: #0b1026; stroke-width: .3; } .arrows path { fill: none; stroke: #0b1026; stroke-width: .7; stroke-linecap: round; stroke-linejoin: round; }
  .chosen { fill: none; stroke: #fff; stroke-opacity: .55; stroke-width: 1.5; stroke-linejoin: round; stroke-linecap: round; pointer-events: none; }
  .house.building { touch-action: none; cursor: grab; }
  .house.picking { touch-action: none; cursor: pointer; }
  button, input, select { font: inherit; color: inherit; }
  button { cursor: pointer; border: 1px solid var(--line); background: transparent; border-radius: 18px; min-height: 36px; padding: 6px 14px; }
  button:hover { border-color: var(--primary-color); }
  button:disabled { opacity: .45; cursor: default; }
  button.main { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  :is(button, input, select):focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  input[type=range] { accent-color: var(--primary-color); width: 100%; min-height: 32px; }
  input[type=number], input[type=search], select { background: var(--primary-background-color); border: 1px solid var(--line); border-radius: 8px; min-height: 36px; padding: 4px 10px; }
  input[type=number] { width: 76px; }
  .row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .row > .grow { flex: 1; min-width: 120px; }
  .muted { color: var(--secondary-text-color); font-size: 14px; line-height: 1.4; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .choice button[aria-pressed=true] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .strip { display: flex; overflow-x: auto; scrollbar-width: thin; border: 1px solid var(--line); }
  .strip > button { flex: 1 0 auto; border: 0; border-radius: 0; min-height: 42px; } .strip > button + button { border-left: 1px solid var(--line); }
  .strip > button:focus-visible { outline-offset: -3px; } .strip > button[aria-pressed=true]:focus-visible { outline-color: currentColor; }
  .fades:not(dialog) { --across: linear-gradient(to right, transparent, #000 var(--before, 0px), #000 calc(100% - var(--after, 0px)), transparent); --along: linear-gradient(transparent, #000 var(--above, 0px), #000 calc(100% - var(--below, 0px)), transparent); }
  .more-before { --before: 44px; } .more-after { --after: 44px; }
  .more-above { --above: 36px; } .more-below { --below: 36px; }
  :is(.more-before, .more-after):not(dialog) { -webkit-mask-image: var(--across); mask-image: var(--across); }
  :is(.more-above, .more-below):not(dialog) { -webkit-mask-image: var(--along); mask-image: var(--along); }
  dialog input[type=text][aria-invalid=true] { border-color: var(--bad, var(--error-color, #db4437)); }
  .new { border-style: dashed; }
  .chip { display: inline-flex; border: 1px solid var(--line); border-radius: 18px; overflow: hidden; }
  .chip button { border: 0; border-radius: 0; }
  .chip .star { padding: 6px 12px 6px 4px; color: var(--secondary-text-color); }
  .chip .star[aria-pressed=true] { color: #f5a623; }
  .chip.on { border-color: var(--primary-color); box-shadow: inset 0 0 0 1px var(--primary-color); }
  .chip.on .name { font-weight: 600; }
`;

/** What the page and the card share: finding the lights and following what they show. */
class EavesBase extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.lights = null;
    this.live = null;
  }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    // The theme reaches the page's styles a moment after it reaches here.
    if (old?.themes !== hass.themes || old?.selectedTheme !== hass.selectedTheme) requestAnimationFrame(() => this.matchTheme());
    if (!old) this.start();
    else if (this.light && old.states[this.light.entity_id] !== this.state) this.update();
  }

  get hass() { return this._hass; }
  get parts() { return partsOf(this.light.house, this.light.groups, this.light.lights); }
  get state() { return this._hass?.states[this.light?.entity_id]; }

  connectedCallback() { this.start(); }

  disconnectedCallback() {
    this.unsubscribe();
    this.started = false;
  }

  /** Themes can have see-through cards. That can't work for a window or for anything content
   *  scrolls under, so --solid is the card's color as it looks on the page, without gaps. The
   *  browser is also told whether the theme is dark, for its own menus, pickers and scroll bars. */
  matchTheme() {
    if (!this.isConnected) return;
    const probe = el("span", { hidden: true });
    this.shadowRoot.append(probe);
    const look = getComputedStyle(probe);
    const read = (css) => { probe.style.color = ""; probe.style.color = css; return look.color; };
    const back = (css) => { probe.style.background = css; return look.backgroundColor; };
    const text = readColor(read("var(--primary-text-color)"));
    const dark = text ? text[0] * 0.3 + text[1] * 0.59 + text[2] * 0.11 > 128 : Boolean(this._hass?.themes?.darkMode);
    let solid = dark ? [28, 28, 28] : [255, 255, 255];
    let other = null; // a color in another notation, which is used as it is
    for (const css of ["var(--primary-background-color)", "var(--ha-card-background, var(--card-background-color))"]) {
      const found = back(css);
      const color = readColor(found);
      if (color) {
        if (color[3]) other = null;
        solid = solid.map((under, i) => Math.round(under + (color[i] - under) * color[3]));
      } else if (!found.includes("/")) {
        other = found;
      }
    }
    probe.remove();
    this.style.setProperty("--solid", other ?? `rgb(${solid})`);
    this.style.colorScheme = dark ? "dark" : "light";
    this.classList.toggle("dark", dark);
  }

  async start() {
    if (this.started || !this._hass || !this.isConnected) return;
    this.started = true;
    try {
      this.lights = await this.ask("list");
    } catch (err) {
      this.lights = [];
      this.problem = err.message;
    }
    const wanted = this.light?.entry_id;
    for (const light of this.lights) {
      light.categories = new Map(); // in the Govee app's order
      light.scenes.forEach((name, i) => {
        const key = light.scene_categories[i] || "Other";
        light.categories.set(key, [...(light.categories.get(key) ?? []), name]);
      });
    }
    this.light = this.lights.find((l) => l.entry_id === wanted) ?? this.choose(this.lights);
    this.build();
    await this.subscribe();
  }

  choose(lights) { return lights.find((l) => !l.joined_to) ?? lights[0]; }

  ask(type, data = {}) {
    return this._hass.connection.sendMessagePromise({ type: `govee_eaves/${type}`, ...data });
  }

  /** Effects by tab: [id, name, effects]. Scenes come last, by Govee's categories. */
  effectTabs(scenes = true) {
    const { light } = this;
    const own = light.own.map((e) => e.name);
    const all = new Set([...light.animations, ...(scenes ? light.scenes : [])]);
    return [
      ["favorites", "Favorites", light.favorites],
      ...light.collections.map((c) => [`group:${c.id}`, c.name, c.effects, c]),
      ["own", "My own", own],
      ["animations", "Animations", light.animations.filter((n) => !own.includes(n))],
      ...(scenes ? [...light.categories].map(([name, list]) => [`scenes:${name}`, name, list]) : []),
    ].map(([id, name, list, group]) => ({ id, name, group, effects: list.filter((n) => all.has(n)) }));
  }

  /** The house picture, with a player for whatever moves on it. */
  makeView(label) {
    this.player?.stop();
    this.view = new HouseView(label);
    const light = this.light;
    this.player = new Player(this.view, (type, data) => this.ask(type, { entry_id: light.entry_id, ...data }));
  }

  /** Show what the lights do now. A Govee scene runs on the lights by itself, so its picture
   *  is worked out here. */
  async drawLive() {
    const { bulbs, brightness, scene } = this.live;
    if (scene) {
      const whole = [{ bulbs: null, look: { type: "effect", effect: scene } }];
      if (await this.player.play(whole, brightness) || this.live.scene !== scene) return;
    } else {
      this.player.stop();
    }
    this.view.setColors(bulbs, brightness);
  }

  unsubscribe() {
    this.player?.stop();
    this.stop?.then((stop) => stop()).catch(() => {});
    this.stop = null;
  }

  async subscribe() {
    this.unsubscribe();
    if (!this.light || !this.isConnected) return;
    this.stop = this._hass.connection.subscribeMessage(
      (event) => { this.live = event; this.showLive(); },
      { type: "govee_eaves/subscribe", entry_id: this.light.entry_id },
    );
    this.stop.catch((err) => this.say(err.message));
  }

  async call(domain, service, data) {
    try {
      await this._hass.callService(domain, service, data);
      return true;
    } catch (err) {
      this.say(err.message || "That didn't work");
      return false;
    }
  }

  turn(on, data = {}) {
    return this.call("light", on ? "turn_on" : "turn_off", { entity_id: this.light.entity_id, ...data });
  }

  say() {}
  build() {}
  update() {}
  showLive() {}

  /** On/off button and brightness slider, kept in step by syncBasics(). */
  basics() {
    this.power = el("button", { onclick: () => this.turn(this.state?.state !== "on") });
    this.bright = el("input", {
      type: "range", min: 1, max: 100, "aria-label": "Brightness",
      oninput: () => { this.brightText.textContent = `${this.bright.value}%`; },
      onchange: () => this.turn(true, { brightness_pct: Number(this.bright.value) }),
    });
    this.brightText = el("span", { class: "muted" });
    return el("div", { class: "row" }, this.power,
      el("div", { class: "grow" }, this.bright), this.brightText);
  }

  syncBasics() {
    const on = this.state?.state === "on";
    const known = ["on", "off"].includes(this.state?.state);
    this.power.textContent = on ? "Turn off" : "Turn on";
    this.power.className = on ? "" : "main";
    this.power.disabled = !known;
    this.bright.disabled = !on;
    if (this.shadowRoot.activeElement !== this.bright || !this.bright.matches(":active")) {
      const percent = Math.round(((this.live?.brightness ?? 255) / 255) * 100);
      this.bright.value = Math.max(1, percent);
      this.brightText.textContent = `${Math.max(1, percent)}%`;
    }
  }

  nowPlaying() {
    if (!this.state || this.state.state === "unavailable") return "Not available";
    if (this.state.state !== "on") return "Off";
    if (this.live?.mixed) return "Your own mix";
    const effect = this.state.attributes.effect;
    return effect && effect !== "off" ? effect : "On";
  }
}

class EavesPanel extends EavesBase {
  constructor() {
    super();
    this.tab = "home";
  }

  set narrow(value) {
    this._narrow = value;
    if (this.menu) this.menu.hidden = !value;
  }

  set panel(_value) {}
  set route(_value) {}

  connectedCallback() {
    super.connectedCallback();
    this.fit = () => this.fitStage();
    // Caught on the way down, as Home Assistant decides which element scrolls.
    window.addEventListener("scroll", this.fit, { capture: true, passive: true });
    window.addEventListener("resize", this.fit);
  }

  /** The house picture stays in sight while scrolling, but gets out of the way: it shrinks by as
   *  much as was scrolled. The room it leaves is kept, so the page doesn't jump. */
  fitStage() {
    const stage = this.main?.querySelector(".stage");
    if (!stage || !this.view) return;
    const { root } = this.view;
    root.style.height = "";
    const full = root.getBoundingClientRect().height;
    const scrolled = Math.max(0, -this.main.getBoundingClientRect().top - parseFloat(getComputedStyle(this.main).paddingTop));
    const height = Math.max(Math.min(full, SMALL_PICTURE), full - scrolled);
    if (height < full) root.style.height = `${height}px`;
    stage.style.marginBottom = `${full - height}px`;
    stage.classList.toggle("small", height < full * 0.7);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.removeEventListener("scroll", this.fit, { capture: true });
    window.removeEventListener("resize", this.fit);
    this.endPreview();
    this.stopShowing();
    clearTimeout(this.calendarTimer);
  }

  say(text) {
    if (!this.toast) return;
    this.toast.textContent = text;
    this.toast.hidden = false;
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => { this.toast.hidden = true; }, 6000);
  }

  build() {
    this.endPreview();
    this.menu = el("button", {
      class: "menu", "aria-label": "Open the sidebar", hidden: !this._narrow,
      onclick: () => this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })),
    }, "☰");
    const picker = this.lights.length > 1
      ? el("select", {
        "aria-label": "Lights",
        onchange: (ev) => {
          this.stopShowing();
          this.light = this.lights[ev.target.selectedIndex];
          this.changed = false;
          this.plan = null;
          this.scope = null;
          this.build();
          this.subscribe();
        },
      }, ...this.lights.map((l) => el("option", { selected: l === this.light }, l.joined_to ? `${l.name} (joined)` : l.name)))
      : null;
    this.toast = el("div", { class: "toast", role: "status", hidden: true });
    this.main = el("main");
    const tabs = el("nav", { role: "tablist" });
    const admin = this._hass.user?.is_admin;
    const tabList = [["home", "Lights"], ["calendar", "Calendar"], ...(admin ? [["settings", "House setup"]] : [])];
    if (this.light) {
      for (const [id, label] of tabList) {
        tabs.append(el("button", {
          role: "tab", "aria-selected": String(this.tab === id),
          ...(id === "settings" ? { class: "setup" } : {}),
          onclick: () => {
            if (id === this.tab) return;
            this.stopShowing();
            this.tab = id;
            this.build();
          },
        }, id === "settings" ? svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: "M3 11.5L12 4l9 7.5M5.5 9.5V20h13V9.5M10 20v-5.5h4V20" })) : null, label));
      }
    }
    this.shadowRoot.replaceChildren(
      el("style", {}, STYLES, PANEL_STYLES),
      el("header", {}, this.menu, el("h1", {}, "Eave lights"), picker, tabs),
      this.main, this.toast,
    );
    this.view = this.power = null;
    if (!this.light) {
      this.main.append(el("p", {}, this.problem
        ? `The lights couldn't be loaded: ${this.problem}`
        : "No lights are set up yet. Add Govee Eave Lights under Settings → Devices & services."));
    } else if (!this.light.lights) {
      this.main.append(el("p", {}, "Set the number of lights (bulbs) under Settings → Devices & services → Govee Eave Lights → Configure, so they can be shown here."));
    } else if (this.tab === "settings" && admin) {
      this.buildHouse();
    } else if (this.tab === "calendar") {
      this.buildCalendar();
    } else {
      this.buildHome();
    }
    this.fitStage();
  }

  // --- lights -------------------------------------------------------------------------

  buildHome() {
    this.makeView("Your house with its lights");
    this.view.setHouse(this.light.house);
    this.view.onBulb((bulb, isFirst) => this.tapBulb(bulb, isFirst), () => Boolean(this.scope?.bulbs));
    this.scopeBox = el("div");
    this.status = el("div", { class: "grow" });
    this.go = el("button", { class: "main", hidden: true }, "Turn on");
    this.cancel = el("button", { hidden: true, onclick: () => { this.endPreview(); this.update(); } }, "Back to live");
    this.wheel = new ColorWheel((color) => this.color(color));
    this.search = el("input", {
      type: "search", placeholder: "Find an effect", "aria-label": "Find an effect",
      oninput: () => this.listEffects(),
    });
    this.tabs = fadeEnds(el("div", { class: "strip choice", role: "group", "aria-label": "Effects by group" }));
    this.effects = el("div", { class: "chips" });
    this.effectNote = el("p", { class: "muted under-chips" });
    const admin = this._hass.user?.is_admin;
    this.scopeBar = fadeEnds(el("div", { class: "strip choice", role: "group", "aria-label": "What to change" }));
    this.animations = el("div", { class: "animations" });
    this.wholeOnly = el("div", { class: "row wholeonly", role: "status" },
      el("span", { class: "grow" }, "Effects can only be applied to the whole house."),
      el("button", { class: "main", onclick: () => this.setScope(null) }, "Change the whole house"));
    this.effectBox = el("div", {},
      el("div", { class: "row" }, el("div", { class: "grow" }, this.search)),
      this.tabs, this.effects, this.effectNote);
    const panes = {
      color: el("div", { class: "colors" }, this.wheel.root,
        el("div", {}, this.swatchBox = el("div"),
          this.darken = el("button", { class: "darken", onclick: () => this.paint({ type: "off" }) }))),
      animations: el("div", {},
        this.animations),
      effects: el("div", { class: "effects" }, this.wholeOnly, this.effectBox),
    };
    this.paneTabs = el("div", { class: "panetabs", role: "tablist", "aria-label": "What to set" });
    for (const [id, label] of [["color", "Color"], ["animations", "Animations"], ["effects", "Effects"]]) {
      this.paneTabs.append(el("button", {
        role: "tab", id: `tab-${id}`, "aria-controls": `pane-${id}`, onclick: () => this.openPane(id),
        onkeydown: (ev) => {
          const step = { ArrowLeft: -1, ArrowRight: 1 }[ev.key];
          if (!step) return;
          const all = [...this.paneTabs.children];
          const next = all[(all.indexOf(ev.currentTarget) + step + all.length) % all.length];
          next.click();
          next.focus();
        },
      }, label));
      for (const [key, value] of [["id", `pane-${id}`], ["role", "tabpanel"], ["aria-labelledby", `tab-${id}`]]) panes[id].setAttribute(key, value);
    }
    this.panes = panes;
    this.main.append(
      el("section", { class: "stage" },
        this.view.box,
        el("div", { class: "row bar", "aria-live": "polite" }, this.status, this.cancel, this.go)),
      el("section", {}, this.basics()),
      el("section", { class: "tabbed" },
        el("div", { class: "scopebar" }, el("div", { class: "muted" }, "What to change"), this.scopeBar, this.scopeBox),
        this.paneTabs, el("div", { class: "pane" }, ...Object.values(panes))),
    );
    this.openPane(this.pane ?? "color");
    this.wheel.onset = () => this.listSwatches();
    this.listSwatches();
    this.drawScope();
    this.showLive();
  }

  /** Show one of the tabs under the picture. */
  openPane(id) {
    this.pane = id;
    for (const [key, node] of Object.entries(this.panes)) {
      node.hidden = key !== id;
      const tab = this.paneTabs.querySelector(`#tab-${key}`);
      tab.setAttribute("aria-selected", String(key === id));
      tab.tabIndex = key === id ? 0 : -1;
    }
    this.fitStage();
  }

  /** The saved colors: [name, hex]. */
  get swatches() {
    const saved = this.light.swatches ?? SWATCHES.map(([, hex]) => hex);
    return saved.map((hex) => [SWATCHES.find(([, known]) => known === hex)?.[0] ?? `#${hex}`, hex]);
  }

  /** Colors to tap, as close to a square as their number allows. */
  swatchGrid(pick, colors = this.swatches, isOn = () => false) {
    return el("div", { class: "swatches", style: `--across:${Math.max(1, Math.ceil(Math.sqrt(colors.length)))}` },
      ...colors.map(([label, hex]) => el("button", {
        type: "button", class: "swatch", title: label, "aria-label": label, "aria-pressed": String(isOn(hex)),
        style: `background:#${hex}`, onclick: () => pick(hex),
      })));
  }

  /** On the page itself the color on the wheel can be added, or taken out. */
  listSwatches() {
    const picked = fromHs(this.wheel.hue, this.wheel.sat);
    // The wheel only has full brightness, and the lights can report a color a little off.
    const isOn = (hex) => fromHs(...toHs(rgb(hex))).every((v, i) => Math.abs(v - picked[i]) < 7);
    const { swatches } = this;
    const on = swatches.filter(([, hex]) => isOn(hex)).map(([, hex]) => hex);
    const key = JSON.stringify([swatches, on]);
    if (this.swatchBox.dataset.key === key) return; // often called while dragging
    this.swatchBox.dataset.key = key;
    const save = async (list) => {
      try {
        await this.ask("save_swatches", { entry_id: this.light.entry_id, colors: list });
        this.light.swatches = list;
      } catch (err) {
        this.say(err.message);
      }
      this.listSwatches();
    };
    const all = swatches.map(([, hex]) => hex);
    this.swatchBox.replaceChildren(this.swatchGrid((hex) => {
      this.wheel.set(...toHs(rgb(hex)));
      this.color(rgb(hex));
    }, swatches, isOn), ...(this._hass.user?.is_admin ? [el("button", {
      class: "savecolor", disabled: !on.length && all.length >= 36,
      onclick: () => {
        const now = fromHs(this.wheel.hue, this.wheel.sat).map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
        save(on.length ? all.filter((hex) => !on.includes(hex)) : [...all, now]);
      },
    }, on.length ? "Remove this color" : "Add this color")] : []));
  }

  // What the colors and animations apply to: null for the whole house, { ref } for a piece or
  // group, { bulbs } for bulbs picked one by one.

  /** The bulbs being changed, or null for all. */
  get chosen() {
    if (!this.scope) return null;
    return this.scope.bulbs ? [...this.scope.bulbs].sort((a, b) => a - b)
      : this.parts.find((p) => p.ref === this.scope.ref)?.bulbs ?? null;
  }

  setScope(scope) {
    this.scope = scope;
    this.endPreview();
    this.drawScope();
  }

  tapBulb(bulb, isFirst) {
    if (this.scope?.bulbs) {
      if (isFirst) this.adding = !this.scope.bulbs.has(bulb);
      this.scope.bulbs[this.adding ? "add" : "delete"](bulb);
      this.setScope(this.scope);
      return;
    }
    const piece = this.parts.find((p) => p.ref.startsWith("piece:") && p.bulbs.includes(bulb));
    if (piece) this.setScope(this.scope?.ref === piece.ref ? null : { ref: piece.ref });
  }

  drawScope() {
    if (this.scope?.ref && !this.chosen) this.scope = null; // removed since
    const admin = this._hass.user?.is_admin;
    const { scope } = this;
    const parts = this.parts.filter((p) => p.bulbs.length);
    const picking = scope?.bulbs;
    const chip = (label, on, onclick) => el("button", { "aria-pressed": String(on), onclick }, label);
    // Pieces and groups can be taken out of the bar. They stay part of the house, and tapping one
    // in the picture still picks it.
    const { hidden_parts: hidden } = this.light;
    const listed = parts.filter((p) => !hidden.includes(p.ref) || p.ref === scope?.ref);
    const keep = async (list) => {
      try {
        await this.ask("save_hidden_parts", { entry_id: this.light.entry_id, hidden: list });
        this.light.hidden_parts = list;
      } catch (err) {
        this.say(err.message);
      }
      this.drawScope();
    };
    this.view.root.classList.toggle("picking", Boolean(picking));
    this.view.setPicked(this.chosen);
    const scroll = this.scopeBar.scrollLeft;
    this.scopeBar.replaceChildren(...[
      chip("Whole house", !scope, () => this.setScope(null)),
      ...listed.map((p) => chip(p.name, scope?.ref === p.ref, () => this.setScope({ ref: p.ref }))),
      chip("Pick bulbs", Boolean(picking), () => this.setScope({ bulbs: new Set(this.chosen ?? []) })),
      admin && parts.length ? el("button", {
        "aria-expanded": String(Boolean(this.editingBar)), "aria-label": "Choose what is in this bar", title: "Choose what is in this bar",
        onclick: () => { this.editingBar = !this.editingBar; this.drawScope(); },
      }, "✎") : null,
    ].filter(Boolean));
    this.scopeBar.scrollLeft = scroll;
    const key = scope?.ref ?? (picking ? "bulbs" : "");
    if (key !== this.scopeKey) { // also when it was picked in the picture
      this.scopeKey = key;
      this.scopeBar.querySelector("[aria-pressed=true]")?.scrollIntoView({ block: "nearest", inline: "center" });
    }
    this.scopeBox.replaceChildren(...[
      admin && this.editingBar ? el("div", { class: "part" },
        el("p", { class: "muted" }, "Tap a part to add it to the bar or take it out. It stays part of your house."),
        el("div", { class: "chips choice" }, ...parts.map((p) => chip(p.name, !hidden.includes(p.ref),
          () => keep(hidden.includes(p.ref) ? hidden.filter((ref) => ref !== p.ref) : [...hidden, p.ref]))),
        el("button", { class: "new", onclick: () => { this.editingBar = false; this.drawScope(); } }, "Done"))) : null,
      picking ? el("div", { class: "row part" },
        el("label", { class: "field" }, "Bulbs", el("input", {
          type: "text", class: "ranges", value: rangesText(picking), placeholder: "1-8, 12", inputMode: "text",
          onchange: (ev) => this.setScope({ bulbs: parseRanges(ev.target.value, this.light.lights) }),
        })),
        el("button", { disabled: !picking.size, onclick: () => this.setScope({ bulbs: new Set() }) }, "Clear"),
        admin ? el("button", { disabled: !picking.size, onclick: () => this.editGroup({ bulbs: this.chosen }) }, "Save as a group") : null) : null,
      picking ? el("p", { class: "muted under-chips" }, "Tap bulbs in the picture to add or remove them, or drag along them.") : null,
    ].filter(Boolean));
    // Govee's scenes play on the whole house only.
    this.paneTabs.querySelector("#tab-effects").classList.toggle("cannot", Boolean(scope));
    this.wholeOnly.hidden = !scope;
    this.effectBox.hidden = Boolean(scope);
    const name = scope?.ref ? parts.find((p) => p.ref === scope.ref)?.name : null;
    this.darken.hidden = !scope;
    this.darken.textContent = name ? `Turn off ${name}` : "Turn off these bulbs";
    this.update();
    this.fitStage(); // the picture is larger while picking bulbs
  }

  async paint(look) {
    const bulbs = this.chosen;
    if (!bulbs?.length) {
      this.say("Pick some bulbs first.");
      return false;
    }
    this.endPreview();
    try {
      await this.ask("paint", { entry_id: this.light.entry_id, bulbs, look });
      return true;
    } catch (err) {
      this.say(err.message);
      return false;
    }
  }

  color(color) {
    if (this.scope) return this.paint({ type: "color", rgb: color });
    this.endPreview();
    return this.turn(true, { rgb_color: color });
  }

  chip(name) {
    const starred = this.light.favorites.includes(name);
    const playing = this.nowPlaying() === name;
    const own = this._hass.user?.is_admin && this.light.own.find((e) => e.name === name);
    return el("span", { class: `chip${playing || this.picked === name ? " on" : ""}` },
      el("button", { class: "name", "aria-pressed": String(playing), onclick: () => this.pick(name) }, name),
      own ? el("button", { class: "star", "aria-label": `Change ${name}`, title: "Change", onclick: () => (own.kind === "timeline" ? this.editTimed(own) : this.editEffect(own)) }, "✎") : null,
      el("button", {
        class: "star", "aria-pressed": String(starred), "aria-label": `Favorite ${name}`,
        onclick: () => this.star(name),
      }, starred ? "★" : "☆"));
  }

  /** Save a change to the own animations, and take it over without loading everything again. */
  async keepOwn(request, done) {
    const { light } = this;
    Object.assign(light, await request());
    const own = light.own.map((e) => e.name);
    done();
    light.animations = [...light.animations.filter((n) => !own.includes(n)), ...light.own.map((e) => e.name)];
    this.plan = null;
  }

  /** Make an own effect or change one, with a picture of it that moves along. */
  editEffect(given = null) {
    const { light } = this;
    const effect = structuredClone(given ?? {
      id: newId(), name: "", kind: "scroll", colors: [[255, 0, 0], [255, 255, 255]],
      width: 3, gap: 0, speed: 5, direction: "forward", soft: false, sparkle: 0,
    });
    const view = new HouseView("How the effect looks on your house");
    view.setHouse(light.house);
    const player = new Player(view, (type, data) => this.ask(type, { entry_id: light.entry_id, ...data }));
    let wait;
    const draw = (soon = false) => {
      clearTimeout(wait);
      // The name doesn't matter for the picture, and an empty one isn't accepted.
      const show = () => player.play([{ bulbs: null, look: { type: "effect", design: { ...structuredClone(effect), name: "Preview" } } }]);
      if (soon) wait = setTimeout(show, 150);
      else show();
    };
    let picked = 0;
    const wheel = new ColorWheel(async (color) => { effect.colors[picked] = color; listColors(); draw(); });
    const colorRow = el("div", { class: "row" });
    const pickColor = (index) => {
      picked = index;
      wheel.set(...toHs(effect.colors[picked]));
      listColors();
    };
    const listColors = () => colorRow.replaceChildren(...[
      ...effect.colors.map((color, i) => el("button", {
        type: "button", class: "swatch", "aria-pressed": String(i === picked), "aria-label": `Color ${i + 1}`,
        style: `background:rgb(${color})`, onclick: () => pickColor(i),
      })),
      effect.colors.length < 12 ? el("button", {
        type: "button", class: "swatch add", "aria-label": "Add a color",
        onclick: () => { effect.colors.push([...effect.colors[picked]]); pickColor(effect.colors.length - 1); draw(); },
      }, "+") : null,
      effect.colors.length > 1 ? el("button", {
        type: "button",
        onclick: () => { effect.colors.splice(picked, 1); pickColor(Math.max(0, picked - 1)); draw(); },
      }, "Remove this color") : null,
    ].filter(Boolean));
    const presets = this.swatchGrid((hex) => { effect.colors[picked] = rgb(hex); pickColor(picked); draw(); },
      [...this.swatches, ["Off", "000000"]]);

    const settings = el("div");
    const listSettings = () => {
      const { uses } = KINDS[effect.kind];
      const slider = (key, label, min, max, text = (v) => v) => {
        const shown = el("span", { class: "muted amount" }, text(effect[key]));
        return el("label", { class: "row" }, el("span", { class: "setting" }, label), el("div", { class: "grow" }, el("input", {
          type: "range", min, max, value: effect[key], "aria-label": label,
          oninput: (ev) => { effect[key] = Number(ev.target.value); shown.textContent = text(effect[key]); draw(true); },
          onchange: () => { if (key === "gap") listSettings(); },
        })), shown);
      };
      const bulbs = (v) => `${v} ${v === 1 ? "bulb" : "bulbs"}`;
      // One block that goes back and forth has no next one to keep a distance from.
      const bounce = effect.kind === "scroll" && effect.direction === "bounce";
      const directions = DIRECTIONS.filter(([id]) => id !== "bounce" || effect.kind === "scroll");
      if (!directions.some(([id]) => id === effect.direction)) effect.direction = "forward";
      settings.replaceChildren(...[
        uses.includes("direction") ? choice("Direction", directions, effect.direction, (id) => { effect.direction = id; listSettings(); draw(); }) : null,
        uses.includes("speed") ? slider("speed", "Speed", 1, 10) : null,
        uses.includes("width") ? slider("width", "Each color", 1, 60, bulbs) : null,
        uses.includes("gap") && !bounce ? slider("gap", "Dark between", 0, 60, bulbs) : null,
        uses.includes("sparkle") ? slider("sparkle", "Sparkles", 0, 100, (v) => (v ? `${v}%` : "None")) : null,
        uses.includes("soft") ? el("label", { class: "row check part" }, el("input", {
          type: "checkbox", checked: effect.soft, onchange: (ev) => { effect.soft = ev.target.checked; draw(); },
        }), effect.gap || bounce ? "Fading tail" : "Blend the colors into each other") : null,
      ].filter(Boolean));
    };
    const inGroups = new Set(light.collections.filter((c) => given && c.effects.includes(given.name)).map((c) => c.id));
    const kindBox = el("div");
    const listKinds = () => kindBox.replaceChildren(choice("Movement", Object.entries(KINDS).map(([id, k]) => [id, k.label]), effect.kind,
      (id) => { effect.kind = id; listSettings(); draw(); }));

    const unnamed = el("p", { class: "problem", role: "alert", hidden: true }, "Give the animation a name.");
    const name = el("input", {
      type: "text", maxLength: 60, value: effect.name, "aria-label": "Name", "aria-required": "true", placeholder: "Name, for example: Team colors",
      oninput: () => needName(false),
    });
    const needName = (missing) => {
      unnamed.hidden = !missing;
      name.setAttribute("aria-invalid", String(missing));
    };
    const problem = el("p", { class: "problem", role: "alert", hidden: true });
    const save = el("button", { class: "main" }, "Save");
    const fail = (text) => { problem.textContent = text; problem.hidden = !text; };
    const finish = async (request, done) => {
      save.disabled = true;
      try {
        await this.keepOwn(request, done);
        dialog.close();
        this.build();
      } catch (err) {
        fail(err.message);
      }
      save.disabled = false;
    };
    const form = el("form", {
      onsubmit: async (ev) => {
        ev.preventDefault();
        effect.name = name.value.trim();
        if (!effect.name) {
          needName(true);
          name.focus({ preventScroll: true });
          dialog.scrollTop = 0;
          return;
        }
        await finish(async () => {
          const lists = await this.ask("save_effect", { entry_id: light.entry_id, effect });
          const collections = lists.collections.map((c) => {
            if (inGroups.has(c.id) === c.effects.includes(effect.name)) return c;
            return { ...c, effects: inGroups.has(c.id) ? [...c.effects, effect.name] : c.effects.filter((n) => n !== effect.name) };
          });
          if (collections.some((c, i) => c !== lists.collections[i])) {
            await this.ask("save_collections", { entry_id: light.entry_id, collections });
          }
          return { ...lists, collections };
        }, () => {
          light.own = given ? light.own.map((e) => (e.id === effect.id ? effect : e)) : [...light.own, effect];
        });
        // Ready to turn on, unless it is what the lights show already.
        if (!dialog.isConnected && this.nowPlaying() !== effect.name) this.pick(effect.name);
      },
    },
    el("h2", {}, given ? "Change basic animation" : "New basic animation"), name, unnamed,
    el("div", { class: "part effect-view" }, view.box),
    given ? null : el("h3", {}, "Start from"),
    given ? null : el("div", { class: "chips" }, ...Object.entries(STARTS).map(([label, start]) => el("button", {
      type: "button",
      onclick: () => {
        Object.assign(effect, { width: 3, gap: 0, speed: 5, direction: "forward", soft: false, sparkle: 0 }, start, { colors: start.colors.map(rgb) });
        pickColor(0);
        listKinds();
        listSettings();
        draw();
      },
    }, label))),
    el("h3", {}, "Colors"), colorRow,
    el("div", { class: "colors small part" }, wheel.root, presets),
    el("h3", {}, "Movement"), kindBox, settings,
    light.collections.length ? el("h3", {}, "Effect groups") : null,
    light.collections.length ? el("div", { class: "chips choice" }, ...light.collections.map((c) => el("button", {
      type: "button", "aria-pressed": String(inGroups.has(c.id)),
      onclick: (ev) => {
        inGroups[inGroups.has(c.id) ? "delete" : "add"](c.id);
        ev.target.setAttribute("aria-pressed", String(inGroups.has(c.id)));
      },
    }, c.name))) : null,
    problem,
    el("div", { class: "row actions" },
      given ? el("button", {
        type: "button",
        onclick: () => finish(() => this.ask("delete_effect", { entry_id: light.entry_id, effect_id: effect.id }), () => {
          light.own = light.own.filter((e) => e.id !== effect.id);
          this.picked = null;
        }),
      }, "Delete") : null,
      el("span", { class: "grow" }),
      el("button", { type: "button", onclick: () => dialog.close() }, "Cancel"), save));
    const dialog = this.openDialog("Animation", () => { clearTimeout(wait); player.stop(); }, form);
    pickColor(0);
    listKinds();
    listSettings();
    draw();
  }

  listEffects() {
    const admin = this._hass.user?.is_admin;
    const find = this.search.value.trim().toLowerCase();
    const all = this.effectTabs();
    this.listAnimations();
    const tabs = all.filter((t) => !HOME_ELSEWHERE.includes(t.id) && !this.light.hidden_tabs.includes(t.id) && (t.effects.length || t.group));
    // A search looks everywhere, whichever tab is open.
    const open = find ? null : tabs.find((t) => t.id === this.effectTab) ?? tabs[0];
    const shown = open ? open.effects
      : [...new Set(all.flatMap((t) => t.effects))].filter((n) => n.toLowerCase().includes(find));
    const scroll = this.tabs.scrollLeft;
    this.tabs.replaceChildren(...[
      ...tabs.map((t) => el("button", {
        "aria-pressed": String(t === open),
        onclick: (ev) => {
          this.effectTab = t.id;
          this.search.value = "";
          this.listEffects();
          this.tabs.querySelector("[aria-pressed=true]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
        },
      }, t.name)),
      admin ? el("button", { class: "new", onclick: () => this.editCollection() }, "+ Group") : null,
    ].filter(Boolean));
    this.tabs.scrollLeft = scroll;
    this.effects.replaceChildren(...[
      ...shown.map((n) => this.chip(n)),
      admin && open?.group ? el("button", { class: "new", onclick: () => this.editCollection(open.group) }, "Edit group") : null,
      admin && open && open.id !== "favorites" ? el("button", { class: "new", onclick: () => this.removeTab(open) }, "Remove tab") : null,
    ].filter(Boolean));
    const notes = [];
    if (find && !shown.length) notes.push("Nothing matches.");
    if (open?.group && !shown.length) notes.push("This group is still empty.");
    if (!this.light.scenes.length) notes.push("The scene list hasn't been downloaded yet. Reload this page in a minute.");
    this.effectNote.textContent = notes.join(" ");
    this.effectNote.hidden = !notes.length;
  }

  /** What is played from here, bulb by bulb, so it also works on a part of the house. */
  listAnimations() {
    const { own } = this.light;
    const names = own.map((e) => e.name);
    const timed = own.filter((e) => e.kind === "timeline").map((e) => e.name);
    const basic = [...names.filter((n) => !timed.includes(n)), ...this.light.animations.filter((n) => !names.includes(n))];
    const admin = this._hass.user?.is_admin;
    const section = (title, list, make, about) => [
      el("div", { class: "row" }, el("h3", { class: "grow" }, title), admin ? el("button", { "aria-label": `Make your own ${title.toLowerCase()} animation`, onclick: make }, "Make your own") : null),
      about ? el("p", { class: "muted" }, about) : null,
      el("div", { class: "chips" }, ...list.map((n) => this.chip(n))),
    ];
    this.animations.replaceChildren(...[
      ...section("Basic", basic, () => this.editEffect()),
      ...section("Advanced", timed, () => this.editTimed(), timed.length ? null : "Set what every bulb does and exactly when, step by step."),
    ].filter(Boolean));
  }

  /** A group is deleted; any other tab is hidden and can be brought back. */
  async removeTab(tab) {
    const { light } = this;
    if (tab.group && !window.confirm(`Delete the group “${tab.name}”? Its effects are kept.`)) return;
    try {
      if (tab.group) {
        const collections = light.collections.filter((c) => c.id !== tab.group.id);
        await this.ask("save_collections", { entry_id: light.entry_id, collections });
        light.collections = collections;
      } else {
        await this.saveTabs([...light.hidden_tabs, tab.id]);
        this.say(`${tab.name} is removed. Bring it back with + Group.`);
      }
      this.effectTab = null;
      this.listEffects();
    } catch (err) {
      this.say(err.message);
    }
  }

  async saveTabs(hidden) {
    await this.ask("save_tabs", { entry_id: this.light.entry_id, hidden });
    this.light.hidden_tabs = hidden;
  }

  /** Make a timed animation or change one: steps with their own length, in which any bulbs get
   *  a color or a pattern. */
  editTimed(given = null) {
    const { light } = this;
    const total = light.lights;
    const everyBulb = Array.from({ length: total }, (_, i) => i + 1);
    const plain = (color) => ({ seconds: 1, fade: 0, layers: [{ bulbs: everyBulb, look: { type: "color", rgb: color } }] });
    const design = structuredClone(given ?? { id: newId(), name: "", kind: "timeline", end: "repeat", steps: [plain([255, 0, 0]), plain([255, 255, 255])] });
    const tenths = (v) => Math.round(v * 10) / 10;
    const clock = (v) => `${Math.floor(tenths(v) / 60)}:${(tenths(v) % 60).toFixed(1).padStart(4, "0")}`;
    const length = () => tenths(design.steps.reduce((sum, step) => sum + step.seconds, 0));
    const startOf = (index) => tenths(design.steps.slice(0, index).reduce((sum, step) => sum + step.seconds, 0));
    let current = 0; // the step being changed
    let chosen = new Set(everyBulb); // the bulbs being changed
    let kind = "color";
    let at = 0; // seconds
    let timed = null;
    let timer = null;

    const view = new HouseView("Tap bulbs to pick them for this step");
    view.setHouse(light.house);
    view.root.classList.add("picking");
    const player = new Player(view, (type, data) => this.ask(type, { entry_id: light.entry_id, ...data }));

    // --- playing
    const playing = () => timer !== null;
    const draw = () => {
      if (timed) view.setColors(timed.at(at, total));
      view.setPicked(playing() ? [] : [...chosen]);
      place.value = at;
      placeText.textContent = `${clock(at)} / ${clock(length())}`;
      const step = timed ? timed.stepAt(Math.round(at * 1000)) : current;
      [...steps.children].forEach((node, i) => node.classList.toggle("playing", playing() && i === step));
    };
    const pause = () => {
      clearInterval(timer);
      timer = null;
      play.textContent = "▶ Play";
      draw();
    };
    const start = () => {
      if (at >= length()) at = 0;
      const begun = performance.now() - at * 1000;
      play.textContent = "⏸ Pause";
      timer = setInterval(() => {
        const passed = (performance.now() - begun) / 1000;
        at = design.end === "repeat" ? passed % length() : Math.min(passed, length());
        if (design.end !== "repeat" && passed >= length()) pause();
        else draw();
      }, 50);
      draw();
    };
    const play = el("button", { type: "button", onclick: () => (playing() ? pause() : start()) }, "▶ Play");
    const place = el("input", {
      type: "range", min: 0, step: 0.1, "aria-label": "Time",
      oninput: () => {
        const to = Number(place.value);
        if (playing()) pause();
        at = to;
        const step = design.steps.findIndex((_, i) => startOf(i + 1) > at);
        const now = step < 0 ? design.steps.length - 1 : step;
        if (now !== current) { current = now; list(); }
        draw();
      },
    });
    const placeText = el("span", { class: "muted time" });

    /** After any change: work out the picture again. The newest change wins. */
    let turn = 0;
    const changed = async () => {
      const mine = ++turn;
      const ready = await player.timed(structuredClone(design));
      if (mine !== turn) return;
      timed = ready;
      place.max = length();
      at = Math.min(at, length());
      draw();
    };
    /** Look at a step as it is once it has faded in. */
    const open = (index) => {
      current = Math.max(0, Math.min(index, design.steps.length - 1));
      if (playing()) pause();
      const step = design.steps[current];
      at = tenths(startOf(current) + Math.min(step.fade, step.seconds - 0.1));
      list();
      draw();
    };

    // --- the steps
    const steps = fadeEnds(el("div", { class: "steps", role: "group", "aria-label": "Steps" }));
    const stepBox = el("div");
    const lookColors = (look) => (look.type === "pattern" ? look.design.colors.map(toHex) : look.type === "color" ? [toHex(look.rgb)] : ["000000"]);
    const number = (label, value, props, onset) => el("label", { class: "field" }, label, el("input", {
      type: "number", step: 0.1, value, "aria-label": `${label}, in seconds`, ...props,
      onchange: (ev) => {
        const v = Number(ev.target.value);
        if (ev.target.value !== "" && Number.isFinite(v)) onset(tenths(Math.min(3600, Math.max(props.min, v))));
        open(current);
        changed();
      },
    }), "s");
    const swap = (by) => {
      const [step] = design.steps.splice(current, 1);
      design.steps.splice(current + by, 0, step);
      open(current + by);
      changed();
    };
    /** Layers that can still be seen, with the bulbs on which they are. */
    const visible = (layers) => {
      const covered = new Set();
      const found = [];
      for (const layer of [...layers].reverse()) {
        const bulbs = layer.bulbs.filter((b) => !covered.has(b));
        for (const b of layer.bulbs) covered.add(b);
        if (bulbs.length) found.unshift({ layer, bulbs });
      }
      return found;
    };
    const nameOf = (bulbs) => {
      if (bulbs.length === total) return "Whole house";
      const text = String([...bulbs].sort((a, b) => a - b));
      const part = this.parts.find((p) => String(p.bulbs) === text);
      return part?.name ?? `${bulbs.length === 1 ? "Bulb" : "Bulbs"} ${rangesText(bulbs)}`;
    };
    const lookName = (look) => {
      if (look.type === "off") return "Off";
      if (look.type === "pattern") return look.design.name;
      const hex = toHex(look.rgb);
      return SWATCHES.find(([, known]) => known === hex)?.[0] ?? `#${hex}`;
    };
    /** Give the picked bulbs a look in this step; the others keep theirs. */
    const apply = (look, bulbs = chosen) => {
      if (!bulbs.size) return fail("Pick some bulbs first.");
      fail("");
      const step = design.steps[current];
      const same = (other) => look.type === "color" && other.type === "color" && toHex(other.rgb) === toHex(look.rgb);
      let mine = [...bulbs];
      const rest = [];
      for (const layer of step.layers) {
        // A pattern keeps its full length and runs on behind what covers it.
        if (layer.look.type === "pattern") rest.push(layer);
        else if (same(layer.look)) mine.push(...layer.bulbs);
        else rest.push({ ...layer, bulbs: layer.bulbs.filter((b) => !bulbs.has(b)) });
      }
      mine = [...new Set(mine)].sort((a, b) => a - b);
      const kept = rest.filter((layer) => layer.bulbs.length);
      const hides = look.type !== "off" || kept.some((layer) => layer.look.type === "pattern" && layer.bulbs.some((b) => bulbs.has(b)));
      step.layers = visible(hides ? [...kept, { bulbs: mine, look }] : kept).map(({ layer }) => layer);
      if (playing()) pause();
      at = Math.max(at, tenths(startOf(current) + Math.min(step.fade, step.seconds - 0.1)));
      list();
      return changed();
    };
    const list = () => {
      const scroll = steps.scrollLeft;
      steps.replaceChildren(...design.steps.map((step, i) => {
        const colors = [...new Set(visible(step.layers).flatMap(({ layer }) => lookColors(layer.look)))].slice(0, 6);
        const node = sample(colors.length ? colors : ["000000"]);
        return el("button", {
          type: "button", "aria-pressed": String(i === current), "aria-label": `Step ${i + 1}, ${step.seconds} seconds`,
          style: `flex-grow:${step.seconds}`, onclick: () => open(i),
        }, node, el("span", {}, `${i + 1}`), el("span", { class: "muted" }, `${step.seconds} s`));
      }));
      steps.scrollLeft = scroll;
      steps.children[current].scrollIntoView({ block: "nearest", inline: "nearest" });
      const step = design.steps[current];
      stepBox.replaceChildren(...[
        el("h3", {}, `Step ${current + 1}: ${clock(startOf(current))} to ${clock(startOf(current + 1))}`),
        el("div", { class: "row" },
          current ? number("Starts at", startOf(current), { min: tenths(startOf(current - 1) + 0.1) }, (v) => { design.steps[current - 1].seconds = tenths(v - startOf(current - 1)); }) : null,
          number("Lasts", step.seconds, { min: 0.1 }, (v) => { step.seconds = v; step.fade = Math.min(step.fade, v); }),
          number("Fades in over", step.fade, { min: 0 }, (v) => { step.fade = Math.min(v, step.seconds); })),
        el("div", { class: "row part" },
          el("button", {
            type: "button", disabled: design.steps.length >= 200,
            onclick: () => { design.steps.splice(current + 1, 0, structuredClone(step)); open(current + 1); changed(); },
          }, "+ Add step"),
          design.steps.length > 1 ? el("button", { type: "button", "aria-label": "Move this step earlier", disabled: !current, onclick: () => swap(-1) }, "←") : null,
          design.steps.length > 1 ? el("button", { type: "button", "aria-label": "Move this step later", disabled: current === design.steps.length - 1, onclick: () => swap(1) }, "→") : null,
          design.steps.length > 1 ? el("button", { type: "button", onclick: () => { design.steps.splice(current, 1); open(current); changed(); } }, "Delete step") : null),
        el("h3", {}, "In this step"),
        el("ul", { class: "list" }, ...visible(step.layers).map(({ layer, bulbs }) => el("li", {}, sample(lookColors(layer.look)),
          el("button", {
            type: "button", class: "grow pickrow", title: "Pick these bulbs", onclick: () => { kind = layer.look.type === "pattern" ? "pattern" : "color"; pick(bulbs); listLooks(); },
          }, el("strong", {}, nameOf(bulbs)), el("div", { class: "muted" }, lookName(layer.look))),
          layer.look.type === "off" ? null : el("button", { type: "button", "aria-label": `Turn off ${nameOf(bulbs)}`, onclick: () => apply({ type: "off" }, new Set(bulbs)) }, "✕")))),
        step.layers.length ? null : el("p", { class: "muted" }, "Everything is off."),
      ].filter(Boolean));
    };

    // --- what to change in a step
    const bar = fadeEnds(el("div", { class: "strip choice", role: "group", "aria-label": "Bulbs to change" }));
    const ranges = el("input", {
      type: "text", class: "ranges", placeholder: "1-8, 12", "aria-label": "Bulbs",
      onchange: () => pick(parseRanges(ranges.value, total)),
    });
    const pick = (bulbs) => {
      chosen = new Set(bulbs);
      if (playing()) pause();
      const text = String([...chosen].sort((a, b) => a - b));
      ranges.value = rangesText(chosen);
      for (const node of bar.children) node.setAttribute("aria-pressed", String(node.dataset.bulbs === text));
      const under = chosen.size && design.steps[current].layers.findLast((l) => l.look.type === "color" && l.bulbs.includes([...chosen][0]));
      if (under) wheel.set(...toHs(under.look.rgb));
      draw();
    };
    for (const [label, bulbs] of [["Whole house", everyBulb], ...this.parts.filter((p) => p.bulbs.length).map((p) => [p.name, p.bulbs])]) {
      const button = el("button", { type: "button", onclick: () => pick(bulbs) }, label);
      button.dataset.bulbs = String(bulbs);
      bar.append(button);
    }
    let adding = true;
    view.onBulb((bulb, isFirst) => {
      // The first tap starts a selection of its own, instead of taking one bulb out of all.
      const next = chosen.size === total && isFirst ? new Set() : new Set(chosen);
      if (isFirst) adding = !next.has(bulb);
      next[adding ? "add" : "delete"](bulb);
      pick(next);
    });
    const wheel = new ColorWheel((color) => apply({ type: "color", rgb: color }));
    const lookBox = el("div");
    const patterns = [
      ...light.own.filter((e) => e.kind !== "timeline"),
      ...Object.entries(BUILT_IN).map(([label, more]) => ({ id: "built-in", name: label, width: 3, gap: 0, speed: 5, direction: "forward", soft: false, sparkle: 0, ...more })),
    ];
    const listLooks = () => lookBox.replaceChildren(
      choice("What they do", [["color", "Color"], ["pattern", "Pattern"], ["off", "Off"]], kind, (id) => {
        kind = id;
        if (id === "off") apply({ type: "off" });
        listLooks();
      }),
      kind === "color" ? el("div", { class: "colors small" }, wheel.root,
        this.swatchGrid((hex) => { wheel.set(...toHs(rgb(hex))); apply({ type: "color", rgb: rgb(hex) }); }))
        : kind === "pattern" ? el("div", { class: "part" },
          el("div", { class: "chips" }, ...patterns.map((pattern) => el("button", { type: "button", onclick: () => apply({ type: "pattern", design: structuredClone(pattern) }) }, pattern.name))),
          el("p", { class: "muted under-chips" }, "These are your basic animations. The step gets a copy, so changing one later doesn't change this step."))
          : el("p", { class: "muted under-chips" }, "The picked bulbs are off in this step."));

    // --- saving
    const problem = el("p", { class: "problem", role: "alert", hidden: true });
    const fail = (text) => { problem.textContent = text; problem.hidden = !text; };
    const name = el("input", {
      type: "text", maxLength: 60, value: design.name, "aria-label": "Name", "aria-required": "true", placeholder: "Name, for example: Porch show",
      oninput: () => name.setAttribute("aria-invalid", "false"),
    });
    const save = el("button", { class: "main" }, "Save");
    const finish = async (request, done) => {
      save.disabled = true;
      try {
        await this.keepOwn(request, done);
        dialog.close();
        this.build();
      } catch (err) {
        fail(err.message);
      }
      save.disabled = false;
    };
    const form = el("form", {
      onsubmit: async (ev) => {
        ev.preventDefault();
        design.name = name.value.trim();
        if (!design.name) {
          name.setAttribute("aria-invalid", "true");
          fail("Give the animation a name.");
          name.focus({ preventScroll: true });
          dialog.scrollTop = 0;
          return;
        }
        await finish(() => this.ask("save_effect", { entry_id: light.entry_id, effect: design }), () => {
          light.own = given ? light.own.map((e) => (e.id === design.id ? design : e)) : [...light.own, design];
        });
        if (!dialog.isConnected && this.nowPlaying() !== design.name) this.pick(design.name);
      },
    },
    el("h2", {}, given ? "Change advanced animation" : "New advanced animation"), name,
    el("div", { class: "part effect-view" }, view.box,
      el("div", { class: "row transport" }, play, el("div", { class: "grow" }, place), placeText)),
    steps, stepBox,
    el("h3", {}, "Change bulbs in this step"),
    el("p", { class: "muted" }, "Pick a part, tap bulbs in the picture, or type their numbers. Then choose what they do."),
    bar, el("div", { class: "part" }, el("label", { class: "field" }, "Bulbs", ranges)), el("div", { class: "part" }, lookBox),
    el("h3", {}, "After the last step"),
    choice("After the last step", [["repeat", "Repeat"], ["hold", "Stay on the last step"], ["off", "Go dark"]], design.end, (id) => { design.end = id; changed(); }),
    problem,
    el("div", { class: "row actions" },
      given ? el("button", {
        type: "button",
        onclick: () => finish(() => this.ask("delete_effect", { entry_id: light.entry_id, effect_id: design.id }), () => {
          light.own = light.own.filter((e) => e.id !== design.id);
          this.picked = null;
        }),
      }, "Delete") : null,
      el("span", { class: "grow" }),
      el("button", { type: "button", onclick: () => dialog.close() }, "Cancel"), save));
    const dialog = this.openDialog("Advanced animation", () => { clearInterval(timer); player.stop(); }, form);
    dialog.classList.add("wide");
    listLooks();
    open(0);
    pick(everyBulb);
    changed();
  }

  /** Put effects together under a name of your own. */
  editCollection(given = null) {
    const { light } = this;
    const group = structuredClone(given ?? { id: newId(), name: "", effects: [], card: true });
    const name = el("input", { type: "text", maxLength: 40, value: group.name, "aria-label": "Name", placeholder: "Name, for example: Game day" });
    const find = el("input", { type: "search", placeholder: "Find an effect", "aria-label": "Find an effect", oninput: () => list() });
    const chosen = el("div", { class: "chips" });
    const others = fadeEnds(el("div", { class: "chips picklist" }));
    const all = [...light.animations, ...light.scenes];
    const toggle = (n) => {
      group.effects = group.effects.includes(n) ? group.effects.filter((other) => other !== n) : [...group.effects, n];
      list();
    };
    const list = () => {
      chosen.replaceChildren(...(group.effects.length
        ? group.effects.map((n) => el("button", { type: "button", "aria-pressed": "true", "aria-label": `Take out ${n}`, onclick: () => toggle(n) }, `${n} ✕`))
        : [el("span", { class: "muted" }, "Tap effects below to add them.")]));
      const text = find.value.trim().toLowerCase();
      others.replaceChildren(...all.filter((n) => !group.effects.includes(n) && n.toLowerCase().includes(text))
        .map((n) => el("button", { type: "button", onclick: () => toggle(n) }, n)));
    };
    const problem = el("p", { class: "problem", role: "alert", hidden: true });
    const save = el("button", { class: "main" }, "Save");
    const store = async (collections, tab) => {
      save.disabled = true;
      try {
        await this.ask("save_collections", { entry_id: light.entry_id, collections });
        light.collections = collections;
        this.effectTab = tab;
        dialog.close();
        this.listEffects();
      } catch (err) {
        problem.textContent = err.message;
        problem.hidden = false;
      }
      save.disabled = false;
    };
    const rest = light.collections.filter((c) => c.id !== group.id);
    const removed = given ? [] : this.effectTabs().filter((t) => !HOME_ELSEWHERE.includes(t.id) && light.hidden_tabs.includes(t.id) && t.effects.length);
    const bringBack = async (tab) => {
      try {
        await this.saveTabs(light.hidden_tabs.filter((id) => id !== tab.id));
        this.effectTab = tab.id;
        dialog.close();
        this.listEffects();
      } catch (err) {
        problem.textContent = err.message;
        problem.hidden = false;
      }
    };
    const form = el("form", {
      onsubmit: (ev) => {
        ev.preventDefault();
        group.name = name.value.trim();
        problem.textContent = "Give the group a name.";
        problem.hidden = Boolean(group.name);
        if (!group.name) return;
        store(given ? light.collections.map((c) => (c.id === group.id ? group : c)) : [...rest, group], `group:${group.id}`);
      },
    },
    el("h2", {}, given ? "Edit effect group" : "New effect group"), name,
    el("label", { class: "row check part" }, el("input", {
      type: "checkbox", checked: group.card, onchange: (ev) => { group.card = ev.target.checked; },
    }), "Show on the dashboard card"),
    el("h3", {}, "In this group"), el("div", { class: "choice" }, chosen),
    el("div", { class: "part" }, find), others,
    removed.length ? el("h3", {}, "Or bring back a removed tab") : null,
    removed.length ? el("div", { class: "chips" }, ...removed.map((t) => el("button", { type: "button", onclick: () => bringBack(t) }, t.name))) : null,
    problem,
    el("div", { class: "row actions" },
      given ? el("button", { type: "button", onclick: () => store(rest, null) }, "Delete group") : null,
      el("span", { class: "grow" }),
      el("button", { type: "button", onclick: () => dialog.close() }, "Cancel"), save));
    const dialog = this.openDialog("Effect group", () => {}, form);
    list();
  }

  async star(name) {
    const old = this.light.favorites;
    this.light.favorites = old.includes(name) ? old.filter((n) => n !== name) : [...old, name];
    this.listEffects();
    try {
      await this.ask("save_favorites", { entry_id: this.light.entry_id, favorites: this.light.favorites });
    } catch (err) {
      this.light.favorites = old;
      this.listEffects();
      this.say(err.message);
    }
  }

  async pick(name) {
    this.endPreview();
    this.picked = name;
    this.go.onclick = async () => {
      this.go.disabled = true;
      const worked = await (this.scope ? this.paint({ type: "effect", effect: name }) : this.turn(true, { effect: name }));
      this.go.disabled = false;
      if (worked) this.endPreview();
      this.update();
    };
    this.drawable = true;
    this.update();
    const look = { type: "effect", effect: name };
    const bulbs = this.chosen;
    if (bulbs && !bulbs.length) {
      this.picked = null;
      this.update();
      return this.say("Pick some bulbs first.");
    }
    // Under a part, the rest goes on as it is. A Govee scene can't.
    const now = { colors: () => (this.live?.scene ? [] : this.live?.bulbs ?? []) };
    const layers = bulbs ? [now, { bulbs, look }] : [{ bulbs: null, look }];
    this.player.play(layers).then((worked) => {
      if (worked || this.picked !== name) return;
      this.drawable = false;
      this.update();
      this.showLive();
    });
    this.view.root.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  endPreview() {
    this.picked = null;
    this.showLive();
  }

  update() {
    if (!this.power || this.tab !== "home") return;
    this.syncBasics();
    if (this.nowPlaying() === "On" && !this.scope) this.wheel.follow(this.state.attributes.hs_color);
    this.listEffects();
    this.go.hidden = this.cancel.hidden = !this.picked;
    const line = (title, text) => this.status.replaceChildren(
      el("strong", {}, title), text ? el("div", { class: "muted" }, text) : "");
    const about = "The colors are Govee's; the movement is an estimate.";
    if (this.picked && this.drawable) {
      line(`Preview: ${this.picked}`, this.light.scenes.includes(this.picked)
        ? `Your lights haven't changed yet. ${about}` : "Your lights haven't changed yet.");
    } else if (this.picked) {
      line(this.picked, "This scene can't be drawn. The picture still shows your lights now.");
    } else {
      line(`Now: ${this.nowPlaying()}`, this.live?.scene
        ? (this.scope ? "A Govee effect stops when you change a part, and the rest goes dark." : about) : "");
    }
  }

  showLive() {
    if (!this.view || !this.live || (this.picked && this.drawable) || this.tab !== "home") return;
    this.drawLive();
    if (this.power) this.syncBasics();
    if (this.live.mixed !== this.wasMixed) {
      this.wasMixed = this.live.mixed;
      this.update();
    }
  }

  // --- settings: the house builder ------------------------------------------------------------------

  buildHouse() {
    // Unsaved changes are kept while looking at another tab.
    if (!this.changed) {
      this.draft = { ...this.light.house, pieces: placed(this.light.house.pieces) };
      this.chosenId = null;
    }
    this.makeView("Your house, one color per piece");
    this.view.root.classList.add("building");
    this.view.grab = (ev) => this.grabPiece(ev);
    this.detail = el("div", { class: "row bar detail" });
    this.placed = el("div", { class: "grow" });
    this.pieces = el("ol", { class: "pieces" });
    this.saveButton = el("button", { class: "main", onclick: () => this.saveHouse() }, "Save");
    this.undo = el("button", { onclick: () => { this.changed = false; this.build(); } }, "Undo changes");
    this.check = el("button", { onclick: () => this.showOnLights() });
    this.showing = false;
    this.labelCheck();
    this.main.append(
      el("section", { class: "stage" },
        this.view.box, this.detail,
        el("div", { class: "row bar" }, this.placed, this.undo, this.check, this.saveButton)),
      el("section", {}, el("h2", {}, "Add a piece"),
        el("p", { class: "muted" }, "Drag one into the picture. On a straight run it becomes part of that run; anywhere else it stands on its own, such as a second peak above another. Tapping one adds it too."),
        el("div", { class: "chips palette" }, ...Object.keys(PIECES).map((type) => this.paletteChip(type))),
        el("p", { class: "muted under-chips" }, "Show on my lights colors each piece on the real lights as it is here, so you can see which bulbs belong to it.")),
      el("section", {}, el("h2", {}, "Drawing"),
        choice("Drawing", [["flat", "Flat"], ["3d", "3D"]], this.draft.view ?? "flat", (id) => {
          this.draft.view = id;
          this.edited();
          this.listPieces();
          this.listTemplates();
        }),
        el("p", { class: "muted under-chips" }, "Flat shows everything side by side. 3D goes around corners: drag the picture sideways to walk around the house."),
        el("h3", {}, "Start from a shape"),
        el("p", { class: "muted" }, "This replaces the pieces below. Bulbs are shared out, then you can adjust them. Groups and calendar rules lose pieces that the new shape doesn't have."),
        this.templates = el("div", { class: "chips" })),
      this.joinedBox(),
      this.linksBox(),
      el("details", { class: "box", open: this.listOpen ?? false, ontoggle: (ev) => { this.listOpen = ev.target.open; } },
        el("summary", {}, "All pieces, in order from bulb 1"),
        el("p", { class: "muted under-chips" }, "Exact numbers for every piece. Drag one by its dots to change the order the string runs in."),
        el("label", { class: "row check" }, el("input", {
          type: "checkbox", checked: this.draft.from_right,
          onchange: (ev) => { this.draft.from_right = ev.target.checked; this.edited(); },
        }), "Bulb 1 is on the right, seen from the street"),
        this.pieces),
      this.groupBox = el("section"),
    );
    this.listTemplates();
    this.listPieces();
    this.listGroups();
  }

  get solid() { return this.draft.view === "3d"; }

  /** What is shared with Home Assistant's own calendars. */
  linksBox() {
    const { light } = this;
    if (light.joined_to) return ""; // the calendar of the whole house decides
    const toggle = (key, label, text) => el("div", { class: "part" },
      el("label", { class: "row check" }, el("input", {
        type: "checkbox", checked: light.links[key],
        onchange: async ({ target: box }) => {
          const links = { ...light.links, [key]: box.checked };
          box.disabled = true;
          try {
            await this.ask("save_links", { entry_id: light.entry_id, ...links });
            light.links = links;
            this.plan = null;
          } catch (err) {
            box.checked = light.links[key];
            this.say(err.message);
          }
          box.disabled = false;
        },
      }), el("strong", { class: "grow" }, label)), el("p", { class: "muted last" }, text));
    return el("section", {}, el("h2", {}, "Home Assistant's calendars"),
      toggle("show", "Show the light schedule in Home Assistant's Calendar", "Adds a calendar with what your rules come down to. You still change it here."),
      toggle("events", "Let calendar events control the lights", "Then a rule can follow events, such as every event with “Seahawks” in its title. Turned off, those rules are kept but do nothing."));
  }

  /** Home Assistant's calendars that a rule can follow: [entity, name]. */
  get calendars() {
    const { states, entities } = this._hass;
    return Object.keys(states).filter((id) => id.startsWith("calendar.") && entities?.[id]?.platform !== "govee_eaves")
      .map((id) => [id, states[id].attributes.friendly_name ?? id]).sort((a, b) => a[1].localeCompare(b[1]));
  }

  /** Other controllers whose string is on the same house. */
  joinedBox() {
    const { light } = this;
    const main = this.lights.find((l) => l.entry_id === light.joined_to);
    const others = this.lights.filter((l) => l !== light);
    const box = el("section", {}, el("h2", {}, "Lights on this house"));
    if (!others.length) {
      box.append(el("p", { class: "muted last" }, "Is there another string with its own controller? Add it under Settings → Devices & services → Govee Eave Lights first. Then you can join it here."));
      return box;
    }
    const join = async (other, on, button) => {
      if (this.changed) return this.say("Save or undo your changes to the house first.");
      if (!on && !window.confirm(`Take ${other.name} out of this house? Its pieces here are removed.`)) return undefined;
      button.disabled = true;
      try {
        await this.stopShowing();
        await this.ask("save_joined", { entry_id: light.entry_id, other: other.entry_id, join: on });
        this.unsubscribe();
        this.started = false;
        this.plan = this.scope = null;
        await this.start();
        this.say(on ? `${other.name} is part of this house now. Drag its pieces where they belong.` : `${other.name} is on its own again.`);
      } catch (err) {
        button.disabled = false;
        this.say(err.message);
      }
      return undefined;
    };
    if (main) {
      box.append(el("p", { class: "muted last" }, `These lights are part of ${main.name}, and are controlled and scheduled there. Pick ${main.name} at the top to change that.`));
      return box;
    }
    box.append(
      el("p", { class: "muted" }, "Join another set of lights to show and control everything as one house. Bulbs count on from one string to the next, whatever their lengths. The calendar of these lights then runs both."),
      el("ul", { class: "list" }, ...others.map((other) => {
        const on = light.joined.includes(other.entry_id);
        const elsewhere = !on && (other.joined_to || other.joined.length);
        const button = el("button", { disabled: Boolean(elsewhere) || !other.lights, onclick: () => join(other, !on, button) }, on ? "Take out" : "Join");
        return el("li", {}, el("div", { class: "grow" }, el("strong", {}, other.name), el("div", { class: "muted" },
          !other.lights ? "Set its number of bulbs first" : elsewhere ? "Already joined to other lights" : `${other.own_lights} bulbs`)), button);
      })));
    return box;
  }

  // Dragging in the picture ...........................................................

  /** The pieces after a change, with everything redrawn. */
  setPieces(pieces, chosenId = this.chosenId) {
    this.draft.pieces = pieces;
    joinEnds(this.draft);
    this.chosenId = chosenId;
    this.edited();
    this.listPieces();
  }

  get chosenIndex() { return this.draft.pieces.findIndex((p) => p.id === this.chosenId); }

  /** Where piece i starts, as the `at` that keeps it there. */
  spotOf(i) {
    const space = layout3d(this.draft).starts[i];
    if (this.solid) return space;
    const { right, up } = layout(this.draft).starts[i];
    return { ...space, right, up };
  }

  grabPiece(ev) {
    if (ev.button || this.drag) return Boolean(this.drag);
    const push = this.view.onArrow(ev);
    const hit = push ? { index: this.chosenIndex } : this.view.pieceAt(ev);
    if (!hit) {
      this.chosenId = null;
      this.view.setChosen(-1);
      this.drawDetail();
      return false;
    }
    const piece = this.draft.pieces[hit.index];
    this.chosenId = piece.id;
    this.view.setChosen(hit.index);
    this.drawDetail();
    const { root } = this.view;
    root.setPointerCapture(ev.pointerId);
    const from = this.view.pointer(ev);
    this.drag = { index: hit.index, base: structuredClone(this.draft.pieces), at: [ev.clientX, ev.clientY] };
    const drag = this.drag;
    const onmove = (e) => {
      if (e.pointerId !== ev.pointerId) return;
      if (!drag.moving && Math.hypot(e.clientX - drag.at[0], e.clientY - drag.at[1]) < 6) return;
      drag.moving = true;
      this.view.hold = true;
      const to = this.view.pointer(e);
      const by = [to[0] - from[0], to[1] - from[1]];
      if (push) this.movePiece(drag, this.view.pushBy(by, this.draft.from_right), "push");
      else this.movePiece(drag, this.view.moveBy(by, this.draft.from_right));
    };
    const finish = (e) => {
      if (e.pointerId !== ev.pointerId) return;
      root.removeEventListener("pointermove", onmove);
      for (const name of ["pointerup", "pointercancel"]) root.removeEventListener(name, finish);
      this.drag = null;
      this.view.hold = false;
      if (drag.moving) this.setPieces(e.type === "pointerup" ? this.draft.pieces : drag.base);
    };
    root.addEventListener("pointermove", onmove);
    for (const name of ["pointerup", "pointercancel"]) root.addEventListener(name, finish);
    return true;
  }

  /** Along a straight run a piece slides, taking bulbs from one side for the other. Pulled away
   *  from it, it comes loose and everything else stays where it is. `how` is "push" with the
   *  arrows and "step" with the buttons, which go exactly as far as they say. */
  movePiece({ index, base }, by, how = "drag") {
    const pieces = structuredClone(base);
    this.draft.pieces = pieces;
    const piece = pieces[index];
    const [before, after] = [pieces[index - 1], pieces[index + 1]];
    const run = (p) => p?.type === "straight" && !p.dark;
    if (how === "drag" && !piece.at && run(before) && run(after) && !after.at && Math.abs(by.up) < 4) {
      const { heading } = (this.solid ? layout3d : layout)(this.draft).starts[index];
      const h = (heading * Math.PI) / 180;
      const steps = Math.max(-before.bulbs, Math.min(after.bulbs, Math.round(by.right * Math.cos(h) + by.back * Math.sin(h))));
      before.bulbs += steps;
      after.bulbs -= steps;
    } else {
      const next = pieces.findIndex((p, i) => i > index && p.type !== "string");
      const stay = next > 0 && !pieces[next].at ? this.spotOf(next) : null;
      const start = this.spotOf(index);
      for (const key of ["right", "up", "back"]) start[key] += by[key];
      piece.at = start;
      if (stay) pieces[next].at = stay;
      if (how === "push") this.snapDepth(index, by);
      else if (how === "drag") this.snap(index);
      for (const p of [piece, pieces[next]]) {
        if (p?.at) for (const key of ["right", "up", "back"]) p.at[key] = Math.round(p.at[key] * 100) / 100;
      }
    }
    this.edited();
  }

  /** Ends that nearly touch are put together; otherwise line up with the middle or height of another. */
  snap(index) {
    const { starts, ends } = (this.solid ? layout3d : layout)(this.draft);
    const { at } = this.draft.pieces[index];
    const near = Math.max(1.2, this.view.root.viewBox.baseVal.width / 50);
    const keys = this.solid ? ["right", "up", "back"] : ["right", "up"];
    let best = null;
    const others = starts.map((s, i) => [s, ends[i]]).filter((_, i) => i !== index && this.view.lines[i]?.length > 1);
    for (const mine of [starts[index], ends[index]]) {
      for (const other of others.flat()) {
        const size = Math.hypot(...keys.map((key) => other[key] - mine[key]));
        if (size < (best?.size ?? near)) best = { size, by: keys.map((key) => other[key] - mine[key]) };
      }
    }
    if (best) {
      keys.forEach((key, i) => { at[key] += best.by[i]; });
      return;
    }
    if (this.solid && this.snapSeen(index)) return;
    const middle = ([s, e], key) => (s[key] + e[key]) / 2;
    const mine = [starts[index], ends[index]];
    for (const key of keys) {
      const found = others.map((other) => middle(other, key) - middle(mine, key)).sort((a, b) => Math.abs(a) - Math.abs(b))[0];
      if (Math.abs(found) < near * 0.7) at[key] += found;
    }
  }

  /** Every end and top of the pieces, as [right, up, back]. */
  corners() {
    const side = this.draft.from_right ? -1 : 1;
    return layout3d(this.draft).runs.map((run) => (run.length > 1 ? run.map(([x, y, z]) => [side * x, y, -z]) : []));
  }

  /** An end that touches another piece in the picture goes to that piece, also when it is further
   *  back or nearer. */
  snapSeen(index) {
    const { at } = this.draft.pieces[index];
    const side = this.draft.from_right ? -1 : 1;
    const seen = ([right, up, back]) => this.view.project([side * right, up, -back]);
    const corners = this.corners();
    const mine = corners[index];
    const reach = Math.max(1.2, this.view.root.viewBox.baseVal.width / 40);
    let best = null;
    for (const from of [mine[0], mine[mine.length - 1]]) {
      const [x, y] = seen(from);
      for (const to of corners.filter((_, i) => i !== index).flat()) {
        const [tx, ty] = seen(to);
        const size = Math.hypot(tx - x, ty - y);
        if (size > reach) continue;
        // Of two that look the same, the one that is really closer.
        const score = size + Math.hypot(...to.map((v, i) => v - from[i])) * 0.02;
        if (score < (best?.score ?? Infinity)) best = { score, by: to.map((v, i) => v - from[i]) };
      }
    }
    if (!best) return false;
    ["right", "up", "back"].forEach((key, i) => { at[key] += best.by[i]; });
    return true;
  }

  /** While pushing back or pulling forward, stop where another piece begins, ends or has its top. */
  snapDepth(index, by) {
    const { at } = this.draft.pieces[index];
    const [key, k] = Math.abs(by.back) >= Math.abs(by.right) ? ["back", 2] : ["right", 0];
    const corners = this.corners();
    const mine = corners[index];
    const near = Math.max(0.8, this.view.root.viewBox.baseVal.width / 80);
    const gaps = corners.filter((_, i) => i !== index).flat().flatMap((to) => [mine[0], mine[mine.length - 1]].map((from) => to[k] - from[k]));
    const best = gaps.sort((a, b) => Math.abs(a) - Math.abs(b))[0];
    if (Math.abs(best) < near) at[key] += best;
  }

  /** One bulb spacing further from the street, or closer to it. */
  stepBack(by) {
    const index = this.chosenIndex;
    this.movePiece({ index, base: this.draft.pieces }, { right: 0, up: 0, back: by }, "step");
    this.setPieces(this.draft.pieces);
  }

  paletteChip(type) {
    let drag = null;
    const stop = () => {
      drag?.ghost?.remove();
      drag = null;
      this.view.setChosen(this.chosenIndex);
    };
    const inPicture = (ev) => {
      const box = this.view.root.getBoundingClientRect();
      return ev.clientX >= box.left && ev.clientX <= box.right && ev.clientY >= box.top && ev.clientY <= box.bottom;
    };
    const button = el("button", {
      type: "button",
      onpointerdown: (ev) => {
        if (ev.button) return;
        button.setPointerCapture(ev.pointerId);
        drag = { at: [ev.clientX, ev.clientY] };
      },
      onpointermove: (ev) => {
        if (!drag) return;
        if (!drag.ghost) {
          if (Math.hypot(ev.clientX - drag.at[0], ev.clientY - drag.at[1]) < 6) return;
          drag.ghost = el("div", { class: "ghost" }, button.textContent);
          this.main.append(drag.ghost);
        }
        drag.ghost.style.transform = `translate(${ev.clientX}px, ${ev.clientY}px)`;
        this.view.setChosen(inPicture(ev) ? this.runAt(ev)?.index ?? -1 : -1);
      },
      onpointerup: (ev) => {
        const { ghost } = drag ?? {};
        const inside = ghost && inPicture(ev);
        button.dropped = Boolean(ghost); // the click that follows isn't a tap
        stop();
        if (inside) this.dropPiece(type, ev);
      },
      onpointercancel: stop,
      onclick: () => {
        if (!button.dropped) this.addPiece(type);
        button.dropped = false;
      },
    }, `+ ${PIECES[type].short ?? PIECES[type].label}`);
    return button;
  }

  /** The straight run under the pointer, if there is one. */
  runAt(ev) {
    const hit = this.view.pieceAt(ev, 3);
    return hit && this.draft.pieces[hit.index].type === "straight" ? hit : null;
  }

  newPiece(type) { return { id: newId(), type, bulbs: 0, angle: 35, length: 4 }; }

  dropPiece(type, ev) {
    const piece = this.newPiece(type);
    const hit = type === "string" ? null : this.runAt(ev);
    if (hit) return this.setPieces(splitRun(this.draft.pieces, hit.index, hit.share, piece), piece.id);
    if (!PIECES[type].bulbs && type !== "string") return this.say("Drop this on a straight run, or tap it to add it at the end.");
    const line = this.view.lines.find((l) => l.length) ?? [[0, 0]];
    const first = (this.solid ? layout3d : layout)(this.draft).starts[Math.max(0, this.view.lines.indexOf(line))];
    const to = this.view.pointer(ev);
    const by = this.view.moveBy([to[0] - line[0][0], to[1] - line[0][1]], this.draft.from_right);
    const middle = { right: first.right + by.right, up: first.up + by.up, back: first.back + by.back };
    let heading = this.solid ? (Math.round(turned / 90) % 4) * 90 : 0;
    if (this.draft.from_right && heading % 180) heading = 360 - heading;
    return this.addFree(type, piece, middle, heading);
  }

  /** On its own, around a middle: with the bulbs that are left, or without lights. */
  addFree(type, piece, middle, heading = 0, pieces = [...this.draft.pieces]) {
    if (type === "string") {
      if (this.left < 1) return this.say("Every bulb has a place. Take some off a piece first, so the new string has bulbs.");
      pieces.push(piece);
      return this.addFree("straight", this.newPiece("straight"), middle, heading, pieces);
    }
    const lit = this.left > 0;
    const size = lit ? Math.min(12, this.left) : 12;
    Object.assign(piece, lit ? { bulbs: size } : { dark: true, length: size });
    const a = (piece.angle * Math.PI) / 180;
    const wide = { straight: 1, up: 0, down: 0 }[type] ?? Math.cos(a);
    const h = (heading * Math.PI) / 180;
    piece.at = {
      right: middle.right - (Math.cos(h) * wide * size) / 2, up: middle.up, back: middle.back - (Math.sin(h) * wide * size) / 2,
      heading, to_left: false,
    };
    this.draft.pieces = [...pieces, piece];
    this.snap(pieces.length);
    for (const key of ["right", "up", "back"]) piece.at[key] = Math.round(piece.at[key] * 100) / 100;
    this.setPieces(this.draft.pieces, piece.id);
    if (!lit) this.say("Every bulb has a place already, so this one has no lights. Tick Lights to give it some.");
    return undefined;
  }

  /** More or fewer bulbs on a piece. A straight run next to it makes up for it. */
  resizePiece(piece, by) {
    if (piece.dark) {
      piece.length = Math.max(1, Math.min(250, piece.length + by));
    } else {
      const { pieces } = this.draft;
      const i = pieces.indexOf(piece);
      if (piece.bulbs + by < 1) return;
      const besides = [pieces[i + 1]?.at ? null : pieces[i + 1], piece.at ? null : pieces[i - 1]]
        .filter((p) => p?.type === "straight" && !p.dark);
      const giver = besides.find((p) => p.bulbs - by >= 1);
      piece.bulbs += by;
      if (giver && (by < 0 || this.left < 0)) giver.bulbs -= by;
    }
    this.setPieces(this.draft.pieces);
  }

  setLit(piece, lit) {
    if (lit) {
      delete piece.dark;
      piece.bulbs = Math.max(1, Math.round(piece.length));
    } else {
      Object.assign(piece, { dark: true, length: Math.max(1, piece.bulbs), bulbs: 0 });
    }
    this.setPieces(this.draft.pieces);
  }

  removePiece(piece) {
    const { pieces } = this.draft;
    const i = pieces.indexOf(piece);
    // What was put somewhere by hand keeps its place for what comes after it.
    const next = pieces.slice(i + 1).find((p) => p.type !== "string");
    if (piece.at && next && !next.at) next.at = piece.at;
    this.setPieces(pieces.filter((p) => p !== piece), null);
  }

  /** The piece picked in the picture, right below it. */
  drawDetail() {
    const piece = this.draft.pieces[this.chosenIndex];
    if (!piece) {
      this.detail.replaceChildren(el("p", { class: "muted last" }, this.solid ? "Tap a piece to change it. Drag it to move it, and drag its arrows to move it behind or in front of others."
        : "Tap a piece to change it. Drag it to move it."));
      return;
    }
    const info = PIECES[piece.type];
    const size = piece.dark ? piece.length : piece.bulbs;
    this.detail.replaceChildren(...[
      el("span", { class: "dot", style: `background:#${this.pieceColors()[this.chosenIndex] ?? OFF}` }),
      el("strong", { class: "grow" }, piece.name || info.short || info.label),
      info.bulbs ? el("span", { class: "stepper" },
        el("button", { "aria-label": "Smaller", onclick: () => this.resizePiece(piece, -1) }, "−"),
        el("span", {}, `${size} ${piece.dark ? "wide" : size === 1 ? "bulb" : "bulbs"}`),
        el("button", { "aria-label": "Larger", onclick: () => this.resizePiece(piece, 1) }, "+")) : null,
      info.angle ? el("label", { class: "field" }, "Slope", el("input", {
        type: "range", min: 5, max: 75, value: piece.angle ?? 35, "aria-label": "Slope in degrees",
        oninput: (ev) => { piece.angle = Number(ev.target.value); this.edited(); },
        onchange: () => this.listPieces(),
      })) : null,
      info.bulbs ? el("label", { class: "row check" }, el("input", {
        type: "checkbox", checked: !piece.dark, onchange: (ev) => this.setLit(piece, ev.target.checked),
      }), "Lights") : null,
      this.solid && info.bulbs ? el("span", { class: "row" },
        el("button", { "aria-label": "Closer to the street", title: "Closer to the street", onclick: () => this.stepBack(-1) }, "Forward"),
        el("button", { "aria-label": "Further from the street", title: "Further from the street", onclick: () => this.stepBack(1) }, "Back")) : null,
      el("button", { disabled: this.draft.pieces.length === 1, onclick: () => this.removePiece(piece) }, "Remove"),
    ].filter(Boolean));
  }

  listTemplates() {
    if (this.light.joined.length) {
      this.templates.replaceChildren(el("span", { class: "muted" }, "Not while several sets of lights are joined."));
      return;
    }
    this.templates.replaceChildren(...Object.entries(this.solid ? TEMPLATES_3D : TEMPLATES).map(([name, shape]) =>
      el("button", { onclick: () => this.useTemplate(shape) }, name)));
  }

  listGroups() {
    const mine = this.parts.filter((p) => p.group);
    this.groupBox.replaceChildren(
      el("div", { class: "row" }, el("h2", { class: "grow" }, "Groups"),
        el("button", { class: "main", onclick: () => this.editGroup() }, "Add a group")),
      el("p", { class: "muted" }, "Every piece above can already be controlled on its own. Make a group for anything else: any bulbs, several pieces together, or other groups."),
      el("ul", { class: "list" }, ...mine.map((p) => el("li", {},
        el("div", { class: "grow" }, el("strong", {}, p.name),
          el("div", { class: "muted" }, p.bulbs.length ? `Bulbs ${rangesText(p.bulbs)}` : "No bulbs")),
        el("button", { "aria-label": `Edit ${p.name}`, onclick: () => this.editGroup(p.group) }, "Edit")))));
  }

  /** Add or change a group: bulbs, pieces of the house and other groups. */
  editGroup(given = {}) {
    const isNew = !given.id;
    const group = { id: given.id ?? newId(), name: given.name ?? "" };
    const [bulbs, parts] = [new Set(given.bulbs ?? []), new Set(given.parts ?? [])];
    const { house, groups, lights } = this.light;
    const others = groups.filter((g) => g.id !== group.id);
    const result = () => ({ ...group, bulbs: [...bulbs].sort((a, b) => a - b), parts: [...parts] });
    // Not the groups that contain this one: a group can't contain itself.
    const contains = (g) => g.parts.some((ref) => ref === `group:${group.id}`
      || others.some((o) => `group:${o.id}` === ref && contains(o)));
    const choices = partsOf(house, others, lights).filter((p) => !p.group || !contains(p.group));
    const view = new HouseView("Tap bulbs to add or remove them");
    view.setHouse(house);
    view.root.classList.add("picking");
    const problem = el("p", { class: "problem", role: "alert", hidden: true });
    const ranges = el("input", {
      type: "text", class: "ranges", placeholder: "1-8, 12", "aria-label": "Single bulbs",
      onchange: () => { bulbs.clear(); for (const b of parseRanges(ranges.value, lights)) bulbs.add(b); draw(); },
    });
    const draw = () => {
      const all = partsOf(house, [...others, result()], lights).find((p) => p.ref === `group:${group.id}`).bulbs;
      view.setPicked(all);
      view.setColors(Array.from({ length: lights }, (_, i) => (all.includes(i + 1) ? "ffaa50" : "000000")));
      ranges.value = rangesText(bulbs);
    };
    let adding = true;
    view.onBulb((bulb, isFirst) => {
      if (isFirst) adding = !bulbs.has(bulb);
      bulbs[adding ? "add" : "delete"](bulb);
      draw();
    });
    const name = el("input", { type: "text", maxLength: 60, value: group.name, "aria-label": "Name", placeholder: "For example: Garage" });
    const save = el("button", { class: "main" }, "Save");
    const store = async (list) => {
      save.disabled = true;
      try {
        await this.ask("save_groups", { entry_id: this.light.entry_id, groups: list });
        this.light.groups = list;
        dialog.close();
        if (this.tab === "settings") this.listGroups();
        else this.setScope(list.some((g) => g.id === group.id) ? { ref: `group:${group.id}` } : null);
      } catch (err) {
        problem.textContent = err.message;
        problem.hidden = false;
      }
      save.disabled = false;
    };
    const form = el("form", {
      onsubmit: (ev) => {
        ev.preventDefault();
        group.name = name.value.trim();
        const fail = !group.name ? "Give the group a name." : !bulbs.size && !parts.size ? "Pick some bulbs or parts." : "";
        problem.textContent = fail;
        problem.hidden = !fail;
        if (!fail) store(isNew ? [...groups, result()] : groups.map((g) => (g.id === group.id ? result() : g)));
      },
    },
    el("h2", {}, isNew ? "New group" : "Edit group"), name,
    el("div", { class: "part" }, view.box),
    el("p", { class: "muted under-chips" }, "Tap bulbs to add or remove them, or drag along them."),
    el("div", { class: "part" }, el("label", { class: "field" }, "Bulbs", ranges)),
    el("h3", {}, "Also include"),
    el("div", { class: "chips choice" }, ...choices.map((p) => el("button", {
      type: "button", "aria-pressed": String(parts.has(p.ref)),
      onclick: (ev) => {
        parts[parts.has(p.ref) ? "delete" : "add"](p.ref);
        ev.target.setAttribute("aria-pressed", String(parts.has(p.ref)));
        draw();
      },
    }, p.name))),
    problem,
    el("div", { class: "row actions" },
      isNew ? null : el("button", { type: "button", onclick: () => store(others) }, "Delete"),
      el("span", { class: "grow" }),
      el("button", { type: "button", onclick: () => dialog.close() }, "Cancel"), save));
    const dialog = this.openDialog("Group", () => {}, form);
    draw();
  }

  get left() {
    return this.light.lights - this.draft.pieces.reduce((sum, p) => sum + p.bulbs, 0);
  }

  /** Each controller has its own bulbs, so its pieces have to add up before the next one starts. */
  get mismatch() {
    const { light, draft } = this;
    if (!light.joined.length) return null;
    const strings = [light, ...light.joined.map((id) => this.lights.find((l) => l.entry_id === id)).filter(Boolean)];
    const sums = [0];
    for (const piece of draft.pieces) {
      if (piece.id === `joined-${strings[sums.length]?.entry_id}`) sums.push(0);
      sums[sums.length - 1] += piece.bulbs;
    }
    if (sums.length !== strings.length) return "The joined strings are out of order. Undo your changes to fix that.";
    const i = strings.findIndex((l, n) => (n === strings.length - 1 ? sums[n] > l.own_lights : sums[n] !== l.own_lights));
    return i < 0 ? null : `${strings[i].name}: ${sums[i]} of its ${strings[i].own_lights} bulbs placed. ${sums[i] > strings[i].own_lights ? "Take some off its pieces." : "Place the rest too."}`;
  }

  pieceColors() {
    let lit = 0;
    return this.draft.pieces.map((p) => (PIECES[p.type].bulbs && !p.dark ? PIECE_COLORS[lit++ % PIECE_COLORS.length] : null));
  }

  edited() {
    this.changed = true;
    this.drawDraft();
    if (this.showing) {
      clearTimeout(this.resend);
      this.resend = setTimeout(() => { if (this.showing) this.sendPieces(); }, 400);
    }
  }

  drawDraft() {
    const colors = this.pieceColors();
    this.view.setHouse(this.draft);
    this.view.setColors(this.view.owner.map((index) => colors[index]));
    this.view.setChosen(this.chosenIndex);
    const { left, mismatch } = this;
    this.placed.replaceChildren(
      el("strong", {}, `${this.light.lights - left} of ${this.light.lights} bulbs placed`),
      el("div", { class: "muted" }, mismatch ?? (left > 0) ? mismatch ?? `${left} left to place.`
        : left < 0 ? `${-left} too many. Take some off a piece.` : "Every bulb has a place."));
    this.saveButton.disabled = !this.changed || left < 0 || Boolean(mismatch);
    this.undo.hidden = !this.changed;
    for (const button of this.pieces.querySelectorAll(".rest")) button.hidden = left === 0;
  }

  listPieces() {
    const colors = this.pieceColors();
    const list = this.draft.pieces;
    this.pieces.replaceChildren(...list.map((piece, i) => {
      const info = PIECES[piece.type];
      const number = (label, key, min, max, on = piece) => el("label", { class: "field" }, label, el("input", {
        type: "number", min, max, value: on[key] ?? 0,
        oninput: (ev) => {
          const value = Math.round(Number(ev.target.value));
          if (Number.isNaN(value) || ev.target.value === "" || value < min || value > max) return;
          on[key] = value;
          this.edited();
          this.drawDetail();
        },
        onchange: (ev) => { ev.target.value = on[key] ?? 0; },
      }));
      const pick = (label, options, value, onpick) => el("select", {
        "aria-label": label,
        onchange: (ev) => { onpick(options[ev.target.selectedIndex][0]); this.edited(); },
      }, ...options.map(([id, text]) => el("option", { selected: id === value }, text)));
      return el("li", { class: info.start ? "string" : "" },
        dragHandle(info.label, (from, to) => {
          this.draft.pieces = moved(list, from, to);
          this.edited();
          this.listPieces();
        }),
        el("span", { class: "dot", style: colors[i] ? `background:#${colors[i]}` : "" }),
        el("div", { class: "grow" }, el("strong", {}, info.label), info.bulbs || info.start ? el("input", {
          type: "text", maxLength: 60, value: piece.name ?? "", placeholder: "Name (optional)", "aria-label": `Name of ${info.label}`,
          oninput: (ev) => { piece.name = ev.target.value.trim(); this.edited(); },
        }) : null),
        info.bulbs ? (piece.dark ? number("Size", "length", 1, 250) : number("Bulbs", "bulbs", 0, 1000)) : null,
        info.bulbs ? el("label", { class: "row check" }, el("input", {
          type: "checkbox", checked: !piece.dark, onchange: (ev) => this.setLit(piece, ev.target.checked),
        }), "Lights") : null,
        info.bulbs && !piece.dark ? el("button", {
          class: "rest", title: "Make this piece take up exactly the bulbs that are left",
          onclick: () => { piece.bulbs = Math.max(0, piece.bulbs + this.left); this.edited(); this.listPieces(); },
        }, "Fit the rest") : null,
        info.angle ? number("Angle°", "angle", 5, 75) : null,
        info.length ? number("Size", "length", 1, 250) : null,
        piece.type === "corner" && this.solid ? pick("Kind of corner", BENDS, piece.bend ?? 90, (bend) => { piece.bend = bend; }) : null,
        piece.at ? el("div", { class: "row place" },
          number("Right", "right", -1000, 1000, piece.at), number("Up", "up", -1000, 1000, piece.at),
          number("Back", "back", -1000, 1000, piece.at),
          this.solid ? pick("Side of the house", SIDES.map(([, text], n) => [n * 90, text]), (piece.at.heading + (piece.at.to_left ? 180 : 0)) % 360,
            (side) => { piece.at.heading = (side + (piece.at.to_left ? 180 : 0)) % 360; }) : null,
          pick("Direction", [[false, "Goes to the right"], [true, "Goes to the left"]], Boolean(piece.at.to_left),
            (left) => { if (left !== Boolean(piece.at.to_left)) Object.assign(piece.at, { to_left: left, heading: (piece.at.heading + 180) % 360 }); }),
          i ? el("button", { onclick: () => { delete piece.at; this.setPieces(list); } }, "Follow the piece before") : null)
          : info.bulbs ? el("button", {
            onclick: () => { piece.at = this.spotOf(i); piece.at.up += 0.1; this.edited(); this.listPieces(); },
          }, "Place by numbers") : null,
        el("span", { class: "tools" },
          el("button", {
            "aria-label": `Remove ${info.label}`, disabled: list.length === 1 || piece.id.startsWith("joined-"),
            onclick: () => this.removePiece(piece),
          }, "✕")));
    }));
    this.drawDraft();
    this.drawDetail();
  }

  /** A tap: with the bulbs that are left, else in the middle of the picked or longest run. */
  addPiece(type) {
    const { pieces } = this.draft;
    const piece = this.newPiece(type);
    const top = (this.solid ? layout3d : layout)(this.draft).starts;
    const above = { right: top[0].right + 8, up: Math.max(...top.map((s) => s.up)) + 12, back: top[0].back };
    if (type === "string") return this.addFree(type, piece, above);
    if (!PIECES[type].bulbs) return this.setPieces([...pieces, piece], piece.id);
    if (this.left > 0) return this.setPieces([...pieces, { ...piece, bulbs: this.left }], piece.id);
    const runs = pieces.map((p, i) => [p, i]).filter(([p]) => p.type === "straight" && !p.dark && p.bulbs >= 3);
    const [run, index] = runs.find(([p]) => p.id === this.chosenId) ?? runs.sort(([a], [b]) => b.bulbs - a.bulbs)[0] ?? [];
    return run ? this.setPieces(splitRun(pieces, index, 0.5, piece), piece.id) : this.addFree(type, piece, above);
  }

  useTemplate(shape) {
    const total = shape.reduce((sum, [, share]) => sum + (share ?? 0), 0);
    let left = this.light.lights;
    const last = shape.length - 1; // always has bulbs
    // The first peak stays the same peak, and so on, for groups and the calendar.
    const old = [...this.draft.pieces];
    const same = (type) => {
      const i = old.findIndex((piece) => piece.type === type);
      const [piece] = i < 0 ? [] : old.splice(i, 1);
      return piece ? { id: piece.id, name: piece.name ?? "" } : { id: newId() };
    };
    this.draft.pieces = shape.map(([type, share = 0, more = {}], i) => {
      const bulbs = i === last ? left : Math.floor((this.light.lights * share) / total);
      left -= bulbs;
      return { ...same(type), type, bulbs, angle: 35, length: 4, ...more };
    });
    this.draft.pieces = placed(this.draft.pieces);
    this.chosenId = null;
    this.edited();
    this.listPieces();
  }

  async saveHouse() {
    try {
      await this.ask("save_house", { entry_id: this.light.entry_id, house: this.draft });
      this.light.house = structuredClone(this.draft);
      this.changed = false;
      this.drawDraft();
      this.listGroups();
      this.say("Your house is saved.");
    } catch (err) {
      this.say(err.message);
    }
  }

  labelCheck() {
    this.check.textContent = this.showing ? "Stop showing" : "Show on my lights";
    this.check.setAttribute("aria-pressed", String(this.showing));
  }

  async showOnLights() {
    if (this.showing) return this.stopShowing();
    if (await this.sendPieces()) {
      this.showing = true;
      this.labelCheck();
    }
  }

  async sendPieces() {
    const colors = this.pieceColors();
    const bulbs = this.view.owner.map((index) => rgb(colors[index])).slice(0, this.light.lights);
    if (!bulbs.length) {
      this.say("Give a piece some bulbs first.");
      return false;
    }
    return this.call("govee_eaves", "stream_lights", { device_id: this.light.device_id, colors: bulbs });
  }

  /** Also when leaving the settings, so the lights don't keep showing the pieces. */
  async stopShowing() {
    if (!this.showing) return;
    this.showing = false;
    this.labelCheck();
    await this.call("govee_eaves", "stream_stop", { device_id: this.light.device_id });
  }

  // --- calendar -----------------------------------------------------------------------

  async buildCalendar() {
    this.view = null;
    this.calendarBox = el("div", { class: "calendar" });
    this.main.append(this.calendarBox);
    if (this.plan) this.drawCalendar();
    await this.loadCalendar();
  }

  async loadCalendar() {
    const light = this.light;
    try {
      // The home's date, which may differ from this browser's.
      this.month ??= new Intl.DateTimeFormat("en-CA", { timeZone: this._hass.config.time_zone, year: "numeric", month: "2-digit" })
        .formatToParts(new Date()).filter((p) => p.type !== "literal").map((p) => p.value).join("-");
      const first = `${this.month}-01`;
      const weekday = (new Date(first).getUTCDay() - this.firstWeekday + 7) % 7;
      const start = addDays(first, -weekday);
      const plan = await this.ask("calendar", { entry_id: light.entry_id, start, days: 42 });
      if (this.light !== light || this.tab !== "calendar") return;
      this.plan = { ...plan, start };
      this.drawCalendar();
      // Keep up when the next rule begins or this one ends.
      const change = Date.parse(plan.now?.end ?? plan.next?.start) - Date.now();
      clearTimeout(this.calendarTimer);
      if (change < 86400000) {
        this.calendarTimer = setTimeout(() => { if (this.tab === "calendar") this.loadCalendar(); }, Math.max(5000, change + 2000));
      }
    } catch (err) {
      this.say(err.message);
    }
  }

  /** 0 is Sunday. */
  get firstWeekday() {
    const chosen = this._hass.locale?.first_weekday;
    const day = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"].indexOf(chosen);
    if (day >= 0) return day;
    try {
      const locale = new Intl.Locale(this._hass.locale.language);
      return ((locale.getWeekInfo?.() ?? locale.weekInfo)?.firstDay ?? 7) % 7;
    } catch { return 0; }
  }

  clock(when, timeZone = this._hass.config.time_zone) {
    const format = this._hass.locale?.time_format;
    return new Date(when).toLocaleTimeString(this._hass.locale?.language, {
      hour: "numeric", minute: "2-digit", timeZone,
      ...(format === "12" || format === "24" ? { hour12: format === "12" } : {}),
    });
  }

  longDay(iso) {
    if (iso === this.plan.today) return "Today";
    if (iso === addDays(this.plan.today, 1)) return "Tomorrow";
    return new Date(iso).toLocaleDateString(this._hass.locale?.language, { weekday: "long", month: "long", day: "numeric", timeZone: "UTC" });
  }

  moment(m) {
    if (m.type === "time") {
      const [hour, minute] = m.time.split(":");
      return this.clock(Date.UTC(2024, 0, 1, hour, minute), "UTC");
    }
    const n = Math.abs(m.offset);
    return n ? `${n} min ${m.offset < 0 ? "before" : "after"} ${m.type}` : m.type;
  }

  shortDay(iso) {
    return new Date(iso).toLocaleDateString(this._hass.locale?.language, { month: "short", day: "numeric", timeZone: "UTC" });
  }

  /** "Every day · Dec 1 – Jan 6 · sunset to 11:00 PM" */
  /** "starts at sunset or 60 min before the game, whichever is first" */
  spanText({ hours }, { before, after, begin, finish }, thing) {
    const at = (m) => (m.type === "time" || !m.offset ? `at ${this.moment(m)}` : this.moment(m));
    const near = (minutes, word, zero) => (minutes ? `${minutes} min ${word} the ${thing}` : `when the ${thing} ${zero}`);
    return `starts ${at(hours.start)} or ${near(before, "before", "starts")}, whichever is ${begin}, and stops ${at(hours.end)} or ${near(after, "after", "ends")}, whichever is ${finish}`;
  }

  when(rule) {
    const parts = [];
    if (rule.event) {
      const { calendar, text, when, before, after } = rule.event;
      if (!this.light.links.events) parts.push("Not used: calendar events are turned off in House setup");
      parts.push(`${text ? `Events with “${text}”` : "Any event"} in ${this.calendars.find(([id]) => id === calendar)?.[1] ?? calendar}`);
      if (when === "event") {
        const extra = [before ? `from ${before} min before` : null, after ? `until ${after} min after` : null].filter(Boolean);
        parts.push(["while it lasts", ...extra].join(", "));
        return parts.join(" · ");
      }
      if (when === "span") {
        parts.push(this.spanText(rule, rule.event, "event"));
        return parts.join(" · ");
      }
      if (when !== "day") {
        parts.push(when === "before" ? `from ${before} min before it until it starts` : `for ${after} min after it ends`);
        return parts.join(" · ");
      }
    } else if (rule.game) {
      const { name, when, minutes } = rule.game;
      const upcoming = this.plan?.games?.[`${rule.game.league}/${rule.game.team}`];
      parts.push(name, {
        day: "days with a game", before: `from ${minutes} min before a game until it starts`, during: "during a game, until the result is in", win: `for ${minutes} min after a win`,
        span: when === "span" ? this.spanText(rule, rule.game, "game") : "",
      }[when]);
      if (rule.enabled) {
        parts.push(upcoming ? `next: ${upcoming.title}, ${this.longDay(upcoming.day).replace(/^To/, "to")}${upcoming.start ? ` at ${this.clock(upcoming.start)}` : ", time not known yet"}`
          : "no games planned yet");
      }
      if (when !== "day") return parts.join(" · ");
    } else if (!rule.date) {
      const days = [...rule.days].sort().join("");
      parts.push({ "0123456": "Every day", "01234": "Weekdays", "56": "Weekends" }[days]
        ?? rule.days.map((d) => DAYS[d].slice(0, 3)).join(", "));
      if (rule.season) {
        const short = (md) => `${MONTHS[Number(md.slice(0, 2)) - 1].slice(0, 3)} ${Number(md.slice(3))}`;
        parts.push(`${short(rule.season.from)} – ${short(rule.season.to)}`);
      }
    }
    parts.push(rule.hours ? `${this.moment(rule.hours.start)} to ${this.moment(rule.hours.end)}`
      : rule.look.type === "off" && !rule.look.parts ? "all evening" : "whenever the lights are scheduled on");
    return parts.join(" · ");
  }

  lookName(look) {
    const { type, effect, brightness } = look;
    const main = type === "off" ? "Off" : `${type === "effect" ? effect : "One color"}${brightness < 100 ? `, ${brightness}%` : ""}`;
    return main + this.partNames(look);
  }

  drawCalendar() {
    const { plan, month } = this;
    const admin = this._hass.user?.is_admin;
    const byDay = new Map();
    for (const slot of plan.slots) byDay.set(slot.day, [...(byDay.get(slot.day) ?? []), slot]);
    const turnPage = (by) => {
      const [y, m] = month.split("-").map(Number);
      this.month = isoDay(new Date(Date.UTC(y, m - 1 + by, 1))).slice(0, 7);
      this.loadCalendar();
    };
    const cells = Array.from({ length: 42 }, (_, i) => {
      const day = addDays(plan.start, i);
      const slots = byDay.get(day) ?? [];
      const changed = plan.rules.some((r) => covers(r, day) && r.enabled);
      return el("button", {
        class: `day${day.slice(0, 7) === month ? "" : " other"}${day === plan.today ? " today" : ""}`,
        "aria-label": `${this.longDay(day)}: ${slots.map((s) => s.name).join(", ") || "nothing scheduled"}`,
        onclick: () => this.openDay(day),
      },
      el("span", { class: "number" }, String(Number(day.slice(8))), changed ? el("span", { class: "changed", title: "Changed for this day" }, "✎") : null),
      ...slots.slice(0, 3).map((slot) => el("span", { class: "entry" }, sample(slot.colors), el("span", { class: "label" }, slot.name))),
      slots.length > 3 ? el("span", { class: "label more" }, `+${slots.length - 3} more`) : null);
    });
    if (cells.slice(35).every((c) => c.classList.contains("other"))) cells.splice(35);
    const { now, next } = plan;
    const nextText = next ? `Next: ${next.name}, ${this.longDay(next.day).replace(/^To/, "to")} at ${this.clock(next.start)}.` : "";
    const rules = plan.rules.filter((r) => !r.date);
    if (!this.light) return;
    const help = el("p", { class: "muted", hidden: !this.rulesHelp }, "What happens on normal days. Where rules overlap, the higher one wins: drag a rule by its dots to move it.");
    const helpButton = el("button", {
      class: "help", title: "About rules", "aria-label": "About rules", "aria-expanded": String(!help.hidden),
      onclick: () => {
        this.rulesHelp = help.hidden;
        help.hidden = !help.hidden;
        helpButton.setAttribute("aria-expanded", String(!help.hidden));
      },
    }, "?");
    this.calendarBox.replaceChildren(
      el("section", {},
        el("strong", {}, now ? `${now.name} until ${this.clock(now.end)}` : "Nothing scheduled right now"),
        el("div", { class: "muted" }, nextText || (now ? "" : "Add a rule to switch your lights on by themselves."))),
      el("section", {},
        el("div", { class: "row monthbar" },
          el("h2", { class: "grow" }, `${MONTHS[Number(month.slice(5)) - 1]} ${month.slice(0, 4)}`),
          el("button", { onclick: () => { this.month = plan.today.slice(0, 7); this.loadCalendar(); } }, "Today"),
          el("button", { "aria-label": "Previous month", onclick: () => turnPage(-1) }, "‹"),
          el("button", { "aria-label": "Next month", onclick: () => turnPage(1) }, "›")),
        el("div", { class: "month" },
          ...Array.from({ length: 7 }, (_, i) => el("span", { class: "weekday" }, DAYS[(this.firstWeekday + i + 6) % 7].slice(0, 3))),
          ...cells),
        el("p", { class: "muted hint" }, admin ? "Tap a day to see it or change it. ✎ marks a changed day." : "Tap a day to see its hours.")),
      el("section", {},
        el("div", { class: "row" }, el("h2", {}, "Rules"), helpButton, el("span", { class: "grow" }),
          admin ? el("button", { onclick: () => this.addTeam() }, "Add a team") : null,
          admin && !this.light.joined_to ? el("button", { onclick: () => this.addCalendar() }, "Add a calendar") : null,
          admin ? el("button", { class: "main", onclick: () => this.editRule() }, "Add a rule") : null),
        help,
        rules.length ? el("ol", { class: "rules list" }, ...rules.map((rule) => this.ruleRow(rule))) : null,
        rules.length || !admin ? null : el("div", { class: "chips" },
          el("button", { onclick: () => this.editRule({ name: "Every night", hours: this.evening() }) }, "Every night, sunset to 11 PM"),
          el("button", { onclick: () => this.editRule({ name: "Christmas", season: { from: "12-01", to: "01-01" }, look: { type: "effect", effect: "Christmas" } }) }, "A Christmas theme for December"))),
    );
  }

  evening() {
    return { start: { type: "sunset", time: "18:00", offset: 0 }, end: { type: "time", time: "23:00", offset: 0 } };
  }

  ruleRow(rule) {
    const admin = this._hass.user?.is_admin;
    const move = (from, to) => {
      const { rules } = this.plan;
      const list = [...rules.filter((r) => r.date), ...moved(rules.filter((r) => !r.date), from, to)];
      this.plan.rules = list; // shown right away
      this.drawCalendar();
      return this.saveRules(list);
    };
    return el("li", { class: rule.enabled ? "" : "disabled" }, admin ? dragHandle(rule.name, move) : null, sample(rule.colors),
      el("div", { class: "grow" }, el("strong", {}, rule.name),
        el("div", { class: "muted" }, `${this.when(rule)} · ${this.lookName(rule.look)}`)),
      admin ? el("span", { class: "tools" },
        el("label", { class: "row check", title: "Use this rule" }, el("input", {
          type: "checkbox", checked: rule.enabled, "aria-label": `Use ${rule.name}`,
          onchange: (ev) => this.saveRules(this.plan.rules.map((r) => (r === rule ? { ...r, enabled: ev.target.checked } : r))),
        })),
        el("button", { "aria-label": `Edit ${rule.name}`, onclick: () => this.editRule(rule) }, "Edit")) : null);
  }

  async saveRules(rules) {
    try {
      await this.ask("save_rules", {
        entry_id: this.light.entry_id, rules: rules.map(({ colors, ...rule }) => rule),
      });
      await this.loadCalendar();
      return true;
    } catch (err) {
      this.saveProblem = err.message;
      this.say(err.message);
      this.loadCalendar(); // back to what is saved
      return false;
    }
  }

  /** Every animation and scene by group, for a select. */
  effectOptions(prefix = "") {
    return this.effectTabs().filter((t) => t.effects.length)
      .map((t) => el("optgroup", { label: t.name }, ...t.effects.map((n) => el("option", { value: prefix + n }, n))));
  }

  /** The moments of a game or an event, each with a look and its hours or minutes. Changes
   *  `wanted` itself: a row's `look` stays null for the usual one, named in `usual`. */
  momentRows(times, wanted, hours, usual = null) {
    return el("div", { class: "moments" }, ...times.map(([id, label]) => {
      const row = wanted[id];
      const thing = usual ? "game" : "event";
      const span = el("div", { class: "span" });
      const showSpan = () => { if (id !== "day" && id !== "span") span.replaceChildren(...startStopRows(startStop(id, row.minutes, thing))); };
      showSpan();
      const wheel = new ColorWheel(async (color) => { row.look.rgb = color; });
      const colors = el("div", { class: "colors small", hidden: true }, wheel.root,
        this.swatchGrid((hex) => { row.look.rgb = rgb(hex); wheel.set(...toHs(row.look.rgb)); }));
      const what = el("select", {
        "aria-label": `What to show: ${label}`,
        onchange: () => {
          const [type, name] = [what.value.split(":")[0], what.value.slice(what.value.indexOf(":") + 1)];
          row.look = type === "usual" ? null : { type, brightness: 100, ...(type === "effect" ? { effect: name } : type === "color" ? { rgb: row.look?.rgb ?? [255, 170, 80] } : {}) };
          colors.hidden = type !== "color";
          if (type === "color") wheel.set(...toHs(row.look.rgb));
        },
      }, ...(usual ? [["usual", usual[id]]] : []).concat([["color", "One color"], ["off", "Off"]]).map(([value, text]) => el("option", { value }, text)),
      ...this.effectOptions("effect:"));
      const more = el("div", { class: "momentmore", hidden: !row.on },
        row.minutes ? el("label", { class: "field part" }, el("input", {
          type: "number", min: 1, max: 720, value: row.minutes, "aria-label": `Minutes: ${label}`,
          onchange: (ev) => { row.minutes = Math.max(1, Math.min(720, Math.round(Number(ev.target.value)) || 60)); ev.target.value = row.minutes; showSpan(); },
        }), "minutes") : null,
        id === "day" ? null : id === "span" ? this.spanFields(hours[id], row.ends, thing) : span,
        el("div", { class: "part" }, what), colors,
        row.hours ? el("p", { class: "muted under-chips" }, row.hours) : null,
        id === "day" || (row.hours && id !== "span") ? this.hourFields(hours[id]) : null);
      if (!usual) what.dispatchEvent(new Event("change"));
      return el("div", { class: "momentrow" }, el("label", { class: "row check" }, el("input", {
        type: "checkbox", checked: row.on, onchange: (ev) => { row.on = ev.target.checked; more.hidden = !row.on; },
      }), label), more);
    }));
  }

  /** Everything to pick a look with, on a picture of the house. Changes `look` itself. */
  lookFields(look) {
    const { animations } = this.light;
    const known = [...animations, ...this.light.scenes];
    if (look.type === "effect" && !known.includes(look.effect)) look.effect = known[0] ?? "";
    const view = new HouseView("How it looks on your house");
    view.setHouse(this.light.house);
    const player = new Player(view, (type, data) => this.ask(type, { entry_id: this.light.entry_id, ...data }));
    const whole = () => look.type === "effect" && this.light.scenes.includes(look.effect);
    const draw = () => {
      const layers = [{ bulbs: null, look }];
      if (!whole()) {
        for (const part of look.parts ?? []) {
          const bulbs = this.parts.find((p) => p.ref === part.part)?.bulbs;
          if (bulbs?.length) layers.push({ bulbs, look: part });
        }
      }
      const level = (look.brightness * 255) / 100;
      const key = JSON.stringify(layers);
      player.play(structuredClone(layers), level).then((ok) => {
        if (!ok && player.key === key) view.setColors(Array(this.light.lights).fill(null), level);
      });
    };
    const colorPicker = (target) => {
      const wheel = new ColorWheel(async (color) => { target.rgb = color; draw(); });
      wheel.set(...toHs(target.rgb));
      return el("div", { class: "colors small" }, wheel.root,
        this.swatchGrid((hex) => { target.rgb = rgb(hex); wheel.set(...toHs(target.rgb)); draw(); }));
    };
    const colorBox = colorPicker(look);
    const effect = el("select", { "aria-label": "Effect", onchange: (ev) => { look.effect = ev.target.value; show(); } }, ...this.effectOptions());
    if (look.effect) effect.value = look.effect;
    const levelText = el("span", { class: "muted" }, `${look.brightness}%`);
    const level = el("div", { class: "row" }, "Brightness", el("div", { class: "grow" }, el("input", {
      type: "range", min: 1, max: 100, value: look.brightness, "aria-label": "Brightness",
      oninput: (ev) => { look.brightness = Number(ev.target.value); levelText.textContent = `${look.brightness}%`; draw(); },
    })), levelText);
    const show = () => {
      if (look.type === "effect" && !look.effect) look.effect = effect.value;
      colorBox.hidden = look.type !== "color";
      effect.hidden = look.type !== "effect";
      level.hidden = look.type === "off" && !look.parts?.length;
      partBox.hidden = whole();
      sceneNote.hidden = !whole();
      draw();
    };
    // Something else on part of the house.
    const sceneNote = el("p", { class: "muted" }, "Govee scenes always cover the whole house.");
    const partList = el("div");
    const listParts = () => {
      partList.replaceChildren(...(look.parts ?? []).map((part) => {
        const known = this.parts.filter((p) => p.bulbs.length);
        const colors = colorPicker(part);
        colors.hidden = part.type !== "color";
        const value = part.type === "effect" ? `effect:${part.effect}` : part.type;
        const what = el("select", {
          "aria-label": "What to show there",
          onchange: (ev) => {
            [part.type, part.effect = ""] = ev.target.value.split(":");
            colors.hidden = part.type !== "color";
            draw();
          },
        }, ...[["color", "One color"], ["off", "Off"], ...animations.map((n) => [`effect:${n}`, n])]
          .map(([id, text]) => el("option", { value: id, selected: id === value }, text)));
        const where = el("select", { "aria-label": "Part of the house", onchange: (ev) => { part.part = ev.target.value; draw(); } },
          known.some((p) => p.ref === part.part) ? null : el("option", { value: part.part, selected: true }, "Removed part"),
          ...known.map((p) => el("option", { value: p.ref, selected: p.ref === part.part }, p.name)));
        return el("div", { class: "partrow" }, el("div", { class: "row" }, where, what, el("button", {
          type: "button", "aria-label": "Remove this part",
          onclick: () => {
            look.parts = look.parts.filter((other) => other !== part);
            if (!look.parts.length) delete look.parts;
            listParts();
            show();
          },
        }, "✕")), colors);
      }));
    };
    const partBox = el("div", { class: "part" }, partList, el("button", {
      type: "button",
      onclick: () => {
        const known = this.parts.filter((p) => p.bulbs.length);
        const free = known.find((p) => !look.parts?.some((part) => part.part === p.ref)) ?? known[0];
        look.parts = [...(look.parts ?? []), { part: free.ref, type: "color", rgb: [255, 0, 0], effect: "" }];
        listParts();
        show();
      },
    }, "+ Something else on a part"));
    listParts();
    return {
      show, picture: view.box,
      fields: el("div", { class: "part" }, colorBox, effect, level, partBox, sceneNote), stop: () => player.stop(),
    };
  }

  /** "Off, Peak different" */
  partNames(look) {
    if (!look.parts?.length || this.light.scenes.includes(look.effect)) return "";
    const names = look.parts.map((part) => this.parts.find((p) => p.ref === part.part)?.name).filter(Boolean);
    return names.length ? ` + ${names.join(", ")}` : "";
  }

  lookTitle(look) {
    return this.mainTitle(look) + this.partNames(look);
  }

  mainTitle(look) {
    return look.type === "effect" ? look.effect : look.type === "off" ? "Off" : "One color";
  }

  /** From and until, each at a time or around sunset or sunrise. Changes `hours` itself. */
  hourFields(hours) {
    return el("div", { class: "part" }, this.momentField("From", hours.start), this.momentField("Until", hours.end));
  }

  /** One stretch around a game or event: at each end the clock or the game decides, whichever
   *  is first or last. Changes `hours` and `ends` ({before, after, begin, finish}) itself. */
  spanFields(hours, ends, thing) {
    const side = (title, label, m, minutes, which) => {
      const early = minutes === "before";
      return el("div", { class: "spanside" }, el("strong", {}, title), this.momentField("At", m, label),
        el("div", { class: "row moment" }, el("span", { class: "word" }, "Or"), el("label", { class: "field" }, el("input", {
          type: "number", min: 0, max: 720, value: ends[minutes], "aria-label": `${label}: minutes ${minutes} the ${thing}`,
          onchange: (ev) => { ends[minutes] = Math.max(0, Math.min(720, Math.round(Number(ev.target.value)) || 0)); ev.target.value = ends[minutes]; },
        }), early ? `min before the ${thing}` : `min after the ${thing}`)),
        el("div", { class: "part" }, choice(`${label}: whichever comes`, [["first", "Whichever is first"], ["last", "Whichever is last"]], ends[which], (id) => { ends[which] = id; })));
    };
    return el("div", { class: "part" }, side("Starts", "Start", hours.start, "before", "begin"), side("Stops", "Stop", hours.end, "after", "finish"),
      el("p", { class: "muted under-chips" }, thing === "game" ? "While the game's time isn't known yet, only the clock times count." : "For events that last all day, only the clock times count."));
  }

  momentField(word, m, label = word) {
    const time = el("input", { type: "time", value: m.time, required: true, "aria-label": `${label} time`, onchange: (ev) => { if (ev.target.value) m.time = ev.target.value.slice(0, 5); } });
    const offset = el("label", { class: "field" }, el("input", {
      type: "number", min: -240, max: 240, value: m.offset, "aria-label": `${label}: minutes after, or before with a minus`,
      onchange: (ev) => { m.offset = Math.max(-240, Math.min(240, Math.round(Number(ev.target.value)) || 0)); ev.target.value = m.offset; },
    }), "min after (− for before)");
    const sync = () => { time.hidden = m.type !== "time"; offset.hidden = m.type === "time"; };
    const type = el("select", { "aria-label": label, onchange: (ev) => { m.type = ev.target.value; sync(); } },
      ...[["sunset", "Sunset"], ["sunrise", "Sunrise"], ["time", "At a time"]].map(([value, text]) =>
        el("option", { value, selected: m.type === value }, text)));
    sync();
    return el("div", { class: "row moment" }, el("span", { class: "word" }, word), type, time, offset);
  }

  openDialog(label, onclose, ...children) {
    this.matchTheme();
    const dialog = el("dialog", { "aria-label": label, onclose: () => { onclose(); dialog.remove(); } }, ...children);
    this.shadowRoot.append(dialog);
    fadeEnds(dialog);
    dialog.showModal();
    return dialog;
  }

  /** One day: what is planned, and changing it for that day or several in a row. */
  openDay(day, id = undefined) {
    const { plan } = this;
    const slots = plan.slots.filter((s) => s.day === day);
    const changes = plan.rules.filter((r) => covers(r, day));
    // The change to edit: the given one, else the first. Null adds another.
    const change = id === null ? undefined : changes.find((r) => r.id === id) ?? changes[0];
    const canChange = this._hass.user?.is_admin && day >= plan.today;
    let dialog;
    const goTo = (open) => { dialog.close(); open(); };
    const list = el("ul", { class: "list" }, ...slots.map((slot) => {
      const rule = plan.rules.find((r) => r.id === slot.id);
      return el("li", {}, sample(slot.colors),
        el("div", { class: "grow" }, el("strong", {}, slot.name),
          el("div", { class: "muted" }, `${this.clock(slot.start)} – ${this.clock(slot.end)} · ${rule?.date ? "changed for this day" : this.lookName(slot.look)}`)),
        !this._hass.user?.is_admin || !rule ? null
          : !rule.date ? el("button", { onclick: () => goTo(() => this.editRule(rule)) }, "Edit rule")
            : canChange && rule !== change ? el("button", { onclick: () => goTo(() => this.openDay(day, rule.id)) }, "Edit") : null);
    }));
    const head = [el("div", { class: "row" }, el("h2", { class: "grow" }, this.longDay(day)),
      el("button", { type: "button", "aria-label": "Close", onclick: () => dialog.close() }, "✕")),
    slots.length ? list : el("p", { class: "muted" }, "Nothing is scheduled.")];
    if (!canChange) {
      dialog = this.openDialog(this.longDay(day), () => {}, ...head);
      return;
    }

    const look = structuredClone({ type: null, rgb: [255, 170, 80], effect: "", brightness: 100, ...change?.look });
    const hours = structuredClone(change?.hours ?? this.evening());
    let ownHours = change ? Boolean(change.hours) : !slots.length;
    let [from, to] = [day, day];
    const picker = this.lookFields(look);
    const hourBox = this.hourFields(hours);
    hourBox.hidden = !ownHours;
    const problem = el("p", { class: "problem", role: "alert", hidden: true });
    const fail = (text) => { problem.textContent = text; problem.hidden = false; };
    const save = el("button", { class: "main" }, "Save");
    const normal = el("button", { type: "button", onclick: () => store(clearDays(plan.rules, from, to)) }, "Back to normal");
    const store = async (rules) => {
      save.disabled = normal.disabled = true;
      if (await this.saveRules(rules)) return dialog.close();
      save.disabled = normal.disabled = false;
      return fail(this.saveProblem);
    };
    const first = el("input", { type: "date", value: from, min: plan.today, required: true, "aria-label": "First day" });
    const last = el("input", { type: "date", value: to, min: from, required: true, "aria-label": "Last day" });
    const sync = () => {
      last.min = from;
      const days = Math.round((Date.parse(to) - Date.parse(from)) / 86400000) + 1;
      save.textContent = days > 1 ? `Save for ${days} days` : "Save";
      save.disabled = !look.type;
      normal.hidden = !plan.rules.some((r) => r.date && r.date <= to && lastDay(r) >= from);
      rest.hidden = !look.type;
    };
    first.onchange = () => { if (first.value) { from = first.value; if (to < from) to = last.value = from; sync(); } };
    last.onchange = () => { if (last.value) { to = last.value < from ? from : last.value; last.value = to; sync(); } };
    const whole = change && change.date !== lastDay(change) ? el("button", {
      type: "button",
      onclick: () => {
        from = first.value = change.date < plan.today ? plan.today : change.date;
        to = last.value = lastDay(change);
        sync();
      },
    }, `All of ${this.shortDay(change.date)} – ${this.shortDay(lastDay(change))}`) : null;
    const rest = el("div", {},
      el("div", { class: "part" }, picker.picture), picker.fields,
      el("h3", {}, "Hours"),
      choice("Hours", [["any", "Its usual hours"], ["own", "Set hours"]], ownHours ? "own" : "any", (id_) => { ownHours = id_ === "own"; hourBox.hidden = !ownHours; }),
      hourBox);
    const form = el("form", {
      onsubmit: (ev) => {
        ev.preventDefault();
        if (look.type === "effect" && !look.effect) return fail("There are no effects to pick yet.");
        if ((look.type !== "off" || look.parts) && !ownHours && from === to && !slots.length) return fail("Nothing is scheduled this day, so set the hours.");
        const made = {
          id: newId(), name: this.lookTitle(look).slice(0, 60), enabled: true, date: from, until: to,
          days: [0, 1, 2, 3, 4, 5, 6], season: null, hours: ownHours ? hours : null, look,
        };
        // One with its own hours can go on top of another change; otherwise it replaces them.
        const others = clearDays(plan.rules, from, to, (r) => r.id === change?.id || !ownHours);
        return store([made, ...others]);
      },
    },
    el("h3", {}, change ? "Changed to" : "Change to"),
    choice("What to show", [["off", "Off"], ["color", "One color"], ["effect", "Animation or scene"]], look.type, (type) => { look.type = type; picker.show(); sync(); }),
    rest,
    el("h3", {}, "Days"),
    el("div", { class: "row" }, first, "to", last, whole),
    problem,
    el("div", { class: "row actions" }, normal,
      change ? el("button", { type: "button", onclick: () => goTo(() => this.openDay(day, null)) }, "Add another") : null,
      el("span", { class: "grow" }), save));
    dialog = this.openDialog(this.longDay(day), picker.stop, ...head, form);
    if (look.type) picker.show();
    sync();
  }

  /** Rules for a team's games, each with an effect in the team's colors. They are ordinary rules
   *  and effects from then on. */
  async addTeam() {
    let leagues;
    try {
      leagues = await this.ask("teams");
    } catch (err) {
      return this.say(err.message);
    }
    let teams = [];
    let team = null;
    let league = this.lastLeague ?? leagues[0][0];
    const looks = { day: "colors", before: "colors", during: "chase", win: "win", span: "colors" };
    const wanted = {
      day: { on: false }, before: { on: true, minutes: 60 }, during: { on: true }, win: { on: true, minutes: 120 },
      span: { on: false, ends: { before: 60, after: 0, begin: "first", finish: "last" } },
    };
    const problem = el("p", { class: "problem", role: "alert", hidden: true });
    const fail = (text) => { problem.textContent = text; problem.hidden = !text; };
    // Short words filter the league that is open. Longer ones also look through all of ESPN.
    const find = el("input", {
      type: "search", placeholder: "Search any team or league", "aria-label": "Search any team or league",
      oninput: () => { list(); clearTimeout(waiting); waiting = setTimeout(search, 500); },
    });
    const found = fadeEnds(el("div", { class: "chips picklist choice" }));
    let waiting = null;
    let everywhere = null; // the answer to a search: {text, teams, leagues} or {text, problem}
    const typed = () => find.value.trim().toLowerCase();
    const search = async () => {
      const text = typed();
      if (text.length < 3) return;
      let answer;
      try {
        answer = await this.ask("find_team", { text });
      } catch (err) {
        answer = { teams: [], leagues: [], problem: err.message };
      }
      if (text !== typed()) return;
      everywhere = { text, ...answer };
      list();
    };
    /** A team from the search, or of a league that isn't in the usual list: see if it has games. */
    const choose = async (wanted, from) => {
      fail("");
      team = null;
      showColors("Loading the team…");
      choosing = wanted;
      list();
      try {
        const answer = await this.ask("team", { league: from, team: wanted.id });
        if (choosing !== wanted) return;
        team = { ...answer, league: from };
      } catch (err) {
        if (choosing !== wanted) return;
        fail(err.message);
      }
      choosing = null;
      showColors();
      list();
    };
    let choosing = null;
    const list = () => {
      const text = typed();
      const isOn = (t, from) => String((team?.id === t.id && team.league === from) || choosing === t);
      const match = teams.filter((t) => t.name.toLowerCase().includes(text));
      const chips = match.slice(0, 60).map((t) => el("button", {
        type: "button", "aria-pressed": isOn(t, league),
        onclick: () => {
          if (!usual.has(league)) return choose(t, league);
          choosing = null;
          team = { ...t, league };
          fail("");
          list();
          return showColors();
        },
      }, t.name));
      const note = (words) => chips.push(el("span", { class: "muted" }, words));
      if (match.length > 60) note("Type a name to see more.");
      if (text.length >= 3 && everywhere?.text !== text) note("Searching…");
      else if (text.length >= 3) {
        const here = new Set(match.map((t) => t.id));
        chips.push(
          ...everywhere.leagues.map((l) => el("button", {
            type: "button",
            onclick: () => {
              if (!leagues.some(([id]) => id === l.league)) leagues.push([l.league, l.name]);
              league = l.league;
              find.value = "";
              listLeagues();
              load();
            },
          }, `${l.name} ›`)),
          ...everywhere.teams.filter((t) => t.league !== league || !here.has(t.id)).map((t) => el("button", {
            type: "button", "aria-pressed": isOn(t, t.league), onclick: () => choose(t, t.league),
          }, t.name, el("span", { class: "muted about" }, t.about))));
        if (everywhere.problem) note(everywhere.problem);
        else if (!chips.length) note("Nothing found.");
      }
      const scroll = found.scrollTop;
      found.replaceChildren(...chips);
      found.scrollTop = scroll;
    };
    const usual = new Set(leagues.map(([id]) => id));
    if (this.foundLeague && !usual.has(this.foundLeague[0])) leagues.push(this.foundLeague);
    const leagueSelect = el("select", { "aria-label": "League", onchange: (ev) => { league = leagues[ev.target.selectedIndex][0]; load(); } });
    const listLeagues = () => leagueSelect.replaceChildren(...leagues.map(([id, label]) => el("option", { selected: id === league }, label)));
    listLeagues();
    const load = async () => {
      const asked = league;
      teams = [];
      team = choosing = null;
      showColors();
      found.replaceChildren(el("span", { class: "muted" }, "Loading the teams…"));
      try {
        const answer = await this.ask("teams", { league: asked });
        if (asked !== league) return;
        teams = answer;
        list();
      } catch (err) {
        if (asked === league) found.replaceChildren(el("span", { class: "muted" }, err.message));
      }
    };
    const colorRow = el("div", { class: "row part", hidden: true });
    const showColors = (words = null) => {
      colorRow.hidden = !team && !words;
      if (words) colorRow.replaceChildren(el("span", { class: "muted" }, words));
      else if (team) colorRow.replaceChildren(sample(teamColors(team)), el("span", {}, team.name));
    };
    const hours = { day: this.evening(), span: this.evening() };
    const moments = this.momentRows(GAME_TIMES, wanted, hours, {
      day: "Team colors", span: "Team colors", before: "Team colors", during: "Moving team colors", win: "Fast, sparkling team colors",
    });
    const save = el("button", { class: "main" }, "Add");
    const { light } = this;
    /** The team's effect of this kind, made when it isn't there yet. */
    const effectFor = async (kind) => {
      const name = `${team.short} ${kind}`.slice(0, 60);
      if (light.own.some((e) => e.name === name)) return name;
      const effect = {
        id: newId(), name, width: 4, gap: 0, speed: 5, direction: "forward", soft: false, sparkle: 0,
        ...{ colors: { kind: "still" }, chase: { kind: "scroll", width: 6 }, win: { kind: "scroll", width: 6, speed: 9, sparkle: 40 } }[kind],
        colors: teamColors(team).map(rgb),
      };
      await this.ask("save_effect", { entry_id: light.entry_id, effect });
      light.own = [...light.own, effect];
      light.animations = [...light.animations, name];
      return name;
    };
    const form = el("form", {
      onsubmit: async (ev) => {
        ev.preventDefault();
        if (!team) return fail("Pick a team.");
        const chosen = ["win", "during", "before", "span", "day"].filter((id) => wanted[id].on);
        if (!chosen.length) return fail("Pick at least one moment.");
        const has = (id) => this.plan.rules.some((r) => r.game?.league === team.league && r.game.team === team.id && r.game.when === id);
        const missing = chosen.filter((id) => !has(id));
        if (!missing.length) return fail(`There are rules for ${team.name} at these moments already.`);
        save.disabled = true;
        try {
          const rules = [];
          for (const id of missing) {
            rules.push({
              id: newId(), name: `${team.short}: ${{ day: "game day", before: "before", during: "game", win: "win!", span: "around the game" }[id]}`.slice(0, 60),
              enabled: true, hours: hours[id] ?? null,
              game: { league: team.league, team: team.id, name: team.name, when: id, minutes: wanted[id].minutes ?? 60, ...wanted[id].ends },
              look: wanted[id].look ?? { type: "effect", effect: await effectFor(looks[id]), brightness: 100 },
            });
          }
          // Above the others, so a game comes before a theme.
          if (await this.saveRules([...rules, ...this.plan.rules])) {
            this.lastLeague = league;
            this.foundLeague = leagues.find(([id]) => id === league);
            return dialog.close();
          }
          fail(this.saveProblem);
        } catch (err) {
          fail(err.message);
        }
        save.disabled = false;
        return undefined;
      },
    },
    el("h2", {}, "Add a team"),
    el("div", { class: "row" }, leagueSelect, el("div", { class: "grow" }, find)),
    found, colorRow,
    el("h3", {}, "When, and what to show"), moments,
    el("p", { class: "muted" }, "At a stop the next rule that applies takes over. If there is none, the lights go off. This adds a rule for each, above your other rules. You can change them afterwards. Games come from ESPN, which only gets the league, the team and what you search for."),
    problem,
    el("div", { class: "row actions" }, el("span", { class: "grow" }),
      el("button", { type: "button", onclick: () => dialog.close() }, "Cancel"), save));
    const dialog = this.openDialog("Add a team", () => clearTimeout(waiting), form);
    return load();
  }

  /** Rules for the events of a calendar, like those for a team. */
  addCalendar() {
    const { calendars, light } = this;
    let calendar = calendars[0]?.[0];
    let text = "";
    const wanted = {
      day: { on: false }, before: { on: false, minutes: 60 },
      during: { on: true, hours: "Events that last all day have no times, so these hours are used for them:" }, after: { on: false, minutes: 60 },
      span: { on: false, ends: { before: 60, after: 0, begin: "first", finish: "last" } },
    };
    const hours = { day: this.evening(), during: this.evening(), span: this.evening() };
    const problem = el("p", { class: "problem", role: "alert", hidden: true });
    const fail = (message) => { problem.textContent = message; problem.hidden = !message; };
    const save = el("button", { class: "main" }, "Add");

    // A calendar by its link, which Home Assistant then follows by itself.
    const which = el("div", { class: "row part" });
    const listCalendars = () => {
      which.hidden = !calendars.length;
      which.replaceChildren(el("select", { "aria-label": "Calendar", onchange: (ev) => { calendar = calendars[ev.target.selectedIndex][0]; } },
        ...calendars.map(([id, label]) => el("option", { selected: id === calendar }, label))),
      el("button", { type: "button", "aria-expanded": String(!importBox.hidden), onclick: () => { importBox.hidden = !importBox.hidden; listCalendars(); } }, "Import from a link"));
    };
    const linkName = el("input", { type: "text", maxLength: 60, "aria-label": "Name of the calendar", placeholder: "Name, for example: Family" });
    const link = el("input", { type: "text", inputMode: "url", maxLength: 2000, "aria-label": "Link to the calendar", placeholder: "webcal://… or https://…", autocomplete: "off" });
    const linkProblem = el("p", { class: "problem", role: "alert", hidden: true });
    const importButton = el("button", { type: "button", class: "main", onclick: () => bring() }, "Import");
    const bring = async () => {
      const wrong = (message) => { linkProblem.textContent = message; linkProblem.hidden = !message; };
      if (!link.value.trim() || !linkName.value.trim()) return wrong("Fill in the name and the link.");
      wrong("");
      importButton.disabled = true;
      importButton.textContent = "Importing…";
      try {
        const found = await this.ask("import_calendar", { name: linkName.value.trim(), url: link.value.trim() });
        calendars.push([found.calendar, found.name]);
        calendar = found.calendar;
        link.value = linkName.value = "";
        importBox.hidden = true;
        listCalendars();
      } catch (err) {
        wrong(err.message);
      }
      importButton.disabled = false;
      importButton.textContent = "Import";
      return undefined;
    };
    const importBox = el("div", { class: "importbox", hidden: calendars.length > 0 },
      el("div", {}, linkName), el("div", { class: "part" }, link),
      el("ul", { class: "plain muted" },
        el("li", {}, el("strong", {}, "Google"), ": on a computer, open Google Calendar's settings, pick the calendar and copy “Secret address in iCal format”."),
        el("li", {}, el("strong", {}, "Apple"), ": in Calendar, open the calendar's sharing settings, turn on Public Calendar and copy its link. Anyone with that link can see the calendar."),
        el("li", {}, el("strong", {}, "Outlook and others"), ": publish the calendar and copy the ICS link.")),
      el("p", { class: "muted" }, "The calendar is added to Home Assistant, which looks for changes once a day."),
      linkProblem, el("div", { class: "row" }, importButton));
    listCalendars();

    const form = el("form", {
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        if (link.value.trim()) return bring();
        if (!calendar) return fail("Import a calendar first.");
        // The shorter moments first, so they come before the whole day.
        const chosen = ["before", "after", "during", "span", "day"].filter((id) => wanted[id].on);
        if (!chosen.length) return fail("Pick at least one moment.");
        const kind = (id) => (id === "during" ? "event" : id);
        const missing = chosen.filter((id) => !this.plan.rules.some(({ event }) => event?.calendar === calendar
          && event.text.toLowerCase() === text.toLowerCase() && event.when === kind(id)));
        if (!missing.length) return fail("There are rules for these events at these moments already.");
        const title = (text || calendars.find(([id]) => id === calendar)[1]).slice(0, 40);
        save.disabled = true;
        try {
          if (!light.links.events) {
            const links = { ...light.links, events: true };
            await this.ask("save_links", { entry_id: light.entry_id, ...links });
            light.links = links;
          }
          const rules = missing.map((id) => ({
            id: newId(), name: `${title}: ${{ day: "all day", before: "before", during: "during", after: "after", span: "around it" }[id]}`, enabled: true, hours: hours[id] ?? null,
            event: { calendar, text, when: kind(id), before: 0, after: 0, ...wanted[id].ends, ...(wanted[id].minutes ? { [id]: wanted[id].minutes } : {}) },
            look: wanted[id].look,
          }));
          if (await this.saveRules([...rules, ...this.plan.rules])) return dialog.close();
          fail(this.saveProblem);
        } catch (err) {
          fail(err.message);
        }
        save.disabled = false;
        return undefined;
      },
    },
    el("h2", {}, "Add a calendar"), which, importBox,
    el("div", { class: "part" }, el("input", {
      type: "text", maxLength: 100, "aria-label": "Words in the title", placeholder: "Only events with these words (optional)",
      oninput: (ev) => { text = ev.target.value.trim(); },
    })),
    el("h3", {}, "When, and what to show"), this.momentRows(EVENT_TIMES, wanted, hours),
    el("p", { class: "muted" }, `At a stop the next rule that applies takes over. If there is none, the lights go off. This adds a rule for each, above your other rules. You can change them afterwards.${light.links.events ? "" : " It also turns on “Let calendar events control the lights” in House setup."}`),
    problem,
    el("div", { class: "row actions" }, el("span", { class: "grow" }),
      el("button", { type: "button", onclick: () => dialog.close() }, "Cancel"), save));
    const dialog = this.openDialog("Add a calendar", () => {}, form);
    return dialog;
  }

  /** Add or change a rule for normal days. */
  editRule(given = null) {
    const isNew = !given?.id;
    const rule = structuredClone({
      id: newId(), name: "", enabled: true, date: null, days: [0, 1, 2, 3, 4, 5, 6], season: null,
      hours: given ? null : this.evening(), event: null,
      ...given,
      look: { type: "color", rgb: [255, 170, 80], effect: "", brightness: 100, ...given?.look },
    });
    const look = rule.look;
    const hours = rule.hours ?? this.evening();
    const season = rule.season ?? { from: "12-01", to: "12-31" };
    const problem = el("p", { class: "problem", role: "alert", hidden: true });
    const fail = (text) => { problem.textContent = text; problem.hidden = false; };
    const name = el("input", {
      type: "text", maxLength: 60, value: rule.name, "aria-label": "Name", placeholder: "For example: Every night",
    });
    const picker = this.lookFields(look);
    const hourBox = this.hourFields(hours);
    let ownHours = Boolean(rule.hours);
    hourBox.hidden = !ownHours;

    const dayBox = el("div", { class: "chips" }, ...DAYS.map((label, i) => el("button", {
      type: "button", class: "pickday", "aria-pressed": String(rule.days.includes(i)), "aria-label": label,
      onclick: (ev) => {
        rule.days = rule.days.includes(i) ? rule.days.filter((d) => d !== i) : [...rule.days, i].sort();
        ev.target.setAttribute("aria-pressed", String(rule.days.includes(i)));
      },
    }, label.slice(0, 3))));
    const dateField = (label, key) => {
      const month = el("select", { "aria-label": `${label} month` }, ...MONTHS.map((m, i) => el("option", { value: i + 1, selected: i + 1 === Number(season[key].slice(0, 2)) }, m)));
      const day = el("input", { type: "number", min: 1, max: 31, value: Number(season[key].slice(3)), "aria-label": `${label} day` });
      const sync = () => {
        const most = new Date(Date.UTC(2024, Number(month.value), 0)).getUTCDate(); // a leap year
        day.value = Math.max(1, Math.min(most, Math.round(Number(day.value)) || 1));
        season[key] = `${month.value.padStart(2, "0")}-${day.value.padStart(2, "0")}`;
      };
      month.onchange = day.onchange = sync;
      return el("div", { class: "row moment" }, el("span", { class: "word" }, label), month, day);
    };
    const seasonBox = el("div", {}, dateField("From", "from"), dateField("Until", "to"));
    let seasonal = Boolean(rule.season);
    seasonBox.hidden = !seasonal;

    // Following a calendar, instead of days and season.
    const { calendars } = this;
    const event = { calendar: calendars[0]?.[0] ?? "", text: "", when: "event", before: 0, after: 0, begin: "first", finish: "last", ...rule.event };
    if (event.calendar && !calendars.some(([id]) => id === event.calendar)) calendars.push([event.calendar, event.calendar]);
    let follows = Boolean(rule.event);
    // Made with "Add a team"; the team itself stays.
    const game = rule.game && Object.assign(rule.game, { before: 60, after: 0, begin: "first", finish: "last", ...rule.game });
    const minutes = (key, label) => el("label", { class: "field" }, el("input", {
      type: "number", min: 0, max: 720, value: event[key], "aria-label": label,
      onchange: (ev) => { event[key] = Math.max(0, Math.min(720, Math.round(Number(ev.target.value)) || 0)); showHours(); },
    }), label);
    const aroundFields = { before: minutes("before", "min before"), after: minutes("after", "min after") };
    const around = el("div", { class: "row part" }, aroundFields.before, aroundFields.after);
    const allDay = el("p", { class: "muted under-chips" }, "Events that last all day have no times, so these hours are used for them:");
    const eventBox = el("div", {},
      el("div", { class: "row part" }, el("select", { "aria-label": "Calendar", onchange: (ev) => { event.calendar = calendars[ev.target.selectedIndex][0]; } },
        ...calendars.map(([id, label]) => el("option", { selected: id === event.calendar }, label)))),
      el("div", { class: "part" }, el("input", {
        type: "text", maxLength: 100, value: event.text, "aria-label": "Words in the title", placeholder: "Words in the title, for example: Seahawks",
        oninput: (ev) => { event.text = ev.target.value.trim(); },
      })),
      el("p", { class: "muted under-chips" }, "Capitals don't matter. Leave it empty for every event in this calendar."));
    const dayPart = el("div", {}, dayBox, el("div", { class: "part" },
      choice("Time of year", [["all", "All year"], ["season", "Part of the year"]], seasonal ? "season" : "all", (id) => { seasonal = id === "season"; seasonBox.hidden = !seasonal; }),
      seasonBox));
    const hourPart = el("div");
    const gameMinutes = game && el("label", { class: "field part" }, el("input", {
      type: "number", min: 1, max: 720, value: game.minutes, "aria-label": "Minutes",
      onchange: (ev) => { game.minutes = Math.max(1, Math.min(720, Math.round(Number(ev.target.value)) || 60)); ev.target.value = game.minutes; showGame(); },
    }), "minutes");
    const gameSpan = el("div", { class: "span" });
    const hourTitle = el("h3", {}, "Hours");
    const showGame = () => {
      const texts = startStop(game.when, game.minutes, "game");
      gameSpan.replaceChildren(...(texts ? startStopRows(texts) : game.when === "span" ? [this.spanFields(hours, game, "game")] : []));
      gameMinutes.hidden = !["before", "win"].includes(game.when);
      hourTitle.hidden = hourPart.hidden = game.when !== "day";
    };
    const gameBox = game && el("div", {}, el("p", {}, game.name),
      choice("Moment", GAME_TIMES, game.when, (id) => { game.when = id; showGame(); }), gameMinutes, gameSpan);
    const eventSpan = el("div", { class: "span" });
    const showHours = () => {
      const mode = follows && event.when !== "day" ? event.when : ownHours ? "own" : "any";
      const texts = startStop(mode, event[mode], "event");
      eventSpan.replaceChildren(...(mode === "span" ? [this.spanFields(hours, event, "event")] : texts ? startStopRows(texts) : []));
      for (const key of ["before", "after"]) aroundFields[key].querySelector("input").value = event[key];
      allDay.hidden = mode !== "event";
      for (const key of ["before", "after"]) aroundFields[key].hidden = mode !== "event" && mode !== key;
      around.hidden = !["event", "before", "after"].includes(mode);
      hourBox.hidden = !["event", "own"].includes(mode);
      hourPart.replaceChildren(choice("Hours", [
        ...(follows ? [["event", "During the event"], ["before", "Before it"], ["after", "After it"], ["span", "From before to after"]] : []),
        ["own", "Set hours"], ["any", "Whenever the lights are scheduled on"],
      ], mode, (id) => {
        event.when = ["event", "before", "after", "span"].includes(id) ? id : "day";
        if (event.when === "day") ownHours = id === "own";
        if (id in aroundFields && !event[id]) event[id] = 60;
        if (id === "span" && !event.before) event.before = 60;
        showHours();
      }), around, eventSpan, allDay, hourBox);
    };
    const showDays = () => {
      dayPart.hidden = follows;
      eventBox.hidden = !follows;
      showHours();
    };
    const canFollow = follows || (this.light.links.events && calendars.length);
    showDays();
    if (game) showGame();

    const close = () => dialog.close();
    const save = el("button", { class: "main" }, "Save");
    const store = async (rules) => {
      save.disabled = true;
      if (await this.saveRules(rules)) return close();
      save.disabled = false;
      return fail(this.saveProblem);
    };
    const form = el("form", {
      onsubmit: (ev) => {
        ev.preventDefault();
        if (!rule.days.length && !follows) return fail("Pick at least one day of the week.");
        if (follows && event.when in aroundFields && !event[event.when]) return fail("Set at least one minute.");
        if (look.type === "effect" && !look.effect) return fail("There are no effects to pick yet.");
        const { colors, ...clean } = rule;
        Object.assign(clean, {
          name: name.value.trim() || this.lookTitle(look).slice(0, 60),
          hours: game && game.when !== "day" ? (game.when === "span" ? hours : null)
            : follows && event.when !== "day" ? (event.when in aroundFields ? null : hours) : ownHours ? hours : null,
          season: seasonal && !follows && !game ? season : null,
          event: follows ? event : null,
        });
        if (follows) clean.days = [0, 1, 2, 3, 4, 5, 6];
        // New ones go first, so they show up right away.
        return store(isNew ? [clean, ...this.plan.rules] : this.plan.rules.map((r) => (r.id === clean.id ? clean : r)));
      },
    },
    el("h2", {}, isNew ? "New rule" : "Edit rule"),
    picker.picture,
    el("h3", {}, "What to show"),
    choice("What to show", [["color", "One color"], ["effect", "Animation or scene"], ["off", "Off"]], look.type, (id) => { look.type = id; picker.show(); }),
    picker.fields,
    el("h3", {}, "When"),
    game ? gameBox : null,
    canFollow && !game ? choice("When", [["days", "Certain days"], ["event", "A calendar event"]], follows ? "event" : "days", (id) => { follows = id === "event"; showDays(); }) : null,
    game ? null : canFollow ? el("div", { class: "part" }, dayPart, eventBox) : dayPart,
    hourTitle, hourPart,
    el("h3", {}, "Name"), name,
    el("p", { class: "muted" }, "A color or scene you pick by hand stays until the calendar's next change."), problem,
    el("div", { class: "row actions" },
      isNew ? null : el("button", { type: "button", onclick: () => store(this.plan.rules.filter((r) => r.id !== rule.id)) }, "Delete"),
      el("span", { class: "grow" }),
      el("button", { type: "button", onclick: close }, "Cancel"), save));
    const dialog = this.openDialog("Rule", picker.stop, form);
    picker.show();
  }
}

const PANEL_STYLES = `
  :host { background: var(--primary-background-color); min-height: 100vh; }
  header { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; min-height: 56px; padding: 8px 16px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); }
  header button, header select { border-color: transparent; }
  header select { color: var(--primary-text-color); }
  h1 { font-size: 20px; font-weight: 400; margin: 0; flex: 1; }
  h2 { font-size: 18px; font-weight: 500; margin: 0 0 8px; }
  h3 { font-size: 15px; font-weight: 500; margin: 16px 0 8px; }
  .categories { margin-bottom: 12px; }
  .categories button[aria-pressed=true] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  nav { display: flex; gap: 4px; }
  nav button { opacity: .8; } nav button[aria-selected=true] { opacity: 1; border-color: currentColor; }
  main { max-width: 1000px; margin: 0 auto; padding: 16px; display: grid; gap: 16px; }
  main > * { min-width: 0; }
  section, .box { background: var(--ha-card-background, var(--card-background-color)); border: 1px solid var(--line); border-radius: 12px; padding: 16px; }
  p { margin: 0 0 12px; }
  .stage { background: var(--solid); padding: 8px; position: sticky; top: 0; z-index: 1; align-self: start; } .stage.small .turn { display: none; }
  summary { font-size: 18px; font-weight: 500; cursor: pointer; }
  .palette button { touch-action: none; cursor: grab; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
  .ghost { position: fixed; left: 0; top: 0; z-index: 3; pointer-events: none; margin: -44px 0 0 -30px; padding: 6px 14px; border-radius: 18px; background: var(--primary-color); color: var(--text-primary-color, #fff); width: fit-content; }
  .detail { gap: 8px 12px; } .detail input[type=range] { width: 110px; } .stepper { display: inline-flex; align-items: center; gap: 8px; } .stepper button { padding: 0 14px; font-size: 20px; } .stepper span { min-width: 62px; text-align: center; }
  .bar { padding: 8px 8px 0; min-height: 44px; }
  section > .row + .chips { margin-top: 12px; }
  .colors { display: flex; align-items: center; gap: 24px; margin-top: 16px; }
  .wheel { position: relative; flex: none; width: 200px; height: 200px; border-radius: 50%; cursor: crosshair; touch-action: none;
    background: radial-gradient(closest-side, #fff, transparent), conic-gradient(from 90deg, #f00, #ff0, #0f0, #0ff, #00f, #f0f, #f00); }
  .wheel:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 4px; }
  .dot-mark { position: absolute; width: 28px; height: 28px; margin: -14px; border-radius: 50%; border: 3px solid #fff; box-shadow: 0 0 4px rgba(0,0,0,.7); pointer-events: none; }
  .swatch[aria-pressed=true] { outline: 3px solid var(--primary-color); outline-offset: 2px; } .add { font-size: 20px; }
  .setting { width: 96px; } .amount { width: 64px; text-align: right; } .choice + .row { margin-top: 12px; } div + div > .choice:first-child { margin-top: 12px; }
  .effect-view { position: sticky; top: -4px; z-index: 1; }
  .swatch { width: 40px; height: 40px; border-radius: 50%; padding: 0; border-color: color-mix(in srgb, var(--primary-text-color) 35%, transparent); }
  input[type=checkbox] { width: 20px; height: 20px; accent-color: var(--primary-color); }
  .pieces { list-style: none; margin: 12px 0; padding: 0; }
  .pieces li { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; padding: 10px 0; border-top: 1px solid var(--line); }
  .pieces .grow { flex: 1; min-width: 140px; }
  .check { width: fit-content; cursor: pointer; }
  .dot { width: 14px; height: 14px; border-radius: 50%; border: 1px solid var(--line); }
  .field { display: flex; align-items: center; gap: 6px; }
  .tools { display: flex; gap: 4px; } .tools button { padding: 6px 12px; }
  .handle { border: 0; padding: 6px 8px; margin-left: -8px; font-size: 20px; line-height: 1; color: var(--secondary-text-color); cursor: grab; touch-action: none; user-select: none; -webkit-user-select: none; }
  .dragging { position: relative; z-index: 1; background: var(--solid); box-shadow: 0 2px 12px rgba(0,0,0,.45); }
  .dragging .handle { cursor: grabbing; }
  .swatches { display: grid; grid-template-columns: repeat(var(--across), 40px); gap: 10px; width: fit-content; } .savecolor { margin-top: 12px; }
  .tabbed { padding: 0; overflow: hidden; } .pane { padding: 16px; } .pane .colors { margin: 0; } .pane > div > .choice:first-child { margin-top: 0; }
  .panetabs { display: flex; border-bottom: 1px solid var(--line); }
  .panetabs button { flex: 1 1 0; min-width: 0; min-height: 50px; padding: 6px 4px; font-weight: 500; border: 0; border-radius: 0; border-bottom: 3px solid transparent; border-top: 3px solid transparent; color: var(--secondary-text-color); }
  .panetabs button[aria-selected=true] { color: var(--primary-text-color); border-bottom-color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 14%, transparent); }
  .panetabs button:focus-visible { outline-offset: -3px; }
  .row.wholeonly > .grow { min-width: 260px; }
  .panetabs .cannot { opacity: .45; }
  .scopebar { padding: 12px 16px; } .scopebar > .muted { margin-bottom: 8px; } .scopebar + .panetabs { border-top: 1px solid var(--line); }
  .animations h3 { margin: 0; } .animations .chips { margin-top: 10px; } .animations .chips + .row { margin-top: 24px; } .animations > .muted { margin: 4px 0 0; }
  dialog.wide { width: min(760px, calc(100vw - 16px)); } .transport { padding: 8px 0; background: var(--solid); } .time { min-width: 104px; text-align: right; font-variant-numeric: tabular-nums; }
  .steps { display: flex; overflow-x: auto; scrollbar-width: thin; border: 1px solid var(--line); }
  .steps button { flex: 1 0 64px; display: grid; gap: 2px; justify-items: center; padding: 0 0 6px; border: 0; border-radius: 0; } .steps button + button { border-left: 1px solid var(--line); }
  .steps .sample { width: 100%; height: 14px; border: 0; border-radius: 0; } .steps .muted { font-size: 12px; }
  .steps button[aria-pressed=true] { background: color-mix(in srgb, var(--primary-color) 22%, transparent); box-shadow: inset 0 -3px var(--primary-color); } .steps button.playing { background: color-mix(in srgb, var(--primary-text-color) 14%, transparent); } .steps button:focus-visible { outline-offset: -3px; }
  .pickrow { border: 0; border-radius: 8px; padding: 2px 4px; text-align: left; }
  .darken { margin-top: 12px; } .under-chips { margin: 12px 0 0; } .ranges { width: 180px !important; }
  .partrow { border-top: 1px solid var(--line); padding: 12px 0; } .partrow .colors { margin: 12px 0 0; }
  .pieces input[type=text] { display: block; margin-top: 6px; max-width: 260px; }
  .place { flex-basis: 100%; padding-left: 36px; } .place p { flex-basis: 100%; margin: 0; } .pieces .string { border-top: 2px solid var(--primary-color); }
  .effects .strip { margin-top: 12px; } .effects .strip + .chips { margin-top: 12px; }
  .picklist { max-height: 32vh; overflow-y: auto; margin-top: 12px; padding: 3px; } input[type=search] { max-width: 100%; }
  .setup { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; } .setup svg { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
  .under { margin: 4px 8px 4px; } .last { margin-bottom: 0; }
  h2.grow { margin: 0; } .grow { flex: 1; min-width: 0; }
  .calendar { display: grid; gap: 16px; } .calendar > * { min-width: 0; }
  .monthbar { margin-bottom: 12px; gap: 8px; }
  .month { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
  .weekday { text-align: center; font-size: 13px; color: var(--secondary-text-color); }
  .day { border-radius: 8px; min-height: 84px; padding: 6px; display: flex; flex-direction: column; align-items: stretch; justify-content: flex-start; gap: 3px; text-align: left; }
  .day.other { opacity: .45; } .day.today .number { color: var(--primary-color); font-weight: 700; }
  .hint { margin: 12px 0 0; }
  .number { display: flex; justify-content: space-between; font-size: 13px; }
  .entry { display: flex; align-items: center; gap: 5px; min-width: 0; }
  .label { font-size: 12px; line-height: 1.3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sample { flex: none; width: 14px; height: 14px; border-radius: 4px; border: 1px solid var(--line); }
  .list { list-style: none; margin: 0; padding: 0; }
  .list li { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; padding: 10px 0; border-top: 1px solid var(--line); }
  .list li:first-child { border-top: 0; } .list .sample { width: 24px; height: 24px; }
  .list .grow { min-width: 180px; } .list .disabled > :not(.tools) { opacity: .5; }
  dialog { width: min(560px, calc(100vw - 16px)); max-height: calc(100dvh - 32px); padding: 16px; border: 1px solid var(--line); border-radius: 16px; background: var(--solid); color: var(--primary-text-color); }
  dialog::backdrop { background: rgba(0,0,0,.55); }
  dialog .house, dialog .house.space { max-height: 20vh; } dialog.wide .house.picking { max-height: 24vh; }
  .stage .house:not(.building) { max-height: 22vh; } .stage .house.picking { max-height: 34vh; }
  .pickday[aria-pressed=true] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .part { margin-top: 12px; } .part select { max-width: 100%; }
  .small .wheel { width: 130px; height: 130px; } .colors.small { margin: 12px 0; }
  .importbox { margin-top: 12px; padding: 12px; border: 1px solid var(--line); border-radius: 12px; } .importbox ul { margin: 12px 0; } .importbox li { margin-top: 4px; }
  .about { margin-left: 6px; font-size: 12px; } button[aria-pressed=true] .about { color: inherit; }
  .rules { margin-top: 14px; } .help { width: 32px; height: 32px; min-height: 0; padding: 0; border-radius: 50%; } .help[aria-expanded=true] { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .span { margin: 10px 0 0; } .span strong { display: inline-block; min-width: 52px; } .spanside + .spanside { margin-top: 14px; }
  .momentrow { padding: 6px 0; } .momentrow + .momentrow { border-top: 1px solid var(--line); } .momentmore { padding: 0 0 8px 32px; } ul.plain { margin: 0; padding-left: 20px; }
  .moment { margin-top: 8px; } .word { width: 44px; }
  input[type=text], input[type=time], input[type=date] { background: var(--primary-background-color); border: 1px solid var(--line); border-radius: 8px; min-height: 36px; padding: 4px 10px; }
  input[type=text] { width: 100%; }
  .problem { color: var(--bad, var(--error-color, #db4437)); margin: 12px 0 0; } .actions { position: sticky; bottom: -16px; margin: 16px -16px -16px; padding: 12px 16px; background: inherit; border-top: 1px solid var(--line); z-index: 1; }
  dialog form { background: inherit; } .actions .grow { min-width: 0; flex-basis: 0; }
  dialog::before, dialog:not(:has(.actions))::after { content: ""; display: block; position: sticky; z-index: 1; height: 36px; margin: 0 -16px; pointer-events: none; opacity: 0; }
  dialog::before { top: -16px; margin-top: -16px; margin-bottom: -20px; background: linear-gradient(var(--solid), transparent); }
  dialog:not(:has(.actions))::after { bottom: -16px; margin-top: -20px; margin-bottom: -16px; background: linear-gradient(transparent, var(--solid)); }
  .actions::before, .effect-view::after { content: ""; position: absolute; left: 0; right: 0; height: 36px; pointer-events: none; opacity: 0; }
  .actions::before { bottom: 100%; background: linear-gradient(transparent, var(--solid)); }
  .effect-view::after { top: 100%; background: linear-gradient(var(--solid), transparent); }
  dialog.more-above:not(:has(.effect-view))::before, dialog.more-below::after, dialog.more-below .actions::before, dialog.more-above .effect-view::after { opacity: 1; }
  .toast { border: 1px solid var(--line); box-shadow: 0 2px 12px rgba(0,0,0,.45); position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); max-width: 90vw; padding: 12px 18px; border-radius: 8px; background: #323232; color: #fff; z-index: 2; }
  @media (max-width: 600px) { header { padding: 8px; gap: 8px; } nav button { padding: 0 10px; } main { padding: 8px; gap: 8px; } section { padding: 12px; } section.tabbed { padding: 0; } .pane, .scopebar { padding: 12px; } .panetabs button { font-size: 15px; } .stage .house:not(.building) { max-height: 19vh; } .stage .house.picking { max-height: 30vh; } .stage .house.building { max-height: 26vh; } .colors { flex-direction: column; } .calendar { gap: 8px; } .day { min-height: 58px; padding: 4px; } .day .label { display: none; } .entry { display: inline-flex; } .list .grow { min-width: 60%; } }
`;

class EavesCard extends EavesBase {
  static getStubConfig() { return {}; }

  setConfig(config) {
    this.config = config;
    if (!this.lights) return;
    this.light = this.choose(this.lights);
    this.build();
    this.subscribe();
  }

  getCardSize() { return 5; }

  choose(lights) {
    const entity = this.config?.entity;
    return entity ? lights.find((l) => l.entity_id === entity) : super.choose(lights);
  }

  say(text) { if (this.now) this.now.textContent = text; }

  build() {
    this.view = this.power = null;
    const card = el("ha-card");
    this.shadowRoot.replaceChildren(el("style", {}, STYLES, `
      ha-card { padding: 12px; display: grid; gap: 12px; }
      .open { cursor: pointer; border-radius: 12px; } ha-card > * { min-width: 0; }
      .title { font-size: 18px; font-weight: 500; }`), card);
    if (!this.light) {
      card.append(this.config?.entity ? `${this.config.entity} isn't an eave light.` : "No Govee Eave Lights are set up.");
      return;
    }
    this.now = el("span", { class: "muted" });
    this.chips = el("div", { class: "chips" });
    this.tabs = fadeEnds(el("div", { class: "strip choice", role: "group", "aria-label": "Effect groups" }));
    this.makeView("Your house with its lights");
    this.view.setHouse(this.light.house);
    card.append(
      el("div", { class: "row" }, el("span", { class: "title grow" }, this.config?.title ?? this.light.name), this.now),
      this.light.lights ? el("div", {
        class: "open", role: "link", tabindex: 0, "aria-label": "Open the Eave lights page",
        onkeydown: (ev) => { if (ev.key === "Enter" && ev.target === ev.currentTarget) ev.target.click(); },
        onclick: (ev) => {
          // Not after turning the house.
          if (this.view.dragged || ev.target.closest(".turn")) return;
          history.pushState(null, "", "/govee-eaves");
          window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
        },
      }, this.view.box) : "",
      this.basics(), this.tabs, this.chips,
    );
    this.update();
    this.showLive();
  }

  update() {
    if (!this.power) return;
    this.syncBasics();
    const now = this.nowPlaying();
    this.now.textContent = now;
    const tabs = this.effectTabs().filter((t) => t.effects.length && (t.id === "favorites" || t.group?.card));
    const open = tabs.find((t) => t.id === this.effectTab) ?? tabs[0];
    this.tabs.hidden = tabs.length < 2;
    const scroll = this.tabs.scrollLeft;
    this.tabs.replaceChildren(...tabs.map((t) => el("button", {
      "aria-pressed": String(t === open), onclick: () => { this.effectTab = t.id; this.update(); },
    }, t.name)));
    this.tabs.scrollLeft = scroll;
    this.chips.replaceChildren(...(open?.effects ?? []).map((name) => el("span", { class: `chip${now === name ? " on" : ""}` },
      el("button", { class: "name", "aria-pressed": String(now === name), onclick: () => this.turn(true, { effect: name }) }, name))));
    this.chips.hidden = !open;
  }

  showLive() {
    if (!this.view || !this.live) return;
    this.drawLive();
    this.syncBasics();
  }
}

// The page and the card load the same file, which may run more than once. The page's name
// carries the version (see panel.py).
const VERSION = new URL(import.meta.url).searchParams.get("v") ?? "dev";
const PANEL = `govee-eaves-panel-${VERSION.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "govee-eaves-card")) {
  window.customCards.push({
    type: "govee-eaves-card",
    name: "Eave lights",
    description: "Your house with its lights, on/off, brightness, and your favorites and effect groups.",
    preview: true,
  });
}
// Home Assistant replaces the browser's list of elements while it starts. From the cache this
// file can be here sooner, and what it adds before that isn't found on dashboards.
Promise.race([
  customElements.whenDefined("home-assistant"),
  new Promise((resolve) => { setTimeout(resolve, 5000); }),
]).then(() => {
  for (const [name, element] of [[PANEL, EavesPanel], ["govee-eaves-card", EavesCard]]) {
    if (window.customElements.get(name)) continue;
    try {
      window.customElements.define(name, element);
    } catch (err) {
      console.warn(`${name} is there already, from another version. Reload the page.`, err);
    }
  }
});
