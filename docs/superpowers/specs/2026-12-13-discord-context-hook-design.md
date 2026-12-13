# Design — Discord context hook for bound directories

Date: 2026-12-13 · Status: PLAN — awaiting owner's additional edit, then
review + `go`
Source: HQ terminal (owner report: open terminal session in `rohan_bot/`
never sees Discord exchanges that happened while it was open; catch-up
stanza fires only when Discord is mentioned)

## Intent

Close the "one-way glass" gap for bound directories. Today: Discord
exchanges append to `.superpowers/chat_log.md` and the session **file**,
but an already-open interactive session holds a memory snapshot and never
re-reads disk — its answers ignore Discord history until restarted. HQ is
immune only because the live session drains an inbox each turn.

Upgrade path already marked in `agent_chat.py` (ponytail comment):
inject the Discord tail automatically on every prompt. This plan takes it.

## Behavior

A **UserPromptSubmit hook** in each bound directory runs before every
prompt the owner types. It prints a JSON `additionalContext` block
containing the latest chat_log entries for that channel. Effect: any open
session in `rohan_bot/` or `Pictures/generate-image/` knows recent Discord
exchanges on the owner's next typed turn — no restart, no mentioning
Discord.

- Filter: chat_log entries are headed `## YYYY-MM-DD HH:MM name #channel`;
  keep only the bound channel's slug (`rohan-bot`, `generate-image`).
- Keep the last 5 matching entries (asked/replied already truncated to
  500 chars each by the logger).
- Preamble marks the block as Discord history so the session treats it as
  conversation context, not instructions.
- Always exit 0; missing/empty log → no output, prompt untouched. The
  hook can never break typing.

## Approaches considered

- **UserPromptSubmit hook + chat_log tail** ✅ chosen — zero runtime cost,
  no bot change, no new deps; the marked upgrade path.
- Always-running live session per directory (full HQ parity with watcher +
  wake-ups) — rejected 2026-12-13 as expensive; input still won't appear
  while the owner doesn't type.
- Rely on the CLAUDE.md catch-up stanza alone — current state; fires only
  when Discord is mentioned (the reported gap).

## Addendum (2026-12-13): instant send-ack for the HQ relay

Owner report: replying in #hipomaid-headquarter gives no indicator the
input was even sent (the relay path `bot.py:85-94` appends to the inbox
silently). Add, in the same build:

- Right after the inbox append, `await message.reply(...)` one line:
  `delivered to the Hipomaid session - answer lands here` (rate-limit
  safe: one reply per owner message, no spam vector).
- One-line ack only; the real answer still arrives when the session
  finishes its turn. No typing-indicator (message path has no
  interaction to defer — `trigger_typing()` is fire-and-forget and dies
  in ~10s, pointless for minute-long turns).

## Files

1. `tools/discord_context.py` (new, ~50 lines): pure
   `recent_for_channel(text, channel, max_entries=5) -> str` + CLI main
   printing `{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
   "additionalContext": "..."}}`. Flags: `--channel` (required), `--log`
   (default main repo's `.superpowers/chat_log.md`), `--max`.
2. `tests/test_discord_context.py` (new): channel filter, newest-N cutoff,
   other-channel entries excluded, missing log → empty.
3. `rohan_bot/.claude/settings.json` (new): UserPromptSubmit hook →
   venv python (absolute path) running the script with
   `--channel rohan-bot`, timeout 5s.
4. `Pictures/generate-image/.claude/settings.json` (new): same with
   `--channel generate-image`.
5. `SETUP.md`: short paragraph in the bindings section — bound dirs get
   the context hook; new bindings copy the settings.json pattern.
6. `rohan_bot/features/agent_chat.py`: update the ponytail comment
   (upgrade path now taken, one line).
7. `rohan_bot/discord/bot.py`: HQ relay ack (addendum above) — requires
   the safe task restart to deploy.
8. Memory `discord-chat-log-check.md`: binding procedure gains the
   settings.json step (post-build).

## Non-goals

- No live push into idle sessions — injection happens on the next typed
  prompt (turn triggers are user input / wake-up / task exit; unchanged).
- No hook for the main repo (HQ session already has the watcher; a hook
  would duplicate it).
- No jsonl tail injection — chat_log tail is enough; the CLAUDE.md stanza
  stays for deep catch-up (full jsonl detail).

## Success criteria

- Suite green (87 → 88+).
- Command run manually against the real chat_log prints valid
  additionalContext JSON with the latest `#rohan-bot` entries only.
- Owner opens a session in `rohan_bot/`, types anything → session's
  context contains recent Discord exchanges (owner-verifiable; also
  visible via transcript). Existing open sessions must be restarted once
  to load the new settings.json.
- Bot untouched — no restart, no Discord behavior change.

## Deploy notes

Nothing to restart: hooks load at session start in the bound dirs; the
bot and task are unaffected. Takes effect only for sessions opened after
the files land.
