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

ROOT = Path(__file__).parent.parent  # default; main() prefers --root/cwd

def pending(path: Path) -> bool:
    """True when the inbox holds a message (not just the empty-string clear)."""
    try:
        return bool(path.read_text(encoding="utf-8").strip())
    except OSError:
        return False

def parse_args(args, default_root):
    """(--root DIR, lone arg = hours) -> (root, max_hours). Order-free."""
    root, max_hours = default_root, 1.0
    i = 0
    while i < len(args):
        if args[i] == "--root":
            root = Path(args[i + 1])
            i += 2
        else:
            max_hours = float(args[i])
            i += 1
    return root, max_hours

def main():
    root, max_hours = parse_args(sys.argv[1:], ROOT)
    INBOX = root / ".superpowers" / "chat_inbox.md"
    HEARTBEAT = root / ".superpowers" / "session_heartbeat"
    deadline = time.time() + max_hours * 3600
    # newest jsonl = this session (definitionally newest at launch moment)
    sanitized = re.sub(r"[^A-Za-z0-9]", "-", str(root))  # Claude Code's project layout
    newest = max((Path.home() / ".claude" / "projects" / sanitized).glob("*.jsonl"),
                 key=lambda p: p.stat().st_mtime, default=None)
    sid = newest.stem if newest else None

    if pending(INBOX):
        # baseline race: a message landed between the last drain and this
        # relaunch - the size baseline would hide it forever. Fire now.
        if sid:
            HEARTBEAT.parent.mkdir(parents=True, exist_ok=True)
            HEARTBEAT.write_text(sid, encoding="utf-8")
        sys.exit(0)

    HEARTBEAT.parent.mkdir(parents=True, exist_ok=True)
    baseline = INBOX.stat().st_size if INBOX.exists() else 0
    while time.time() < deadline:
        if sid:
            HEARTBEAT.write_text(sid, encoding="utf-8")  # rewrite IS the heartbeat
        size = INBOX.stat().st_size if INBOX.exists() else 0
        if size > baseline:
            sys.exit(0)  # new message waiting
        time.sleep(2)

if __name__ == "__main__":
    main()
