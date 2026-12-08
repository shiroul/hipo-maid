import numpy as np
import pytest
import cv2
import goto
import screen

class FakeDev:
    def __init__(self, frames):
        self.frames = list(frames)
        self.actions = []
    def screencap(self):
        if self.frames:
            return self.frames.pop(0)
        return np.zeros((720, 1600, 3), dtype=np.uint8)
    def tap(self, x, y):
        self.actions.append(("tap", x, y))
    def swipe(self, x1, y1, x2, y2, ms):
        self.actions.append(("swipe", x1, y1, x2, y2, ms))

def frame_with_minimap(pattern):
    f = np.zeros((720, 1600, 3), dtype=np.uint8)
    if pattern.ndim == 2:
        pattern = np.stack([pattern] * 3, axis=2)
    f[30:210, 1250:1460] = pattern
    return f

def pattern_a():
    # structured texture — flat images falsely "match" under TM_CCOEFF_NORMED
    rng = np.random.default_rng(1)
    return rng.integers(0, 255, (180, 210), dtype=np.uint8)

def pattern_b():
    rng = np.random.default_rng(2)
    return rng.integers(0, 255, (180, 210), dtype=np.uint8)

def seq(*states):
    it = iter(states)
    def detect(img):
        try:
            return next(it)
        except StopIteration:
            return states[-1]
    return detect

def write_ckpt(tmp_path, i, arr):
    p = tmp_path / f"{i}.png"
    cv2.imwrite(str(p), arr)
    return tmp_path

def test_hold_swipes_joystick():
    dev = FakeDev([])
    goto.hold(dev, "right", 2.0)
    assert dev.actions == [("swipe", 125, 610, 125 + 55, 610, 2000)]

def test_hold_up_offset():
    dev = FakeDev([])
    goto.hold(dev, "up", 1.0)
    assert dev.actions == [("swipe", 125, 610, 125, 610 - 55, 1000)]

def test_happy_path_replays_all_segments(tmp_path):
    goto_dir = write_ckpt(tmp_path, 0, pattern_a())
    write_ckpt(tmp_path, 1, pattern_b())
    frames = [frame_with_minimap(np.zeros((180, 210), np.uint8)),  # entry
              frame_with_minimap(pattern_a()),                     # step0 arrives
              frame_with_minimap(pattern_b())]                     # step1 arrives
    dev = FakeDev(frames)
    r = goto.run_route(dev, [{"dir": "right", "secs": 1.0}, {"dir": "up", "secs": 1.0}],
                       tmp_path, detect=seq(screen.ScreenState.IN_GAME), poll_delay=0.01)
    assert r.ok
    assert dev.actions.count(("swipe", 125, 610, 180, 610, 1000)) == 1
    assert dev.actions.count(("swipe", 125, 610, 125, 555, 1000)) == 1

def test_rehold_once_on_checkpoint_miss(tmp_path):
    write_ckpt(tmp_path, 0, pattern_a())
    # entry + enough miss-frames to exhaust the whole first window, then arrival
    frames = [frame_with_minimap(np.zeros((180, 210), np.uint8))]
    frames += [frame_with_minimap(pattern_b())] * 85
    frames.append(frame_with_minimap(pattern_a()))
    dev = FakeDev(frames)
    r = goto.run_route(dev, [{"dir": "right", "secs": 1.0}],
                       tmp_path, detect=seq(screen.ScreenState.IN_GAME),
                       poll_delay=0.01, rehold_timeout_factor=0.5, extra_timeout=0.2)
    assert r.ok
    assert dev.actions.count(("swipe", 125, 610, 180, 610, 1000)) == 2

def test_abort_after_two_failed_segments(tmp_path):
    write_ckpt(tmp_path, 0, pattern_a())
    frames = [frame_with_minimap(pattern_b())] * 200
    dev = FakeDev(frames)
    r = goto.run_route(dev, [{"dir": "right", "secs": 1.0}],
                       tmp_path, detect=seq(screen.ScreenState.IN_GAME),
                       poll_delay=0.01, rehold_timeout_factor=0.5, extra_timeout=0.1)
    assert not r.ok and "segment 0" in r.message

def test_screensaver_dismissed(tmp_path):
    dev = FakeDev([])
    r = goto.run_route(dev, [], tmp_path,
                       detect=seq(screen.ScreenState.SCREEN_SAVER, screen.ScreenState.IN_GAME),
                       poll_delay=0.01)
    assert r.ok
    assert ("tap", 720, 360) in dev.actions

def test_not_in_game_fails_fast(tmp_path):
    dev = FakeDev([])
    r = goto.run_route(dev, [{"dir": "right", "secs": 1.0}], tmp_path,
                       detect=seq(screen.ScreenState.LOGIN_FORM), poll_delay=0.01)
    assert not r.ok and not dev.actions
