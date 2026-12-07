import subprocess
import pytest
import adb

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
    seen = make_seer(monkeypatch)
    adb.Adb("SER1").start_app("com.valthera.rohan")
    assert seen["argv"] == ["adb", "-s", "SER1", "shell", "monkey",
                            "-p", "com.valthera.rohan",
                            "-c", "android.intent.category.LAUNCHER", "1"]

def test_stop_app_argv(monkeypatch):
    seen = make_seer(monkeypatch)
    adb.Adb("SER1").stop_app("com.valthera.rohan")
    assert seen["argv"] == ["adb", "-s", "SER1", "shell", "am",
                            "force-stop", "com.valthera.rohan"]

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
