import numpy as np

from rohan_bot import adb
from rohan_bot import db
from rohan_bot import login
from rohan_bot import movement
from rohan_bot import screen
from rohan_bot import session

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
    def tap(self, x, y):
        self.calls.append(("tap", x, y))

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
    msg, shot = session.do_login("ghost", str(tmp_path / "t.db"))
    assert "ghost" in msg and shot is None

def test_device_not_connected(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    monkeypatch.setattr(session.adb, "list_devices", lambda: [])
    msg, shot = session.do_login("test1", str(tmp_path / "t.db"))
    assert "not connected" in msg and shot is None

def test_login_success(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    holder = {}
    monkeypatch.setattr(session.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(session.adb, "Adb", lambda serial: holder.setdefault("dev", FakeDev()))
    monkeypatch.setattr(session.screen, "detect",
                        lambda img: screen.ScreenState.LOGIN_FORM)
    monkeypatch.setattr(session.login, "run",
                        lambda dev, u, p, **kw: login_result(True))
    msg, shot = session.do_login("test1", str(tmp_path / "t.db"))
    assert "in game" in msg.lower() and shot is None
    assert holder["dev"].calls.count(("start_app", "com.valthera.rohan")) == 1

def test_login_failure_reply(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    monkeypatch.setattr(session.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(session.adb, "Adb", lambda serial: FakeDev())
    monkeypatch.setattr(session.screen, "detect",
                        lambda img: screen.ScreenState.LOGIN_FORM)
    monkeypatch.setattr(session.login, "run",
                        lambda dev, u, p, **kw: login_result(False))
    msg, shot = session.do_login("test1", str(tmp_path / "t.db"))
    assert "login failed" in msg.lower() and shot is None

def test_adb_error_reply(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    monkeypatch.setattr(session.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(session.adb, "Adb",
                        lambda serial: FakeDev(wake_error=adb.AdbError("device dropped")))
    msg, shot = session.do_login("test1", str(tmp_path / "t.db"))
    assert "error" in msg.lower() and shot is None


def test_status_reports_state_and_cmds(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    monkeypatch.setattr(session.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(session.adb, "Adb", lambda serial: FakeDev())
    monkeypatch.setattr(session.screen, "detect",
                        lambda img: screen.ScreenState.SCREEN_SAVER)
    msg, shot = session.do_status("test1", str(tmp_path / "t.db"))
    assert "SCREEN_SAVER" in msg and shot is None
    assert "last cmds" in msg or "no commands" in msg

def test_goto_unknown_place(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    db.upsert_route(conn, "einhoren", [{"dir": "right", "secs": 2.0}])
    monkeypatch.setattr(session.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(session.adb, "Adb", lambda serial: FakeDev())
    msg, shot = session.do_goto("ghost", "test1", str(tmp_path / "t.db"))
    assert "ghost" in msg and "einhoren" in msg and shot is None

def test_goto_success(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    db.upsert_route(conn, "einhoren", [{"dir": "right", "secs": 2.0}])
    holder = {}
    monkeypatch.setattr(session.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(session.adb, "Adb", lambda serial: holder.setdefault("dev", FakeDev()))
    monkeypatch.setattr(session.screen, "detect",
                        lambda img: screen.ScreenState.IN_GAME)
    monkeypatch.setattr(session.movement, "run_route",
                        lambda dev, steps, ck, **kw: movement.GotoResult(True, screen.ScreenState.IN_GAME, "route complete"))
    msg, shot = session.do_goto("einhoren", "test1", str(tmp_path / "t.db"))
    assert "route complete" in msg.lower() and shot is None

def test_goto_chains_login_when_not_in_game(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    db.upsert_route(conn, "einhoren", [{"dir": "right", "secs": 2.0}])
    holder = {}
    monkeypatch.setattr(session.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(session.adb, "Adb", lambda serial: holder.setdefault("dev", FakeDev()))
    monkeypatch.setattr(session.screen, "detect",
                        lambda img: screen.ScreenState.LOGIN_FORM)
    monkeypatch.setattr(session.login, "run",
                        lambda dev, u, p, **kw: login_result(True))
    route_calls = []
    monkeypatch.setattr(session.movement, "run_route",
                        lambda dev, steps, ck, **kw: route_calls.append((steps, ck)) or
                        movement.GotoResult(True, screen.ScreenState.IN_GAME, "route complete"))
    msg, shot = session.do_goto("einhoren", "test1", str(tmp_path / "t.db"))
    assert "route complete" in msg.lower()
    assert route_calls[0][0] == [{"dir": "right", "secs": 2.0}]
    assert holder["dev"].calls.count(("start_app", "com.valthera.rohan")) == 1

def test_goto_unknown_device(tmp_path):
    conn = seed(tmp_path)
    db.upsert_route(conn, "einhoren", [])
    msg, shot = session.do_goto("einhoren", "ghost", str(tmp_path / "t.db"))
    assert "ghost" in msg and shot is None

def test_malformed_route_replies_not_hangs(tmp_path, monkeypatch):
    conn = seed(tmp_path)
    db.upsert_route(conn, "einhoren", [{"dir": "right", "secs": 2.0}])
    monkeypatch.setattr(session.adb, "list_devices", lambda: ["SER1"])
    monkeypatch.setattr(session.adb, "Adb", lambda serial: FakeDev())
    monkeypatch.setattr(session.screen, "detect",
                        lambda img: screen.ScreenState.IN_GAME)
    monkeypatch.setattr(session.movement, "run_route",
                        lambda dev, steps, ck, **kw: (_ for _ in ()).throw(KeyError("dir")))
    msg, shot = session.do_goto("einhoren", "test1", str(tmp_path / "t.db"))
    assert "error" in msg.lower() and shot is None
