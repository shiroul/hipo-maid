"""Rohan game feature — the /rohan slash-command group.

Subcommands lifted unchanged from the old flat commands; autocomplete and
owner_only gates preserved.
"""
import asyncio

import discord
from discord import app_commands

from .. import adb
from .. import config
from .. import db
from .. import session
from ..discord.bot import bot, owner_only, run_for_devices

rohan_group = app_commands.Group(
    name="rohan", description="Rohan game automation: devices, accounts, login, routes")

def _device_choices(current):
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_devices(conn) if current.lower() in x["name"]][:25]

def _route_choices(current):
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_routes(conn) if current.lower() in x["name"]][:25]

@rohan_group.command(name="devices", description="List registered devices")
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

@rohan_group.command(name="rename", description="Rename a device (keeps serial and account binding)")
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

@rohan_group.command(name="add_account", description="Owner: store game credentials and bind devices")
async def add_account_cmd(interaction: discord.Interaction, username: str, password: str,
                          character_name: str = "",
                          device: str = None):
    # design said repeatable device param; this discord.py build has no
    # repeatable-option support, so it's one comma-separated string instead
    if not owner_only(interaction):
        await interaction.response.send_message(
            "/rohan add_account is owner-only - it stores game credentials.", ephemeral=True)
        return
    conn = db.init(config.DB_PATH)
    names = [d.strip() for d in (device or "").split(",") if d.strip()]
    unknown = [n for n in names if db.get_device(conn, n) is None]
    if unknown:
        await interaction.response.send_message(
            f"unknown device(s): {', '.join(unknown)} - run /rohan devices first", ephemeral=True)
        return
    existing = conn.execute("SELECT id FROM accounts WHERE username=?", (username,)).fetchone()
    db.upsert_account(conn, username, password, character_name)
    aid = conn.execute("SELECT id FROM accounts WHERE username=?", (username,)).fetchone()["id"]
    for n in names:
        db.bind_device(conn, n, aid)
    verb = "updated existing" if existing else "created"
    bound = f", bound to {', '.join(names)}" if names else ", unbound"
    await interaction.response.send_message(
        f"{verb} account {username} (character {character_name or '-'}){bound}")

APK_PATH = config.ROOT / "apk" / "ValtheraClient1.apk"

def _force_install(dev, name):
    dev.uninstall(session.GAME_PKG)
    out = dev.install(str(APK_PATH))
    if not dev.is_installed(session.GAME_PKG):
        return f"{name}: FAILED - not installed after reinstall ({out.strip()})"
    return f"{name}: reinstalled + verified"

class ReinstallView(discord.ui.View):
    def __init__(self, invoker_id, name, serial):
        super().__init__(timeout=180)
        self.invoker_id = invoker_id
        self.name = name
        self.serial = serial
        self.message = None  # retained WebhookMessage for the final edit

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message(
                "only the command invoker can press these", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        if self.message:  # strip expired buttons
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"{self.name}: cancelled", view=None)
        self.stop()

    @discord.ui.button(label="Reinstall", style=discord.ButtonStyle.danger)
    async def reinstall(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"{self.name}: reinstalling...", view=None)
        dev = adb.Adb(self.serial)
        try:
            line = await asyncio.to_thread(_force_install, dev, self.name)
        except adb.AdbError as e:
            line = f"{self.name}: reinstall failed ({e})"
        await self.message.edit(content=line, view=None)
        self.stop()

@rohan_group.command(name="install", description="Install the game APK (or all devices)")
async def install_cmd(interaction: discord.Interaction, device: str = None):
    await interaction.response.defer()
    conn = db.init(config.DB_PATH)
    if device and db.get_device(conn, device) is None:
        await interaction.followup.send(
            f"unknown device {device} - run /rohan devices first", ephemeral=True)
        return
    names = [device] if device else [x["name"] for x in db.list_devices(conn)]
    if not names:
        await interaction.followup.send("no devices registered in DB")
        return
    parts = []
    for name in names:
        d = db.get_device(conn, name)
        lock = bot.locks.setdefault(d["serial"], asyncio.Lock())
        async with lock:
            dev = adb.Adb(d["serial"])
            try:
                installed = await asyncio.to_thread(dev.is_installed, session.GAME_PKG)
            except adb.AdbError as e:
                parts.append(f"{name}: not reachable ({e})")
                continue
            if installed and device is None:
                parts.append(f"{name}: skipped - already installed, "
                             "run /rohan install <device> and pick Reinstall to force")
                continue
            if installed:
                view = ReinstallView(interaction.user.id, name, d["serial"])
                view.message = await interaction.followup.send(
                    f"Apps already exist on {name} — cancel install or reinstall "
                    "(uninstall + install)?", view=view)
                continue
            try:
                out = await asyncio.to_thread(dev.install, str(APK_PATH))
                ok = await asyncio.to_thread(dev.is_installed, session.GAME_PKG)
            except adb.AdbError as e:
                parts.append(f"{name}: install failed ({e})")
                continue
            parts.append(f"{name}: installed + verified" if ok
                         else f"{name}: FAILED - not installed after install ({out.strip()})")
    if parts:
        await interaction.followup.send("\n".join(parts))

@install_cmd.autocomplete("device")
async def install_device_choices(interaction: discord.Interaction, current: str):
    return _device_choices(current)

@rohan_group.command(name="login", description="Log a device (or all) into the game")
async def login_cmd(interaction: discord.Interaction, device: str = None):
    await run_for_devices(bot, interaction, session.do_login, device)

@login_cmd.autocomplete("device")
async def login_device_choices(interaction: discord.Interaction, current: str):
    return _device_choices(current)

@rohan_group.command(name="status", description="Screenshot + detected state (no login)")
async def status_cmd(interaction: discord.Interaction, device: str = None):
    await run_for_devices(bot, interaction, session.do_status, device)

@status_cmd.autocomplete("device")
async def status_device_choices(interaction: discord.Interaction, current: str):
    return _device_choices(current)

@rohan_group.command(name="goto", description="Walk a device's character along a recorded route")
async def goto_cmd(interaction: discord.Interaction, place: str, device: str = None):
    await run_for_devices(bot, interaction, session.do_goto, device)

@goto_cmd.autocomplete("place")
async def goto_place_choices(interaction: discord.Interaction, current: str):
    return _route_choices(current)

@goto_cmd.autocomplete("device")
async def goto_device_choices(interaction: discord.Interaction, current: str):
    return _device_choices(current)

@rohan_group.command(name="routes", description="List recorded goto routes")
async def routes_cmd(interaction: discord.Interaction):
    conn = db.init(config.DB_PATH)
    names = ", ".join(x["name"] for x in db.list_routes(conn))
    await interaction.response.send_message(names or "no routes recorded — use tools/record_route.py")
