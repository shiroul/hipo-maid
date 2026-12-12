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
    payload = {
        "plan": "Pro",
        "quotas": {
            "Session (5h)": {"used": 3, "total": 100, "remaining": 97,
                             "remainingPercentage": 97,
                             "resetAt": "2026-12-12T18:37:43.077Z"},
            "Monthly": {"broken": True},  # malformed window -> raw fallback line
        },
    }
    out = parse_glm_usage(payload)
    assert out == ("plan: Pro\n"
                   "Session (5h): 3/100 used, 97% left, resets 2026-12-12 18:37Z\n"
                   'Monthly: {"broken": true}')
    assert parse_glm_usage({"unexpected": 1}) == '{"unexpected": 1}'  # trimmed raw
