/*
 * Headless check of the viewer's logic.
 *
 * Runs the page's script under a minimal DOM shim, so that a typo or a broken
 * reference fails here rather than in front of an audience. Verifies that the
 * panels build, that the slider drives the image source, that linked and
 * unlinked scrubbing behave differently in the right way, and that playback
 * advances exactly one frame per tick and wraps.
 *
 *   node test_viewer.js
 */
const fs = require("fs");
const path = require("path");

const dir = __dirname;
const html = fs.readFileSync(path.join(dir, "index.html"), "utf8");

// ---- minimal DOM ---------------------------------------------------------
class El {
  constructor(tag = "div") {
    this.tagName = tag; this.children = []; this.style = {}; this._html = "";
    this.classList = {
      _s: new Set(),
      add: c => this.classList._s.add(c),
      remove: c => this.classList._s.delete(c),
      toggle: (c, on) => on ? this.classList._s.add(c) : this.classList._s.delete(c),
      contains: c => this.classList._s.has(c),
    };
    this.dataset = {}; this.handlers = {}; this.clientWidth = 300;
    this.value = "0"; this.checked = false; this.textContent = "";
  }
  set innerHTML(v) { this._html = v; parseInto(this, v); }
  get innerHTML() { return this._html; }
  appendChild(c) { this.children.push(c); return c; }
  addEventListener(t, fn) { (this.handlers[t] = this.handlers[t] || []).push(fn); }
  dispatch(t, ev = {}) { (this.handlers[t] || []).forEach(f => f(ev)); }
  getContext() { return ctx2d; }
}

const registry = new Map();
function parseInto(root, htmlStr) {
  // Only what the shim needs: pick up id="..." and data-* on tags.
  const re = /<(\w+)([^>]*)>/g; let m;
  while ((m = re.exec(htmlStr))) {
    const attrs = m[2];
    const id = /id="([^"]+)"/.exec(attrs);
    if (!id) {
      const dc = /data-cond="([^"]+)"/.exec(attrs);
      const dd = /data-dir="([^"]+)"/.exec(attrs);
      if (dc && dd) {
        const b = new El(m[1]);
        b.dataset.cond = dc[1]; b.dataset.dir = dd[1];
        b.className = /class="([^"]*)"/.exec(attrs)?.[1] || "";
        stepButtons.push(b);
      }
      continue;
    }
    // per-panel play buttons carry both an id and data-play
    const dp = /data-play="([^"]+)"/.exec(attrs);
    if (dp) {
      const b = new El(m[1]);
      b.dataset.play = dp[1];
      b.className = /class="([^"]*)"/.exec(attrs)?.[1] || "";
      registry.set(id[1], b);
      stepButtons.push(b);
      continue;
    }
    const el = new El(m[1]);
    el.className = /class="([^"]*)"/.exec(attrs)?.[1] || "";
    registry.set(id[1], el);
  }
}

const stepButtons = [];
const ctx2d = new Proxy({}, { get: () => () => {} });

const document = {
  getElementById: id => {
    if (!registry.has(id)) registry.set(id, new El());
    return registry.get(id);
  },
  createElement: t => new El(t),
  querySelectorAll: sel => sel === ".step" ? stepButtons : [],
};
const window = { devicePixelRatio: 1, addEventListener: () => {} };
global.document = document; global.window = window;
global.Image = class { set src(v) { this._src = v; } };
global.fetch = () => Promise.reject(new Error("fetch should not be used"));
let intervalFn = null;
global.setInterval = fn => { intervalFn = fn; return 1; };
global.clearInterval = () => { intervalFn = null; };

// seed the elements the script expects to exist in the static markup
["controls", "loading", "grid", "footer", "play", "speed", "speedLabel",
 "lock", "toBaseline", "toOnset", "toPeak"].forEach(id => registry.set(id, new El()));
registry.get("lock").checked = false;   // panels independent by default
registry.get("speed").value = "12";
registry.get("grid").appendChild = function (c) { this.children.push(c); return c; };

// ---- run the page script -------------------------------------------------
eval(fs.readFileSync(path.join(dir, "frames", "manifest.js"), "utf8"));
const scripts = [...html.matchAll(/<script(?![^>]*src)[^>]*>([\s\S]*?)<\/script>/g)]
  .map(m => m[1]);
if (scripts.length !== 1) throw new Error("expected one inline script");
eval(scripts[0]);

// ---- assertions ----------------------------------------------------------
let fails = 0;
function check(name, cond, detail = "") {
  const ok = !!cond;
  if (!ok) fails++;
  console.log(`  [${ok ? "PASS" : "FAIL"}] ${name}${detail ? "  (" + detail + ")" : ""}`);
}

setTimeout(() => {
  const M = window.AVM_MANIFEST;
  const ORDER = ["visual", "auditory", "motor"];

  check("panels built", registry.get("grid").children.length === 3,
        registry.get("grid").children.length + " panels");
  check("controls shown", registry.get("controls").style.display === "flex");
  check("loading hidden", registry.get("loading").style.display === "none");

  ORDER.forEach(c => {
    const img = registry.get("img-" + c);
    check(`${c} image src set`, /^frames\/.+-\d\d\.webp$/.test(img.src || ""),
          img.src);
    check(`${c} frame file exists`,
          fs.existsSync(path.join(dir, img.src || "")), img.src);
  });

  // ---- independent control is the default --------------------------------
  check("link toggle defaults to off", registry.get("lock").checked === false);

  const before = registry.get("img-visual").src;
  registry.get("slider-visual").dispatch("input", { target: { value: "45" } });
  const after = registry.get("img-visual").src;
  check("slider changes the frame", before !== after, before + " -> " + after);
  check("slider maps to the right index", after.endsWith("-45.webp"), after);
  check("moving visual leaves auditory and motor alone",
        registry.get("img-auditory").src.endsWith("-20.webp") &&
        registry.get("img-motor").src.endsWith("-20.webp"),
        registry.get("img-auditory").src + " / " + registry.get("img-motor").src);

  registry.get("slider-auditory").dispatch("input", { target: { value: "60" } });
  check("each panel holds its own position",
        registry.get("img-visual").src.endsWith("-45.webp") &&
        registry.get("img-auditory").src.endsWith("-60.webp") &&
        registry.get("img-motor").src.endsWith("-20.webp"),
        "45 / 60 / 20");

  // ---- linking still works when switched on ------------------------------
  registry.get("lock").checked = true;
  registry.get("slider-visual").dispatch("input", { target: { value: "30" } });
  check("linked scrub moves all three",
        ORDER.every(c => registry.get("img-" + c).src.endsWith("-30.webp")),
        ORDER.map(c => registry.get("img-" + c).src).join(" "));
  registry.get("lock").checked = false;

  // ---- per-panel playback ------------------------------------------------
  registry.get("slider-motor").dispatch("input", { target: { value: "10" } });
  registry.get("playone-motor").dispatch("click");
  check("per-panel play starts a timer", intervalFn !== null);
  intervalFn();
  check("motor advanced one frame",
        registry.get("img-motor").src.endsWith("-11.webp"),
        registry.get("img-motor").src);
  check("visual did not move while motor played",
        registry.get("img-visual").src.endsWith("-30.webp"),
        registry.get("img-visual").src);
  registry.get("playone-motor").dispatch("click");
  check("per-panel pause stops the timer", intervalFn === null);

  // ---- play all ----------------------------------------------------------
  ORDER.forEach(c =>
    registry.get("slider-" + c).dispatch("input", { target: { value: "10" } }));
  registry.get("play").dispatch("click");
  check("play all starts a timer", intervalFn !== null);
  intervalFn();
  check("all three advanced one frame",
        ORDER.every(c => registry.get("img-" + c).src.endsWith("-11.webp")),
        ORDER.map(c => registry.get("img-" + c).src).join(" "));

  // wrap at the end
  registry.get("slider-visual").dispatch("input", { target: { value: String(M.times.length - 1) } });
  intervalFn();
  check("playback wraps to the first frame",
        registry.get("img-visual").src.endsWith("-00.webp"),
        registry.get("img-visual").src);

  registry.get("play").dispatch("click");
  check("pause all stops the timer", intervalFn === null);

  // jump buttons
  registry.get("toPeak").dispatch("click");
  const vi = parseInt(/-(\d\d)\.webp/.exec(registry.get("img-visual").src)[1], 10);
  const tms = M.times[vi] * 1000;
  check("peak button lands near the visual sensor peak",
        Math.abs(tms - M.peaks.visual.sensor_peak_ms) <= M.step_ms,
        `${tms.toFixed(0)} ms vs ${M.peaks.visual.sensor_peak_ms.toFixed(0)} ms`);
  registry.get("toBaseline").dispatch("click");
  const bi = parseInt(/-(\d\d)\.webp/.exec(registry.get("img-visual").src)[1], 10);
  check("baseline button lands before the stimulus", M.times[bi] < 0,
        (M.times[bi] * 1000).toFixed(0) + " ms");

  check("footer populated", registry.get("footer").innerHTML.length > 400);

  console.log(`\n${fails === 0 ? "ALL CHECKS PASSED" : fails + " CHECK(S) FAILED"}`);
  process.exit(fails === 0 ? 0 : 1);
}, 0);
