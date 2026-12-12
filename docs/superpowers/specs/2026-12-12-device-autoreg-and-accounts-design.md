# Design — device auto-register, /devices username column, /add_account + /rename

Date: 2026-12-12 · Status: APPROVED by shiroul (via /chat 13:44), awaiting "go" to run
Source brainstorm: /chat 12:56 exchange (chat_log.md)

## Intent

New adb devices currently never appear in `/devices` because registration was a
manual SQL step — the owner connected 2 devices and they were invisible. Account
management (credentials + which device uses them) had no Discord-side flow at all.
Goal: plug in a device, run `/devices`, see it; add credentials and bind them from
Discord.

## Goals

1. `/devices` auto-registers any adb-connected serial missing from the DB.
2. `/devices` output shows the bound account's username per device.
3. New `/add_account` slash command: store username + password (+ optional
   character name) and bind to one or more devices, chosen at command time.
4. New `/rename <old> <new>` slash command to fix auto-generated names from Discord.

## Non-goals

- No web dashboard (declined for now; slash commands chosen instead).
- No schema migration — `devices.account_id` already supports account-on-many-devices.
- Passwords never displayed by any command; they stay in SQLite (plain text, as today).

## Approaches considered

- **Auto-registered naming** — (a) next free `deviceN` ✅ chosen (matches owner's
  device1-3 pattern; `/rename` fixes mistakes); (b) raw serial as name (unique but
  unreadable); (c) no auto-name (defeats the feature).
- **Bind shape for /add_account** — (a) optional repeatable `device` parameter ✅
  chosen (one account may serve several devices; schema allows it); (b) strictly
  one device per account (blocks a real use case, no upside).
- **Web dashboard vs slash commands** — slash commands ✅ chosen by owner earlier
  (12:48 exchange): same UX as existing commands, no extra server process.

## Calls made without an explicit answer (veto before "go")

- `/add_account` is **owner-gated** (`CHAT_ALLOWED_USER_ID`) — it writes game
  passwords; open-to-everyone ruling reversed for this one command.
- `/devices` stays **open to everyone** even though it now writes (auto-inserts
  serials — benign, no credentials involved).
- `/rename` stays **open** (low risk; consistent with open-commands ruling).

## Design

1. `db.next_device_name(conn)` → first free `deviceN` (N = max existing + 1).
2. `/devices`: after listing, for each live adb serial with no DB row →
   `db.upsert_device` with that name; output line becomes
   `name: serial: online|OFFLINE: username|-` (username via the existing
   `get_device` join; `-` when unbound).
3. `/add_account <username> <password> [character_name] [devices]`
   (DEVIATION from approved repeatable param: installed discord.py has no
   repeatable-option support, so `devices` is one comma-separated string,
   e.g. `device2,device3`; validated against DB; unknown = ephemeral error):
   upserts account, binds each named device.
4. `/rename <old> <new>`: validates both (old exists, new free), renames in place
   (UPDATE — preserves serial and account binding).
5. Owner gate: shared helper checking `interaction.user.id` against
   `CHAT_ALLOWED_USER_ID` (same env var as `/chat`).

## Success criteria

- Fresh adb device appears in `/devices` within one invocation, named `device<N+1>`.
- `/devices` line shows bound username for device1 (account_id 1) and `-` for others.
- `/add_account` + bind works for device2, verified via `/devices` username column.
- `/rename device2 old2` round-trips without losing serial/binding.
- pytest suite green; new db/ handlers covered by tests.

## Implementation order (for the plan stage)

1. db helper `next_device_name` + tests
2. `/devices` auto-register + username column + tests
3. `/add_account` + owner-gate helper + tests
4. `/rename` + tests
5. SETUP.md command table update; bot restart
