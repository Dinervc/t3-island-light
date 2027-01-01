# What to expect from T3 Island Light

T3 Island Light is a compact status indicator for T3 Code. It shows whether a
coding chat needs you without opening the app—nothing more. It does not manage
chats or let you reply from the island.

It runs in two parts: a small Python server on the computer running T3 Code,
and a display script inside a separate iOS/iPadOS script host.

## What appears on screen

Default (`standard`) preset, ordered from most to least urgent:

| State | Visual | Meaning | Over time |
| --- | --- | --- | --- |
| **Needs input** | Indigo disc (`#A4B3FF`), indigo rim | A chat is waiting for your answer | Pulses for ~15 s of wait age, then holds steady |
| **Failed** | Red cross (`#FF6467`), red rim | A run failed in the last 15 min | Rim flashes once and goes dark after ~1 min; cross stays until expiry |
| **Done** | Green check (`#00D492`), green rim | A run finished | Rim blooms and stays lit until you visit or settle the chat, or a newer run replaces it |
| **Running** | Blue dashed circle (`#51A2FF`), no rim | A run is actively working | Stays still like T3 Code’s working icon (`ambient` adds a steady blue rim) |
| **Waiting** | Gray dashed circle with a center dot (`#A3A3A3`) | A chat is waiting for another thread or task | Stays still with no rim |
| **Connection lost** | Gray dashed ring (`#A1A1A1`), no rim | No valid reply for ~55 s, or server data is stale | Replaces all marks until fresh data arrives |
| **Idle** | Nothing | Nothing to report | Screen stays blank |

When several states apply:

- One chat shows the mark alone; digits appear from `2` to `9+`.
- The first three active states appear in order of priority (needs input,
  failed, done, running, waiting).
- Only the highest-priority state lights the rim (needs input → failed → done).

On **iPhone**, marks float above Dynamic Island and the rim hugs the pill. On
**iPad** (screens wider than 700 pt), marks sit in a top-center capsule and the
rim traces the screen border (contrast varies with underlying content). Display
works without `hook`; with `hook` and a registered `t3code://` handler, tapping
the compact island opens T3 Code or the newest-updated chat in the
highest-priority glowing state.

## What it needs

- **Computer:** macOS or Linux running T3 Code and Python 3.7+ (standard
  library only), with `status_server.py` running.
- **iPhone or iPad:** a script host such as [JinSB](https://github.com/34306/jinsb) 2.3.0 targeting **iOS and iPadOS
  27.0–27.2.1** that can create system-level UIKit windows and expose the
  helpers listed in [README.md](../README.md#on-an-iphone). The host is not
  included. Tested on iPhone 17 Pro Max (iOS 27.2) and iPad Pro 13-inch (M5)
  (iPadOS 27.0).
- **Network:** a trusted LAN or VPN path from device to computer. Bind the
  server with `--host` and enter its URL in `servers` (an empty list falls back
  to `http://your-mac.local:8787`).

To try it without a phone or server, open `indicator.html` in a desktop browser
with `?demo=waiting:1,running:2`.

## What it does not do

- No sounds.
- No chat titles or message content.
- No progress bars.
- No usage statistics.
- No replying, starting, or stopping chats.

The server opens T3 Code's database read-only and never modifies chats. It
writes one small JSON file (`~/.t3/t3status-done-<project hash>.json`) to
remember pending Done marks across restarts.

## Privacy and networking

Each status response contains only counts, a revision, a timestamp, the oldest
wait age, and thread/environment IDs for tap-to-open—no chat titles or message
content.

The server binds to `127.0.0.1` by default. Exposing it on a network via
`--host` serves unencrypted HTTP with open CORS (`*`) and no auth by default,
so run it only on a network you trust. Enabling `--key` prevents the supplied
widget from connecting because it sends no key.

## Limits

- **One project at a time.** Pointing at the wrong workspace folder leaves all
  counts at zero.
- **Blank startup window.** First launch looks idle until a reply arrives or
  the ~30-second timeout shows the dashed ring. Stale replies (`updated: 0`)
  show the ring immediately.
- **20-second long polls.** Matching `since=<rev>` requests stay open up to
  45 s waiting for a change.
- **Expiration and discovery.** Failures expire after 15 minutes
  (`--failed-minutes`). Unseen completions are discovered up to 24 hours back
  and remain until visited, settled, or superseded.
- **Non-island iPhones.** Falls back to a centered position near the top edge.
- **Lock Screen and recordings.** Capture and video hiding check once a second
  on a best-effort basis; status can still appear on the Lock Screen or in
  recordings.
- **iOS internals.** Dynamic Island measurement reads SpringBoard windows and
  can break across OS updates.

## License

[MIT](../LICENSE). Keep the copyright and permission notices in all copies or
substantial portions of the software. Provided without warranty.

**Use at your own risk.** Provided "as is", without warranty of any kind. You
are responsible for your device, your data and anything else you install.

T3 Island Light is an independent, unofficial project unaffiliated with T3 Code
or Apple. iPhone, iPad and Dynamic Island are trademarks of Apple Inc.
