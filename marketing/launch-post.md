# T3 Island Light, a small status light for T3 Code

T3 Island Light is an independent, unofficial third-party project that shows
whether a coding chat needs you without opening T3 Code.

Look for a small mark above the iPhone’s Dynamic Island.

- An **amber disc** means a chat needs your input.
- A **red cross** means a run failed in the last 15 minutes.
- A **mint check** means a run finished and you haven’t visited the chat since.
- A **white arc** turns while a run is live.
- A **gray dashed ring** means the server reported stale data or hasn’t
  replied for about 30 seconds.

Idle leaves the screen blank. The first connection can also look blank until
a reply arrives or the timer runs out.

Each state has its own shape. On iPad, the rim follows the screen border.
On supported hosts, tapping the island while a mark is visible tries to open
T3 Code. Chat selection is best effort. Only one chat is linked, even if the
CLI confirms several waits. The script uses size to guess when the island
is expanded and skip the tap.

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
