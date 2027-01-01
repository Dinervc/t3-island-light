# T3 Island Light

**Know when an AI coding chat needs you, without opening the app.**

T3 Island Light is an ambient status indicator for T3 Code. It draws shape-coded
marks and a rim light around Dynamic Island on iPhone, or along the screen edge
on iPad. A native Mac app follows Dynamic Island on MacBook Pro. When
nothing needs attention, it draws nothing.

![An indigo rim around Dynamic Island with an indigo disc, red cross and green check above it](docs/screenshot-iphone.png)

*Demo render: needs input, failed and done at once.*

[States](#what-it-shows) · [How it works](#how-it-works) · [Run the server](#run-the-server) · [Run on macOS](#run-on-macos) · [Run the widget](#run-the-widget) · [Addresses](#addresses) · [Development](#development) · [Design](#design)

## Supported and tested

Live status requires T3 Code and Python 3.7+ on **macOS or Linux** (the server
uses POSIX process groups). The widget can run in any desktop browser without a
mobile device or script host, and demo mode works without a server.

The iPhone and iPad overlay requires a [separate script host](#on-an-iphone)
targeting **iOS and iPadOS 27.0–27.2.1** (not included). Tested on iPhone 17
Pro Max (iOS 27.2) and iPad Pro 13-inch (M5) (iPadOS 27.0); other devices and
versions are untested. See [SUPPORT.md](SUPPORT.md) for the full compatibility
matrix.

## What it shows

The five chat states have distinct shapes, even in grayscale. The default
`standard` preset ranks states from most to least urgent:

| State | Preview | Mark | Rim | Meaning |
| --- | --- | --- | --- | --- |
| **Needs input** | <img src="docs/states/needs-input.png" width="220" alt="Indigo disc with an indigo rim"> | Indigo disc (`#A4B3FF`) | Indigo; pulses for 15 s, then holds steady | A chat is waiting for your answer |
| **Failed** | <img src="docs/states/failed.png" width="220" alt="Red cross with a red rim"> | Red cross (`#FF6467`) | Red; flashes once, then goes dark after ~1 min while the cross stays | A run failed in the last 15 minutes |
| **Done** | <img src="docs/states/done.png" width="220" alt="Green check with a green rim"> | Green check (`#00D492`) | Green; blooms, then stays lit | A run finished and the chat has not been visited or settled since |
| **Running** | <img src="docs/states/running.png" width="220" alt="Blue dashed circle"> | Static dashed circle in T3 Code blue (`#51A2FF`) | None (`ambient` adds a steady blue rim) | A run is actively working |
| **Waiting** | <img src="docs/states/waiting.svg" width="220" alt="Gray dashed circle with a center dot"> | Gray dashed circle with a solid center dot (`#A3A3A3`) | None | A chat is waiting on another thread, a subagent, or a background task |
| **Connection lost** | <img src="docs/states/lost.png" width="220" alt="Gray dashed ring"> | Gray dashed ring (`#A1A1A1`) | None | No valid reply for ~55 s, or the server reported stale data |
| **Idle** | <img src="docs/states/idle.png" width="220" alt="Nothing drawn"> | None | None | Nothing to report |

Running and Waiting match T3 Code’s static Lucide icons `circle-dashed` and
`circle-dot-dashed`. The center dot distinguishes Waiting from Connection lost.
If a chat needs your answer, the indigo disc takes priority.

When several states apply at once:

![Indigo disc, red cross and green check with an indigo rim](docs/states/mixed.png)

- **Counts and order.** One chat shows the mark alone; digits appear from `2` to
  `9+`. Up to three marks appear left to right in fixed order (needs input,
  failed, done, running, waiting). The first three present states are shown.
- **Single rim color.** Only the highest-priority visible state lights the rim:
  needs input, then failed, then done. Only `ambient` lights the rim for
  running.
- **Completion and startup timing.** The server discovers unseen completions
  from the last 24 hours; **Done** clears once you visit or settle the chat, or
  when a newer run replaces it. Initial startup looks blank until the first
  reply arrives or the 55-second timeout expires. Stale server data
  (`updated: 0`) shows the dashed ring immediately.
- **Layout and taps.** On screens up to 700 pt wide, marks sit in a black
  capsule above Dynamic Island and the rim hugs the pill. Above 700 pt, the
  capsule centers at the top and the rim follows the screen border. Tapping the
  island while a mark is visible opens T3 Code—or the newest-updated chat in the
  highest-priority glowing state—when the host provides `hook` and `t3code://`
  is registered. Taps are ignored if the pill cannot be measured or appears
  expanded.

<details>
<summary>State overview</summary>

![T3 Island Light showing idle, running, needs input, failed, done, connection lost and mixed](docs/states.png)

</details>

## How it works

```
T3 Code database (read-only) ─┐
                              ├─ status_server.py ── HTTP :8787 ── indicator.html
T3 Code CLI (live check) ─────┘                                     └─ embedded in ios-display.js
```

1. **Server (`status_server.py`).** Runs alongside T3 Code, reads its SQLite
   database read-only, verifies active runs through the T3 Code CLI, and holds
   matching long-poll requests for up to 45 seconds.
2. **Widget (`indicator.html`).** Fetches status updates and renders the marks,
   rim light, and live screen-reader summary.
3. **Display script (`ios-display.js`).** Hosts an embedded copy of the widget
   in a transparent, touch-through UIKit window on iPhone or iPad, feeding it
   screen metrics and live Dynamic Island bounds.

| File | Role |
| --- | --- |
| [`status_server.py`](status_server.py) | Local HTTP status server |
| [`mac/`](mac/) | Native Swift/AppKit Dynamic Island indicator |
| [`indicator.html`](indicator.html) | Browser widget and source for the embedded iOS copy |
| [`ios-display.js`](ios-display.js) | iPhone/iPad display script with embedded widget HTML |
| [`test_status_server.py`](test_status_server.py) | Unit tests for the server |
| [`tools/build_widget.py`](tools/build_widget.py) | Syncs `indicator.html` into `ios-display.js` |
| [`tools/render_states.py`](tools/render_states.py) | Renders bare widget tiles on black into `docs/states/` |
| [`tools/make_sheet.py`](tools/make_sheet.py) | Combines state tiles into `docs/states.png` |
| [`DESIGN.md`](DESIGN.md) | Visual language, shipping behavior, and design history |
| [`mockup.html`](mockup.html), [`mockup.png`](mockup.png) | Early visual exploration (unused at runtime) |

## Run the server

Requires Python 3.7+ (standard library only) on macOS or Linux, with T3 Code
installed under `~/.t3` (`bin/t3` and `userdata/statev2.sqlite`).

### 1. Point it at a project

The server monitors **one T3 Code project at a time**. By default it uses the
parent directory of this repository:

```
my-project/              <- T3 Code project workspace root
└── t3-island-light/     <- this repository
```

> [!IMPORTANT]
> If the folder is not a T3 Code project workspace root, the server still runs
> with all counts at zero. Pass `--project /path/to/project` to monitor another
> directory.

### 2. Start it

```sh
python3 status_server.py
```

| Option | Default | Purpose |
| --- | --- | --- |
| `--port` | `8787` | TCP port |
| `--host` | `127.0.0.1` | Bind address |
| `--project` | parent folder | T3 Code project workspace to monitor |
| `--done-seconds` | `15` | Unused (Done clears on visit, settle, or a newer run) |
| `--failed-minutes` | `15` | How long failed runs remain counted |
| `--update-phone-display` | off | Serve display updates to outdated iPhone widgets. The Mac deployment command enables this automatically. |
| `--key` | none | Require `?key=` on requests (the hosted browser widget accepts a key) |

#### Network access and privacy

The server binds to loopback (`127.0.0.1`) by default. For phone or tablet
access, pass `--host` with your machine's address on a trusted LAN or VPN and
configure the same URL in the widget.

> [!WARNING]
> HTTP is unencrypted, `Access-Control-Allow-Origin: *` is set, and
> authentication is off by default. Exposing `--host 0.0.0.0` lets any reachable
> client read activity counts, timing metadata, and thread/environment IDs.
> The hosted browser widget supports `--key`. The embedded overlay requires a server with authentication off.

Responses never include chat titles or message content. The server opens
`statev2.sqlite` read-only and stores only pending run IDs in
`~/.t3/t3status-done-<project hash>.json` so unseen completions survive restarts.

### 3. Verify it

```sh
curl http://localhost:8787/status
```

```json
{
  "running": 2, "blocked": 1, "waiting": 1, "failed": 0, "done": 0, "total": 7,
  "updated": 1735689601, "rev": 4, "oldestWaiting": 12,
  "thread": "<chat id>", "environment": "<environment id>"
}
```

`blocked` counts chats in T3 Code’s **Waiting** state. For compatibility,
`waiting` still counts **Needs input** and `oldestWaiting` measures the age
of the oldest input request in seconds. Older servers omit `blocked`.
Update both the server and widget to see the new mark.
`total` counts visible chats and `updated` is a Unix timestamp.
`rev` changes when counts, the oldest request’s start time, or `thread` changes. `thread` and `environment` identify the newest-updated chat in
the highest-priority glowing state (or are empty). When cached status expires, the server publishes one new revision with zero
counts, a zero timestamp, and empty IDs. The next successful refresh advances
the revision again, even when the counts match the last healthy snapshot.

| Path | Response |
| --- | --- |
| `/status`, `/t3status.json` | JSON status object |
| `/t3status.js` | Same payload wrapped in `t3status({...});` |
| `/t3status.js?since=<rev>` | Holds up to 45 s if `since` matches the current revision |

## Run on macOS

The [Swift package](mac/) runs on macOS 13 or later. To build it, use
the macOS 14.2 SDK or later and Swift 5.9 or later.
[Start the server](#run-the-server) once, or use your existing server. From
the repository root in a separate Terminal window, run

```sh
swift build --package-path mac -c release
swift run --package-path mac -c release IslandLight
```

Stop the previous copy with **Control-C** before rebuilding or relaunching.
The app runs without a Dock icon or menu. A transparent
AppKit panel follows the built-in display across Spaces. The rim traces
Dynamic Island. The marks sit to its left, clear of the status icons on the
right. Clicks pass through to the underlying app or menu bar. Idle hides the
panel entirely. In clamshell mode the app uses the primary display.

With existing screen capture access on macOS 14.2 or later, the app tracks
the visible outline of Dynamic Island. The marks follow the left edge as
the island moves with the pointer or expands for a system activity. Larger
activities get a wider rim and a longer glow.

While marks are visible, the app checks which window would receive a click
near either side of the island every 200 ms. A change there or pointer motion
over the island triggers a short burst of ScreenCaptureKit samples, at most
one every 80 ms. Otherwise it checks the outline every 10 seconds when
compact and every 1.5 seconds when expanded. Only the top-center region is
sampled. The app excludes its own overlay, retains only geometry and never
saves or sends images. Tracking stops when idle, locked or asleep.

The app never requests capture permission. If measurement is unavailable
or the outline blends into the background, the rim follows the marks beside
the island. On other displays the marks appear at the top center.

The default server is `http://127.0.0.1:8787`. To change it or the display
settings, pass options after the executable name, for example

```sh
swift run --package-path mac -c release IslandLight --server http://localhost:8787 --preset ambient --quiet-hours 22:00-07:00
```

- `--preset standard` uses the [default marks and rim](#what-it-shows).
  `ambient` adds a steady blue rim for running. `quiet` shows only needs input,
  failed and connection lost.
- `--quiet-hours HH:MM-HH:MM` applies quiet mode during those local hours.
  Overnight ranges work. Reduce Motion and Low Power Mode disable animation.
- `--server` takes one trusted HTTP or HTTPS base URL without a key. The app
  fetches `/status` on startup and resume, then holds one revision request
  at a time. It decodes the JSON inside `t3status(...);` without executing
  scripts. It suspends requests on display sleep, screen lock or user switch.

Run the native tests with `swift test --package-path mac`.

## Run the widget

### In a browser

Open `http://localhost:8787/widget` for a full-screen lamp on black. On a
phone, open the same path using the server's trusted LAN or VPN address.
The widget uses the address and port you opened. With `--key`, append
`#key=<URL-encoded key>` to the link. The browser sends it with same-origin
status requests. Treat the link as a credential. The page itself is public.
You can also open `indicator.html` directly on the server computer.

Preview any state without a server using query parameters:
`?demo=blocked:1`, `?demo=waiting:1,failed:1,done:1,running:2`, `?preset=quiet`, `?preset=ambient`,
`?quietHours=22:00-07:00`, and `?layout=lamp`.

### Deploying to an existing iPhone setup

The default Mac deployment updates the live display and the phone’s installed
copy together. It requires Xcode’s `devicectl`, Node.js, the existing
`com.dinervc.t3status` launch agent and a paired iPhone with the T3 Status
widget already installed in `com.dinervc.jinsb`. Use a trusted network.
The widget loads executable JavaScript from its configured server over HTTP.

After rebuilding the widget and committing the release, run

```sh
python3 tools/deploy.py --check
python3 tools/deploy.py
```

Use `--device <identifier>` or save the paired device identifier in
`~/.local/share/t3-island-light/iphone` on the Mac. The command preserves
widget preferences and launch settings, checks the phone file byte for byte,
and verifies the new server. It keeps backups under
`~/.local/share/t3-island-light/releases/` and attempts to restore both files
if installation or the server health check fails.

The server includes the stylesheet, icons and rendering functions from
`indicator.html` in an outdated iPhone widget’s next JavaScript response.
Current widgets receive only status data. Older widgets without version
support can update during the first 60 seconds after startup. The deployment
reports whether an iPhone acknowledged the display version. This confirms
the client version, not the appearance of a particular state on screen.

Changes outside the display sections, including the native host, transport
and HTML structure, take effect on the next full widget load. The deployment
command leaves the running host alone.

### On an iPhone

`ios-display.js` is not a standalone app or web page. On iPhone and iPad it
runs inside a script host capable of creating system-level UIKit windows —
tested with [JinSB](https://github.com/34306/jinsb) 2.3.0. Displaying status
requires `cls`, `views`, `pref`, `log`, `every`, `onSwitch`, and `onPrefs`.
`hook` is optional—only tap-to-open needs `hook` and an installed `t3code://`
handler.

Load `ios-display.js` in the host and configure `servers` (see
[Addresses](#addresses)). The script reads Dynamic Island bounds from
SpringBoard's `SBSystemApertureWindow` (falling back to a centered
125.3 × 36.7 pt pill at `y = 14 pt`). Screen capture and video detection are
best effort; status can still appear in recordings or on the Lock Screen.

Host preferences:

| Setting | Default | Purpose |
| --- | --- | --- |
| `servers` | `http://your-mac.local:8787` | Comma-separated server URLs, tried in order |
| `preset` | `standard` | `quiet` (hides done, running, and waiting), `standard`, or `ambient` (steady blue rim while running) |
| `quietHours` | off | `HH:MM-HH:MM` window that hides done, running, and waiting while keeping needs input and failed |
| `layout` | `auto` | `auto` uses the edge form above 700 pt wide and the island form otherwise; force `island`, `ipad`, `ipad-narrow`, or `lamp` |

The island layout uses an 80 pt window at the top of the screen; `ipad`,
`ipad-narrow`, and `lamp` use a full-screen window at any width.

## Addresses

Use full URLs including `http://` and the port:

| Target | Configuration | Default |
| --- | --- | --- |
| `indicator.html` | Edit the `var bases` array | `http://localhost:8787` |
| `ios-display.js` | Set the host's `servers` preference (comma-separated) | `http://your-mac.local:8787` when empty |

Keep a single `var bases = [...];` declaration with quoted strings in
`indicator.html`; `tools/build_widget.py` replaces it with `__BASES__` when
generating the iOS copy so desktop addresses never leak into `ios-display.js`.
Keep private addresses out of commits and configure iOS via `servers`.

Multiple addresses (such as LAN and VPN) are tried in order, preferring the
last address that succeeded and failing over to another on error or timeout.
Startup, resume and network reconnection fetch a snapshot. If it stalls, the
widget tries the next address after 1.5 seconds. A long poll can stay quiet
for 45 seconds, so the widget waits 46 seconds before trying an alternate
during a silent hold. An explicit error triggers immediate failover. Endpoints
that return unchanged revisions immediately use adaptive polling.

## Development

### Tests

Unit tests use fixture data and do not require T3 Code:

```sh
python3 -m unittest -v
node --test test_indicator.js test_widget_transport.cjs
node --test test_widget_transport.cjs
```

### Sync the iPhone copy

`ios-display.js` embeds `indicator.html` in `T3_HTML` with `__BASES__` in place
of `bases`. Rebuild and verify after editing the widget:

```sh
python3 tools/build_widget.py
python3 tools/build_widget.py --check
```

### State images

The committed tiles in `docs/states/` composite the transparent widget over the
simulated display in [`docs/states/idle.png`](docs/states/idle.png) and are
reused by [the social card](marketing/social-square.html). To recapture them,
render each query below inside a 440 × 80 CSS pixel viewport using `idle.png`
as the background, capture at 3× (1320 × 240 PNG), and save to `docs/states/`:

```html
<!doctype html>
<style>
  body { margin: 0; overflow: hidden; background: url(docs/states/idle.png) 0 0 / 440px 80px no-repeat; }
  iframe { position: absolute; top: 9px; left: 0; width: 440px; height: 80px;
           border: 0; transform-origin: 50% 0; transform: scale(1.167); }
</style>
<iframe src="indicator.html?demo=waiting:1"></iframe>
```

| Tile | Query |
| --- | --- |
| `idle.png` | `?demo=none` |
| `running.png` | `?demo=running:1` |
| `waiting.png` (vector preview in `waiting.svg`) | `?demo=blocked:1` |
| `needs-input.png` | `?demo=waiting:1` |
| `failed.png` | `?demo=failed:1` |
| `done.png` | `?demo=done:1` |
| `lost.png` | `?demo=lost:1&lost=1` |
| `mixed.png` | `?demo=waiting:1,failed:1,done:1,running:2` |

Run `python3 tools/make_sheet.py` to rebuild `docs/states.png`. For a quick
bare-black preview, `python3 tools/render_states.py` renders `indicator.html`
directly—note that it **overwrites `docs/states/`** without the simulated
display frame. Both scripts require Chrome or Chromium (`CHROME=/path/to/chrome`
overrides auto-detection).

### Marketing pages

`marketing/` links relatively to `docs/states/`, `README.md`, `DESIGN.md`, and
`LICENSE` in the parent directory. Keep that directory layout or update paths
if deploying `marketing/` standalone.

### Timing

Timing constants live at the top of `status_server.py` and in the polling
section of `indicator.html`.

## Design

T3 Island Light uses shape-coded marks (minimum ~7.27:1 contrast against black),
a floating black capsule, a single-color rim light, and an explicit
connection-lost state. It respects Reduce Motion, increased contrast, and Low
Power Mode, and omits sounds, chat titles, progress bars, and usage statistics
by design.

The illustration below shows the earlier docked design.

![Concept with six states: idle, running, needs input, failed, done and connection lost](docs/concept.svg)

See [DESIGN.md](DESIGN.md) for current behavior, color contrast, and the
original design brief. The marks evolve the "Marks" variant of an
[early mockup](mockup.png).

## License

[MIT](LICENSE). Keep the copyright and permission notices in all copies or
substantial portions of the software.

**Use at your own risk.** The software is provided "as is", without warranty of
any kind. It relies on a script host that creates system-level windows on your
device; you are responsible for your device, your data and anything else you
install. Back up before you start.

T3 Island Light is an independent, unofficial project unaffiliated with T3 Code
or Apple. iPhone, iPad and Dynamic Island are trademarks of Apple Inc.
