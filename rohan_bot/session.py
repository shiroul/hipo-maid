"""Shared device orchestration — every feature enters through here.

ensure_ready(): resolve device → wake → launch game → login if needed.
do_login / do_goto / do_status: feature operations returning (message, png | None).
Discord (or a future orchestrator) calls these; no discord imports here.

Each do_* opens its own SQLite connection: operations run in worker threads
(discord.py's to_thread), and sqlite connections are thread-bound by default.
"""
import cv2

from . import adb
from . import config
from . import db
from . import login
from . import movement
from . import screen

GAME_PKG = "com.valthera.rohan"

def resolve_device(conn, device_name):
    d = db.get_device(conn, device_name)
    if d is None:
        known = ", ".join(x["name"] for x in db.list_devices(conn)) or "none"
        return None, f"unknown device {device_name} (known: {known})"
    if d["serial"] not in adb.list_devices():
        return None, f"{device_name}: device {d['serial']} not connected"
    return d, None

def ensure_ready(conn, device_name):
    """Get a device in-game and ready. Returns (dev, device_row, error | None)."""
    d, err = resolve_device(conn, device_name)
    if err:
        return None, None, err
    dev = adb.Adb(d["serial"])
    dev.wake()
    dev.start_app(GAME_PKG)
    state = screen.detect(dev.screencap())
    if state not in (screen.ScreenState.IN_GAME, screen.ScreenState.WORLD_MAP):
        r = login.run(dev, d["username"], d["password"], detect=screen.detect)
        if not r.ok:
            return dev, d, f"{device_name}: login failed ({r.message})"
    return dev, d, None

def _shot_png(dev):
    ok, png = cv2.imencode(".png", dev.screencap())
    return png.tobytes()

def _cmd_tail(serial):
    cmds = adb.recent_cmds(serial)
    return ("last cmds: " + "; ".join(cmds)) if cmds else "no commands sent this session"

def do_login(device_name, db_path=config.DB_PATH):
    """Log a device in. Opens its own DB connection (worker-thread safe).
    Returns (message, png | None)."""
    try:
        conn = db.init(db_path)
        dev, d, err = ensure_ready(conn, device_name)
        if err:
            return err, None
        return f"{device_name}: in game | {_cmd_tail(d['serial'])}", None
    except (adb.AdbError, KeyError, cv2.error) as e:
        return f"{device_name}: error: {e}", None

def do_goto(place, device_name, db_path=config.DB_PATH):
    """Walk a device's character along a recorded route. Returns (message, png | None)."""
    try:
        conn = db.init(db_path)
        d, err = resolve_device(conn, device_name)
        if err:
            return err, None
        route = db.get_route(conn, place)
        if route is None:
            known = ", ".join(x["name"] for x in db.list_routes(conn)) or "none"
            return f"unknown place {place} (known routes: {known})", None
        dev, d, err = ensure_ready(conn, device_name)
        if err:
            return err, None
        r = movement.run_route(dev, route["steps"], config.ROUTES_DIR / place,
                               detect=screen.detect)
        tag = "" if r.ok else " — GOTO FAILED"
        return f"{device_name}: {r.message}{tag} | {_cmd_tail(d['serial'])}", None
    except (adb.AdbError, KeyError, cv2.error) as e:
        return f"{device_name}: error: {e}", None

def do_status(device_name, db_path=config.DB_PATH):
    """Detected screen state + recent commands. Never logs in. No images."""
    try:
        conn = db.init(db_path)
        d, err = resolve_device(conn, device_name)
        if err:
            return err, None
        dev = adb.Adb(d["serial"])
        dev.wake()
        img = dev.screencap()
        state = screen.detect(img)
        return f"{device_name}: {state.name} | {_cmd_tail(d['serial'])}", None
    except (adb.AdbError, KeyError, cv2.error) as e:
        return f"{device_name}: error: {e}", None
