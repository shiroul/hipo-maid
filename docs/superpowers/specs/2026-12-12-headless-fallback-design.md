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

- `tools/inbox_watch.py` resolves the live session id ONCE at launch (newest
  jsonl — definitionally newest at launch moment), then on every 2s poll writes
  that id into `.superpowers/session_heartbeat` (content = id, rewrite = the
  heartbeat; tiny file, negligible churn).
- Bot rule for relay-channel messages (owner, non-empty):
  heartbeat age < 30s → **live path** (append to chat_inbox.md, as today);
  otherwise → **fallback path**: read the id from the heartbeat file → spawn
  `claude -p --resume <id>`; unparsable/absent id → newest-mtime fallback of the
  fallback; nothing at all → fresh spawn. Missing heartbeat file = stale =
  fallback (correct default when the watcher was never armed).
- The gate makes live and fallback mutually exclusive: no double-answering.

## Flow amendment (review B1 — supersedes end-of-turn re-arm)

The watcher exits when a message lands, and previously re-armed only at turn
END — leaving the heartbeat stale for the entire turn duration (long turns =
minutes/hours), so mid-turn follow-ups would misroute to fallback while the
live turn was appending to the same session file. AMENDED FLOW:

- At TURN START (before draining/executing): kill stray `inbox_watch` python
  processes, then relaunch `tools/inbox_watch.py` fresh (it self-resolves the
  session id at launch). The watcher now stays alive — heartbeat fresh —
  through the whole turn; mid-turn messages append to the inbox and drain next
  turn (queue semantics, single writer).
- No end-of-turn relaunch. Memory + wakeup-prompt strings updated accordingly.

## Fallback path (spawn)

- Reuse the existing spawn machinery in `features/agent_chat.py`
  (`_spawn_claude`, `spawn_reply`, per-channel lock) with `cwd = repo root`.
- Session resolution: pinned id from the heartbeat file (review I1 — kills the
  newest-mtime dependence); newest-mtime as fallback-of-fallback; fresh spawn
  as last resort. Known edge if all resolution fails: accepted, noted here.
- Model pin: `--model` from `os.getenv("CLAUDE_MODEL", "glm/glm-5.3-flash")` on
  FALLBACK resume runs only (review I2 — the resume-tag rejection bug is real
  and current; bound-channel fresh/resume spawns already work unpinned in
  production). SETUP.md env table must re-list the var or it is undiscoverable.
- Per-channel busy lock, 1900-char chunking, 600s timeout: unchanged.
- Exchanges land in this session's jsonl (resume appends) → point 2 holds:
  `claude --continue` shows headless-era Discord exchanges alongside everything else.

## Race accepted (documented)

With the turn-start re-arm, the watcher is alive through the whole turn, so the
only orphan window is session death within ~2s of the last heartbeat touch →
message queues to inbox, waits for the next live session (drained late, same
as today's queue behavior). Window is tiny; recovery is automatic on re-arm.

## Files

1. `tools/inbox_watch.py`: resolve live session id at launch; write it to the
   heartbeat file every poll (touch-style rewrite).
2. `features/agent_chat.py`: heartbeat-fresh check (pure helper, testable) +
   relay fallback branch calling the existing spawn path; model pin const.
3. `bot.py` on_message relay branch: branch live/fallback per helper.
4. Memory file `discord-chat-log-check.md`: turn-start re-arm amendment
   (replaces end-of-turn relaunch); watcher launch gains no new argv.
5. SETUP.md: behavior note (session down → headless continuation; queue only
   survives the ~2s race window) + re-list `CLAUDE_MODEL` in the env table.
6. `bindings.example.json`, `adb.py`, `db.py`: untouched.

## Tests

- New pure test: heartbeat freshness helper `(path, now, threshold=30) -> bool`
  (fresh / stale / missing file → False), matching pure-arg convention.
- Suite stays green (76 → 77).
- Live verification (manual, post-deploy): stale-heartbeat message → spawn reply
  in Discord + new entries in the pinned session jsonl; fresh-heartbeat message →
  inbox drain path.

## Success criteria

- Watcher stopped (stale heartbeat) → relay message → headless reply in channel,
  pinned session jsonl grows, no inbox queueing.
- Watcher running (fresh heartbeat) → relay message → inbox queue → drained by
  the live session on its next wake.
- `claude --continue` on the rohan-bot project shows both eras.

## Review verdict (agent, 2026-12-12)

BLOCKERS on the first draft → resolved by amendments above (B1 turn-start
re-arm flow; I1 pinned session id via heartbeat content; I2 fallback-only model
pin + SETUP.md re-list). Reviewer confirmed safe: heartbeat write mechanics
(touch/utime, missing-file = stale default), dispatcher branch structure
(append XOR spawn, cannot double-fire), channel_locks key reuse, resume-appends
same jsonl (verified against the 44MB pranala file), test conventions (76 → 77).
