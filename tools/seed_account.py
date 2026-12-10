"""Seed one device+account into rohan.db. Run in your OWN terminal so the
password never appears in chat or shell history:

    .venv\\Scripts\\python tools\\seed_account.py

Password input is hidden (getpass). Defaults fit the current test setup;
press Enter to accept each.
"""
import getpass
from pathlib import Path

from rohan_bot import db

DB = Path(__file__).parent.parent / "rohan.db"

def ask(prompt, default):
    v = input(f"{prompt} [{default}]: ").strip()
    return v or default

def main():
    conn = db.init(DB)
    username = ask("game username (ID)", "hipotenusa")
    password = getpass.getpass("game password (hidden): ")
    if not password:
        raise SystemExit("password required")
    character = ask("character name", "Hipotenusa")
    device_name = ask("device name", "test1")
    serial = ask("adb serial", "3207311030003616")
    aid = db.upsert_account(conn, username, password, character)
    db.upsert_device(conn, device_name, serial)
    db.bind_device(conn, device_name, aid)
    d = db.get_device(conn, device_name)
    print(f"saved: {device_name} ({serial}) -> {username} / char {d['character_name']}")

if __name__ == "__main__":
    main()
