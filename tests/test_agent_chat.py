import os
import time

from rohan_bot.features.agent_chat import heartbeat_fresh, parse_glm_usage

def test_heartbeat_fresh_gate(tmp_path):
    p = tmp_path / "session_heartbeat"
    p.write_text("sid", encoding="utf-8")
    now = time.time()
    os.utime(p, (now - 10, now - 10))  # fresh: within the 30s threshold
    assert heartbeat_fresh(p, now)
    os.utime(p, (now - 60, now - 60))  # stale: beyond threshold
    assert not heartbeat_fresh(p, now)
    assert not heartbeat_fresh(tmp_path / "absent", now)  # missing file = stale

def test_parse_glm_usage():
    payload = {"apiKey": "secret", "usage": 12, "remaining": 34, "other": "x"}
    out = parse_glm_usage(payload)
    assert out == "usage: 12\nremaining: 34"
    assert "secret" not in out  # key-like fields never surface
    assert parse_glm_usage({"other": 1}) == '{"other": 1}'  # fallback: trimmed raw
