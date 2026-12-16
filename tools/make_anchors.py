"""Crop screen anchors from captured frames into assets/anchors/.

Regions in 1600x720 device coords. All avoid the Grab-bubble zone
(x 870-1010, y 90-220) and the on-screen keyboard where possible.
"""
import cv2
from pathlib import Path

FRAMES = Path(__file__).parent.parent / "recordings" / "frames"
FIXTURES = Path(__file__).parent.parent / "tests" / "fixtures"
OUT = Path(__file__).parent.parent / "assets" / "anchors"

CROPS = {
    # source frame, (x1, y1, x2, y2), out name
    "key_form_filled.jpg": (640, 385, 940, 565, "login_form.png"),
    "key_confirm_293.jpg": (600, 385, 1000, 430, "server_select.png"),
    "key_charselect_295.jpg": (50, 55, 330, 270, "char_select.png"),
    "key_google_popup_real.jpg": (110, 340, 1520, 560, "google_popup.png"),
    "key_loading2.jpg": (300, 150, 850, 600, "loading.png"),  # shrunk: bubble zone overlap
    "ig_312.jpg": (1295, 15, 1415, 60, "ingame.png"),  # opaque minimap ring top arc; side buttons shifted between sessions
    "map_open.jpg": (430, 30, 1170, 65, "world_map.png"),  # fixtures dir; "World Map" title strip, above bubble zone
    "screensaver.jpg": (420, 395, 700, 430, "screensaver.png"),  # fixtures dir; overlay text, position fixed
    "patch_dialog_d2.png": (55, 325, 420, 395, "patch_dialog.png"),  # fixtures dir; "Large download" title strip
    "patch_progress_d2.png": (60, 600, 1100, 645, "patch_progress.png"),  # fixtures dir; bare progress bar (label text changes)
}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for src, (x1, y1, x2, y2, name) in CROPS.items():
        path = FIXTURES / src if (FIXTURES / src).exists() else FRAMES / src
        img = cv2.imread(str(path))
        assert img is not None, f"missing frame: {src}"
        crop = img[y1:y2, x1:x2]
        h, w = crop.shape[:2]
        assert h > 30 and w > 30, f"{name} crop too small: {w}x{h}"
        cv2.imwrite(str(OUT / name), crop)
        print(f"{name}: {w}x{h} from {src}")

if __name__ == "__main__":
    main()
