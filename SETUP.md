# Setup & Running

Discord-controlled agent bot. Two ways to talk to Claude agents on this machine:

- **Live bridge** — messages from the owner in `#rohan-bot` (the relay channel)
  are queued to the interactive Claude Code session running in this repo's
  terminal, which answers with full context.
- **Bound channels** — messages from the owner in any other bound Discord
  channel spawn a headless `claude -p` in that channel's bound directory and
  post the reply there.

Rohan game automation (ADB-connected Android devices) is one feature behind the
`/rohan` slash-command group.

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
   (the relay and bound channels need message text).
4. **Invite the bot** — OAuth2 → URL Generator → scopes: `bot` + `applications.commands`;
   bot permissions: Send Messages, Attach Files, Use Slash Commands.
   Open the generated URL, pick your server.
5. **Collect IDs** — Discord Settings → Advanced → Developer Mode ON, then right-click:
   your **server** → Copy Server ID (`DISCORD_GUILD_ID`);
   the **live bridge channel** → Copy Channel ID (`DISCORD_RELAY_CHANNEL_ID`).

## Configure `.env` (repo root)

| Key | Purpose |
|-----|---------|
| `DISCORD_TOKEN` | Bot token from the Developer Portal (required) |
| `DISCORD_GUILD_ID` | Your server ID — makes slash commands register instantly |
| `DISCORD_RELAY_CHANNEL_ID` | Channel ID of the live bridge (`#rohan-bot`) |
| `CHAT_ALLOWED_USER_ID` | Your Discord user ID — only this user's messages/spawns are processed |
| `CLAUDE_MODEL` | Optional — fallback model pin for resumed headless runs (default `glm/glm-5.3-flash`) |

## Channel bindings (`bindings.json`)

A list at repo root (gitignored — machine-specific paths); copy
`bindings.example.json` as a starting point:

```json
[{ "channel_id": 123, "path": "C:\\path\\to\\project", "name": "pranala" }]
```

- The relay channel is NOT listed — it is pinned via `DISCORD_RELAY_CHANNEL_ID`.
- Managed **terminal-only**: ask the live session to add/remove a binding; there
  are no Discord commands for it.
- An owner message in a bound channel routes by that directory's heartbeat:
  a live session there (armed via the CLAUDE.md live-bridge stanza) receives
  the message in its own inbox with a "delivered" ack; otherwise a headless
  `claude -p` spawns with `cwd` = the bound path, resuming that directory's
  newest session (or fresh if none). One task at a time per channel;
  exchanges are logged to `.superpowers/chat_log.md`.
- Open sessions in bound dirs stay current: a UserPromptSubmit hook
  (`<bound-dir>/.claude/settings.json` → `tools/discord_context.py`) injects
  that channel's recent chat_log tail into every prompt you type there. New
  bindings copy that settings.json pattern (slug = the Discord channel name).

## Run

Hipomaid runs as a Windows scheduled task, fully hidden — no console window
exists to open or close; it auto-starts at logon and survives closing every
window:

```powershell
Start-ScheduledTask Hipomaid     # start
Stop-ScheduledTask Hipomaid      # stop
Get-ScheduledTask Hipomaid       # state (Running = up)
Get-Content .superpowers\hipomaid.log -Tail 5   # last log lines
```

Logs land in `.superpowers\hipomaid.log`. The task action is
`wscript //B tools\hipomaid_hidden.vbs` — the VBS launches the bot
`cmd /c .venv\Scripts\python.exe main.py >> .superpowers\hipomaid.log 2>&1`
windowless (style 0) plus the tray controller
`pythonw tools\tray.py` (green = running, red = stopped; menu Start /
Stop / Restart / Open log / Quit). Quitting the tray never kills the bot —
it only hides the icon. Logon trigger, run-as: current user. Needs
`pip install pystray pillow` in the venv.

Manual run (temporary, blocks the terminal — stop the task first or you get two
bots fighting over one Discord session):

```bash
.venv/Scripts/python main.py
```

Log line to look for: `Shard ID None has connected to Gateway`.

## Slash commands

All game commands live under the `/rohan` group:

| Command | What it does |
|---------|--------------|
| `/rohan devices` | List devices — auto-registers unknown adb serials as `deviceN`; shows `name: serial: state: username`, `(unbound)` = no account linked |
| `/rohan rename <old> <new>` | Rename a device in place, keeping serial and account binding |
| `/rohan add_account <user> <pass> [character] [devices]` | Owner-only: store game credentials; bind via comma-separated devices, e.g. `device2,device3` |
| `/rohan login [device]` | Log a device (or all) into the game |
| `/rohan install [device]` | Install the game APK (`apk/ValtheraClient1.apk`); single device with app present asks Cancel/Reinstall; all-devices skips already-installed ones |
| `/rohan status [device]` | Screenshot + detected game state |
| `/rohan goto <place> [device]` | Walk a character along a recorded route |
| `/rohan routes` | List recorded goto routes |
| `/limit` | Owner-only: GLM coding-plan quota, live from the 9router dashboard API (needs `DASHBOARD_PASSWORD` in `.env`) |

## Chat channels

- **Live bridge** (`#rohan-bot`): owner message → appended to
  `.superpowers/chat_inbox.md` → the watch session (a background process that
  exits on new messages, re-armed hourly as a dead-man switch) drains the inbox,
  does the work with its full context, then posts the answer here and in the
  terminal. When the live session is offline, `#rohan-bot` messages continue
  headlessly (the bot resumes the pinned session and answers) — exchanges still
  persist to the session file. When the live session is running, messages queue
  to it and are answered with full live context.
- **Bound channels**: owner message → headless spawn in the bound directory; the
  reply appears in the channel and the exchange lands in that directory's own
  session file (a local `claude --resume` there shows the Discord inputs).
  Every answered exchange is also recorded in `.superpowers/chat_log.md`
  (gitignored).

## Troubleshooting

- **Slash commands missing** → `DISCORD_GUILD_ID` not set (global sync can take an
  hour; guild sync is instant). Restart the bot after setting it.
- **"The application did not respond"** → claude took longer than 3s before defer;
  should not happen with current code, restart the bot if it does.
- **Empty incoming messages** → Message Content Intent off in the portal.

One-button start: `Hipomaid.lnk` on the desktop (targets `hipomaid_start.bat`) -
starts the task if the bot is down, reports "already running" otherwise.

Restart correctly (Stop alone orphan-survives the python child - it keeps the OLD config and answers as a zombie):

```powershell
Stop-ScheduledTask Hipomaid
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
  Where-Object { $_.CommandLine -like "*main.py*" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-ScheduledTask Hipomaid
```
Verify fresh: log shows `logging in using static token` (not `RESUMED`).
