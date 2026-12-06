# Phase 2 — Implementation Plan

Date: 2026-12-05  
Status: Plan prepared from `tasks.md` and the Phase 1 repository assessment. This document defines the work to implement the product capabilities; it does not claim those capabilities are already implemented.

## 1. Objective and scope

Extend the existing React + FastAPI + Windows companion-agent application into one conversational computer assistant, while preserving its current authentication, device pairing, telemetry sync, AI provider interface, and repair approval foundations.

The implementation is divided into three connected workstreams:

1. **Computer understanding and diagnostics:** collect additional useful Windows state through bounded, read-only collectors; make checks concrete and evidence-based; expose freshness and unavailable readings honestly.
2. **Authorized file and project exploration:** let a user grant specific directories, index/search only those locations, redact sensitive content before AI context, show paths and snippets, and offer explicit open actions.
3. **Structured local actions:** define a typed, allowlisted task protocol for permitted actions; require approval for consequential operations; execute locally in the existing agent and report only confirmed results.

All three workstreams enter through the existing chat experience. The model may select from backend-defined tools, but may never submit shell text for execution or access the computer directly.

## 2. Existing architecture to preserve

- **Frontend:** React, TypeScript, React Router, existing app shell, chat/session pages, API service layer, and responsive visual system.
- **Backend:** FastAPI routers/services, user and agent auth dependencies, owner/device scoping, database abstraction, and current AI provider factory/adapters.
- **Agent:** existing Windows service/setup, DPAPI credential store, SQLite offline queue, HTTP heartbeat/batch sync, and pending-task/result polling.
- **Database:** existing PostgreSQL/Supabase schema and migration/rollback convention; local SQLite remains useful for development and tests.
- **Safety model:** exact task allowlists, user approvals for sensitive changes, agent-side validation, bounded timeouts, idempotency, and audit history.

Do not introduce a second agent, direct browser-to-PC connection, arbitrary command execution, or a new AI provider abstraction.

## 3. Target architecture and request flow

```text
Web chat
  -> authenticated FastAPI chat/orchestration service
       -> build owner-scoped context from chat, fresh telemetry, approved directory grants/results
       -> ask configured AI provider to select a typed tool or answer
       -> validate tool name, schema, owner, device, grant, freshness, and approval requirements
       -> create/persist task when local agent work is required
  -> existing agent polls authenticated task endpoint
       -> validates task type, schema, grant/approval token, expiry, and idempotency
       -> runs one catalogued operation with limits
       -> posts structured result
  -> backend persists result/audit and returns it to chat
```

Every data and task request continues through the backend. Device authorization must be checked at both task creation and result submission. Agent requests remain authenticated with the current bearer device token and device identifier.

## 4. Planned modules and changes

### 4.1 Computer state and diagnostics

**Reuse:** `agent/src/collectors/metrics.py`, `events.py`, `software.py`, task polling, telemetry batch sync, diagnostics services/catalog, dashboard/history read models.

**Add or extend:**

- Read-only collectors for running processes and CPU/RAM use, startup entries/services, system uptime, and basic network status. Use Windows-supported APIs or fixed, reviewed queries; no free-form scripts.
- Versioned collector DTOs with collection timestamp, source, status, and explicit unavailable/error state. Continue using `null` for unavailable sensors.
- A reviewed diagnostic check catalog with bounded duration, input schema, output schema, and evidence references. Populate it only with checks whose expected behavior and safety are known; do not infer checks from model output.
- Context freshness rules so old telemetry is labeled stale and is not presented as live. The assistant must state when evidence is missing.

**Data/API impact:** add versioned fields or dedicated task-result schemas as needed; use additive migrations and update `docs/api-contract.md` before implementation. Avoid storing duplicate copies of existing telemetry.

### 4.2 Directory authorization and project exploration

**Backend and schema:**

- Add owner/device-scoped directory grant records containing opaque grant ID, canonical local root path, display label, status/revocation time, and timestamps. Do not treat a path supplied by the web client as a grant.
- Add task/result records for indexing and search with bounded metadata. Keep file contents out of durable storage by default; persist only necessary searchable index data and provenance.
- Add endpoints to request a local folder selection, list/revoke grants, submit grant confirmation, search authorized roots, and fetch bounded result details. The agent remains the authority on the machine’s selected path.

**Agent:**

- Provide a native folder selection flow on Windows. The user explicitly chooses each root. Canonicalize paths and verify every resolved path remains under an active grant, including symlink/reparse-point and traversal handling.
- Index permitted file names/extensions and bounded text content using a local index (prefer SQLite FTS5 if available in the current Python/SQLite build; otherwise use a small standard-library index first). Exclude secrets and sensitive directories by default, enforce file size/type limits, and skip binary files.
- Return ranked results with path, extension, modified time, and short sanitized excerpts. Never upload entire repositories or secret-bearing files to the AI provider.
- Opening a file/folder is a separate typed agent action; it only accepts a selected result ID from a valid grant, not an arbitrary path from model text.

**Frontend:** add a focused directory permissions view/dialog and chat result cards with exact paths, snippets, and open/revoke actions. Reuse the existing chat and settings patterns instead of creating a separate explorer dashboard without need.

### 4.3 Structured local task execution

**Backend:**

- Add a central action registry that maps stable action IDs to typed request/response schemas, risk class, approval requirement, timeout, and agent capability.
- Add task lifecycle states (for example queued, claimed, running, succeeded, failed, cancelled, expired) with unique idempotency key, expiry, attempt policy, and audit fields. Persist the proposed action and approval decision separately from AI prose.
- Add an orchestration/tool adapter to the existing chat service. The model may choose only registered tools; backend validates arguments and invokes either an immediate read-only service or creates an agent task. Tool output is returned to the model as evidence, not as authority.
- Require an explicit user confirmation tied to exact action arguments and target before sensitive or mutating tasks are queued. Expire approvals and reject replayed or changed payloads.

**Agent:**

- Extend the existing pending-task receiver with protocol version and typed dispatch to individual catalogued handlers. No `eval`, shell string, PowerShell text, or model-generated executable content.
- Apply per-action argument validation, path/grant checks, allowlists, timeouts, cancellation checks, duplicate protection, and structured errors. Start with bounded read-only operations; add reversible file/app actions only after review and explicit approval controls.
- Return actual result plus task/action ID and timestamps; never report success based solely on process launch or an AI claim.

### 4.4 Unified chat experience

- Keep the existing chat/session storage and provider interface.
- Add a deterministic backend orchestration layer around provider calls, not inside frontend code. It should support a bounded tool cycle, strict maximum calls/turn, provider timeout, and graceful fallback when no agent is connected.
- Present tool progress, permission prompts, approval summaries, results, and failures inline in chat with accessible status updates.
- Keep current dashboard/history/settings pages functional; these remain supporting views, while chat is the primary entry point.
- Store only relevant conversation/tool summaries. Redact credentials and sensitive paths/content before model context and logs.

## 5. API and database contract changes

Before coding any schema-backed slice, update `docs/api-contract.md` with request/response examples, auth actor, ownership rules, status codes, limits, and idempotency behavior. Likely additive endpoint groups:

- `/v1/agent/tasks/pending` and task-result routes: add a versioned discriminated task envelope while maintaining compatibility for existing diagnostic/repair task types.
- `/v1/directories/grants`: create/confirm/list/revoke user-authorized roots; agent confirms the actual local selection.
- `/v1/files/search` and bounded result detail/open requests: every request references an active grant and result ID.
- `/v1/chat/sessions/{id}/messages`: preserve current interface while adding typed tool-call/progress/result event data.
- `/v1/actions/{id}/approval` or an equivalent repair/action approval contract: bind approval to a canonical action payload and expiration.

Likely schema additions are directory grants, file index metadata, generic agent tasks, task results, and action audit events. Prefer reusing existing diagnostics/repair records where their semantics match; do not overload repair tables with unrelated file actions. All new records must be owner/device scoped and protected by migration-defined constraints and RLS where supported. Keep rollback migrations for each additive schema change.

## 6. Security, privacy, and operational controls

- Require TLS in deployed web/agent/backend paths and retain separate user and device authentication.
- Verify user ownership when creating/reading grants, searches, chat sessions, and actions; verify agent identity and device ownership on task claim/result.
- Bind directory grant, target result, action arguments, approval, and execution to the same owner/device and immutable task ID.
- Do not send secrets or unrestricted file contents to the AI. Apply denylist patterns and sensitive-file/path exclusions before indexing and again before provider context construction.
- Use bounded payload sizes, file counts, file sizes, content length, search duration, task duration, queue retention, and model tool calls.
- Log action identity, actor, approval, state transitions, and result code; never log tokens or raw secret content.
- Fail closed on missing, expired, revoked, malformed, duplicated, or unsupported tasks. Surface stale/offline status honestly.
- Replace local-development signing-secret fallbacks in production configuration validation; check rate limiting and deployment CORS/TLS in the hardening phase.

## 7. Dependencies

No new runtime dependency is required for the first slices:

- Use existing Pydantic/FastAPI for typed contracts, existing database adapters for persistence, existing provider SDK adapters for tool selection, existing `psutil`/Windows APIs for collection, and SQLite for local queue/index storage.
- Before using SQLite FTS5, verify the bundled runtime supports it. If not, implement bounded filename search first or choose a dependency only after measuring the need.
- Windows folder picker/API work should use built-in Windows interfaces where practical; avoid adding a browser-to-local bridge or a second resident service.
- Any SDK/library addition requires a concrete capability gap, package review, and lock/requirements update.

## 8. Implementation sequence and gates

### Slice A — Contracts and threat model

1. Freeze task envelope, capability IDs, task states, approval binding, directory-grant model, and error codes in API docs.
2. Write abuse cases for traversal/reparse points, revoked grants, stale approval, replay, malicious filenames/content, provider prompt injection, agent disconnect, and oversized work.
3. Add DB migrations and backend schema/validation tests before agent/UI integration.

**Gate:** contract review confirms no arbitrary command/path channel and every action is owner/device scoped.

### Slice B — Agent protocol and bounded telemetry

1. Add protocol-versioned typed task envelope while preserving old diagnostic/repair handling.
2. Add selected read-only computer collectors and bounded result submission.
3. Add freshness/status presentation in backend/chat context.
4. Test offline queue/retry, disconnects, duplicate delivery, malformed tasks, and Windows sensor-unavailable cases.

**Gate:** real Windows 11 agent results are accurate, idempotent, bounded, and report unavailable data honestly.

### Slice C — Directory grants, index, and search

1. Implement native root selection and grant registration/revocation.
2. Implement secure local indexing with exclusions, limits, and reset/rebuild behavior.
3. Implement backend search/result APIs and ownership checks.
4. Add frontend grant management and chat search-result cards.

**Gate:** path traversal, symlink escape, revoked grant, secret-file, binary/oversized file, and cross-user/device cases are rejected; Windows integration confirms only selected roots are searchable.

### Slice D — Approved local actions

1. Implement action registry and task state/audit/idempotency services.
2. Add user confirmation UI tied to exact action and target.
3. Add a minimal set of non-destructive actions first (e.g. open a selected file/folder or launch a detected application); only add file mutation after separate action-level safety review.
4. Implement agent-side handlers and confirmed results.

**Gate:** reject arbitrary input and replay; confirm approval is required for each sensitive/mutating action and cancellation/expiry are visible.

### Slice E — Chat orchestration and end-to-end acceptance

1. Connect registered tools to existing AI providers through backend orchestration.
2. Render progress, permission requests, evidence, and outcomes inline in chat.
3. Run live end-to-end scenarios on a Windows 11 device and verify persisted records in the configured database.
4. Run backend/agent/frontend suites plus static checks and read-only security review; record actual results and remaining limitations.

**Gate:** every claim is tied to collector/tool evidence; no mock is used to claim real computer access; existing login, pairing, chat, telemetry, history, and repair-review flows still work.

## 9. Test and release strategy

- **Backend unit/integration:** typed schemas, owner/device isolation, grant revocation, task transitions, approval binding, idempotency, payload limits, tool routing, provider failures, and log redaction.
- **Agent unit tests:** collector unavailable cases, path canonicalization and traversal, symlinks/reparse points, exclusions, file limits, catalog dispatch, timeout/cancel, offline retry, duplicate task, and result schema.
- **Frontend tests:** directory grant lifecycle, search results, approval confirmation content, task progress/failure/cancel, stale/offline messaging, keyboard/accessibility behavior, and existing flows.
- **Windows 11 acceptance:** real selected folder with mixed text/binary/large/secret-like files; verify only allowed files are indexed, searches return exact paths, open action opens the selected item, and no operation occurs without its required approval.
- **Operational checks:** clean install/upgrade compatibility, queue/index persistence across restart, agent resource usage, HTTPS, backup/rollback for migrations, and no credentials in frontend bundles or logs.

## 10. Assumptions and unresolved decisions

- This plan follows `tasks.md`; `tasks-phase2.md` is a separate legacy checklist focused on telemetry/offline synchronization. The existing Phase 1 assessment indicates those foundations are already present, so its items are treated as validation/reuse unless implementation inspection finds a concrete gap.
- The companion agent remains Windows 11 only, consistent with current project scope.
- Directory access is opt-in per folder and can be revoked. Clarify whether grants are per account/device pair (recommended) or follow the account across linked devices before freezing schema.
- Initial indexing is local to the Windows device. Whether to sync a sanitized search index to backend is deferred; default is no full-content upload.
- The initial action catalog should remain small and non-destructive. The exact first actions must be selected from supported, testable Windows operations; no destructive maintenance or arbitrary project command runner is in the initial slice.
- No live-machine, Supabase deployment, or provider network verification is claimed by this plan.

## Completion criteria for Phase 2

Phase 2 is complete when this plan accurately maps all three required capabilities onto existing modules, states API/database/agent/UI/security/dependency changes, sequences implementation with safety gates, and defines measurable tests and open decisions. Feature implementation and live verification are later phases.
