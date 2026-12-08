# Goto Feature Implementation Plan

> **REVISION B (2026-12-08, live probes):** the World Map flow below is INVALIDATED —
> world-map/minimap taps do not walk; GROUND tap walks one screen; JOYSTICK hold = continuous
> run (the cheap primitive); no hold-run on ground. Final design: route = joystick segments
> (direction + seconds) with minimap-appearance checkpoints per segment; portal stone leg
> (bag, fixed slot — owner setup pending) teleports near the spot first. Tasks below are
> superseded by Tasks R1–R4 in this revision; Task 1 (places table) stays (unused, kept).

## Revision B tasks

### Task R1: routes table + joystick primitive
- `db.routes` table: `routes(name TEXT PRIMARY KEY, steps_json TEXT NOT NULL)`; `upsert_route`, `get_route -> dict{name, steps}|None`, `list_routes`. TDD.
- `goto.hold(dev, direction, secs)` — joystick drag-hold: swipe from joystick center (125,610) to offset (direction × 55px), duration = secs. Directions: up/down/left/right. TDD (argv).

### Task R2: route runner (rewrites goto.py)
- `GotoResult` stays. `run_route(dev, steps, checkpoints_dir, detect=..., poll_delay=0.5, seg_timeout=None) -> GotoResult`.
- Per step: hold → poll minimap crop vs checkpoint (matchTemplate ≥ 0.85) until arrival or timeout (3×secs+20s) → one re-hold on timeout → second failure = abort with screenshot-worthy state.
- SCREEN_SAVER dismissal at start (center tap), not-in-game fails fast (handler chains login).
- Minimap crop = `[30:210, 1250:1460]` (proven coordinates).
- TDD with scripted fake screencaps returning synthetic minimap arrays.

### Task R3: record_route.py
- `python tools/record_route.py <name> [serial]` — cv2 window, live screencap refresh.
  Keys: `w/a/s/d` = append 1s segment + execute; uppercase (shift) = 3s; `Space` = save
  checkpoint for last segment; `ESC` = save route to db + checkpoints to
  `assets/routes/<name>/`. No unit tests (interactive); usage smoke.

### Task R4: /goto wiring + live calibration
- `handle_goto(place, device, conn)` → resolve device (existing) → route lookup → login-chain → `run_route` → screenshot reply. `/routes` command. Unknown-place reply lists routes.
- Live: I record a short calibration route programmatically, replay it twice (checkpoint verification), then owner records a real route when ready.

---


> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/goto <place>` moves the device's character to an owner-recorded spot on the World Map overlay, then screenshots to Discord for arrival verification.

**Architecture:** Extend the existing stack — places table in SQLite, WORLD_MAP screen anchor, a small polling flow in `goto.py` (open map → verify → tap place → close → wait), a screenshot-click recorder tool, and one new Discord command. Same layering as login: no discord imports below `main.py`.

**Tech Stack:** unchanged — Python 3.13, discord.py, opencv-python, sqlite3, pytest.

**Spec:** `docs/superpowers/specs/2026-12-07-rohan-bot-design.md` goal #4 (rewritten 2026-12-08). Evidence frames: `recordings/frames/mv_79.jpg` (World Map open), login flow already live-verified.

## Global Constraints

- World Map overlay layout fixed on 1600x720; minimap tap ≈ (1355,120) opens it; close X ≈ (1165,48).
- Owner must disable/move the Grab floating bubble before live use — it intercepts taps (twice observed 2026-12-07).
- `/goto` = move only; farm start NOT in scope.
- Reposition on explicit order only; arrival verified by owner via screenshot, not detected.
- If device not IN_GAME when `/goto` runs: run login first (reuse `login.run`), then move.
- Anchors avoid the bubble's known haunts; MAP_OPEN anchor from the map title strip (y ≤ 60).

## Review Focus

1. **Map open is flaky** (observed: minimap tap opened it once, not the next time) — expected: goto polls for MAP_OPEN and re-taps up to 3 times before failing. Test in Task 3.
2. **Character not in game when /goto arrives** — expected: login runs first, then move; no "can't find map" error. Test in Task 3 (flow given a pre-login sequence) and Task 5 (handler calls login on non-IN_GAME).
3. **Unknown place name** — expected: reply lists recorded places. Test in Task 5.
4. **Destination on unwalkable terrain / disconnected path** — expected: not detectable in v1; wait elapses, screenshot shows wherever the char got to. No test — documented behavior; owner judges from screenshot.
5. **Map already open when /goto runs** — expected: flow must not close-and-reopen blindly; if WORLD_MAP already detected, skip the open step. Test in Task 3.

---

### Task 1: places table

**Files:**
- Modify: `db.py`, `tests/test_db.py`

**Interfaces:**
- Produces: `db.upsert_place(conn, name, map_x, map_y)`, `db.get_place(conn, name) -> dict{name, map_x, map_y} | None`, `db.list_places(conn) -> list[dict{name}]`.

- [ ] **Step 1: Write failing tests tests/test_db.py (append)**

```python
def test_place_roundtrip(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_place(conn, "einhoren", 700, 400)
    assert db.get_place(conn, "einhoren") == {"name": "einhoren", "map_x": 700, "map_y": 400}

def test_place_upsert_overwrites(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_place(conn, "einhoren", 700, 400)
    db.upsert_place(conn, "einhoren", 750, 420)
    assert db.get_place(conn, "einhoren")["map_x"] == 750

def test_get_unknown_place_returns_none(tmp_path):
    conn = make_tmp_db(tmp_path)
    assert db.get_place(conn, "nope") is None

def test_list_place_names(tmp_path):
    conn = make_tmp_db(tmp_path)
    db.upsert_place(conn, "b", 1, 2)
    db.upsert_place(conn, "a", 3, 4)
    assert db.list_places(conn) == [{"name": "a"}, {"name": "b"}]
```

- [ ] **Step 2: Run pytest, verify FAIL**

Run: `.venv/Scripts/python -m pytest tests/test_db.py -v` → FAIL, no attribute.

- [ ] **Step 3: Implement** — add `places(name TEXT PRIMARY KEY, map_x INTEGER, map_y INTEGER)` to `_SCHEMA`; functions mirror existing style.

- [ ] **Step 4: Run pytest, verify PASS** (full suite).

- [ ] **Step 5: Commit** `feat: places table`

---

### Task 2: WORLD_MAP anchor

**Files:**
- Modify: `tools/make_anchors.py`, `screen.py`, `tests/fixtures/` (add `map_open.jpg`), `tests/test_screen.py`

**Interfaces:**
- Produces: `screen.ScreenState.WORLD_MAP`; MAP_OPEN detection ≥0.8 on fixture.

- [ ] **Step 1: Copy fixture** — crop of `recordings/frames/mv_79.jpg` top strip `(430,30)–(1170,65)` ("World Map" title bar; above the bubble zone) → save full frame as `tests/fixtures/map_open.jpg` (full 1600x720 frame, not the crop).

- [ ] **Step 2: Add crop row** to `tools/make_anchors.py`: `"tests/fixtures/map_open.jpg": (430,30,1170,65, "world_map.png")` — note source dir differs; give the table a path-robust lookup (try fixtures dir for this one).

- [ ] **Step 3: Add ScreenState.WORLD_MAP + anchor file mapping** in `screen.py`.

- [ ] **Step 4: Write failing test** `test_world_map()` in test_screen.py → RED (anchor missing) → regenerate anchors → GREEN. Also assert `login_form` fixture frame does NOT classify as WORLD_MAP (title strip absent there) — add to the same test file: `assert screen.detect(load("key_form_filled.jpg")) != screen.ScreenState.WORLD_MAP`.

- [ ] **Step 5: Full suite GREEN. Commit** `feat: world map screen anchor`

---

### Task 3: goto flow

**Files:**
- Create: `goto.py`, `tests/test_goto.py`

**Interfaces:**
- Consumes: `screen.ScreenState`, taps.
- Produces: `goto.run(dev, map_x, map_y, detect=screen.detect, poll_delay=0.5, timeout=120.0, walk_seconds=45.0) -> goto.GotoResult` — namedtuple `(ok, state, message)`. Behavior:
  - detect IN_GAME + map closed → tap minimap (POS_MINIMAP = (1355,120)), poll for WORLD_MAP, re-tap up to 3 attempts
  - already WORLD_MAP → skip opening
  - map open → tap (map_x, map_y) once → tap POS_MAP_CLOSE = (1165,48) → sleep walk_seconds in poll_delay slices → screenshot final state → ok if still IN_GAME-ish (final detect in {IN_GAME, WORLD_MAP} → ok with message "moved, verify on screenshot"; else fail message)
  - never opens map after 3 attempts → fail "world map did not open"
  - not IN_GAME and not WORLD_MAP at start (LOGIN_FORM etc.) → return fail "not in game — run /login first" (command layer chains login → goto; keeps goto single-purpose)

- [ ] **Step 1: Write failing tests with fakes** (FakeDev records taps + scripted detect sequence, same pattern as tests/test_login.py):
  - `test_happy_path`: IN_GAME → WORLD_MAP → WORLD_MAP → IN_GAME(final): assert minimap tap, place tap, close tap, ok
  - `test_map_already_open`: WORLD_MAP first → no minimap tap in actions
  - `test_map_open_retries`: IN_GAME, IN_GAME, IN_GAME (minimap taps), then WORLD_MAP → exactly 3 minimap taps, then proceeds to ok
  - `test_map_never_opens`: IN_GAME forever with timeout small → fail "world map did not open"
  - `test_not_in_game_fails_fast`: LOGIN_FORM first → fail, no taps at all

- [ ] **Step 2: RED** (no module) → **Step 3: implement** → **Step 4: full suite GREEN**

- [ ] **Step 5: Commit** `feat: goto flow`

---

### Task 4: place recorder tool

**Files:**
- Create: `tools/record_place.py`

**Interfaces:**
- Produces: CLI `python tools/record_place.py <name>` — screencaps device (first arg serial, default test serial), shows window, first click = destination point, saves to rohan.db places, prints confirmation. No tests (interactive cv2 window); import smoke only.

- [ ] **Step 1: Implement** using cv2.setMouseCallback; `--` minimal.
- [ ] **Step 2: Import smoke:** `.venv/Scripts/python -c "import tools.record_place"` won't work (tools not a package) — run `python tools/record_place.py --help` → prints usage, exits.
- [ ] **Step 3: Commit** `feat: place recorder tool`

---

### Task 5: Discord /goto + /places

**Files:**
- Modify: `main.py`, `tests/test_command.py`

**Interfaces:**
- Produces: `handle_goto(place, device, conn) -> (message, png|None)`; `/goto <place> [device]` command; `/places` command listing names.

- [ ] **Step 1: Failing tests (append tests/test_command.py)**: unknown place → message lists places (monkeypatch db.list_places); not-in-game path → monkeypatch main.login.run returning ok + goto.run recording it was called after login; success → message contains "moved". FakeDev extended with `tap` recording.

- [ ] **Step 2: RED → implement handler**: `handle_goto`: device resolution identical to handle_login (reuse a small `_resolve_device(device, conn)` helper extracted from handle_login — refactor both to use it); if login.run needed, call then goto.run; `goto` param autocomplete from db.list_places. Command layer: same lock pattern, `asyncio.to_thread`, optional `walk_seconds: int = 60` param passed through.

- [ ] **Step 3: Full suite GREEN. Commit** `feat: discord /goto command`

---

### Task 6: Live calibration (module-style, Discord optional)

**Files:** fixes may touch anchors/coords.

- [ ] **Step 1: Owner disables/drags away Grab bubble on the Realme.**
- [ ] **Step 2: Owner records 2 places** via `tools/record_place.py` (e.g. near current spot, one farther).
- [ ] **Step 3: Run** `.venv/Scripts/python -c "...goto.run(dev, <place pixels>)..."` — char walks; screenshot saved; owner confirms arrival by eye.
- [ ] **Step 4: Repeat /goto-style run while map already open + while logged out (chained login→goto).**
- [ ] **Step 5: Commit fixes** if any, else skip.

---

## Self-Review Notes

- Spec coverage: goal #4 rewritten 2026-12-08 maps to Tasks 1–5; bubble constraint → Task 6 step 1 + Review Focus 1; login-then-move → Review Focus 2, Task 3/5 tests.
- Type consistency: GotoResult mirrors LoginResult shape; `_resolve_device` extraction keeps handle_login behavior identical (existing tests must stay green).
- Review Focus 4 (unwalkable) intentionally untested — v1 contract is owner-verifies-screenshot.
