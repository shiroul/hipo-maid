import os
import time

from rohan_bot.features.agent_chat import heartbeat_fresh

def test_heartbeat_fresh_gate(tmp_path):
    p = tmp_path / "session_heartbeat"
    p.write_text("sid", encoding="utf-8")
    now = time.time()
    os.utime(p, (now - 10, now - 10))  # fresh: within the 30s threshold
    assert heartbeat_fresh(p, now)
    os.utime(p, (now - 60, now - 60))  # stale: beyond threshold
    assert not heartbeat_fresh(p, now)
    assert not heartbeat_fresh(tmp_path / "absent", now)  # missing file = stale
