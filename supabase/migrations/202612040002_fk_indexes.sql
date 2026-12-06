-- Add covering indexes for remaining foreign keys flagged by Supabase performance advisor
CREATE INDEX IF NOT EXISTS idx_chat_messages_suggested_diag ON public.chat_messages (suggested_diagnostic_session_id);
CREATE INDEX IF NOT EXISTS idx_chat_messages_suggested_prop ON public.chat_messages (suggested_proposal_id);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_device_id ON public.chat_sessions (device_id);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_diag_session_id ON public.chat_sessions (diagnostic_session_id);
CREATE INDEX IF NOT EXISTS idx_diagnostic_findings_article_id ON public.diagnostic_findings (knowledge_article_id);
CREATE INDEX IF NOT EXISTS idx_diagnostic_sessions_user_id ON public.diagnostic_sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_notifications_device_id ON public.notifications (device_id);
CREATE INDEX IF NOT EXISTS idx_periodic_reports_user_id ON public.periodic_reports (user_id);
CREATE INDEX IF NOT EXISTS idx_repair_proposals_finding_id ON public.repair_proposals (finding_id);
CREATE INDEX IF NOT EXISTS idx_repair_proposals_session_id ON public.repair_proposals (session_id);
