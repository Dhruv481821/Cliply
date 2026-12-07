-- Run this in your Supabase SQL Editor to set up PulseClip AI tables & roles

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  name text not null default 'Creator',
  email text unique not null,
  credits integer not null default 2,
  plan text not null default 'free',
  role text not null default 'user' check (role in ('user', 'admin', 'head_admin')),
  created_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

create policy "Users can view own profile"
  on public.profiles for select
  using (auth.uid() = id);

create table if not exists public.packs (
  id text primary key,
  user_id uuid references public.profiles(id) on delete cascade,
  youtube_url text,
  video_id text,
  tone_preset text,
  mode text,
  provider text,
  pack jsonb not null,
  created_at timestamptz not null default now()
);

alter table public.packs enable row level security;

create policy "Users can view own packs"
  on public.packs for select
  using (auth.uid() = user_id);
