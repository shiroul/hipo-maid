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

## Spawn mode (non-rohan channels)

- Resolve newest session: `~/.claude/projects/<sanitized(path)>/*.jsonl` newest
  mtime → `--resume <id>`; no folder or no sessions → fresh `claude -p` with
  `cwd=path` (creates a session bound to that directory — the pranala case).
  Sanitization rule verified empirically during implementation against a real
  directory before shipping.
- Flags: same as the old relay (`--allowedTools ... --max-turns 30`), text cap
  4000 chars, timeout 600s, reply split at 1900 chars.
- Per-channel busy lock (one claude per channel at a time); "busy" reply matches
  old relay wording.
- Spawned runs show no progress posts — headless trade-off, owner accepted.

## Command migration (grouped)

`app_commands.Group(name="rohan")` in `features/rohan.py`, subcommands:
`devices, rename, add_account, install, login, status, goto, routes` — logic
lifted unchanged from `cmd_devices.py / cmd_accounts.py / cmd_install.py /
cmd_movement.py`; `_device_choices` autocomplete moves with it.

Removed: `/chat` command (channel binding replaces it — the rohan-bot channel IS
the chat); `cmd_*.py` modules deleted after lift. Unchanged: `chat_inbox.md`
pipeline, `chat_log.md`, watcher, `adb.py`, `db.py`, `session.py`, device DB.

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
