# T3 Island Light support and compatibility

The mobile script host targets **iOS and iPadOS 27.0–27.2.1**. Only the two
device and OS combinations below have been tested. The browser widget works
in a modern browser on the computer running the server without a script host.

## Tested devices

- iPhone 17 Pro Max running iOS 27.2
- iPad Pro 13-inch (M5) running iPadOS 27.0

All other devices and OS versions are untested.

## Requirements

For live status, run T3 Code and Python 3.7+ on macOS or Linux. The server
uses POSIX process handling. Leave the local status server running.

On iPhone or iPad, you also need both of the following.

- A connection to the server over home Wi-Fi or a VPN.
- A separately supplied script host that can create system-level UIKit windows
  and provides `cls`, `views`, `pref`, `log`, `every`, `onSwitch` and `onPrefs`.
  The host is not included.

Displaying status works without `hook`. Tapping the island to open T3 Code
requires that helper and an installed app that handles `t3code://` links.
Chat selection is best effort. If either ID is missing, the link opens the app.

## Features by device

On iPhone and iPad, `auto` chooses the edge layout when the screen is wider
than 700 pt and the island layout at 700 pt or less.

| Device | What to expect |
| --- | --- |
| iPhone with Dynamic Island | In the island layout, marks sit above the island and a rim follows it. The indicator can also appear on the Lock Screen. |
| iPad | In the edge layout, a capsule holds the marks at the top centre. The glow follows the display’s corner radius, falling back to 0 pt if unavailable. Narrower screens use the island layout. |
| Other iPhone models | The island layout uses a fallback position near the top centre of the screen. |
| Browser | Widget only. Demo mode works without a server. |

## Known limitations

- T3 Island Light monitors one T3 Code project at a time.
- The indicator shows no chat titles, message content, progress bars or usage
  statistics. It makes no sounds and cannot send replies.
- The server listens on `127.0.0.1` by default. For mobile access, use `--host`
  to bind to an address reachable over your Wi-Fi or VPN.
- The widget sends no access key, so it cannot connect if you set `--key`.
- Older display scripts clip forced `ipad`, `ipad-narrow` and `lamp` layouts
  to the top 80 pt on screens narrower than 700 pt. The current
  display script uses a full-height window for those layouts.
- Hiding the indicator during screen capture or video playback is best effort.
- **Needs input** includes chats blocked waiting on another chat.
- **Failed** normally counts for 15 minutes. The rim can flash once, then
  goes dark after about a minute. The cross remains.
- The server discovers unseen completions from the last 24 hours. **Done**
  remains until you visit or settle the chat after completion, or a newer
  run replaces it.
- **Connection lost** appears immediately on stale data (`updated: 0`) or
  after about 30 seconds without a valid response. If the first connection
  never succeeds, the indicator looks idle until then.

## Reporting a problem

Include your device model, OS version, script host version (if applicable) and
the relevant log lines with private details removed.
