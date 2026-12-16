from rohan_bot import login
from rohan_bot import screen

class FakeDev:
    def __init__(self):
        self.actions = []
    def screencap(self):
        return None
    def tap(self, x, y):
        self.actions.append(("tap", x, y))
    def text(self, s):
        self.actions.append(("text", s))

def seq(*states):
    it = iter(states)
    def detect(img):
        try:
            return next(it)
        except StopIteration:
            return states[-1]
    return detect

def test_already_in_game_is_noop():
    dev = FakeDev()
    r = login.run(dev, "u", "p", detect=seq(screen.ScreenState.IN_GAME))
    assert r.ok and dev.actions == []

def test_happy_path_with_popup():
    dev = FakeDev()
    d = seq(screen.ScreenState.LOGIN_FORM, screen.ScreenState.LOGIN_FORM,
            screen.ScreenState.GOOGLE_POPUP, screen.ScreenState.SERVER_SELECT,
            screen.ScreenState.CHAR_SELECT, screen.ScreenState.LOADING,
            screen.ScreenState.IN_GAME)
    r = login.run(dev, "hipotenusa", "pw", detect=d, poll_delay=0.01)
    assert r.ok and r.state == screen.ScreenState.IN_GAME
    assert ("text", "hipotenusa") in dev.actions
    assert ("tap", *login.POS_GOOGLE_NEVER) in dev.actions
    assert ("tap", *login.POS_CHAR_START) in dev.actions

def test_happy_path_no_popup():
    dev = FakeDev()
    d = seq(screen.ScreenState.LOGIN_FORM, screen.ScreenState.LOGIN_FORM,
            screen.ScreenState.SERVER_SELECT, screen.ScreenState.CHAR_SELECT,
            screen.ScreenState.LOADING, screen.ScreenState.IN_GAME)
    r = login.run(dev, "u", "p", detect=d, poll_delay=0.01)
    assert r.ok
    assert ("tap", *login.POS_GOOGLE_NEVER) not in dev.actions

def test_timeout_reports_state():
    dev = FakeDev()
    d = seq(screen.ScreenState.LOADING)
    r = login.run(dev, "u", "p", detect=d, timeout=1.0, poll_delay=0.1)
    assert not r.ok and r.state == screen.ScreenState.LOADING

def test_unknown_then_form_still_logs_in():
    dev = FakeDev()
    d = seq(screen.ScreenState.UNKNOWN, screen.ScreenState.UNKNOWN,
            screen.ScreenState.LOGIN_FORM, screen.ScreenState.SERVER_SELECT,
            screen.ScreenState.CHAR_SELECT, screen.ScreenState.LOADING,
            screen.ScreenState.IN_GAME)
    r = login.run(dev, "u", "p", detect=d, poll_delay=0.01)
    assert r.ok

def test_repeat_state_taps_once():
    # slow transition: SERVER_SELECT seen twice must produce ONE confirm tap,
    # never a second tap that would land on the next screen's UI
    dev = FakeDev()
    d = seq(screen.ScreenState.SERVER_SELECT, screen.ScreenState.SERVER_SELECT,
            screen.ScreenState.CHAR_SELECT, screen.ScreenState.LOADING,
            screen.ScreenState.IN_GAME)
    r = login.run(dev, "u", "p", detect=d, poll_delay=0.01)
    assert r.ok
    assert dev.actions.count(("tap", *login.POS_SERVER_CONFIRM)) == 1
    assert dev.actions.count(("tap", *login.POS_CHAR_START)) == 1

def test_screensaver_dismissed_mid_flow():
    # screensaver overlay can engage during any wait; tap center dismisses it
    dev = FakeDev()
    d = seq(screen.ScreenState.UNKNOWN, screen.ScreenState.SCREEN_SAVER,
            screen.ScreenState.LOGIN_FORM, screen.ScreenState.SERVER_SELECT,
            screen.ScreenState.CHAR_SELECT, screen.ScreenState.LOADING,
            screen.ScreenState.IN_GAME)
    r = login.run(dev, "u", "p", detect=d, poll_delay=0.01)
    assert r.ok
    assert ("tap", 720, 360) in dev.actions

def test_patch_dialog_taps_yes_once_then_waits():
    # fresh install: large-download dialog (Yes once), then wait out the download
    dev = FakeDev()
    d = seq(screen.ScreenState.PATCH_DIALOG, screen.ScreenState.PATCH_DOWNLOAD,
            screen.ScreenState.PATCH_DOWNLOAD, screen.ScreenState.LOGIN_FORM,
            screen.ScreenState.SERVER_SELECT, screen.ScreenState.CHAR_SELECT,
            screen.ScreenState.LOADING, screen.ScreenState.IN_GAME)
    r = login.run(dev, "u", "p", detect=d, poll_delay=0.01)
    assert r.ok
    assert dev.actions.count(("tap", *login.POS_PATCH_YES)) == 1

def test_patch_download_extends_deadline():
    # a 783 MB download dwarfs the 90s login timeout; entering the download
    # phase must extend the deadline or login fails mid-download
    dev = FakeDev()
    d = seq(screen.ScreenState.PATCH_DIALOG, screen.ScreenState.PATCH_DOWNLOAD,
            screen.ScreenState.PATCH_DOWNLOAD, screen.ScreenState.PATCH_DOWNLOAD,
            screen.ScreenState.IN_GAME)
    r = login.run(dev, "u", "p", detect=d, timeout=1.0, download_timeout=2.0,
                  poll_delay=0.4)
    assert r.ok

def test_stuck_on_form_fails_after_retype_guard():
    dev = FakeDev()
    d = seq(screen.ScreenState.LOGIN_FORM, screen.ScreenState.LOGIN_FORM,
            screen.ScreenState.LOGIN_FORM)
    r = login.run(dev, "u", "p", detect=d, poll_delay=0.01)
    assert not r.ok and r.state == screen.ScreenState.LOGIN_FORM
