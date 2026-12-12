from rohan_bot import db

def make_tmp_db(tmp_path):
    conn = db.init(tmp_path / "t.db")
    return conn

def test_device_join(tmp_path):
    conn = make_tmp_db(tmp_path)
    aid = db.upsert_account(conn, "hipotenusa", "pw123", "Hipotenusa")
    db.upsert_device(conn, "test1", "3207311030003616")
    db.bind_device(conn, "test1", aid)
    d = db.get_device(conn, "test1")
    assert d == {"name": "test1", "serial": "3207311030003616",
                 "account_id": aid, "username": "hipotenusa",
                 "password": "pw123", "character_name": "Hipotenusa"}

def test_get_unknown_device_returns_none(tmp_path):
    conn = make_tmp_db(tmp_path)
    assert db.get_device(conn, "nope") is None

def test_list_devices(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_device(conn, "a", "s1")
    db.upsert_device(conn, "b", "s2")
    assert db.list_devices(conn) == [{"name": "a", "serial": "s1"},
                                     {"name": "b", "serial": "s2"}]

def test_place_roundtrip(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_place(conn, "einhoren", 700, 400)
    assert db.get_place(conn, "einhoren") == {"name": "einhoren", "map_x": 700, "map_y": 400}

def test_place_upsert_overwrites(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_place(conn, "einhoren", 700, 400)
    db.upsert_place(conn, "einhoren", 750, 420)
    assert db.get_place(conn, "einhoren")["map_x"] == 750

def test_get_unknown_place_returns_none(tmp_path):
    conn = make_tmp_db(tmp_path)
    assert db.get_place(conn, "nope") is None

def test_list_place_names(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_place(conn, "b", 1, 2)
    db.upsert_place(conn, "a", 3, 4)
    assert db.list_places(conn) == [{"name": "a"}, {"name": "b"}]

def test_route_roundtrip(tmp_path):
    conn = make_tmp_db(tmp_path)
    steps = [{"dir": "right", "secs": 2.0}, {"dir": "up", "secs": 1.5}]
    db.upsert_route(conn, "farm1", steps)
    assert db.get_route(conn, "farm1") == {"name": "farm1", "steps": steps}

def test_route_upsert_overwrites(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_route(conn, "farm1", [{"dir": "right", "secs": 2.0}])
    db.upsert_route(conn, "farm1", [{"dir": "up", "secs": 3.0}])
    assert db.get_route(conn, "farm1")["steps"] == [{"dir": "up", "secs": 3.0}]

def test_get_unknown_route_returns_none(tmp_path):
    conn = make_tmp_db(tmp_path)
    assert db.get_route(conn, "nope") is None

def test_list_route_names(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_route(conn, "b", [])
    db.upsert_route(conn, "a", [])
    assert db.list_routes(conn) == [{"name": "a"}, {"name": "b"}]

def test_next_device_name_counts_existing(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_device(conn, "device1", "s1")
    db.upsert_device(conn, "device3", "s3")
    db.upsert_device(conn, "test1", "s4")  # non-deviceN name ignored
    assert db.next_device_name(conn) == "device4"
    assert db.next_device_name(db.init(":memory:")) == "device1"

def test_sync_live_devices_registers_unknown_only(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_device(conn, "device1", "s_known")
    created = db.sync_live_devices(conn, ["s_known", "s_new_a", "s_new_b"])
    assert created == [("device2", "s_new_a"), ("device3", "s_new_b")]  # sequential, no collision
    assert {d["serial"] for d in db.list_devices(conn)} >= {"s_known", "s_new_a", "s_new_b"}
    assert db.sync_live_devices(conn, ["s_new_a"]) == []  # idempotent

def test_rename_device_keeps_serial_and_binding(tmp_path):
    conn = make_tmp_db(tmp_path)
    aid = db.upsert_account(conn, "u1", "pw", "char")
    db.upsert_device(conn, "old", "s1")
    db.bind_device(conn, "old", aid)
    db.rename_device(conn, "old", "new")
    assert db.get_device(conn, "old") is None
    d = db.get_device(conn, "new")
    assert d["serial"] == "s1" and d["account_id"] == aid
