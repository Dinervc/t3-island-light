# T3 Island Light

**See whether an AI coding chat needs you, without opening the app.**

T3 Island Light is a compact status indicator for T3 Code, an AI coding chat app. It
draws shape-coded marks and a rim light around Dynamic Island on iPhone. When
nothing is happening, it draws nothing.

![An indigo rim around Dynamic Island with an indigo disc, red cross and green check above it](docs/screenshot-iphone.png)

*Demo render: needs input, failed and done at once.*

[States](#what-it-shows) · [How it works](#how-it-works) · [Run the server](#run-the-server) · [Run the widget](#run-the-widget) · [Addresses](#addresses) · [Development](#development) · [Design](#design)

## Supported and tested

For live status, run T3 Code and Python 3.7+ on **macOS or Linux**. The server
uses POSIX process handling. You can view the widget in a browser without a
mobile device or script host. Demo mode also works without a server.

The iPhone and iPad overlay requires a [separate script host](#on-an-iphone)
that targets **iOS and iPadOS 27.0–27.2.1**. The host is not included.
Tested only on iPhone 17 Pro Max (iOS 27.2) and iPad Pro 13-inch (M5)
(iPadOS 27.0); other devices and versions are untested. See
[SUPPORT.md](SUPPORT.md) for the full support matrix.

## What it shows

The standard preset shows the most urgent state first. Each state has a
distinct shape, so you can tell them apart without color.

| State | Looks like | Mark | Rim | Meaning |
| --- | --- | --- | --- | --- |
| **Needs input** | <img src="docs/states/needs-input.png" width="220" alt="Indigo disc with an indigo rim"> | Indigo disc | Indigo, pulses then settles | A chat is waiting for an answer, or is blocked waiting on another chat |
| **Failed** | <img src="docs/states/failed.png" width="220" alt="Red cross with a red rim"> | Red cross | Red. The rim can flash once, then goes dark after about a minute. The cross remains. | A run failed in the last 15 minutes |
| **Done** | <img src="docs/states/done.png" width="220" alt="Green check with a green rim"> | Green check | Green, stays lit | A run finished and you have not visited or settled the chat since |
| **Running** | <img src="docs/states/running.png" width="220" alt="Blue arc"> | Blue arc, turns continuously | None | A run is confirmed live |
| **Connection lost** | <img src="docs/states/lost.png" width="220" alt="Gray dashed ring"> | Gray dashed ring | None | No answer for about 30 seconds, or the server has stale data |
| **Idle** | <img src="docs/states/idle.png" width="220" alt="Nothing drawn"> | None | None | Nothing to report |

When several states apply at once:

![Indigo disc, red cross and green check with an indigo rim](docs/states/mixed.png)

- **Marks count chats**, one mark per state, up to `9+`. A count of 1 is shown
  by the mark alone; digits start at 2.
- **At most three marks** are shown, in the fixed order needs input, failed,
  done, running. If all four apply, running is dropped.
- **The rim shows only the most urgent state:** needs input, then failed, then
  done. Only the ambient preset lights the rim for running.
- **Done can include runs that finished while the server was off.** The server
  discovers unseen completions from the last 24 hours. Done remains until
  you visit or settle the chat after completion, or a newer run replaces it.
- **Blank can also mean the first connection is pending.** The 30-second
  connection-loss timer starts with the first request and resets on each valid
  response. Stale data (`updated: 0`) shows the dashed ring immediately.

In the island layout, the marks float in a small capsule above Dynamic Island
and the rim follows the pill. On screens wider than 700 pt, the automatic
layout puts the marks at the top center and lights the screen border when a
state calls for a rim.

Tapping the island while a mark is visible tries to open T3 Code. This requires
the host's `hook` helper and an installed app that handles `t3code://` links.
**Chat selection is best effort.** If several chats need you, a wait confirmed
by the CLI may be different from the one linked. If either ID is missing, the
link opens the app. The host skips taps when it cannot measure the pill or
when the pill looks expanded based on its size.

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
3. The **display script** shows a copy of the widget in a transparent,
   touch-through window on iPhone or iPad. It passes the widget the screen
   dimensions and live island bounds, so the rim fits the screen or pill.

| File | Role |
| --- | --- |
| [`status_server.py`](status_server.py) | The status server |
| [`indicator.html`](indicator.html) | The widget |
| [`ios-display.js`](ios-display.js) | The iPhone and iPad display script, with its own copy of the widget |
| [`test_status_server.py`](test_status_server.py) | Unit tests for the server |
| [`tools/build_widget.py`](tools/build_widget.py) | Copies `indicator.html` into `ios-display.js` |
| [`tools/render_states.py`](tools/render_states.py) | Renders the bare widget on black, overwriting the [state images](#state-images) |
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
opens the T3 Code database read-only. It saves thread and run ID pairs in a
per-project `t3status-done-<project hash>.json` file under `~/.t3` to remember
pending completions and background work across restarts.

| Option | Default | Purpose |
| --- | --- | --- |
| `--port` | `8787` | Port to listen on |
| `--host` | `127.0.0.1` | Address to listen on |
| `--project` | parent of this folder | T3 Code project folder to report |
| `--done-seconds` | `15` | Unused. Done has no fixed expiry. |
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

`ios-display.js` is not a standalone app or a web page. On both iPhone and
iPad, you supply a script host that can create system-level UIKit windows.
The host is not included. Displaying status requires `cls`, `views`, `pref`,
`log`, `every`, `onSwitch` and `onPrefs`. Only tap support requires `hook`
and a registered `t3code://` handler.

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
| `preset` | `standard` | `quiet` (hides done and running), `standard`, `ambient` (also a steady blue rim while running) |
| `quietHours` | off | `HH:MM-HH:MM`; hides done and running, needs input and failed still show |
| `layout` | `auto` | `auto` uses the edge form above 700 pt wide and the island form otherwise. Force `island`, `ipad` or `ipad-narrow` (both edge), or `lamp` |

The island layout uses a window 80 pt high. Forcing `ipad`, `ipad-narrow`
or `lamp` uses the full screen at any width. If an older display script clips
these layouts to 80 pt on screens narrower than 700 pt, reload the current
`ios-display.js`.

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

You can give two addresses, such as home network and VPN. The widget tries
the first address initially and then prefers the last one that worked.
On error, it tries the other address immediately.
If the first request stalls, the widget cancels it after 5 seconds, before
the 6-second fallback can fire. It starts a new round at the same address
and can try the other address 6 seconds into that round.

The widget starts in held mode. An unchanged revision returned in under
300 ms switches it to polling. A reply taking 300 ms or more switches it
back to held mode. The fallback delay is 6 seconds in held mode and 1.5
seconds in polling mode. A valid reply sets the next deadline using the
mode before the switch (25 seconds held, 5 seconds polling). A timeout
sets the next deadline to twice the current mode's normal value.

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

The committed tiles show the transparent widget over a simulated display and
camera cutout. The [social image](marketing/social-square.html) uses these
finished tiles. To recreate the presentation, use the original
[`idle.png`](docs/states/idle.png) as the background of a 440 × 80 CSS pixel
viewport. For example, save this HTML next to `indicator.html` and change the
iframe query for each state.

```html
<!doctype html>
<style>
  body { margin: 0; overflow: hidden; background: url(docs/states/idle.png) 0 0 / 440px 80px no-repeat; }
  iframe { position: absolute; top: 9px; left: 0; width: 440px; height: 80px;
           border: 0; transform-origin: 50% 0; transform: scale(1.167); }
</style>
<iframe src="indicator.html?demo=waiting:1"></iframe>
```

After the marks appear, capture the viewport at 3× and save each 1320 × 240
PNG in `docs/states/`. Keep the original idle tile as the background.

| Tile | Query |
| --- | --- |
| `idle.png` | `?demo=none` |
| `running.png` | `?demo=running:1` |
| `needs-input.png` | `?demo=waiting:1` |
| `failed.png` | `?demo=failed:1` |
| `done.png` | `?demo=done:1` |
| `lost.png` | `?demo=lost:1&lost=1` |
| `mixed.png` | `?demo=waiting:1,failed:1,done:1,running:2` |

Run `python3 tools/make_sheet.py` to rebuild `docs/states.png` from the tiles.
For a bare widget preview, `python3 tools/render_states.py` renders
`indicator.html` in demo mode on black. **It overwrites the tiles in
`docs/states/`** and omits the simulated display. Both scripts need Chrome or
Chromium. If yours isn't found, set `CHROME` to its path.

### Publishing the marketing pages

The `marketing/` folder uses relative links to `docs/states/`, `README.md`,
`DESIGN.md` and `LICENSE` in its parent directory. If you deploy it separately,
preserve that structure or update the links and asset paths.

### Timing

Timing constants are at the top of `status_server.py` and at the start of the
script in `indicator.html`.

## Design

The widget uses shape-coded marks, a floating capsule, a rim light and a
connection-loss indicator. It supports Reduce Motion and increased contrast.
The illustration below shows an earlier concept — from before I realised how bad an idea bringing the notch back would be.

![Concept with six states: idle, running, needs input, failed, done and connection lost](docs/concept.svg)

[DESIGN.md](DESIGN.md) separates current behavior from the original proposal and remaining goals.
The shapes build on the "Marks" variant of an [early mockup](mockup.png).

## License

[MIT](LICENSE). Keep the copyright and permission notices in all copies or
substantial portions of the software.

T3 Island Light is an independent, unofficial third-party project. It is unaffiliated
with T3 Code or Apple. iPhone, iPad and Dynamic Island are trademarks of Apple Inc.
