"""Record a named goto place by clicking a spot on the live World Map.

Usage (device's World Map must be OPEN on screen first):
    .venv\\Scripts\\python tools\\record_place.py <place-name> [adb-serial]

A window shows the current screen; click the destination spot on the map;
the pixel is saved to rohan.db places table.
"""
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent.parent))
import adb
import config
import db

DEFAULT_SERIAL = "3207311030003616"

def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("--help", "-h"):
        print(__doc__)
        return
    name = sys.argv[1]
    serial = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_SERIAL

    img = adb.Adb(serial).screencap()
    click = {}

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            click["xy"] = (x, y)
            cv2.event_done = True

    cv2.namedWindow(f"click destination for place '{name}'", cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(f"click destination for place '{name}'", on_mouse)
    while "xy" not in click:
        cv2.imshow(f"click destination for place '{name}'", img)
        if cv2.waitKey(50) == 27:  # ESC cancels
            print("cancelled")
            return
    x, y = click["xy"]
    conn = db.init(config.DB_PATH)
    db.upsert_place(conn, name, x, y)
    print(f"saved place '{name}' at ({x},{y})")
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
