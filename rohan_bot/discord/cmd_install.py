import asyncio

import discord
from discord import app_commands

from .. import adb
from .. import config
from .. import db
from .. import session
from .bot import bot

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

@bot.tree.command(name="install", description="Install the game APK (or all devices)")
async def install_cmd(interaction: discord.Interaction, device: str = None):
    await interaction.response.defer()
    conn = db.init(config.DB_PATH)
    if device and db.get_device(conn, device) is None:
        await interaction.followup.send(
            f"unknown device {device} - run /devices first", ephemeral=True)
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
                             "run /install <device> and pick Reinstall to force")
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
    conn = db.init(config.DB_PATH)
    return [app_commands.Choice(name=x["name"], value=x["name"])
            for x in db.list_devices(conn) if current.lower() in x["name"]][:25]
