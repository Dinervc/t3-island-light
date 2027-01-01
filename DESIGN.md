# T3 Island Light design

T3 Island Light answers one question at a glance: **does a chat need me?**

## Current behavior

The [widget](indicator.html), [display script](ios-display.js), and
[server](status_server.py) implement the behavior below. See the
[README](README.md#what-it-shows) for renders and setup.

| Area | Shipping behavior |
| --- | --- |
| Shapes and priority | Disc, cross, check, and arc represent needs input, failed, done, and running in fixed order. Up to three appear at once; the highest-priority mark controls the rim. Chats blocked waiting on another chat count as running, not needs input. |
| Placement | A floating black capsule sits above the measured Dynamic Island and the rim hugs the pill. Above 700 pt wide, `auto` centers the capsule at the top and lights the screen border. `lamp` scales marks to fill the screen. |
| Motion | The blue arc rotates once every 1.2 s in 12 steps and pauses in Low Power Mode and Reduce Motion. `ambient` adds a steady blue rim when only running applies. The indigo rim beats every 2.4 s for 30 s, slows for ~5 min, then holds steady (immediately steady in Low Power Mode). |
| Failed | The red rim flashes once and goes dark after ~1 min; the cross remains for 15 min by default. |
| Done | Green check and rim stay lit until the chat is visited or settled after completion, or replaced by a newer run. |
| Quiet periods | `quiet` and `quietHours` hide done and running while keeping needs input, failed, and connection lost. Reduce Motion stops the arc and replaces the waiting pulse with a double rim. |
| Screen readers | Each render updates a polite `role="status"` region with current counts, connection loss, or idle (no announcement cooldown). |
| Connection | A gray dashed ring appears immediately on stale data (`updated: 0`) or after ~30 s without a valid reply, including startup. Matching revisions hold requests for up to 20 s; see [Addresses](README.md#addresses). |
| Server and tooling | Uses SQLite `PRAGMA data_version` to skip redundant queries, tracks `oldestWaiting`, discovers unseen completions from the last 24 hours, and persists pending completions per project. Includes demo mode, adaptive polling fallback, and a generated iOS widget copy. |

### Marks

Marks sit in an 8 × 8 pt box with rounded caps, built on the "Marks" variant of
the [early mockup](mockup.png).

| State | Mark | Color on black | Contrast | Rationale |
| --- | --- | --- | --- | --- |
| Needs input | Filled disc, 8 pt | Indigo `#A4B3FF` | 10.5:1 | Heaviest shape for the highest-priority state |
| Failed | Cross, 1.9 pt stroke | Red `#FF6467` | 7.3:1 | Reads immediately as stopped |
| Done | Check, 1.8 pt stroke | Green `#00D492` | 10.8:1 | Reads immediately as finished |
| Running | Three-quarter arc, 1.6 pt stroke | Blue `#2B7FFF` | 5.6:1 | Open shape for work in progress |
| Connection lost | Dashed ring, 1.4 pt stroke | Gray `#A1A1A1` | 8.1:1 | Visibly broken, yet quiet |
| Idle | None | None | n/a | Nothing to say |

The lowest contrast against black is ~5.6:1 (the blue running arc), well above
WCAG's 3:1 requirement for graphics.

## Remaining goals

- Test dedicated placements for landscape phones, notched phones, home-button
  phones, and narrow iPad windows (currently three forms in total).
- Verify VoiceOver access inside the script host and evaluate a 30-second
  cooldown on announcements for new requests and failures.
- Measure request volume, battery impact, and end-to-end latency on device.
  Reaching the original 15-second disconnect target would require shortening
  the 20-second long-poll hold.

## Original proposal

This historical brief records the starting direction, trade-offs, and targets.
References to the "prototype" describe the initial build before the redesign.
The [current marks](#marks) use an updated palette, and the floating capsule
and 12-step arc superseded the docked plate and 2-second tick.

![Six proposed states: idle, running, needs input, failed, done and connection lost](docs/concept.svg)

### Five decisions that matter

1. **Color is a request.** Reserve strong color for states that need attention.
2. **Every state has its own shape.** Never rely on color alone.
3. **Control the background.** Place marks on pure black so contrast never depends on wallpaper.
4. **Attention fades, information stays.** Motion announces a change, then stops while the mark remains.
5. **Silence must be trustworthy.** A lost connection must never look like idle.

### Problems in the prototype

| Prototype | Issue | Proposed change |
| --- | --- | --- |
| Four pastel dots | Failed/done and needs-input/running nearly merge under simulated deuteranopia ([numbers](#color-blindness)) | Distinct shapes plus revised palette |
| 8.5 px digits inside 12 pt dots | Unreadable at arm's length | 11 pt digits beside each mark |
| Dots floating over wallpaper | Only 1.5:1 to 2.0:1 contrast on white | Pure black backing behind marks |
| Four pulse speeds (0.55–1.3 s) | Pulses drift out of phase and read as noise | Single shared clock |
| Failed blinks fastest | Outshouts needs input despite lower priority | Static failed mark |
| Unbounded pulses | Become visual noise and drain battery | Time-bounded attention sequences |
| Offline looks identical to idle | Silent failure mimics "all clear" | Explicit connection-lost mark |
| Single done chat shows only a glow | Relies on color alone | Always render the check mark |

### Visual language

#### Mark order

Fixed left-to-right order: needs input, failed, done, running. Fixed positions
build muscle memory. Show at most three marks; when all four apply, drop
running.

#### The plate (original docked concept)

The original brief proposed sliding a 126 pt pure-black plate down from the top
bezel (8 pt concave corners, marks centered at `y = 8.5 pt`) to dock Dynamic
Island to the top edge, retracting when idle. In practice, docking revived the
look of a notch, so the shipping widget uses a floating capsule above the pill
instead.

#### Rim light

A crisp 1.5 pt stroke with a tight outer falloff keeps the indicator legible on
light wallpaper where a soft glow washes out. Only one rim color shows at a
time (needs input → failed → done), with no gradients or color mixing.

#### Typography

- SF Pro Text Semibold, 11 pt, tabular numerals, white (color belongs to the mark).
- 3 pt between mark and digit, 10 pt between mark groups.
- Omit `1`—a lone mark already means one chat. Show digits from `2` through `9+`.
- Where space permits on larger layouts, keep labels terse ("1 needs input").

#### Motion

One shared clock—a **2.4-second beat**—keeps animations synchronized.

| Event | Motion | Duration | Easing |
| --- | --- | --- | --- |
| Plate enters | Slides down 14 pt; marks fade in over last 120 ms | 320 ms | `cubic-bezier(.2, .9, .25, 1)` |
| Plate retracts | Slides up; marks fade first | 240 ms | `cubic-bezier(.4, 0, 1, 1)` |
| Count changes | Old digit fades up 3 pt; new digit enters | 180 ms | ease-out |
| State changes | Marks cross-fade in place | 200 ms | linear |
| Rim changes color | Switches cleanly without blending colors | 300 ms | ease-in-out |

No bounce, no confetti; rapid updates coalesce into one transition.

### How each state should feel

- **Idle: absence.** Leave the island untouched. No permanent gray dot.
- **Running: quiet proof of life.** Original spec: 30° tick every 2 s while
  data is fresh, no rim. (Shipped: 12-step rotation every 1.2 s.)
- **Needs input: a tap on the shoulder.** Double soft pulse on the 2.4 s beat
  (40% → 100% → 60% → 100% over 900 ms) for 0–30 s, slowing to one soft pulse
  every fourth beat (9.6 s) from 30 s to 5 min, then holding steady at 60%. A
  new request restarts the sequence; shouting louder over an old wait does not
  help.
- **Failed: a full stop.** Cross appears immediately; rim flashes once to 100%,
  settles at 50%, and goes dark after ~60 s while the cross remains until
  expiry (15 min by default). No blinking.
- **Done: an exhale.** Check appears; rim blooms to 100% and settles steady
  until the chat is visited, settled, or superseded by a newer run.
- **All clear.** When the last active chat clears, marks simply retract. (An
  early white sweep across the island was dropped because it read like a visual
  glitch.)
- **Connection lost: honest doubt.** After ~30 s without a valid reply (above
  the 20 s hold), or immediately on `updated: 0`, the dashed ring replaces all
  counts—stale counts are worse than none.

### Placement and size

Rather than hard-coding one phone geometry, the host passes screen dimensions
and live island bounds. Proposed device targets to verify on hardware:

| Screen | Form | Position |
| --- | --- | --- |
| iPhone with Dynamic Island, portrait | Marks + rim around island | Centered on measured island bounds |
| iPhone with Dynamic Island, landscape | 20 pt capsule | Top center, 6 pt from top |
| iPhone with notch | 20 pt capsule | Centered, 4 pt below notch |
| iPhone with home button | 16 pt capsule | Top left-quarter, clear of clock |
| iPad | 28 pt capsule with words (13 pt text) | Top right, 120 pt in, clear of controls |
| iPad, narrow window / Slide Over | 20 pt capsule | Same corner, 12 pt in |

- **Follow rotation:** recompute layout when screen bounds change.
- **Yield to the system:** hide during screen recording, calls, or full-screen
  video where detectable; an expanded Live Activity always wins.
- **Never intercept touch:** the overlay must remain touch-through.

### Accessibility

#### Color blindness

Historical CIE76 ΔE pairs (Machado 2009 simulation at full severity) comparing
the prototype with the original proposal—not the [current palette](#marks).
Values below ~10 are difficult to separate at 8 pt.

| Pair | Vision | Prototype | Proposed |
| --- | --- | ---: | ---: |
| Failed / done | Deuteranopia | **8** | 46 |
| Needs input / running | Deuteranopia | **9** | 81 |
| Done / running | Tritanopia | **9** | 44 |
| Needs input / running | Protanopia | 15 | 84 |
| Lowest across all pairs and types | Any | **8** | 18 |

**Acceptance test:** in a grayscale screenshot, a first-time viewer can
identify every state.

#### Reduce Motion

Under `prefers-reduced-motion: reduce`, nothing slides, rotates, or pulses.
Changes become 200 ms cross-fades, the arc stands still, and needs input uses a
**double rim line** instead of pulsing.

#### Contrast and flashing

- All current marks clear 5.6:1 against black (see [Marks](#marks)).
- Under `prefers-contrast: more`, the rim widens to 2.5 pt without blur and
  marks scale up by 15%.
- Nothing flashes more than three times per second in any state combination.

#### Screen readers

Expose a single `role="status"` summary (for example, `"1 chat needs input, 2
running"`). Future work: throttle announcements to new requests and failures at
most once every 30 s, and expose the text through the host if VoiceOver cannot
reach the overlay.

### Performance and battery

Polling every second means 86,400 requests/day—mostly "nothing changed"—while
continuous filter animations keep the compositor awake.

1. **Hold requests.** `/t3status.js?since=<rev>` waits up to 20 s for a change
   (~4,300 requests on a quiet day) with faster updates than 1 s polling.
2. **Adaptive polling fallback.** When an endpoint does not hold: 1 s within
   60 s of a change, 3 s while running/waiting, 10 s otherwise, 15 s in Low
   Power Mode or idle, paused while hidden.
3. **Cheap layers.** Animate only opacity and transform; keep blur static and
   disabled on full-screen edge rims.
4. **Stop when steady.** End attention animations automatically once the phase
   finishes.
5. **Let the server rest.** Check SQLite's `PRAGMA data_version` before
   re-running the query.

**Target budget:** negligible frame work when idle, under 5,000 requests on a
quiet day, and under 1 s from state change to screen.

### Configuration

Good defaults first; minimal knobs after.

| Preset | Shows | Rim | Motion |
| --- | --- | --- | --- |
| **Quiet** | Needs input, failed | Steady (proposal) | Minimal |
| **Standard** (default) | All states | Needs input, failed, done | Full |
| **Ambient** | All states | Also steady blue while running | Full |

Six settings cover the rest: `servers`, `preset`, `quietHours`, `doneSeconds`,
`failedMinutes`, and `layout`. Colors are intentionally fixed so one override
cannot break color-blind legibility. Server port, host, project path, and key
come from CLI flags.

### Product ideas

Ranked by value for effort:

1. **Waiting age ring.** Close a thin ring around the indigo disc over 10 min
   using `oldestWaiting`, distinguishing "just asked" from "forgotten".
2. **Demo mode** *(shipped)*. `?demo=waiting:1,running:2` renders any state
   without a server.
3. **Desk lamp** *(shipped)*. `?layout=lamp` scales the marks up for a spare
   phone or tablet across the room.
4. **While you were away.** After 30 min idle, show a brief summary on iPad
   ("4 done, 1 failed").
5. **Multiple machines.** Merge counts from several servers, showing a dashed
   ring beside live marks if one host drops offline.
6. **Access key** *(server-side shipped)*. Shared key plus loopback-only
   default bind.

**Out of scope:** sounds, chat titles on screen (they leak in public and
screenshots), progress bars (agents cannot estimate honestly), and usage
statistics (this is an indicator, not a dashboard).

### Build order

| Step | Scope | Done when |
| --- | --- | --- |
| 1. Trust | Connection-lost mark, `updated` check, demo mode, generated iOS copy | Stopping the server shows within 15 s (revised to ~30 s with 20 s hold) |
| 2. Language | Marks, palette, digits, capsule, rim | Grayscale test passes |
| 3. Motion | Shared clock, fading attention, Reduce Motion | No rim animation runs 5 min after a wait starts |
| 4. Battery | Adaptive polling, then 20 s held requests | Budget measured and met on hardware |
| 5. Reach | Layouts for rotation, notch, and iPad | Verified on each device class |
| 6. Extras | Waiting age, desk lamp, multi-machine | Added selectively if warranted |
