import goto
import screen

class FakeDev:
    def __init__(self):
        self.actions = []
    def screencap(self):
        return None
    def tap(self, x, y):
        self.actions.append(("tap", x, y))

def seq(*states):
    it = iter(states)
    def detect(img):
        try:
            return next(it)
        except StopIteration:
            return states[-1]
    return detect

def test_happy_path():
    dev = FakeDev()
    d = seq(screen.ScreenState.IN_GAME, screen.ScreenState.WORLD_MAP,
            screen.ScreenState.WORLD_MAP, screen.ScreenState.IN_GAME)
    r = goto.run(dev, 700, 400, detect=d, poll_delay=0.01, walk_seconds=0.05)
    assert r.ok
    assert ("tap", *goto.POS_MINIMAP) in dev.actions
    assert ("tap", 700, 400) in dev.actions
    assert ("tap", *goto.POS_MAP_CLOSE) in dev.actions

def test_map_already_open():
    dev = FakeDev()
    d = seq(screen.ScreenState.WORLD_MAP, screen.ScreenState.WORLD_MAP,
            screen.ScreenState.IN_GAME)
    r = goto.run(dev, 700, 400, detect=d, poll_delay=0.01, walk_seconds=0.05)
    assert r.ok
    assert ("tap", *goto.POS_MINIMAP) not in dev.actions

def test_map_open_retries():
    dev = FakeDev()
    # entry + 3 polls per window (open_wait=0.03 / poll_delay=0.01):
    # attempt 1 window stays IN_GAME, attempt 2 window hits WORLD_MAP
    d = seq(screen.ScreenState.IN_GAME,
            screen.ScreenState.IN_GAME, screen.ScreenState.IN_GAME, screen.ScreenState.IN_GAME,
            screen.ScreenState.WORLD_MAP, screen.ScreenState.IN_GAME)
    r = goto.run(dev, 700, 400, detect=d, poll_delay=0.01, walk_seconds=0.05, open_wait=0.03)
    assert r.ok
    assert dev.actions.count(("tap", *goto.POS_MINIMAP)) == 2

def test_map_never_opens():
    dev = FakeDev()
    d = seq(screen.ScreenState.IN_GAME)
    r = goto.run(dev, 700, 400, detect=d, timeout=1.0, poll_delay=0.1)
    assert not r.ok and "did not open" in r.message

def test_not_in_game_fails_fast():
    dev = FakeDev()
    d = seq(screen.ScreenState.LOGIN_FORM)
    r = goto.run(dev, 700, 400, detect=d, poll_delay=0.01)
    assert not r.ok and dev.actions == []

def test_screensaver_dismissed_at_start():
    dev = FakeDev()
    d = seq(screen.ScreenState.SCREEN_SAVER, screen.ScreenState.IN_GAME,
            screen.ScreenState.WORLD_MAP, screen.ScreenState.IN_GAME)
    r = goto.run(dev, 700, 400, detect=d, poll_delay=0.01, walk_seconds=0.05)
    assert r.ok
    assert ("tap", 720, 360) in dev.actions
