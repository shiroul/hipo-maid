import discord
from discord import app_commands

from .. import config
from .. import db
from .. import session
from .bot import bot, run_for_devices

def _device_choices(current):
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_devices(conn) if current.lower() in x["name"]][:25]

@bot.tree.command(name="login", description="Log a device (or all) into the game")
async def login_cmd(interaction: discord.Interaction, device: str = None):
    await run_for_devices(bot, interaction, session.do_login, device)

@login_cmd.autocomplete("device")
async def login_device_choices(interaction: discord.Interaction, current: str):
    return _device_choices(current)

@bot.tree.command(name="status", description="Screenshot + detected state (no login)")
async def status_cmd(interaction: discord.Interaction, device: str = None):
    await run_for_devices(bot, interaction, session.do_status, device)

@status_cmd.autocomplete("device")
async def status_device_choices(interaction: discord.Interaction, current: str):
    return _device_choices(current)
