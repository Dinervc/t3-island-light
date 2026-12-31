# T3 Island Light

**See whether an AI coding chat needs you, without opening the app.**

T3 Island Light is a compact status indicator for T3 Code, an AI coding chat app. It
draws shape-coded marks and a rim light around the iPhone's Dynamic Island. When
nothing is happening, it draws nothing.

![T3 Island Light: the island with an amber rim and three marks above it — needs input, failed and done](docs/screenshot-iphone.png)

*Demo render: needs input, failed and done at once.*

[States](#what-it-shows) · [How it works](#how-it-works) · [Run the server](#run-the-server) · [Run the widget](#run-the-widget) · [Addresses](#addresses) · [Development](#development) · [Design](#design)

## Supported and tested

T3 Island Light supports **iOS and iPadOS 27.0–27.2.1**. We tested it on iPhone 17
Pro Max (iOS 27.2) and iPad Pro 13-inch (M5) (iPadOS 27.0). Other devices
are untested. See [SUPPORT.md](SUPPORT.md) for the full support matrix.

You need a computer running T3 Code with Python 3.7+ and a script host on
your iPhone or iPad that provides the [required helpers](#on-an-iphone).

## What it shows

The standard preset shows the most urgent state first. Each state has a
distinct shape, so you can tell them apart without color.

| State | Looks like | Mark | Rim | Meaning |
| --- | --- | --- | --- | --- |
| **Needs input** | <img src="docs/states/needs-input.png" width="220" alt="Amber disc with an amber rim"> | Amber disc | Amber, pulses then settles | A chat is waiting for an answer, or is blocked waiting on another chat |
| **Failed** | <img src="docs/states/failed.png" width="220" alt="Red cross with a red rim"> | Red cross | Red, flashes once then settles | A run failed in the last 15 minutes |
| **Done** | <img src="docs/states/done.png" width="220" alt="Mint check"> | Mint check | Mint, stays lit | A run finished and you have not visited the chat since |
| **Running** | <img src="docs/states/running.png" width="220" alt="White arc"> | White arc, turns continuously | None | A run is confirmed live |
| **Connection lost** | <img src="docs/states/lost.png" width="220" alt="Gray dashed ring"> | Gray dashed ring | None | No answer for about 30 seconds, or the server has stale data |
| **Idle** | <img src="docs/states/idle.png" width="220" alt="Nothing drawn"> | None | None | Nothing to report |

When several states apply at once:

![Three marks with an amber rim](docs/states/mixed.png)

- **Marks count chats**, one mark per state, up to `9+`. A count of 1 is shown
  by the mark alone; digits start at 2.
- **At most three marks** are shown, in the fixed order needs input, failed,
  done, running. If all four apply, running is dropped.
- **The rim shows only the most urgent state:** needs input, then failed, then
  done. Running never lights it.
- **Done can include runs that finished while the server was off.** The server
  discovers unseen completions from the last 24 hours. Once recorded, a
  completion stays until you visit the chat or a newer run replaces it.
- **Blank can also mean the first connection is pending.** The 30-second
  connection-loss timer starts with the first request and resets on each valid
  response. Stale data (`updated: 0`) shows the dashed ring immediately.

On iPhone, the marks float in a small capsule above the Dynamic Island and the
rim follows the pill. The iPad form puts the marks at the top center and lights
the screen border when a state calls for a rim.

On hosts with the `hook` helper, tapping the island while a mark is visible
tries to open T3 Code. **Chat selection is best effort.** If several chats
need you, a wait confirmed by the CLI may be different from the one linked.
If either ID is missing, the link opens the app. The host skips taps when
the pill looks expanded based on its size.

<details>
<summary>All states in one image</summary>

![T3 Island Light in every state: idle, running, needs input, failed, done, connection lost and mixed](docs/states.png)

</details>

## How it works

```
T3 Code database (read-only) ─┐
                              ├─ status_server.py ── HTTP :8787 ── indicator.html
T3 Code CLI (live check) ─────┘                                     └─ embedded in ios-display.js
```

1. The **server** runs on the computer that runs T3 Code. It reads chat states
   from the database and asks the T3 Code CLI whether each run is really live.
   It can hold a request with a matching revision for up to 20 seconds.
2. The **widget** asks the server for changes and draws the result.
3. The **iPhone script** shows a copy of the widget in a transparent,
   touch-through window at the top of the screen and passes it the live island
   bounds, so the rim fits the actual pill.

| File | Role |
| --- | --- |
| [`status_server.py`](status_server.py) | The status server |
| [`indicator.html`](indicator.html) | The widget |
| [`ios-display.js`](ios-display.js) | The iPhone script, with its own copy of the widget |
| [`test_status_server.py`](test_status_server.py) | Unit tests for the server |
| [`tools/build_widget.py`](tools/build_widget.py) | Copies `indicator.html` into `ios-display.js` |
| [`tools/render_states.py`](tools/render_states.py) | Renders the state images in `docs/states/` |
| [`tools/make_sheet.py`](tools/make_sheet.py) | Builds the overview `docs/states.png` |
| [`DESIGN.md`](DESIGN.md) | The design direction and what was built |
| [`mockup.html`](mockup.html), [`mockup.png`](mockup.png) | An early visual study, not used at runtime |

## Run the server

Use Python 3.7+ (standard library only) on a POSIX system such as macOS or
Linux. The server uses POSIX process groups to clean up timed-out CLI calls.
It expects T3 Code in `~/.t3`, with its `bin/t3` command and
`userdata/statev2.sqlite` database.

### 1. Put this folder in the right place

The server reports only the chats of the T3 Code project whose workspace root is
this folder's direct parent:

```
my-project/          <- workspace root of a T3 Code project
└── t3-island-light/       <- this repository
```

> [!IMPORTANT]
> Anywhere else, the server still runs, but every count stays at zero. Pass
> `--project` to point at the right folder instead.

### 2. Start it

```sh
python3 status_server.py
```

#### Privacy and network access

The default bind address is loopback (`127.0.0.1`). Only this computer can
reach the server. For a phone or tablet, pass `--host` with the computer’s
address on a trusted network. Use that same address in the widget.

> [!WARNING]
> `--host 0.0.0.0` exposes the server on all IPv4 interfaces. HTTP is
> unencrypted, authentication is off by default and the server allows any web
> origin. Reachable clients can read activity counts, timing data, a thread ID
> and the environment ID. **Setting `--key` prevents the supplied widget from
> connecting** because it sends no key.

The status response contains no chat titles or message content. The server
opens the T3 Code database read-only. It saves thread and run ID pairs in
`~/.t3/t3status-done.json` to remember unvisited completions across restarts.

| Option | Default | Purpose |
| --- | --- | --- |
| `--port` | `8787` | Port to listen on |
| `--host` | `127.0.0.1` | Address to listen on |
| `--project` | parent of this folder | T3 Code project folder to report |
| `--done-seconds` | `15` | Unused: done persists until the chat is visited |
| `--failed-minutes` | `15` | How long a failed run counts as failed |
| `--key` | none | Require `?key=` on requests (the widget does not send a key yet) |

### 3. Check it

With the default host, check from a second terminal. If you changed the bind
address, substitute it for `localhost`.

```sh
curl http://localhost:8787/status
```

```json
{
  "running": 2, "waiting": 1, "failed": 0, "done": 0, "total": 7,
  "updated": 1735689601, "rev": 4, "oldestWaiting": 12,
  "thread": "<chat id>", "environment": "<environment id>"
}
```

`waiting` counts chats needing input and `total` counts visible chats.
`updated` is a Unix timestamp. `rev` changes with the counts, the selected thread or
`oldestWaiting`, the estimated age in seconds of the oldest known wait.
`thread` and `environment` identify a candidate chat and its T3 Code
environment for a tap. Either can be empty. Stale responses retain `rev`,
set other numbers to zero and return empty IDs.

| Path | Response |
| --- | --- |
| `/status`, `/t3status.json` | JSON |
| `/t3status.js` | The same data as a `t3status({...});` script call, used by the widget |
| `/t3status.js?since=<rev>` | Held for up to 20 seconds only if `since` matches the current revision |

## Run the widget

### In a browser

Open `indicator.html` on the machine running the server. The background is
transparent. The page can look idle for about 30 seconds if the first request
gets no response.

Add `?demo=waiting:1,failed:1,done:1,running:2` to draw any state without a
server. `?preset=quiet`, `?preset=ambient`, `?quietHours=22:00-07:00` and
`?layout=lamp` work in the browser too.

### On an iPhone

`ios-display.js` is not a standalone app or a web page. It needs a script host
that can create UIKit windows and provides these helpers: `cls`, `views`, `pref`,
`log`, `every`, `onSwitch`, `onPrefs` and `hook` (used for the island tap).

Load `ios-display.js` in that host and set the `servers` preference as described
under [Addresses](#addresses).

The script measures the live Dynamic Island pill in SpringBoard's
SystemAperture window and passes its bounds to the widget. If measurement
fails, the script assumes a centered 125.3 × 36.7 pt pill at y = 14 pt.
Capture and video detection are best effort. Status may be visible in a
recording or on the lock screen.

Settings (host preferences):

| Setting | Default | Purpose |
| --- | --- | --- |
| `servers` | `http://your-mac.local:8787` | Addresses, tried in order |
| `preset` | `standard` | `quiet` (hides done and running), `standard`, `ambient` (also a faint white rim while running) |
| `quietHours` | off | `HH:MM-HH:MM`; hides done and running, needs input and failed still show |
| `layout` | `auto` | `auto` uses the edge form above 700 pt wide and the island form otherwise. Force `island`, `ipad` or `ipad-narrow` (both edge), or `lamp` |

## Addresses

Use a full URL including `http://` and the port. The browser default works
with the local server. If the iOS address list is empty, the script tries
the placeholder host below.

| Where | How to set it | Default |
| --- | --- | --- |
| `indicator.html` | Edit the `var bases` array | `http://localhost:8787` |
| `ios-display.js` | Set the host's `servers` preference to a comma-separated list | `http://your-mac.local:8787` when the list is empty |

You can edit the browser addresses directly in `indicator.html`. Keep one
`var bases = [...];` declaration with quoted strings. The build script replaces
the array with `__BASES__`, so browser addresses stay out of the iOS copy.

You can give two addresses, such as home network and VPN. The widget stays on the
last one that worked and tries the other if that one fails or takes over
1.5 seconds (6 seconds while a request is held).

Keep private addresses out of commits. On the iPhone, prefer the `servers`
preference over editing the file.

## Development

### Tests

Run them from this folder. They use fake data and don't need T3 Code:

```sh
python3 -m unittest -v
```

### Sync the iPhone copy

`ios-display.js` holds a copy of `indicator.html` in `T3_HTML`, with `__BASES__`
in place of the address list. After changing the widget, update the copy:

```sh
python3 tools/build_widget.py
python3 tools/build_widget.py --check
```

### State images

```sh
python3 tools/render_states.py
python3 tools/make_sheet.py
```

`render_states.py` renders the real `indicator.html` in demo mode and rewrites
the images in `docs/states/`; `make_sheet.py` rebuilds the overview
`docs/states.png`. They need Chrome or Chromium. If yours isn't found, set
`CHROME` to its path.

### Timing

Timing constants are at the top of `status_server.py` and at the start of the
script in `indicator.html`.

## Design

The widget uses shape-coded marks, a floating capsule, a rim light and a
connection-loss indicator. It supports Reduce Motion and increased contrast.
The illustration below shows an earlier concept.

![Concept with six states: idle, running, needs input, failed, done and connection lost](docs/concept.svg)

[DESIGN.md](DESIGN.md) separates current behavior from the original proposal and remaining goals.
The shapes build on the "Marks" variant of an [early mockup](mockup.png).

## License

[MIT](LICENSE). Keep the copyright and permission notices in all copies or
substantial portions of the software.

T3 Island Light is an independent, unofficial third-party project. It is unaffiliated
with T3 Code or Apple. iPhone, iPad and Dynamic Island are trademarks of Apple Inc.
