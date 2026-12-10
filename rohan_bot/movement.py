import time
from collections import namedtuple
from pathlib import Path

import cv2

from . import screen

GotoResult = namedtuple("GotoResult", "ok state message")

POS_CENTER = (720, 360)      # screensaver overlay consumes this tap
JOYSTICK = (125, 610)        # virtual joystick center
JOYSTICK_OFFSET = 55         # full-deflection drag distance
MINIMAP_BOX = (1250, 30, 1460, 210)  # x1, y1, x2, y2
CHECKPOINT_MATCH = 0.85
DIRECTIONS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}

def hold(dev, direction, secs):
    """Run continuously: touch joystick, drag to direction edge, hold for secs."""
    ox, oy = (round(c * JOYSTICK_OFFSET) for c in DIRECTIONS[direction])
    cx, cy = JOYSTICK
    dev.swipe(cx, cy, cx + ox, cy + oy, int(secs * 1000))

def minimap_crop(img):
    x1, y1, x2, y2 = MINIMAP_BOX
    return cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)

def _checkpoint_score(dev, ckpt):
    crop = minimap_crop(dev.screencap())
    return cv2.matchTemplate(crop, ckpt, cv2.TM_CCOEFF_NORMED).max()

def run_route(dev, steps, checkpoints_dir, detect=screen.detect,
              poll_delay=0.5, rehold_timeout_factor=3.0, extra_timeout=20.0):
    """Replay joystick segments, verifying each against its minimap checkpoint.

    checkpoints_dir holds <index>.png minimap snapshots recorded per segment."""
    state = detect(dev.screencap())
    if state == screen.ScreenState.SCREEN_SAVER:
        dev.tap(*POS_CENTER)
        time.sleep(1.0)
        state = detect(dev.screencap())
    if state not in (screen.ScreenState.IN_GAME, screen.ScreenState.WORLD_MAP):
        return GotoResult(False, state, "not in game — run /login first")

    ckpt_dir = Path(checkpoints_dir)
    for i, step in enumerate(steps):
        ckpt_path = ckpt_dir / f"{i}.png"
        ckpt = cv2.imread(str(ckpt_path), cv2.IMREAD_GRAYSCALE) if ckpt_path.exists() else None
        if ckpt is None:
            return GotoResult(False, detect(dev.screencap()),
                              f"segment {i} has no checkpoint file — route incomplete, not moving")
        seg_timeout = step["secs"] * rehold_timeout_factor + extra_timeout
        for attempt in range(2):
            seg_start = time.monotonic()
            hold(dev, step["dir"], step["secs"] if attempt == 0 else min(step["secs"], 1.0))
            arrived = False
            while time.monotonic() - seg_start < seg_timeout:
                time.sleep(poll_delay)
                if _checkpoint_score(dev, ckpt) >= CHECKPOINT_MATCH:
                    arrived = True
                    break
            if not arrived:
                arrived = _checkpoint_score(dev, ckpt) >= CHECKPOINT_MATCH
            if arrived:
                break
            if attempt == 1:
                state = detect(dev.screencap())
                msg = "route segment %d (%s %.1fs) did not reach checkpoint" % (
                    i, step["dir"], step["secs"])
                return GotoResult(False, state, msg)
    return GotoResult(True, screen.ScreenState.IN_GAME, "route complete, verify on screenshot")
