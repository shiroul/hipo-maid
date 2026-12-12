"""Inbox watcher for the live session: exits (re-invoking the session) when a
/chat message lands, or after --max-hours to guarantee periodic re-arm.

Polls the local file every 2s — no tokens, no API calls. Started as a
background task by the watch session; its exit IS the wake signal. Each poll
also rewrites .superpowers/session_heartbeat (content = this session's id) —
a stale/absent heartbeat is the bot's signal to fall back to headless spawns.
"""
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
INBOX = ROOT / ".superpowers" / "chat_inbox.md"
HEARTBEAT = ROOT / ".superpowers" / "session_heartbeat"

max_hours = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
deadline = time.time() + max_hours * 3600
baseline = INBOX.stat().st_size if INBOX.exists() else 0

# newest jsonl = this session (definitionally newest at launch moment)
sanitized = re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))  # Claude Code's own project layout
newest = max((Path.home() / ".claude" / "projects" / sanitized).glob("*.jsonl"),
             key=lambda p: p.stat().st_mtime, default=None)
sid = newest.stem if newest else None

while time.time() < deadline:
    if sid:
        HEARTBEAT.write_text(sid, encoding="utf-8")  # rewrite IS the heartbeat
    size = INBOX.stat().st_size if INBOX.exists() else 0
    if size > baseline:
        sys.exit(0)  # new message waiting
    time.sleep(2)
