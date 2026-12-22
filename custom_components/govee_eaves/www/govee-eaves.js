// The Eave lights page and dashboard card. Plain JavaScript: no build step, no downloads.

const PIECES = {
  straight: { label: "Straight run", bulbs: true },
  peak: { label: "Peak (upside-down V)", bulbs: true, angle: true },
  slope_up: { label: "Slope up", bulbs: true, angle: true },
  slope_down: { label: "Slope down", bulbs: true, angle: true },
  up: { label: "Straight up", bulbs: true },
  down: { label: "Straight down", bulbs: true },
  corner: { label: "House corner" },
  gap: { label: "Gap without lights", length: true },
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

function svg(tag, attrs = {}) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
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

/** Walk along the pieces and place every bulb. One unit is the gap between two bulbs. */
function layout(house) {
  let x = 0;
  let y = 0;
  const parts = [[[0, 0]]]; // roof lines; a gap starts a new one
  const corners = [];
  const bulbs = [];
  const owner = [];
  house.pieces.forEach((piece, index) => {
    const line = () => parts[parts.length - 1];
    const walk = (count, dx, dy) => {
      for (let i = 0; i < count; i++) {
        bulbs.push([x + dx * (i + 0.5), y + dy * (i + 0.5)]);
        owner.push(index);
      }
      x += dx * count;
      y += dy * count;
      line().push([x, y]);
    };
    const a = ((piece.angle ?? 35) * Math.PI) / 180;
    const n = piece.bulbs || 0;
    if (piece.type === "straight") walk(n, 1, 0);
    else if (piece.type === "slope_up") walk(n, Math.cos(a), -Math.sin(a));
    else if (piece.type === "slope_down") walk(n, Math.cos(a), Math.sin(a));
    else if (piece.type === "up") walk(n, 0, -1);
    else if (piece.type === "down") walk(n, 0, 1);
    else if (piece.type === "peak") {
      const [dx, dy, half] = [Math.cos(a), Math.sin(a), n / 2];
      for (let i = 0; i < n; i++) {
        const d = i + 0.5;
        bulbs.push([x + dx * d, y - dy * (d <= half ? d : n - d)]);
        owner.push(index);
      }
      line().push([x + dx * half, y - dy * half]);
      x += dx * n;
      line().push([x, y]);
    } else if (piece.type === "corner") {
      corners.push([x + 0.5, y]);
      x += 1;
      line().push([x, y]);
    } else if (piece.type === "gap") {
      x += piece.length || 4;
      parts.push([[x, y]]);
    }
  });
  if (house.from_right) {
    for (const p of [...parts.flat(), ...corners, ...bulbs]) p[0] = -p[0];
  }
  return { parts, corners, bulbs, owner };
}

/** Draws the house and colors its bulbs. */
class HouseView {
  constructor(label) {
    this.root = svg("svg", { class: "house", role: "img", "aria-label": label });
    this.dots = [];
  }

  setHouse(house) {
    const { parts, corners, bulbs, owner } = layout(house);
    this.owner = owner;
    const all = [...parts.flat(), ...bulbs];
    const xs = all.map((p) => p[0]);
    const ys = all.map((p) => p[1]);
    const [minX, maxX] = [Math.min(...xs), Math.max(...xs)];
    const [minY, maxY] = [Math.min(...ys), Math.max(...ys)];
    const width = Math.max(12, maxX - minX);
    const wall = Math.max(5, width * 0.15);
    const ground = maxY + wall;
    const pad = Math.max(2, width * 0.04);
    this.root.replaceChildren();
    const box = [minX - pad, minY - pad * 1.5, width + pad * 2, ground - minY + pad * 1.5 + 0.8];
    this.root.setAttribute("viewBox", box.map((v) => v.toFixed(2)).join(" "));

    for (const part of parts) {
      const points = [...part, [part[part.length - 1][0], ground], [part[0][0], ground]];
      this.root.append(svg("polygon", { points: points.map((p) => p.join(",")).join(" "), class: "wall" }));
    }
    for (const [cx, cy] of corners) {
      this.root.append(svg("line", { x1: cx, x2: cx, y1: cy, y2: ground, class: "corner" }));
    }
    // A few windows so it reads as a house.
    for (const part of parts) {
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
    }
    for (const part of parts) {
      this.root.append(svg("polyline", { points: part.map((p) => p.join(",")).join(" "), class: "roof" }));
    }
    this.root.append(svg("line", { x1: box[0], x2: box[0] + box[2], y1: ground, y2: ground, class: "ground" }));
    const glow = svg("g", { class: "glow" });
    const core = svg("g");
    this.dots = bulbs.map(([cx, cy]) => {
      const pair = [svg("circle", { cx, cy: cy + 0.5, r: 0.85 }), svg("circle", { cx, cy: cy + 0.4, r: 0.38 })];
      glow.append(pair[0]);
      core.append(pair[1]);
      return pair;
    });
    this.root.append(glow, core);
  }

  /** colors: one hex color per bulb, or null where it isn't known. */
  setColors(colors, brightness = 255) {
    const strength = 0.35 + (0.65 * brightness) / 255;
    this.dots.forEach(([glow, core], i) => {
      const color = colors[i] ?? null;
      const lit = color !== null && color !== "000000";
      core.setAttribute("fill", `#${lit ? color : color === null ? UNKNOWN : OFF}`);
      core.setAttribute("opacity", lit ? strength : 0.8);
      glow.setAttribute("fill", lit ? `#${color}` : "none");
      glow.setAttribute("opacity", strength * 0.45);
    });
  }
}

/** Plays an animation or scene on a house view. The frames come from Home Assistant. */
class Player {
  constructor(view, ask) {
    this.view = view;
    this.ask = ask;
    this.cache = new Map();
  }

  /** Resolves to true once it plays, or false when its colors aren't known. */
  async play(name, brightness = 255) {
    this.brightness = brightness;
    if (this.name === name) return this.playing;
    this.stop();
    this.name = name;
    this.playing = this.start(name);
    return this.playing;
  }

  async start(name) {
    if (!this.cache.has(name)) {
      const answer = await this.ask("preview", { effect: name }).catch(() => ({}));
      this.cache.set(name, answer);
      if (this.cache.size > 8) this.cache.delete(this.cache.keys().next().value);
    }
    if (this.name !== name) return false;
    const { frames, interval } = this.cache.get(name) ?? {};
    if (!frames) return false;
    let step = 0;
    const draw = () => this.view.setColors(frames[step++ % frames.length], this.brightness);
    draw();
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      this.timer = setInterval(draw, interval * 1000);
    }
    return true;
  }

  stop() {
    clearInterval(this.timer);
    this.name = this.playing = null;
  }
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

const STYLES = `
  :host { display: block; color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif); -webkit-font-smoothing: antialiased; }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .sky { background: linear-gradient(#10162e, #232c54); border-radius: 12px; overflow: hidden; }
  .house { display: block; width: 100%; max-height: 46vh; }
  .wall { fill: #2f3963; } .window { fill: #ffd68a; opacity: .28; }
  .corner { stroke: #1d2546; stroke-width: .25; } .ground { stroke: #141a35; stroke-width: 1.6; }
  .roof { fill: none; stroke: #c9d0ea; stroke-width: .42; stroke-linejoin: round; stroke-linecap: round; }
  .glow { filter: blur(.4px); }
  button, input, select { font: inherit; color: inherit; }
  button { cursor: pointer; border: 1px solid var(--divider-color); background: transparent; border-radius: 18px; min-height: 36px; padding: 6px 14px; }
  button:hover { border-color: var(--primary-color); }
  button:disabled { opacity: .45; cursor: default; }
  button.main { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  :is(button, input, select):focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  input[type=range] { accent-color: var(--primary-color); width: 100%; min-height: 32px; }
  input[type=number], input[type=search], select { background: var(--primary-background-color); border: 1px solid var(--divider-color); border-radius: 8px; min-height: 36px; padding: 4px 10px; }
  input[type=number] { width: 76px; }
  .row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .row > .grow { flex: 1; min-width: 120px; }
  .muted { color: var(--secondary-text-color); font-size: 14px; line-height: 1.4; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip { display: inline-flex; border: 1px solid var(--divider-color); border-radius: 18px; overflow: hidden; }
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
    if (!old) this.start();
    else if (this.light && old.states[this.light.entity_id] !== this.state) this.update();
  }

  get hass() { return this._hass; }
  get state() { return this._hass?.states[this.light?.entity_id]; }

  connectedCallback() { this.start(); }

  disconnectedCallback() {
    this.unsubscribe();
    this.started = false;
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

  choose(lights) { return lights[0]; }

  ask(type, data = {}) {
    return this._hass.connection.sendMessagePromise({ type: `govee_eaves/${type}`, ...data });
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
      if (await this.player.play(scene, brightness) || this.live.scene !== scene) return;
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

  disconnectedCallback() {
    super.disconnectedCallback();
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
          this.build();
          this.subscribe();
        },
      }, ...this.lights.map((l) => el("option", { selected: l === this.light }, l.name)))
      : null;
    this.toast = el("div", { class: "toast", role: "status", hidden: true });
    this.main = el("main");
    const tabs = el("nav", { role: "tablist" });
    const admin = this._hass.user?.is_admin;
    const tabList = [["home", "Lights"], ["calendar", "Calendar"], ...(admin ? [["settings", "⚙"]] : [])];
    if (this.light) {
      for (const [id, label] of tabList) {
        tabs.append(el("button", {
          role: "tab", "aria-selected": String(this.tab === id),
          ...(id === "settings" ? { "aria-label": "Settings", title: "Settings", class: "gear" } : {}),
          onclick: () => {
            if (id === this.tab) return;
            this.stopShowing();
            this.tab = id;
            this.build();
          },
        }, label));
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
  }

  // --- lights -------------------------------------------------------------------------

  buildHome() {
    this.makeView("Your house with its lights");
    this.view.setHouse(this.light.house);
    this.status = el("div", { class: "grow" });
    this.go = el("button", { class: "main", hidden: true }, "Turn on");
    this.cancel = el("button", { hidden: true, onclick: () => { this.endPreview(); this.update(); } }, "Back to live");
    this.wheel = new ColorWheel((color) => this.color(color));
    this.search = el("input", {
      type: "search", placeholder: "Find a scene", "aria-label": "Find a scene",
      oninput: () => this.listEffects(),
    });
    this.favorites = el("div", { class: "chips" });
    this.animations = el("div", { class: "chips" });
    this.categories = el("div", { class: "chips categories", role: "group", "aria-label": "Scene categories" });
    this.scenes = el("div");
    this.favoriteBox = el("section", {}, el("h2", {}, "Favorites"), this.favorites);
    this.main.append(
      el("section", { class: "stage" },
        el("div", { class: "sky" }, this.view.root),
        el("div", { class: "row bar", "aria-live": "polite" }, this.status, this.cancel, this.go)),
      el("section", {}, this.basics(),
        el("div", { class: "colors" }, this.wheel.root,
          el("div", {}, el("p", { class: "muted" }, "Drag around the wheel for any color, or pick one here."),
            el("div", { class: "row" }, ...SWATCHES.map(([name, hex]) => el("button", {
              class: "swatch", title: name, "aria-label": name, style: `background:#${hex}`,
              onclick: () => this.color(rgb(hex)),
            })))))),
      this.favoriteBox,
      el("section", {}, el("h2", {}, "Animations"),
        el("p", { class: "muted" }, "Pick an animation or scene to see it on your house first."), this.animations),
      el("section", {}, el("div", { class: "row" }, el("h2", { class: "grow" }, "Govee scenes"), this.search),
        this.light.scenes.length ? null
          : el("p", { class: "muted" }, "The scene list hasn't been downloaded yet. Reload this page in a minute."),
        this.categories, this.scenes),
    );
    this.update();
    this.showLive();
  }

  color(color) {
    this.endPreview();
    return this.turn(true, { rgb_color: color });
  }

  chip(name) {
    const starred = this.light.favorites.includes(name);
    const playing = this.nowPlaying() === name;
    return el("span", { class: `chip${playing || this.picked === name ? " on" : ""}` },
      el("button", { class: "name", "aria-pressed": String(playing), onclick: () => this.pick(name) }, name),
      el("button", {
        class: "star", "aria-pressed": String(starred), "aria-label": `Favorite ${name}`,
        onclick: () => this.star(name),
      }, starred ? "★" : "☆"));
  }

  listEffects() {
    const { favorites, animations, scenes, categories } = this.light;
    const find = this.search.value.trim().toLowerCase();
    const known = favorites.filter((n) => animations.includes(n) || scenes.includes(n));
    this.favoriteBox.hidden = !known.length;
    this.favorites.replaceChildren(...known.map((n) => this.chip(n)));
    this.animations.replaceChildren(...animations.map((n) => this.chip(n)));
    // A search looks everywhere, whichever category is open.
    const open = !find && categories.has(this.category) ? this.category : null;
    this.categories.replaceChildren(...["All", ...categories.keys()].map((name) => el("button", {
      "aria-pressed": String(name === (open ?? "All")),
      onclick: () => { this.category = name; this.search.value = ""; this.listEffects(); },
    }, name)));
    this.categories.hidden = categories.size < 2;
    const groups = [...categories]
      .filter(([name]) => !open || name === open)
      .map(([name, list]) => [name, list.filter((n) => n.toLowerCase().includes(find))])
      .filter(([, list]) => list.length);
    this.scenes.replaceChildren(...groups.flatMap(([name, list]) => [
      open || categories.size < 2 ? null : el("h3", {}, name),
      el("div", { class: "chips" }, ...list.map((n) => this.chip(n))),
    ].filter(Boolean)));
    if (find && !groups.length) this.scenes.replaceChildren(el("p", { class: "muted" }, "No scenes match."));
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
      const worked = await this.turn(true, { effect: name });
      this.go.disabled = false;
      if (worked) this.endPreview();
      this.update();
    };
    this.drawable = true;
    this.update();
    this.player.play(name).then((worked) => {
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
    if (this.nowPlaying() === "On") this.wheel.follow(this.state.attributes.hs_color);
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
      line(`Now: ${this.nowPlaying()}`, this.live?.scene ? about : "");
    }
  }

  showLive() {
    if (!this.view || !this.live || (this.picked && this.drawable) || this.tab !== "home") return;
    this.drawLive();
    if (this.power) this.syncBasics();
  }

  // --- settings: the house builder ------------------------------------------------------------------

  buildHouse() {
    // Unsaved changes are kept while looking at another tab.
    if (!this.changed) this.draft = structuredClone(this.light.house);
    this.makeView("Your house, one color per piece");
    this.placed = el("div", { class: "grow" });
    this.pieces = el("ol", { class: "pieces" });
    this.saveButton = el("button", { class: "main", onclick: () => this.saveHouse() }, "Save");
    this.undo = el("button", { onclick: () => { this.changed = false; this.build(); } }, "Undo changes");
    this.check = el("button", { onclick: () => this.showOnLights() });
    this.showing = false;
    this.labelCheck();
    this.main.append(
      el("section", { class: "stage" },
        el("div", { class: "sky" }, this.view.root),
        el("div", { class: "row bar" }, this.placed, this.undo, this.check, this.saveButton),
        el("p", { class: "muted under" }, "Show on my lights colors each piece on the real lights as it is here, so you can see which bulbs belong to it.")),
      el("section", {}, el("h2", {}, "Start from a shape"),
        el("p", { class: "muted" }, "This replaces the pieces below. Bulbs are shared out evenly, then you can adjust them."),
        el("div", { class: "chips" }, ...Object.entries(TEMPLATES).map(([name, shape]) =>
          el("button", { onclick: () => this.useTemplate(shape) }, name)))),
      el("section", {}, el("h2", {}, "Pieces, in order from bulb 1"),
        el("p", { class: "muted" }, "Drag a piece by its dots to move it."),
        el("label", { class: "row check" }, el("input", {
          type: "checkbox", checked: this.draft.from_right,
          onchange: (ev) => { this.draft.from_right = ev.target.checked; this.edited(); },
        }), "Bulb 1 is on the right, seen from the street"),
        this.pieces,
        el("div", { class: "chips" }, ...Object.entries(PIECES).map(([type, info]) =>
          el("button", { onclick: () => this.addPiece(type) }, `+ ${info.label}`)))),
    );
    this.listPieces();
  }

  get left() {
    return this.light.lights - this.draft.pieces.reduce((sum, p) => sum + p.bulbs, 0);
  }

  pieceColors() {
    let lit = 0;
    return this.draft.pieces.map((p) => (PIECES[p.type].bulbs ? PIECE_COLORS[lit++ % PIECE_COLORS.length] : null));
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
    const left = this.left;
    this.placed.replaceChildren(
      el("strong", {}, `${this.light.lights - left} of ${this.light.lights} bulbs placed`),
      el("div", { class: "muted" }, left > 0 ? `${left} left to place.`
        : left < 0 ? `${-left} too many. Take some off a piece.` : "Every bulb has a place."));
    this.saveButton.disabled = !this.changed || left < 0;
    this.undo.hidden = !this.changed;
    for (const button of this.pieces.querySelectorAll(".rest")) button.hidden = left === 0;
  }

  listPieces() {
    const colors = this.pieceColors();
    const list = this.draft.pieces;
    this.pieces.replaceChildren(...list.map((piece, i) => {
      const info = PIECES[piece.type];
      const number = (label, key, min, max) => el("label", { class: "field" }, label, el("input", {
        type: "number", min, max, value: piece[key],
        oninput: (ev) => {
          const value = Math.round(Number(ev.target.value));
          if (ev.target.value === "" || value < min || value > max) return;
          piece[key] = value;
          this.edited();
        },
        onchange: (ev) => { ev.target.value = piece[key]; },
      }));
      return el("li", {},
        dragHandle(info.label, (from, to) => {
          this.draft.pieces = moved(list, from, to);
          this.edited();
          this.listPieces();
        }),
        el("span", { class: "dot", style: colors[i] ? `background:#${colors[i]}` : "" }),
        el("strong", { class: "grow" }, info.label),
        info.bulbs ? number("Bulbs", "bulbs", 0, 255) : null,
        info.bulbs ? el("button", {
          class: "rest", title: "Make this piece take up exactly the bulbs that are left",
          onclick: () => { piece.bulbs = Math.max(0, piece.bulbs + this.left); this.edited(); this.listPieces(); },
        }, "Fit the rest") : null,
        info.angle ? number("Angle°", "angle", 5, 75) : null,
        info.length ? number("Size", "length", 1, 60) : null,
        el("span", { class: "tools" },
          el("button", {
            "aria-label": `Remove ${info.label}`, disabled: list.length === 1,
            onclick: () => { list.splice(i, 1); this.edited(); this.listPieces(); },
          }, "✕")));
    }));
    this.drawDraft();
  }

  addPiece(type) {
    const bulbs = PIECES[type].bulbs ? Math.max(0, this.left) : 0;
    this.draft.pieces.push({ type, bulbs, angle: 35, length: 4 });
    this.edited();
    this.listPieces();
  }

  useTemplate(shape) {
    const each = Math.floor(this.light.lights / shape.length);
    this.draft.pieces = shape.map(([type], i) => ({
      type, angle: 35, length: 4,
      bulbs: i === shape.length - 1 ? this.light.lights - each * (shape.length - 1) : each,
    }));
    this.edited();
    this.listPieces();
  }

  async saveHouse() {
    try {
      await this.ask("save_house", { entry_id: this.light.entry_id, house: this.draft });
      this.light.house = structuredClone(this.draft);
      this.changed = false;
      this.drawDraft();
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
  when(rule) {
    const parts = [];
    if (!rule.date) {
      const days = [...rule.days].sort().join("");
      parts.push({ "0123456": "Every day", "01234": "Weekdays", "56": "Weekends" }[days]
        ?? rule.days.map((d) => DAYS[d].slice(0, 3)).join(", "));
      if (rule.season) {
        const short = (md) => `${MONTHS[Number(md.slice(0, 2)) - 1].slice(0, 3)} ${Number(md.slice(3))}`;
        parts.push(`${short(rule.season.from)} – ${short(rule.season.to)}`);
      }
    }
    parts.push(rule.hours ? `${this.moment(rule.hours.start)} to ${this.moment(rule.hours.end)}`
      : rule.look.type === "off" ? "all evening" : "whenever the lights are scheduled on");
    return parts.join(" · ");
  }

  lookName({ type, effect, brightness }) {
    if (type === "off") return "Off";
    return `${type === "effect" ? effect : "One color"}${brightness < 100 ? `, ${brightness}%` : ""}`;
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
    this.calendarBox.replaceChildren(
      el("section", {},
        el("strong", {}, now ? `${now.name} until ${this.clock(now.end)}` : "Nothing scheduled right now"),
        el("div", { class: "muted" }, nextText || (now ? "" : "Add a rule to switch your lights on by themselves.")),
        el("p", { class: "muted last" }, "A color or scene you pick by hand stays until the calendar's next change.")),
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
        el("div", { class: "row" }, el("h2", { class: "grow" }, "Rules"),
          admin ? el("button", { class: "main", onclick: () => this.editRule() }, "Add a rule") : null),
        el("p", { class: "muted" }, "What happens on normal days. Where rules overlap, the higher one wins: drag a rule by its dots to move it."),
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

  /** Everything to pick a look with, on a picture of the house. Changes `look` itself. */
  lookFields(look) {
    const { favorites, animations, categories } = this.light;
    const known = [...animations, ...this.light.scenes];
    if (look.type === "effect" && !known.includes(look.effect)) look.effect = known[0] ?? "";
    const view = new HouseView("How it looks on your house");
    view.setHouse(this.light.house);
    const player = new Player(view, (type, data) => this.ask(type, { entry_id: this.light.entry_id, ...data }));
    const draw = () => {
      const level = (look.brightness * 255) / 100;
      const all = (color) => view.setColors(Array(this.light.lights).fill(color), level);
      if (look.type === "effect" && look.effect) {
        player.play(look.effect, level).then((ok) => { if (!ok && player.name === look.effect) all(null); });
        return;
      }
      player.stop();
      all(look.type === "off" ? "000000" : look.rgb.map((c) => c.toString(16).padStart(2, "0")).join(""));
    };

    const wheel = new ColorWheel(async (color) => { look.rgb = color; draw(); });
    wheel.set(...toHs(look.rgb));
    const colorBox = el("div", { class: "colors small" }, wheel.root,
      el("div", { class: "row" }, ...SWATCHES.map(([label, hex]) => el("button", {
        type: "button", class: "swatch", title: label, "aria-label": label, style: `background:#${hex}`,
        onclick: () => { look.rgb = rgb(hex); wheel.set(...toHs(look.rgb)); draw(); },
      }))));
    const groups = [["Favorites", favorites.filter((n) => known.includes(n))], ["Animations", animations], ...categories];
    const effect = el("select", { "aria-label": "Effect", onchange: (ev) => { look.effect = ev.target.value; draw(); } },
      ...groups.filter(([, list]) => list.length).map(([label, list]) => el("optgroup", { label }, ...list.map((n) => el("option", { value: n }, n)))));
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
      level.hidden = look.type === "off";
      draw();
    };
    return {
      show, picture: el("div", { class: "sky" }, view.root),
      fields: el("div", { class: "part" }, colorBox, effect, level), stop: () => player.stop(),
    };
  }

  lookTitle(look) {
    return look.type === "effect" ? look.effect : look.type === "off" ? "Off" : "One color";
  }

  /** From and until, each at a time or around sunset or sunrise. Changes `hours` itself. */
  hourFields(hours) {
    const momentField = (label, key) => {
      const m = hours[key];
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
      return el("div", { class: "row moment" }, el("span", { class: "word" }, label), type, time, offset);
    };
    return el("div", { class: "part" }, momentField("From", "start"), momentField("Until", "end"));
  }

  openDialog(label, onclose, ...children) {
    const dialog = el("dialog", { "aria-label": label, onclose: () => { onclose(); dialog.remove(); } }, ...children);
    this.shadowRoot.append(dialog);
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
        if (look.type !== "off" && !ownHours && from === to && !slots.length) return fail("Nothing is scheduled this day, so set the hours.");
        const made = {
          id: newId(), name: this.lookTitle(look), enabled: true, date: from, until: to,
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

  /** Add or change a rule for normal days. */
  editRule(given = null) {
    const isNew = !given?.id;
    const rule = structuredClone({
      id: newId(), name: "", enabled: true, date: null, days: [0, 1, 2, 3, 4, 5, 6], season: null,
      hours: given ? null : this.evening(),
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
        if (!rule.days.length) return fail("Pick at least one day of the week.");
        if (look.type === "effect" && !look.effect) return fail("There are no effects to pick yet.");
        const { colors, ...clean } = rule;
        Object.assign(clean, {
          name: name.value.trim() || this.lookTitle(look),
          hours: ownHours ? hours : null, season: seasonal ? season : null,
        });
        // New ones go first, so they show up right away.
        return store(isNew ? [clean, ...this.plan.rules] : this.plan.rules.map((r) => (r.id === clean.id ? clean : r)));
      },
    },
    el("h2", {}, isNew ? "New rule" : "Edit rule"),
    picker.picture,
    el("h3", {}, "What to show"),
    choice("What to show", [["color", "One color"], ["effect", "Animation or scene"], ["off", "Off"]], look.type, (id) => { look.type = id; picker.show(); }),
    picker.fields,
    el("h3", {}, "Days"), dayBox,
    el("div", { class: "part" },
      choice("Time of year", [["all", "All year"], ["season", "Part of the year"]], seasonal ? "season" : "all", (id) => { seasonal = id === "season"; seasonBox.hidden = !seasonal; }),
      seasonBox),
    el("h3", {}, "Hours"),
    choice("Hours", [["own", "Set hours"], ["any", "Whenever the lights are scheduled on"]], ownHours ? "own" : "any", (id) => { ownHours = id === "own"; hourBox.hidden = !ownHours; }),
    hourBox,
    el("h3", {}, "Name"), name, problem,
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
  section { background: var(--ha-card-background, var(--card-background-color)); border: 1px solid var(--divider-color); border-radius: 12px; padding: 16px; }
  p { margin: 0 0 12px; }
  .stage { padding: 8px; position: sticky; top: 0; z-index: 1; }
  .bar { padding: 8px 8px 0; min-height: 52px; }
  section > .row + .chips { margin-top: 12px; }
  .colors { display: flex; align-items: center; gap: 24px; margin-top: 16px; }
  .wheel { position: relative; flex: none; width: 200px; height: 200px; border-radius: 50%; cursor: crosshair; touch-action: none;
    background: radial-gradient(closest-side, #fff, transparent), conic-gradient(from 90deg, #f00, #ff0, #0f0, #0ff, #00f, #f0f, #f00); }
  .wheel:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 4px; }
  .dot-mark { position: absolute; width: 28px; height: 28px; margin: -14px; border-radius: 50%; border: 3px solid #fff; box-shadow: 0 0 4px rgba(0,0,0,.7); pointer-events: none; }
  .swatch { width: 40px; height: 40px; border-radius: 50%; padding: 0; }
  input[type=checkbox] { width: 20px; height: 20px; accent-color: var(--primary-color); }
  .pieces { list-style: none; margin: 12px 0; padding: 0; }
  .pieces li { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; padding: 10px 0; border-top: 1px solid var(--divider-color); }
  .pieces .grow { flex: 1; min-width: 140px; }
  .check { width: fit-content; cursor: pointer; }
  .dot { width: 14px; height: 14px; border-radius: 50%; border: 1px solid var(--divider-color); }
  .field { display: flex; align-items: center; gap: 6px; }
  .tools { display: flex; gap: 4px; } .tools button { padding: 6px 12px; }
  .handle { border: 0; padding: 6px 8px; margin-left: -8px; font-size: 20px; line-height: 1; color: var(--secondary-text-color); cursor: grab; touch-action: none; user-select: none; -webkit-user-select: none; }
  .dragging { position: relative; z-index: 1; background: var(--ha-card-background, var(--card-background-color)); box-shadow: 0 2px 12px rgba(0,0,0,.45); }
  .dragging .handle { cursor: grabbing; }
  .gear { font-size: 22px; line-height: 1; padding: 4px 12px; }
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
  .sample { flex: none; width: 14px; height: 14px; border-radius: 4px; border: 1px solid var(--divider-color); }
  .list { list-style: none; margin: 0; padding: 0; }
  .list li { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; padding: 10px 0; border-top: 1px solid var(--divider-color); }
  .list li:first-child { border-top: 0; } .list .sample { width: 24px; height: 24px; }
  .list .grow { min-width: 180px; } .list .disabled > :not(.tools) { opacity: .5; }
  dialog { width: min(560px, calc(100vw - 16px)); max-height: calc(100dvh - 32px); padding: 16px; border: 1px solid var(--divider-color); border-radius: 16px; background: var(--ha-card-background, var(--card-background-color)); color: var(--primary-text-color); }
  dialog::backdrop { background: rgba(0,0,0,.55); }
  dialog .house { max-height: 22vh; }
  .choice button[aria-pressed=true], .pickday[aria-pressed=true] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .part { margin-top: 12px; } .part select { max-width: 100%; }
  .small .wheel { width: 130px; height: 130px; } .colors.small { margin: 0 0 12px; }
  .moment { margin-top: 8px; } .word { width: 44px; }
  input[type=text], input[type=time], input[type=date] { background: var(--primary-background-color); border: 1px solid var(--divider-color); border-radius: 8px; min-height: 36px; padding: 4px 10px; }
  input[type=text] { width: 100%; }
  .problem { color: var(--error-color, #db4437); margin: 12px 0 0; } .actions { position: sticky; bottom: -16px; margin: 16px -16px -16px; padding: 12px 16px; background: inherit; border-top: 1px solid var(--divider-color); z-index: 1; }
  dialog form { background: inherit; }
  .toast { position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); max-width: 90vw; padding: 12px 18px; border-radius: 8px; background: #323232; color: #fff; z-index: 2; }
  @media (max-width: 600px) { main { padding: 8px; gap: 8px; } section { padding: 12px; } .stage .house { max-height: 30vh; } .colors { flex-direction: column; } .calendar { gap: 8px; } .day { min-height: 58px; padding: 4px; } .day .label { display: none; } .entry { display: inline-flex; } .list .grow { min-width: 60%; } }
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
    return entity ? lights.find((l) => l.entity_id === entity) : lights[0];
  }

  say(text) { if (this.now) this.now.textContent = text; }

  build() {
    this.view = this.power = null;
    const card = el("ha-card");
    this.shadowRoot.replaceChildren(el("style", {}, STYLES, `
      ha-card { padding: 12px; display: grid; gap: 12px; }
      .open { display: block; width: 100%; padding: 0; border: 0; text-align: left; }
      .title { font-size: 18px; font-weight: 500; }`), card);
    if (!this.light) {
      card.append(this.config?.entity ? `${this.config.entity} isn't an eave light.` : "No Govee Eave Lights are set up.");
      return;
    }
    this.now = el("span", { class: "muted" });
    this.chips = el("div", { class: "chips" });
    this.makeView("Your house with its lights");
    this.view.setHouse(this.light.house);
    card.append(
      el("div", { class: "row" }, el("span", { class: "title grow" }, this.config?.title ?? this.light.name), this.now),
      this.light.lights ? el("button", {
        class: "open", "aria-label": "Open the Eave lights page",
        onclick: () => {
          history.pushState(null, "", "/govee-eaves");
          window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
        },
      }, el("div", { class: "sky" }, this.view.root)) : "",
      this.basics(), this.chips,
    );
    this.update();
    this.showLive();
  }

  update() {
    if (!this.power) return;
    this.syncBasics();
    const now = this.nowPlaying();
    this.now.textContent = now;
    const { favorites, animations, scenes } = this.light;
    const known = favorites.filter((n) => animations.includes(n) || scenes.includes(n));
    this.chips.replaceChildren(...known.map((name) => el("span", { class: `chip${now === name ? " on" : ""}` },
      el("button", { class: "name", "aria-pressed": String(now === name), onclick: () => this.turn(true, { effect: name }) }, name))));
    this.chips.hidden = !known.length;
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
if (!customElements.get(PANEL)) customElements.define(PANEL, EavesPanel);
if (!customElements.get("govee-eaves-card")) {
  customElements.define("govee-eaves-card", EavesCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "govee-eaves-card",
    name: "Eave lights",
    description: "Your house with its lights, on/off, brightness and favorite effects.",
    preview: true,
  });
}
