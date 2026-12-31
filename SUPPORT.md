# T3 Island Light support and compatibility

The display script targets **iOS and iPadOS 27.0–27.2.1**, the range supported by
its script host. The browser widget works in any modern browser on the computer
running the server.

## Tested devices

- iPhone 17 Pro Max running iOS 27.2
- iPad Pro 13-inch (M5) running iPadOS 27.0

All other devices and OS versions are untested.

## Requirements

For live status, run T3 Code and Python 3.7+ on macOS or Linux. The server
uses POSIX process handling. Leave the local status server running.

On iPhone or iPad, you also need both of the following.

- A connection to the server over home Wi-Fi or a VPN.
- A script host that can create system-level UIKit windows and provides
  `cls`, `views`, `pref`, `log`, `every`, `onSwitch`, `onPrefs` and `hook`.
  The host is not included.

## Features by device

| Device | What to expect |
| --- | --- |
| iPhone with Dynamic Island | Marks above the island and a rim around it, also visible on the Lock Screen. Tap the island to open the relevant chat when available. |
| iPad | A glow follows the screen edge using the display’s corner radius. A capsule holds the marks at the top centre. |
| Other iPhones | The indicator uses a fallback position near the top centre of the screen. |
| Browser | Widget only. Demo mode works without a server. |

## Known limitations

- T3 Island Light monitors one T3 Code project at a time.
- The indicator shows no chat titles, message content, progress bars or usage
  statistics. It makes no sounds and cannot send replies.
- The server listens on `127.0.0.1` by default. For mobile access, use `--host`
  to bind to an address reachable over your Wi-Fi or VPN.
- The widget sends no access key, so it cannot connect if you set `--key`.
- Hiding the indicator during screen capture or video playback is best effort.
- **Done** persists until you visit or settle the chat after it finishes.
- **Connection lost** appears after about 30 seconds without a response.
  If the first connection never succeeds, the indicator looks idle until then.

## Reporting a problem

Include your device model, OS version, script host version (if applicable) and
the relevant log lines with private details removed.
