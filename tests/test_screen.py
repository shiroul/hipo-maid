import cv2
from rohan_bot import screen
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"

def load(name):
    return cv2.imread(str(FIXTURES / name))

def test_login_form():
    assert screen.detect(load("key_form_filled.jpg")) == screen.ScreenState.LOGIN_FORM

def test_login_form_variant_not_anchor_source():
    # fm_2885.jpg: same login form, different password length — must not rely on self-match
    assert screen.detect(load("fm_2885.jpg")) == screen.ScreenState.LOGIN_FORM

def test_server_select():
    assert screen.detect(load("key_confirm_293.jpg")) == screen.ScreenState.SERVER_SELECT

def test_char_select():
    assert screen.detect(load("key_charselect_295.jpg")) == screen.ScreenState.CHAR_SELECT

def test_loading():
    assert screen.detect(load("key_loading2.jpg")) == screen.ScreenState.LOADING

def test_ingame():
    assert screen.detect(load("ig_312.jpg")) == screen.ScreenState.IN_GAME

def test_ingame_live_frame():
    # live_now2.jpg: real device screencap, different camera/terrain than the anchor source
    assert screen.detect(load("live_now2.jpg")) == screen.ScreenState.IN_GAME

def test_ingame_today_session():
    # ingame_today.jpg: next-day session — HUD hotbar/buffs shifted, ring must carry it
    assert screen.detect(load("ingame_today.jpg")) == screen.ScreenState.IN_GAME

def test_screensaver_wins_over_ingame():
    # dimmed frame still contains the minimap ring; screensaver text must win
    assert screen.detect(load("screensaver.jpg")) == screen.ScreenState.SCREEN_SAVER

def test_google_popup():
    assert screen.detect(load("key_google_popup_real.jpg")) == screen.ScreenState.GOOGLE_POPUP

def test_world_map():
    assert screen.detect(load("map_open.jpg")) == screen.ScreenState.WORLD_MAP

def test_login_form_not_world_map():
    assert screen.detect(load("key_form_filled.jpg")) != screen.ScreenState.WORLD_MAP

def test_screensaver():
    assert screen.detect(load("screensaver.jpg")) == screen.ScreenState.SCREEN_SAVER

def test_ingame_not_screensaver():
    assert screen.detect(load("ig_312.jpg")) != screen.ScreenState.SCREEN_SAVER

def test_world_map_today_ring_visible():
    # worldmap_today.jpg: map open AND minimap ring visible — map must win, not IN_GAME
    assert screen.detect(load("worldmap_today.jpg")) == screen.ScreenState.WORLD_MAP

def test_patch_dialog():
    # fresh install: "Large download" Yes/No dialog
    assert screen.detect(load("patch_dialog_d2.png")) == screen.ScreenState.PATCH_DIALOG

def test_patch_dialog_device3_variant():
    # second device, same dialog — anchor must carry both
    assert screen.detect(load("patch_dialog_d3.png")) == screen.ScreenState.PATCH_DIALOG

def test_patch_progress():
    # "Checking files.../Updating files..." progress bar phase
    assert screen.detect(load("patch_progress_d2.png")) == screen.ScreenState.PATCH_DOWNLOAD

def test_patch_dialog_not_mistaken_for_progress():
    # dialog also shows a progress bar; the title strip must decide first
    assert screen.detect(load("patch_dialog_d2.png")) != screen.ScreenState.PATCH_DOWNLOAD
