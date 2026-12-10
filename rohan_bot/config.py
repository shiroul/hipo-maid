import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).parent.parent  # repo root (this file lives in rohan_bot/)
load_dotenv(ROOT / ".env")

def DISCORD_TOKEN() -> str:
    t = os.getenv("DISCORD_TOKEN")
    if not t:
        raise RuntimeError("DISCORD_TOKEN missing in .env")
    return t

ANCHOR_DIR = ROOT / "assets" / "anchors"
ROUTES_DIR = ROOT / "assets" / "routes"
DB_PATH = ROOT / "rohan.db"
FRAMES_DIR = ROOT / "recordings" / "frames"
