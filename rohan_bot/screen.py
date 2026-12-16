from enum import Enum

import cv2

from . import config

FRAMES = config.FRAMES_DIR
ANCHOR_DIR = config.ANCHOR_DIR
THRESHOLD = 0.80  # final scores see tests/test_screen.py — keep >= 0.75 floor per plan

class ScreenState(Enum):
    UNKNOWN = 0
    SPLASH = 1
    LOGIN_FORM = 2
    GOOGLE_POPUP = 3
    SERVER_SELECT = 4
    CHAR_SELECT = 5
    LOADING = 6
    IN_GAME = 7
    WORLD_MAP = 8
    SCREEN_SAVER = 9
    PATCH_DIALOG = 10
    PATCH_DOWNLOAD = 11

_ANCHOR_FILES = {
    ScreenState.LOGIN_FORM: "login_form.png",
    ScreenState.GOOGLE_POPUP: "google_popup.png",
    ScreenState.SERVER_SELECT: "server_select.png",
    ScreenState.CHAR_SELECT: "char_select.png",
    ScreenState.LOADING: "loading.png",
    ScreenState.IN_GAME: "ingame.png",
    ScreenState.WORLD_MAP: "world_map.png",
    ScreenState.SCREEN_SAVER: "screensaver.png",
    ScreenState.PATCH_DIALOG: "patch_dialog.png",
    ScreenState.PATCH_DOWNLOAD: "patch_progress.png",
}

def load_anchors():
    return {state: cv2.imread(str(ANCHOR_DIR / name), cv2.IMREAD_GRAYSCALE)
            for state, name in _ANCHOR_FILES.items()}

def detect(img, anchors=None):
    """Classify a 1600x720 BGR frame into a ScreenState via best template match.

    SCREEN_SAVER is checked first and wins outright: the dimming overlay dims
    the minimap ring too, and brightness normalization makes the dimmed ring
    match the IN_GAME anchor nearly as well as the real one."""
    if anchors is None:
        anchors = load_anchors()
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img

    saver = anchors.get(ScreenState.SCREEN_SAVER)
    if saver is not None and gray.shape[0] >= saver.shape[0] and gray.shape[1] >= saver.shape[1]:
        if cv2.matchTemplate(gray, saver, cv2.TM_CCOEFF_NORMED).max() >= THRESHOLD:
            return ScreenState.SCREEN_SAVER

    # WORLD_MAP before IN_GAME: the minimap ring stays visible above the map
    # overlay, so the IN_GAME anchor matches too — the title strip decides.
    wmap = anchors.get(ScreenState.WORLD_MAP)
    if wmap is not None and gray.shape[0] >= wmap.shape[0] and gray.shape[1] >= wmap.shape[1]:
        if cv2.matchTemplate(gray, wmap, cv2.TM_CCOEFF_NORMED).max() >= THRESHOLD:
            return ScreenState.WORLD_MAP

    # PATCH_DIALOG before PATCH_DOWNLOAD: the dialog itself shows a progress
    # bar, so the "Large download" title strip must decide first.
    dlg = anchors.get(ScreenState.PATCH_DIALOG)
    if dlg is not None and gray.shape[0] >= dlg.shape[0] and gray.shape[1] >= dlg.shape[1]:
        if cv2.matchTemplate(gray, dlg, cv2.TM_CCOEFF_NORMED).max() >= THRESHOLD:
            return ScreenState.PATCH_DIALOG

    best_state, best_score = ScreenState.UNKNOWN, 0.0
    for state, tmpl in anchors.items():
        if state in (ScreenState.SCREEN_SAVER, ScreenState.PATCH_DIALOG):
            continue
        if tmpl is None or gray.shape[0] < tmpl.shape[0] or gray.shape[1] < tmpl.shape[1]:
            continue
        score = cv2.matchTemplate(gray, tmpl, cv2.TM_CCOEFF_NORMED).max()
        if score > best_score:
            best_state, best_score = state, score
    if best_score < THRESHOLD:
        return ScreenState.UNKNOWN
    return best_state
