"""Record a goto route by driving the character from this PC.

Usage (character in game, standing at the route start — usually the portal spawn):
    .venv\\Scripts\\python tools\\record_route.py <route-name> [adb-serial]

Window keys:
    w/a/s/d  hold-direction 1s  (executed on the phone immediately)
    W/A/S/D  hold-direction 3s
    Space    save checkpoint for the segment just walked (after the char stops)
    ESC      save route to DB + checkpoints to assets/routes/<name>/
"""
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent.parent))
from rohan_bot import adb
from rohan_bot import config
from rohan_bot import db
from rohan_bot import movement

DEFAULT_SERIAL = "3207311030003616"
KEY_SECS = {
    ord("w"): ("up", 1.0), ord("W"): ("up", 3.0),
    ord("s"): ("down", 1.0), ord("S"): ("down", 3.0),
    ord("a"): ("left", 1.0), ord("A"): ("left", 3.0),
    ord("d"): ("right", 1.0), ord("D"): ("right", 3.0),
}

def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("--help", "-h"):
        print(__doc__)
        return
    name = sys.argv[1]
    serial = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_SERIAL
    dev = adb.Adb(serial)
    steps, ckpts = [], []
    win = f"route '{name}': wasd walk, shift=3s, space=checkpoint, esc=save"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    while True:
        img = dev.screencap()
        cv2.imshow(win, img)
        k = cv2.waitKey(60) & 0xFF
        if k == 27:  # ESC
            if steps and len(ckpts) < len(steps):
                ckpts.append(movement.minimap_crop(img))  # arrival checkpoint for last segment
            missing = [i for i in range(len(steps)) if i >= len(ckpts)]
            if missing:
                print(f"WARNING: segments {missing} have no checkpoint (missed Space?) — "
                      f"replay will fail on them until re-recorded")
            break
        if k in KEY_SECS:
            d, secs = KEY_SECS[k]
            steps.append({"dir": d, "secs": secs})
            movement.hold(dev, d, secs)
        elif k == 32 and steps and len(ckpts) < len(steps):  # Space
            ckpts.append(movement.minimap_crop(dev.screencap()))
    cv2.destroyAllWindows()
    if not steps:
        print("empty route, not saved")
        return
    out = config.ROUTES_DIR / name
    out.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(ckpts):
        cv2.imwrite(str(out / f"{i}.png"), c)
    conn = db.init(config.DB_PATH)
    db.upsert_route(conn, name, steps)
    print(f"saved route '{name}': {len(steps)} steps, {len(ckpts)} checkpoints -> {out}")

if __name__ == "__main__":
    main()
