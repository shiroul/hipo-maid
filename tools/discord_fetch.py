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
    _load_env()  # lazy: works when imported too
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

def _messages_url(channel_id) -> str:
    return f"https://discord.com/api/v10/channels/{channel_id}/messages"

def post(text, channel_id=None):
    """POST via curl — urllib POSTs were rejected 400 by the API/proxy path.
    channel_id None = the relay channel from .env."""
    import subprocess, tempfile
    _load_env()
    body = json.dumps({"content": text[:2000]})
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    tf.write(body)
    tf.close()
    url = _messages_url(channel_id or CHANNEL)
    out = subprocess.run(
        ["curl", "-s", "-w", "%{http_code}", "-o", "nul",
         "-X", "POST",
         "-H", f"Authorization: Bot {TOKEN}",
         "-H", "Content-Type: application/json",
         "--data", f"@{tf.name}",
         url],
        capture_output=True, text=True, timeout=60)
    os.unlink(tf.name)
    code = out.stdout.strip()[-3:]
    if code != "200":
        raise RuntimeError(f"discord post failed: HTTP {code} {out.stdout[:200]}")

def main():
    if sys.argv[1:2] == ["post"]:  # post [--channel ID] "text"
        args = sys.argv[2:]
        channel = (args[args.index("--channel") + 1]
                   if "--channel" in args else None)
        _load_env()
        post(args[-1], channel)
        return
    _load_env()
    after = last_seen()
    data = api(f"https://discord.com/api/v10/channels/{CHANNEL}/messages?limit=20&after={after}")
    msgs = sorted(data, key=lambda m: int(m["id"]))
    max_id = int(after)
    for m in msgs:
        max_id = max(max_id, int(m["id"]))  # marker passes bot replies too
        a = m["author"]
        if a.get("bot"):
            continue  # bot replies are our own output, not directives
        who = a.get("global_name") or a.get("username")
        print(f"MSG {m['id']} {who}: {m['content'][:500]}")
    if "--advance" in sys.argv and msgs:
        MARKER.parent.mkdir(parents=True, exist_ok=True)
        MARKER.write_text(str(max_id), encoding="utf-8")
    print(f"({len(msgs)} new, marker {'advanced' if '--advance' in sys.argv else 'unchanged'}: {max_id})")

if __name__ == "__main__":
    main()
