# T3 Island Light design

T3 Island Light answers one question at a glance. **Does a chat need me?**

## Current behavior

The [widget](indicator.html), [display script](ios-display.js) and
[server](status_server.py) implement the following behavior. See the
[README](README.md#what-it-shows) for renders and setup.

| Area | What ships |
| --- | --- |
| Shapes and priority | A disc, cross, check and arc represent needs input, failed, done and running in that order. Up to three appear at once. The highest priority controls the rim. Needs input includes chats blocked waiting on another chat. |
| Placement | A floating black capsule sits above the measured island. The rim follows the pill. Above 700 pt wide, the automatic layout centers the capsule at the top and lights the screen border. Lamp enlarges the marks. |
| Motion | The blue arc turns once every 1.2 seconds. The ambient preset adds a steady blue rim when running is the only state. The indigo rim uses a 2.4-second beat, slows after about 30 seconds and settles after about five minutes, based on estimated wait age. |
| Failed | The rim can flash once, then goes dark after about a minute. The cross remains. |
| Done | Done remains until you visit or settle the chat after completion, or a newer run replaces it. The green rim stays lit unless a more urgent state takes priority. |
| Quiet periods | Both the quiet preset and quiet hours hide done and running. Waiting, failure and connection loss remain visible. Quiet settings allow motion. Reduce Motion stops the arc and replaces the waiting pulse with a double rim. |
| Screen readers | Each render updates a polite status region with a summary of the current counts, connection loss or idle. There is no announcement cooldown. |
| Connection | A dashed ring appears immediately on stale data or after about 30 seconds without a valid reply, including the first connection. Matching revisions allow requests to wait up to 20 seconds. See [fallback timing](README.md#addresses). |
| Data and tooling | The server checks SQLite’s data version, reports waiting age and discovers unseen completions from the last 24 hours. It remembers them across restarts. Demo mode, adaptive polling and a generated iOS copy are available. |

### Marks

Marks sit in an 8 × 8 pt box with round line ends. They build on the "Marks"
variant of the [early mockup](mockup.png).

| State | Mark | Color on black | Contrast | Why this shape |
| --- | --- | --- | --- | --- |
| Needs input | Filled disc, 8 pt | Indigo `#A4B3FF` | 10.5:1 | The heaviest shape for the most important state |
| Failed | Cross, 1.9 pt stroke | Red `#FF6467` | 7.3:1 | Reads as "stopped" |
| Done | Check, 1.8 pt stroke | Green `#00D492` | 10.8:1 | Reads as "finished" |
| Running | Three-quarter arc, 1.6 pt stroke | Blue `#2B7FFF` | 5.6:1 | Open shape for unfinished work |
| Connection lost | Dashed ring, 1.4 pt stroke | Gray `#A1A1A1` | 8.1:1 | Visibly broken, but quiet |
| Idle | None | None | n/a | Nothing to say |

The lowest contrast against black is about 5.6:1 for the blue running arc.
Graphics need 3:1 under WCAG.

## Remaining goals

- Test dedicated placements for landscape, notched phones, home-button phones
  and narrow iPad windows. The widget currently has three forms in total.
- Verify VoiceOver access on the host and evaluate a 30-second cooldown for
  announcements of new requests and failures.
- Measure request volume, battery use and latency on hardware. The original
  15-second disconnect target would require revisiting the 20-second hold.

## Original proposal

The historical brief below records the starting design, alternatives and
acceptance targets. “Today” refers to the prototype. The [current marks](#marks)
use a different palette. The docked plate and stepped arc were superseded.
The proposed settings, device layouts and performance budgets are included
for context.

![Six proposed states: idle, running, needs input, failed, done and connection lost](docs/concept.svg)

### The five decisions that matter

1. **Color is a request.** The proposal reserved color for states that concern you.
2. **Every state has its own shape.** Color never carries meaning alone.
3. **The island docks to the bezel.** A black plate joins the two and gives the marks a background the widget controls.
4. **Attention fades, information stays.** Motion announces a change, then stops. The mark remains.
5. **Silence must be trustworthy.** A lost connection may never look like "all quiet".

### Problems in the prototype

| Prototype | Problem | Proposed change |
| --- | --- | --- |
| Four pastel dots | With simulated deuteranopia, failed and done are almost the same color, as are needs input and running ([numbers](#color-blindness)) | New palette plus shapes |
| Digits inside 12 pt dots at 8.5 px | Too small to read at arm's length | 11 pt digits beside the mark |
| Dots float over any wallpaper or app | They manage only 1.5:1 to 2.0:1 against white | Black plate behind them |
| Four pulse speeds (0.55, 0.85, 1.25 and 1.3 s) | They drift against each other and look like noise | One shared clock |
| Failed blinks fastest | It outshouts "needs input", although input ranks higher | Failed holds still |
| Pulses never stop | They become wallpaper, and cost battery | Motion ends by itself |
| Offline looks exactly like idle | You trust a blank screen that is broken | A "connection lost" mark |
| One finished chat shows only a glow | Its meaning depends on color alone | Always show the check |

### Visual language

#### Mark order

Order is fixed, left to right: needs input, failed, done, running. A fixed order
lets you learn positions. Show three marks at most. If all four apply, drop
running, because it asks nothing of you.

#### The plate

When there is something to say, a black plate slides down from the top edge and
joins the Dynamic Island. The island appears to dock to the bezel, like a notch.
When everything is quiet, the plate retracts.

- Same width as the island, 126 pt, with 8 pt concave corners at the screen edge.
- Marks are centered in the strip above the island, at y = 8.5 pt.
- Pure black, so it merges with the island and contrast never depends on the wallpaper.

This is the signature of the product. It looks like hardware, not an overlay.

#### Glow

The glow is a **rim light**: a crisp 1.5 pt line around the plate, then a 12 pt
falloff at 75% opacity. The line keeps it visible on light wallpaper, where a
soft glow washes out.

In the standard preset, only needs input, failed and done light the rim, in
that priority. There is never more than one rim color, and no gradients or
color mixing.

#### Typography

- SF Pro Text Semibold, 11 pt, tabular figures, white. Color belongs to the mark.
- 3 pt between mark and digit, 10 pt between groups.
- **Leave out the "1".** One disc already says one chat. Digits start at 2 and end at `9+`.
- Words appear only where there is room (iPad and larger): "1 needs input", never "1 chat is waiting for your input".

#### Motion

One clock drives everything: **a 2.4-second beat**. Loops start on the beat, so
two marks never drift apart.

| Event | Motion | Duration | Easing |
| --- | --- | --- | --- |
| Plate docks | Slides down 14 pt, marks fade in over the last 120 ms | 320 ms | `cubic-bezier(.2, .9, .25, 1)` |
| Plate retracts | Slides up, marks fade first | 240 ms | `cubic-bezier(.4, 0, 1, 1)` |
| Count changes | Old digit fades up 3 pt, new one follows | 180 ms | ease-out |
| State changes | Marks cross-fade in place | 200 ms | linear |
| Rim changes color | Fades through black, never through a mixed color | 300 ms | ease-in-out |

No bounce and no confetti. Several changes within 400 ms become one transition.

### How each state should feel

**Idle: absence.** The island looks as Apple shipped it. No gray dot, because a
permanent dot is a notification about nothing.

**Running: a watch ticking in another room.** The arc turns 30° every 2
seconds in a 200 ms step. It ticks only while data is fresh, so the motion is
proof of life, not decoration. No rim.

**Needs input: a tap on the shoulder.** The rim gives two soft pulses and rests:
40% → 100% → 60% → 100%, over 900 ms of each beat. Then attention fades:

| Waiting for | Behavior |
| --- | --- |
| 0 to 30 s | Double pulse on every beat |
| 30 s to 5 min | One soft pulse every fourth beat (9.6 s) |
| Over 5 min | Steady rim at 60%, steady disc |

A *new* request restarts the sequence. Repeating the old one louder does not
make anyone answer sooner.

**Failed: a full stop.** The arc snaps into a cross in 160 ms, the rim flashes to
100% once and settles at 50%. No blinking, since the damage is done and nothing
gets worse in the next minute. After 60 seconds the rim goes out and the cross
stays until the server drops it (today after 15 minutes).

**Done: an exhale.** The arc closes and becomes a check in 280 ms. The rim blooms
to 100% and settles to a steady glow. The check and rim stay until the chat is
visited or settled after completion (or a newer run replaces it).

**All clear.** When the *last* running chat finishes and nothing is waiting or
failed, the marks simply clear. (The sweep was removed: it read as a stray white
bar moving across the island.)

**Connection lost: honest doubt.** After about 30 seconds without an answer
(the request is held for up to 20 seconds), the marks give way to the dashed
ring. No rim and no motion. Old counts are not kept, because a stale "1 needs
input" is worse than none. The server's own stale signal (`updated: 0`) also
triggers it.

### Placement and size

Today the glow is fixed at 126 × 37 pt, 13.5 pt from the top. The host should
instead pass in a layout chosen from the device and orientation. The sizes below
are starting points to check on real hardware.

| Screen | Form | Position |
| --- | --- | --- |
| iPhone with Dynamic Island, portrait | Plate with marks | Docked, centered, matched to that model's island offset |
| iPhone with Dynamic Island, landscape | Capsule with marks, 20 pt high | Top center, 6 pt from the edge |
| iPhone with notch | Capsule with marks, 20 pt high | Centered, 4 pt below the notch |
| iPhone with home button | Marks only, on a 16 pt capsule | Top, one quarter in from the left, clear of the clock |
| iPad | Capsule with words, 28 pt high, 13 pt text | Top right, 120 pt in, clear of battery and window controls |
| iPad, narrow window or Slide Over | Capsule with marks, 20 pt high | Same corner, 12 pt in |

- **iPad shows a headline, not a row of counts:** "1 needs input +2". The most
  urgent state gets words, and the rest become a number.
- **Follow rotation.** The iOS script measures the width once, so it needs to
  rebuild its layout when the orientation changes.
- **Yield to the system.** Hide for full-screen video, calls and screen recording
  where the host can detect them. An expanded Live Activity always wins.
- **Do not add touch.** The overlay must never swallow a tap meant for the app below.

### Accessibility

#### Color blindness

These historical color differences (CIE76 ΔE) compare the prototype and the
original proposal. Neither column measures the [current palette](#marks).
The simulation used the Machado 2009 model at full severity. As a rule of
thumb, under about 10 is hard to tell apart in marks this small.

| Pair | Vision | Prototype | Proposed |
| --- | --- | ---: | ---: |
| Failed / done | Deuteranopia | **8** | 46 |
| Needs input / running | Deuteranopia | **9** | 81 |
| Done / running | Tritanopia | **9** | 44 |
| Needs input / running | Protanopia | 15 | 84 |
| Lowest of all pairs and types | Any | **8** | 18 |

The lowest proposed value is done against running with deuteranopia. The check
and the arc separate them, and running leaves the rim dark in the standard preset.

**Acceptance test:** in a grayscale screenshot, a new user can name every state.

#### Reduce Motion

With `prefers-reduced-motion`, nothing slides, turns or pulses. Changes become
200 ms cross-fades. Needs input gets a **double rim line** instead of a pulse, so
it stays the strongest state. The arc stands still.

#### Contrast and flashing

- See [current mark contrast](#marks) for the measured ratios against black.
- With `prefers-contrast: more`, the rim grows to 2.5 pt and loses its falloff, and marks turn 15% larger.
- Nothing flashes more than three times in any second, in any combination of states.

#### Screen readers

Expose a single `role="status"` sentence, such as "1 chat needs input, 2 running".
Announce only new requests and failures, at most once every 30 seconds. The
overlay may be unreachable for VoiceOver, so the host must also offer the text.

### Performance and battery

Today the widget asks once a second, or 86,400 times a day, mostly to hear that
nothing changed. Continuous animations also keep the screen compositor busy.

**1. Hold the request instead of repeating it.** The widget sends
`/t3status.js?since=<rev>`. The server answers when something changes, or after
20 seconds. That is about 4,300 requests on a quiet day, and changes arrive
*faster* than now. It keeps the script-tag transport and the two-address fallback.
The widget's 1.5 s fallback and 5 s deadline must become longer for held requests.

**2. Until then, adapt the polling rate.**

| Situation | Interval |
| --- | --- |
| Changed in the last 60 s | 1 s |
| Running or waiting, otherwise steady | 3 s |
| Idle | 10 s |
| Low Power Mode, if the host reports it | 15 s |
| Page hidden | Stop, then refresh on return |

**3. Animate only opacity and transform.** Draw each rim once and fade it. Today's
pulse animates a brightness filter over a large blurred shadow.

**4. Stop when done.** After the attention sequence there are no running
animations, except the arc's tick every 2 seconds.

**5. Let the server rest.** It queries the database twice a second and starts a
T3 process for every running chat about every 3 seconds. Check SQLite's
`data_version` first and skip the query if nothing was written. Timed changes,
such as "done" expiring, still need their own timer.

**Budget:** no measurable frame work when idle, under 5,000 requests on a quiet
day, and under 1 second from change to screen. Measure on a phone before and
after, since these are targets and not results.

### Configuration

Good defaults first, few options after. Three presets cover most people:

| Preset | Shows | Rim | Motion |
| --- | --- | --- | --- |
| **Quiet** | Needs input, failed | Steady | None |
| **Standard** (default) | Everything | As described | As described |
| **Ambient** | Everything | Also a steady rim while running (blue in the current widget) | As described |

Beyond that, only six settings:

| Setting | Default | Purpose |
| --- | --- | --- |
| `servers` | none | Addresses, tried in order |
| `preset` | `standard` | See above |
| `quietHours` | off | Between two times, only needs input shows, without motion |
| `doneSeconds` | `15` | How long the check stays |
| `failedMinutes` | `15` | How long a failure stays |
| `layout` | `auto` | Override the detected form |

Colors are deliberately not a setting. The palette is tested as a set, and
swapping one color can break it for color-blind users.

The server should read its port, listening address and project folder from
command-line options. The project folder is currently derived from where the
script is stored, which is easy to get wrong and fails silently.

### Product ideas

Ranked by value for effort.

1. **Waiting age.** The server adds `oldestWaiting` in seconds. A thin ring closes
   around the disc over 10 minutes, so you can tell "just now" from "forgotten".
2. **Demo mode.** `indicator.html?demo=waiting:1,running:2` draws any state without
   a server. It makes design review and screenshot tests possible.
3. **Desk lamp.** `?layout=lamp` fills a spare phone or tablet with the same marks
   at 40 times the size, readable from across the room.
4. **While you were away.** After 30 minutes without a look, the iPad capsule
   shows one line for 6 seconds: "4 done, 1 failed".
5. **Several machines.** Merge the counts of two or more servers. If one is
   offline, show its dashed ring beside the live marks instead of hiding it.
6. **Access key.** A shared key in the request, and listening on this machine only
   by default. Counts reveal little, but they do reveal when you are working.

**Not planned:** sounds, chat titles on screen (they leak in public and in
screenshots), progress bars (agents cannot estimate honestly) and usage
statistics (this is a signal, not a dashboard).

### Build order

| Step | Contents | Done when |
| --- | --- | --- |
| 1. Trust | Connection-lost mark, use of `updated`, demo mode | Stopping the server is visible within 15 s |
| 2. Language | Marks, palette, digits, plate, rim | The grayscale test passes |
| 3. Motion | Shared clock, fading attention, Reduce Motion | No animation runs 5 min after a request, apart from the arc |
| 4. Battery | Adaptive polling, then held requests | The budget above is measured and met |
| 5. Reach | Layouts for rotation, notch and iPad | Checked on each device class |
| 6. Extras | Waiting age, lamp, several machines | One at a time, only if still wanted |

Along with step 1, generate the widget copy inside `ios-display.js` with a small
build script and test that both match. Two hand-synced copies will drift.
