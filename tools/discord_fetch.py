"""Fetch new messages from the relay channel for the session watch loop.

Usage:
    python tools/discord_fetch.py            # print messages after marker, no state change
    python tools/discord_fetch.py --advance  # also move the marker forward

Marker file: .superpowers/discord_last_seen.txt (Discord snowflake id).
Prints one line per new message: <id> <author>: <content>
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
TOKEN = None
CHANNEL = None
MARKER = ROOT / ".superpowers" / "discord_last_seen.txt"

def _load_env():
    global TOKEN, CHANNEL
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("DISCORD_TOKEN="):
            TOKEN = line.split("=", 1)[1]
        if line.startswith("DISCORD_RELAY_CHANNEL_ID="):
            CHANNEL = line.split("=", 1)[1]

def last_seen():
    if MARKER.exists():
        return MARKER.read_text(encoding="utf-8").strip()
    return "0"

def api(url, method="GET", body=None):
    # bypass system proxies (env vars route urllib through a local proxy);
    # UA required — Cloudflare 403s header-less urllib requests
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers = {"Authorization": f"Bot {TOKEN}", "User-Agent": "rohan-bot relay"}
    req = urllib.request.Request(url, headers=headers)
    if body is not None:
        headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers=headers, method=method)
    with opener.open(req, timeout=30) as r:
        return json.load(r)

def post(text):
    return api(f"https://discord.com/api/v10/channels/{CHANNEL}/messages",
               method="POST", body={"content": text[:2000]})

def main():
    _load_env()
    after = last_seen()
    data = api(f"https://discord.com/api/v10/channels/{CHANNEL}/messages?limit=20&after={after}")
    msgs = sorted(data, key=lambda m: int(m["id"]))
    max_id = int(after)
    for m in msgs:
        a = m["author"]
        who = a.get("global_name") or a.get("username")
        if a.get("bot"):
            continue  # bot replies are our own output, not directives
        max_id = max(max_id, int(m["id"]))
        print(f"MSG {m['id']} {who}: {m['content'][:500]}")
    if "--advance" in sys.argv and msgs:
        MARKER.parent.mkdir(parents=True, exist_ok=True)
        MARKER.write_text(str(max_id), encoding="utf-8")
    print(f"({len(msgs)} new, marker {'advanced' if '--advance' in sys.argv else 'unchanged'}: {max_id})")

if __name__ == "__main__":
    main()
