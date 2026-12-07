import subprocess

import cv2
import numpy as np

TIMEOUT = 30

class AdbError(Exception):
    pass

def _run(argv):
    try:
        p = subprocess.run(argv, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise AdbError(f"adb timed out: {' '.join(argv)}") from e
    if p.returncode != 0:
        raise AdbError(f"adb failed ({p.returncode}): {p.stderr.decode(errors='replace').strip()}")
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

    def key_back(self):
        _run(self._argv("shell", "input", "keyevent", "4"))

    def wake(self):
        """Keep screen on while plugged in, wake it, dismiss any screensaver."""
        _run(self._argv("shell", "svc", "power", "stayon", "usb"))
        _run(self._argv("shell", "input", "keyevent", "224"))  # WAKEUP
        _run(self._argv("shell", "input", "tap", "720", "360"))  # 'tap to return'

    def screencap(self):
        raw = _run(self._argv("exec-out", "screencap", "-p"))
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise AdbError("screencap returned undecodable data")
        if img.shape[1] != 1600:
            raise AdbError("expected 1600-wide screen, got %d" % img.shape[1])
        return img

    def install(self, apk_path):
        return _run(self._argv("install", "-r", apk_path)).decode()

    def is_installed(self, pkg):
        out = _run(self._argv("shell", "pm", "list", "packages", pkg)).decode()
        return f"package:{pkg}" in out

    def start_app(self, pkg):
        _run(self._argv("shell", "monkey", "-p", pkg,
                        "-c", "android.intent.category.LAUNCHER", "1"))

    def stop_app(self, pkg):
        _run(self._argv("shell", "am", "force-stop", pkg))
