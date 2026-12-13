import asyncio
import datetime
import io
import os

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
        self.locks = {}  # by device serial
        self.channel_locks = {}  # by discord channel id (spawned agent chats)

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

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}; adb devices: {adb.list_devices()}")

RELAY_CHANNEL_ID = int(os.getenv("DISCORD_RELAY_CHANNEL_ID", "0"))

def owner_only(interaction) -> bool:
    # reads env at call time (same var as the message gate)
    return interaction.user.id == int(os.getenv("CHAT_ALLOWED_USER_ID", "0"))

@bot.event
async def on_message(message: discord.Message):
    print(f"[relay] msg from {message.author}: channel={message.channel.id} "
          f"(want {RELAY_CHANNEL_ID}) content_len={len(message.content)}")
    if message.author.bot:
        return
    if message.author.id != int(os.getenv("CHAT_ALLOWED_USER_ID", "0")):
        return  # owner-only: no inbox append, no spawn
    if not message.content.strip():
        if message.channel.id == RELAY_CHANNEL_ID:
            await message.channel.send("(message arrived empty — Message Content intent is OFF "
                                       "in the Developer Portal, enable it and restart me)")
        return
    if message.channel.id == RELAY_CHANNEL_ID:
        if agent_chat.heartbeat_fresh(agent_chat.HEARTBEAT,
                                      datetime.datetime.now().timestamp()):
            # live bridge: the watch session drains this inbox and answers here
            # ponytail: append-only inbox, ~zero chance of lost line at this cadence;
            # upgrade path is a locked queue file or SQLite
            inbox = config.ROOT / ".superpowers" / "chat_inbox.md"
            inbox.parent.mkdir(exist_ok=True)
            with open(inbox, "a", encoding="utf-8") as f:
                f.write(f"MSG {datetime.datetime.now():%Y-%m-%d %H:%M} | {message.content[:1000]}\n")
            await message.reply("delivered to the Hipomaid session - answer lands here")
        else:
            # watch session gone: resume the pinned session headlessly
            await agent_chat.relay_fallback(message)
        return
    binding = next((b for b in agent_chat.load_bindings()
                    if b.get("channel_id") == message.channel.id), None)
    if binding:
        await agent_chat.spawn_reply(message, binding)

# features imports LAST: they do `from ..discord.bot import bot, ...`, which only
# resolves once every name above exists (partial-init constraint — do not hoist)
from ..features import agent_chat  # noqa: E402
from ..features import rohan  # noqa: E402

bot.tree.add_command(rohan.rohan_group)  # exactly once

def run():
    bot.run(config.DISCORD_TOKEN())
