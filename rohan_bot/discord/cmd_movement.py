import discord
from discord import app_commands

from .. import config
from .. import db
from .. import session
from .bot import bot, run_for_devices

def _route_choices(current):
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_routes(conn) if current.lower() in x["name"]][:25]

def _device_choices(current):
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_devices(conn) if current.lower() in x["name"]][:25]

@bot.tree.command(name="goto", description="Walk a device's character along a recorded route")
async def goto_cmd(interaction: discord.Interaction, place: str, device: str = None):
    await run_for_devices(bot, interaction, session.do_goto, device)

@goto_cmd.autocomplete("place")
async def goto_place_choices(interaction: discord.Interaction, current: str):
    return _route_choices(current)

@goto_cmd.autocomplete("device")
async def goto_device_choices(interaction: discord.Interaction, current: str):
    return _device_choices(current)

@bot.tree.command(name="routes", description="List recorded goto routes")
async def routes_cmd(interaction: discord.Interaction):
    conn = db.init(config.DB_PATH)
    names = ", ".join(x["name"] for x in db.list_routes(conn))
    await interaction.response.send_message(names or "no routes recorded — use tools/record_route.py")
