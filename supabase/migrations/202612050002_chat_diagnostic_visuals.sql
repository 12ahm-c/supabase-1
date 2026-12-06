-- Persist the server-validated structured data used by rich chat diagnosis cards.
ALTER TABLE public.chat_messages
    ADD COLUMN IF NOT EXISTS structured_data JSONB NOT NULL DEFAULT '{}'::jsonb;
