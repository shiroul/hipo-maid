import time
from collections import namedtuple

from . import screen

LoginResult = namedtuple("LoginResult", "ok state message")

# 1600x720 device coords, from recordings/frames captures
POS_ID_FIELD = (800, 470)
POS_PW_FIELD = (800, 511)
POS_LOGIN_BTN = (802, 643)
POS_GOOGLE_NEVER = (1238, 641)  # from gp_2915.jpg; plan's (1370,280) was a mosaic misread
POS_SERVER_CONFIRM = (646, 658)
POS_CHAR_START = (1163, 638)
POS_CENTER = (720, 360)  # screensaver overlay consumes this tap; harmless there
POS_PATCH_YES = (1339, 636)  # fresh-install "Large download" dialog, Yes button

def run(dev, username, password, detect=screen.detect, poll_delay=0.5, timeout=90.0,
        download_timeout=1800.0):
    """Drive the game from any state to in-game. Returns LoginResult.

    A fresh install asks to download game data (~800 MB); entering that phase
    extends the deadline by download_timeout (default 30 min)."""
    deadline = time.monotonic() + timeout
    typed = False
    login_retried = False
    download_window = False
    tapped_state = None  # tap once per state entry; slow transitions otherwise
    state = screen.ScreenState.UNKNOWN
    while time.monotonic() < deadline:
        state = detect(dev.screencap())
        if state == screen.ScreenState.IN_GAME:
            return LoginResult(True, state, "in game")
        if state == screen.ScreenState.PATCH_DIALOG:
            if tapped_state != state:
                dev.tap(*POS_PATCH_YES)
                tapped_state = state
        elif state == screen.ScreenState.PATCH_DOWNLOAD:
            if not download_window:
                deadline = max(deadline, time.monotonic() + download_timeout)
                download_window = True
        elif state == screen.ScreenState.LOGIN_FORM:
            if not typed:
                dev.tap(*POS_ID_FIELD)
                dev.text(username)
                dev.tap(*POS_PW_FIELD)
                dev.text(password)
                dev.tap(*POS_LOGIN_BTN)
                typed = True
            elif not login_retried:
                dev.tap(*POS_LOGIN_BTN)
                login_retried = True
            else:
                return LoginResult(False, state, "stuck on login form after typing")
        elif state == screen.ScreenState.SCREEN_SAVER:
            dev.tap(*POS_CENTER)
        elif state == screen.ScreenState.GOOGLE_POPUP:
            if tapped_state != state:
                dev.tap(*POS_GOOGLE_NEVER)
                tapped_state = state
        elif state == screen.ScreenState.SERVER_SELECT:
            if tapped_state != state:
                dev.tap(*POS_SERVER_CONFIRM)
                tapped_state = state
        elif state == screen.ScreenState.CHAR_SELECT:
            if tapped_state != state:
                dev.tap(*POS_CHAR_START)
                tapped_state = state
        # LOADING / UNKNOWN / SPLASH: wait for the next poll
        time.sleep(poll_delay)
    return LoginResult(False, state, f"login stuck at {state.name}")
