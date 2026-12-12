import discord

from .. import config
from .. import db
from .bot import bot, owner_only

@bot.tree.command(name="add_account", description="Owner: store game credentials and bind devices")
async def add_account_cmd(interaction: discord.Interaction, username: str, password: str,
                          character_name: str = "",
                          device: str = None):
    # design said repeatable device param; this discord.py build has no
    # repeatable-option support, so it's one comma-separated string instead
    if not owner_only(interaction):
        await interaction.response.send_message(
            "/add_account is owner-only - it stores game credentials.", ephemeral=True)
        return
    conn = db.init(config.DB_PATH)
    names = [d.strip() for d in (device or "").split(",") if d.strip()]
    unknown = [n for n in names if db.get_device(conn, n) is None]
    if unknown:
        await interaction.response.send_message(
            f"unknown device(s): {', '.join(unknown)} - run /devices first", ephemeral=True)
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
