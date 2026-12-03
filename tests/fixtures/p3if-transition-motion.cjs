const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

// Provide only the DOM operations that mounting and drawing this plot use.
class Element extends EventTarget {
  children = [];
  attributes = new Map();
  dataset = {};
  style = {};
  classList = {toggle() {}};
  textContent = "";
  value = "";
  isConnected = true;

  constructor(tag) { super(); this.tag = tag; }
  append(...children) {
    for (const child of children) if (child instanceof Element) child.parent = this;
    this.children.push(...children);
  }
  replaceChildren(...children) {
    for (const child of this.children) if (child instanceof Element) child.parent = null;
    this.children = [];
    this.append(...children);
  }
  remove() {
    if (!this.parent) return;
    this.parent.children = this.parent.children.filter((child) => child !== this);
    this.parent = null;
  }
  after(element) {
    if (!this.parent) return;
    element.parent = this.parent;
    this.parent.children.splice(this.parent.children.indexOf(this) + 1, 0, element);
  }
  setAttribute(key, value) { this.attributes.set(key, value); }
  contains(element) {
    return this === element || this.children.some((child) => child instanceof Element && child.contains(element));
  }
  focus() {}
}

function find(root, predicate) {
  if (predicate(root)) return root;
  for (const child of root.children) {
    if (child instanceof Element) {
      const match = find(child, predicate);
      if (match) return match;
    }
  }
}

const preference = new EventTarget();
preference.matches = false;
function preferReducedMotion(matches) {
  preference.matches = matches;
  preference.dispatchEvent(Object.assign(new Event("change"), {matches}));
}

const frames = new Map();
let nextFrame = 0;
let timeout;
const context = {
  document: {createElement: (tag) => new Element(tag), createElementNS: (_, tag) => new Element(tag)},
  window: {matchMedia: () => preference, setTimeout: (callback) => { timeout = callback; return 1; }},
  clearTimeout() { timeout = undefined; },
  requestAnimationFrame(callback) { frames.set(++nextFrame, callback); return nextFrame; },
  cancelAnimationFrame(id) { frames.delete(id); },
  AbortController,
  performance: {now: () => 0},
};
vm.runInNewContext(fs.readFileSync(process.argv[2], "utf8"), context);

function drawFrame(time) {
  for (const [id, draw] of [...frames]) {
    if (frames.delete(id)) draw(time);
  }
}

const host = new Element("div");
const view = context.window.FolioP3IFTransition.mount(host, {
  result: {offset: 0, total: 1, next_offset: null, transition: {
    axes: {properties: ["p", "q"], processes: [], perspectives: []},
    events: [{id: "r", kind: "relationship", change: "modified", fields: [],
      before: ["p", null, null], after: ["q", null, null]}],
  }},
});
const motion = find(host, (node) => node.type === "checkbox");
const play = find(host, (node) => node.textContent === "Play snapshot sequence");
const scrubber = find(host, (node) => node.type === "range");
const plot = find(host, (node) => node.tag === "svg");

drawFrame(0);
assert.equal(motion.checked, false);
play.dispatchEvent(new Event("click"));
const startTween = timeout;
timeout = undefined;
startTween();
drawFrame(100);
assert.match(plot.attributes.get("aria-label"), /Before \(baseline\) to After \(comparison\)/);
preferReducedMotion(true);
assert.equal(motion.checked, true);
assert.equal(play.attributes.get("aria-pressed"), "false");
assert.equal(scrubber.value, "1");
drawFrame(200);
assert.match(plot.attributes.get("aria-label"), /After \(comparison\)/);
assert.doesNotMatch(plot.attributes.get("aria-label"), /Before \(baseline\)/);
assert.equal(frames.size, 0);

// An explicit checkbox choice still takes precedence over the system setting.
motion.checked = false;
motion.dispatchEvent(new Event("change"));
preferReducedMotion(false);
preferReducedMotion(true);
assert.equal(motion.checked, false);
view.destroy();

async function retainAfterReselecting() {
  const before = "b".repeat(64);
  const after = "a".repeat(64);
  const events = ["rewire", "other"].map((id) => ({id, kind: "relationship", change: "modified",
    fields: ["property_id"], before: ["p", null, null], after: ["q", null, null], rewired: true}));
  const makeSide = (id, start) => ({import_id: id, name: id, document_id: id,
    structure_id: id, semantic_sha256: id, source_sha256: id, text_sha256: id,
    parser: {name: "test", version: "1", encoding: "utf-8", normalization: "none", newline_policy: "preserve"},
    span: {start, end: start + 2, pointer: "/relationships/0", start_byte: start, end_byte: start + 2,
      quote_sha256: id, exact: "{}", preview_truncated: false}});
  const evidence = {framework_id: "framework", kind: "relationship", event_id: "rewire",
    change: "modified", rewired: true, fields: ["property_id"], before: makeSide(before, 0), after: makeSide(after, 2)};
  const draft = {evidence, anchors: [evidence.before, evidence.after].map(({document_id, span}) =>
    ({anchor_id: document_id, document_id, start: span.start, end: span.end}))};
  const writes = [];
  let refreshes = 0;
  const panel = new Element("div");
  const reselect = context.window.FolioP3IFTransition.mount(panel, {
    result: {before_import_id: before, after_import_id: after, offset: 0, total: 2, next_offset: null,
      transition: {framework_id: "framework", before_sha256: before, after_sha256: after, events,
        axes: {properties: ["p", "q"], processes: [], perspectives: []}}},
    api: async () => evidence,
    post: () => new Promise((resolve) => writes.push(resolve)),
    canWrite: () => true,
    onChanged: () => { refreshes += 1; },
  });
  const control = (label) => find(panel, (node) => node.tag === "button" && node.textContent === label);
  const click = (label) => control(label).dispatchEvent(new Event("click"));
  const settled = () => new Promise((resolve) => setImmediate(resolve));

  click("Modified relationship · rewire");
  click("Show exact change provenance");
  await settled();
  click("Retain exact change anchors");
  click("Modified relationship · other");
  click("Modified relationship · rewire");
  click("Show exact change provenance");
  await settled();
  writes[0](draft);
  await settled();

  assert.equal(refreshes, 1);
  assert.equal(control("Add change evidence to inquiry draft"), undefined);
  click("Retain exact change anchors");
  assert.equal(writes.length, 2);
  writes[1](draft);
  await settled();
  assert.equal(refreshes, 2);
  assert.ok(control("Add change evidence to inquiry draft"));
  reselect.destroy();
}

retainAfterReselecting().catch((error) => { console.error(error); process.exitCode = 1; });
