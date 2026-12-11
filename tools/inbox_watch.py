"""Inbox watcher for the live session: exits (re-invoking the session) when a
/chat message lands, or after --max-hours to guarantee periodic re-arm.

Polls the local file every 2s — no tokens, no API calls. Started as a
background task by the watch session; its exit IS the wake signal.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
INBOX = ROOT / ".superpowers" / "chat_inbox.md"

max_hours = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
deadline = time.time() + max_hours * 3600
baseline = INBOX.stat().st_size if INBOX.exists() else 0

while time.time() < deadline:
    size = INBOX.stat().st_size if INBOX.exists() else 0
    if size > baseline:
        sys.exit(0)  # new message waiting
    time.sleep(2)
