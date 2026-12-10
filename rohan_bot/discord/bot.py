import asyncio
import io

import discord
from discord import app_commands

from .. import adb
from .. import config
from .. import db


class RohanBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.locks = {}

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
    lines = [f"{d['name']}: {d['serial']} {'online' if d['serial'] in live else 'OFFLINE'}"
             for d in db.list_devices(conn)]
    await interaction.response.send_message("\n".join(lines) or "no devices registered")

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}; adb devices: {adb.list_devices()}")

def run():
    bot.run(config.DISCORD_TOKEN())
