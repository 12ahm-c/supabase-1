-- =============================================================================
-- Rollback for 202612040001_initial_schema.sql
-- Drops all 20 tables and indexes in reverse dependency order.
-- =============================================================================

DROP TABLE IF EXISTS public.chat_messages CASCADE;
DROP TABLE IF EXISTS public.chat_sessions CASCADE;
DROP TABLE IF EXISTS public.sync_queue CASCADE;
DROP TABLE IF EXISTS public.periodic_reports CASCADE;
DROP TABLE IF EXISTS public.notifications CASCADE;
DROP TABLE IF EXISTS public.repair_executions CASCADE;
DROP TABLE IF EXISTS public.repair_approvals CASCADE;
DROP TABLE IF EXISTS public.repair_proposals CASCADE;
DROP TABLE IF EXISTS public.diagnostic_findings CASCADE;
DROP TABLE IF EXISTS public.diagnostic_tasks CASCADE;
DROP TABLE IF EXISTS public.diagnostic_sessions CASCADE;
DROP TABLE IF EXISTS public.knowledge_articles CASCADE;
DROP TABLE IF EXISTS public.software_updates CASCADE;
DROP TABLE IF EXISTS public.installed_software CASCADE;
DROP TABLE IF EXISTS public.system_events CASCADE;
DROP TABLE IF EXISTS public.metric_samples CASCADE;
DROP TABLE IF EXISTS public.device_link_requests CASCADE;
DROP TABLE IF EXISTS public.device_credentials CASCADE;
DROP TABLE IF EXISTS public.devices CASCADE;
DROP TABLE IF EXISTS public.profiles CASCADE;
