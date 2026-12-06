-- Historical migration retained for Supabase version consistency. The next migration
-- removes these tables; current file exploration uses only the in-memory Agent broker.
CREATE TABLE IF NOT EXISTS public.workspace_directory_grants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    directory_name TEXT NOT NULL,
    directory_path TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('selecting','active','revoked')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_workspace_grants_user_status
    ON public.workspace_directory_grants(user_id, status);

CREATE TABLE IF NOT EXISTS public.workspace_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES public.devices(id) ON DELETE CASCADE,
    grant_id UUID REFERENCES public.workspace_directory_grants(id) ON DELETE CASCADE,
    task_type TEXT NOT NULL CHECK (task_type IN ('select_directory','search','open_item','create_folder')),
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    result JSONB,
    status TEXT NOT NULL CHECK (status IN ('queued','issued','completed','failed','cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_workspace_tasks_device_status
    ON public.workspace_tasks(device_id, status, created_at);

ALTER TABLE public.workspace_directory_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workspace_tasks ENABLE ROW LEVEL SECURITY;
CREATE POLICY workspace_grants_owner_select ON public.workspace_directory_grants
    FOR SELECT TO authenticated USING (user_id = auth.uid());
CREATE POLICY workspace_tasks_owner_select ON public.workspace_tasks
    FOR SELECT TO authenticated USING (user_id = auth.uid());
