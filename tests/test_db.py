import db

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
