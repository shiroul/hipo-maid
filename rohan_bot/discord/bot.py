import asyncio
import io

import cv2
import discord
from discord import app_commands

from .. import adb
from .. import config
from .. import db
from .. import movement
from .. import login
from .. import screen

GAME_PKG = "com.valthera.rohan"


def _resolve_device(device_name, conn):
    """-> (device_dict | None, error_message | None)"""
    d = db.get_device(conn, device_name)
    if d is None:
        known = ", ".join(x["name"] for x in db.list_devices(conn)) or "none"
        return None, f"unknown device {device_name} (known: {known})"
    if d["serial"] not in adb.list_devices():
        return None, f"{device_name}: device {d['serial']} not connected"
    return d, None


def handle_login(device_name, conn):
    """Log one device in. Returns (message, png_bytes | None). No discord objects."""
    try:
        d, err = _resolve_device(device_name, conn)
        if err:
            return err, None
        dev = adb.Adb(d["serial"])
        dev.wake()
        dev.start_app(GAME_PKG)
        r = login.run(dev, d["username"], d["password"])
        ok, png_bytes = cv2.imencode(".png", dev.screencap())
        tag = "" if r.ok else " — LOGIN FAILED"
        return f"{device_name}: {r.message}{tag}", png_bytes.tobytes()
    except (adb.AdbError, KeyError, cv2.error) as e:
        return f"{device_name}: error: {e}", None


def handle_goto(place, device_name, conn):
    """Move one device's character along a recorded route. Returns (message, png | None)."""
    try:
        d, err = _resolve_device(device_name, conn)
        if err:
            return err, None
        route = db.get_route(conn, place)
        if route is None:
            known = ", ".join(x["name"] for x in db.list_routes(conn)) or "none"
            return f"unknown place {place} (known routes: {known})", None
        dev = adb.Adb(d["serial"])
        dev.wake()
        dev.start_app(GAME_PKG)
        state = screen.detect(dev.screencap())
        if state not in (screen.ScreenState.IN_GAME, screen.ScreenState.WORLD_MAP):
            r = login.run(dev, d["username"], d["password"], detect=screen.detect)
            if not r.ok:
                ok, png_bytes = cv2.imencode(".png", dev.screencap())
                return f"{device_name}: login failed before goto ({r.message})", png_bytes.tobytes()
        r = movement.run_route(dev, route["steps"], config.ROUTES_DIR / place,
                           detect=screen.detect)
        ok, png_bytes = cv2.imencode(".png", dev.screencap())
        tag = "" if r.ok else " — GOTO FAILED"
        return f"{device_name}: {r.message}{tag}", png_bytes.tobytes()
    except (adb.AdbError, KeyError, cv2.error) as e:
        return f"{device_name}: error: {e}", None


class RohanBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.locks = {}

    async def setup_hook(self):
        await self.tree.sync()

bot = RohanBot()

@bot.tree.command(name="login", description="Log a device (or all) into the game")
async def login_cmd(interaction: discord.Interaction, device: str = None):
    await interaction.response.defer()
    conn = db.init(config.DB_PATH)
    names = [device] if device else [x["name"] for x in db.list_devices(conn)]
    if not names:
        await interaction.followup.send("no devices registered in DB")
        return
    parts, files = [], []
    for name in names:
        d = db.get_device(conn, name)
        lock = bot.locks.setdefault(d["serial"], asyncio.Lock())
        async with lock:
            msg, png = await asyncio.to_thread(handle_login, name, conn)
        parts.append(msg)
        if png and len(files) < 10:
            files.append(discord.File(io.BytesIO(png), filename=f"{name}.png"))
    await interaction.followup.send("\n".join(parts), files=files)

@login_cmd.autocomplete("device")
async def device_autocomplete(interaction: discord.Interaction, current: str):
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_devices(conn) if current.lower() in x["name"]][:25]

@bot.tree.command(name="devices", description="List registered devices")
async def devices_cmd(interaction: discord.Interaction):
    conn = db.init(config.DB_PATH)
    live = adb.list_devices()
    lines = [f"{d['name']}: {d['serial']} {'online' if d['serial'] in live else 'OFFLINE'}"
             for d in db.list_devices(conn)]
    await interaction.response.send_message("\n".join(lines) or "no devices registered")

@bot.tree.command(name="goto", description="Walk a device's character along a recorded route")
async def goto_cmd(interaction: discord.Interaction, place: str, device: str = None):
    await interaction.response.defer()
    conn = db.init(config.DB_PATH)
    names = [device] if device else [x["name"] for x in db.list_devices(conn)]
    if not names:
        await interaction.followup.send("no devices registered in DB")
        return
    parts, files = [], []
    for name in names:
        d = db.get_device(conn, name)
        lock = bot.locks.setdefault(d["serial"], asyncio.Lock())
        async with lock:
            msg, png = await asyncio.to_thread(handle_goto, place, name, conn)
        parts.append(msg)
        if png and len(files) < 10:
            files.append(discord.File(io.BytesIO(png), filename=f"{name}.png"))
    await interaction.followup.send("\n".join(parts), files=files)

@goto_cmd.autocomplete("place")
async def place_autocomplete(interaction: discord.Interaction, current: str):
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_routes(conn) if current.lower() in x["name"]][:25]

@goto_cmd.autocomplete("device")
async def goto_device_autocomplete(interaction: discord.Interaction, current: str):
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_devices(conn) if current.lower() in x["name"]][:25]

@bot.tree.command(name="routes", description="List recorded goto routes")
async def routes_cmd(interaction: discord.Interaction):
    conn = db.init(config.DB_PATH)
    names = ", ".join(x["name"] for x in db.list_routes(conn))
    await interaction.response.send_message(names or "no routes recorded — use tools/record_route.py")

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}; adb devices: {adb.list_devices()}")

def run():
    bot.run(config.DISCORD_TOKEN())
