import os
import time

from rohan_bot.features.agent_chat import (heartbeat_fresh, parse_glm_usage,
                                           routes_to_live)

def test_heartbeat_fresh_gate(tmp_path):
    p = tmp_path / "session_heartbeat"
    p.write_text("sid", encoding="utf-8")
    now = time.time()
    os.utime(p, (now - 10, now - 10))  # fresh: within the 30s threshold
    assert heartbeat_fresh(p, now)
    os.utime(p, (now - 60, now - 60))  # stale: beyond threshold
    assert not heartbeat_fresh(p, now)
    assert not heartbeat_fresh(tmp_path / "absent", now)  # missing file = stale

def test_routes_to_live_uses_dir_heartbeat(tmp_path):
    # fresh heartbeat under <dir>/.superpowers -> live route
    hb = tmp_path / ".superpowers" / "session_heartbeat"
    hb.parent.mkdir()
    hb.write_text("sid", encoding="utf-8")
    now = time.time()
    os.utime(hb, (now - 5, now - 5))
    assert routes_to_live(tmp_path, now) is True
    os.utime(hb, (now - 120, now - 120))
    assert routes_to_live(tmp_path, now) is False
    assert routes_to_live(tmp_path / "missing", now) is False

def test_parse_glm_usage():
    import datetime
    soon = (datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(hours=5)).isoformat().replace("+00:00", "Z")
    payload = {
        "plan": "Pro",
        "quotas": {
            "Session (5h)": {"used": 3, "total": 100, "remaining": 97,
                             "remainingPercentage": 97, "resetAt": soon},
            "Past": {"used": 1, "total": 10, "remaining": 9,
                     "remainingPercentage": 90, "resetAt": "2020-01-01T00:00:00Z"},
            "Broken": {"broken": True},  # malformed window -> raw fallback line
        },
    }
    out = parse_glm_usage(payload)
    assert out.startswith("plan: Pro\nSession (5h): 3/100 used, 97% left, 4h 59m left\n")
    assert "Past: 1/10 used, 90% left, 0h 0m left" in out
    assert 'Broken:' in out
    assert parse_glm_usage({"unexpected": 1}) == '{"unexpected": 1}'  # trimmed raw
