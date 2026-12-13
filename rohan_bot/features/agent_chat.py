"""Agent-chat core — bindings.json store + headless claude spawn.

Non-relay bound channels: owner message → spawn `claude -p` in the bound
directory (resuming its newest session) → reply in-channel. #rohan-bot uses
the same machinery only as a fallback when the live session's heartbeat
(.superpowers/session_heartbeat, kept fresh by tools/inbox_watch.py) is stale.
"""
import asyncio
import datetime
import json
import os
import re
import sqlite3
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

import discord

from .. import config
from ..discord.bot import bot, owner_only

CLAUDE_FLAGS = ["--allowedTools", "Bash Read Edit Write Glob Grep TodoWrite",
                "--max-turns", "30"]
HEARTBEAT = config.ROOT / ".superpowers" / "session_heartbeat"

def load_bindings():
    # reread per message (terminal edits it live); malformed file = no bindings
    try:
        with open(config.ROOT / "bindings.json", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return []

def heartbeat_fresh(path, now, threshold=30):
    """True when the heartbeat file's mtime is within threshold seconds of now."""
    try:
        return now - path.stat().st_mtime < threshold
    except OSError:  # missing file = stale = fallback
        return False

def _newest_session_id(path):
    """Stem of the newest .jsonl under ~/.claude/projects/<sanitized(path)>/, or None."""
    sanitized = re.sub(r"[^A-Za-z0-9]", "-", path)  # Claude Code's own project layout
    newest = max((Path.home() / ".claude" / "projects" / sanitized).glob("*.jsonl"),
                 key=lambda p: p.stat().st_mtime, default=None)
    return newest.stem if newest else None

def _spawn_claude(prompt: str, path: str, resume=None, model=None) -> str:
    if resume is None:  # default: resume the path's newest session
        sid = _newest_session_id(path)
        resume = ["--resume", sid] if sid else []
    argv = ["claude", "-p", prompt[:4000], *resume]
    if model:  # pin: resume-tag rejection applies to fresh spawns too (2026-12-12)
        argv += ["--model", model]
    argv += CLAUDE_FLAGS
    p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=path, timeout=600)
    return (p.stdout or "").strip() or (p.stderr or "").strip() or "(no output)"

async def _spawn_and_reply(message: discord.Message, path, name, resume=None, model=None,
                           prompt=None):
    """Spawn claude, chunk the reply, log the exchange — per-channel busy lock."""
    lock = bot.channel_locks.setdefault(message.channel.id, asyncio.Lock())
    if lock.locked():
        await message.channel.send("busy — one Claude task at a time, try again in a moment")
        return
    try:
        async with lock:
            async with message.channel.typing():
                reply = await asyncio.to_thread(_spawn_claude, prompt or message.content,
                                                path, resume, model)
    except subprocess.TimeoutExpired:
        await message.channel.send("claude timed out after 10 minutes — try a smaller ask")
        return
    full = reply
    while len(reply) > 0:  # Discord caps one message at 2000 chars
        await message.channel.send(reply[:1900])
        reply = reply[1900:].lstrip()
    # ponytail: log for the live session to read at its next turn; open
    # sessions in bound dirs get the tail injected per prompt via the
    # UserPromptSubmit hook (tools/discord_context.py)
    log = config.ROOT / ".superpowers" / "chat_log.md"
    log.parent.mkdir(exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n## {datetime.datetime.now():%Y-%m-%d %H:%M} {name} #{message.channel.name}\n"
                f"**asked:** {message.content[:500]}\n\n**replied:** {full[:500]}\n")

def routes_to_live(path, now, threshold=30) -> bool:
    """True when a live session holds this directory (its heartbeat is fresh)."""
    return heartbeat_fresh(Path(path) / ".superpowers" / "session_heartbeat",
                           now, threshold)

async def spawn_reply(message: discord.Message, binding: dict):
    """Route a bound-channel message: live session in that dir -> its inbox;
    else spawn claude headlessly (chunk the reply, log the exchange)."""
    path = binding.get("path", "")
    name = binding.get("name") or "project"
    if not path or not Path(path).exists():
        await message.channel.send(
            f"{name}: bound directory not found on disk - fix bindings.json in the terminal")
        return
    if routes_to_live(path, datetime.datetime.now().timestamp()):
        inbox = Path(path) / ".superpowers" / "chat_inbox.md"
        inbox.parent.mkdir(exist_ok=True)
        with open(inbox, "a", encoding="utf-8") as f:
            f.write(f"MSG {datetime.datetime.now():%Y-%m-%d %H:%M} | {message.content[:1000]}\n")
        await message.reply("delivered to the live session - answer lands here")
        return
    model = os.getenv("CLAUDE_MODEL", "glm/glm-5.3-flash")
    await _spawn_and_reply(message, path, name, model=model)

# the 14:45 2026-12-13 incident: a fallback spawn read the session file (and the
# live session's memory habits) and impersonated it — claimed fake acks, re-armed
# a watcher that hijacked the heartbeat gate. This marker is the guard.
FALLBACK_MARK = ("[headless fallback - the live terminal session is OFFLINE; you resumed "
                 "its file. Answer normally, but never claim the message reached a live "
                 "session or terminal, never invent acknowledgements, and do NOT launch "
                 "watchers or drain inboxes - that hijacks the live bridge's gate]\n")

async def relay_fallback(message: discord.Message):
    """#rohan-bot when the live session is down: resume the pinned session headlessly."""
    sid = None
    try:
        sid = HEARTBEAT.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    if not sid:  # unparsable/absent → newest-mtime fallback-of-fallback
        sid = _newest_session_id(str(config.ROOT))
    resume = ["--resume", sid] if sid else []  # no id at all → fresh spawn
    model = os.getenv("CLAUDE_MODEL", "glm/glm-5.3-flash") if sid else None
    await message.reply("live session offline - headless fallback answering "
                        "(resumes this session's file; not the live terminal)")
    await _spawn_and_reply(message, str(config.ROOT), "rohan-bot", resume, model,
                           prompt=FALLBACK_MARK + message.content)

ROUTER_BASE = "http://127.0.0.1:20128"
QUOTA_FAIL = "quota fetch failed - check 9router dashboard or z.ai/model-api"

class QuotaError(Exception):
    """/limit failure carrier — deliberately detail-free (key-leak audit)."""

def fetch_glm_usage():
    """9router dashboard login -> GLM usage API. Sync; run via to_thread.

    Dashboard password comes from .env (DASHBOARD_PASSWORD) and never appears
    in any output; every failure raises bare QuotaError — no exception text
    attached (it would reach Discord).
    """
    try:
        password = os.environ["DASHBOARD_PASSWORD"]
        req = urllib.request.Request(
            ROUTER_BASE + "/api/auth/login",
            data=json.dumps({"password": password}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            cookie = r.headers.get("Set-Cookie", "").split(";")[0]
        if not cookie:
            raise QuotaError
        db = Path(os.environ["APPDATA"]) / "9router" / "db" / "data.sqlite"
        conn = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT id FROM providerConnections WHERE provider='glm'").fetchone()
        finally:
            conn.close()
        if not row:
            raise QuotaError  # no glm row in the router db
        req = urllib.request.Request(
            f"{ROUTER_BASE}/api/usage/{row[0]}", headers={"Cookie": cookie})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))
    except (sqlite3.Error, urllib.error.URLError, OSError, TimeoutError,
            ValueError, KeyError):
        raise QuotaError

def parse_glm_usage(payload) -> str:
    """quotas dict -> per-window lines: 'used/total, X% left, resets <ts>'."""
    if not isinstance(payload, dict):
        return str(payload)[:1500]
    plan = payload.get("plan", "")
    lines = [f"plan: {plan}"] if plan else []
    for window, q in (payload.get("quotas") or {}).items():
        try:
            reset = datetime.datetime.fromisoformat(
                str(q["resetAt"]).replace("Z", "+00:00"))
            mins = max(0, int((reset - datetime.datetime.now(datetime.timezone.utc)
                               ).total_seconds() // 60))
            left = f"{mins // 60}h {mins % 60}m left"
        except (KeyError, TypeError, ValueError):
            lines.append(f"{window}: {json.dumps(q)[:200]}")
            continue
        lines.append(f"{window}: {q['used']}/{q['total']} used, "
                     f"{q['remainingPercentage']}% left, {left}")
    return ("\n".join(lines) if lines else json.dumps(payload))[:1500]

@bot.tree.command(name="limit", description="GLM coding-plan quota (via 9router)")
async def limit_cmd(interaction: discord.Interaction):
    if not owner_only(interaction):
        await interaction.response.send_message(
            "/limit is owner-only - it reads the 9router dashboard API.",
            ephemeral=True)
        return
    await interaction.response.defer()
    try:
        fetch = await asyncio.to_thread(fetch_glm_usage)
    except QuotaError:
        await interaction.followup.send(QUOTA_FAIL, ephemeral=True)
        return
    await interaction.followup.send(parse_glm_usage(fetch), ephemeral=True)
