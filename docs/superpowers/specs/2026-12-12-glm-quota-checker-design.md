# Design — GLM quota checker (/hipomaid usage)

Date: 2026-12-12 · Status: PLAN — review pending, execution gated on owner `go`
Source: HQ /chat 21:05-21:24 (research approved, option 1 chosen: unofficial
endpoint with stored key)

## Intent

On-demand answer to "how much GLM limit do I have left" from Discord, without a
browser. Z.ai has no official quota API (research 2026-12-12); the community
uses an undocumented read-only endpoint. Owner explicitly approved using it
(option 1), accepting it may break silently if Z.ai changes it.

## Behavior

`/hipomaid usage` — owner-gated (it triggers a network call with the stored key).

1. Read the GLM api key from 9router's local db (read-only sqlite query:
   `%APPDATA%\9router\db\data.sqlite` → `providerConnections` where
   `provider='glm'` → `data.apiKey`). Key is NEVER logged, echoed, or stored
   in the repo.
2. `GET https://api.z.ai/api/paas/v4/usage` — `Authorization: Bearer <key>`;
   if 401/403, one retry with `x-api-key: <key>` (community auth shapes vary).
   Timeout 10s.
3. Parse the response: extract per-window usage/remaining fields when
   recognizable; otherwise post a trimmed raw JSON (≤1500 chars) so nothing is
   silently lost while we learn the real shape.
4. Failures → short error line: "quota endpoint failed (unofficial - may have
   changed); check z.ai/model-api".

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
4. SETUP.md: command table row (`/hipomaid usage` — owner-only, unofficial).

## Non-goals

- No caching, no scheduled polling (on-demand only).
- No key storage in repo/env — always read live from 9router's db.
- No support for other providers (claude/codex already handled by 9router itself).

## Success criteria

- `/hipomaid usage` returns either parsed quota fields or trimmed raw JSON —
  never the api key, never a stack trace.
- Endpoint failure → graceful one-line error.
- Suite green (77 → 78).
