import subprocess
import pytest
from rohan_bot import adb

def fake_run(result_out="", returncode=0):
    def _run(argv, capture_output=True, timeout=None, **kw):
        return subprocess.CompletedProcess(argv, returncode, stdout=result_out.encode(), stderr=b"")
    return _run

def make_seer(monkeypatch):
    seen = {}
    def _run(argv, **kw):
        seen["argv"] = argv
        return subprocess.CompletedProcess(argv, 0, stdout=b"", stderr=b"")
    monkeypatch.setattr(adb.subprocess, "run", _run)
    return seen

def test_tap_argv(monkeypatch):
    seen = make_seer(monkeypatch)
    adb.Adb("SER1").tap(10, 20)
    assert seen["argv"] == ["adb", "-s", "SER1", "shell", "input", "tap", "10", "20"]

def test_text_argv(monkeypatch):
    seen = make_seer(monkeypatch)
    adb.Adb("SER1").text("hi")
    assert seen["argv"] == ["adb", "-s", "SER1", "shell", "input", "text", "hi"]

def test_start_app_argv(monkeypatch):
    calls = []
    def _run(argv, **kw):
        calls.append(argv)
        out = b"com.valthera.rohan/.MainActivity\n" if "resolve-activity" in argv else b"Starting: Intent\n"
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr=b"")
    monkeypatch.setattr(adb.subprocess, "run", _run)
    adb.Adb("SER1").start_app("com.valthera.rohan")
    assert ["adb", "-s", "SER1", "shell", "am", "start", "-n",
            "com.valthera.rohan/.MainActivity"] in calls

def test_stop_app_argv(monkeypatch):
    seen = make_seer(monkeypatch)
    adb.Adb("SER1").stop_app("com.valthera.rohan")
    assert seen["argv"] == ["adb", "-s", "SER1", "shell", "am",
                            "force-stop", "com.valthera.rohan"]

def test_uninstall_argv(monkeypatch):
    seen = make_seer(monkeypatch)
    adb.Adb("SER1").uninstall("com.valthera.rohan")
    assert seen["argv"] == ["adb", "-s", "SER1", "uninstall", "com.valthera.rohan"]

def test_swipe_argv(monkeypatch):
    seen = make_seer(monkeypatch)
    adb.Adb("SER1").swipe(100, 200, 300, 400, 2000)
    assert seen["argv"] == ["adb", "-s", "SER1", "shell", "input", "swipe",
                            "100", "200", "300", "400", "2000"]

def test_is_installed(monkeypatch):
    monkeypatch.setattr(adb.subprocess, "run",
                        fake_run("package:com.valthera.rohan\npackage:com.other"))
    assert adb.Adb("SER1").is_installed("com.valthera.rohan") is True
    assert adb.Adb("SER1").is_installed("com.missing") is False

def test_list_devices(monkeypatch):
    out = "* daemon not running\nList of devices attached\nSER1\tdevice\nSER2\tunauthorized\n\n"
    monkeypatch.setattr(adb.subprocess, "run", fake_run(out))
    assert adb.list_devices() == ["SER1"]

def test_error_on_nonzero(monkeypatch):
    monkeypatch.setattr(adb.subprocess, "run", fake_run("err", returncode=1))
    with pytest.raises(adb.AdbError):
        adb.Adb("SER1").tap(0, 0)

def test_text_rejects_spaces():
    with pytest.raises(adb.AdbError):
        adb.Adb("SER1").text("has space")

def test_recent_cmds_logs_mutating_only(monkeypatch):
    monkeypatch.setattr(adb.subprocess, "run", fake_run("ok"))
    d = adb.Adb("SER9")
    d.tap(10, 20)
    d.screencap = lambda: None  # read ops must not log
    d.is_installed("com.x")
    d.swipe(1, 2, 3, 4, 500)
    cmds = adb.recent_cmds("SER9")
    assert len(cmds) == 2
    assert "input tap 10 20" in cmds[0]
    assert "input swipe" in cmds[1]

def test_recent_cmds_unknown_serial_empty():
    assert adb.recent_cmds("NOPE") == []

def make_wake_seer(monkeypatch, wakefulness):
    calls = []
    def _run(argv, **kw):
        calls.append(argv)
        out = b"mWakefulness=%s" % wakefulness.encode() if "dumpsys" in argv else b""
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr=b"")
    monkeypatch.setattr(adb.subprocess, "run", _run)
    return calls

def test_wake_taps_when_screen_off(monkeypatch):
    calls = make_wake_seer(monkeypatch, "Asleep")
    adb.Adb("SER1").wake()
    assert ["adb", "-s", "SER1", "shell", "svc", "power", "stayon", "usb"] in calls
    assert ["adb", "-s", "SER1", "shell", "input", "keyevent", "224"] in calls
    assert ["adb", "-s", "SER1", "shell", "input", "tap", "720", "360"] in calls

def test_wake_does_not_tap_when_screen_on(monkeypatch):
    calls = make_wake_seer(monkeypatch, "Awake")
    adb.Adb("SER1").wake()
    assert ["adb", "-s", "SER1", "shell", "svc", "power", "stayon", "usb"] in calls
    assert not any("keyevent" in c for c in calls), "no keyevent when already awake"
    assert not any("tap" in " ".join(c) for c in calls), "no blind tap into the game world"

def make_policy_seer(monkeypatch, wakefulness, policy):
    calls = []
    def _run(argv, **kw):
        calls.append(argv)
        if "policy" in argv:
            out = policy.encode()
        elif "power" in argv:
            out = b"mWakefulness=%s" % wakefulness.encode()
        else:
            out = b""
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr=b"")
    monkeypatch.setattr(adb.subprocess, "run", _run)
    return calls

def test_wake_dismisses_nonsecure_keyguard(monkeypatch):
    # fresh-setup phones sit on a (non-secure) lock screen; the game launches
    # behind it and every screencap shows the clock
    calls = make_policy_seer(monkeypatch, "Awake", "  showing=true\n")
    adb.Adb("SER1").wake()
    assert ["adb", "-s", "SER1", "shell", "input", "keyevent", "82"] in calls

def test_wake_skips_keyguard_dismiss_when_unlocked(monkeypatch):
    calls = make_policy_seer(monkeypatch, "Awake", "  showing=false\n")
    adb.Adb("SER1").wake()
    assert not any("keyevent" in c for c in calls)

def test_missing_adb_binary_raises_adberror(monkeypatch):
    def _run(argv, **kw):
        raise FileNotFoundError(2, "adb not found")
    monkeypatch.setattr(adb.subprocess, "run", _run)
    with pytest.raises(adb.AdbError):
        adb.Adb("SER1").tap(1, 2)

def test_screencap_decodes_png(monkeypatch):
    import cv2
    import numpy as np
    sample = np.full((720, 1600, 3), 127, dtype=np.uint8)
    ok, buf = cv2.imencode(".png", sample)
    assert ok
    monkeypatch.setattr(adb.subprocess, "run", fake_run_bytes(buf.tobytes()))
    img = adb.Adb("SER1").screencap()
    assert img.shape == (720, 1600, 3)

def test_screencap_rotates_portrait(monkeypatch):
    # home screen portrait (game closed) captures 720x1600 — normalize to landscape
    import cv2
    import numpy as np
    sample = np.full((1600, 720, 3), 127, dtype=np.uint8)
    ok, buf = cv2.imencode(".png", sample)
    assert ok
    monkeypatch.setattr(adb.subprocess, "run", fake_run_bytes(buf.tobytes()))
    img = adb.Adb("SER1").screencap()
    assert img.shape == (720, 1600, 3)

def fake_run_bytes(raw):
    def _run(argv, **kw):
        return subprocess.CompletedProcess(argv, 0, stdout=raw, stderr=b"")
    return _run
