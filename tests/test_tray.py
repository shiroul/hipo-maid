import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.tray import parse_status

SAMPLE_RUNNING = """
Folder: \
TaskName:                             Hipomaid
Status:                               Running
Run As User:                          Shiroul
"""
SAMPLE_READY = SAMPLE_RUNNING.replace("Running", "Ready")

def test_parse_status():
    assert parse_status(SAMPLE_RUNNING) is True
    assert parse_status(SAMPLE_READY) is False
    assert parse_status("") is False  # schtasks failure = treat as down
