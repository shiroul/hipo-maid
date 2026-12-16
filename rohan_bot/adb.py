import collections
import subprocess
import time

import cv2
import numpy as np

TIMEOUT = 30

class AdbError(Exception):
    pass

# per-serial log of mutating commands (taps/swipes/launches), newest last
_CMD_LOGS = {}
_MUTATING = ("input", "am", "monkey", "svc", "cmd", "install", "uninstall")

def recent_cmds(serial, n=5):
    """Last n mutating commands sent to a device, as readable strings."""
    return list(_CMD_LOGS.get(serial, ()))[-n:]

def _run(argv):
    try:
        p = subprocess.run(argv, capture_output=True, timeout=TIMEOUT)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise AdbError(f"adb error: {' '.join(argv)}: {e}") from e
    if p.returncode != 0:
        raise AdbError(f"adb failed ({p.returncode}): {p.stderr.decode(errors='replace').strip()}")
    if len(argv) > 3 and argv[0] == "adb" and argv[1] == "-s" and any(
            m in argv for m in _MUTATING):
        serial = argv[2]
        _CMD_LOGS.setdefault(serial, collections.deque(maxlen=8)).append(
            " ".join(argv[3:]))
    return p.stdout

def list_devices():
    out = _run(["adb", "devices"]).decode()
    serials = []
    for line in out.splitlines():
        parts = line.strip().split("\t")
        if len(parts) == 2 and parts[1] == "device":
            serials.append(parts[0])
    return serials

class Adb:
    def __init__(self, serial):
        self.serial = serial

    def _argv(self, *args):
        return ["adb", "-s", self.serial, *args]

    def shell(self, cmd):
        return _run(self._argv("shell", cmd)).decode()

    def tap(self, x, y):
        _run(self._argv("shell", "input", "tap", str(x), str(y)))

    def text(self, s):
        if not s or any(c.isspace() or not c.isalnum() for c in s):
            raise AdbError("input text supports alnum only, got: %r" % s)
        _run(self._argv("shell", "input", "text", s))

    def swipe(self, x1, y1, x2, y2, ms):
        _run(self._argv("shell", "input", "swipe",
                        str(x1), str(y1), str(x2), str(y2), str(ms)))

    def key_back(self):
        _run(self._argv("shell", "input", "keyevent", "4"))

    def wake(self):
        """Keep screen on while plugged in. If asleep: wake + dismiss screensaver.
        Dismiss a non-secure keyguard (fresh-setup phones sit locked; the game
        would launch behind the lock screen). Never taps into the game world
        on an already-awake, unlocked device."""
        _run(self._argv("shell", "svc", "power", "stayon", "usb"))
        power = _run(self._argv("shell", "dumpsys", "power")).decode(errors="replace")
        if "mWakefulness=Awake" not in power:
            _run(self._argv("shell", "input", "keyevent", "224"))  # WAKEUP
            time.sleep(1.0)  # let the screen come up before dismissing
            _run(self._argv("shell", "input", "tap", "720", "360"))  # 'tap to return'
        policy = _run(self._argv("shell", "dumpsys", "window", "policy")).decode(errors="replace")
        if "showing=true" in policy:
            _run(self._argv("shell", "input", "keyevent", "82"))  # MENU dismisses non-secure lock

    def screencap(self):
        raw = _run(self._argv("exec-out", "screencap", "-p"))
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise AdbError("screencap returned undecodable data")
        if img.shape[0] == 1600 and img.shape[1] == 720:
            img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)  # portrait home screen
        if img.shape[1] != 1600:
            raise AdbError("expected 1600-wide screen, got %dx%d" % (img.shape[1], img.shape[0]))
        return img

    def install(self, apk_path):
        return _run(self._argv("install", "-r", apk_path)).decode()

    def uninstall(self, pkg):
        return _run(self._argv("uninstall", pkg)).decode()

    def is_installed(self, pkg):
        out = _run(self._argv("shell", "pm", "list", "packages", pkg)).decode()
        return f"package:{pkg}" in out

    def start_app(self, pkg):
        # monkey hangs on this device; resolve the launcher activity and am start it
        out = _run(self._argv("shell", "cmd", "package", "resolve-activity",
                              "--brief", "-c", "android.intent.category.LAUNCHER", pkg)).decode()
        component = out.strip().splitlines()[-1] if out.strip() else ""
        if "/" not in component:
            raise AdbError(f"no launcher activity found for {pkg}: {component!r}")
        _run(self._argv("shell", "am", "start", "-n", component))

    def stop_app(self, pkg):
        _run(self._argv("shell", "am", "force-stop", pkg))
