# Phase 2 Tasks — Python Agent, Telemetry & Offline Sync

**Project:** فني حاسوب ذكي (Smart PC Technician — MVP v1.0)  
**Phase:** Phase 2 of 6 (`Agent, Telemetry & Offline Sync`)  
**Prerequisite:** Phase 1 Completed (see `tasks-phase1.md`)  
**Sources of Truth:** `docs/master-plan.md` (§3 Phase 2), `docs/architecture.md` (§6.2, §7.2, §9), `docs/api-contract.md` (§5, §6.1–6.2), `docs/backend-plan.md` (§7 Phase 2, §9), `docs/frontend-plan.md` (§7, §8 Phase 2), `docs/infra-plan.md` (§4.3, §6, §9.1), `docs/ai-workflow.md`

---

## Phase 2 Goal & Guardrails

Activate real periodic monitoring, Windows event reading, and software/update tracking on **Windows 11**, buffer telemetry locally in SQLite during internet outages with original `occurredAt` timestamps, and sync idempotently to FastAPI + Supabase PostgreSQL:
- **Sensor Honesty (`FR-03`, `14`):** Never fabricate battery or temperature values; emit `null` with `batteryStatus: "unavailable"` / `temperatureStatus: "unavailable"` when sensors cannot be read reliably.
- **No Fabricated `ressources/` Content (`ai-workflow.md` §5.2):** Keep Windows `Event IDs` and software collection filters data-driven/configurable until approved `ressources/` definitions are supplied; scrub any sensitive personal data from event summaries.
- **Least Privilege (`Cahier_charge.md` §16, `infra-plan.md` §6):** Run the Agent monitoring service with minimum permissions required to read telemetry and allowed event logs.
- **Idempotent Sync (`FR-10`, `8.1`):** Preserve original `occurredAt` separate from server `syncedAt`, and deduplicate strictly via `batchId` (`sync_queue`) and `(device_id, client_record_id)`.

---

## 1. Companion Agent (`agent/` — Windows 11)

- [ ] **P2-AG-01: Build background monitoring service (`agent/src/service/`)**
  - Implement least-privilege monitoring loop/service runner scheduling metric sampling, event collection, software/update checks, heartbeats, and batch sync without requiring permanent admin rights.
  - Ensure clean startup/shutdown handling and safe configuration loading (reading DPAPI credentials from `storage/credentials.py`).
- [ ] **P2-AG-02: Implement performance metrics collector (`agent/src/collectors/metrics.py`)**
  - Collect CPU %, RAM % / used MB / total MB, storage used % / free GB.
  - Read battery % and temperature °C only when reliable Windows sensors/APIs report them; otherwise explicitly set `null` and `"unavailable"` (`batteryStatus` / `temperatureStatus`).
  - Assign a unique `clientRecordId` (`UUID v4`) and `occurredAt` (`ISO 8601 UTC`) to every sample.
- [ ] **P2-AG-03: Implement Windows events collector (`agent/src/collectors/events.py`)**
  - Read Windows Event Logs / error logs within the approved, configurable scope (`logSource`, `eventCode`, `severity`, `providerName`, sanitized `summary`).
  - Strip/scrub sensitive user paths, tokens, or personal information before queuing; assign `clientRecordId` and original `occurredAt`.
- [ ] **P2-AG-04: Implement software & updates collector (`agent/src/collectors/software.py`)**
  - Detect installed/updated/removed software (`softwareChanges`: `action` `"installed" | "removed" | "updated"`, `softwareName`, `version`, `publisher`) and Windows/driver updates (`softwareUpdates`: `updateType` `"os" | "driver" | "system_component"`, `title`, `version`, `status` `"installed" | "pending" | "failed"`) within approved scope.
  - Assign `clientRecordId` and original `occurredAt` to each detected change.
- [ ] **P2-AG-05: Implement offline SQLite local queue (`agent/src/storage/local_queue.py`)**
  - Create local SQLite queue inside user/app data directory (`%LOCALAPPDATA%\SmartPCTechnician\queue.db`) storing pending `metricSamples`, `systemEvents`, `softwareChanges`, and `softwareUpdates` with `batch_id`, `client_record_id`, `occurred_at`, and delivery status.
  - Guarantee FIFO/chronological ordering across internet outages and Windows restarts (`FR-10`), and purge/mark acknowledged records only after server confirmation.
- [ ] **P2-AG-06: Implement outbound HTTPS sync client (`agent/src/sync/client.py`)**
  - Authenticate every request with `Authorization: Bearer <deviceToken>` and `X-Device-Id: <deviceId>` loaded from DPAPI storage.
  - Implement `POST /v1/agent/heartbeat` sending `{ agentVersion, localQueueSize, sensorAvailability: { battery, temperature }, timestamp }` (`api-contract.md` §6.1).
  - Implement `POST /v1/agent/sync/batch` sending `{ batchId, metricSamples, systemEvents, softwareChanges, softwareUpdates }` (`api-contract.md` §6.2).
  - Handle `401 TOKEN_INVALID` (stop syncing cleanly when revoked, log notice) and transient network failures (leave records safely in SQLite for retry with backoff).

---

## 2. Backend (`backend/` — FastAPI + Supabase PostgreSQL)

- [ ] **P2-BE-01: Wire PostgreSQL/Supabase runtime database adapter (`backend/app/db/`)**
  - Support live PostgreSQL (`DATABASE_URL` / Supabase project `jbcweihxxonuurhhiloz`) alongside local/test SQLite mode so Staging/Production telemetry writes directly to Supabase PostgreSQL.
- [ ] **P2-BE-02: Implement `modules/telemetry/` schemas & repository (`schemas.py`, `repository.py`)**
  - Define Pydantic v2 models matching `docs/api-contract.md` §6.1–6.2 (`HeartbeatRequest`, `SyncBatchRequest`, `MetricSampleInput`, `SystemEventInput`, `SoftwareChangeInput`, `SoftwareUpdateInput`).
  - Enforce `null` + `"unavailable"` validation for missing battery/temperature sensors.
  - Implement idempotent batch inserts into `sync_queue`, `metric_samples`, `system_events`, `installed_software` (mapped from `softwareChanges`), and `software_updates` using `ON CONFLICT DO NOTHING` on `(device_id, client_record_id)` and `sync_queue.batch_id`, preserving original `occurred_at` separately from server `synced_at`.
- [ ] **P2-BE-03: Implement `POST /v1/agent/heartbeat` & `POST /v1/agent/sync/batch` (`router.py`, `service.py`)**
  - `POST /v1/agent/heartbeat` (`200`, `get_current_agent`): Update `devices.last_seen_at` and `agent_version`; return `{ serverTime, hasPendingTasks, pendingTaskCount }` (`false` / `0` in Phase 2 until Phase 4).
  - `POST /v1/agent/sync/batch` (`200`, `get_current_agent`): Process batch idempotently, update `devices.last_sync_at` & `last_seen_at`, and return `{ batchId, syncedAt, acceptedCounts: { metricSamples, systemEvents, softwareChanges, softwareUpdates }, duplicateSkippedCount }`.
  - Reject invalid payloads/timestamps with `400 VALIDATION_ERROR` and revoked/unlinked agent credentials with `401 TOKEN_INVALID`.

---

## 3. Infrastructure & Database Optimization (`supabase/` & `backend/`)

- [ ] **P2-INF-01: Configure sync payload limits, timeouts & Agent log rotation**
  - Enforce request body size limits and timeouts on `POST /v1/agent/sync/batch` in FastAPI (`master-plan.md` §3 Phase 2).
  - Verify `agent.log` size/backup rotation on Windows 11 (`infra-plan.md` §9.1).
- [ ] **P2-DB-01: Verify batch insert performance & composite indexes on Supabase**
  - Validate `EXPLAIN` / query plans and index usage on `metric_samples`, `system_events`, `installed_software`, `software_updates`, and `sync_queue` in Supabase (`jbcweihxxonuurhhiloz`).

---

## 4. Frontend Parallel Preparation (`frontend/`)

- [ ] **P2-FE-01: Prepare Phase 3 shared telemetry components & Mocks (`MOCK_FIXTURE`)**
  - Build `MetricCard` component safely rendering `null` / `"unavailable"` as `«غير متاح»` (`frontend-plan.md` §5.1).
  - Build `ConnectionStatusBanner` clearly distinguishing `متصل` / `غير متصل` / `بيانات قديمة` with `lastSeenAt` and `lastSyncAt`.
  - Add contract-aligned `MOCK_FIXTURE` payloads for `GET /dashboard`, `GET /metrics/latest`, and `GET /metrics/history` in `services/mockAdapter.ts` (`api-contract.md` §5).

---

## 5. Testing, Verification & Phase 2 Handshake Gate

- [ ] **P2-TST-01: Backend unit & integration tests (`pytest`)**
  - Test `POST /v1/agent/heartbeat` (valid agent `200`, revoked token `401 TOKEN_INVALID`, missing `X-Device-Id` `401`).
  - Test `POST /v1/agent/sync/batch`: full `acceptedCounts`, duplicate `batchId` idempotency (`duplicateSkippedCount` accurate, 0 extra rows), duplicate `clientRecordId` across batches, preservation of original `occurredAt` != `syncedAt`, `400 VALIDATION_ERROR` on bad timestamps/fields, and `null`/`"unavailable"` sensor handling.
- [ ] **P2-TST-02: Agent collector, SQLite queue & sync unit tests (`pytest`)**
  - Test `metrics.py` (`null`/`unavailable` fallback), `events.py` (data scrubbing), `software.py`, `local_queue.py` (offline queuing, chronological dequeue, crash/restart persistence), and `sync/client.py` (retry on network error, stop on `401 TOKEN_INVALID`).
- [ ] **P2-TST-03: Windows 11 offline outage & resource footprint test**
  - Disconnect internet on Windows 11 while Agent runs, verify continuous SQLite queuing, reconnect internet, and verify 0% duplicate / 0% lost records in DB with original `occurredAt`.
  - Measure and record Agent CPU and RAM consumption on Windows 11 (`Cahier_charge.md` §8.2 & §13.2).
- [ ] **P2-GATE-01: Phase 2 Handshake Gate (`Windows 11 Agent ↔ FastAPI ↔ Supabase`)**
  - Verify live metrics, Windows events, and software/update records flow end-to-end into Supabase (`jbcweihxxonuurhhiloz`).
  - Run `pytest` (backend + agent), `vitest` / `lint` / `typecheck` / `build` (frontend), Supabase `get_advisors`, and Read-Only Verification & Security Review (`docs/ai-workflow.md` §9.2) before opening Phase 3.
