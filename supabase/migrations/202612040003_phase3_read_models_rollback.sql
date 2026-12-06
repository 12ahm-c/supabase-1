DROP INDEX IF EXISTS public.uq_notifications_device_dedup;
ALTER TABLE public.devices DROP COLUMN IF EXISTS connection_state;
