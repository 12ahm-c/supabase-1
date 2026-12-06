# Phase 3 Tasks — Dashboard, History, Reports & Privacy

**Project:** Smart PC Technician (MVP v1.0)  
**Phase:** 3 of 6  
**Prerequisite:** Phase 2 telemetry, Windows Agent sync, and PostgreSQL ingestion are complete.  
**Sources of truth:** `docs/master-plan.md` (Phase 3), `docs/api-contract.md` (§5, §10–12), `docs/backend-plan.md` (§5–6, §8), `docs/frontend-plan.md` (§5–7, Phase 3), `docs/infra-plan.md` (§5.1, §8.2, §9.2), `docs/architecture.md` (§6, §8–9, §11–12), and `docs/ai-workflow.md`.

## Goal and guardrails

Let a user follow their linked Windows 11 device from desktop or mobile PWA: current connection and metrics, historical device records, reports and alerts, and privacy controls. Serve the documented API from FastAPI and PostgreSQL/Supabase, keeping account and device ownership enforced on every request.

- **Data honesty:** Only display stored measurements; keep unavailable sensors `null` with status `unavailable`; label offline or stale data accurately. Do not invent readings, thresholds, report content, or retention rules.
- **Contract first:** Match the response envelope, DTOs, query parameters, statuses, and error codes in `docs/api-contract.md`. Update that contract before changing behavior it does not define.
- **Tenant isolation:** Validate user ownership in FastAPI and maintain the documented Supabase RLS policies. Never trust a client-supplied device ID as authorization.
- **Privacy and destructive actions:** Require `confirmDeletion: true` for device data deletion. Revoke credentials and unlink according to the contract; deletion must be scoped to the authenticated user's device and transactionally consistent.
- **No fabricated content:** Mocks must be clearly labelled `MOCK_FIXTURE`. Do not create real Windows Event IDs, knowledge articles, repair definitions, or business thresholds.
- **MVP scope:** Use REST polling for dashboard and notifications. Do not add Web Push/SSE or Phase 4 diagnostics/chat and Phase 5 assisted repair features.

## 1. Backend API (`backend/app/modules/`)

- [x] **P3-BE-01: Dashboard aggregation (`telemetry/`)**
  - Implement authenticated `GET /v1/dashboard` with the linked-device and unlinked response states from §5.1.
  - Return device status (`connectionState`, `isStale`, `lastSeenAt`, `lastSyncAt`, `overallHealth`), latest metrics, issue/alert/approval counts, and recent lists using contract DTOs and limits.
  - Compute status from configured values only; record unresolved connection/staleness thresholds as open questions until approved. Never present old data as live.
- [x] **P3-BE-02: Latest and historical metrics (`telemetry/`)**
  - Implement `GET /v1/metrics/latest` and `GET /v1/metrics/history` with `from`, `to`, `page`, and `limit` validation (maximum 100).
  - Preserve `occurredAt`; expose connectivity and staleness on the latest sample; implement the documented trend summary, including `transientSpikesFiltered` without silently fabricating data.
  - Use indexed, bounded queries and return pagination metadata.
- [x] **P3-BE-03: Device history (`history/`)**
  - Implement `GET /v1/history/faults-repairs` with `entryType`, date range, and pagination filters.
  - Implement `GET /v1/history/software-updates` with `category`, search, date range, and pagination filters.
  - Map persisted event, diagnostic, repair, software, and update records to the contract DTOs; preserve chronological ordering and ownership checks.
- [x] **P3-BE-04: Reports and notifications (`reports/`)**
  - Implement `GET /v1/reports`, `GET /v1/reports/:id`, `GET /v1/notifications`, `PATCH /v1/notifications/:id/read`, and `PATCH /v1/notifications/read-all` as specified in §11.
  - Include notification `reason` and `source`; enforce ownership and pagination; return unread count metadata.
  - Add `alert_dedup.py` for deduplication/grouping of repeated simple alerts and one notification per distinct critical event, using documented keys and constraints.
- [x] **P3-BE-05: Privacy and device data (`privacy/`)**
  - Implement authenticated `GET /v1/privacy/collection-scope` with the approved collection/exclusion description and do not assert an undecided retention duration.
  - Implement `DELETE /v1/privacy/device-data`; require `confirmDeletion: true`, delete only the current user's device data atomically, and return the documented result.
  - Verify any subsequent sync from revoked/unlinked credentials is rejected with `401 TOKEN_INVALID`.

## 2. Scheduled jobs and database (`backend/app/jobs/`, `supabase/`)

- [x] **P3-JOB-01: Idempotent daily and weekly reports**
  - Implement `periodic_reports.job.py` to create the documented daily/weekly report records from available data.
  - Enforce uniqueness on `(device_id, period_type, period_start)` and make retries/restarts safe. Do not make up report facts or content.
- [x] **P3-JOB-02: Device staleness job**
  - Implement `device_staleness.job.py` to derive and persist or expose `stale`/`offline` status from configured thresholds and `last_seen_at`.
  - Keep threshold values configurable; do not set product thresholds absent from approved requirements.
- [ ] **P3-DB-01: Phase 3 schema and RLS corrections**
  - Review the existing migrations against `docs/backend-plan.md` §6 and `docs/master-plan.md` Phase 3 notes.
  - Add a forward migration and matching rollback for missing `repair_executions.issued_at` / `verified_at` fields and any confirmed schema corrections; do not edit an already-applied migration.
  - Verify RLS is enabled for every user/device table. Check indirect ownership policies for `diagnostic_findings`, `repair_approvals`, and `chat_messages`, plus policies for newly used reports/notifications/history tables.
  - Add or confirm documented composite indexes and report-period/alert-dedup uniqueness constraints. Check query plans on a staging Supabase database when credentials are available.
- [x] **P3-INF-01: Run one scheduler instance safely**
  - Wire the two jobs into the lightweight scheduler or deployment cron described by `docs/infra-plan.md` §5.1 / `docs/backend-plan.md` §8.
  - Ensure multiple API workers or job restarts cannot produce duplicate reports or alerts. Document local and Staging startup/health behavior.

## 3. Frontend (`frontend/src/`)

- [x] **P3-FE-01: Dashboard screen (`/dashboard`)**
  - Replace the placeholder with the dashboard using `GET /dashboard` and shared `MetricCard`, `ConnectionStatusBanner`, and `DeviceStatusBadge` components.
  - Show connection and last-seen/sync times, latest available metrics, counts, and recent contract data. Show the required unlinked notice when no device is linked.
- [x] **P3-FE-02: Metrics screen (`/metrics`)**
  - Build latest metric cards and historical CPU/RAM/storage trends from `GET /metrics/latest` and `/metrics/history`.
  - Provide date range and pagination controls; show original measurement time, stale/offline state, unavailable sensors, empty/loading/error states, and `transientSpikesFiltered` where applicable.
- [x] **P3-FE-03: Fault/repair and software/update history screens**
  - Build `/history/faults-repairs` and `/history/software-updates` using their documented filters, search, and pagination.
  - Use readable tables on desktop and cards on mobile. Distinguish event, diagnostic, repair, software, and update records using contract fields only.
- [x] **P3-FE-04: Reports and alerts screen (`/reports-alerts`)**
  - Build report and notification tabs with daily/weekly report filters and notification unread/severity filters.
  - Show alert reason/source and support marking one or all notifications read. Refresh displayed counts after a successful update.
- [x] **P3-FE-05: Settings and privacy screen (`/settings`)**
  - Show linked-device details and collection scope; provide credential revocation, unlink, and device data deletion flows supported by the contract.
  - Require explicit confirmation for destructive actions, including `confirmDeletion: true`; communicate success/failure and refresh session/device state.
- [ ] **P3-FE-06: Mobile navigation, polling, and accessibility**
  - Add clear mobile navigation links to `/diagnostics` and `/repairs` without implementing those Phase 4/5 features.
  - Use lightweight REST polling for dashboard and notifications. Keep the poll interval configurable because the approved value is unresolved; avoid persistent sensitive telemetry in browser storage.
  - Verify RTL layout, keyboard access, focus visibility, text labels alongside colors, and usable touch targets at 360px and desktop widths.
- [x] **P3-FE-07: Contract-aligned mock fixtures and services**
  - Add labelled `MOCK_FIXTURE` examples for linked/unlinked, online/offline/stale, null sensors, histories, reports, and notifications.
  - Route all calls through services and the existing API client. Confirm switching mocks off uses the same screen components and request shapes.

## 4. Tests and acceptance gate

- [ ] **P3-TST-01: Backend API and ownership tests (`pytest`)**
  - Cover dashboard linked/unlinked states, metric latest/history filters and pagination, stale/offline and unavailable sensor rendering data, and invalid query inputs.
  - Cover history filters/order, report ownership, notification unread counts/read actions, and 404 behavior for another user's resources.
  - Cover privacy scope, missing/false deletion confirmation, deletion isolation, atomic behavior, and invalidated Agent credentials.
- [x] **P3-TST-02: Scheduled job tests (`pytest`)**
  - Cover daily/weekly report generation and idempotent reruns, staleness transitions with configured thresholds, and notification deduplication.
- [ ] **P3-TST-03: Frontend tests (`vitest`)**
  - Cover loading/error/empty/success states, online/offline/stale labels, `null`/unavailable metrics, filters/pagination, read actions, and explicit deletion confirmation.
  - Check phone and desktop responsive behavior and accessible status labels.
- [ ] **P3-GATE-01: Phase 3 integration and security review**
  - Verify FastAPI reads return the correct user's Supabase-backed telemetry/history/reports, with RLS and API ownership isolation tested across two accounts.
  - Verify jobs run once safely in Staging and produce no duplicate report or alert rows.
  - Run backend `pytest`, frontend `vitest` / `lint` / `typecheck` / `build`, migration checks, and the read-only security review in `docs/ai-workflow.md` §6.
  - Confirm dashboard, metrics, histories, reports, and privacy flows work on desktop and mobile PWA with real API data before opening Phase 4.

## Open questions to resolve from approved requirements

- Device `stale` and `offline` thresholds and user-facing polling interval.
- Approved data retention policy and deletion behavior for records with cross-module references.
- Exact report content/summary rules and alert grouping window where not specified by the API contract.

## Implementation status and remaining verification

- Backend Phase 3 API, jobs, and ownership tests are present. `backend/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` passes (30 tests). `python -m compileall -q app` also passes.
- Frontend dashboard and notification polling use `VITE_STATUS_POLL_INTERVAL_MS`; mobile navigation links to diagnostics and repairs; RTL layout, visible focus styles, text status labels, and 44px minimum controls are implemented. `npm run typecheck` and `npm run lint` pass. Keep P3-FE-06 open until the requested 360px/desktop and keyboard/accessibility checks are run in a browser.
- Frontend Vitest and production build could not start in this environment: Vite/esbuild fails to spawn its child process with `EPERM`. Keep P3-TST-03 and P3-GATE-01 open until those checks run successfully.
- Local migration review confirms `repair_executions.issued_at` / `verified_at`, the report period uniqueness constraint, RLS enablement and the indirect findings/chat ownership policies exist in the initial migration. Migration 003 adds the device connection state and notification deduplication constraint. Keep P3-DB-01 open until migration validation and staging query-plan review can run against Supabase credentials.
- P3-TST-01 remains open: current API tests cover core linked-device reads, notifications, and deletion confirmation, but do not yet cover every ownership, filter, invalid-query, and cross-account case listed above. The integration/security gate also requires two-account Supabase/RLS verification and therefore remains open.
