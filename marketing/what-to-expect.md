# What to expect from T3 Island Light

T3 Island Light shows whether an AI coding chat in T3 Code needs you, without opening
the app. It is a status light. It does not manage chats, and you cannot answer
from it.

This unofficial indicator for T3 Code runs as a server on your computer and a
script on your iPhone or iPad. It requires a separate script host.

## What appears on screen

Default behavior (standard preset):

| State | What you see | When | What changes over time |
| --- | --- | --- | --- |
| **Needs input** | Indigo disc, indigo rim | A chat is waiting for an answer, or is blocked waiting on another chat | The rim pulses frequently for the first 30 seconds of the estimated wait, then about every ten seconds. It settles after roughly five minutes. Older waits can skip the early pulses |
| **Failed** | Red cross, red rim | A run failed in the last 15 minutes | The rim can flash once, then goes dark after about a minute. The cross remains. Overlapping failures share a timer that starts when the widget first sees a failure |
| **Done** | Green check, green rim | A run finished | The rim blooms, then settles to a steady glow. Done remains until you visit or settle the chat after completion, or a newer run replaces it. |
| **Running** | Blue arc, no rim | A run is confirmed live | The arc turns continuously |
| **Connection lost** | Gray dashed ring, no rim | No answer for about 30 seconds, or the server reports stale data | Replaces all other marks until the server answers with fresh data |
| **Idle** | Nothing | There is nothing to report | Nothing |

The `ambient` preset adds a faint, steady blue rim when running is the only state.

When several states apply:

- Each mark counts chats. One chat shows the mark alone. Digits start at 2 and
  stop at `9+`.
- At most three marks appear, in the order needs input, failed, done, running.
  If all four apply, running is dropped.
- The rim shows only the most urgent state: needs input, then failed, then done.

**On iPhone,** the marks sit just above the Dynamic Island and the rim follows
its outline. The display works without the `hook` helper. Only taps require it.
Tapping the island while a mark is visible tries to open T3 Code. Chat selection is
best effort. Only one chat is linked, so a particular wait confirmed by the
CLI may lead you to a different chat. If either ID is missing, the link opens
the app. The host skips taps when the island’s size suggests it is
expanded.

**On an iPad with a screen wider than 700 pt,** the rim follows the screen border. Its contrast depends on
the content behind it. The marks sit in a capsule at the top center.

## What it needs

- **A computer that runs T3 Code**, with Python 3.7+ on a POSIX system.
  No extra packages are required. Keep `status_server.py` running while you
  use the indicator.
- **An iPhone or iPad with a script host.** `ios-display.js` is not an app or a
  web page. It needs a host that can create system-level windows and provides
  the required helpers listed in the [README](../README.md#on-an-iphone).
  The host is not part of this project.
- **A network path between the two**, such as your home network or a VPN. You
  set the server’s `--host` to a reachable address and enter its URL in
  `servers`. If that list is empty, the script tries `http://your-mac.local:8787`.

You can try it without an iPhone: open `indicator.html` in a browser on the
computer that runs the server. Add `?demo=waiting:1,running:2` to preview states
without a server.

## What it does not do

- No sounds.
- No chat titles on screen.
- No progress bars.
- No usage statistics.
- No replying to, starting or stopping chats.

It opens the T3 Code database read-only and does not change your chats. The
server writes one small file of its own, `t3status-done-<project hash>.json`, to remember
which chats still have a Done mark.

## What it shares

The server returns counts, a revision, a timestamp, the estimated
age of the oldest wait, and thread and environment IDs for a possible chat
link. The status response contains no chat titles or message content.

The server listens only on `127.0.0.1` by default. A phone or tablet needs
a reachable bind address on a trusted network. HTTP is unencrypted, any web
origin is allowed, and anyone who can reach the server can read activity and
IDs by default. The supplied widget cannot connect if you enable `--key`.

## Limits

- **One project.** The server reports the chats of one T3 Code project. With the
  wrong folder it still runs, but every count stays at zero.
- **The first connection can look idle.** The widget starts its timer when
  it sends the first request. After about 30 seconds without a valid reply
  it shows a dashed ring. A stale reply triggers the ring immediately.
- **Requests can stay open.** When `since` matches the current revision, the
  server waits for a new revision for up to 20 seconds. Other requests
  return immediately.
- **Failures expire.** A failed run disappears after 15 minutes, whether or not
  you saw it. `--failed-minutes` changes that.
- **Done has a discovery window.** A completion the server did not see live is
  picked up only if it finished within the last 24 hours. Once remembered, it
  stays until you visit or settle the chat after completion, or a newer run
  replaces it.
- **Not every iPhone has its own layout.** The iPhone form is drawn around a
  Dynamic Island in portrait. Without one, it falls back to the position where
  the island would be.
- **Status can appear on the lock screen and in recordings.** The script
  checks once a second for capture or a visible video player and tries to
  hide the indicator. Detection is best effort.
- **It relies on iOS internals.** The script finds the island by looking at
  system windows. An iOS update can break that.

## Publishing the marketing page

The `marketing/` folder uses images from `docs/states/` and links to `README.md`,
`DESIGN.md` and `LICENSE` in its parent directory. If you publish the folder
separately, include those files in the same relative locations or update the
image paths and links.

## License

[MIT](../LICENSE). Keep the copyright and permission notices in all copies
or substantial portions of the software. It comes without any warranty.

T3 Island Light is independent of T3 Code and Apple. iPhone, iPad and Dynamic Island
are trademarks of Apple Inc.
