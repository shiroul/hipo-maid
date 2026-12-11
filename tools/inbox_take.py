"""Atomically take pending /chat lines out of the inbox for the watch session.

Run `python tools/inbox_take.py` at each watch tick. Prints pending lines:
    MSG <ts> | <text>
If a previous batch was taken but not finished (crash mid-turn), it is
reprinted first so nothing is lost.
"""
from pathlib import Path

ROOT = Path(__file__).parent.parent
INBOX = ROOT / ".superpowers" / "chat_inbox.md"
WORK = ROOT / ".superpowers" / "chat_inbox.working"

if WORK.exists():
    print(WORK.read_text(encoding="utf-8"), end="")  # unfinished batch
elif INBOX.exists():
    text = INBOX.read_text(encoding="utf-8")
    if text.strip():
        WORK.write_text(text, encoding="utf-8")
        INBOX.write_text("", encoding="utf-8")
        print(text, end="")
