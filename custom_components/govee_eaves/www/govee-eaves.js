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
    this.light = this.lights.find((l) => l.entry_id === wanted) ?? this.choose(this.lights);
    this.build();
    await this.subscribe();
  }

  choose(lights) { return lights[0]; }

  ask(type, data = {}) {
    return this._hass.connection.sendMessagePromise({ type: `govee_eaves/${type}`, ...data });
  }

  unsubscribe() {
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
          this.light = this.lights[ev.target.selectedIndex];
          this.changed = false;
          this.build();
          this.subscribe();
        },
      }, ...this.lights.map((l) => el("option", { selected: l === this.light }, l.name)))
      : null;
    this.toast = el("div", { class: "toast", role: "status", hidden: true });
    this.main = el("main");
    const tabs = el("nav", { role: "tablist" });
    if (this.light && this._hass.user?.is_admin) {
      for (const [id, label] of [["home", "Lights"], ["house", "My house"]]) {
        tabs.append(el("button", {
          role: "tab", "aria-selected": String(this.tab === id),
          onclick: () => {
            if (id === this.tab) return;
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
    } else if (this.tab === "house" && this._hass.user?.is_admin) {
      this.buildHouse();
    } else {
      this.buildHome();
    }
  }

  // --- lights -------------------------------------------------------------------------

  buildHome() {
    this.view = new HouseView("Your house with its lights");
    this.view.setHouse(this.light.house);
    this.status = el("div", { class: "grow" });
    this.go = el("button", { class: "main", hidden: true }, "Turn on");
    this.cancel = el("button", { hidden: true, onclick: () => { this.endPreview(); this.update(); } }, "Back to live");
    const custom = el("input", {
      type: "color", "aria-label": "Any color", value: "#ff8800",
      onchange: (ev) => this.color(ev.target.value.slice(1)),
    });
    this.search = el("input", {
      type: "search", placeholder: "Find a scene", "aria-label": "Find a scene",
      oninput: () => this.listEffects(),
    });
    this.favorites = el("div", { class: "chips" });
    this.animations = el("div", { class: "chips" });
    this.scenes = el("div", { class: "chips" });
    this.favoriteBox = el("section", {}, el("h2", {}, "Favorites"), this.favorites);
    this.main.append(
      el("section", { class: "stage" },
        el("div", { class: "sky" }, this.view.root),
        el("div", { class: "row bar", "aria-live": "polite" }, this.status, this.cancel, this.go)),
      el("section", {}, this.basics(),
        el("div", { class: "row swatches" },
          ...SWATCHES.map(([name, hex]) => el("button", {
            class: "swatch", title: name, "aria-label": name, style: `background:#${hex}`,
            onclick: () => this.color(hex),
          })), custom)),
      this.favoriteBox,
      el("section", {}, el("h2", {}, "Animations"),
        el("p", { class: "muted" }, "Pick one to preview it on your house first."), this.animations),
      el("section", {}, el("div", { class: "row" }, el("h2", { class: "grow" }, "Govee scenes"), this.search),
        this.light.scenes.length ? null
          : el("p", { class: "muted" }, "The scene list hasn't been downloaded yet. Reload this page in a minute."),
        this.scenes),
    );
    this.update();
    this.showLive();
  }

  color(hex) {
    this.endPreview();
    this.turn(true, { rgb_color: rgb(hex) });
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
    const { favorites, animations, scenes } = this.light;
    const find = this.search.value.trim().toLowerCase();
    const known = favorites.filter((n) => animations.includes(n) || scenes.includes(n));
    this.favoriteBox.hidden = !known.length;
    this.favorites.replaceChildren(...known.map((n) => this.chip(n)));
    this.animations.replaceChildren(...animations.map((n) => this.chip(n)));
    this.scenes.replaceChildren(
      ...scenes.filter((n) => n.toLowerCase().includes(find)).map((n) => this.chip(n)));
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
    this.update();
    if (this.light.animations.includes(name)) {
      try {
        const { frames, interval } = await this.ask("preview", { entry_id: this.light.entry_id, effect: name });
        if (this.picked !== name || !this.isConnected) return;
        let step = 0;
        const draw = () => this.view.setColors(frames[step++ % frames.length]);
        draw();
        this.previewTimer = setInterval(draw, interval * 1000);
      } catch (err) {
        this.say(err.message);
      }
    }
    this.view.root.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  endPreview() {
    clearInterval(this.previewTimer);
    this.previewTimer = null;
    this.picked = null;
    this.showLive();
  }

  update() {
    if (!this.power || this.tab !== "home") return;
    this.syncBasics();
    this.listEffects();
    this.go.hidden = this.cancel.hidden = !this.picked;
    const line = (title, text) => this.status.replaceChildren(
      el("strong", {}, title), text ? el("div", { class: "muted" }, text) : "");
    if (this.picked && this.light.animations.includes(this.picked)) {
      line(`Preview: ${this.picked}`, "Your lights haven't changed yet.");
    } else if (this.picked) {
      line(this.picked, "Govee scenes can't be previewed. The picture still shows your lights now.");
    } else {
      line(`Now: ${this.nowPlaying()}`, this.live?.scene ? "A Govee scene is playing. Its colors can't be shown here." : "");
    }
  }

  showLive() {
    if (!this.view || !this.live || this.previewTimer || this.tab !== "home") return;
    this.view.setColors(this.live.bulbs, this.live.brightness);
    if (this.power) this.syncBasics();
  }

  // --- house builder ------------------------------------------------------------------

  buildHouse() {
    // Unsaved changes are kept while looking at the other tab.
    if (!this.changed) this.draft = structuredClone(this.light.house);
    this.view = new HouseView("Your house, one color per piece");
    this.placed = el("div", { class: "grow" });
    this.pieces = el("ol", { class: "pieces" });
    this.saveButton = el("button", { class: "main", onclick: () => this.saveHouse() }, "Save");
    this.undo = el("button", { onclick: () => { this.changed = false; this.build(); } }, "Undo changes");
    this.main.append(
      el("section", { class: "stage" },
        el("div", { class: "sky" }, this.view.root),
        el("div", { class: "row bar" }, this.placed, this.undo, this.saveButton)),
      el("section", {}, el("h2", {}, "Start from a shape"),
        el("p", { class: "muted" }, "This replaces the pieces below. Bulbs are shared out evenly, then you can adjust them."),
        el("div", { class: "chips" }, ...Object.entries(TEMPLATES).map(([name, shape]) =>
          el("button", { onclick: () => this.useTemplate(shape) }, name)))),
      el("section", {}, el("h2", {}, "Pieces, in order from bulb 1"),
        el("label", { class: "row check" }, el("input", {
          type: "checkbox", checked: this.draft.from_right,
          onchange: (ev) => { this.draft.from_right = ev.target.checked; this.edited(); },
        }), "Bulb 1 is on the right, seen from the street"),
        this.pieces,
        el("div", { class: "chips" }, ...Object.entries(PIECES).map(([type, info]) =>
          el("button", { onclick: () => this.addPiece(type) }, `+ ${info.label}`)))),
      el("section", {}, el("h2", {}, "Check it on the real lights"),
        el("p", { class: "muted" }, "Lights each piece in the color shown above, so you can see which bulbs belong to it."),
        el("div", { class: "row" },
          el("button", { onclick: () => this.showOnLights() }, "Show pieces on my lights"),
          el("button", {
            onclick: () => this.call("govee_eaves", "stream_stop", { device_id: this.light.device_id }),
          }, "Stop showing"))),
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
      const move = (to) => {
        list.splice(to, 0, list.splice(i, 1)[0]);
        this.edited();
        this.listPieces();
      };
      return el("li", {},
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
          el("button", { "aria-label": `Move ${info.label} earlier`, disabled: i === 0, onclick: () => move(i - 1) }, "↑"),
          el("button", { "aria-label": `Move ${info.label} later`, disabled: i === list.length - 1, onclick: () => move(i + 1) }, "↓"),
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

  showOnLights() {
    const colors = this.pieceColors();
    const bulbs = this.view.owner.map((index) => rgb(colors[index])).slice(0, this.light.lights);
    if (!bulbs.length) return this.say("Give a piece some bulbs first.");
    return this.call("govee_eaves", "stream_lights", { device_id: this.light.device_id, colors: bulbs });
  }
}

const PANEL_STYLES = `
  :host { background: var(--primary-background-color); min-height: 100vh; }
  header { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; min-height: 56px; padding: 8px 16px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); }
  header button, header select { border-color: transparent; }
  header select { color: var(--primary-text-color); }
  h1 { font-size: 20px; font-weight: 400; margin: 0; flex: 1; }
  h2 { font-size: 18px; font-weight: 500; margin: 0 0 8px; }
  nav { display: flex; gap: 4px; }
  nav button { opacity: .8; } nav button[aria-selected=true] { opacity: 1; border-color: currentColor; }
  main { max-width: 1000px; margin: 0 auto; padding: 16px; display: grid; gap: 16px; }
  main > * { min-width: 0; }
  section { background: var(--ha-card-background, var(--card-background-color)); border: 1px solid var(--divider-color); border-radius: 12px; padding: 16px; }
  p { margin: 0 0 12px; }
  .stage { padding: 8px; position: sticky; top: 0; z-index: 1; }
  .bar { padding: 8px 8px 0; min-height: 52px; }
  section > .row + .chips { margin-top: 12px; }
  .swatches { margin-top: 12px; }
  .swatch { width: 40px; height: 40px; border-radius: 50%; padding: 0; }
  input[type=color] { width: 48px; height: 40px; padding: 2px; border: 1px solid var(--divider-color); border-radius: 8px; background: transparent; cursor: pointer; }
  input[type=checkbox] { width: 20px; height: 20px; accent-color: var(--primary-color); }
  .pieces { list-style: none; margin: 12px 0; padding: 0; }
  .pieces li { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; padding: 10px 0; border-top: 1px solid var(--divider-color); }
  .pieces .grow { flex: 1; min-width: 140px; }
  .check { width: fit-content; cursor: pointer; }
  .dot { width: 14px; height: 14px; border-radius: 50%; border: 1px solid var(--divider-color); }
  .field { display: flex; align-items: center; gap: 6px; }
  .tools { display: flex; gap: 4px; } .tools button { padding: 6px 12px; }
  .toast { position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); max-width: 90vw; padding: 12px 18px; border-radius: 8px; background: #323232; color: #fff; z-index: 2; }
  @media (max-width: 600px) { main { padding: 8px; gap: 8px; } section { padding: 12px; } .stage .house { max-height: 30vh; } }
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
    this.view = new HouseView("Your house with its lights");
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
    this.view.setColors(this.live.bulbs, this.live.brightness);
    this.syncBasics();
  }
}

// The page and the card load the same file, which may run more than once.
if (!customElements.get("govee-eaves-panel")) customElements.define("govee-eaves-panel", EavesPanel);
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
