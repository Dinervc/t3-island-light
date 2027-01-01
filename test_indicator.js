// Run with node --test test_indicator.js. Exercise the inline widget without a server.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

process.env.TZ = "Europe/Zurich";
const html = readFileSync(join(__dirname, "indicator.html"), "utf8");
const script = new vm.Script(html.match(/<script>([\s\S]*?)<\/script>/)[1], { filename: "indicator.html" });

function widget(instant, quietHours, counts = { running: 1 }) {
  let now = Date.parse(instant), elapsed = 0;
  const timers = new Set();
  const listeners = {};
  function element() {
    return {
      classList: { add() {}, remove() {}, toggle() {} },
      remove() {}, style: { setProperty() {} }, dataset: {}, offsetWidth: 16, offsetHeight: 12
    };
  }
  const page = {
    Date: class extends Date { static now() { return now; } },
    performance: { now: () => elapsed },
    setTimeout(fn, ms) {
      const timer = { fn, at: now + ms };
      timers.add(timer);
      return timer;
    },
    clearTimeout(timer) { timers.delete(timer); },
    document: {
      documentElement: element(), body: element(), getElementById: element,
      addEventListener() {}, createElement: element, head: { appendChild() {} }
    },
    location: { search: "" }, URLSearchParams, scrollTo() {}, stop() {},
    getComputedStyle: () => ({ getPropertyValue: () => "1.5px" }),
    addEventListener(name, fn) { listeners[name] = fn; }
  };
  page.window = page;
  script.runInNewContext(page);
  page.t3Config({ quietHours });
  const status = { ...page.state, updated: 1, thread: "chat", environment: "local", ...counts };
  page.applyState(status);

  // Only advance the display timer. Transport and its watchdog are independent.
  function deadline(iso) {
    const pending = [...timers].filter(t => t.fn === page.render);
    assert.deepEqual(pending.map(t => new Date(t.at).toISOString()), iso ? [new Date(iso).toISOString()] : []);
    return pending[0];
  }
  function fire(iso) {
    const timer = deadline(iso);
    timers.delete(timer);
    elapsed += timer.at - now;
    now = timer.at;
    timer.fn();
  }
  function visible(keys, summary, link = "") {
    assert.deepEqual([...page.marks.innerHTML.matchAll(/data-k="(\w+)"/g)].map(m => m[1]), keys);
    assert.equal(page.sr.textContent, summary);
    assert.equal(page.document.title, "T3:0:" + link);
  }
  return {
    page, deadline, fire, visible,
    jump(iso) { now = Date.parse(iso); },
    reply() { page.applyState(status); },
    focus() { listeners.focus(); }
  };
}

test("overnight changes are inclusive at start, exclusive at end and replaceable", () => {
  const w = widget("2026-01-01T20:59:59.875Z", "22:00-7:00", { done: 12, running: 1 });
  const shown = () => w.visible(["done", "running"], "12 done, 1 running", "t3code://threads/local/chat");
  shown();
  w.fire("2026-01-01T21:00Z");
  w.visible([], "all quiet");
  assert.equal(w.page.rimActive, null);
  w.deadline("2026-01-02T06:00Z");
  w.page.t3Config({ quietHours: "21:00-06:30" });
  w.fire("2026-01-02T05:30Z");
  shown();
  w.deadline("2026-01-02T20:00Z");
});

test("spring gap switches on the jump and skips a wholly nonexistent interval", () => {
  const w = widget("2026-03-29T00:55Z", "02:30-03:15");
  w.fire("2026-03-29T01:00Z");
  w.visible([], "all quiet");
  w.fire("2026-03-29T01:15Z");
  w.visible(["running"], "1 running", "t3code://");
  widget("2026-03-29T00:55Z", "02:10-02:40").deadline("2026-03-30T00:10Z");
});

test("both occurrences of a repeated hour follow the wall clock", () => {
  const w = widget("2026-10-25T00:29Z", "02:30-03:30");
  w.fire("2026-10-25T00:30Z");
  w.visible([], "all quiet");
  w.fire("2026-10-25T01:00Z");
  w.visible(["running"], "1 running", "t3code://");
  w.fire("2026-10-25T01:30Z");
  w.visible([], "all quiet");
  w.deadline("2026-10-25T02:30Z");
  widget("2026-10-25T00:50Z", "02:10-02:40").deadline("2026-10-25T01:10Z");
});

test("marks and atomic summary keep priority through a pulse and schedule change", () => {
  assert.match(html, /id="stage"[^>]*aria-hidden="true"/);
  assert.match(html, /id="sr"[^>]*aria-atomic="true"/);
  const w = widget("2026-01-01T20:59:40Z", "22:00-07:00", { waiting: 1, failed: 2, done: 3, running: 4 });
  const link = "t3code://threads/local/chat";
  w.visible(["waiting", "failed", "done"], "1 chat needs input, 2 failed, 3 done", link);
  w.fire("2026-01-01T20:59:55Z");
  assert.equal(w.page.rimMode, "steady");
  w.fire("2026-01-01T21:00Z");
  w.visible(["waiting", "failed"], "1 chat needs input, 2 failed", link);
  w.deadline("2026-01-02T06:00Z");
});

test("no display timer for invalid, disabled, lost, idle or permanently quiet states", () => {
  const now = "2026-01-01T21:00Z";
  for (const hours of ["", "22:00-22:00", "24:00-06:00", "10:60-7:00", "oops"]) widget(now, hours).deadline();
  const w = widget(now, "22:00-07:00");
  w.page.t3Config({ preset: "quiet" });
  w.deadline();
  widget(now, "22:00-07:00", {}).deadline();
  const lost = widget(now, "22:00-07:00", { updated: 0, running: 1 });
  lost.deadline();
  lost.visible(["lost"], "connection lost", "t3code://");
});

test("resume and unchanged replies catch clock changes without polling the clock", () => {
  const w = widget("2026-01-01T20:59:45Z", "22:00-07:00");
  w.page.t3SetVisible(false);
  w.deadline();
  w.jump("2026-01-01T21:00:05Z");
  w.page.t3SetVisible(true);
  w.visible([], "all quiet");
  w.deadline("2026-01-02T06:00Z");
  w.jump("2026-01-01T20:55Z");
  w.reply();
  w.visible(["running"], "1 running", "t3code://");
  w.deadline("2026-01-01T21:00Z");
  w.jump("2026-01-01T21:01Z");
  w.focus();
  w.visible([], "all quiet");
  w.deadline("2026-01-02T06:00Z");
});

test("a long suspension preserves connection loss until a fresh reply", () => {
  const w = widget("2026-01-01T20:45Z", "22:00-07:00");
  w.page.t3SetVisible(false);
  w.jump("2026-01-01T21:05Z");
  w.page.t3SetVisible(true);
  w.visible(["lost"], "connection lost", "t3code://");
  w.deadline();
  w.reply();
  w.visible([], "all quiet");
  w.deadline("2026-01-02T06:00Z");
});

test("a time zone change on an unchanged reply handles a half-hour spring gap", () => {
  const w = widget("2026-10-03T15:25Z", "02:10-02:45");
  w.deadline("2026-10-04T00:10Z");
  const originalZone = process.env.TZ;
  try {
    process.env.TZ = "Australia/Lord_Howe";
    w.reply();
    w.fire("2026-10-03T15:30Z");
    w.visible([], "all quiet");
    w.deadline("2026-10-03T15:45Z");
  } finally {
    process.env.TZ = originalZone;
  }
});

test("a boundary during a failure leaves its original rim deadline intact", () => {
  const w = widget("2026-01-01T20:59:30Z", "22:00-07:00", { failed: 1, running: 1 });
  w.fire("2026-01-01T21:00Z");
  w.visible(["failed"], "1 failed", "t3code://threads/local/chat");
  assert.equal(w.page.rimMode, "half");
  w.fire("2026-01-01T21:00:30Z");
  assert.equal(w.page.rimActive, null);
  w.deadline("2026-01-02T06:00Z");
});

test("Waiting is static, distinct from input, and updates on count changes alone", () => {
  const w = widget("2026-01-01T20:59:00Z", "", { blocked: 1 });
  w.visible(["blocked"], "1 waiting", "t3code://");
  assert.match(w.page.marks.innerHTML, /stroke="#A3A3A3".*<circle cx="12" cy="12" r="2[.]5" fill="#A3A3A3" stroke="none"/);
  w.page.t3Config({ preset: "ambient" });
  assert.equal(w.page.rimActive, null);
  w.deadline();
  w.page.applyState({ ...w.page.state, blocked: 12 });
  w.visible(["blocked"], "12 waiting", "t3code://");
  assert.match(w.page.marks.innerHTML, />9\+</);
  w.page.applyState({ ...w.page.state, waiting: 1, running: 2 });
  w.visible(["waiting", "running", "blocked"], "1 chat needs input, 2 running, 12 waiting", "t3code://threads/local/chat");
  w.page.applyState({ ...w.page.state, failed: 1 });
  w.visible(["waiting", "failed", "running"], "1 chat needs input, 1 failed, 2 running", "t3code://threads/local/chat");
  w.page.t3Config({ preset: "quiet" });
  w.visible(["waiting", "failed"], "1 chat needs input, 1 failed", "t3code://threads/local/chat");
});

test("Waiting alone respects quiet hours, connection loss and older servers", () => {
  const w = widget("2026-01-01T20:59:00Z", "22:00-07:00", { blocked: 1 });
  w.fire("2026-01-01T21:00Z");
  w.visible([], "all quiet");
  w.fire("2026-01-02T06:00Z");
  w.visible(["blocked"], "1 waiting", "t3code://");
  const legacy = { ...w.page.state, total: 1 };
  delete legacy.blocked;
  assert.equal(w.page.validStatus(legacy), true);
  for (const blocked of [-1, 1.5, "2", null]) assert.equal(w.page.validStatus({ ...legacy, blocked }), false);
  w.page.applyState(legacy);
  w.visible([], "all quiet");
  w.page.applyState({ ...legacy, blocked: 1, updated: 0 });
  w.visible(["lost"], "connection lost", "t3code://");
});

test("two live display releases refresh CSS and marks without stacking handlers", () => {
  const { execFileSync } = require("node:child_process");
  const bundle = execFileSync("python3", ["-c",
    "from tools.build_widget import phone_display; import sys; sys.stdout.buffer.write(phone_display()[1])"
  ], { cwd: __dirname, encoding: "utf8" });
  const w = widget("2026-01-01T20:59:00Z", "", { blocked: 1 });
  const p = w.page, css = { textContent: "" };
  p.navigator = { userAgent: "iPhone" };
  p.document.querySelector = name => name === "style" ? css : null;
  p.document.currentScript = { request: { round: p.round } };
  const original = p.applyState;
  vm.runInContext(bundle, p);
  assert.match(css.textContent, /#plate/);
  assert.match(p.t3DisplayVersion, /^[a-f0-9]{16}$/);
  const version = p.t3DisplayVersion, first = p.render;
  vm.runInContext(bundle, p);
  assert.equal(p.render, first);
  const next = bundle.replaceAll(version, "123456789abcdef0").replaceAll("#A3A3A3", "#AABBCC");
  p.document.currentScript.request.round = {};
  vm.runInContext(next, p);
  assert.equal(p.render, first);
  p.document.currentScript.request.round = p.round;
  vm.runInContext(next, p);
  assert.equal(p.applyState, original);
  assert.equal(p.t3DisplayVersion, "123456789abcdef0");
  assert.match(p.marks.innerHTML, /#AABBCC/);
  w.visible(["blocked"], "1 waiting", "t3code://");
  p.t3Config({preset:"quiet"});
  w.visible([], "all quiet");
  p.applyState({ ...p.state, waiting: 1 });
  w.visible(["waiting"], "1 chat needs input", "t3code://threads/local/chat");
});
