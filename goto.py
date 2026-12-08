import time
from collections import namedtuple

import screen

GotoResult = namedtuple("GotoResult", "ok state message")

POS_MINIMAP = (1355, 120)   # tap to open/close World Map
POS_MAP_CLOSE = (1165, 48)  # X button on World Map
OPEN_ATTEMPTS = 3

def run(dev, map_x, map_y, detect=screen.detect, poll_delay=0.5,
        timeout=120.0, walk_seconds=45.0, open_wait=3.0):
    """Walk to a recorded spot: open World Map, tap destination, close, wait."""
    start = time.monotonic()

    def expired():
        return time.monotonic() - start > timeout

    state = detect(dev.screencap())
    if state == screen.ScreenState.SCREEN_SAVER:
        dev.tap(720, 360)  # overlay consumes the tap
        time.sleep(1.0)
        state = detect(dev.screencap())
    if state not in (screen.ScreenState.IN_GAME, screen.ScreenState.WORLD_MAP):
        return GotoResult(False, state, "not in game — run /login first")

    if state != screen.ScreenState.WORLD_MAP:
        polls_per_window = max(1, round(open_wait / poll_delay))
        for attempt in range(OPEN_ATTEMPTS):
            dev.tap(*POS_MINIMAP)
            for _ in range(polls_per_window):
                time.sleep(poll_delay)
                state = detect(dev.screencap())
                if state == screen.ScreenState.WORLD_MAP:
                    break
            if state == screen.ScreenState.WORLD_MAP or expired():
                break
        if state != screen.ScreenState.WORLD_MAP:
            return GotoResult(False, state, "world map did not open")

    dev.tap(map_x, map_y)
    time.sleep(1.0)
    dev.tap(*POS_MAP_CLOSE)
    walked = time.monotonic() + walk_seconds
    while time.monotonic() < walked:
        time.sleep(min(poll_delay, 1.0))
        if expired():
            break
    state = detect(dev.screencap())
    if state in (screen.ScreenState.IN_GAME, screen.ScreenState.WORLD_MAP):
        return GotoResult(True, state, f"moved toward ({map_x},{map_y}), verify on screenshot")
    return GotoResult(False, state, f"after walk: unexpected screen {state.name}")
