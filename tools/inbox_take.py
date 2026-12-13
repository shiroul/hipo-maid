"""Atomically take pending /chat lines out of the inbox for the watch session.

Run `python tools/inbox_take.py` at each watch tick. Prints pending lines:
    MSG <ts> | <text>
If a previous batch was taken but not finished (crash mid-turn), it is
merged with whatever landed since (oldest first) so nothing is lost and
new messages are never starved behind an old batch.

Run from a bound directory (or pass --root) to watch that directory.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent  # default; main() prefers --root/cwd

def take(inbox: Path, work: Path) -> str:
    """Return pending text (unfinished batch + new lines, oldest first).
    New lines are merged into the working batch; inbox is cleared."""
    parts = []
    if work.exists():
        parts.append(work.read_text(encoding="utf-8"))
    if inbox.exists():
        inbox_text = inbox.read_text(encoding="utf-8")
        if inbox_text.strip():
            parts.append(inbox_text)
            work.parent.mkdir(parents=True, exist_ok=True)
            work.write_text("".join(parts), encoding="utf-8")
            inbox.write_text("", encoding="utf-8")
    return "".join(parts)

def main():
    root = (Path(sys.argv[sys.argv.index("--root") + 1])
            if "--root" in sys.argv else Path.cwd())
    text = take(root / ".superpowers" / "chat_inbox.md",
                root / ".superpowers" / "chat_inbox.working")
    if text:
        print(text, end="")

if __name__ == "__main__":
    main()
