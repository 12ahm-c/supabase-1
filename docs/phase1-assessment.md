# Phase 1 — Existing Project Assessment

Date: 2026-12-05
Scope: Repository inspection only, as required by Phase 1 in `tasks.md`. No feature code or runtime behavior was changed in this phase.

## Executive summary

The repository is an existing full-stack prototype for a Windows companion agent and a web-based PC technician assistant. It already has user/device linking, authenticated agent polling, telemetry collection and synchronization, a backend-hosted AI chat provider interface, diagnostic/repair workflow records, and a React UI for chat and supporting pages.

The present implementation is not yet the full computer assistant described in `tasks.md`. The three major gaps are: (1) telemetry and task catalogs do not yet provide the requested breadth of live computer understanding; (2) there is no user-authorized directory index, file search, or project exploration path; and (3) the agent has no general structured local-operation executor. Diagnostic and repair catalogs are empty, so those workflows are fail-closed and cannot execute real checks or repairs today.

## Repository structure and technology

| Area | Observed implementation |
| --- | --- |
| `frontend/` | React 19, TypeScript, Vite, React Router. Web UI and API clients live under `src/`; mock adapter is explicitly gated by `VITE_USE_MOCKS`. |
| `backend/` | FastAPI, Pydantic settings/schemas, provider and service modules, database abstraction supporting local SQLite and remote PostgreSQL/Supabase configuration. |
| `agent/` | Python Windows companion: setup/linking, DPAPI credential storage, local SQLite sync queue, telemetry/software/event collectors, and task polling/result submission. |
| `supabase/` | Supabase local configuration and SQL schema/index migrations with rollback scripts. |
| `docs/` | Product/architecture, API contract, AI workflow, infrastructure, backend and frontend planning documents. |
| `tasks.md` | Product objective and phased workflow for extending the existing implementation without replacing its architecture. |

Key architecture references inspected: `docs/architecture.md`, `docs/api-contract.md`, `docs/ai-workflow.md`, `docs/master-plan.md`, `docs/frontend-plan.md`, `docs/backend-plan.md`, and `docs/infra-plan.md`.

## Current architecture and communication flow

1. The user authenticates through the web application; the backend validates user JWTs and checks revoked sessions.
2. Device linking issues a device credential. The Windows agent stores its credential using current-user Windows DPAPI (`agent/src/storage/credentials.py`); the user's account password is not stored by that agent credential store.
3. The agent authenticates with a bearer device token and `X-Device-Id`. It sends heartbeat and batched telemetry over HTTP, polls pending tasks, then submits task results. The flow is polling-based HTTP; it is not a WebSocket command channel.
4. Telemetry is queued locally in SQLite when necessary and synchronized later. Current collectors cover CPU/RAM/disk and available battery/temperature readings, Windows event records, installed software, and software updates.
5. Web chat requests go to the backend. The backend builds owner/device-scoped context from recent metrics, up to five recent events, diagnostic findings, and up to sixteen earlier chat messages; it stores the user/assistant messages. Provider selection is behind a shared interface (Groq, Gemini, OpenAI adapters); keys remain in backend configuration.
6. Existing check/repair task records use explicit allowlists and approval handling. The agent rejects tasks not found in its catalogs rather than executing arbitrary commands.

## Existing functional areas

| Capability | Current state found in source |
| --- | --- |
| Authentication and account | Implemented backend auth routes/services and frontend login/register flow. JWT/session revocation is checked by backend dependencies. |
| Device pairing and unlinking | Implemented linking, active-device lookup/revocation, and agent credential lifecycle. |
| Telemetry sync | Implemented HTTP heartbeat and batch sync with local queue/retry, plus dashboard and history read models. |
| AI chat | Implemented backend provider factory/adapters and persisted multi-message chat context. The active `.env` selects Groq; secret values were deliberately not read into this report. |
| Diagnostics workflow | Session/task/result lifecycle and UI are present, but `backend/app/modules/diagnostics/check_catalog.py` and `agent/src/tasks/diagnostics_runner.py` define empty approved-check catalogs. No real approved diagnostic check currently runs through this workflow. |
| Repair workflow | Proposal, user decision, execution/result, and verification scaffolding exist. `agent/src/tasks/repair_catalog.py` has an empty approved-action catalog; real repairs therefore cannot execute. The agent checks the approval/action tuple and fails closed. |
| Notifications, reports, history, privacy | Routes/services, database models/migrations, and frontend pages exist for these current product workflows. |
| File/project exploration | Not implemented: no authorized-directory management, file index/search API, project structure API, file-open action, or corresponding agent module/UI was found. |
| General local computer actions | Not implemented: no structured allowlist for launching apps, file management, project commands, or generic local tasks. The task mechanism currently covers diagnostic and repair result flows only. |
| Broader computer state | Partial: no collector/task implementation was found for running-process resource ranking, startup inventory, uptime, or network diagnostics. Existing OS/event/software/metric collectors provide a starting point. |

The chat assistant is real provider-backed text generation, but it does not yet orchestrate local tools for file access or general computer actions. It should not be described as having those capabilities until the agent and backend implement them.

## Security and privacy observations

- User and device APIs authenticate separately; device tokens are checked against active credentials, ownership, expiry, and revocation.
- Agent credentials are protected with Windows DPAPI under the current Windows user.
- Existing diagnostic and repair execution is designed to be allowlist-driven. Empty catalogs currently make this fail closed, which is safer than accidental arbitrary execution but means functionality is absent.
- Chat provider credentials are backend settings, not frontend settings. The inspected frontend calls the application backend.
- `backend/app/core/config.py` contains local-development fallback signing secrets. Deployment must supply production secrets; this is an existing configuration hardening requirement.
- No generic shell/task executor was found. PowerShell use seen in the agent is limited to fixed read-oriented collector queries and setup/uninstall behavior, not model-supplied arbitrary commands.
- No rate-limit middleware/dependency was evident in the inspected source. This should be checked when preparing production hardening.
- Directory authorization, secret-file exclusion/redaction, and file-size/type bounds are not applicable yet because directory exploration does not exist; they must be part of any future implementation, not assumed to be covered by current device ownership checks.

## Test and verification inventory

Source contains backend tests for authentication, devices, isolation/schema, infrastructure, phase 3 jobs/API, diagnostics/chat, repairs, and telemetry sync; agent tests cover linking, local queue, metrics, events, software, service, sync client, and diagnostic tasks; frontend tests cover auth/linking and phase 3–5 pages/components.

These tests were inventoried but not run as part of this Phase 1 inspection. Their presence does not establish live-device accuracy or production connectivity. The user previously reported a successful Groq connectivity command; this inspection did not repeat a network call.

## Architectural constraints and reusable foundations

- Extend the existing FastAPI module layout, provider interface, auth/ownership dependencies, database abstraction, SQL migration approach, API contract, and React service/page structure.
- Extend the existing Windows agent and its HTTP poll/result protocol rather than creating another agent or a browser-side machine-access mechanism.
- Use explicit structured task types and agent-side allowlists. The model must not produce executable shell text as an execution channel.
- Treat the current telemetry queue and ownership boundaries as reusable foundations, while adding narrowly scoped data collection and user-approved directory grants for any future local access.
- Avoid presenting existing dashboard/session/proposal records as proof that their underlying checks or actions are operational; the current empty catalogs are a concrete limitation.

## Phase 1 conclusion

Phase 1 inspection is complete. The existing architecture can host the requested expansion without a rebuild, but file/project exploration, broad telemetry coverage, and actionable local task execution require new backend/API/database/agent/UI work. Diagnostic and repair workflows also need concrete reviewed allowlist entries before they can do real work. This assessment is the Phase 1 deliverable; implementation sequencing belongs to Phase 2 and is not started in this report.
