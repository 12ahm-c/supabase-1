-- Phase 4/5 bounded list and task-poll queries.
CREATE INDEX IF NOT EXISTS idx_diagnostic_tasks_device_status_issued
    ON public.diagnostic_tasks (device_id, status, issued_at, id);

CREATE INDEX IF NOT EXISTS idx_chat_sessions_user_updated
    ON public.chat_sessions (user_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_chat_messages_session_created
    ON public.chat_messages (session_id, created_at, id);

CREATE INDEX IF NOT EXISTS idx_repair_proposals_device_status_created
    ON public.repair_proposals (device_id, status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_repair_executions_device_status_issued
    ON public.repair_executions (device_id, status, issued_at);
