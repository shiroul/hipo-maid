"""Agent-chat core — bindings.json store + headless claude spawn.

Non-relay bound channels: owner message → spawn `claude -p` in the bound
directory (resuming its newest session) → reply in-channel. #rohan-bot stays
the live bridge and never reaches this module.
"""
import asyncio
import datetime
import json
import re
import subprocess
from pathlib import Path

import discord

from .. import config
from ..discord.bot import bot

CLAUDE_FLAGS = ["--allowedTools", "Bash Read Edit Write Glob Grep TodoWrite",
                "--max-turns", "30"]

def load_bindings():
    # reread per message (terminal edits it live); malformed file = no bindings
    try:
        with open(config.ROOT / "bindings.json", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return []

def _newest_session_id(path):
    """Stem of the newest .jsonl under ~/.claude/projects/<sanitized(path)>/, or None."""
    sanitized = re.sub(r"[^A-Za-z0-9]", "-", path)  # Claude Code's own project layout
    newest = max((Path.home() / ".claude" / "projects" / sanitized).glob("*.jsonl"),
                 key=lambda p: p.stat().st_mtime, default=None)
    return newest.stem if newest else None

def _spawn_claude(prompt: str, path: str) -> str:
    resume = ["--resume", sid] if (sid := _newest_session_id(path)) else []
    p = subprocess.run(
        ["claude", "-p", prompt[:4000], *resume, *CLAUDE_FLAGS],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=path, timeout=600)
    return (p.stdout or "").strip() or (p.stderr or "").strip() or "(no output)"

async def spawn_reply(message: discord.Message, binding: dict):
    """Spawn claude in the binding's directory, chunk the reply, log the exchange."""
    path = binding.get("path", "")
    name = binding.get("name") or "project"
    if not path or not Path(path).exists():
        await message.channel.send(
            f"{name}: bound directory not found on disk - fix bindings.json in the terminal")
        return
    lock = bot.channel_locks.setdefault(message.channel.id, asyncio.Lock())
    if lock.locked():
        await message.channel.send("busy — one Claude task at a time, try again in a moment")
        return
    try:
        async with lock:
            async with message.channel.typing():
                reply = await asyncio.to_thread(_spawn_claude, message.content, path)
    except subprocess.TimeoutExpired:
        await message.channel.send("claude timed out after 10 minutes — try a smaller ask")
        return
    full = reply
    while len(reply) > 0:  # Discord caps one message at 2000 chars
        await message.channel.send(reply[:1900])
        reply = reply[1900:].lstrip()
    # ponytail: log for the live session to read at its next turn; upgrade path
    # is a UserPromptSubmit hook that injects this tail automatically
    log = config.ROOT / ".superpowers" / "chat_log.md"
    log.parent.mkdir(exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n## {datetime.datetime.now():%Y-%m-%d %H:%M} {name} #{message.channel.name}\n"
                f"**asked:** {message.content[:500]}\n\n**replied:** {full[:500]}\n")
