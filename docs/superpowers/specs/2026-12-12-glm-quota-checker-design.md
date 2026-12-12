# Design — GLM quota checker (/limit)

Date: 2026-12-12 · Status: PLAN — review pending, execution gated on owner `go`
Source: HQ /chat 21:05-21:24 (research approved, option 1 chosen: unofficial
endpoint with stored key)

## Intent

On-demand answer to "how much GLM limit do I have left" from Discord, without a
browser. Z.ai has no official quota API (research 2026-12-12); the community
uses an undocumented read-only endpoint. Owner explicitly approved using it
(option 1), accepting it may break silently if Z.ai changes it.

## Behavior

`/limit` — owner-gated (owner renamed from the planned /hipomaid usage group at build approval) (it triggers a network call with the stored key).
Output is **ephemeral** (owner-private). Interaction opened with
`await interaction.response.defer()` immediately (call can take ~20s); result
via `interaction.followup.send(..., ephemeral=True)` — 3s rule per install_cmd
precedent.

1. Read the GLM api key from 9router's local db (read-only sqlite query:
   `%APPDATA%\9router\db\data.sqlite` → `providerConnections` where
   `provider='glm'` → `data.apiKey` — parse picks ONLY apiKey from the data
   JSON). Key is NEVER logged, echoed, or stored in the repo. URI built with
   `Path.as_uri() + "?mode=ro"` (space-proof; NOT immutable=1 — live WAL db).
2. `GET https://api.z.ai/api/paas/v4/usage` — `Authorization: Bearer <key>`;
   if 401/403, one retry with `x-api-key: <key>`. Timeout 10s **per request**.
   Sync stdlib urllib (no requests/httpx in venv) run via
   `await asyncio.to_thread(fetch_glm_usage)` — the event loop must never block
   on the 10-20s call.
3. Parse via pure `parse_glm_usage(payload: dict) -> str`: extract per-window
   usage/remaining fields when recognizable; otherwise trimmed raw JSON
   (≤1500 chars) so nothing is silently lost while we learn the real shape.
4. Failures → **static** one-line error: "quota endpoint failed (unofficial -
   may have changed); check z.ai/model-api". Typed excepts only
   (`sqlite3.Error`, `URLError`/`OSError`, `TimeoutError`, `ValueError`/
   `KeyError`) — **no `{e}` interpolation anywhere** in replies or logs
   (key-leak audit condition).

## Approaches considered

- **Unofficial endpoint + stored key** ✅ chosen (owner-approved; only programmatic path that exists).
- Scraping the web dashboard — fragile, auth-heavy, rejected.
- 9router's own quota service — impossible: no GLM handler in this build (research finding).

## Files

1. `features/agent_chat.py`: `fetch_glm_usage()` (sqlite read + HTTP GET +
   tolerant parse, key never leaves the function), `usage_cmd` in a NEW
   `app_commands.Group(name="hipomaid")` registered once (group pattern per
   restructure design; import placement at bottom of bot.py).
2. `bot.py`: register the hipomaid group.
3. `tests/test_agent_chat.py`: pure parse test with a sample payload.
4. SETUP.md: command table row (`/limit` — owner-only, unofficial endpoint).

## Non-goals

- No caching, no scheduled polling (on-demand only).
- No key storage in repo/env — always read live from 9router's db.
- No support for other providers (claude/codex already handled by 9router itself).

## Success criteria

- `/hipomaid usage` returns either parsed quota fields or trimmed raw JSON —
  never the api key, never a stack trace.
- Endpoint failure → graceful one-line error.
- Suite green (77 → 78).

## Review verdict (agent, 2026-12-12)

SAFE TO EXECUTE. Reviewer live-tested the sqlite read against the real router db
(1 glm row, data.apiKey present, WAL mode — read-only connect OK while running).
Amendments folded above: defer+followup (I1), asyncio.to_thread off-loop (I2),
typed excepts + static failure line (key-leak condition), as_uri() space-proof
URI, per-request timeout, ephemeral output. Confirmed: no requests/httpx in venv
(urllib in to_thread); group pattern mirrors rohan.py; owner_only import
placement safe (bot.py:68 before agent_chat import at :106).
