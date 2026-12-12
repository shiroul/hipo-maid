# Design — bot restructure: agent-chat core, channel bindings, rohan as a feature

Date: 2026-12-12 · Status: PLAN — review pending, execution gated on owner `go`
Sources: /chat 15:44 brainstorm, owner answers 16:1x (terminal-only bindings,
grouped commands, features/ package, live bridge stays)

## Intent

The Discord bot's root purpose: **access Claude agent conversations on this
machine**, bound to directories. Rohan game automation becomes one feature among
many, behind a dispatcher: Discord command/message → bot core → feature logic →
execute → respond.

Owner decisions (2026-12-12):
- Bindings managed **terminal-only** — no bind/unbind slash commands; owner asks
  the live session here, which edits the binding store.
- Commands **grouped by feature**: `/rohan devices`, `/rohan login`, ...
- Full restructure: new `features/` package, bot.py shrinks to client + dispatcher.
- `#rohan-bot` channel keeps the **live bridge** (inbox → this session); other
  bound channels spawn headless claude in their directory.

## Architecture

```
Discord
  ├─ message in bound channel (owner only)
  │    ├─ #rohan-bot (RELAY_CHANNEL_ID)  → live bridge: append to inbox →
  │    │    live session answers (full context, progress posts, chat_log.md)
  │    └─ other bound channels           → spawn: claude -p --resume <newest>
  │         in that directory → reply chunks to the channel; lands in that
  │         project's session file → local resume shows Discord inputs
  └─ slash commands
       ├─ /rohan <sub>     → features/rohan.py (game feature)
       └─ (future features → new modules, new groups)
```

## Binding store (terminal-only)

`bindings.json` at repo root (gitignored — machine-specific paths):
`[{ "channel_id": 123, "path": "C:\\path\\to\\project", "name": "pranala" }]`
- Managed by the live session on owner request (this terminal). No Discord commands
  add/remove bindings.
- `#rohan-bot` is NOT in the file: the live bridge stays pinned via existing
  `DISCORD_RELAY_CHANNEL_ID` env — one uniform lookup in on_message: relay id →
  live path; bindings.json hit → spawn path; else ignore.
- Owner-only messages: `message.author.id == CHAT_ALLOWED_USER_ID`; other users'
  messages in bound channels are ignored.

## Message flow (on_message, exact order)

1. `author.bot` → ignore.
2. `author.id != CHAT_ALLOWED_USER_ID` → ignore (before any inbox append or spawn).
3. Empty content → relay path: old warning reply; spawn path: ignore.
4. `channel.id == DISCORD_RELAY_CHANNEL_ID` → append `MSG %Y-%m-%d %H:%M | {text[:1000]}`
   to `.superpowers/chat_inbox.md` — format is load-bearing, inbox_take.py replays it.
5. `channel.id` in bindings.json (read per message, no cache; try/except →
   malformed file = ignore) → spawn path.
6. Else ignore.

## Spawn mode (non-rohan channels)

- Resolve newest session: `~/.claude/projects/<sanitized(path)>/*.jsonl` newest
  mtime → `--resume <id>`; no folder or no sessions → fresh `claude -p` with
  `cwd=path` (creates a session bound to that directory — the pranala case).
  Sanitization verified by reviewer: exactly `re.sub(r'[^A-Za-z0-9]', '-', path)`,
  case preserved (confirmed against this repo's folder + two others).
- Binding path missing on disk → friendly reply, no spawn (`Path.exists()` check).
- Flags: same as the old relay (`--allowedTools ... --max-turns 30`), text cap
  4000 chars, timeout 600s, reply split at 1900 chars.
- Per-channel busy lock — separate dict from bot.locks (which keys by serial).
- Spawned exchanges append to `.superpowers/chat_log.md` (format
  `## <ts> <name> <channel> / **asked:** / **replied:**`) — the restructure
  deletes `_claude_reply`, chat_log's only writer; spawn path takes over so the
  live session keeps visibility into other-project conversations.
- Spawned runs show no progress posts — headless trade-off, owner accepted.

## Command migration (grouped)

`app_commands.Group` instance (`name="rohan"`, description required) +
`bot.tree.add_command` once, before `bot.run()`; guild sync copies it like flat
commands and the old flat names vanish on next sync. Subcommands:
`devices, rename, add_account, install, login, status, goto, routes` — logic
lifted unchanged; `_device_choices` consolidated to one copy in features/rohan.py
(three copies exist today); autocomplete attaches to group subcommands fine.
features/*.py imports `from ..discord.bot import bot, ...` — bot.py imports
features at the BOTTOM (partial-init safe only in that order; hoisting breaks it).
`features/__init__.py` stays empty.

## Cleanup

- DELETED: `cmd_*.py`, `_claude_reply`, `_send_chunks`, dead env constants
  (`CLAUDE_CWD/SESSION_ID/MODEL`), `.env` keys `CLAUDE_RELAY_SPAWN`,
  `CLAUDE_CWD`, `CLAUDE_SESSION_ID`, `CLAUDE_MODEL`.
- SETUP.md rewritten (architecture, grouped commands, binding note, env table
  scrubbed).

## Files

- NEW `rohan_bot/features/__init__.py`, `features/agent_chat.py` (spawn logic +
  binding store access), `features/rohan.py` (game group)
- `bot.py` → client, tree, on_message dispatcher, owner_only, locks, cog/group
  registration; relay/inbox append moves here or to agent_chat (builder's call)
- DELETED `cmd_devices.py`, `cmd_accounts.py`, `cmd_install.py`, `cmd_movement.py`
- NEW `bindings.json` (gitignored), example entry committed as
  `bindings.example.json`
- SETUP.md rewritten: architecture blurb + new grouped command table + binding
  note (managed in terminal)

## Veto-able calls

- Silent pickup in `#rohan-bot` (no "Queued" ack — answer arriving is the ack).
- bindings.json over a DB table (no schema churn; file edited by me only).
- Group name `rohan` (future features get their own groups).
- Old flat command names disappear (breaking change on Discord — owner chose
  grouped).

## Success criteria

- `/rohan devices` (and all 8 subcommands) work identically to the old flat ones.
- Message from owner in a bound channel spawns claude in that directory; reply
  appears in channel; the exchange is present in that directory's newest session
  jsonl (verified for a scratch directory).
- `#rohan-bot` behavior unchanged: owner message → inbox → live session answer.
- Suite green (76); SETUP.md matches reality.

## Review verdict (agent, 2026-12-12)

SAFE TO EXECUTE, no code blockers. Verified against discord.py 2.6.4 in .venv
(group pattern tested live, description required; add_command once; guild sync
copies groups; old flat names vanish on next sync). Sanitization rule confirmed
empirically. Amendments folded above: on_message order, empty-content/malformed-
json/missing-path edge cases, chat_log.md writer takeover, inbox format pinned,
per-channel lock dict, per-message binding read, .env scrub, features import
placement constraint (bottom of bot.py only).
