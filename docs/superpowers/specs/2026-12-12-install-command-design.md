# Design — /install slash command with installed-check and reinstall choice

Date: 2026-12-12 · Status: PLAN — review pending, execution gated on owner approval
Source: /chat 15:25 directive (chat_log.md)

## Intent

New devices (device2/device3 today) need the game APK pushed manually. Owner wants
`/install` from Discord: install `apk/ValtheraClient1.apk`, and if the app is
already present, ASK before overwriting — cancel or full reinstall.

## Behavior

`/install [device]` — device optional, same semantics as /login (omit = all
registered devices).

Per device:
1. `adb.is_installed(GAME_PKG)` false → install immediately (`adb.install -r`).
2. true → ask. Only for an explicit single-device invocation: post one message
   with two buttons:
   `Apps already exist on <name> — cancel install or reinstall (uninstall + install)?`
   - **Cancel** → nothing happens, message edited to "cancelled".
   - **Reinstall** → `adb.uninstall(GAME_PKG)` then install, then `is_installed`
     verify, message edited with the result.
   Buttons expire after 3 minutes; only the command invoker may press them.
3. All-devices invocation with already-installed devices → those are SKIPPED
   (listed as "skipped - already installed, run /install <device> and pick
   Reinstall to force"); missing ones install straight. One interaction pattern,
   no multi-button complexity.

## Approaches considered

- **Buttons on the followup message** ✅ chosen — best phone UX, no extra commands,
  invoker-checked button presses.
- `/install confirm` second command — clunkier (two commands, state to remember).
- `reinstall:=true` boolean flag — skips the ask entirely, contradicts the
  requirement to ask before overwriting.

## Code changes

1. `adb.py`: add `uninstall(self, pkg)` — plain `_argv("uninstall", pkg)`, no `-k`
   (full reinstall drops data), same `_run` pattern as `install` (the only adb-layer
   addition; install/is_installed/start_app exist).
2. New `cmd_install.py`: the command + button View + per-device flow. APK path
   anchored `config.ROOT / "apk" / "ValtheraClient1.apk"` (repo convention —
   subprocess resolves against CWD otherwise). GAME_PKG imported from session.
3. Per-device loop **takes the per-serial lock** (`bot.locks.setdefault(serial,
   asyncio.Lock())` like `run_for_devices`) — no reinstall racing /login taps.
4. Button callback pattern (discord.py 3s rule): first `await
   interaction.response.edit_message(content="reinstalling...")` — ONE edit only —
   then adb work via `asyncio.to_thread`, final result via the retained
   `WebhookMessage.edit()` from `followup.send`. View `timeout=180` explicit.
5. `bot.py`: `from . import cmd_install` registration after `owner_only` (cog order
   matters — see the cmd_accounts circular-import fix).
6. SETUP.md: command table row.

## Review (agent, 2026-12-12)

Verdict SAFE TO EXECUTE, no blockers. Important items 1-4 above came from the
review; minors accepted: post-timeout button presses show "interaction failed"
(cosmetic), non-invoker presses likewise (private bot). Test: uninstall argv
assert in tests/test_adb.py mocked style, expecting
`["adb", "-s", "<serial>", "uninstall", "com.valthera.rohan"]`.

## Gating call (veto-able)

`/install` stays OPEN to everyone, consistent with /login (both mutate devices,
neither touches credentials). Owner-only via `owner_only` if you prefer.

## Tests

- `tests/test_adb.py` convention: `uninstall` wrapper builds correct argv
  (matching existing mocked-argv style).
- Handler decision paths exercised live (button flow is Discord-native; no
  interaction tests exist in this repo — same as /add_account).

## Success criteria

- Fresh device: `/install device2` → installs, verifies, reports.
- Installed device, single: buttons appear; Cancel → no change; Reinstall →
  uninstall+install+verify, edits reported.
- `/install` (all): missing apps install; installed ones listed as skipped.
- Suite green incl. new adb test.
