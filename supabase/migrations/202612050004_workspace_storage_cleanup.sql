-- File access is handled transiently by the Agent. Do not persist filesystem paths or results.
DROP TABLE IF EXISTS public.workspace_tasks;
DROP TABLE IF EXISTS public.workspace_directory_grants;
