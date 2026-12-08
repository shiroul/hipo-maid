# rohan-bot — Design

Date: 2026-12-07
Status: draft, awaiting owner approval

## Intent & why

Rohan Online (Valthera private server) runs on Android devices. The game has built-in
auto-farm but no remote control. Owner wants to command farm devices from Discord
without touching each phone. Server is owned by a friend who gave permission;
the user holds no server credentials, so everything happens device-side.

## Goals

Discord bot running on the Windows PC that can, per device or all devices:

1. **Install game** — download APK (cached on PC), `adb install`.
2. **Open / close game** — launch or force-stop `com.valthera.rohan`.
3. **Login** — log into the game with the account bound to that device (accounts in DB).
4. **Walk to a named place** — `/goto <place>`. Revised 2026-12-08 after live probes:
   the game has ground tap-to-walk (one screen distance) and a virtual joystick
   (hold = continuous run); world-map/minimap taps do NOT walk; no numeric coordinates.
   A place = **recorded joystick route** (direction+seconds segments) from the nearest
   portal spawn, plus a **portal stone leg** from a fixed bag slot (owner setup pending —
   stones teleport near, not to, the spot; remaining walk ~5 min on foot). Replay
   verifies each segment against a minimap checkpoint, re-tries once, aborts with a
   screenshot on second mismatch. Repositioning ONLY on explicit order. Mount: never —
   mobs unmount. Camera pitch auto-changes on hills (benign for checkpoints); azimuth
   swings are the desync risk the retry logic covers.
5. **Fishing** — play the manual fishing minigame (screen reading + timed taps).
   Runs until `/stop`; no auto-stop conditions (owner choice).

## Non-goals / anti-goals

- No auto-farm logic — the game does it. Bot only starts it.
- No server-side integration, no packets, no credentials for the server.
- No anti-detection work — server owner approved botting.
- No farming strategy AI. Device does X,Y walk then farm, that's all.

## Constraints

- Host: Windows 11 PC, also runs Discord bot + adb.
- Devices: Android via USB adb. One now (Realme RMX3690, serial `3207311030003616`),
  more later. Multi-device targeting required from day one.
- Account model: fixed 1:1 — each device permanently bound to one game account.
- Game: `com.valthera.rohan`. APK 2.9 MB launcher cached in `apk/`.
- Fishing is a manual minigame → needs screen reading + timed reactions.
- Game has built-in coordinate entry / tap-to-walk (owner-confirmed) — `/goto` is a
  short input sequence, not an OCR steering loop.
- Game login has no captcha and no PIN (owner-confirmed) — login fully automatable.
- Owner decision 2026-12-07: each account holds exactly ONE character (accounts are
  prepared that way). DB still stores `character_name` per account as display metadata;
  structural guarantee (1 char × device↔account binding) replaces name OCR verification.
  OCR enters only when multi-char accounts or real mismatch risk appear.
- Google password popup gets an explicit detector + dismissal (tap NEVER) after typing
  credentials — owner-confirmed requirement.
- Floating-bubble overlays (Grab Merchant) stay on the test phone — screen anchors must
  tolerate small occlusion (match regions away from the bubble, or rank matches).

## Approach (chosen by owner)

**Python.** `discord.py` for commands, adb via subprocess (SDK platform-tools adb
already on PATH), SQLite for devices + accounts. Screen reading via OpenCV/OCR when
features 4–5 need it.

Rejected: Node.js (weaker OCR ecosystem), on-device Kotlin AccessibilityService app
(fastest input but big build + per-device deploy; revisit only if ADB tap latency
proves too slow for fishing reactions).

## Command surface (draft)

| Command | Effect |
|---------|--------|
| `/install [device]` | Download fresh APK + install on device (or all) |
| `/open [device]` / `/close [device]` | Start / force-stop game |
| `/login [device]` | Launch game, log in with bound account, select stored character |
| `/goto <x> <y> [device]` | Move via in-game coord entry / tap-to-walk, then start auto-farm |
| `/fish [device]` | Start fishing loop (runs until `/stop`) |
| `/stop [device]` | Stop any running loop on device |
| `/status [device]` | Screenshot / state report back to Discord |

`device` omitted = all devices. Device names map to adb serials in DB.

Owner-confirmed rulings baked in:
- `/install` downloads the APK fresh each run (2.9 MB, no version tracking) and ends
  at launcher installed; first-run in-game patching is a one-time manual setup step.
- `/goto` that stalls reports failure and does NOT start auto-farm in the wrong place.

`device` omitted = all devices. Device names map to adb serials in DB.

## Data

SQLite file in project dir. Two tables:

- `devices(name, adb_serial, account_id)`
- `accounts(id, username, password, character_name)`

Plaintext passwords: acceptable here — file stays on the owner's PC, accounts are
the owner's own on a friend's server.

## Build order

1. Bot skeleton + `/install` (pipeline already proven manually) + `/open`, `/close`, `/status`
2. `/login` — requires inspecting the game's login screens on device first
3. `/goto` — requires answering the coordinate-display question first
4. `/fish` — requires recording the fishing minigame first (hardest, last)

## Setup needed from owner (before running)

- Discord application + bot token (Discord Developer Portal), bot invited to their server.

## Open items (answer by inspection, not guesswork)

- Where coordinate entry / tap-to-walk lives in the UI, and whether auto-farm accepts a target spot.
- Fishing minigame: what changes on screen, reaction window size.
- ADB tap latency on the Realme: measured before fishing design.
- Multi-character UI in character select (only one character exists today) — inspect when a
  second character is created; `/login` matches stored `character_name` against the panel.

## Login flow (captured on video 2026-12-07, frames in `recordings/frames/`)

Cold launch, no session (1600x720 landscape device coords):

1. App launch → V splash (~2 s) → VALTHERA logo (~3 s) → splash art (possible notice, X to close)
2. **Login form**: `ID` field, `Password` field, `Save ID` + `Show PW` checkboxes,
   `Login` button ≈ (802, 643). ID/PW typed via `adb shell input text` (keyboard need not be visible).
3. **Google system popup** "Save password to Google?" — buttons `NEVER` / `CONTINUE`.
   Bot taps NEVER. Must be detected/dismissed, or it blocks.
4. Tap Login → **server select** dialog ("Select your server", row `Cross (Global)`,
   pre-highlighted; `Confirm` ≈ (646, 658), `Cancel` ≈ (877, 658)).
5. **Character select**: left panel (Name / Level / Class / Area), bottom buttons
   `QUIT CREATE DELETE SEAL START` (`START` ≈ (1163, 638)). Verify name matches DB, tap START.
6. Loading screen (throne art + progress bar, ~10 s) → in-game.

Session persistence: with a live session, relaunch skips the form and goes straight
to server select / in-game (captured, `key_launchA_*.jpg`). So `/login` must detect
the current screen first (template match on form / server select / char select /
loading / in-game) and branch — not blind-tap a fixed sequence.

Device hygiene for bot phones: disable floating-bubble overlays (a Grab Merchant
bubble floats over the game in the capture) — any overlay breaks screen matching.

## Approaches considered

- **Python + discord.py + subprocess adb + SQLite** — chosen. Strong OCR/vision
  ecosystem for fishing; single language.
- Node.js + discord.js + adbkit — rejected: weaker screen-reading tooling.
- On-device Kotlin helper (AccessibilityService) — rejected for now: big build,
  per-device deploy; revisit only if ADB tap latency too slow for fishing.
