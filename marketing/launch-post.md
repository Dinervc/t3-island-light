# T3 Island Light, an unofficial indicator for T3 Code

T3 Island Light shows whether a coding chat needs you without opening T3 Code.

Look for a small mark above the Dynamic Island on iPhone.

- An **indigo disc** means a chat is waiting for your answer or is blocked
  waiting on another chat.
- A **red cross** means a run failed in the last 15 minutes. The rim can
  flash once, then goes dark after about a minute. The cross remains.
- A **green check** means a run finished. Done remains until you visit or settle
  the chat after completion, or a newer run replaces it.
- A **blue arc** turns while a run is live.
- A **gray dashed ring** means the server reported stale data or hasn’t
  replied for about 30 seconds.

Idle leaves the screen blank. The first connection can also look blank until
a reply arrives or the timer runs out.

Each state has its own shape. On iPad, the rim follows the screen border.

The display works without the `hook` helper. Only taps require it. Tapping
the island while a mark is visible tries to open T3 Code. Chat selection is
best effort. Only one chat is linked, even if the CLI confirms several waits.
The script skips taps when the island’s size suggests it is expanded.

A small Python server reads the T3 Code database read-only. Your iPhone or
iPad draws the result. The status response includes counts, timing data,
a revision and internal IDs. The status response contains no chat titles
or message content.

## Before you try it

- You need a separate iOS script host that can create system-level windows.
  Capture detection is best effort. Status can appear in recordings and on
  the lock screen.
- The server covers one project and defaults to local access only. To use
  a phone, set `--host` to an address on a trusted network. HTTP is unencrypted
  and anyone who can reach the server can read status by default.
- Set the script’s `servers` preference. An empty list makes it try
  `http://your-mac.local:8787`.

Preview the marks in a desktop browser by opening
`indicator.html?demo=waiting:1,running:2`. Demo mode works without a server.

See the [setup guide](../README.md) and [what to expect](what-to-expect.md).
The [MIT License](../LICENSE) requires keeping the copyright and permission
notices in all copies or substantial portions of the software.

T3 Island Light is unaffiliated with T3 Code or Apple. iPhone, iPad and Dynamic
Island are trademarks of Apple Inc.
