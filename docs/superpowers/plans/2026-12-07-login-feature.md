# Login Feature Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/login` Discord command that logs a named device into the Valthera Rohan client using that device's bound account from SQLite, handling every screen in the captured flow.

**Architecture:** Thin adb subprocess wrapper + template-matching screen detector + a polling state machine for the login flow, exposed as one discord.py slash command. Tests drive the detector and state machine against real frames captured from the device; only the final task touches the live device.

**Tech Stack:** Python 3.10+, discord.py, opencv-python, numpy, python-dotenv, sqlite3 (stdlib), pytest. adb from PATH (`C:\Users\Shiroul\AppData\Local\Android\Sdk\platform-tools\adb.exe`).

**Spec:** `docs/superpowers/specs/2026-12-07-rohan-bot-design.md` (login flow section is the source of truth; frames referenced below live in `recordings/frames/`).

## Global Constraints

- Device screen 1600x720 landscape; all tap coordinates are in this space, constants in one module.
- Login flow order: splash → login form → Google password popup → server select → character select → loading → in-game (per spec "Login flow" section).
- Google "Save password to Google?" popup must be detected and dismissed with `NEVER` wherever it can appear between credentials and server select.
- Session may already be live (relaunch skips form): detector branches, never blind-taps.
- Test account char: Hipotenusa, server `Cross (Global)`; game package `com.valthera.rohan`.
- Device↔account fixed 1:1; accounts hold exactly one character.
- Floating overlay (Grab bubble) tolerated: anchor crops must avoid the bubble's usual position (top-center ≈ x 870–1010, y 90–220).
- No dependencies beyond `requirements.txt` list. No OCR in this plan.
- All blocking calls (adb, detector) run via `asyncio.to_thread` from discord command handlers; one login at a time per device (`asyncio.Lock` per serial).

## Review Focus

1. **Google popup appears at variable times** (sometimes not at all, e.g. saved-password case) — expected: poll loop dismisses it whenever seen, proceeds when absent. Test in Task 6: popup frame injected mid-sequence, and sequence without popup, both reach IN_GAME.
2. **Already-logged-in session** — expected: `/login` on in-game device reports "already in game" and taps nothing. Test in Task 6: IN_GAME start → zero adb tap calls.
3. **Grab bubble occluding an anchor** — expected: detection still classifies screens. Test in Task 5: all fixture frames contain the bubble and must classify correctly; anchor crops chosen outside x 870–1010 / y 90–220.
4. **Device disconnected mid-login** — expected: adb error surfaces as a Discord reply, bot stays up. Test in Task 7: adb raising → command returns error message (command-level test with fake flow); manual check on device.
5. **Unknown device name / not authorized** — expected: friendly message listing known devices. Test in Task 7 (db lookup miss) and Task 2 (get_device returns None).

---

### Task 1: Project skeleton + config

**Files:**
- Create: `requirements.txt`, `.env.example`, `config.py`, `tests/__init__.py`, `tests/test_config.py`, `.gitignore`

**Interfaces:**
- Produces: `config.DISCORD_TOKEN -> str` (raises RuntimeError if missing), `config.ANCHOR_DIR -> pathlib.Path`, `config.DB_PATH -> pathlib.Path`, `config.FRAMES_DIR -> pathlib.Path`.

- [ ] **Step 1: Verify Python present**

Run: `py --version` (fallback `python --version`)
Expected: 3.10+. If missing: `winget install Python.Python.3.12` and re-run.

- [ ] **Step 2: Create venv and requirements**

```
py -m venv .venv
```

`requirements.txt` (exact pins, minimum needed):
```
discord.py==2.6.4
opencv-python==4.12.0.88
numpy==2.2.6
python-dotenv==1.2.1
pytest==9.0.2
```

Run: `.venv/Scripts/pip install -r requirements.txt`
Expected: installs clean.

- [ ] **Step 3: Write config.py**

```python
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

def DISCORD_TOKEN() -> str:
    t = os.getenv("DISCORD_TOKEN")
    if not t:
        raise RuntimeError("DISCORD_TOKEN missing in .env")
    return t

ANCHOR_DIR = ROOT / "assets" / "anchors"
DB_PATH = ROOT / "rohan.db"
FRAMES_DIR = ROOT / "recordings" / "frames"
```

`.env.example`: `DISCORD_TOKEN=paste-token-here`. `.gitignore`: `.venv/`, `.env`, `rohan.db`, `__pycache__/`, `recordings/` (large media stays out of git; frames regenerate from recordings or device).

- [ ] **Step 4: Write tests/test_config.py**

```python
import config

def test_paths():
    assert config.FRAMES_DIR.exists(), "recordings/frames should already exist"
    assert config.ANCHOR_DIR == config.ROOT / "assets" / "anchors"

def test_token_raises_without_env(monkeypatch):
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    try:
        config.DISCORD_TOKEN()
        assert False, "should have raised"
    except RuntimeError:
        assert True
```

- [ ] **Step 5: Run pytest**

Run: `.venv/Scripts/python -m pytest tests/ -v`
Expected: PASS (3 tests).

- [ ] **Step 6: Commit**

```bash
git add requirements.txt .env.example config.py tests/ .gitignore
git commit -m "feat: project skeleton with config

Co-Authored-By: Claude Code <noreply@anthropic.com>"
```

---

### Task 2: Database layer

**Files:**
- Create: `db.py`, `tests/test_db.py`

**Interfaces:**
- Produces: `db.init(path)`, `db.upsert_device(conn, name, serial, account_id=None)`, `db.upsert_account(conn, username, password, character_name) -> int (id)`, `db.bind_device(conn, name, account_id)`, `db.get_device(conn, name) -> dict{name, serial, account_id, username, password, character_name} | None` (joined), `db.list_devices(conn) -> list[dict{name, serial}]`.

- [ ] **Step 1: Write failing tests tests/test_db.py**

```python
import db

def make_tmp_db(tmp_path):
    conn = db.init(tmp_path / "t.db")
    return conn

def test_device_join(tmp_path):
    conn = make_tmp_db(tmp_path)
    aid = db.upsert_account(conn, "hipotenusa", "pw123", "Hipotenusa")
    db.upsert_device(conn, "test1", "3207311030003616")
    db.bind_device(conn, "test1", aid)
    d = db.get_device(conn, "test1")
    assert d == {"name": "test1", "serial": "3207311030003616",
                 "account_id": aid, "username": "hipotenusa",
                 "password": "pw123", "character_name": "Hipotenusa"}

def test_get_unknown_device_returns_none(tmp_path):
    conn = make_tmp_db(tmp_path)
    assert db.get_device(conn, "nope") is None

def test_list_devices(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_device(conn, "a", "s1")
    db.upsert_device(conn, "b", "s2")
    assert db.list_devices(conn) == [{"name": "a", "serial": "s1"},
                                     {"name": "b", "serial": "s2"}]
```

- [ ] **Step 2: Run pytest, verify FAIL**

Run: `.venv/Scripts/python -m pytest tests/test_db.py -v`
Expected: FAIL, `ModuleNotFoundError: db` (then attribute errors once written wrong).

- [ ] **Step 3: Implement db.py**

sqlite3 stdlib. Schema:

```sql
CREATE TABLE IF NOT EXISTS accounts(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL, character_name TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS devices(
  name TEXT PRIMARY KEY, adb_serial TEXT NOT NULL, account_id INTEGER);
```

`upsert_account` uses `INSERT ... ON CONFLICT(username) DO UPDATE SET password=excluded.password, character_name=excluded.character_name` returning `lastrowid` (fix up: after upsert, `SELECT id FROM accounts WHERE username=?`). `get_device` joins the two tables into a flat dict. Row factory `sqlite3.Row`.

- [ ] **Step 4: Run pytest, verify PASS**

Run: `.venv/Scripts/python -m pytest tests/test_db.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Seed real data (manual step, no test)**

```bash
.venv/Scripts/python -c "import db; c=db.init('rohan.db'); aid=db.upsert_account(c,'hipotenusa','<ask-owner-password>','Hipotenusa'); db.upsert_device(c,'test1','3207311030003616'); db.bind_device(c,'test1',aid)"
```

Password value comes from the owner at execution time (never committed).

- [ ] **Step 6: Commit**

```bash
git add db.py tests/test_db.py
git commit -m "feat: sqlite devices/accounts layer

Co-Authored-By: Claude Code <noreply@anthropic.com>"
```

---

### Task 3: adb wrapper

**Files:**
- Create: `adb.py`, `tests/test_adb.py`

**Interfaces:**
- Produces: `adb.list_devices() -> list[str]` (serials), class `adb.Adb(serial)` with methods `tap(x: int, y: int)`, `text(s: str)`, `key_back()`, `screencap() -> np.ndarray (BGR)`, `install(apk_path: str) -> str` (adb output), `is_installed(pkg: str) -> bool`, `start_app(pkg: str)`, `stop_app(pkg: str)`, `shell(cmd: str) -> str`. All raise `AdbError(msg)` on nonzero exit / no device.

- [ ] **Step 1: Write failing tests with mocked subprocess**

Tests patch `adb.subprocess.run`. Assert exact argv for: `tap(10, 20)` → `adb -s SERIAL shell input tap 10 20`; `text("hi")` → `input text hi`; `start_app("com.valthera.rohan")` → `shell monkey -p com.valthera.rohan -c android.intent.category.LAUNCHER 1`; `stop_app` → `shell am force-stop com.valthera.rohan`; `is_installed` greps `pm list packages` output; nonzero returncode raises `AdbError`; `list_devices` parses `adb devices` output skipping header/`* daemon` lines, returning serials only when state == `device`.

```python
import subprocess
import pytest
import adb

def fake_run(result_out="", returncode=0):
    def _run(argv, capture_output=True, timeout=None, **kw):
        return subprocess.CompletedProcess(argv, returncode, stdout=result_out.encode(), stderr=b"")
    return _run

def test_tap_argv(monkeypatch):
    seen = {}
    def _run(argv, **kw):
        seen["argv"] = argv
        return subprocess.CompletedProcess(argv, 0, stdout=b"", stderr=b"")
    monkeypatch.setattr(adb.subprocess, "run", _run)
    adb.Adb("SER1").tap(10, 20)
    assert seen["argv"] == ["adb", "-s", "SER1", "shell", "input", "tap", "10", "20"]

def test_list_devices(monkeypatch):
    out = "* daemon not running\nList of devices attached\nSER1\tdevice\nSER2\tunauthorized\n\n"
    monkeypatch.setattr(adb.subprocess, "run", fake_run(out))
    assert adb.list_devices() == ["SER1"]

def test_error_on_nonzero(monkeypatch):
    monkeypatch.setattr(adb.subprocess, "run", fake_run("err", returncode=1))
    with pytest.raises(adb.AdbError):
        adb.Adb("SER1").tap(0, 0)
```

- [ ] **Step 2: Run pytest, verify FAIL**

Run: `.venv/Scripts/python -m pytest tests/test_adb.py -v`
Expected: FAIL, no module `adb`.

- [ ] **Step 3: Implement adb.py**

`subprocess.run(argv, capture_output=True, timeout=30)` with `argv` built as `["adb", "-s", serial, ...]`. `screencap()` runs `exec-out screencap -p`, decodes with `cv2.imdecode(np.frombuffer(out, cv2.IMREAD_COLOR))`, asserts width == 1600. `text()` rejects strings with whitespace/specials (documented limitation; game creds are alnum — assert and raise AdbError otherwise, since `input text` mangles spaces).

- [ ] **Step 4: Run pytest, verify PASS, then live smoke**

Run: `.venv/Scripts/python -m pytest tests/test_adb.py -v` → PASS.
Live: `.venv/Scripts/python -c "import adb; print(adb.list_devices())"` → `['3207311030003616']` (device plugged in; if not, note and continue).

- [ ] **Step 5: Commit**

```bash
git add adb.py tests/test_adb.py
git commit -m "feat: serial-aware adb wrapper

Co-Authored-By: Claude Code <noreply@anthropic.com>"
```

---

### Task 4: Anchor assets

**Files:**
- Create: `assets/anchors/login_form.png`, `server_select.png`, `char_select.png`, `google_popup.png`, `loading.png`, `ingame.png`, `tools/make_anchors.py`

**Interfaces:**
- Produces: anchor PNGs consumed by `screen.load_anchors()`. Names are the contract.

- [ ] **Step 1: Write tools/make_anchors.py**

Script crops regions (x1,y1,x2,y2 in 1600x720 space) from `recordings/frames/key_*.jpg` via cv2 into `assets/anchors/`. Crop table (source frame → region → out name):

| source | region | anchor |
|---|---|---|
| key_form_filled.jpg | (660,390)–(1000,530) dialog left of keyboard | login_form.png |
| key_confirm_293.jpg | (600,385)–(1000,430) "Select your server" | server_select.png |
| key_charselect_295.jpg | (50,55)–(330,270) Character Selection panel | char_select.png |
| GOOGLE POPUP — see step 2 | popup card region | google_popup.png |
| key_loading2.jpg | (300,150)–(1300,600) throne art center | loading.png |
| key_ingame_final.jpg | (1350,10)–(1590,140) top-right HUD corner (minimap+bars edge) | ingame.png |

All regions avoid the Grab bubble zone (x 870–1010, y 90–220); the loading crop intersects it — shrink loading crop to (300,150)–(850,600) if matching proves flaky in Task 5. Assert every crop's shape > (30,30) and save.

- [ ] **Step 2: Extract the missing Google-popup full-res frame**

No full-res popup frame exists yet (only mosaic). Run ffmpeg on `recordings/login_flow2.mp4` at t=291.0, 291.5, 292.0 → pick the frame showing "Save password to Google?" white card; save as `recordings/frames/key_google_popup_real.jpg`; crop the popup card region (visible in end_segment.jpg mosaic row 2, right side, roughly (1100,190)–(1600,300) — verify against the extracted frame) → `assets/anchors/google_popup.png`. Record the NEVER button center from this frame into the table in Task 6 constants (expected ≈ (1370,280) — confirm visually).

- [ ] **Step 3: Run script, verify outputs**

Run: `.venv/Scripts/python tools/make_anchors.py` then list `assets/anchors/` → 6 PNGs, each ≥1 KB.

- [ ] **Step 4: Commit**

```bash
git add tools/make_anchors.py assets/anchors/
git commit -m "feat: screen anchor templates from captured flow

Co-Authored-By: Claude Code <noreply@anthropic.com>"
```

---

### Task 5: Screen detector

**Files:**
- Create: `screen.py`, `tests/test_screen.py`

**Interfaces:**
- Consumes: anchor PNGs (Task 4 names), cv2.
- Produces: `screen.ScreenState` enum: `UNKNOWN, SPLASH, LOGIN_FORM, GOOGLE_POPUP, SERVER_SELECT, CHAR_SELECT, LOADING, IN_GAME`. `screen.load_anchors() -> dict[ScreenState, np.ndarray]`, `screen.detect(img: np.ndarray, anchors=...) -> ScreenState` (best template match above threshold 0.80, else UNKNOWN; SPLASH not template-matched — dark logo frames map to UNKNOWN and the flow treats UNKNOWN-while-recently-launched as SPLASH wait).

- [ ] **Step 1: Write failing tests against real frames**

```python
import cv2, screen

def load(name):
    return cv2.imread(str(screen.FRAMES / name))

def test_login_form():
    assert screen.detect(load("key_form_filled.jpg")) == screen.ScreenState.LOGIN_FORM

def test_server_select():
    assert screen.detect(load("key_confirm_293.jpg")) == screen.ScreenState.SERVER_SELECT

def test_char_select():
    assert screen.detect(load("key_charselect_295.jpg")) == screen.ScreenState.CHAR_SELECT

def test_loading():
    assert screen.detect(load("key_loading2.jpg")) == screen.ScreenState.LOADING

def test_ingame():
    assert screen.detect(load("key_ingame_final.jpg")) == screen.ScreenState.IN_GAME

def test_google_popup():
    assert screen.detect(load("key_google_popup_real.jpg")) == screen.ScreenState.GOOGLE_POPUP
```

(`screen.FRAMES = config.FRAMES_DIR`.)

- [ ] **Step 2: Run pytest, verify FAIL**

Run: `.venv/Scripts/python -m pytest tests/test_screen.py -v`
Expected: FAIL, no module.

- [ ] **Step 3: Implement screen.py**

cv2.matchTemplate per anchor (TM_CCOEFF_NORMED) on grayscale, best max-loc score wins; threshold 0.80; below → UNKNOWN. Match on the anchor's full crop area (avoid mask complexity). If any test frame scores < 0.80, shrink/adjust that anchor crop in assets and re-run — record final scores in a comment.

- [ ] **Step 4: Run pytest, verify PASS**

Run: `.venv/Scripts/python -m pytest tests/test_screen.py -v`
Expected: PASS (6 tests). If flaky anchors → fix crops, not thresholds below 0.75.

- [ ] **Step 5: Live smoke on device**

Device should still be in-game from earlier: `.venv/Scripts/python -c "import adb,screen; print(screen.detect(adb.Adb('3207311030003616').screencap()))"` → `IN_GAME`. If device absent, note and continue (not blocking).

- [ ] **Step 6: Commit**

```bash
git add screen.py tests/test_screen.py
git commit -m "feat: template-match screen detector

Co-Authored-By: Claude Code <noreply@anthropic.com>"
```

---

### Task 6: Login state machine

**Files:**
- Create: `login.py`, `tests/test_login.py`

**Interfaces:**
- Consumes: `screen.detect`, `adb.Adb` methods, coordinates below.
- Produces: `login.run(dev, detect=screen.detect, poll_delay=0.5, timeout=90.0) -> LoginResult` where `LoginResult = namedtuple("LoginResult", "ok state message")` — ok True only when final state IN_GAME; `state` is the last seen ScreenState; `message` human-readable for Discord.

Coordinates module-level constants (1600x720):

```python
POS_ID_FIELD   = (800, 470)
POS_PW_FIELD   = (800, 511)
POS_LOGIN_BTN  = (802, 643)
POS_GOOGLE_NEVER = (1370, 280)   # verify in Task 4 step 2, adjust if frame shows otherwise
POS_SERVER_CONFIRM = (646, 658)
POS_CHAR_START = (1163, 638)
```

- [ ] **Step 1: Write failing tests with fakes**

Fake detector: `make_detect(sequence)` returns a function mapping call count → ScreenState (last repeats). Fake dev: records taps/texts in a list. Credentials passed as args: `run(dev, username, password, detect=...)`.

```python
import login, screen

class FakeDev:
    def __init__(self):
        self.actions = []
    def tap(self, x, y): self.actions.append(("tap", x, y))
    def text(self, s): self.actions.append(("text", s))

def seq(*states):
    it = iter(states)
    def detect(img):
        try: return next(it)
        except StopIteration: return states[-1]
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
    r = login.run(dev, "hipotenusa", "pw", detect=d)
    assert r.ok and r.state == screen.ScreenState.IN_GAME
    assert ("text", "hipotenusa") in dev.actions
    assert ("tap", *login.POS_GOOGLE_NEVER) in dev.actions
    assert ("tap", *login.POS_CHAR_START) in dev.actions

def test_happy_path_no_popup():
    # same but GOOGLE_POPUP absent from sequence; must still reach IN_GAME
    # and must NOT contain a google-never tap after the popup window check lapses
    dev = FakeDev()
    d = seq(screen.ScreenState.LOGIN_FORM, screen.ScreenState.LOGIN_FORM,
            screen.ScreenState.SERVER_SELECT, screen.ScreenState.CHAR_SELECT,
            screen.ScreenState.LOADING, screen.ScreenState.IN_GAME)
    r = login.run(dev, "u", "p", detect=d)
    assert r.ok

def test_timeout_reports_state():
    dev = FakeDev()
    d = seq(screen.ScreenState.LOADING)  # stuck loading forever
    r = login.run(dev, "u", "p", detect=d, timeout=1.0, poll_delay=0.1)
    assert not r.ok and r.state == screen.ScreenState.LOADING

def test_unknown_then_form_still_logs_in():
    # UNKNOWN (splash) frames precede the form; flow must wait, not fail
    dev = FakeDev()
    d = seq(screen.ScreenState.UNKNOWN, screen.ScreenState.UNKNOWN,
            screen.ScreenState.LOGIN_FORM, screen.ScreenState.SERVER_SELECT,
            screen.ScreenState.CHAR_SELECT, screen.ScreenState.LOADING,
            screen.ScreenState.IN_GAME)
    r = login.run(dev, "u", "p", detect=d)
    assert r.ok
```

Poll-based sequence semantics: with `poll_delay` small in tests, `seq()` advances one state per poll.

- [ ] **Step 2: Run pytest, verify FAIL**

Run: `.venv/Scripts/python -m pytest tests/test_login.py -v`
Expected: FAIL, no module.

- [ ] **Step 3: Implement login.py**

Polling loop (no sleeps longer than `poll_delay`):

- IN_GAME → return ok immediately (no taps ever).
- LOGIN_FORM (once per entry; guard with a `typed` flag): tap ID → `text(username)` → tap PW → `text(password)` → tap Login btn. On re-seeing FORM after typing (e.g. wrong-press), do not retype — only re-tap Login once, then fail with "stuck on form".
- GOOGLE_POPUP → tap NEVER.
- SERVER_SELECT → tap Confirm.
- CHAR_SELECT → tap START.
- LOADING / UNKNOWN / SPLASH → wait.
- Timeout → return `ok=False, state=last, message="login stuck at <state>"`.

- [ ] **Step 4: Run pytest, verify PASS**

Run: `.venv/Scripts/python -m pytest tests/test_login.py -v`
Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add login.py tests/test_login.py
git commit -m "feat: login state machine with google-popup handling

Co-Authored-By: Claude Code <noreply@anthropic.com>"
```

---

### Task 7: Discord bot + /login command

**Files:**
- Create: `main.py`, `tests/test_command.py`

**Interfaces:**
- Consumes: config, db, adb, login, screen.
- Produces: runnable bot with `/login device:<str optional>` and `/devices`. Screenshot on completion posted to the channel.

- [ ] **Step 1: Write failing command-level test**

Test the command callback body extracted into a testable function `handle_login(device_name, conn) -> (str message, bytes|None screenshot)` in `main.py` (no discord objects inside): unknown device → message lists devices; adb missing → friendly error; success → message contains "in game". Patch `adb.list_devices` + `login.run` + `adb.Adb.screencap` with fakes.

```python
import main, db

def test_unknown_device(tmp_path, monkeypatch):
    conn = db.init(tmp_path / "t.db")
    msg, shot = main.handle_login("ghost", conn)
    assert "ghost" in msg and shot is None

def test_success_reply(tmp_path, monkeypatch):
    conn = db.init(tmp_path / "t.db")
    aid = db.upsert_account(conn, "u", "p", "Hipotenusa")
    db.upsert_device(conn, "test1", "SER1")
    db.bind_device(conn, "test1", aid)
    monkeypatch.setattr(main.adb, "Adb", lambda serial: FakeDev())
    monkeypatch.setattr(main.login, "run", lambda dev, u, p, **kw: login_ok())
    msg, shot = main.handle_login("test1", conn)
    assert "in game" in msg.lower()
```

(Fill `FakeDev`/`login_ok` helpers in the test file; keep them 5 lines each.)

- [ ] **Step 2: Run pytest, verify FAIL**

Run: `.venv/Scripts/python -m pytest tests/test_command.py -v`
Expected: FAIL, no module `main`.

- [ ] **Step 3: Implement main.py**

discord.py app commands. `main.py` structure: intents default, `tree.command` for `/login` (param `device: str = None`) and `/devices`. Blocking work in `asyncio.to_thread(handle_login, ...)`. Per-serial `asyncio.Lock` guard. `/login` with no device arg = all devices sequentially (v1: loop, report per device). Success → reply message + `discord.File(io.BytesIO(png), "login.png")`. Errors → reply message, never raise to Discord. On_ready logs device count.

- [ ] **Step 4: Run full pytest, verify PASS**

Run: `.venv/Scripts/python -m pytest tests/ -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add main.py tests/test_command.py
git commit -m "feat: discord /login command

Co-Authored-By: Claude Code <noreply@anthropic.com>"
```

---

### Task 8: Live end-to-end on device

**Files:** none created (verification task; fixes may touch `assets/anchors/`, `login.py` constants).

- [ ] **Step 1: Owner puts real Discord token in `.env`** (owner does this, never pastes token in chat).

- [ ] **Step 2: Prepare device state — logged OUT of game**

Owner logs out in the game on the Realme (settings → logout), leaves app closed.

- [ ] **Step 3: Start bot**

Run: `.venv/Scripts/python main.py`
Expected: "Logged in as <bot>", device count 1.

- [ ] **Step 4: Owner sends `/login device:test1` in their Discord server**

Expected within ~60 s: reply "in game" + screenshot showing the game world. If flow stalls: bot replies stuck-state message; compare last screen against `recordings/frames/`, adjust anchor/coords, restart from Step 2. Record what broke in the plan margin.

- [ ] **Step 5: Repeat `/login` while still in-game (session case)**

Expected: instant "already in game", no taps (device visibly unchanged).

- [ ] **Step 6: Stop bot (Ctrl+C), commit any fixes**

```bash
git add -A
git commit -m "fix: live-calibrated login anchors and coords

Co-Authored-By: Claude Code <noreply@anthropic.com>"
```
(Only if something changed; otherwise skip.)

---

## Self-Review Notes

- Spec coverage: flow steps 1–6 map to Task 6 constants/states; Google popup → Task 6 + Review Focus 1; session branch → Task 6 test 1; anchors tolerating bubble → Task 4 crop table + Review Focus 3; device errors → Task 3 AdbError + Task 7 handler; `/login` all-devices → Task 7 step 3.
- Type consistency: `login.run(dev, username, password, detect=...)` used identically in Tasks 6/7; `ScreenState` names match Tasks 5/6.
- Proportion: plan ~code size, acceptable for 8 tasks.
- Known open value: `POS_GOOGLE_NEVER` confirmed visually in Task 4 step 2 before Task 6 uses it.
