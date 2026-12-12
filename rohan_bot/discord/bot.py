import asyncio
import io
import os
import subprocess

import discord
from discord import app_commands

from .. import adb
from .. import config
from .. import db


class RohanBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True  # relay channel needs message text
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.locks = {}
        self.relay_busy = False

    async def setup_hook(self):
        import os
        guild_id = os.getenv("DISCORD_GUILD_ID")
        if guild_id:  # instant command registration in one server
            from discord import Object
            guild = Object(id=int(guild_id))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()  # global: can take up to an hour to propagate

bot = RohanBot()

async def reply_with_pngs(interaction, parts, pngs):
    """Send accumulated (messages, png-bytes) as one followup."""
    files = []
    for i, png in enumerate(pngs[:10]):
        files.append(discord.File(io.BytesIO(png), filename=f"device{i}.png"))
    await interaction.followup.send("\n".join(parts), files=files)

async def run_for_devices(bot, interaction, op, device=None):
    """Run op(conn, device_name) for one or all devices, serialized per device."""
    await interaction.response.defer()
    conn = db.init(config.DB_PATH)
    names = [device] if device else [x["name"] for x in db.list_devices(conn)]
    if not names:
        await interaction.followup.send("no devices registered in DB")
        return
    parts, pngs = [], []
    for name in names:
        d = db.get_device(conn, name)
        lock = bot.locks.setdefault(d["serial"], asyncio.Lock())
        async with lock:
            msg, png = await asyncio.to_thread(op, name, config.DB_PATH)
        parts.append(msg)
        if png:
            pngs.append(png)
    await reply_with_pngs(interaction, parts, pngs)

from . import cmd_devices  # noqa: E402  (needs bot + run_for_devices above)
from . import cmd_movement  # noqa: E402

@bot.tree.command(name="devices", description="List registered devices")
async def devices_cmd(interaction: discord.Interaction):
    conn = db.init(config.DB_PATH)
    live = adb.list_devices()
    created = db.sync_live_devices(conn, live)
    lines = []
    for d in db.list_devices(conn):
        full = db.get_device(conn, d["name"])
        state = "online" if d["serial"] in live else "OFFLINE"
        line = f"{d['name']}: {d['serial']}: {state}: {full['username'] or '-'}"
        if full["account_id"] is None:
            line += " (unbound)"
        lines.append(line)
    msg = "\n".join(lines) or "no devices registered"
    if created:
        msg = "auto-registered: " + ", ".join(f"{n} ({s})" for n, s in created) + "\n" + msg
    await interaction.response.send_message(msg)

@bot.tree.command(name="rename", description="Rename a device (keeps serial and account binding)")
async def rename_cmd(interaction: discord.Interaction, old: str, new: str):
    conn = db.init(config.DB_PATH)
    if db.get_device(conn, old) is None:
        await interaction.response.send_message(f"no device named {old}", ephemeral=True)
        return
    if db.get_device(conn, new) is not None:
        await interaction.response.send_message(f"{new} already exists", ephemeral=True)
        return
    db.rename_device(conn, old, new)
    await interaction.response.send_message(f"renamed {old} -> {new}")

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}; adb devices: {adb.list_devices()}")

RELAY_CHANNEL_ID = int(os.getenv("DISCORD_RELAY_CHANNEL_ID", "0"))
CLAUDE_CWD = os.getenv("CLAUDE_CWD", str(config.ROOT))
CLAUDE_SESSION_ID = os.getenv("CLAUDE_SESSION_ID", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "")
CLAUDE_FLAGS = ["--allowedTools", "Bash Read Edit Write Glob Grep TodoWrite",
                "--max-turns", "30"]

def _claude_reply(prompt: str) -> str:
    resume = ["--resume", CLAUDE_SESSION_ID] if CLAUDE_SESSION_ID else ["--continue"]
    model = ["--model", CLAUDE_MODEL] if CLAUDE_MODEL else []
    p = subprocess.run(
        ["claude", "-p", prompt[:4000], *resume, *model, *CLAUDE_FLAGS],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=CLAUDE_CWD, timeout=600)
    reply = (p.stdout or "").strip() or (p.stderr or "").strip() or "(no output)"
    # ponytail: log for the live session to read at its next turn; upgrade path
    # is a UserPromptSubmit hook that injects this tail automatically
    log = config.ROOT / ".superpowers" / "chat_log.md"
    log.parent.mkdir(exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        import datetime
        f.write(f"\n## {datetime.datetime.now():%Y-%m-%d %H:%M} Discord /chat\n"
                f"**asked:** {prompt[:500]}\n\n**replied:** {reply[:500]}\n")
    return reply

async def _send_chunks(channel, reply: str):
    while len(reply) > 0:  # Discord caps one message at 2000 chars
        await channel.send(reply[:1900])
        reply = reply[1900:].lstrip()

def owner_only(interaction) -> bool:
    # reads env at call time (same var as /chat's gate)
    return interaction.user.id == int(os.getenv("CHAT_ALLOWED_USER_ID", "0"))

from . import cmd_accounts  # noqa: E402  (needs owner_only above)
from . import cmd_install  # noqa: E402  (needs bot.locks + interaction handling above)

@bot.tree.command(name="chat", description="Send text to the live Claude session (owner only)")
async def chat_cmd(interaction: discord.Interaction, text: str):
    allowed = int(os.getenv("CHAT_ALLOWED_USER_ID", "0"))
    if not allowed or interaction.user.id != allowed:
        await interaction.response.send_message(
            "/chat is owner-only - other commands are open to everyone.", ephemeral=True)
        return
    # ponytail: append-only inbox, ~zero chance of lost line at this cadence;
    # upgrade path is a locked queue file or SQLite
    inbox = config.ROOT / ".superpowers" / "chat_inbox.md"
    inbox.parent.mkdir(exist_ok=True)
    import datetime
    with open(inbox, "a", encoding="utf-8") as f:
        f.write(f"MSG {datetime.datetime.now():%Y-%m-%d %H:%M} | {text[:1000]}\n")
    await interaction.response.send_message(
        "Queued - the live session answers within ~5 min, here and in the terminal.")

@bot.event
async def on_message(message: discord.Message):
    print(f"[relay] msg from {message.author}: channel={message.channel.id} "
          f"(want {RELAY_CHANNEL_ID}) content_len={len(message.content)}")
    if message.author.bot or message.channel.id != RELAY_CHANNEL_ID:
        return
    if os.getenv("CLAUDE_RELAY_SPAWN", "0") != "1":
        return  # approach A: the watch session answers via API; slash /status etc still work
    if not message.content.strip():
        await message.channel.send("(message arrived empty — Message Content intent is OFF "
                                   "in the Developer Portal, enable it and restart me)")
        return
    if bot.relay_busy:
        await message.channel.send("busy — one Claude task at a time, try again in a moment")
        return
    bot.relay_busy = True
    try:
        async with message.channel.typing():
            reply = await asyncio.to_thread(_claude_reply, message.content)
        await _send_chunks(message.channel, reply)
    except subprocess.TimeoutExpired:
        await message.channel.send("claude timed out after 10 minutes — try a smaller ask")
    finally:
        bot.relay_busy = False

def run():
    bot.run(config.DISCORD_TOKEN())
