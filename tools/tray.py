"""Hipomaid system-tray controller.

Pure UI over the scheduled task — the bot process stays task-owned, so a
tray crash never kills the bot. Green = task Running, red = stopped.
Menu: Start / Stop / Restart / Open log / Quit. Restart runs the safe
sequence from SETUP.md (End task, kill orphaned main.py pythons, Run).
"""
import subprocess
import sys
import threading
import time
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
TASK = "Hipomaid"
POLL_SECONDS = 5
UP_COLOR, DOWN_COLOR = (40, 200, 80), (220, 60, 60)
KILL_PS = ("Get-CimInstance Win32_Process -Filter "
           "\"Name='python.exe' AND CommandLine LIKE '%main.py%'\" | "
           "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")

def parse_status(text: str) -> bool:
    """schtasks LIST output -> True only when the task is Running."""
    for line in text.splitlines():
        if line.startswith("Status:"):
            return line.split(":", 1)[1].strip() == "Running"
    return False

def schtasks(*args) -> str:
    return subprocess.run(["schtasks", *args], capture_output=True,
                          text=True).stdout

def bot_up() -> bool:
    return parse_status(schtasks("/Query", "/TN", TASK, "/FO", "LIST"))

def _kill_orphans():
    subprocess.run(["powershell", "-NoProfile", "-Command", KILL_PS],
                   capture_output=True)

def _start_bot():
    schtasks("/Run", "/TN", TASK)

def _stop_bot():
    schtasks("/End", "/TN", TASK)
    time.sleep(1)  # Stop alone orphans the python child - kill it too
    _kill_orphans()

def _bg(fn):
    threading.Thread(target=fn, daemon=True).start()

def make_image(color):
    img = Image.new("RGB", (64, 64), (30, 30, 30))
    ImageDraw.Draw(img).ellipse((8, 8, 56, 56), fill=color)
    return img

def main():
    icon = pystray.Icon("hipomaid", make_image(DOWN_COLOR), "Hipomaid",
                        pystray.Menu(
                            pystray.MenuItem("Start",
                                             lambda *_: _bg(_start_bot)),
                            pystray.MenuItem("Stop",
                                             lambda *_: _bg(_stop_bot)),
                            pystray.MenuItem(
                                "Restart",
                                lambda *_: _bg(lambda: (_stop_bot(),
                                                        _start_bot()))),
                            pystray.MenuItem(
                                "Open log",
                                lambda *_: _bg(lambda: __import__("os")
                                    .startfile(ROOT / ".superpowers"
                                               / "hipomaid.log"))),
                            pystray.Menu.SEPARATOR,
                            pystray.MenuItem("Quit",
                                             lambda *_: icon.stop()),
                        ))

    def watcher():
        while icon.visible:
            up = bot_up()
            icon.icon = make_image(UP_COLOR if up else DOWN_COLOR)
            icon.title = f"Hipomaid - {'running' if up else 'stopped'}"
            time.sleep(POLL_SECONDS)

    icon.run(setup=lambda ic: threading.Thread(target=watcher,
                                               daemon=True).start())

if __name__ == "__main__":
    main()
