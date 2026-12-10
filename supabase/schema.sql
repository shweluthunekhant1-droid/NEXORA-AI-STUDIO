-- NEXORA private personal-use schema.
-- Apply with Supabase SQL Editor or a reviewed migration.
-- All application tables are RLS-enabled and inaccessible to anon/authenticated.
-- No client RLS policies are intentional: only the trusted backend service role is granted access.
-- Trusted backend calls must use a server-side Supabase secret/service key only.
-- Never expose that key to browser code.

create table if not exists public.nexora_projects (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 100),
  idea text not null check (char_length(idea) between 1 and 3000),
  language text not null default 'en',
  status text not null default 'draft',
  project_data jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists nexora_projects_updated_at_idx
  on public.nexora_projects (updated_at desc);
create index if not exists nexora_projects_owner_updated_idx
  on public.nexora_projects (owner_id, updated_at desc);

create table if not exists public.nexora_assets (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.nexora_projects(id) on delete cascade,
  scene_number integer,
  bucket_id text not null default 'nexora-private',
  object_path text not null unique,
  media_kind text not null check (media_kind in ('image','video','audio','export')),
  mime_type text not null,
  size_bytes bigint not null check (size_bytes >= 0),
  created_at timestamptz not null default now()
);
create index if not exists nexora_assets_project_idx
  on public.nexora_assets (project_id, created_at desc);

create table if not exists public.nexora_render_jobs (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.nexora_projects(id) on delete cascade,
  status text not null default 'queued'
    check (status in ('queued','running','succeeded','failed','cancelled')),
  request_data jsonb not null default '{}'::jsonb,
  result_path text,
  error_message text,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  finished_at timestamptz
);
create index if not exists nexora_render_jobs_project_idx
  on public.nexora_render_jobs (project_id, created_at desc);

create table if not exists public.nexora_settings (
  setting_key text primary key,
  setting_value jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

alter table public.nexora_projects enable row level security;
alter table public.nexora_assets enable row level security;
alter table public.nexora_render_jobs enable row level security;
alter table public.nexora_settings enable row level security;

revoke all on public.nexora_projects, public.nexora_assets,
  public.nexora_render_jobs, public.nexora_settings
  from public, anon, authenticated;
grant select, insert, update, delete on public.nexora_projects,
  public.nexora_assets, public.nexora_render_jobs, public.nexora_settings
  to service_role;

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'nexora-private',
  'nexora-private',
  false,
  52428800,
  array[
    'image/jpeg','image/png','image/webp',
    'video/mp4','video/quicktime','video/webm','video/x-matroska',
    'audio/mpeg','audio/wav','audio/ogg','audio/flac','audio/mp4','audio/aac',
    'application/octet-stream'
  ]
)
on conflict (id) do nothing;
