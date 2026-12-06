-- =============================================================================
-- Smart PC Technician (فني حاسوب ذكي) — Initial Schema, Indexes & RLS
-- Migration: 202612040001_initial_schema.sql
-- Sources: docs/backend-plan.md (§6), docs/master-plan.md (Phase 1)
-- Covers all 16 core entities + 4 supporting entities (20 tables total).
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- -----------------------------------------------------------------------------
-- 1. Core & Supporting Tables
-- -----------------------------------------------------------------------------

-- 1.1 profiles (extends auth.users)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 1.2 devices (MVP limit: 1 active Windows 11 PC per account)
CREATE TABLE IF NOT EXISTS public.devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    device_name TEXT NOT NULL,
    os_name TEXT NOT NULL,
    os_version TEXT NOT NULL,
    architecture TEXT NOT NULL,
    agent_version TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    last_seen_at TIMESTAMPTZ,
    last_sync_at TIMESTAMPTZ,
    linked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    unlinked_at TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_devices_active_user
    ON public.devices (user_id)
    WHERE is_active = true;

-- 1.3 device_credentials (stores token_hash only; never plaintext token)
CREATE TABLE IF NOT EXISTS public.device_credentials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    issued_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ
);

-- 1.4 device_link_requests (supporting entity for short-lived linking codes)
CREATE TABLE IF NOT EXISTS public.device_link_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL UNIQUE,
    consent_confirmed BOOLEAN NOT NULL DEFAULT false,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 1.5 metric_samples
CREATE TABLE IF NOT EXISTS public.metric_samples (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    client_record_id TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    cpu_percent NUMERIC(5, 2),
    ram_percent NUMERIC(5, 2),
    ram_used_mb INTEGER,
    ram_total_mb INTEGER,
    storage_used_percent NUMERIC(5, 2),
    storage_free_gb NUMERIC(10, 2),
    battery_percent NUMERIC(5, 2),
    battery_status TEXT NOT NULL DEFAULT 'unavailable' CHECK (battery_status IN ('available', 'unavailable')),
    temperature_c NUMERIC(6, 2),
    temperature_status TEXT NOT NULL DEFAULT 'unavailable' CHECK (temperature_status IN ('available', 'unavailable')),
    CONSTRAINT uq_metric_samples_device_record UNIQUE (device_id, client_record_id)
);

-- 1.6 system_events
CREATE TABLE IF NOT EXISTS public.system_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    client_record_id TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    log_source TEXT NOT NULL,
    event_code TEXT NOT NULL,
    severity TEXT NOT NULL,
    provider_name TEXT,
    summary TEXT NOT NULL,
    CONSTRAINT uq_system_events_device_record UNIQUE (device_id, client_record_id)
);

-- 1.7 installed_software
CREATE TABLE IF NOT EXISTS public.installed_software (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    client_record_id TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    action TEXT NOT NULL,
    software_name TEXT NOT NULL,
    version TEXT,
    publisher TEXT,
    CONSTRAINT uq_installed_software_device_record UNIQUE (device_id, client_record_id)
);

-- 1.8 software_updates
CREATE TABLE IF NOT EXISTS public.software_updates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    client_record_id TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    update_type TEXT NOT NULL,
    title TEXT NOT NULL,
    version TEXT,
    status TEXT NOT NULL,
    CONSTRAINT uq_software_updates_device_record UNIQUE (device_id, client_record_id)
);

-- 1.9 knowledge_articles (populated via Content Gate / ressources/)
CREATE TABLE IF NOT EXISTS public.knowledge_articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    symptoms_summary TEXT NOT NULL,
    diagnostic_guidance TEXT NOT NULL,
    safe_solutions_summary TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 1.10 diagnostic_sessions
CREATE TABLE IF NOT EXISTS public.diagnostic_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('waiting_for_agent', 'running', 'needs_more_checks', 'completed', 'undetermined', 'failed')),
    trigger_source TEXT NOT NULL CHECK (trigger_source IN ('auto_monitoring', 'manual_user_request', 'chat_escalation')),
    symptom_description TEXT,
    summary TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
);

-- 1.11 diagnostic_tasks (supporting entity for agent diagnostic task queue)
CREATE TABLE IF NOT EXISTS public.diagnostic_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES public.diagnostic_sessions(id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    check_key TEXT NOT NULL,
    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL,
    raw_findings JSONB,
    error_message TEXT,
    issued_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    observed_at TIMESTAMPTZ
);

-- 1.12 diagnostic_findings
CREATE TABLE IF NOT EXISTS public.diagnostic_findings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES public.diagnostic_sessions(id) ON DELETE CASCADE,
    classification TEXT NOT NULL CHECK (classification IN ('confirmed_issue', 'probable_cause', 'recommendation', 'undetermined')),
    confidence_level TEXT NOT NULL CHECK (confidence_level IN ('high', 'medium', 'low', 'undetermined')),
    title TEXT NOT NULL,
    explanation TEXT NOT NULL,
    evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    checked_items JSONB NOT NULL DEFAULT '[]'::jsonb,
    unchecked_items JSONB NOT NULL DEFAULT '[]'::jsonb,
    knowledge_article_id UUID REFERENCES public.knowledge_articles(id) ON DELETE SET NULL
);

-- 1.13 repair_proposals
CREATE TABLE IF NOT EXISTS public.repair_proposals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    session_id UUID NOT NULL REFERENCES public.diagnostic_sessions(id) ON DELETE CASCADE,
    finding_id UUID REFERENCES public.diagnostic_findings(id) ON DELETE SET NULL,
    action_key TEXT NOT NULL,
    title TEXT NOT NULL,
    what_will_change TEXT NOT NULL,
    why_proposed TEXT NOT NULL,
    risks_and_side_effects TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending_approval', 'approved', 'rejected', 'queued_for_agent', 'executing', 'completed', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 1.14 repair_approvals (immutable decision audit record)
CREATE TABLE IF NOT EXISTS public.repair_approvals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id UUID NOT NULL UNIQUE REFERENCES public.repair_proposals(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
    acknowledged_risks BOOLEAN NOT NULL DEFAULT false,
    risks_displayed_snapshot TEXT NOT NULL,
    note TEXT,
    decided_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 1.15 repair_executions (includes issued_at and verified_at per Master Plan)
CREATE TABLE IF NOT EXISTS public.repair_executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id UUID NOT NULL UNIQUE REFERENCES public.repair_proposals(id) ON DELETE CASCADE,
    approval_id UUID NOT NULL UNIQUE REFERENCES public.repair_approvals(id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    action_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('waiting_for_agent', 'queued', 'executing', 'completed', 'failed')),
    issued_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    executed_at TIMESTAMPTZ,
    verified_at TIMESTAMPTZ,
    verification_status TEXT NOT NULL DEFAULT 'pending' CHECK (verification_status IN ('improved', 'unchanged', 'worsened', 'failed', 'pending')),
    before_state JSONB,
    after_state JSONB,
    error_message TEXT
);

-- 1.16 notifications
CREATE TABLE IF NOT EXISTS public.notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    severity TEXT NOT NULL CHECK (severity IN ('critical', 'warning', 'info')),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    reason TEXT NOT NULL,
    source TEXT NOT NULL,
    dedup_key TEXT,
    is_read BOOLEAN NOT NULL DEFAULT false,
    read_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 1.17 periodic_reports
CREATE TABLE IF NOT EXISTS public.periodic_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    period_type TEXT NOT NULL CHECK (period_type IN ('daily', 'weekly')),
    period_start TIMESTAMPTZ NOT NULL,
    period_end TIMESTAMPTZ NOT NULL,
    health_summary TEXT NOT NULL,
    changes_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    faults_count INTEGER NOT NULL DEFAULT 0,
    repairs_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_periodic_reports_device_period UNIQUE (device_id, period_type, period_start)
);

-- 1.18 sync_queue (batch idempotency ledger)
CREATE TABLE IF NOT EXISTS public.sync_queue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    batch_id UUID NOT NULL UNIQUE,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    accepted_counts JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL
);

-- 1.19 chat_sessions (supporting entity)
CREATE TABLE IF NOT EXISTS public.chat_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    device_id UUID REFERENCES public.devices(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    diagnostic_session_id UUID REFERENCES public.diagnostic_sessions(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 1.20 chat_messages (supporting entity)
CREATE TABLE IF NOT EXISTS public.chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    confidence_level TEXT CHECK (confidence_level IN ('confirmed', 'high', 'medium', 'low', 'undetermined')),
    checked_items JSONB NOT NULL DEFAULT '[]'::jsonb,
    unchecked_items JSONB NOT NULL DEFAULT '[]'::jsonb,
    suggested_diagnostic_session_id UUID REFERENCES public.diagnostic_sessions(id) ON DELETE SET NULL,
    suggested_proposal_id UUID REFERENCES public.repair_proposals(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- 2. Composite Indexes
-- -----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_metric_samples_device_occurred
    ON public.metric_samples (device_id, occurred_at DESC);

CREATE INDEX IF NOT EXISTS idx_system_events_device_occurred
    ON public.system_events (device_id, occurred_at DESC);

CREATE INDEX IF NOT EXISTS idx_installed_software_device_occurred
    ON public.installed_software (device_id, occurred_at DESC);

CREATE INDEX IF NOT EXISTS idx_software_updates_device_occurred
    ON public.software_updates (device_id, occurred_at DESC);

CREATE INDEX IF NOT EXISTS idx_notifications_user_read_created
    ON public.notifications (user_id, is_read, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_diagnostic_sessions_device_created
    ON public.diagnostic_sessions (device_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_repair_proposals_device_created
    ON public.repair_proposals (device_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_periodic_reports_device_created
    ON public.periodic_reports (device_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_devices_user_id
    ON public.devices (user_id);

CREATE INDEX IF NOT EXISTS idx_device_credentials_device_id
    ON public.device_credentials (device_id);

CREATE INDEX IF NOT EXISTS idx_device_link_requests_user_id
    ON public.device_link_requests (user_id);

CREATE INDEX IF NOT EXISTS idx_diagnostic_tasks_session_id
    ON public.diagnostic_tasks (session_id);

CREATE INDEX IF NOT EXISTS idx_diagnostic_tasks_device_id
    ON public.diagnostic_tasks (device_id);

CREATE INDEX IF NOT EXISTS idx_diagnostic_findings_session_id
    ON public.diagnostic_findings (session_id);

CREATE INDEX IF NOT EXISTS idx_repair_approvals_user_id
    ON public.repair_approvals (user_id);

CREATE INDEX IF NOT EXISTS idx_repair_executions_device_id
    ON public.repair_executions (device_id);

CREATE INDEX IF NOT EXISTS idx_chat_sessions_user_id
    ON public.chat_sessions (user_id);

CREATE INDEX IF NOT EXISTS idx_chat_messages_session_id
    ON public.chat_messages (session_id);

CREATE INDEX IF NOT EXISTS idx_sync_queue_device_id
    ON public.sync_queue (device_id);

-- -----------------------------------------------------------------------------
-- 3. Row Level Security (RLS)
-- -----------------------------------------------------------------------------

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.device_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.device_link_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.metric_samples ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.installed_software ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.software_updates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.knowledge_articles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.diagnostic_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.diagnostic_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.diagnostic_findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.repair_proposals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.repair_approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.repair_executions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.periodic_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sync_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;

-- Direct user-owned tables
CREATE POLICY profiles_owner_policy ON public.profiles
    FOR ALL TO authenticated
    USING ((select auth.uid()) = id)
    WITH CHECK ((select auth.uid()) = id);

CREATE POLICY devices_owner_policy ON public.devices
    FOR ALL TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY device_link_requests_owner_policy ON public.device_link_requests
    FOR ALL TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY notifications_owner_policy ON public.notifications
    FOR ALL TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY periodic_reports_owner_policy ON public.periodic_reports
    FOR ALL TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY chat_sessions_owner_policy ON public.chat_sessions
    FOR ALL TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY repair_approvals_owner_policy ON public.repair_approvals
    FOR ALL TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

-- Device-scoped tables
CREATE POLICY device_credentials_owner_policy ON public.device_credentials
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY metric_samples_owner_policy ON public.metric_samples
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY system_events_owner_policy ON public.system_events
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY installed_software_owner_policy ON public.installed_software
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY software_updates_owner_policy ON public.software_updates
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY diagnostic_sessions_owner_policy ON public.diagnostic_sessions
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY diagnostic_tasks_owner_policy ON public.diagnostic_tasks
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY repair_proposals_owner_policy ON public.repair_proposals
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY repair_executions_owner_policy ON public.repair_executions
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

CREATE POLICY sync_queue_owner_policy ON public.sync_queue
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())))
    WITH CHECK (EXISTS (SELECT 1 FROM public.devices d WHERE d.id = device_id AND d.user_id = (select auth.uid())));

-- Indirectly linked tables
CREATE POLICY diagnostic_findings_owner_policy ON public.diagnostic_findings
    FOR ALL TO authenticated
    USING (
        EXISTS (
            SELECT 1
            FROM public.diagnostic_sessions ds
            JOIN public.devices d ON d.id = ds.device_id
            WHERE ds.id = session_id AND d.user_id = (select auth.uid())
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM public.diagnostic_sessions ds
            JOIN public.devices d ON d.id = ds.device_id
            WHERE ds.id = session_id AND d.user_id = (select auth.uid())
        )
    );

CREATE POLICY chat_messages_owner_policy ON public.chat_messages
    FOR ALL TO authenticated
    USING (
        EXISTS (
            SELECT 1
            FROM public.chat_sessions cs
            WHERE cs.id = session_id AND cs.user_id = (select auth.uid())
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM public.chat_sessions cs
            WHERE cs.id = session_id AND cs.user_id = (select auth.uid())
        )
    );

-- Knowledge articles: authenticated read-only
CREATE POLICY knowledge_articles_authenticated_read ON public.knowledge_articles
    FOR SELECT
    TO authenticated
    USING (true);
