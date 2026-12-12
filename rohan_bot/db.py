import sqlite3

_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL, character_name TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS devices(
  name TEXT PRIMARY KEY, adb_serial TEXT NOT NULL, account_id INTEGER);
CREATE TABLE IF NOT EXISTS places(
  name TEXT PRIMARY KEY, map_x INTEGER NOT NULL, map_y INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS routes(
  name TEXT PRIMARY KEY, steps_json TEXT NOT NULL);
"""

def init(path):
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    conn.commit()
    return conn

def upsert_account(conn, username, password, character_name):
    conn.execute(
        "INSERT INTO accounts(username, password, character_name) VALUES(?,?,?) "
        "ON CONFLICT(username) DO UPDATE SET password=excluded.password, "
        "character_name=excluded.character_name", (username, password, character_name))
    conn.commit()
    return conn.execute("SELECT id FROM accounts WHERE username=?", (username,)).fetchone()["id"]

def upsert_device(conn, name, serial, account_id=None):
    conn.execute(
        "INSERT INTO devices(name, adb_serial, account_id) VALUES(?,?,?) "
        "ON CONFLICT(name) DO UPDATE SET adb_serial=excluded.adb_serial",
        (name, serial, account_id))
    conn.commit()

def bind_device(conn, name, account_id):
    conn.execute("UPDATE devices SET account_id=? WHERE name=?", (account_id, name))
    conn.commit()

def get_device(conn, name):
    row = conn.execute(
        "SELECT d.name, d.adb_serial, d.account_id, a.username, a.password, a.character_name "
        "FROM devices d LEFT JOIN accounts a ON d.account_id = a.id WHERE d.name=?",
        (name,)).fetchone()
    if row is None:
        return None
    return {"name": row["name"], "serial": row["adb_serial"], "account_id": row["account_id"],
            "username": row["username"], "password": row["password"],
            "character_name": row["character_name"]}

def list_devices(conn):
    return [{"name": r["name"], "serial": r["adb_serial"]}
            for r in conn.execute("SELECT name, adb_serial FROM devices ORDER BY name")]

def next_device_name(conn):
    ns = [int(r["name"][len("device"):]) for r in conn.execute("SELECT name FROM devices")
          if r["name"].startswith("device") and r["name"][len("device"):].isdigit()]
    return f"device{max(ns, default=0) + 1}"

def sync_live_devices(conn, live_serials):
    """Auto-register adb serials missing from the DB (design: auto-register).

    Returns list of (name, serial) created. Names allocated sequentially
    (re-queries after each insert) so multiple new serials in one pass
    cannot collide on the same deviceN.
    """
    known = {r["adb_serial"] for r in conn.execute("SELECT adb_serial FROM devices")}
    created = []
    for serial in live_serials:
        if serial in known:
            continue
        name = next_device_name(conn)
        upsert_device(conn, name, serial)
        known.add(serial)
        created.append((name, serial))
    return created

def rename_device(conn, old, new):
    conn.execute("UPDATE devices SET name=? WHERE name=?", (new, old))
    conn.commit()

def upsert_place(conn, name, map_x, map_y):
    conn.execute(
        "INSERT INTO places(name, map_x, map_y) VALUES(?,?,?) "
        "ON CONFLICT(name) DO UPDATE SET map_x=excluded.map_x, map_y=excluded.map_y",
        (name, map_x, map_y))
    conn.commit()

def get_place(conn, name):
    row = conn.execute("SELECT name, map_x, map_y FROM places WHERE name=?", (name,)).fetchone()
    if row is None:
        return None
    return {"name": row["name"], "map_x": row["map_x"], "map_y": row["map_y"]}

def list_places(conn):
    return [{"name": r["name"]}
            for r in conn.execute("SELECT name FROM places ORDER BY name")]

def upsert_route(conn, name, steps):
    import json
    conn.execute(
        "INSERT INTO routes(name, steps_json) VALUES(?,?) "
        "ON CONFLICT(name) DO UPDATE SET steps_json=excluded.steps_json",
        (name, json.dumps(steps)))
    conn.commit()

def get_route(conn, name):
    import json
    row = conn.execute("SELECT name, steps_json FROM routes WHERE name=?", (name,)).fetchone()
    if row is None:
        return None
    return {"name": row["name"], "steps": json.loads(row["steps_json"])}

def list_routes(conn):
    return [{"name": r["name"]}
            for r in conn.execute("SELECT name FROM routes ORDER BY name")]
