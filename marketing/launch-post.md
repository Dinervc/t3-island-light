# T3 Island Light — a compact status indicator for T3 Code

T3 Island Light shows whether an AI coding chat needs you without opening T3
Code. It draws shape-coded marks and a rim light around Dynamic Island on
iPhone, or along the screen border on iPad, and disappears completely when idle.

- **Indigo disc (`#A4B3FF`)** — a chat needs your input.
- **Red cross (`#FF6467`)** — a run failed in the last 15 minutes. The rim
  flashes once and goes dark after ~1 minute while the cross stays.
- **Green check (`#00D492`)** — a run finished. Clears when you visit or settle
  the chat, or when a newer run replaces it.
- **Static blue dashed circle (`#51A2FF`)** — a run is live. It matches T3
  Code’s working icon and has no rim by default.
- **Gray dashed circle with a center dot (`#A3A3A3`)** means a chat is waiting
  on another thread or task.
- **Gray dashed ring (`#A1A1A1`)** — connection lost (~55 s without a reply) or
  stale server data.

The five chat states have distinct shapes. All marks have at least 7.27:1
contrast on black. By design, there are no sounds, chat titles, progress bars,
or usage statistics.

A local Python server on macOS or Linux reads T3 Code's database read-only and
serves counts, timing metadata, and thread/environment IDs—never chat titles or
message content. Status display works without `hook`; with `hook` and a
`t3code://` handler, tapping the compact island opens T3 Code or the
newest-updated active chat.

## Before you try it

- **Separate script host required.** Targets iOS and iPadOS 27.0–27.2.1; tested
  on iPhone 17 Pro Max (iOS 27.2) and iPad Pro 13-inch (M5) (iPadOS 27.0).
  Recording and video hiding are best effort, and status can appear on the Lock
  Screen.
- **Trusted network only.** Monitors one project at a time and defaults to
  `127.0.0.1`. Pass `--host` for phone/tablet access and set `servers` (empty
  defaults to `http://your-mac.local:8787`). HTTP is unencrypted and `--key` is
  not sent by the widget.
- **Try it in a browser first.** Open `indicator.html?demo=waiting:1,running:2`
  to preview states without a server or phone.

See the [README](../README.md) for setup and [what to expect](what-to-expect.md)
for every detail. Licensed under [MIT](../LICENSE) (retain the copyright and
permission notices).

Use at your own risk; provided "as is", without warranty of any kind.

T3 Island Light is an independent, unofficial project unaffiliated with T3 Code
or Apple. iPhone, iPad and Dynamic Island are trademarks of Apple Inc.
