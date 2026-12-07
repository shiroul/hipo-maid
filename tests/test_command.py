import numpy as np

import adb
import db
import login
import main
import screen


class FakeDev:
    def __init__(self, wake_error=None):
        self.wake_error = wake_error
        self.calls = []
    def wake(self):
        if self.wake_error:
            raise self.wake_error
    def start_app(self, pkg):
        self.calls.append(("start_app", pkg))
    def screencap(self):
        return np.full((720, 1600, 3), 127, dtype=np.uint8)

def login_result(ok):
    return login.LoginResult(ok, screen.ScreenState.IN_GAME if ok else screen.ScreenState.LOADING,
                             "in game" if ok else "login stuck at LOADING")

def seed(tmp_path):
    conn = db.init(tmp_path / "t.db")
    aid = db.upsert_account(conn, "u", "p", "Hipotenusa")
    db.upsert_device(conn, "test1", "SER1")
    db.bind_device(conn, "test1", aid)
    return conn

def test_unknown_device(tmp_path):
    conn = seed(tmp_path)
    msg, shot = main.handle_login("ghost", conn)
    assert "ghost" in msg and shot is None

def test_device_not_connected(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    monkeypatch.setattr(main.adb, "list_devices", lambda: [])
    msg, shot = main.handle_login("test1", conn)
    assert "not connected" in msg and shot is None

def test_success_reply(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    holder = {}
    monkeypatch.setattr(main.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(main.adb, "Adb", lambda serial: holder.setdefault("dev", FakeDev()))
    monkeypatch.setattr(main.login, "run", lambda dev, u, p, **kw: login_result(True))
    msg, shot = main.handle_login("test1", conn)
    assert "in game" in msg.lower() and shot is not None and shot[:4] == b"\x89PNG"
    assert ("start_app", "com.valthera.rohan") in holder["dev"].calls

def test_login_failure_reply(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    monkeypatch.setattr(main.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(main.adb, "Adb", lambda serial: FakeDev())
    monkeypatch.setattr(main.login, "run", lambda dev, u, p, **kw: login_result(False))
    msg, shot = main.handle_login("test1", conn)
    assert "stuck" in msg.lower() and shot is not None

def test_adb_error_reply(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    monkeypatch.setattr(main.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(main.adb, "Adb",
                        lambda serial: FakeDev(wake_error=adb.AdbError("device dropped")))
    msg, shot = main.handle_login("test1", conn)
    assert "adb error" in msg.lower() and shot is None
