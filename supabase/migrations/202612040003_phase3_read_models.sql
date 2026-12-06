-- Phase 3: persist derived device connectivity and guarantee alert deduplication.
ALTER TABLE public.devices
    ADD COLUMN IF NOT EXISTS connection_state TEXT NOT NULL DEFAULT 'offline'
    CHECK (connection_state IN ('online', 'stale', 'offline'));

CREATE UNIQUE INDEX IF NOT EXISTS uq_notifications_device_dedup
    ON public.notifications (device_id, dedup_key);
