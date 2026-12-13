import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.discord_context import recent_for_channel

LOG = """## 2026-12-13 10:00 x #rohan-bot
**asked:** ping1
**replied:** pong1

## 2026-12-13 11:00 x #generate-image
**asked:** img
**replied:** img done

## 2026-12-13 12:00 x #rohan-bot
**asked:** ping2
**replied:** pong2

"""

def test_filter_and_newest_first_cutoff():
    out = recent_for_channel(LOG, "rohan-bot", max_entries=1)
    assert "ping1" not in out and "ping2" in out and "img" not in out
    out_all = recent_for_channel(LOG, "rohan-bot")
    assert "ping1" in out_all and "ping2" in out_all
    assert "img" not in out_all  # other channels' entries must not leak in
    assert out_all.index("ping1") < out_all.index("ping2")  # oldest first

def test_no_match_and_empty():
    assert recent_for_channel(LOG, "missing-channel") == ""
    assert recent_for_channel("", "rohan-bot") == ""
    assert recent_for_channel("plain text, no entries", "rohan-bot") == ""
