-- Run this in your Supabase SQL Editor (https://supabase.com/dashboard -> SQL Editor -> New Query)

create table if not exists public.cliply_users (
  id bigserial primary key,
  name text not null default 'Creator',
  email text unique not null,
  password_hash text not null,
  credits integer not null default 2,
  plan text not null default 'free',
  role text not null default 'user' check (role in ('user', 'admin', 'head_admin')),
  created_at timestamptz not null default now()
);

create table if not exists public.cliply_packs (
  id text primary key,
  user_id bigint references public.cliply_users(id) on delete cascade,
  youtube_url text,
  video_id text,
  duration_seconds integer not null default 0,
  tone_preset text,
  mode text,
  provider text,
  pack jsonb not null,
  created_at timestamptz not null default now()
);

-- Keep tables accessible via service_role / secret key from backend
alter table public.cliply_users enable row level security;
alter table public.cliply_packs enable row level security;

grant all on table public.cliply_users to service_role;
grant all on table public.cliply_packs to service_role;
grant usage, select on all sequences in schema public to service_role;
