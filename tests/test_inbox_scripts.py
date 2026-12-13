import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.inbox_take import take
from tools.inbox_watch import pending

def test_pending(tmp_path):
    assert pending(tmp_path / "absent") is False
    empty = tmp_path / "inbox.md"
    empty.write_text("", encoding="utf-8")  # the clear-marker state
    assert pending(empty) is False
    empty.write_text("\n", encoding="utf-8")
    assert pending(empty) is False
    empty.write_text("MSG 1 | hello", encoding="utf-8")
    assert pending(empty) is True

def test_take_merges_work_and_inbox(tmp_path):
    work = tmp_path / "working"
    inbox = tmp_path / "inbox.md"
    work.write_text("MSG 1 | old", encoding="utf-8")
    inbox.write_text("MSG 2 | new\n", encoding="utf-8")
    out = take(inbox, work)
    assert out == "MSG 1 | oldMSG 2 | new\n"  # oldest first
    assert work.read_text(encoding="utf-8") == out  # batch unified for recovery
    assert inbox.read_text(encoding="utf-8") == ""  # drained

def test_take_work_only_leaves_work_alone(tmp_path):
    work = tmp_path / "working"
    inbox = tmp_path / "inbox.md"
    work.write_text("MSG 1 | old", encoding="utf-8")
    out = take(inbox, work)
    assert out == "MSG 1 | old"
    assert work.read_text(encoding="utf-8") == "MSG 1 | old"  # driver clears on finish

def test_take_inbox_only_classic(tmp_path):
    work = tmp_path / "working"
    inbox = tmp_path / "inbox.md"
    inbox.write_text("MSG 1 | hi", encoding="utf-8")
    out = take(inbox, work)
    assert out == "MSG 1 | hi"
    assert work.read_text(encoding="utf-8") == "MSG 1 | hi"
    assert inbox.read_text(encoding="utf-8") == ""

def test_take_ignores_whitespace_inbox(tmp_path):
    inbox = tmp_path / "inbox.md"
    inbox.write_text("", encoding="utf-8")
    assert take(inbox, tmp_path / "working") == ""
