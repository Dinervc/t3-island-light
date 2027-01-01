// Run the widget's inline script with a virtual clock and local JSONP fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const html = fs.readFileSync(__dirname + '/indicator.html', 'utf8');
const epoch = 1000000;
const script = new vm.Script(html.match(/<script>([\s\S]*?)<\/script>/)[1]);

function widget(serve) {
  let now = 0, id = 0;
  const timers = new Map(), requests = [], events = {};
  function later(fn, ms) {
    timers.set(++id, { at: now + ms, fn });
    return id;
  }
  function advance(ms) {
    const end = now + ms;
    for (;;) {
      const next = [...timers].sort((a, b) => a[1].at - b[1].at)[0];
      if (!next || next[1].at > end) break;
      timers.delete(next[0]);
      now = next[1].at;
      next[1].fn();
    }
    now = end;
  }
  function element() {
    return {
      style: { setProperty() {} }, classList: { toggle() {}, add() {}, remove() {} },
      dataset: {}, offsetWidth: 30, offsetHeight: 10, remove() { this.removed = true; }
    };
  }
  function send(s) {
    const url = new URL(s.src);
    const request = {
      at: now, host: url.host, since: url.searchParams.get('since'),
      fail: () => s.onerror?.(),
      reply(rev, delay = 25) {
        later(() => {
          if (s.removed) return;
          document.currentScript = s;
          page.t3status({ running: rev % 2, waiting: 0, failed: 0, done: 0, total: 1,
            updated: 1, rev, oldestWaiting: 0 });
          document.currentScript = null;
          s.onload?.();
        }, delay);
      }
    };
    requests.push(request);
    serve(request);
  }
  const document = {
    body: element(), documentElement: element(), getElementById: element, createElement: element,
    addEventListener() {}, head: { appendChild: send }
  };
  const page = {
    document, location: { search: '' }, URLSearchParams, Date: { now: () => epoch + now },
    getComputedStyle: () => ({ getPropertyValue: () => '1' }),
    setTimeout: later, clearTimeout: key => timers.delete(key),
    addEventListener(name, fn) { events[name] = fn; }, stop() {}, scrollTo() {}
  };
  page.window = page;
  script.runInNewContext(page);
  page.bases = ['http://lan.test', 'http://vpn.test'];
  events.load();
  advance(0);
  return { page, requests, advance, events };
}

test('healthy 20 s changes use one address for ten minutes', t => {
  const { page, requests, advance } = widget(r => {
    const rev = 1 + Math.floor(r.at / 20000);
    if (r.since === String(rev)) r.reply(rev + 1, 20000 - r.at % 20000 + 25);
    else r.reply(rev);
  });
  for (let rev = 1; rev <= 31; rev++) {
    advance(rev === 1 ? 25 : 20000);
    assert.equal(page.state.rev, rev);
  }
  const alternate = requests.filter(r => r.host === 'vpn.test').length;
  t.diagnostic(`${requests.length} requests, ${alternate} alternate, 31 revisions`);
  assert.equal(alternate, 0);
  assert.equal(requests.length, 31);
});

test('startup fails over quickly and resume snapshots the winning address', t => {
  const { page, requests, advance } = widget(r => {
    if (r.host === 'vpn.test' && r.since !== '1') r.reply(1);
  });
  for (let ms = 0; !page.state.rev && ms < 12000; ms += 25) advance(25);
  assert.equal(page.state.rev, 1);
  const firstReply = page.lastReply - epoch;
  t.diagnostic(`First status after ${firstReply} ms with a stalled primary`);
  assert.equal(firstReply, 1525);
  assert.equal(requests[1].since, null);
  advance(100);
  assert.equal(requests[2].host, 'vpn.test');
  assert.equal(requests[2].since, '1');
  page.t3SetVisible(false);
  advance(60000);
  assert.equal(requests.length, 3);
  page.t3SetVisible(true);
  assert.equal(requests[3].since, null);
  assert.equal(requests[3].host, 'vpn.test');
});

test('a normal 45 s hold stays single, then a silent stall triggers a snapshot', () => {
  const { page, requests, advance } = widget(r => {
    if (r.since !== '1') r.reply(1);
    else if (r.at < 45000) r.reply(1, 45025);
  });
  advance(45250);
  assert.equal(requests.length, 3);
  assert.equal(requests[2].since, '1');
  advance(46025);
  assert.equal(requests[3].host, 'vpn.test');
  assert.equal(requests[3].since, null);
  assert.equal(page.preferred, 1);
  assert.equal(page.lost, false);
});

test('explicit failure during a hold immediately refreshes even an unchanged revision', () => {
  const { page, requests, advance } = widget(r => {
    if (r.since !== '1') r.reply(1);
  });
  advance(10000);
  requests[1].fail();
  advance(25);
  assert.equal(page.preferred, 1);
  assert.equal(requests[2].since, null);
  advance(100);
  assert.equal(requests[3].since, '1');
});

test('legacy immediate responses retain adaptive polling', () => {
  const { requests, advance } = widget(r => r.reply(1));
  advance(60000);
  assert.deepEqual(requests.map(r => r.at), [0, 125, 15125, 30125, 45125]);
});

test('online restarts a silent hold and skips two stalled addresses', () => {
  const { page, requests, advance, events } = widget(r => {
    if (!r.at) r.reply(1);
    if (r.host === 'third.test') r.reply(2);
  });
  page.bases.push('http://third.test');
  advance(5000);
  events.online();
  advance(3025);
  assert.equal(page.state.rev, 2);
  assert.deepEqual(requests.slice(2).map(r => [r.at, r.since]), [
    [5000, null], [6500, null], [8000, null]
  ]);
});

test('stalled snapshot retries back off and stop during suspension', () => {
  const { page, requests, advance, events } = widget(() => {});
  advance(11500);
  assert.deepEqual(requests.map(r => r.at), [0, 1500, 5500, 7000, 11500]);
  advance(44000);
  assert.equal(page.lost, true);
  page.t3SetVisible(false);
  const count = requests.length;
  events.online();
  advance(60000);
  assert.equal(requests.length, count);
});

test('later addresses are reachable within the snapshot deadline', () => {
  const { page, advance } = widget(r => {
    if (r.host === 'fifth.test') r.reply(1);
  });
  page.bases.push('http://third.test', 'http://fourth.test', 'http://fifth.test');
  advance(5000);
  assert.equal(page.preferred, 4);
  assert.equal(page.state.rev, 1);
});
