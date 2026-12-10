-- Non-destructive first step for Supabase Auth ownership.
-- Existing projects remain owner_id NULL and are deliberately invisible in
-- account mode until a separately reviewed, verified ownership assignment.
alter table public.nexora_projects
  add column if not exists owner_id uuid references auth.users(id) on delete cascade;

create index if not exists nexora_projects_owner_updated_idx
  on public.nexora_projects (owner_id, updated_at desc);

comment on column public.nexora_projects.owner_id is
  'Supabase Auth user who owns this project; NULL legacy rows require verified assignment before account-mode access.';
