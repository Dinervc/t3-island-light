# T3 Island Light support and compatibility

The mobile display script requires a separate script host targeting **iOS and
iPadOS 27.0–27.2.1**. The browser widget runs in any modern desktop browser on
the machine hosting the server without a script host.

## Tested devices

- MacBook Pro with Dynamic Island (macOS 27.2)
- iPhone 17 Pro Max (iOS 27.2)
- iPad Pro 13-inch (M5) (iPadOS 27.0)

All other devices and OS versions are untested.

## Requirements

- **Computer:** macOS or Linux (POSIX process handling), T3 Code, and Python
  3.7+ running `status_server.py`.
- **Mac overlay:** macOS 13+ to run, Swift 5.9+ and macOS SDK 14.2+ to build.
- **iPhone or iPad:** a network path to the server (home Wi-Fi or VPN) plus a
  script host capable of creating system-level UIKit windows and providing
  `cls`, `views`, `pref`, `log`, `every`, `onSwitch`, and `onPrefs`. Tested with
  [JinSB](https://github.com/34306/jinsb) 2.3.0; the host is not included.
- **Tap-to-open (optional):** status display works without `hook`. Tapping the
  island to open T3 Code requires `hook` from the host and an installed app
  that handles `t3code://` URLs.

## Layout by device

With `layout` set to `auto`, screens wider than 700 pt use the edge layout and
screens 700 pt or narrower use the island layout.

| Device | Behavior |
| --- | --- |
| iPhone with Dynamic Island | Marks float above the measured island and the rim follows its pill. Can also appear on the Lock Screen. |
| iPad (> 700 pt wide) | Marks sit in a top-center capsule and the rim traces the screen border (using the display corner radius, or 0 pt if unavailable). Narrower windows fall back to the island layout. |
| Other iPhones | Island layout uses a centered fallback position near the top edge. |
| Native Mac app | Click-through marks beside Dynamic Island, or at the top center on other displays. Measuring the pill requires macOS 14.2+ and screen capture access. |
| Desktop browser | Widget only. Demo mode (`?demo=...`) works without a server. |

## Scope and limitations

- **Single project.** Monitors one T3 Code project at a time.
- **Indicator only.** Shows no chat titles, message content, sounds, progress
  bars, or usage statistics, and cannot send replies.
- **Local-only default.** `status_server.py` binds to `127.0.0.1` by default;
  pass `--host` on a trusted network for phone or tablet access. HTTP is
  unencrypted and unauthenticated by default, and the hosted browser widget supports
  `--key` through its URL fragment.
- **Best-effort hiding.** Screen capture and video detection run once per
  second on a best-effort basis; the overlay may still appear in recordings or
  on the Lock Screen.
- **Tap targeting.** Tapping links to the newest-updated chat in the
  highest-priority glowing state (or opens T3 Code if an ID is missing) and is
  skipped if the pill appears expanded or cannot be measured.
- **iOS internals.** Island measurement inspects SpringBoard windows
  (`SBSystemApertureWindow`), which an OS update can break.
- **State timing.** See [README.md](README.md#what-it-shows) for state colors,
  failure expiry, completion clearing, and connection-loss timing.

## Reporting a problem

Include your device model, OS version, script host version (if applicable), and
relevant log lines with private addresses, tokens, and IDs removed.

---

**Use at your own risk.** Provided "as is", without warranty of any kind. You
are responsible for your device, your data and anything else you install.

T3 Island Light is an independent, unofficial project unaffiliated with T3 Code
or Apple. iPhone, iPad and Dynamic Island are trademarks of Apple Inc.
