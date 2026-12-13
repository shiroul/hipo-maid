# Design — codebase audit findings + fix plan

Date: 2026-12-13 · Status: PLAN — no code changes until owner picks batches
Source: HQ /chat 15:05 ("check this code base, find bugs / unintended
behavior, do not code, plan first") · Method: 2 fresh review agents (bridge /
tools+game) merged with the live session's known-issues ledger, every
load-bearing finding re-verified against source; runtime checks done for
pipe encoding (cp1252 confirmed) and MultipleInstancesPolicy (IgnoreNew
confirmed — double-start is a harmless no-op, that reported finding is void).

## A. Game password leaks into Discord — BUG, top severity (3 paths, one fix)

1. `adb.py:59` — `AdbError("input text supports alnum only, got: %r" % s)`
   embeds the raw password when it contains a space/symbol; the message is
   posted publicly via do_login's reply.
2. `adb.py:25` — `_run` error paths embed full argv (`input text <pw>`) on
   timeout / device unplug mid-login.
3. `adb.py:31` — `_CMD_LOGS` logs `input text <pw>` on SUCCESS; the "last
   cmds" tail rides in EVERY /login, /goto and /status reply → also lands in
   chat_log.md and Discord notification previews.
Fix: redact all three — mask the secret in AdbError text (`s[0] + "***"`),
redact the arg after `text` in `_run` error strings and in the cmd log
(`input text ***`).

## B. `/rohan login|status|goto <unknown>` crashes the interaction — BUG

`bot.py:53-54` — `db.get_device(conn, name)` → None → `d["serial"]` raises
TypeError; the deferred interaction never answers (silent death). Verified.
Fix: None-check → followup "unknown device <name> - run /rohan devices".

## C. Reinstall button bypasses the per-serial lock — BUG

`rohan.py:124-131` — the button handler runs `_force_install` without
`bot.locks[serial]` while `/install` holds it → can interleave with a
concurrent `/rohan login` on the same device. Verified.
Fix: acquire `bot.locks.setdefault(serial, asyncio.Lock())` around the
to_thread call.

## D. `/rohan devices` freezes the whole bot — BUG

`rohan.py:31-46` — `adb.list_devices()` (subprocess, 30s timeout) runs
directly on the event loop, no defer; cold adb daemon → every command, every
inbox append, the live bridge all stall. Verified.
Fix: `defer()` + `asyncio.to_thread`.

## E. Non-ASCII Discord text crashes the ops scripts — BUG

Pipe stdout is cp1252 (verified runtime). `inbox_take.py` / `discord_fetch.py`
print raw Discord content → UnicodeEncodeError on emoji/smart quotes; in
discord_fetch the crash happens before the marker advances → permanent
crash-loop on that message. (This is why posting went ASCII-only by habit.)
Fix: `sys.stdout.reconfigure(encoding="utf-8", errors="replace")` at the top
of inbox_take.py, discord_fetch.py, inbox_watch.py.

## F. `/limit` KeyError hole — BUG (low)

`agent_chat.py:168-181` — the try guards only `resetAt`; `q['used']` /
`q['total']` / `q['remainingPercentage']` sit outside it → payload with
resetAt but missing counters → unhandled KeyError → hanging interaction.
Verified.
Fix: extend the try to cover the whole window line.

## G. WORLD_MAP never counts as logged-in — BUG (low/medium, needs device)

`login.py` run() returns success only on IN_GAME; if the game restores with
the world-map overlay open, login spins the full 90s and reports failure on
a playable device (ensure_ready itself accepts WORLD_MAP). Fix: accept
WORLD_MAP as success. Needs a device to test.

## H. Tray/ops kill scope too broad — UNINTENDED

`tray.py` / restart docs kill `CommandLine LIKE '%main.py%'` — any
project's main.py gets force-killed by tray Restart. Fix: anchor on
`'%.venv%main.py%'` (matches this repo's shim + child; not other projects).

## I. Watcher baseline race — UNINTENDED (low)

Message landing between inbox drain and watcher relaunch is baked into the
new baseline → no wake until the NEXT message (bounded by the 1h self-heal).
Fix: on launch, if the inbox is non-empty → exit immediately (fires a wake).

## J. Heartbeat can adopt a fallback spawn's session id — UNINTENDED (low)

newest-mtime jsonl can belong to a finished headless fallback; next offline
message then resumes the fallback's fork. Effect small (its file is a
superset fork of the live one). Defer, documented.

## K. hipomaid.log grows unbounded — MINOR

`bot.py:74` prints a `[relay]` debug line per Discord message into an
append-forever log. Fix: drop the debug print + size-cap in the VBS
(truncate over ~5MB at task start).

## L. inbox_take WORK starvation — MINOR

While `chat_inbox.working` exists, new inbox messages are invisible until
the driver deletes WORK. Fix: read+clear WORK and INBOX in one pass.

## Decision points (owner)

1. `/rohan devices` prints game usernames to anyone in the guild (only
   add_account and /limit are gated). Gate the username column to owner?
2. Ledger's `/rohan goto` place-arg bug — fold into the game-logic batch now?
3. Second staged download (download-latch re-arm) — needs game observation;
   defer?

## Fix batches (each independently deployable)

1. **Security**: A + B + F (+ M1 if picked) — small diffs, unit-testable.
2. **Robustness**: C + D + E + H — behavior unchanged, just safe.
3. **Live-bridge**: I + L + K — watch/take hygiene.
4. **Game logic** (needs devices): G + goto-arg (M2) + download-latch (M3).

Each batch: tests → safe task restart → verify → commit → report.
