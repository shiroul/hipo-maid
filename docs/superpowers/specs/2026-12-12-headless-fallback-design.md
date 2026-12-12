# Design — headless fallback for #rohan-bot when the live session is down

Date: 2026-12-12 · Status: PLAN — review pending, execution gated on owner `go`
Source: terminal conversation 16:5x (origin gate: terminal-origin, no Discord posts)

## Intent

Today, when this Claude session is closed, `#rohan-bot` messages queue in the
inbox and are never answered (nothing processes them; they never reach the
session file). Bound channels already continue headlessly. Goal: `#rohan-bot`
degrades the same way — when the live session is gone, the bot resumes the
session headlessly so the conversation continues, persists into the session
file, and `claude --continue` later shows everything (point 2, verified).

## Mechanism: heartbeat gate

- `tools/inbox_watch.py` touches `.superpowers/session_heartbeat` (mtime bump)
  on every 2s poll while the live session's watcher is alive.
- Bot rule for relay-channel messages (owner, non-empty):
  heartbeat age < 30s → **live path** (append to chat_inbox.md, as today);
  otherwise → **fallback path** (spawn headless).
- The gate makes live and fallback mutually exclusive: no double-answering.

## Fallback path (spawn)

- Reuse the existing spawn machinery in `features/agent_chat.py`
  (`_newest_session_id`, `_spawn_claude`, `spawn_reply`) with `cwd = repo root`.
- Session resolution: newest-mtime jsonl in the rohan-bot project folder
  (this live session is definitionally the most recently active — it owns the
  watcher constantly appending; no CLAUDE_SESSION_ID env resurrected).
  Known edge: a NEWER unrelated session opened in this same directory would win;
  accepted (single-user machine, rare), noted here.
- Model pin: `--model glm/glm-5.3-flash` on resume runs — the old relay bug
  (resume rejects the session's model tag without a pin) applies here too.
  Constant in agent_chat (`os.getenv("CLAUDE_MODEL", default)`), .env stays scrubbed.
- Per-channel busy lock, 1900-char chunking, 600s timeout: unchanged.
- Exchanges land in this session's jsonl (resume appends) → point 2 holds:
  `claude --continue` shows headless-era Discord exchanges alongside everything else.

## Race accepted (documented)

Session dies within ~2s of the last heartbeat touch → message queues to inbox,
waits for the next live session (drained late, same as today's queue behavior).
Window is tiny; recovery is automatic on re-arm.

## Files

1. `tools/inbox_watch.py`: heartbeat touch in the poll loop.
2. `features/agent_chat.py`: heartbeat-fresh check (pure helper, testable) +
   relay fallback branch calling the existing spawn path; model pin const.
3. `bot.py` on_message relay branch: branch live/fallback per helper.
4. SETUP.md: behavior note (session down → headless continuation; queue only
   survives the ~2s race window).
5. `bindings.example.json`, `adb.py`, `db.py`: untouched.

## Tests

- New pure test: heartbeat freshness helper (fresh/stale/missing file).
- Suite stays green (76 → 77).
- Live verification (manual, post-deploy): stale-heartbeat message → spawn reply
  in Discord + new entries in newest session jsonl; fresh-heartbeat message →
  inbox drain path.

## Success criteria

- Watcher stopped → relay message → headless reply in channel, session jsonl
  grows, no inbox queueing.
- Watcher running → relay message → inbox queue → drained by the session.
- `claude --continue` on the rohan-bot project shows both eras.
