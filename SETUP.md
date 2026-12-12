# Setup & Running

Discord-controlled orchestration bot: slash commands drive ADB-connected Android
devices playing Rohan Online, and a `/chat` command talks to a Claude Code session.

## Requirements

- Python 3.12+ (repo has `.venv/`)
- ADB on PATH, with Android devices connected over USB (`adb devices` shows them)
- Claude Code CLI installed and logged in (`claude --version` works)

## Install

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
```

## Discord setup (one time)

1. **Create the app** — https://discord.com/developers/applications → New Application.
2. **Bot tab** → Reset Token → copy it (shown once).
3. **Bot tab → Privileged Gateway Intents** → enable **Message Content Intent**
   (only needed if you use the relay channel spawn mode).
4. **Invite the bot** — OAuth2 → URL Generator → scopes: `bot` + `applications.commands`;
   bot permissions: Send Messages, Attach Files, Use Slash Commands.
   Open the generated URL, pick your server.
5. **Collect IDs** — Discord Settings → Advanced → Developer Mode ON, then right-click:
   your **server** → Copy Server ID (`DISCORD_GUILD_ID`);
   the **channel** the bot answers in → Copy Channel ID (`DISCORD_RELAY_CHANNEL_ID`).

## Configure `.env` (repo root)

| Key | Purpose |
|-----|---------|
| `DISCORD_TOKEN` | Bot token from the Developer Portal (required) |
| `DISCORD_GUILD_ID` | Your server ID — makes slash commands register instantly |
| `DISCORD_RELAY_CHANNEL_ID` | Channel the relay watches (only for spawn mode) |
| `CLAUDE_SESSION_ID` | Claude Code session ID `/chat` resumes. Find the newest session: newest `.jsonl` in `~/.claude/projects/C--Users-Shiroul-Documents-REPO-MIUL-rohan-bot/` |
| `CLAUDE_MODEL` | Pinned model for spawned runs, e.g. `glm/glm-5.3-flash` (resuming can reject the session's own model tag without this) |
| `CLAUDE_RELAY_SPAWN` | `1` = every message in the relay channel spawns claude; unset/`0` = only slash commands answer (default) |

## Run

```bash
.venv/Scripts/python main.py
```

Log line to look for: `Shard ID None has connected to Gateway`. Keep the terminal
open — closing it stops the bot.

## Slash commands

| Command | What it does |
|---------|--------------|
| `/devices` | List devices — auto-registers unknown adb serials as `deviceN`; shows `name: serial: state: username`, `(unbound)` = no account linked |
| `/rename <old> <new>` | Rename a device in place, keeping serial and account binding |
| `/add_account <user> <pass> [character] [devices]` | Owner-only: store game credentials; bind via comma-separated devices, e.g. `device2,device3` |
| `/login [device]` | Log a device (or all) into the game |
| `/install [device]` | Install the game APK (`apk/ValtheraClient1.apk`); single device with app present asks Cancel/Reinstall; all-devices skips already-installed ones |
| `/status [device]` | Screenshot + detected game state |
| `/goto <place> [device]` | Walk a character along a recorded route |
| `/routes` | List recorded goto routes |
| `/chat <text>` | Owner-only: queue text as input for the live Claude session; answered within seconds |

`/chat` notes:

- It does not spawn its own claude — it appends to `.superpowers/chat_inbox.md`,
  and the live interactive session's watcher (a background process that exits on
  new messages, re-armed hourly as a dead-man switch) drains the inbox, does the
  work with its full context, then posts the answer here and in the terminal.
- Requires the watch session to be running with the tick loop armed; without it,
  messages just queue in the inbox file.
- Every answered exchange is recorded in `.superpowers/chat_log.md` (gitignored).

## Troubleshooting

- **Slash commands missing** → `DISCORD_GUILD_ID` not set (global sync can take an
  hour; guild sync is instant). Restart the bot after setting it.
- **"The application did not respond"** → claude took longer than 3s before defer;
  should not happen with current code, restart the bot if it does.
- **`/chat` replies with a model error** → check `CLAUDE_MODEL` in `.env`.
- **Empty incoming relay messages** → Message Content Intent off in the portal.
