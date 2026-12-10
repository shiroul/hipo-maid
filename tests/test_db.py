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
