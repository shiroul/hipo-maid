# Design — pay-as-you-go live bridge (per-directory)

Date: 2026-12-14 · Status: EXECUTED on owner approval ("approve, go build")
Source: HQ /chat 16:56 ("single heartbeat for every session") + design
discussion 2026-12-13 (constraints: wake = own background task exit only)

## Intent

HQ-style live bridge for every bound directory, only while a session is
actually open there. Discord message to #rohan-bot → if a session in
`rohan_bot/` is live (its heartbeat fresh), route to its inbox (2s path);
else headless spawn as today. Zero cost when closed.

## Behavior

- `tools/inbox_watch.py` / `inbox_take.py`: root resolves from `--root`
  arg, default **cwd** — one script, any directory; watches that dir's
  `.superpowers/chat_inbox.md`, writes that dir's `session_heartbeat`,
  session id resolved from that dir's own projects folder.
- `agent_chat.spawn_reply` (bound channels): bound dir heartbeat fresh
  (≤30s) → append message to the dir's inbox + ack "delivered to the live
  session - answer lands here"; stale → headless spawn (unchanged).
  HQ relay path untouched.
- `discord_fetch.post(text, channel_id=None)`: optional channel param
  (default = relay env var) + CLI `post --channel ID "text"` so sessions
  reply to their own channel.
- Uniform self-arming stanza in each bound dir's CLAUDE.md: first turn
  (or "rearm") → arm watcher (background task), drain inbox, quote input,
  identical answer to Discord, log to main repo chat_log.md with
  #channel tag, clear working batch. No end-of-turn relaunch.

## Approaches considered

- Per-dir heartbeat + per-session watcher ✅ (this) — the only wake
  mechanism Claude sessions have.
- Single central router waking all sessions — impossible: external
  processes cannot inject turns; wake = own background task exit.
- Always-running sessions per dir — rejected 2026-12-13 (cost).

## Files

1. `tools/inbox_watch.py`, `tools/inbox_take.py`: `--root` arg (default cwd).
2. `rohan_bot/features/agent_chat.py`: `routes_to_live()` + spawn_reply gate.
3. `tools/discord_fetch.py`: post channel param + CLI post branch.
4. `rohan_bot/CLAUDE.md`, `Pictures/generate-image/CLAUDE.md`: live-bridge stanza.
5. `tests/test_agent_chat.py` (routes_to_live), `tests/test_discord_fetch.py` (url).
6. SETUP.md bindings section; memory binding procedure.

## Non-goals

- No central heartbeat process; no always-on sessions; no cross-dir
  session management (a dir's bridge exists only while its session runs).

## Success criteria

- Suite green; bot restarted safely.
- HQ behavior unchanged (regression: HQ drain+answer still works).
- Bound dir with open session: message acked "delivered to the live
  session" and lands in that dir's inbox; no session: headless as today.
- Owner-verifiable: open session in rohan_bot/, type anything → watcher
  arms → send Discord test in #rohan-bot → lands in that session.
